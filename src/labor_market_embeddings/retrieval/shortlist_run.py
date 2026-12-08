"""Execute the Stage 5 public authored-query preflight."""

import hashlib
import shutil
import tempfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path, PurePosixPath
from time import perf_counter
from zipfile import ZipFile

import polars as pl

from .adapt import fit_adapted_encoder, load_adapted_encoder, validate_recipe
from .admission import FILED_MEMBERS, _digest, _filename, metadata_digest
from .decision import (
    ArmCalibration,
    Calibration,
    OperatingPoint,
    apply_calibration,
    calibrate_actions,
    freeze_comparison,
)
from .references import RankBatch, ReferenceSet, rank_dense_arm
from .rerank import _PINS, PairScorer, _validate_config, load_pair_scorer, rerank
from .run import (
    _ADJ,
    _DESIGN,
    _FIXTURES,
    _STRATA,
    _actual_keys,
    _artifact,
    _column_map,
    _normalization,
    _normalize,
    _project,
    _publish_run,
    _rank_subset,
    _write_json,
)
from .scorecard import _metrics, score_panel
from .shortlist import BoundedArm, score_shortlists, take_candidates
from .shortlist_admission import _INDEPENDENT, authorize_shortlist_read
from .shortlist_study import _split_pin, decide_shortlist, freeze_shortlist_study


def run_shortlist_preflight(
    references: ReferenceSet,
    config: dict,
    *,
    scorer: PairScorer,
    out: Path,
) -> Path:
    """Measure the three matched orders on the Stage 4 authored queries."""
    started = perf_counter()
    queries = pl.DataFrame(_FIXTURES, orient="row", schema={"case_id": pl.String, "description": pl.String})
    ranked = references.rank(queries)
    candidates = take_candidates(ranked, references.manifest, arm="bm25", scorer_digest=references.digest)
    reference_seconds = perf_counter() - started
    arms = rerank(queries, candidates, references.manifest, score_pairs=scorer, config=config)
    receipt = {
        "fixture": True,
        "purpose": "public_authored_query_preflight",
        "input_reference": "bm25",
        "queries_digest": metadata_digest({"queries": _FIXTURES}),
        "reference_digest": references.digest,
        "candidate_digest": references.manifest.digest,
        "candidate_list_digest": candidates.digest,
        "inputs": candidates.inputs.to_dicts(),
        "model_tuning_trials": config["model_tuning_trials"],
        "arms": {},
    }
    for arm in arms:
        receipt["arms"][arm.arm] = {
            "rankings": arm.ranked.rankings.to_dicts(),
            "query_status": arm.ranked.query_status.to_dicts(),
            "scorer": {key: val for key, val in arm.receipt.items() if key != "runtime"},
        }
    receipt["status"] = "complete"
    receipt["semantic_digest"] = metadata_digest(receipt)
    for arm in arms:
        runtime = arm.receipt["runtime"]
        receipt["arms"][arm.arm]["runtime"] = {
            **runtime,
            "full_pipeline_seconds": reference_seconds + runtime["added_reranking_seconds"],
        }
    receipt["reference_runtime"] = ranked.telemetry
    receipt["elapsed_seconds"] = perf_counter() - started
    out.mkdir(parents=True, exist_ok=True)
    path = out / "shortlist-preflight.json"
    _write_json(path, receipt)
    return path


_TARGET = OperatingPoint(20, 5, 30.0, 3.0, 0.10)
_DEPTHS = {"input_depth": 20, "display_depth": 5}
_MATCHED = {"original", "cross_encoder", "listwise"}


def _arm_identity(config, reference, digest, name):
    scorer = {
        **_PINS,
        "candidate_digest": config["candidate_digest"],
        "reference_arm": reference,
        "reference_scorer_digest": digest,
        "scorer_backend": "local_checkpoint",
        "arm": name,
    }
    return metadata_digest(scorer)


def _dense_identity(name, config, digest, endpoint):
    return metadata_digest(
        {
            "arm": name,
            "candidate_digest": config["candidate_digest"],
            "reference_digest": digest,
            "checkpoint_digest": endpoint,
            "order": "own-first-stage-original",
            "input_depth": 20,
        }
    )


