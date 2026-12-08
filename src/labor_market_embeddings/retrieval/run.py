"""Public fixture preflight and producer-assigned, projection-limited development runs."""

import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import polars as pl

from .admission import authorize_read, metadata_digest, run_admitted_read
from .candidates import CandidateManifest
from .decision import (
    DEFAULT_BOOTSTRAP_SEED,
    OperatingPoint,
    _operating_point_issues,
    apply_calibration,
    calibrate_actions,
    freeze_comparison,
)
from .references import RankBatch, ReferenceSet
from .scorecard import paired_intervals, score_panel

_ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")
_PAIR = "ita_text_pairs.parquet"
_CODE = "ita_text_pair_codes.parquet"
_LINK = "linked-filed.parquet"
_COMMON = {"case_id", "description", "partition", "phrase_id"}
_LABELS = ["case_id", "judgment", "leaves", "ancestor"]
_FILED = _COMMON | {"record_weight", "exact_copy", "conflict"}
_CODE_FIELDS = {
    "case_id",
    "partition",
    "code",
    "edition",
    "source_year",
    "headline_eligible",
    "company_fallback",
}
_ADJ = _COMMON | set(_LABELS) | {"inclusion_probability"}
_STRATA = {
    "near_copy",
    "rare_leaf",
    "unseen_development_leaf",
    "employer_exposure",
    "template_exposure",
    "time_exposure",
    "copy_stratum",
}
_DESIGN = {"cluster_id", "design_stratum", "split", "design_method", "replicate_weights"}
_OPERATING_METRICS = {
    "end_to_end_display_hit",
    "accepted_error",
    "referrals_per_100",
    "acceptance_rate",
    "broader_agreement",
    "action_broader",
    "action_clarify",
    "action_refer",
    "action_display",
}
_RAW_METRICS = {"mrr", "display_hit", "input_hit", "lca_level", "missing_rank"}
_FILED_METRICS = {"hit_at_1", "hit_at_5", "hit_at_10"}
_ADJ_METRICS = {"judgment_leaf", "judgment_ancestor", "judgment_insufficient"}
_OUTPUT_COLUMNS = [
    "track",
    "arm",
    "metric",
    "weighting",
    "group",
    "estimate",
    "numerator",
    "denominator",
    "eligible_count",
]
_FIXTURES = [
    ("fixture-1", "We sew heavy canvas shelters for camping."),
    ("fixture-2", "Our crew repairs household cooling equipment."),
    ("fixture-3", "   "),
]
_LABEL_NAMES = {"filed": "filed_agreement", "adjudicated": "adjudicated_acceptable_codes"}


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_json(path, content):
    with path.open("xb") as stream:
        stream.write(json.dumps(content, sort_keys=True, allow_nan=False).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_preflight(manifest: CandidateManifest, references: ReferenceSet, *, out: Path) -> Path:
    """Rank authored public queries, preserving rank order and timing separately."""
    if (
        references.receipt["candidate_digest"] != manifest.digest
        or references.manifest.digest != manifest.digest
    ):
        raise ValueError("Public candidate and scorer identities differ")
    queries = pl.DataFrame(_FIXTURES, orient="row", schema={"case_id": pl.String, "description": pl.String})
    batch = references.rank(queries)
    scorable = batch.query_status.filter(pl.col("status") == "ranked")["case_id"].sort().to_list()
    expected = set(manifest.leaf_codes)
    ranks = {}
    for arm in _ARMS:
        arm_rows = batch.rankings.filter(pl.col("arm") == arm)
        by_query = []
        for case in scorable:
            rows = arm_rows.filter(pl.col("case_id") == case).sort("rank")
            codes = rows["code"].to_list()
            if set(codes) != expected or rows["rank"].to_list() != list(range(1, len(expected) + 1)):
                raise ValueError("Incomplete public candidate ranking")
            by_query.append(codes)
        ranks[arm] = by_query
    if batch.rankings.height != len(_ARMS) * len(scorable) * len(expected):
        raise ValueError("Unexpected public rankings")
    indexed = manifest.fields.filter(pl.col("field") == "index")
    if indexed.filter(~pl.col("role").is_in(["training", "examples"]).fill_null(False)).height:
        raise ValueError("Index role outside eligible candidate fields")
    receipt = {
        "fixture": True,
        "purpose": "public_authored_query_preflight",
        "candidate_digest": manifest.digest,
        "reference_digest": references.digest,
        "scorer": references.receipt,
        "sources": manifest.source_pins,
        "leaf_count": len(expected),
        "eligible_index_entries": indexed.height,
        "reserved_entries_used": 0,
        "dense_dimensions": references.receipt["recipe"]["frozen_dense"]["dimensions"],
        "field_counts": dict(Counter(manifest.fields["field"])),
        "fixture_digest": metadata_digest({"queries": _FIXTURES}),
        "scorable_queries": len(scorable),
        "unscorable_queries": queries.height - len(scorable),
        "rankings": ranks,
        "rankings_digest": metadata_digest(ranks),
        "telemetry": batch.telemetry,
    }
    receipt["scorable_query_order"] = scorable
    receipt["truncation"] = {
        "queries": batch.telemetry["query_truncation_count"],
        "candidate_fields": references.receipt["candidate_truncation_by_field"],
    }
    receipt["query_status"] = dict(batch.query_status.iter_rows())
    receipt["candidate_receipt"] = {
        "candidate_digest": manifest.digest,
        "sources": manifest.source_pins,
        "node_count": manifest.nodes.height,
        "leaf_count": len(expected),
        "index_counts": manifest.index_counts,
        "field_counts": receipt["field_counts"],
        "directional_exclusions": manifest.exclusions.height,
        "unresolved_compound_exclusions": manifest.compound_exclusion_count,
    }
    receipt["semantic_digest"] = metadata_digest({k: v for k, v in receipt.items() if k != "telemetry"})
    out.mkdir(parents=True, exist_ok=True)
    destination = out / "preflight.json"
    with tempfile.TemporaryDirectory(dir=out) as private:
        staged = Path(private) / destination.name
        _write_json(staged, receipt)
        os.link(staged, destination)
        _sync_dir(out)
    return destination


def _keys(values, pin):
    if (
        not isinstance(values, list)
        or not values
        or not all(isinstance(key, str) and key.strip() for key in values)
        or len(values) != len(set(values))
        or metadata_digest({"case_ids": sorted(values)}) != pin
    ):
        raise ValueError("Invalid frozen eligible keys")
    return values


def _column_map(admission, permit, member, required, optional=()):
    raw = permit.projection[member]
    mapping = admission.get("column_map", {}).get(member, {name: name for name in raw})
    if not isinstance(mapping, dict) or set(mapping) != set(raw):
        raise ValueError("Column mapping must cover the exact projection")
    names = set(mapping.values())
    if len(names) != len(mapping) or not required <= names <= required | set(optional):
        raise ValueError("Unsupported or incomplete scoring projection")
    return {raw_name: mapping[raw_name] for raw_name in raw}


def _project(handle, mapping, partition, keys):
    # Push the admitted columns and row predicates into the Parquet scan.
    source = {name: raw for raw, name in mapping.items()}
    return (
        pl.scan_parquet(handle)
        .filter((pl.col(source["partition"]) == partition) & pl.col(source["case_id"]).is_in(keys))
        .select(pl.col(raw).alias(name) for raw, name in mapping.items())
        .collect()
    )


def _filed_labels(frame):
    for key in ("headline_eligible", "company_fallback"):
        if frame.schema[key] != pl.Boolean:
            raise ValueError("Native eligibility and fallback must be boolean")
    return (
        frame.filter(
            pl.col("headline_eligible")
            & (pl.col("edition") == 2022)
            & pl.col("source_year").is_between(2023, 2025)
        )
        .group_by("case_id")
        .agg(
            pl.col("code").unique().sort().alias("leaves"),
            pl.when(pl.col("company_fallback").count() == 0)
            .then(None)
            .otherwise(pl.col("company_fallback").any())
            .alias("company_fallback"),
        )
        .with_columns(pl.lit("filed").alias("judgment"), pl.lit(None, dtype=pl.String).alias("ancestor"))
    )


def _actual_keys(cases, requested):
    actual = cases["case_id"].to_list()
    if sorted(actual) != sorted(requested):
        raise ValueError("Normalized membership differs from the frozen eligible case set")


def _policies(admission, freeze, permit):
    policies = freeze.get("output_policy")
    if (
        not isinstance(policies, dict)
        or not policies
        or any(admission.get("output_policy", {}).get(name) != policy for name, policy in policies.items())
        or not set(policies) <= set(permit.allowed_outputs)
        or not set(permit.public_outputs) <= set(policies)
    ):
        raise ValueError("Missing or unauthorized aggregate policy")
    linked = "linked_filed" in permit.uses
    permitted_names = {"scorecard.json", "coverage.json", "intervals.json"} | (
        {"linked-filed.json"} if linked else set()
    )
    if not set(policies) <= permitted_names or linked != ("linked-filed.json" in policies):
        raise ValueError("Unrecognized or unauthorized output")
    for name, policy in policies.items():
        track = "filed" if name == "linked-filed.json" else permit.track
        allowed = _RAW_METRICS | (_FILED_METRICS if track == "filed" else _ADJ_METRICS)
        if track == "adjudicated" and freeze.get("comparison") is not None:
            allowed |= _OPERATING_METRICS
        if not isinstance(policy, dict) or set(policy) != {
            "metrics",
            "groups",
            "weightings",
            "minimum_cell_size",
            "suppression",
        }:
            raise ValueError("Unrecognized output terms")
        for field in ("metrics", "groups", "weightings"):
            items = policy[field]
            if (
                not isinstance(items, list)
                or not items
                or not all(isinstance(x, str) for x in items)
                or len(set(items)) != len(items)
            ):
                raise ValueError("Expected explicit aggregate choices")
        if (
            not set(policy["metrics"]) <= allowed
            or not set(policy["weightings"]) <= {"pair", "phrase", "record", "population"}
            or type(policy["minimum_cell_size"]) is not int
            or policy["minimum_cell_size"] < 1
            or policy["suppression"] != "withhold_entire_artifact"
        ):
            raise ValueError("Unsupported metrics, weights or suppression terms")
    return policies


def _normalization(admission, freeze, permit):
    if admission.get("schema_version") != "owner-text-v1":
        raise ValueError("Unsupported producer schema")
    if set(permit.uses) - {"publication", "linked_filed", "linkage"}:
        raise ValueError("Unsupported scoring use")
    if permit.track == "filed":
        return {
            _PAIR: _column_map(admission, permit, _PAIR, _FILED, _STRATA | (_DESIGN - {"split"})),
            _CODE: _column_map(admission, permit, _CODE, _CODE_FIELDS),
        }
    members = set(permit.members)
    linked = "linked_filed" in permit.uses
    primary = members - {_LINK}
    if len(primary) != 1 or linked != (_LINK in members):
        raise ValueError("Custodian scoring projection must specify its primary judgment member")
    (name,) = primary
    design_fields = _DESIGN if permit.uses & {"linkage", "linked_filed"} else set()
    result = {
        name: _column_map(
            admission, permit, name, _ADJ, _STRATA | design_fields | {"exact_copy", "record_weight"}
        )
    }
    if linked:
        assignment = admission.get("linked_filed_assignment")
        expected = {
            "role": "R-FILED-DEV",
            "partition": "validation",
            "member": _LINK,
            "member_digest": permit.members[_LINK],
            "eligible_keys_digest": freeze.get("linked_keys_digest"),
        }
        if (
            not isinstance(assignment, dict)
            or any(assignment.get(key) != value for key, value in expected.items())
            or not all(
                isinstance(assignment.get(key), str) and assignment[key].strip()
                for key in ("receipt", "release", "coding_unit", "link_quality")
            )
            or admission.get("linked_keys_digest") != freeze.get("linked_keys_digest")
        ):
            raise ValueError("Missing or inconsistent linked filed assignment")
        _keys(freeze.get("linked_keys"), freeze["linked_keys_digest"])
        if not set(freeze["linked_keys"]) <= set(freeze["eligible_keys"]):
            raise ValueError("Linked common cases outside the adjudicated universe")
        result[_LINK] = _column_map(admission, permit, _LINK, _CODE_FIELDS)
    return result


def _normalize(streams, mappings, keys, permit, freeze):
    if permit.track == "filed":
        pairs = _project(streams[_PAIR], mappings[_PAIR], permit.partition, keys)
        if pairs.schema["exact_copy"] != pl.Boolean or pairs.schema["conflict"] != pl.Boolean:
            raise ValueError("Expected producer copy and conflict flags")
        codes = _project(streams[_CODE], mappings[_CODE], permit.partition, keys)
        cases = pairs.join(_filed_labels(codes), on="case_id", how="inner", validate="1:1")
    else:
        (name,) = set(mappings) - {_LINK}
        cases = _project(streams[name], mappings[name], permit.partition, keys)
        labels = cases.select(_LABELS).with_columns(pl.col("leaves").list.sort()).sort("case_id").to_dicts()
        if metadata_digest({"judgments": labels}) != freeze["judgments_digest"]:
            raise ValueError("Reconciled judgment pin mismatch")
    _actual_keys(cases, keys)
    return cases.sort("case_id")


def _actions(cases):
    return (
        cases.select("case_id")
        .join(pl.DataFrame({"arm": _ARMS}), how="cross")
        .with_columns(pl.lit("refer").alias("action"), pl.lit(None, dtype=pl.String).alias("broader_code"))
    )


def _rank_subset(batch, keys):
    return RankBatch(
        batch.rankings.filter(pl.col("case_id").is_in(keys)),
        batch.query_status.filter(pl.col("case_id").is_in(keys)),
        batch.telemetry,
    )


def _pending(*reasons):
    return {"status": "pending", "comparator": None, "pending_reasons": list(reasons)}


def _comparison_inputs(admission, freeze, permit, depths):
    settings = freeze.get("comparison")
    if settings is None:
        return None
    if (
        permit.track != "adjudicated"
        or not permit.uses & {"linkage", "linked_filed"}
        or not isinstance(settings, dict)
        or admission.get("comparison") != settings
    ):
        raise ValueError("Missing assigned calibration/estimation scope")
    target = settings.get("operating_point")
    if target is not None and (
        not isinstance(target, dict)
        or any(target[key] != value for key, value in depths.items() if target.get(key) is not None)
    ):
        raise ValueError("Operating point differs from the frozen workload depths")
    return settings


def _operating_panel(cases, batch, references, settings, depths, bootstrap_seed):
    if settings is None:
        return None, _pending("missing_comparison_freeze")
    raw_target = settings.get("operating_point")
    if raw_target is None:
        return None, _pending("missing_operating_point")
    target = OperatingPoint(
        **{
            **dict.fromkeys(
                ("input_depth", "display_depth", "referrals_per_100", "minimum_gain_pp", "max_accepted_error")
            ),
            **raw_target,
        }
    )
    if issues := _operating_point_issues(target):
        return None, _pending(*issues)
    if settings.get("supported_precision") is not True or not re.fullmatch(
        r"[0-9a-f]{64}", str(settings.get("precision_basis_digest"))
    ):
        return None, _pending("unsupported_precision")
    if not {"cluster_id", "split"} <= set(cases.columns):
        return None, _pending("missing_group_split")
    cal = cases.filter(pl.col("split") == "calibration")
    est = cases.filter(pl.col("split") == "estimation")
    if (
        cal.height + est.height != cases.height
        or cal.is_empty()
        or est.is_empty()
        or cases["cluster_id"].null_count()
        or set(cal["cluster_id"]) & set(est["cluster_id"])
    ):
        return None, _pending("unverified_disjoint_groups")
    for frame, pin in ((cal, "calibration_groups_digest"), (est, "estimation_groups_digest")):
        groups = sorted(frame.select("case_id", "cluster_id").iter_rows())
        if metadata_digest({"groups": groups}) != settings.get(pin):
            return None, _pending("unverified_group_pin")
    weighting = settings.get("primary_weighting")
    expressions = {
        "pair": pl.lit(1.0),
        "phrase": 1 / pl.len().over("phrase_id"),
        "record": pl.col("record_weight"),
        "population": 1 / pl.col("inclusion_probability"),
    }
    column = {"record": "record_weight", "population": "inclusion_probability", "phrase": "phrase_id"}.get(
        weighting
    )
    if weighting not in expressions or column and (column not in cal or cal[column].null_count()):
        return None, _pending("unsupported_primary_weighting")
    cal_rank = _rank_subset(batch, cal["case_id"].to_list())
    if cal_rank.rankings.is_empty():
        return None, _pending("missing_scorable_calibration_cases")
    fitted = calibrate_actions(
        cal_rank,
        cal.select("case_id", "cluster_id", expressions[weighting].alias("weight")),
        target,
        weighting=weighting,
    )
    est_rank = _rank_subset(batch, est["case_id"].to_list())
    scores = score_panel(
        est_rank,
        est,
        references.manifest,
        track="adjudicated",
        **depths,
        actions=apply_calibration(est_rank, fitted),
    )
    groups = est.select("case_id", *sorted((_DESIGN - {"split"}) & set(est.columns)))
    rule = freeze_comparison(
        scores,
        operating_point=target,
        supported_precision=True,
        reference_digest=references.digest,
        calibration=fitted,
        estimate_groups=groups,
        primary_weighting=weighting,
        precision_basis_digest=settings["precision_basis_digest"],
        candidate_selection_digest=settings.get("candidate_selection_digest"),
        bootstrap_seed=bootstrap_seed,
    )
    # These decisions withhold the comparator after validating the calibrated
    # actions and their estimation split. Its point estimates remain meaningful.
    point_only = {
        "no_eligible_comparator",
        "insufficient_primary_clusters",
        "undefined_primary_replicate_denominator",
    }
    return scores if set(rule.pending_reasons) <= point_only else None, rule.receipt


def _coverage_status(cells, policy, arms):
    requested = arms * len(policy["metrics"]) * len(policy["groups"]) * len(policy["weightings"])
    return "complete" if cells.height == requested else "partial"


def _artifact(scores, policy, track, depths, *, full_count=None, comparison_status="pending", arm_count=len(_ARMS)):
    rows = scores.aggregates.filter(
        pl.col("metric").is_in(policy["metrics"])
        & pl.col("group").is_in(policy["groups"])
        & pl.col("weighting").is_in(policy["weightings"])
    )
    label = "linked_filed_agreement" if full_count is not None else _LABEL_NAMES[track]
    common = {"track": track, "label": label}
    threshold = policy["minimum_cell_size"]
    cohort_size = scores.case_metrics["case_id"].n_unique()
    complementary = cohort_size - rows["group_count"]
    if (
        rows.is_empty()
        or rows["eligible_count"].min() < threshold
        or any(0 < n < threshold for n in rows["group_count"] - rows["eligible_count"])
        or any(0 < count < threshold for count in complementary)
    ):
        return {**common, "status": "suppressed"}
    result = {
        **common,
        "status": _coverage_status(rows, policy, arm_count),
        "comparison_status": comparison_status,
        **depths,
        "rows": rows.select(_OUTPUT_COLUMNS).sort("group", "metric", "arm", "weighting").to_dicts(),
    }
    if full_count is not None:
        linked_n = scores.case_metrics["case_id"].n_unique()
        if 0 < full_count - linked_n < threshold:
            return {**common, "status": "suppressed"}
        result.update(linked_count=linked_n, adjudicated_count=full_count)
    return result


def _interval_plan(admission, freeze, policies, mappings):
    plan = freeze.get("interval_plan")
    if "intervals.json" not in policies:
        if plan is not None:
            raise ValueError("Interval computation needs an assigned output")
        return None
    if (
        not isinstance(plan, dict)
        or plan != admission.get("interval_plan")
        or set(plan) != {"comparator", "replicates", "seed"}
        or plan["comparator"] not in _ARMS
        or type(plan["seed"]) is not int
        or plan["seed"] < 0
        or type(plan["replicates"]) is not int
        or plan["replicates"] < 2
    ):
        raise ValueError("Missing or unsupported interval plan")
    if plan["replicates"] != 10_000 and not any(
        {"design_method", "replicate_weights"} <= set(mapping.values()) for mapping in mappings.values()
    ):
        raise ValueError("Cluster comparison requires 10,000 frozen draws")
    return plan


def _has_small_support_cell(cells, threshold):
    # The two denominators, their union and the group size determine this entire table.
    paired = cells["paired_count"]
    arm = cells["arm_count"]
    comparator = cells["comparator_count"]
    support_cells = (
        cells["group_count"] - paired,  # neither
        paired - comparator,  # arm only
        paired - arm,  # comparator only
        arm + comparator - paired,  # both
    )
    return any(((counts > 0) & (counts < threshold)).any() for counts in support_cells)


def _interval_artifact(scores, cases, policy, track, depths, plan, status, *, public=False):
    keys = scores.case_metrics["case_id"].unique().to_list()
    design = cases.filter(pl.col("case_id").is_in(keys)).select(
        "case_id", *sorted((_DESIGN - {"split"}) & set(cases.columns))
    )
    if "cluster_id" not in design:
        design = design.with_columns(pl.lit(None, dtype=pl.String).alias("cluster_id"))
    producer_draws = "design_method" in design and set(design["design_method"]) == {
        "bootstrap_replicate_weights"
    }
    if not producer_draws and plan["replicates"] != 10_000:
        raise ValueError("Cluster comparison requires 10,000 frozen draws")
    table = paired_intervals(scores, cluster_by_case=design, **plan)
    cells = table.filter(
        pl.col("metric").is_in(policy["metrics"])
        & pl.col("group").is_in(policy["groups"])
        & pl.col("weighting").is_in(policy["weightings"])
    )
    common = {"track": track, "label": _LABEL_NAMES[track]}
    threshold = policy["minimum_cell_size"]
    if (
        cells.is_empty()
        or _has_small_support_cell(cells, threshold)
        or any(cells[field].min() < threshold for field in ("paired_count", "arm_count", "comparator_count"))
        or any(
            0 < n < threshold
            for field in ("arm_count", "comparator_count")
            for n in cells["group_count"] - cells[field]
        )
        or public
        and any(cells[field].min() < threshold for field in ("arm_cluster_count", "comparator_cluster_count"))
        or any(
            0 < n < threshold
            for field in (
                "linked_count",
                "unlinked_count",
                "cluster_count",
                "arm_cluster_count",
                "comparator_cluster_count",
            )
            for n in cells[field]
        )
        or any(0 < len(keys) - n < threshold for n in cells["group_count"])
    ):
        return {**common, "status": "suppressed"}
    columns = [
        "track",
        "arm",
        "comparator",
        "metric",
        "group",
        "weighting",
        "estimate",
        "lower",
        "upper",
        "arm_denominator",
        "comparator_denominator",
        "paired_count",
        "cluster_count",
        "effective_clusters",
        "linked_count",
        "unlinked_count",
        "replicates",
        "defined_replicates",
        "seed",
        "method",
        "reason",
    ]
    # Task 4 retains unsupported design names locally. Only controlled vocabulary can cross the output boundary.
    safe_method = (
        pl.when(pl.col("method").is_in(["cluster", "stratified_cluster", "bootstrap_replicate_weights"]))
        .then(pl.col("method"))
        .otherwise(pl.lit("unsupported"))
        .alias("method")
    )
    return {
        **common,
        "status": _coverage_status(cells, policy, len(_ARMS) - 1),
        "comparison_status": status,
        **depths,
        "rows": cells.with_columns(safe_method)
        .select(columns)
        .sort("group", "metric", "arm", "weighting")
        .to_dicts(),
    }


def _append_event(log, status, **extra):
    with log.open("a") as stream:
        stream.write(
            json.dumps({"status": status, "date": datetime.now(UTC).isoformat(), **extra}, sort_keys=True)
            + "\n"
        )
        stream.flush()
        os.fsync(stream.fileno())


def _development_panels(streams, mappings, keys, permit, freeze):
    cases = _normalize(streams, mappings, keys, permit, freeze)
    panels = {permit.track: cases}
    if _LINK in mappings:
        common = freeze["linked_keys"]
        linked = _project(streams[_LINK], mappings[_LINK], "validation", common)
        rows = cases.drop("leaves", "ancestor", "judgment").join(
            _filed_labels(linked), on="case_id", validate="1:1"
        )
        _actual_keys(rows, common)
        panels["linked"] = rows
    return panels


def _stage_scores(
    streams, mappings, keys, permit, freeze, references, depths, comparison, policies, intervals, stage
):
    panels = _development_panels(streams, mappings, keys, permit, freeze)
    hashes, audit = {}, {}
    for kind, rows in panels.items():
        scoring_track = "filed" if kind == "linked" else permit.track
        batch = references.rank(rows.select("case_id", "description"))
        scores = score_panel(
            batch, rows, references.manifest, track=scoring_track, actions=_actions(rows), **depths
        )
        operating_panel, rule = (None, _pending("filed_diagnostic"))
        if kind == "adjudicated":
            seed = intervals["seed"] if intervals else DEFAULT_BOOTSTRAP_SEED
            operating_panel, rule = _operating_panel(rows, batch, references, comparison, depths, seed)
        for name, policy in policies.items():
            if (name == "linked-filed.json") == (kind == "linked"):
                selected = operating_panel if operating_panel is not None else scores
                # A diagnostic's placeholder actions never supply operating-point outcomes.
                if operating_panel is None:
                    policy = {
                        **policy,
                        "metrics": [m for m in policy["metrics"] if m not in _OPERATING_METRICS],
                    }
                if (
                    name == "intervals.json"
                    and rule["status"] == "frozen"
                    and intervals["comparator"] != rule["comparator"]
                ):
                    report = {
                        "status": "withheld",
                        "reason": "frozen_comparator_mismatch",
                        "track": scoring_track,
                    }
                elif name == "intervals.json":
                    report = _interval_artifact(
                        selected,
                        rows,
                        policy,
                        scoring_track,
                        depths,
                        intervals,
                        rule["status"],
                        public=name in permit.public_outputs,
                    )
                else:
                    report = _artifact(
                        selected,
                        policy,
                        scoring_track,
                        depths,
                        comparison_status=rule["status"],
                        full_count=panels[permit.track].height if kind == "linked" else None,
                    )
                if kind == "linked" and report["status"] != "suppressed":
                    judged = panels["adjudicated"].filter(pl.col("case_id").is_in(rows["case_id"].to_list()))
                    common_scores = score_panel(
                        batch,
                        judged,
                        references.manifest,
                        track="adjudicated",
                        actions=_actions(judged),
                        **depths,
                    )
                    judged_report = _artifact(common_scores, policy, "adjudicated", depths)
                    if judged_report["status"] != "suppressed":
                        report["adjudicated_rows"] = judged_report["rows"]
                        if judged_report["status"] == "partial":
                            report["status"] = "partial"
                    else:
                        report = {"label": report["label"], "track": "filed", "status": "suppressed"}
                if report["status"] == "complete" and policy["metrics"] != policies[name]["metrics"]:
                    report["status"] = "partial"
                hashes[name] = _write_json(stage / name, report)
        if kind == permit.track:
            if kind == "filed":
                audit["filed_flags"] = {
                    name: {"true": rows[name].sum(), "unknown": rows[name].null_count()}
                    for name in ("exact_copy", "conflict", "company_fallback")
                }
            audit.update(
                comparison=rule,
                grouping=permit.grouping,
                eligible_count=rows.height,
                ranked_count=batch.query_status.filter(pl.col("status") == "ranked").height,
                telemetry=batch.telemetry,
                candidate_digest=references.manifest.digest,
                **depths,
            )
    return hashes, audit


def run_development(
    references: ReferenceSet,
    *,
    track: Literal["filed", "adjudicated"],
    admission: dict,
    freeze: dict,
    source: Path,
    authorized_out: Path,
    run_id: str,
    operator: str,
) -> Path:
    """Read one authenticated projection, score it privately and promote its verified aggregates."""
    permit = authorize_read(admission, freeze, track=track, reference_digest=references.digest)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id):
        raise ValueError("Invalid run identifier")
    log = permit.audit_root / f"{run_id}.jsonl"
    destination = permit.output_root / run_id
    try:
        if permit.role != {"filed": "R-FILED-DEV", "adjudicated": "R-ADJ-DEV"}[track]:
            raise ValueError("Role cannot open a scoring run")
        if (
            references.manifest.digest != freeze["candidate_digest"]
            or references.receipt["candidate_digest"] != references.manifest.digest
        ):
            raise ValueError("Scorer and freeze candidate identities differ")
        if not isinstance(operator, str) or not operator.strip():
            raise ValueError("Missing operator identity")
        if source.resolve() != permit.source_root or authorized_out.resolve() != permit.output_root:
            raise ValueError("Requested roots differ from the producer assignment")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("Run destination already exists")
        if permit.audit_root.stat().st_dev != permit.output_root.stat().st_dev:
            raise ValueError("Atomic promotion requires roots on the same filesystem")
        keys = _keys(freeze.get("eligible_keys"), permit.eligible_keys_digest)
        depths = {name: freeze.get(name) for name in ("input_depth", "display_depth")}
        if (
            not all(type(x) is int for x in depths.values())
            or not 1 <= depths["display_depth"] <= depths["input_depth"]
        ):
            raise ValueError("Invalid frozen depths")
        comparison = _comparison_inputs(admission, freeze, permit, depths)
        mappings = _normalization(admission, freeze, permit)
        policies = _policies(admission, freeze, permit)
        intervals = _interval_plan(admission, freeze, policies, mappings)
        procedure = {
            "scoring": "calibrated-development" if comparison else "fixed-depth",
            "thresholds": "calibration" if comparison else "diagnostic",
            "decision": "freeze_comparison" if comparison else "pending",
            "uncertainty": "paired_intervals" if intervals else "descriptive",
            "tie_rule": "ascending code",
            "strata": "output_policy",
            "output_terms": "output_policy",
        }
        if any(freeze.get(field) != expected for field, expected in procedure.items()):
            raise ValueError("Unsupported frozen scoring procedure")
    except Exception as exc:
        # Only a verified producer assignment supplies a trusted refusal destination.
        with os.fdopen(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as record:
            record.write(
                json.dumps(
                    {
                        "status": "refused",
                        "error_type": type(exc).__name__,
                        "run_id": run_id,
                        "date": datetime.now(UTC).isoformat(),
                        "freeze_digest": permit.freeze_digest,
                    }
                )
                + "\n"
            )
            record.flush()
            os.fsync(record.fileno())
        _sync_dir(permit.audit_root)
        raise

    def produce(streams, stage):
        return _stage_scores(
            streams,
            mappings,
            keys,
            permit,
            freeze,
            references,
            depths,
            comparison,
            policies,
            intervals,
            stage,
        )

    return _publish_run(permit, source, run_id, operator, policies, produce)


def _publish_run(permit, source, run_id, operator, policies, produce):
    """Journal an authenticated read and atomically promote its verified artifacts."""
    log = permit.audit_root / f"{run_id}.jsonl"
    destination = permit.output_root / run_id
    hashes = {}
    audit = {}
    with ExitStack() as cleanup:
        workspace = tempfile.TemporaryDirectory(dir=permit.audit_root, delete=False)
        cleanup.callback(workspace.cleanup)
        scratch = workspace.name
        stage = Path(scratch) / "artifacts"
        stage.mkdir(mode=0o700)

        def consume(streams):
            nonlocal hashes, audit
            hashes, audit = produce(streams, stage)
            _sync_dir(stage)
            identity = {
                "run_id": run_id,
                "admission_digest": permit.admission_digest,
                "freeze_digest": permit.freeze_digest,
                "reference_digest": permit.reference_digest,
                "artifacts": hashes,
            }
            audit["run_digest"] = metadata_digest(identity)
            _write_json(Path(scratch) / "recovery.json", {**identity, **audit})
            _sync_dir(Path(scratch))
            _sync_dir(permit.audit_root)
            return tuple(destination / name for name in hashes)

        outputs = run_admitted_read(
            permit,
            source=source,
            audit_dir=permit.audit_root,
            run_id=run_id,
            operator=operator,
            consume=consume,
        )
        try:
            if {p.name for p in outputs} != set(policies) or {p.name for p in stage.iterdir()} != set(hashes):
                raise ValueError("Staged inventory differs from the verified destinations")
            for name, digest in hashes.items():
                with (stage / name).open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                        raise ValueError("Staged aggregate changed before promotion")
            if destination.exists() or destination.is_symlink():
                raise FileExistsError("Run destination already exists")
            # Persist the verified inventory before the first change to the final destination.
            _append_event(
                log,
                "promotion_intent",
                run_id=run_id,
                freeze_digest=permit.freeze_digest,
                artifacts=hashes,
                public_outputs=list(permit.public_outputs),
                **audit,
            )
            os.rename(stage, destination)
        except BaseException as exc:
            _append_event(log, "promotion_failed", error_type=type(exc).__name__)
            raise
        try:
            _sync_dir(permit.output_root)
        except BaseException as sync_error:
            try:
                os.rename(destination, stage)
                _sync_dir(permit.output_root)
                _sync_dir(stage.parent)
            except BaseException as rollback_error:
                cleanup.pop_all()  # Preserve the private journal and any restored files for reconciliation.
                _append_event(
                    log,
                    "promotion_recovery_required",
                    phase="rollback",
                    error_type=type(rollback_error).__name__,
                )
                raise
            _append_event(log, "promotion_failed", error_type=type(sync_error).__name__)
            raise
        try:
            _append_event(
                log, "promoted", artifacts=hashes, public_outputs=list(permit.public_outputs), **audit
            )
        except BaseException as exc:
            cleanup.pop_all()  # The verified destination is visible; its private intent remains authoritative.
            _append_event(
                log, "promotion_recovery_required", phase="final_audit", error_type=type(exc).__name__
            )
            raise
        return destination / ("scorecard.json" if "scorecard.json" in policies else next(iter(policies)))
