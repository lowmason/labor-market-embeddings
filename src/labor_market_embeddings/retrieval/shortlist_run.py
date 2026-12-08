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
from .admission import _digest, _filename, metadata_digest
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
    _FIXTURES,
    _actual_keys,
    _artifact,
    _normalize,
    _project,
    _publish_run,
    _write_json,
)
from .scorecard import score_panel
from .shortlist import BoundedArm, score_shortlists, take_candidates
from .shortlist_admission import _INDEPENDENT, _shortlist_contract
from .shortlist_study import (
    _precision_supported,
    _split_pin,
    _verified_by,
    decide_shortlist,
    freeze_shortlist_study,
    validate_study_groups,
)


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
_REFERENCE_ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")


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
    if reference not in _REFERENCE_ARMS:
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


def _rank_phase(references, cases, phases, phase, *, arms=_REFERENCE_ARMS):
    started = perf_counter()
    batch = references.rank(cases.select("case_id", "description"), arms=arms)
    seconds = perf_counter() - started
    if phases is not None:
        phases[phase] = {
            "reference_seconds": seconds,
            "reference_arms": list(arms),
            "arms": {},
            "reference_digest": references.digest,
            "reference_runtime": {
                key: batch.telemetry[key]
                for key in ("device", "batch_size", "elapsed_seconds", "query_truncation_count", "hardware")
                if key in batch.telemetry
            },
        }
    return batch


def _matched(references, config, freeze, scorer, cases, batch=None, *, encoders=None, phases=None, phase):
    queries = cases.select("case_id", "description")
    if batch is None:
        source_arms = [freeze["reference_arm"]]
        if "frozen_dense_control" in freeze["arms"] and "frozen_dense" not in source_arms:
            source_arms.append("frozen_dense")
        batch = _rank_phase(references, cases, phases, phase, arms=source_arms)
    started = perf_counter()
    candidates = take_candidates(
        batch, references.manifest, arm=freeze["reference_arm"], scorer_digest=references.digest
    )
    shortlist_seconds = perf_counter() - started
    names = tuple(name for name in ("original", "cross_encoder", "listwise") if name in freeze["arms"])
    original_started = perf_counter()
    if len(names) == 1:
        ranked = RankBatch(
            candidates.inputs.with_columns(pl.lit("original").alias("arm")),
            candidates.query_status,
            batch.telemetry,
        )
        pin = _arm_identity(config, freeze["reference_arm"], references.digest, "original")
        arms = [
            BoundedArm(
                "original",
                candidates,
                ranked,
                {
                    "scorer_digest": pin,
                    "runtime": {"output_assembly_seconds": perf_counter() - original_started},
                },
            )
        ]
    else:
        arms = list(
            rerank(
                queries,
                candidates,
                references.manifest,
                score_pairs=scorer,
                config=config,
                authorized_arms=names,
            )
        )
    if phases is not None:
        measured = phases[phase]
        for arm in arms:
            rt = arm.receipt.get("runtime", {})
            added = rt.get("added_reranking_seconds", 0.0)
            reference_only = arm.arm == "original"
            device_info = batch.telemetry if reference_only else rt
            measured["arms"][arm.arm] = {
                "scorer_digest": arm.receipt["scorer_digest"],
                "model": (config["model"] if arm.arm != "original" else freeze["reference_arm"]),
                "device": device_info.get("device", freeze["device"]),
                "batch_size": device_info.get("batch_size", references.receipt.get("batch_size")),
                "added_reranking_seconds": added,
                "full_pipeline_seconds": measured["reference_seconds"]
                + shortlist_seconds
                + added
                + (rt.get("output_assembly_seconds", 0.0) if reference_only else 0.0),
                **{
                    key: rt[key]
                    for key in ("pair_count", "pair_truncation_count", "scoring_seconds", "hardware")
                    if key in rt and arm.arm != "original"
                },
            }
    for name in sorted(set(freeze["arms"]) - _MATCHED):
        dense_started = perf_counter()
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
        if phases is not None:
            seconds = perf_counter() - dense_started
            phases[phase]["arms"][name] = {
                "model": config["adaptation"]["model"],
                "checkpoint_digest": checkpoint,
                "device": dense.telemetry.get("device", freeze["device"]),
                "batch_size": dense.telemetry.get("batch_size", references.receipt.get("batch_size")),
                "scorer_digest": pin,
                "added_reranking_seconds": 0.0,
                "full_pipeline_seconds": seconds
                if endpoint
                else phases[phase]["reference_seconds"] + seconds,
            }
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