def _verify_arm_receipts(freeze, config, permit):
    reference = freeze["reference_arm"]
    if reference not in {"bm25", "char_trigram", "frozen_dense", "fusion"}:
        raise ValueError("Unknown shortlist reference")
    names = set(freeze["arms"])
    adapted = freeze.get("adapted_models", {})
    if (
        not set(adapted) <= {"adapted_synthetic", "adapted_independent"}
        or not set(adapted) <= names
        or (adapted and "frozen_dense_control" not in names and permit.purpose != "final")
    ):
        raise ValueError("Adaptation requires its named matched frozen control")
    if "original" not in names or not names <= _MATCHED | {"frozen_dense_control"} | set(adapted):
        raise ValueError("Unknown shortlist scorer")
    for name, arm in freeze["arms"].items():
        pin = _arm_identity(config, reference, permit.reference_digest, name)
        model = freeze["model_receipts"][name]
        scope = freeze["scorer_authorities"][name]
        expected_model = config["model"]
        if name in adapted or name == "frozen_dense_control":
            expected_model = config["adaptation"]
            checkpoint = permit.reference_digest
            if name in adapted:
                endpoint = adapted[name]
                receipt = endpoint["receipt"]
                checkpoint = _digest(receipt["checkpoint_digest"])
                if (
                    receipt["candidate_digest"] != config["candidate_digest"]
                    or receipt["recipe"] != expected_model
                    or receipt["status"] != "complete"
                    or endpoint["member"] not in permit.members
                    or permit.projection[endpoint["member"]] != ("checkpoint",)
                    or scope["fit_receipt_digest"] != metadata_digest(receipt)
                    or scope["archive_digest"] != permit.members[endpoint["member"]]
                    or scope["fit_role"]
                    not in ({"R-SYN-FIT"} if name == "adapted_synthetic" else _INDEPENDENT)
                ):
                    raise ValueError("Adapted endpoint does not match the admitted fitting assignment")
                _digest(scope["fit_admission_digest"])
            pin = _dense_identity(name, config, permit.reference_digest, checkpoint)
        if (
            arm["scorer_digest"] != pin
            or arm["config_digest"] != metadata_digest(config)
            or arm["model_receipt_digest"] != metadata_digest(model)
            or arm["authority_scope_digest"] != metadata_digest(scope)
            or model["model"] != expected_model
            or model["scorer_digest"] != pin
            or scope["consumer"] != permit.consumer
            or scope["scorer_digest"] != pin
            or scope["revision"] != permit.revision
            or arm["kind"] != freeze["kind"]
            or scope["status"] != "admitted"
        ):
            raise ValueError("Scorer identity or authority differs from frozen receipt")
        if permit.purpose not in scope["purposes"] or scope["kind"] != freeze["kind"]:
            raise ValueError("Scorer lacks authority for this panel")
    if permit.purpose == "final":
        study = freeze["study"]
        if (
            reference != study["reference"]
            or names != {"original", study["challenger"]}
            or study["reference_digest"] != permit.reference_digest
            or freeze["arms"] != study["arm_pins"]
            or study["precision"]["kind"] != freeze["kind"]
            or study["precision"]["group_pins_digest"] != metadata_digest(study["group_pins"])
        ):
            raise ValueError("Final scorers differ from the prior selection")


def _score_policy(admission, freeze, permit):
    policy = freeze["output_policy"]
    if policy != admission["output_policy"] or set(policy) != set(permit.allowed_outputs):
        raise ValueError("Aggregate output inventory does not match assignment")
    allowed = {"scorecard.json"}
    if permit.purpose in {"development", "final"}:
        allowed.add("study.json" if permit.purpose == "development" else "decision.json")
    if set(policy) != allowed:
        raise ValueError("Unsupported output inventory")
    for name, terms in policy.items():
        if (
            type(terms["minimum_cell_size"]) is not int
            or terms["minimum_cell_size"] < 1
            or terms["suppression"] != "withhold_entire_artifact"
        ):
            raise ValueError("Invalid suppression scope")
        if name == "scorecard.json":
            if (
                set(terms) != {"metrics", "groups", "weightings", "minimum_cell_size", "suppression"}
                or not terms["metrics"]
                or not set(terms["metrics"]) <= set(_metrics(permit.track, bounded=True))
                or not terms["groups"]
                or not terms["weightings"]
                or not set(terms["weightings"]) <= {"population", "pair", "record", "phrase"}
            ):
                raise ValueError("Unsupported aggregate metrics or weights")
        elif terms.get("schema") != name[:-5] + "-v1" or set(terms) != {
            "schema",
            "minimum_cell_size",
            "suppression",
        }:
            raise ValueError("Unsupported study output contract")
        elif name in permit.public_outputs:
            raise ValueError("Study and decision receipts require private destinations")
    return policy


