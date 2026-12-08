"""Freeze the grouped shortlist comparison before opening the final outcomes."""

from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime
from fractions import Fraction
from math import isclose, isfinite

import polars as pl

from .admission import metadata_digest
from .decision import (
    Calibration, ComparisonRule, OperatingPoint, _DESIGN_COLUMNS, _DESIGN_METHODS,
    _PRIMARY_METRIC, _eligible_arms, _group_rows, _receipt_digest, _split_evidence,
    classify_comparison, reference_replay_digest,
)
from .scorecard import PanelScores, _sampling_design, paired_intervals

_ARM_FIELDS = {"kind", "scorer_digest", "config_digest", "model_receipt_digest", "authority_scope_digest",
               "model_verified_at", "authority_verified_at"}
_PRECISION_DIGESTS = {"review_digest", "calculation_digest", "weight_assumptions_digest",
                      "cluster_assumptions_digest", "authority_scope_digest", "output_scope_digest",
                      "workload_assessment_digest", "group_pins_digest"}
_PRECISION_FIELDS = _PRECISION_DIGESTS | {
    "review", "kind", "baseline", "reduced_support", "method", "design_method", "workload_attainable",
    "target_probability", "minimum_gain_pp", "true_gain_pp", "reviewed_at",
}
_SPLITS = {"calibration", "estimation", "final"}
_TARGET = OperatingPoint(20, 5, 30., 3., .10)
_REFERENCES = {"bm25", "char_trigram", "frozen_dense", "fusion"}
_DENSE_CONTROL = "frozen_dense_control"
_ADAPTED_ARMS = {"adapted_synthetic", "adapted_independent"}


def _split(groups, name):
    return groups.filter(pl.col("split") == name)


def _split_pin(frame):
    rows = _group_rows(frame)
    columns = ["case_id", "cluster_id", *[c for c in _DESIGN_COLUMNS if c in frame]]
    design = frame.select(columns).sort("case_id")
    weight_pin = calibration_weight_pin = None
    if "inclusion_probability" in frame:
        weights = frame.select("case_id", "inclusion_probability").sort("case_id")
        if any(not _probability(p) or p == 0 for p in weights["inclusion_probability"]):
            raise ValueError("Invalid population inclusion probabilities")
        weight_pin = metadata_digest({"scheme": "population", "columns": weights.columns, "rows": weights.rows()})
        calibration_weight_pin = metadata_digest({
            "weights": [(case, str(Fraction(str(1 / probability)))) for case, probability in weights.rows()],
        })
    return {"calibration_weight_digest": calibration_weight_pin, "weight_digest": weight_pin, "cases": len(rows), "clusters": len({cluster for _, cluster in rows}),
            "split_digest": metadata_digest({"groups": rows}),
            "design_digest": metadata_digest({"columns": columns, "rows": design.rows()})}


def validate_study_groups(groups: pl.DataFrame) -> dict:
    """Return aggregate pins for three nonempty and cluster-disjoint allocations."""
    if "split" not in groups or set(groups["split"]) != _SPLITS:
        raise ValueError("Expected calibration, estimation and final groups")
    pins = {}
    cases, clusters = set(), set()
    for name in sorted(_SPLITS):
        frame = _split(groups, name)
        rows = _group_rows(frame)
        if cases.intersection(frame["case_id"]) or clusters.intersection(frame["cluster_id"]):
            raise ValueError("Case or dependence cluster overlap across study splits")
        cases.update(case for case, _ in rows)
        clusters.update(cluster for _, cluster in rows)
        pins[name] = _split_pin(frame)
    return pins


def _probability(value):
    return type(value) in (int, float) and 0 <= value <= 1


def _scenario(row):
    if not isinstance(row, dict) or set(row) != {"favorable", "unfavorable", "effective_clusters", "clear_probability"}:
        return False
    favorable, unfavorable = row.get("favorable"), row.get("unfavorable")
    return (_probability(favorable) and _probability(unfavorable)
            and favorable + unfavorable <= 1 and isclose(favorable - unfavorable, .06)
            and type(row.get("effective_clusters")) in (int, float)
            and isfinite(row["effective_clusters"]) and row["effective_clusters"] >= 2
            and _probability(row.get("clear_probability")))