def _development(cases, references, config, freeze, groups, phases, streams, stage):
    cal = cases.filter(pl.col("split") == "calibration")
    est = cases.filter(pl.col("split") == "estimation")
    batch_cal = _rank_phase(references, cal, phases, "calibration")
    batch_est = _rank_phase(references, est, phases, "estimation")
    weights = cal.with_columns((1.0 / pl.col("inclusion_probability")).alias("weight"))
    calibrated = calibrate_actions(
        batch_cal, weights, _TARGET, weighting="population", expected_arms=_REFERENCE_ARMS
    )
    panel = score_panel(
        batch_est,
        est,
        references.manifest,
        track="adjudicated",
        **_DEPTHS,
        actions=apply_calibration(batch_est, calibrated),
    )
    precision = freeze["precision"]
    cutoff = datetime.fromisoformat(freeze["selection_cutoff"])
    rule_options = dict(
        operating_point=_TARGET,
        reference_digest=references.digest,
        calibration=calibrated,
        estimate_groups=est,
        primary_weighting="population",
        precision_basis_digest=metadata_digest(precision),
        bootstrap_seed=freeze["seed"],
        pin_reference_replay=True,
    )
    rule = freeze_comparison(panel, supported_precision=True, **rule_options)
    if not (
        _precision_supported(precision, rule.receipt)
        and _verified_by(precision.get("reviewed_at"), cutoff)
        and precision["group_pins_digest"] == metadata_digest(validate_study_groups(groups))
    ):
        rule = freeze_comparison(panel, supported_precision=False, **rule_options)
    if rule.status != "frozen" or rule.comparator != freeze["reference_arm"]:
        return None, {
            "status": "pending",
            "pending_reasons": list(rule.pending_reasons) or ["reference_mismatch"],
            "reference_selection": rule.receipt,
        }, 0.0
    scorer, load_seconds = _load_pair_model(config, freeze)
    encoders = _load_endpoints(streams, stage, freeze)
    cal_arms = _matched(
        references,
        config,
        freeze,
        scorer,
        cal,
        batch_cal,
        encoders=encoders,
        phases=phases,
        phase="calibration",
    )
    arms = _matched(
        references,
        config,
        freeze,
        scorer,
        est,
        batch_est,
        encoders=encoders,
        phases=phases,
        phase="estimation",
    )
    fits = {
        arm.arm: calibrate_actions(arm.ranked, weights, _TARGET, weighting="population", arm=arm.arm)
        for arm in cal_arms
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
        selection_cutoff=cutoff,
        primary_weighting="population",
    )
    return bounded, study, load_seconds


def _final(cases, references, config, freeze, scorer, groups, encoders, phases):
    study = freeze["study"]
    calibration_groups = groups.filter(pl.col("split") == "calibration")
    pins = study["group_pins"]["calibration"]
    arms = _matched(
        references, config, freeze, scorer, cases, encoders=encoders, phases=phases, phase="final"
    )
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


def _load_pair_model(config, freeze):
    if not set(freeze["arms"]) & (_MATCHED - {"original"}):
        return None, 0.0
    started = perf_counter()
    scorer = load_pair_scorer(config, device=freeze["device"])
    return scorer, perf_counter() - started


def _assess(streams, stage, mappings, permit, freeze, references, config, policies, scorer, load_seconds):
    started = perf_counter()
    phases = {} if freeze.get("private_runtime", False) else None
    if permit.purpose != "development":
        encoders = _load_endpoints(streams, stage, freeze)
    cases = _normalize(streams, mappings, freeze["eligible_keys"], permit, freeze)
    reports = {}
    if permit.purpose == "filed":
        arms = _matched(
            references, config, freeze, scorer, cases, encoders=encoders, phases=phases, phase="filed"
        )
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
            scores, reports["study.json"], load_seconds = _development(
                cases, references, config, freeze, groups, phases, streams, stage
            )
        else:
            scores, reports["decision.json"] = _final(
                cases, references, config, freeze, scorer, groups, encoders, phases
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
            report["status"] == "suppressed"
            and (scores is not None or score_terms["minimum_cell_size"] != 1)
        ):
            reports[name] = {"status": "suppressed"}
    reports["scorecard.json"] = report
    elapsed = perf_counter() - started
    if permit.purpose != "development":
        elapsed += load_seconds
    audit = (
        {}
        if phases is None
        else {
            "runtime": {
                "phases": phases,
                "pair_model_load_seconds": load_seconds,
                "elapsed_seconds": elapsed,
            }
        }
    )
    return {name: _write_json(stage / name, body) for name, body in reports.items()}, {
        **audit,
        "track": permit.track,
        "eligible_count": cases.height,
        "candidate_digest": references.manifest.digest,
    }


def _fit_operation(streams, stage, permit, mappings, freeze, references, config):
    started = perf_counter()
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
    audit = {}
    if freeze.get("private_runtime", False):
        audit["runtime"] = {
            "phases": {
                "fit": {
                    "device": freeze["device"],
                    "model": config["adaptation"]["model"],
                    "batch_size": config["adaptation"]["batch_size"],
                    "elapsed_seconds": perf_counter() - started,
                    "fit_receipt_digest": metadata_digest(receipt),
                    **{
                        key: receipt[key]
                        for key in ("device_seconds", "updates", "tokens", "examples")
                        if key in receipt
                    },
                }
            }
        }
    return {"checkpoint.zip": digest, "receipt.json": _write_json(stage / "receipt.json", receipt)}, {
        **audit,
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
    permit, mappings, policies = _shortlist_contract(
        admission, freeze, purpose=purpose, scorer_digest=references.digest
    )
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
        if freeze["objective_digest"] != metadata_digest(config["adaptation"]):
            raise ValueError("Invalid objective or private model output inventory")

        def produce(streams, stage):
            return _fit_operation(streams, stage, permit, mappings, freeze, references, config)

        return _publish_run(permit, source, run_id, operator, permit.allowed_outputs, produce)
    _validate_config(config)
    _verify_arm_receipts(freeze, config, permit)
    scorer, load_seconds = (None, 0.0) if purpose == "development" else _load_pair_model(config, freeze)

    def produce(streams, stage):
        return _assess(
            streams, stage, mappings, permit, freeze, references, config, policies, scorer, load_seconds
        )

    return _publish_run(permit, source, run_id, operator, policies, produce)