def _matched(references, config, freeze, scorer, cases, batch=None, *, encoders=None):
    queries = cases.select("case_id", "description")
    batch = references.rank(queries) if batch is None else batch
    candidates = take_candidates(
        batch, references.manifest, arm=freeze["reference_arm"], scorer_digest=references.digest
    )
    measured = rerank(queries, candidates, references.manifest, score_pairs=scorer, config=config)
    arms = [arm for arm in measured if arm.arm in freeze["arms"]]
    for name in sorted(set(freeze["arms"]) - _MATCHED):
        endpoint = freeze.get("adapted_models", {}).get(name)
        if endpoint:
            dense = rank_dense_arm(
                queries,
                references.manifest,
                encoder=encoders[name],
                arm=name,
                batch_size=references.receipt["batch_size"],
            )
            source_arm = name
            checkpoint = endpoint["receipt"]["checkpoint_digest"]
        else:
            dense, source_arm, checkpoint = batch, "frozen_dense", references.digest
        pin = _dense_identity(name, config, references.digest, checkpoint)
        own = take_candidates(dense, references.manifest, arm=source_arm, scorer_digest=pin)
        ranked = RankBatch(
            own.inputs.with_columns(pl.lit(name).alias("arm")), own.query_status, dense.telemetry
        )
        arms.append(BoundedArm(name, own, ranked, {"scorer_digest": pin}))
    if any(arm.receipt["scorer_digest"] != freeze["arms"][arm.arm]["scorer_digest"] for arm in arms):
        raise ValueError("Measured scorer differs from its verified identity")
    return arms


def _groups_actual(cases, freeze, purpose):
    groups = pl.DataFrame(freeze["allocation"])
    for split in ("final",) if purpose == "final" else ("calibration", "estimation"):
        expected = groups.filter(pl.col("split") == split)
        actual = cases.filter(pl.col("split") == split)
        if _split_pin(expected) != _split_pin(actual):
            raise ValueError("Projected keys, groups or weights differ from the custodian allocation")
    return groups


def _development(cases, references, config, freeze, scorer, groups, encoders):
    cal = cases.filter(pl.col("split") == "calibration")
    est = cases.filter(pl.col("split") == "estimation")
    batch = references.rank(cases.select("case_id", "description"))
    batch_cal = _rank_subset(batch, cal["case_id"].to_list())
    batch_est = _rank_subset(batch, est["case_id"].to_list())
    weights = cal.with_columns((1.0 / pl.col("inclusion_probability")).alias("weight"))
    calibrated = calibrate_actions(batch_cal, weights, _TARGET, weighting="population")
    panel = score_panel(
        batch_est,
        est,
        references.manifest,
        track="adjudicated",
        **_DEPTHS,
        actions=apply_calibration(batch_est, calibrated),
    )
    precision = freeze["precision"]
    rule = freeze_comparison(
        panel,
        operating_point=_TARGET,
        supported_precision=True,
        reference_digest=references.digest,
        calibration=calibrated,
        estimate_groups=est,
        primary_weighting="population",
        precision_basis_digest=metadata_digest(precision),
        bootstrap_seed=freeze["seed"],
        pin_reference_replay=True,
    )
    if rule.status != "frozen" or rule.comparator != freeze["reference_arm"]:
        return None, {
            "status": "pending",
            "pending_reasons": list(rule.pending_reasons) or ["reference_mismatch"],
        }
    cal_arms = _matched(references, config, freeze, scorer, cal, batch_cal, encoders=encoders)
    arms = _matched(references, config, freeze, scorer, est, batch_est, encoders=encoders)
    fits = {
        arm.arm: calibrate_actions(arm.ranked, weights, _TARGET, weighting="population") for arm in cal_arms
    }
    bounded = score_shortlists(
        arms,
        est,
        references.manifest,
        track="adjudicated",
        actions=pl.concat([apply_calibration(arm.ranked, fits[arm.arm]) for arm in arms]),
    )
    metadata = {name: dict(arm) for name, arm in freeze["arms"].items()}
    metadata["original"].update(reference_digest=references.digest, stage4_arm=rule.comparator)
    study = freeze_shortlist_study(
        rule,
        bounded,
        calibrations=fits,
        groups=groups,
        arms=metadata,
        precision=precision,
        selection_cutoff=datetime.fromisoformat(freeze["selection_cutoff"]),
        primary_weighting="population",
    )
    return bounded, study