def _precision_supported(precision, receipt):
    """Check a reviewed external paired-design calculation against its planned use."""
    base, reduced = precision.get("baseline"), precision.get("reduced_support")
    method = receipt["interval"]["sampling_design"]
    return (set(precision) == _PRECISION_FIELDS and precision.get("review") == "approved" and precision.get("kind") in {"fixture", "operational"}
            and all(_receipt_digest(precision.get(key)) for key in _PRECISION_DIGESTS)
            and precision.get("method") in {"paired_design_simulation", "paired_design_analysis"}
            and method in _DESIGN_METHODS and precision.get("design_method") == method
            and precision.get("workload_attainable") is True
            and precision.get("target_probability") == .80 and precision.get("minimum_gain_pp") == 3.
            and precision.get("true_gain_pp") == 6. and _scenario(base) and _scenario(reduced)
            and base["clear_probability"] >= .80 and reduced["effective_clusters"] < base["effective_clusters"]
            and reduced["favorable"] != base["favorable"]
            and receipt.get("primary_zero_weight_replicates") == 0)


def _instant(value):
    stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
        raise ValueError("Expected a timezone-aware verification time")
    return stamp


def _verified_by(value, cutoff):
    try:
        return _instant(value) <= cutoff
    except (TypeError, ValueError):
        return False


def _ready(arm, precision, cutoff):
    return (arm.get("kind") == precision.get("kind")
            and all(_receipt_digest(arm.get(k)) for k in (
                "scorer_digest", "config_digest", "model_receipt_digest", "authority_scope_digest"))
            and all(_verified_by(arm.get(k), cutoff) for k in (
                "authority_verified_at", "model_verified_at")))


def _development_pairs(scores, measured, groups, *, replicates, seed, weighting):
    rows = []
    comparisons = {
        "original": {"cross_encoder", "listwise"},
        _DENSE_CONTROL: _ADAPTED_ARMS,
    }
    for comparator, challengers in comparisons.items():
        names = challengers & measured
        if comparator not in measured or not names:
            continue
        cases = scores.case_metrics.filter(pl.col("arm").is_in(sorted(names | {comparator})))
        intervals = paired_intervals(
            PanelScores(cases, scores.aggregates), comparator=comparator,
            cluster_by_case=groups, replicates=replicates, seed=seed,
        )
        rows.extend(intervals.filter(
            (pl.col("group") == "all") & (pl.col("weighting") == weighting)
        ).sort("arm", "metric").to_dicts())
    return rows