def _final(cases, references, config, freeze, scorer, groups, encoders):
    study = freeze["study"]
    calibration_groups = groups.filter(pl.col("split") == "calibration")
    pins = study["group_pins"]["calibration"]
    arms = _matched(references, config, freeze, scorer, cases, encoders=encoders)
    actions = []
    for arm in arms:
        cell = study["evaluations"][arm.arm]
        threshold = ArmCalibration(
            arm.arm,
            cell["threshold"],
            cell["calibration_referrals_per_100"],
            cell["calibration_deviation_per_100"],
        )
        calibrated = Calibration(
            _TARGET,
            (threshold,),
            "population",
            pins["split_digest"],
            pins["calibration_weight_digest"],
            frozenset(calibration_groups["case_id"]),
            frozenset(calibration_groups["cluster_id"]),
        )
        actions.append(apply_calibration(arm.ranked, calibrated))
    scores = score_shortlists(
        arms, cases, references.manifest, track="adjudicated", actions=pl.concat(actions)
    )
    decision = decide_shortlist(
        study, scores, groups=groups.filter(pl.col("split") == "final"), seed=study["interval"]["seed"]
    )
    return scores, decision


def _load_endpoints(streams, stage, freeze):
    encoders = {}
    for name, model in freeze.get("adapted_models", {}).items():
        receipt = model["receipt"]
        run = _filename(receipt["run_id"])
        expected = {f"{run}/receipt.json"} | {f"{run}/checkpoint/{p}" for p in receipt["checkpoint_files"]}
        with (
            tempfile.TemporaryDirectory(dir=stage.parent) as scratch,
            ZipFile(streams[model["member"]]) as archive,
        ):
            if len(archive.namelist()) != len(expected) or set(archive.namelist()) != expected:
                raise ValueError("Checkpoint inventory differs from admitted fit")
            for member in archive.infolist():
                path = PurePosixPath(member.filename)
                if path.is_absolute() or ".." in path.parts or str(path) != member.filename:
                    raise ValueError("Invalid checkpoint member")
                destination = Path(scratch) / path
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target)
            encoders[name] = load_adapted_encoder(Path(scratch), receipt, device=freeze["device"])
    return encoders


def _assess(streams, stage, mappings, permit, freeze, references, config, policies, scorer):
    encoders = _load_endpoints(streams, stage, freeze)
    cases = _normalize(streams, mappings, freeze["eligible_keys"], permit, freeze)
    reports = {}
    if permit.purpose == "filed":
        arms = _matched(references, config, freeze, scorer, cases, encoders=encoders)
        actions = pl.concat(
            [
                arm.ranked.query_status.select(
                    "case_id",
                    pl.lit(arm.arm).alias("arm"),
                    pl.lit("refer").alias("action"),
                    pl.lit(None, dtype=pl.String).alias("broader_code"),
                )
                for arm in arms
            ]
        )
        scores = score_shortlists(arms, cases, references.manifest, track="filed", actions=actions)
    else:
        groups = _groups_actual(cases, freeze, permit.purpose)
        if permit.purpose == "development":
            scores, reports["study.json"] = _development(
                cases, references, config, freeze, scorer, groups, encoders
            )
        else:
            scores, reports["decision.json"] = _final(
                cases, references, config, freeze, scorer, groups, encoders
            )
    score_terms = policies["scorecard.json"]
    report = (
        {"status": "suppressed"}
        if scores is None
        else _artifact(
            scores,
            score_terms,
            permit.track,
            _DEPTHS,
            arm_count=len(freeze["arms"]),
        )
    )
    for name in list(reports):
        # Study schemas contain nested cell and interval counts. Restrict complete private
        # receipts to explicit cell-size one authorization until complementary suppression exists.
        if policies[name]["minimum_cell_size"] != 1 or (
            scores is not None and report["status"] == "suppressed"
        ):
            reports[name] = {"status": "suppressed"}
    reports["scorecard.json"] = report
    return {name: _write_json(stage / name, body) for name, body in reports.items()}, {
        "track": permit.track,
        "eligible_count": cases.height,
        "candidate_digest": references.manifest.digest,
    }