def freeze_shortlist_study(rule: ComparisonRule, development: PanelScores, *,
                          calibrations: Mapping[str, Calibration], groups: pl.DataFrame,
                          arms: Mapping[str, dict], precision: dict, selection_cutoff: datetime,
                          primary_weighting: str) -> dict:
    """Bind the prior exhaustive reference decision and select from ready matched arms."""
    cutoff = _instant(selection_cutoff)
    pins = validate_study_groups(groups)
    receipt = rule.receipt
    unknown = {"status": "pending", "reference": rule.comparator, "challenger": None}
    if (rule.status != "frozen" or rule.comparator != receipt["comparator"]
            or receipt["status"] != "frozen" or rule.operating_point != _TARGET
            or receipt["operating_point"] != asdict(_TARGET)
            or set(receipt["arms"]) != _REFERENCES):
        return {**unknown, "pending_reasons": ["missing_frozen_stage4_reference"]}
    if (primary_weighting != "population" or receipt["primary_weighting"] != primary_weighting
            or receipt["precision"]["basis_digest"] != metadata_digest(precision)
            or not _precision_supported(precision, receipt)
            or not _verified_by(precision.get("reviewed_at"), cutoff)):
        return {**unknown, "pending_reasons": ["unsupported_precision"]}
    if (precision.get("group_pins_digest") != metadata_digest(pins)
            or any(pin["weight_digest"] is None for pin in pins.values())
            or pins["calibration"]["calibration_weight_digest"] != receipt["calibration"]["weight_digest"]
            or pins["estimation"]["weight_digest"] != receipt["estimation_weight_digest"]):
        return {**unknown, "pending_reasons": ["unmatched_precision_allocation"]}
    final = _split(groups, "final").sort("case_id")
    draws = receipt["interval"]["bootstrap_draws"]
    if precision["design_method"] == "bootstrap_replicate_weights":
        if final.schema.get("replicate_weights", pl.Null).base_type() not in (pl.List, pl.Array):
            return {**unknown, "pending_reasons": ["unsupported_final_design"]}
        first = final["replicate_weights"][0]
        draws = len(first) if first is not None else 0
    design = _sampling_design(final, set(final["case_id"]), final["inclusion_probability"].to_numpy(), draws)
    if (not design.explicit or design.reason or design.method != precision["design_method"] or draws < 2
            or precision["baseline"]["effective_clusters"] > pins["final"]["clusters"]):
        return {**unknown, "pending_reasons": ["unsupported_final_design"]}
    original = arms.get("original", {})
    if (not _ready(original, precision, cutoff)
            or original.get("reference_digest") != receipt["reference_digest"]
            or original.get("stage4_arm") != rule.comparator):
        return {**unknown, "pending_reasons": ["unverified_reference_alias"]}
    estimate = _split(groups, "estimation")
    seed = receipt["interval"]["seed"]
    if development.case_metrics.is_empty() or not {"track", "arm"} <= set(development.case_metrics.columns):
        return {**unknown, "pending_reasons": ["missing_adjudicated_panel"]}
    if development.aggregates.is_empty() or "arm" not in development.aggregates:
        return {**unknown, "pending_reasons": ["missing_development_aggregates"]}
    pool = {}
    measured = set(development.case_metrics.filter(pl.col("track") == "adjudicated")["arm"])
    for name, arm in arms.items():
        if name not in measured or not _ready(arm, precision, cutoff):
            continue
        calibration = calibrations.get(name)
        if (calibration is None or calibration.target != _TARGET or calibration.weighting != primary_weighting
                or calibration.split_digest != pins["calibration"]["split_digest"]
                or calibration.weight_digest != receipt["calibration"]["weight_digest"]
                or name not in {settings.arm for settings in calibration.arms}):
            continue
        pool[name] = calibration
    selected_rows = pl.col("arm").is_in(list(pool))
    development = PanelScores(development.case_metrics.filter(selected_rows), development.aggregates.filter(selected_rows))
    evidence, issues = _split_evidence(development, estimate, None, _TARGET, primary_weighting, seed)
    if (issues or any(receipt.get(k) != v for k, v in evidence.items())
            or pins["calibration"]["split_digest"] != receipt["calibration"]["split_digest"]):
        return {**unknown, "pending_reasons": issues or ["development_split_or_design_mismatch"]}
    evaluated = {}
    for name, calibration in pool.items():
        cells, _ = _eligible_arms(development.aggregates, primary_weighting, _TARGET, calibration)
        if name in cells:
            evaluated[name] = cells[name]
    if (evaluated.get("original") != receipt["arms"][rule.comparator]
            or reference_replay_digest(development, "original") != receipt.get("reference_replay_digest")):
        return {**unknown, "pending_reasons": ["reference_replay_mismatch"]}
    if _DENSE_CONTROL not in evaluated:
        for name in _ADAPTED_ARMS & evaluated.keys():
            evaluated[name]["ineligible_reasons"].append("missing_matched_frozen_control")
    development_results = {
        "evaluations": evaluated,
        "development_pairs": _development_pairs(
            development, set(evaluated), estimate, replicates=evidence["estimation_design_replicates"],
            seed=seed, weighting=primary_weighting,
        ),
    }
    eligible = [name for name, cell in evaluated.items()
                if name not in ("original", _DENSE_CONTROL) and not cell["ineligible_reasons"]]
    if not eligible:
        return {**unknown, **development_results, "pending_reasons": ["no_eligible_challenger"]}
    winner = min(eligible, key=lambda name: (-evaluated[name][_PRIMARY_METRIC], name))
    result = {"status": "frozen", "pending_reasons": [], "reference": rule.comparator, "alias": "original",
              "challenger": winner, "group_pins": pins, "stage4_rule_digest": rule.digest,
              "precision": precision, "primary_weighting": primary_weighting, "interval": {**receipt["interval"], "bootstrap_draws": draws},
              "selection_cutoff": cutoff.isoformat(), **development_results,
              "arm_pins": {name: {k: arms[name][k] for k in _ARM_FIELDS}
                           for name in ("original", winner)},
              "reference_digest": receipt["reference_digest"],
              "operating_point": asdict(_TARGET)}
    return {**result, "freeze_digest": metadata_digest(result)}