def _fit_operation(streams, stage, permit, mappings, freeze, references, config):
    (member,) = permit.members
    cases = _project(streams[member], mappings[member], permit.partition, freeze["eligible_keys"])
    _actual_keys(cases, freeze["eligible_keys"])
    examples = cases.select(pl.col("case_id").alias("example_id"), "description", "code")
    corpus_digest = hashlib.sha256(examples.sort("example_id").write_json().encode()).hexdigest()
    if corpus_digest != freeze["corpus_digest"]:
        raise ValueError("Projected fit corpus differs from the frozen examples")
    with tempfile.TemporaryDirectory(dir=stage.parent) as scratch:
        root = Path(scratch)
        receipt = fit_adapted_encoder(
            examples, references.manifest, config=config, device=freeze["device"], out=root
        )
        archive = stage / "checkpoint.zip"
        with ZipFile(archive, "x") as bundle:
            for path in sorted((root / receipt["run_id"]).rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(root))
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"checkpoint.zip": digest, "receipt.json": _write_json(stage / "receipt.json", receipt)}, {
        "candidate_digest": references.manifest.digest,
        "source_role": permit.role,
        "checkpoint_digest": receipt["checkpoint_digest"],
    }


def run_shortlist_operation(
    references: ReferenceSet,
    config: dict,
    *,
    purpose: str,
    admission: dict,
    freeze: dict,
    source: Path,
    out: Path,
    run_id: str,
    operator: str,
) -> Path:
    """Resolve producer-approved metadata before the journaled opening of a protected projection."""
    permit = authorize_shortlist_read(admission, freeze, purpose=purpose, scorer_digest=references.digest)
    _filename(run_id)
    if (
        source.resolve() != permit.source_root
        or out.resolve() != permit.output_root
        or not operator.strip()
        or (out / run_id).exists()
        or (out / run_id).is_symlink()
        or permit.audit_root.stat().st_dev != out.stat().st_dev
        or any(
            a.is_relative_to(b)
            for a in (permit.source_root, permit.audit_root, permit.output_root)
            for b in (permit.source_root, permit.audit_root, permit.output_root)
            if a != b
        )
    ):
        raise ValueError("Invalid assigned source or destination")
    if permit.partition == "sealed" and run_id != admission["sole_run_id"]:
        raise ValueError("Sealed assignment names a different single-use run identifier")
    if (
        references.manifest.content_digest() != references.manifest.digest
        or references.manifest.digest != freeze["candidate_digest"]
        or config["candidate_digest"] != references.manifest.digest
        or freeze["config_digest"] != metadata_digest(config)
        or references.receipt["candidate_digest"] != references.manifest.digest
    ):
        raise ValueError("Candidate or model configuration differs from the freeze")
    if purpose in {"development", "final"} and freeze["operating_point"] != asdict(_TARGET):
        raise ValueError("Unsupported operating point or tolerance")
    if purpose == "fit":
        validate_recipe(config["adaptation"])
        if (
            freeze["objective_digest"] != metadata_digest(config["adaptation"])
            or set(permit.allowed_outputs) != {"receipt.json", "checkpoint.zip"}
            or permit.public_outputs
        ):
            raise ValueError("Invalid objective or private model output inventory")
        (member,) = permit.members
        mappings = {
            member: _column_map(admission, permit, member, {"case_id", "partition", "description", "code"})
        }

        def produce(streams, stage):
            return _fit_operation(streams, stage, permit, mappings, freeze, references, config)

        return _publish_run(permit, source, run_id, operator, permit.allowed_outputs, produce)
    _validate_config(config)
    _verify_arm_receipts(freeze, config, permit)
    policies = _score_policy(admission, freeze, permit)
    data_members = set(permit.members) - {v["member"] for v in freeze.get("adapted_models", {}).values()}
    if purpose == "filed":
        if data_members != FILED_MEMBERS:
            raise ValueError("Filed operation requires exactly the assigned historical projection")
        mappings = _normalization(admission, freeze, permit)
    else:
        (member,) = data_members
        required = _ADJ | {"split", "cluster_id", "design_method"}
        mappings = {
            member: _column_map(
                admission, permit, member, required, _DESIGN | _STRATA | {"exact_copy", "record_weight"}
            )
        }
        if purpose == "development":
            precision = freeze["precision"]
            if precision["kind"] != freeze["kind"]:
                raise ValueError("Inconsistent precision and assignment evidence kind")
            for key, pin in precision.items():
                if key.endswith("_digest") and key != "group_pins_digest":
                    if metadata_digest(freeze["precision_evidence"][key]) != pin:
                        raise ValueError("Prospective precision evidence pin mismatch")
    scorer = load_pair_scorer(config, device=freeze["device"])

    def produce(streams, stage):
        return _assess(streams, stage, mappings, permit, freeze, references, config, policies, scorer)

    return _publish_run(permit, source, run_id, operator, policies, produce)