def decide_shortlist(study: dict, scores: PanelScores, *, groups: pl.DataFrame, seed: int) -> dict:
    """Apply the frozen challenger guardrails to the paired final panel."""
    pending = {"decision": "pending", "gain_pp": None, "lower_pp": None, "upper_pp": None}
    if study.get("status") != "frozen":
        return {**pending, "pending_reasons": study.get("pending_reasons", ["study_pending"])}
    if metadata_digest({k: v for k, v in study.items() if k != "freeze_digest"}) != study["freeze_digest"]:
        raise ValueError("Study freeze digest mismatch")
    if "split" in groups and set(groups["split"]) != {"final"}:
        raise ValueError("Expected only final group assignments")
    if _split_pin(groups) != study["group_pins"]["final"] or seed != study["interval"]["seed"]:
        raise ValueError("Final scope or seed differs from freeze")
    names = {"original", study["challenger"]}
    frame = scores.case_metrics
    evidence, issues = _split_evidence(scores, groups, None, _TARGET, study["primary_weighting"], seed)
    if (issues or set(frame["arm"]) != names or set(frame["track"]) != {"adjudicated"}
            or evidence.get("primary_zero_weight_replicates") != 0
            or evidence.get("estimation_design_method") != study["interval"]["sampling_design"]
            or evidence.get("estimation_design_replicates") != study["interval"]["bootstrap_draws"]):
        return {**pending, "pending_reasons": issues or ["unsupported_final_panel"]}
    if evidence.get("estimation_weight_digest") != study["group_pins"]["final"]["weight_digest"]:
        return {**pending, "pending_reasons": ["final_weight_mismatch"]}
    weighting = study["primary_weighting"]
    intervals = paired_intervals(scores, comparator="original", cluster_by_case=groups,
                                 replicates=evidence["estimation_design_replicates"], seed=seed)
    primary = intervals.filter((pl.col("group") == "all") & (pl.col("weighting") == weighting)
                               & (pl.col("metric") == _PRIMARY_METRIC))
    if primary.height != 1:
        return {**pending, "pending_reasons": ["missing_primary_interval"]}
    row = primary.row(0, named=True)
    if (row["reason"] is not None or row["paired_count"] != row["arm_count"]
            or row["paired_count"] != row["comparator_count"]
            or row["arm_denominator"] != row["comparator_denominator"]):
        return {**pending, "pending_reasons": [row["reason"] or "unmatched_primary_denominator"]}
    guardrails = {}
    for name in sorted(names):
        cells = scores.aggregates.filter((pl.col("arm") == name) & (pl.col("track") == "adjudicated")
                                         & (pl.col("group") == "all") & (pl.col("weighting") == weighting))
        guardrails[name] = {}
        for metric in ("referrals_per_100", "accepted_error"):
            value = cells.filter((pl.col("metric") == metric) & (pl.col("denominator") > 0))
            guardrails[name][metric] = value["estimate"][0] if value.height == 1 else None
    lower, upper = row["lower"] * 100, row["upper"] * 100
    rule = ComparisonRule("frozen", _TARGET, study["reference"], (), "{}")
    selected = guardrails[study["challenger"]]
    decision = classify_comparison(rule, gain_interval_pp=(lower, upper), accepted_error=selected["accepted_error"],
                                   realized_referrals_per_100=selected["referrals_per_100"])
    return {"decision": decision, "kind": study["precision"]["kind"], "gain_pp": row["estimate"] * 100,
            "lower_pp": lower, "upper_pp": upper, "guardrails": guardrails, "reference": study["reference"],
            "challenger": study["challenger"], "freeze_digest": study["freeze_digest"],
            **{k: row[k] for k in ("paired_count", "cluster_count", "arm_denominator", "comparator_denominator",
                                   "favorable_count", "unfavorable_count", "favorable_weight", "unfavorable_weight")}}
