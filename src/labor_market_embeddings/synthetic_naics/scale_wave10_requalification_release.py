"""Rebuild and authenticate the bounded Wave 10 requalification."""

import io
import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release as release
from . import scale_review as review
from . import scale_wave10_requalification as source
from .cli import _hash, _json
from .scale_design import validate_design
from .scale_ledger import ReviewState, ScaleLedger, _dispatch, _generator_ids
from .scale_resume import _owned_bytes
from .scale_wave7_requalification import _receipt_files
from .scale_wave7_requalification_qualification import _publish_node
from .scale_wave8_requalification import _repeat_comparison
from .scale_wave10_opening import _signed_corpus

REPLAY_REVIEWER = "plan16-independent-replay"
REPLAY_INELIGIBLE = frozenset({"plan16-task3-implementer", "plan16-live-operator"})
REPLAY_SHA256 = "b4926273de390d014d4dc3b5c3c0bdeb903aa9ab6ecd6aeecc97b93eb27fffbd"
REPLAY_APPROVAL = "replay-approval.json"
REPLAY_CHECKS = (
    "immutable_stop_replayed",
    "independent_reviewer_eligible",
    "sealed_scope_and_cumulative_selection_replayed",
    "isolated_zero_comparison_reproduced",
)
PLAN_PATH = (
    Path(__file__).resolve().parents[3]
    / "specs/plans/16-synthetic-naics-2022-wave-10-requalification.md"
)
PASS_SHA256 = "75247fdd5935af2194fff10a1fa6bdd8ab3ec2a1711958660d0ee0e941ea1b28"
DESIGN_AUDIT_SHA256 = "26f4b4155de3528660c1a5dba1280b1b8dcaee6aee78a593e9495691689b5a88"
DESIGNERS = ("plan16-wave11-design-a", "plan16-wave11-design-b")
DESIGN_AUDITOR = "plan16-wave11-source-auditor"
WAVE11_INELIGIBLE = REPLAY_INELIGIBLE | {"plan16-task4-implementer"}
WAVE11_INITIAL = "wave11-initial"
WAVE11_CODES = 12
WAVE11_REQUESTS = 300
ASSEMBLY = "assembly"
QUALIFICATION = "qualification"
COMPARISON_HOLD = "comparison-hold"
SCOPED_PASS = "scoped-pass"

_HELD_QUALIFICATION = f"{source.QUALIFICATION}/receipt.json"
_HELD_RELEASE = f"{source.RELEASE_PATH}/receipt.json"
_HELD_CORPUS = f"{source.RELEASE_PATH}/corpus.parquet"
_HELD_REPORT = f"{source.RELEASE_PATH}/report.json"


def _authenticate_stop(stop):
    """Check the inputs of a previously replayed checkpoint against original pins."""
    root, pins = stop.artifact_root, source.PINS
    fixed = {path: _owned_bytes(root, path, sha) for path, sha in pins.items()}
    if (
        stop.input_sha256 != pins
        or stop.ledger.root != root / source.RUN
        or stop.assembly != root / source.ASSEMBLY_PATH
        or stop.release != root / source.RELEASE_PATH
        or stop.assembly_sha256 != source.ASSEMBLY
        or stop.comparison_sha256 != pins[f"{source.HANDOFF}/comparison.json"]
        or not stop.corpus.equals(pl.read_parquet(fixed[_HELD_CORPUS]))
        or _json(stop.report) != fixed[_HELD_REPORT]
        or not stop.manifest.equals(
            pl.read_parquet(fixed["scale-2022/manifest.parquet"])
        )
        or not stop.references.equals(
            pl.read_parquet(fixed["scale-2022/references.parquet"])
        )
        or not stop.manifest.equals(stop.ledger.manifest)
        or not stop.references.equals(stop.ledger.references)
        or _json(stop.ledger.config) != fixed["scale-2022/config.json"]
        or not stop.attempts.equals(
            pl.read_ndjson(fixed[source.SCREEN_PATH], infer_schema_length=None)
        )
    ):
        raise ValueError("Authenticated Wave 10 stop inputs changed")

    ledger = stop.ledger
    opening = ledger.opening
    previous, _ = _signed_corpus(
        root / source.execution.SOURCE, pins[source.PLAN15_PASS]
    )
    if not opening.corpus.equals(previous):
        raise ValueError("Signed predecessor inventory changed")
    history, terminal, attempts = source._read_history(ledger)
    prior = stop.review_history
    if (
        not attempts.equals(stop.attempts)
        or history.qualifications[-1] != stop.summary
        or (history.qualifications, history.evidence)
        != (prior.qualifications, prior.evidence)
        or (history.sequences, history.original_eligible)
        != (prior.sequences, prior.original_eligible)
        or not history.judged.equals(prior.judged)
        or not history.activities.equals(prior.activities)
    ):
        raise ValueError("Signed Wave 10 review or attempt history changed")
    source._check_terminal(stop.summary, terminal)
    source._check_attempts(ledger, attempts, history, stop.report)
    indexed = {row["example_id"]: row for row in stop.corpus.iter_rows(named=True)}
    if (
        source._protection(ledger, stop.corpus, stop.summary, history, indexed)
        != stop.protection
    ):
        raise ValueError("Signed Wave 10 protections changed")

    selected = release.select_corpus(
        attempts,
        history.judged,
        history.activities,
        stop.manifest,
        recurring_pairs=stop.summary["recurring_pairs"],
    )
    if (
        not opening.preserve_selection(selected).equals(stop.corpus)
        or _hash(release.candidate_bytes(stop.corpus))
        != pins[f"{source.ASSEMBLY_PATH}/candidates.jsonl"]
    ):
        raise ValueError("Ordinary selection changed")


def _target_evidence(stop, run, supplied):
    decision = source.verify_scope_decision(stop, run)
    evidence = source._qualify_target(stop, run, decision, existing_only=True)
    if evidence.status != "pass" or (supplied is not None and supplied != evidence):
        raise ValueError(
            "Cumulative selection requires authenticated passing target evidence"
        )
    return evidence


def _replacement(stop, evidence, crosswalk):
    attempt, judgment = evidence.attempt, evidence.judgment
    decision = evidence.decision
    displaced = evidence.displaced_id
    before = crosswalk.get(displaced, {})
    if (
        evidence.request_count != 1
        or not attempt
        or not judgment
        or displaced is None
        or displaced != decision.incumbent_id
        or displaced in stop.protected_ids
        or displaced in decision.source["witness_ids"]
        or not before
        or (before["code"], before["slot"], before["format"])
        != (source.TARGET_CODE, decision.slot, source.TARGET_FORMAT)
        or decision.slot not in source.REPLACEMENT_SLOTS
        or (attempt["code"], attempt["slot"], attempt["format"])
        != (before["code"], before["slot"], before["format"])
        or attempt["example_id"] in stop.attempts["example_id"]
        or attempt["wave"] != 10
        or attempt["round"] != 3
        or attempt["tranche"] != "plan16-requalification"
        or attempt["activity_id"] != decision.source["second_activity"]["id"]
        or attempt["activity_id"] == source.COMPONENT_LOADING
        or judgment["assigned_code"] != source.TARGET_CODE
        or judgment["outcome"] != "exact"
        or judgment["independent_exact"] is not True
        or judgment["needs_second_review"] is not True
        or not judgment["second_review_id"]
    ):
        raise ValueError("Expected one independently qualified same-slot replacement")
    audit = review._frame(
        [
            {
                "code": source.TARGET_CODE,
                "review_ids": [judgment["review_id"]],
                "boundary_review_ids": [],
                "independent_of_generation": True,
                "confirmed_activity_ids": [attempt["activity_id"]],
                "activity_sha256": attempt["activity_sha256"],
                "scope_exception": True,
            }
        ]
    )
    selected = release.select_corpus(
        review._frame([attempt]),
        review._frame([judgment], review.JUDGED_SCHEMA),
        audit,
        stop.manifest,
        recurring_pairs=[],
    )
    if selected.height != 1 or selected["example_id"].item() != attempt["example_id"]:
        raise ValueError("Replacement lacks exact row selection evidence")
    historical = {
        source.normalize(text) for text in stop.attempts["description"] if text
    }
    if (
        selected["description"].item()
        and source.normalize(selected["description"].item()) in historical
    ):
        raise ValueError("Replacement repeats a historical attempt")

    corpus = pl.concat(
        [stop.corpus.filter(pl.col("example_id") != displaced), selected]
    ).sort("code", "slot")
    custody = {
        "reason": "scope_replacement",
        "eligible_for_future_selection": False,
        "displaced_row": before,
        "new_example_id": attempt["example_id"],
        "target_qualification_sha256": evidence.receipt_sha256,
    }
    return corpus, custody


def _selection(stop, evidence):
    if (
        stop.attempts.height != source.ATTEMPT_COUNT
        or stop.attempts["example_id"].n_unique() != source.ATTEMPT_COUNT
    ):
        raise ValueError("Incomplete ordinary attempt history")
    target = {
        row["example_id"]: row
        for row in stop.corpus.filter(pl.col("code") == source.TARGET_CODE).iter_rows(
            named=True
        )
    }
    crosswalk = {row["example_id"]: row for row in evidence.crosswalk}
    if (
        set(crosswalk) != set(target)
        or len(evidence.crosswalk) != len(target)
        or any(
            proof["canonical_row_sha256"] != _hash(_json(target[eid]))
            or proof["operation_id"] != source.COMPONENT_LOADING
            for eid, proof in crosswalk.items()
        )
    ):
        raise ValueError("Scope clearance changed a retained canonical row")
    disposition = evidence.decision.disposition
    if disposition == "scope_exception":
        if evidence.request_count != 0 or any(
            item is not None
            for item in (evidence.attempt, evidence.judgment, evidence.displaced_id)
        ):
            raise ValueError("Scope exception cannot modify attempts or selection")
        corpus, custody = stop.corpus, None
    elif disposition == "second_activity":
        corpus, custody = _replacement(stop, evidence, target)
    else:
        raise ValueError("Scope decision remains held")

    retained = corpus.join(
        stop.corpus.select("example_id"), on="example_id", how="semi"
    )
    if (
        corpus.height != source.ADMITTED_COUNT
        or not retained.equals(
            stop.corpus.filter(pl.col("example_id") != evidence.displaced_id)
            if custody
            else stop.corpus
        )
        or not corpus.select("code", "slot", "format").equals(
            stop.corpus.select("code", "slot", "format")
        )
        or corpus.select("code", "slot").is_duplicated().any()
        or not stop.protected_ids <= set(corpus["example_id"])
    ):
        raise ValueError(
            "Cumulative selection changed protected rows or quota inventory"
        )
    source.check_protection(stop.protection, corpus)
    return corpus, custody


def _qualify_history(stop, corpus, evidence):
    held = stop.summary
    code = source.TARGET_CODE
    pairs = held["recurring_pairs"]
    if (
        held["decision"] != "stop"
        or held["pending_semantic_codes"] != [code]
        or held["exhausted_semantic_codes"] != [code]
        or held["deferred_semantic_codes"]
        or held["unrepairable_semantic_codes"]
        or held["failed_rate_waves"]
        or held["activity_coverage"][code]["passes"]
        or len(pairs) != source.RECURRING_PAIR_COUNT
        or any(pair["status"] != "resolved" for pair in pairs)
    ):
        raise ValueError("Held checkpoint cannot clear through the signed scope")
    history = stop.review_history
    attempts = stop.attempts
    judged = history.judged
    if evidence.attempt:
        attempts = pl.concat(
            [attempts, review._frame([evidence.attempt])], how="diagonal_relaxed"
        )
        judged = review._combine(judged, [evidence.judgment])
    _, reviewed = review._joined(attempts, judged)
    boundaries = {
        rid
        for audit in history.activities.iter_rows(named=True)
        for rid in audit["boundary_review_ids"]
    }
    replayed = review._pairs(
        reviewed.values(),
        boundaries,
        continuation_review_ids=stop.ledger.opening.fresh_reviews,
    )
    # Ordinary repair planning annotates the already resolved pairs after review replay.
    # Preserve those signed annotations in the scoped summary.
    repair_annotations = {"boundaries", "corrective_action", "unverified_boundaries"}
    signed_outcomes = [
        {key: value for key, value in pair.items() if key not in repair_annotations}
        for pair in pairs
    ]
    if replayed != signed_outcomes:
        raise ValueError("Global review history changed resolved recurring pairs")
    selected = {row["example_id"]: row for row in corpus.iter_rows(named=True)}
    by_review = {row["review_id"]: row for row in reviewed.values()}
    source._boundary_groups(replayed, by_review, selected)
    if attempts.height != source.ATTEMPT_COUNT + evidence.request_count:
        raise ValueError("Unexpected cumulative attempt count")
    occupied = set(corpus.select("code", "slot").iter_rows())
    opened = stop.manifest.filter(pl.col("wave") <= 10)
    quota = [
        {"code": c, "slot": slot}
        for c in sorted(opened["code"])
        for slot in release.SLOT_FORMAT
        if (c, slot) not in occupied
    ]
    if (
        opened.height != source.OPENED_COUNT
        or len(quota) != source.OPENED_GAPS
        or quota != held["quota_deficits"]
        or (stop.manifest.height - opened.height) * len(release.SLOT_FORMAT)
        != source.UNOPENED_SLOTS
    ):
        raise ValueError("Scope changed opened or unopened quota accounting")
    exception = evidence.decision.disposition == "scope_exception"
    coverage = {
        **held["activity_coverage"],
        code: {
            "confirmed_activity_ids": sorted(
                set(corpus.filter(pl.col("code") == code)["activity_id"])
            ),
            "scope_exception": exception,
            "passes": True,
        },
    }
    summary = {
        **held,
        "dispatch": source.TARGET_QUALIFICATION,
        "sequence": source.TERMINAL_SEQUENCE + 1,
        "decision": "pass",
        "activity_coverage": coverage,
        "pending_semantic_codes": [],
        "exhausted_semantic_codes": [],
        "resolution_examples": {
            rid: by_review[rid]["example_id"]
            for pair in pairs
            for ids in pair["resolution_review_ids"].values()
            for rid in ids
        },
        "repairs": [{**gap, "reason": "quota"} for gap in quota],
    }
    return opened, summary


def _held_review_history_digest(history):
    return _hash(
        _json(
            {
                "judged": _hash(
                    history.judged.sort("review_id").write_ndjson().encode()
                ),
                "activities": _hash(
                    history.activities.sort("code").write_ndjson().encode()
                ),
                "qualifications": history.qualifications,
                "evidence": history.evidence,
                "sequences": history.sequences,
                "original_eligible": sorted(history.original_eligible),
            }
        )
    )


def _attempt_history(stop, corpus, evidence, custody, wire, parquet):
    history = stop.review_history
    result = {
        "schema_version": 1,
        "held_attempt_count": source.ATTEMPT_COUNT,
        "attempt_count": source.ATTEMPT_COUNT + evidence.request_count,
        "attempt_history_path": source.SCREEN_PATH,
        "attempt_history_sha256": source.PINS[source.SCREEN_PATH],
        "held_review_history_sha256": _held_review_history_digest(history),
        "target_qualification_sha256": evidence.receipt_sha256,
        "opening_selection_sha256": _hash(wire),
        "opening_corpus_sha256": _hash(parquet),
        "protected_rows_sha256": _hash(_json(sorted(stop.protected_ids))),
        "admitted": corpus.height,
    }
    if custody:
        result.update(
            scoped_attempt_sha256=_hash(_json(evidence.attempt)),
            scoped_judgment_sha256=_hash(_json(evidence.judgment)),
            selection_exclusion_sha256=_hash(_json(custody)),
        )
    return result


def _assemble(stop, corpus, summary, evidence, custody):
    wire = release.candidate_bytes(corpus)
    buffer = io.BytesIO()
    corpus.rechunk().write_parquet(buffer)
    parquet = buffer.getvalue()
    continuation = _attempt_history(stop, corpus, evidence, custody, wire, parquet)
    parents = {
        "approved_plan": source.PLAN_SHA256,
        "held_release": source.PINS[_HELD_RELEASE],
        "held_qualification": source.PINS[_HELD_QUALIFICATION],
        "target_qualification": evidence.receipt_sha256,
        "scope_source": evidence.decision.source_sha256,
        "activity_audit": evidence.decision.audit_sha256,
    }
    files = {
        "corpus.parquet": parquet,
        "candidates.jsonl": wire,
        "continuation.json": _json(continuation),
        "selection-qualification.json": _json(summary),
    }
    if custody:
        files["selection-exclusion.json"] = _json(custody)
    identity = _json(
        {"parents": parents, "files": {k: _hash(v) for k, v in files.items()}}
    )
    assembly = _hash(identity)
    files["identity.json"] = identity
    files["comparison-template.json"] = _json(
        release.comparison_template(corpus, assembly)
    )
    return files, parents, assembly


def _aggregate_report(stop, opened, corpus, summary, scoped, comparison, assembly):
    report = release.coverage_report(
        corpus, opened, [summary], comparison, assembly_sha256=assembly
    )
    if (
        set(report["blocking_gates"]) != {"full_inventory", "quota_slots"}
        or report["by_code"]
        != [row for row in stop.report["by_code"] if row["code"] in set(opened["code"])]
        or report["format_counts"] != stop.report["format_counts"]
        or sum(entry["deficit"] for entry in report["deficits"]) != source.OPENED_GAPS
    ):
        raise ValueError("Cumulative qualification still has a non-quota hold")
    count = scoped.request_count
    counts = dict(stop.report["counts"])
    for key in (
        "attempted",
        "generated",
        "screened",
        "mechanically_eligible",
        "reviewed",
        "reconciled",
        "secondary_reviews",
        "retry_attempts",
    ):
        if count:
            counts[key] += count
    outcomes = dict(stop.report["review_outcomes"])
    outcomes["exact"] += count
    return {
        "schema_version": 1,
        "wave": 10,
        "decision": "pass",
        "status": "partial",
        "scope_disposition": scoped.decision.disposition,
        "scoped_requests": count,
        "opened_codes": opened.height,
        "opened_quota_gaps": source.OPENED_GAPS,
        "unopened_slots": source.UNOPENED_SLOTS,
        "full_quota_gaps": source.OPENED_GAPS + source.UNOPENED_SLOTS,
        "blocking_gates": report["blocking_gates"],
        "counts": counts,
        "review_outcomes": outcomes,
        "format_counts": report["format_counts"],
        "resolved_recurring_pairs": len(summary["recurring_pairs"]),
        "semantic_failures": 0,
        "fixed_rate_failures": 0,
        "first_round_sha256": _hash(_json(summary["first_round"])),
        "wave_rates_sha256": _hash(_json(summary["wave_rates"])),
        "assembly_sha256": assembly,
        "comparison_sha256": _hash(_json(comparison)),
        "comparison_status": "clear",
        "fitting_status": "out_of_scope",
        "query_column": "description",
    }


def _require_no_hold(run):
    if source._owned_path(run, COMPARISON_HOLD).exists():
        raise ValueError("Census comparison held")
    source._require_review_custody(run)


def _comparison(run, corpus, files, parents, assembly, *, fresh, existing_only):
    if fresh:
        if existing_only:
            candidate = source._owned_path(
                run, f"{QUALIFICATION}/comparison.json"
            ).read_bytes()
            _clear_comparison(corpus, assembly, candidate)
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for name in ("candidates.jsonl", "comparison-template.json"):
                (directory / name).write_bytes(files[name])
            output = directory / "comparison.json"
            _repeat_comparison(directory, output)
            raw = output.read_bytes()
    else:
        raw = source._owned_path(run, f"{QUALIFICATION}/comparison.json").read_bytes()
    status, comparison = _canonical_comparison(corpus, assembly, raw)
    if status == "issue" and fresh:
        # Independent replay may seal this hold while leaving all reviewed receipts intact.
        counts = {
            arm: comparison[arm]["match_counts"] for arm in ("baseline", "augmented")
        }
        _publish_node(
            run,
            COMPARISON_HOLD,
            {"counts.json": _json(counts), "status.json": _json({"decision": "hold"})},
            {**parents, "assembly_identity": assembly, "comparison": _hash(raw)},
        )
    if status != "clear":
        raise ValueError("Census comparison held")
    if fresh and existing_only and raw != candidate:
        raise ValueError("Fresh Census comparison differs from the sealed result")
    return raw, comparison


def _canonical_comparison(corpus, assembly, raw):
    comparison = json.loads(raw)
    status, _ = release._comparison(corpus, assembly, comparison)
    if _json(comparison) != raw:
        raise ValueError("Census comparison must be canonical")
    return status, comparison


def _clear_comparison(corpus, assembly, raw):
    if _canonical_comparison(corpus, assembly, raw)[0] != "clear":
        raise ValueError("Census comparison held")


def _qualify(stop, run, evidence, *, fresh, existing_only):
    _require_no_hold(run)
    corpus, custody = _selection(stop, evidence)
    opened, summary = _qualify_history(stop, corpus, evidence)
    files, parents, assembly = _assemble(stop, corpus, summary, evidence, custody)
    if existing_only:
        _publish_node(run, ASSEMBLY, files, parents, existing_only=True)
    raw, comparison = _comparison(
        run, corpus, files, parents, assembly, fresh=fresh, existing_only=existing_only
    )
    report = _aggregate_report(
        stop, opened, corpus, summary, evidence, comparison, assembly
    )
    receipt = _publish_node(run, ASSEMBLY, files, parents, existing_only=existing_only)
    _publish_node(
        run,
        QUALIFICATION,
        {"report.json": _json(report), "comparison.json": raw},
        {**parents, "assembly": receipt, "assembly_identity": assembly},
        existing_only=existing_only,
    )
    return run / QUALIFICATION / "receipt.json"


def qualify_selection(
    stop: source.Wave10Stop, run: Path, evidence: source.TargetEvidence
) -> Path:
    """Rebuild the protected selection and seal a fresh counts-only qualification."""
    root = source._scope_root(stop, run)
    with source._target_lock(root):
        _require_no_hold(root)
        _authenticate_stop(stop)
        verified = _target_evidence(stop, root, evidence)
        return _qualify(stop, root, verified, fresh=True, existing_only=False)


def _ordinary_review_roles(stop):
    roles = stop.ledger._prior_roles(stop.review_history.evidence)
    identities = set().union(*roles.values())
    for value in stop.attempts["generation_config"].drop_nulls().unique():
        identities.update(_generator_ids(json.loads(value)))
    identities.update(
        review._identity(value)
        for value in stop.review_history.activities["auditor_id"].drop_nulls().unique()
    )
    return identities


def _require_reviewer_id(reviewer_id):
    if reviewer_id != REPLAY_REVIEWER or reviewer_id in REPLAY_INELIGIBLE:
        raise ValueError("Eligible independent replay reviewer required")


def _require_reviewer(stop, run, evidence, reviewer_id):
    _require_reviewer_id(reviewer_id)
    participants = _ordinary_review_roles(stop)
    participants.update(
        review._identity(name)
        for name in (
            evidence.decision.source["reviewer_id"],
            evidence.decision.activity_audit["auditor_id"],
        )
    )
    if evidence.attempt:
        design, audit, roles = source._target_design(stop, run, evidence.decision)
        participants.update(
            review._identity(name)
            for name in [
                design["designer_id"],
                design["generator_id"],
                audit["auditor_id"],
                *roles.values(),
            ]
        )
    if reviewer_id in participants:
        raise ValueError("Replay reviewer overlaps a qualified evidence participant")


def _replay_packet(run, evidence, reviewer_id):
    assembly = source._owned_path(run, f"{ASSEMBLY}/receipt.json").read_bytes()
    qualification = source._owned_path(
        run, f"{QUALIFICATION}/receipt.json"
    ).read_bytes()
    nodes = {
        ASSEMBLY: json.loads(assembly),
        QUALIFICATION: json.loads(qualification),
    }
    files = {
        f"{ASSEMBLY}/receipt.json": _hash(assembly),
        f"{QUALIFICATION}/receipt.json": _hash(qualification),
        f"{source.TARGET_QUALIFICATION}/receipt.json": evidence.receipt_sha256,
    }
    for stage, node in nodes.items():
        files.update({f"{stage}/{name}": sha for name, sha in node["files"].items()})
    return {
        "schema_version": 1,
        "reviewer_id": reviewer_id,
        "decision": "pass",
        "approved_plan_sha256": source.PLAN_SHA256,
        "held_qualification_sha256": source.PINS[_HELD_QUALIFICATION],
        "assembly_sha256": nodes[QUALIFICATION]["parents"]["assembly_identity"],
        "checks": list(REPLAY_CHECKS),
        "files": files,
    }


def independent_replay(stop: source.Wave10Stop, run: Path, reviewer_id: str) -> dict:
    """Cold-replay the original stop and repeat the final comparison independently."""
    root = source._scope_root(stop, run)
    _require_reviewer_id(reviewer_id)
    _require_no_hold(root)
    verified = source.verify_wave10_stop(root.parent)
    return _independent_replay_verified(verified, root, reviewer_id)


def _independent_replay_verified(verified, run, reviewer_id):
    """Continue from a cold verification already performed in this reviewer process."""
    root = source._scope_root(verified, run)
    _require_reviewer_id(reviewer_id)
    with source._target_lock(root):
        _require_no_hold(root)
        _authenticate_stop(verified)
        evidence = _target_evidence(verified, root, None)
        _require_reviewer(verified, root, evidence, reviewer_id)
        _qualify(verified, root, evidence, fresh=True, existing_only=True)
        return _replay_packet(root, evidence, reviewer_id)


def scoped_pass(
    stop: source.Wave10Stop, run: Path, approval: bytes, *, existing_only=False
):
    """Require the exact reviewed replay approval before sealing or reopening a pass."""
    root = source._scope_root(stop, run)
    with source._target_lock(root):
        _require_no_hold(root)
        if not REPLAY_SHA256 or _hash(approval) != REPLAY_SHA256:
            raise ValueError("Replay approval is untrusted")
        _owned_bytes(root, REPLAY_APPROVAL, REPLAY_SHA256)
        _authenticate_stop(stop)
        evidence = _target_evidence(stop, root, None)
        _require_reviewer(stop, root, evidence, REPLAY_REVIEWER)
        _qualify(stop, root, evidence, fresh=False, existing_only=True)
        packet = _replay_packet(root, evidence, REPLAY_REVIEWER)
        if approval != _json(packet):
            raise ValueError(
                "Trusted replay approval differs from reconstructed selection"
            )
        _verify_or_seal_pass(root, packet, existing_only=existing_only)
        return root / SCOPED_PASS / "receipt.json"


def _verify_or_seal_pass(run, packet, *, existing_only):
    files = packet["files"]
    return _publish_node(
        run,
        SCOPED_PASS,
        {
            "status.json": _json(
                {"decision": "pass", "wave": 10, "fitting_status": "out_of_scope"}
            )
        },
        {
            "approved_plan": source.PLAN_SHA256,
            "replay": REPLAY_SHA256,
            "qualification": files[f"{QUALIFICATION}/receipt.json"],
            "assembly": files[f"{ASSEMBLY}/receipt.json"],
            "comparison": files[f"{QUALIFICATION}/comparison.json"],
            "continuation": files[f"{ASSEMBLY}/continuation.json"],
        },
        existing_only=existing_only,
    )


def _dispatch_root(run, replay_sha256, audit_sha256):
    if not all(
        release._digest(pin)
        for pin in (REPLAY_SHA256, PASS_SHA256, DESIGN_AUDIT_SHA256)
    ) or (replay_sha256, audit_sha256) != (REPLAY_SHA256, DESIGN_AUDIT_SHA256):
        raise ValueError(
            "Wave 11 requires independently pinned approvals and scoped pass"
        )
    root = Path(run).absolute()
    if root.name != source.RUN_NAME or root != root.resolve() or not root.is_dir():
        raise ValueError("Expected the canonical Wave 10 requalification run")
    _owned_bytes(PLAN_PATH.parent, PLAN_PATH.name, source.PLAN_SHA256)
    return root


def _signed_scope_participants(run, files):
    if not all(
        release._digest(pin)
        for pin in (source.SCOPE_SOURCE_SHA256, source.SCOPE_ACTIVITY_SHA256)
    ):
        raise ValueError("Missing trusted scope approval pins")
    source_record = source._scope_input(run, "source", source.SCOPE_SOURCE_SHA256)
    activity = source._scope_input(run, "activity-audit", source.SCOPE_ACTIVITY_SHA256)
    target, payloads = _receipt_files(
        run,
        source.TARGET_QUALIFICATION,
        files[f"{source.TARGET_QUALIFICATION}/receipt.json"],
    )
    disposition = source_record["disposition"]
    outcome = json.loads(payloads["outcome.json"])
    if (
        target["stage"] != source.TARGET_QUALIFICATION
        or outcome["status"] != "pass"
        or outcome["code"] != source.TARGET_CODE
        or outcome["disposition"] != disposition
        or any(
            target["parents"].get(key) != pin
            for key, pin in {
                "approved_plan": source.PLAN_SHA256,
                "scope_source": source.SCOPE_SOURCE_SHA256,
                "activity_audit": source.SCOPE_ACTIVITY_SHA256,
                "held_qualification": source.PINS[_HELD_QUALIFICATION],
                "held_corpus": source.PINS[_HELD_CORPUS],
            }.items()
        )
    ):
        raise ValueError("Scoped qualification does not authorize Wave 11")
    participants = {source_record["reviewer_id"], activity["auditor_id"]}
    if disposition == "scope_exception":
        if (
            outcome["reason"] != "scope_exception"
            or outcome["request_count"] != 0
            or any(
                source._owned_path(run, stage).exists()
                for stage in (
                    source.TARGET_REQUESTS,
                    source.TARGET_RESPONSE_COMMITMENT,
                    source.TARGET_RESPONSE,
                    *source.TARGET_DESCENDANTS[:-1],
                )
            )
        ):
            raise ValueError("Scope exception requires zero target attempts")
    elif disposition == "second_activity":
        # This branch independently verifies the complete single-attempt graph,
        # including blind packets that are not parents of its terminal receipt.
        stop = source.verify_wave10_stop(run.parent)
        evidence = _target_evidence(stop, run, None)
        if (
            evidence.receipt_sha256
            != files[f"{source.TARGET_QUALIFICATION}/receipt.json"]
        ):
            raise ValueError("Scoped replacement seal changed")
        design, audit, roles = source._target_design(stop, run, evidence.decision)
        participants.update(
            (
                design["designer_id"],
                design["generator_id"],
                audit["auditor_id"],
                *roles.values(),
            )
        )
    else:
        raise ValueError("Scoped qualification remains held")
    return outcome, {review._identity(name) for name in participants}


def _verified_replay(run):
    _require_reviewer_id(REPLAY_REVIEWER)
    raw = _owned_bytes(run, REPLAY_APPROVAL, REPLAY_SHA256)
    packet = json.loads(raw)
    files = packet["files"]
    if raw != _json(
        {
            "schema_version": 1,
            "reviewer_id": REPLAY_REVIEWER,
            "decision": "pass",
            "approved_plan_sha256": source.PLAN_SHA256,
            "held_qualification_sha256": source.PINS[_HELD_QUALIFICATION],
            "assembly_sha256": packet["assembly_sha256"],
            "checks": list(REPLAY_CHECKS),
            "files": files,
        }
    ):
        raise ValueError("Replay approval differs from the approved plan")
    if _verify_or_seal_pass(run, packet, existing_only=True) != PASS_SHA256:
        raise ValueError("Scoped pass differs from its trusted pin")
    nodes = {}
    payloads = {}
    bound = {
        f"{source.TARGET_QUALIFICATION}/receipt.json": files[
            f"{source.TARGET_QUALIFICATION}/receipt.json"
        ],
    }
    for stage in (ASSEMBLY, QUALIFICATION):
        path = f"{stage}/receipt.json"
        receipt, payload = _receipt_files(run, stage, files[path])
        nodes[stage] = receipt
        payloads.update({f"{stage}/{name}": data for name, data in payload.items()})
        bound[path] = files[path]
        bound.update({f"{stage}/{name}": sha for name, sha in receipt["files"].items()})
    if files != bound:
        raise ValueError("Replay approval does not bind the complete qualification")
    return packet, nodes, payloads


def _verified_continuation(packet, nodes, payloads, outcome):
    files = packet["files"]
    assembly = packet["assembly_sha256"]
    parents = {
        "approved_plan": source.PLAN_SHA256,
        "held_release": source.PINS[_HELD_RELEASE],
        "held_qualification": source.PINS[_HELD_QUALIFICATION],
        "target_qualification": files[f"{source.TARGET_QUALIFICATION}/receipt.json"],
        "scope_source": source.SCOPE_SOURCE_SHA256,
        "activity_audit": source.SCOPE_ACTIVITY_SHA256,
    }
    identity_files = {
        name: digest
        for name, digest in nodes[ASSEMBLY]["files"].items()
        if name not in {"identity.json", "comparison-template.json"}
    }
    if (
        nodes[ASSEMBLY]["stage"] != ASSEMBLY
        or nodes[ASSEMBLY]["parents"] != parents
        or nodes[QUALIFICATION]["stage"] != QUALIFICATION
        or nodes[QUALIFICATION]["parents"]
        != {
            **parents,
            "assembly": files[f"{ASSEMBLY}/receipt.json"],
            "assembly_identity": assembly,
        }
        or assembly != files[f"{ASSEMBLY}/identity.json"]
        or payloads[f"{ASSEMBLY}/identity.json"]
        != _json({"parents": parents, "files": identity_files})
    ):
        raise ValueError(
            "Scoped qualification, comparison and assembly linkage changed"
        )
    corpus = pl.read_parquet(payloads[f"{ASSEMBLY}/corpus.parquet"])
    _clear_comparison(corpus, assembly, payloads[f"{QUALIFICATION}/comparison.json"])
    continuation = json.loads(payloads[f"{ASSEMBLY}/continuation.json"])
    report = json.loads(payloads[f"{QUALIFICATION}/report.json"])
    summary = json.loads(payloads[f"{ASSEMBLY}/selection-qualification.json"])
    if (
        report["decision"] != "pass"
        or report["scope_disposition"] != outcome["disposition"]
        or report["scoped_requests"] != outcome["request_count"]
        or report["comparison_status"] != "clear"
        or report["assembly_sha256"] != assembly
        or report["comparison_sha256"] != files[f"{QUALIFICATION}/comparison.json"]
        or report["semantic_failures"] != 0
        or report["fixed_rate_failures"] != 0
        or report["opened_codes"] != source.OPENED_COUNT
        or report["opened_quota_gaps"] != source.OPENED_GAPS
        or report["unopened_slots"] != source.UNOPENED_SLOTS
        or summary["decision"] != "pass"
        or summary["dispatch"] != source.TARGET_QUALIFICATION
        or report["first_round_sha256"] != _hash(_json(summary["first_round"]))
        or report["wave_rates_sha256"] != _hash(_json(summary["wave_rates"]))
        or corpus.height != source.ADMITTED_COUNT
        or continuation["admitted"] != source.ADMITTED_COUNT
        or continuation["held_attempt_count"] != source.ATTEMPT_COUNT
        or continuation["attempt_count"]
        != source.ATTEMPT_COUNT + report["scoped_requests"]
        or continuation["attempt_history_path"] != source.SCREEN_PATH
        or continuation["attempt_history_sha256"] != source.PINS[source.SCREEN_PATH]
        or continuation["target_qualification_sha256"]
        != parents["target_qualification"]
        or continuation["opening_corpus_sha256"] != files[f"{ASSEMBLY}/corpus.parquet"]
        or continuation["opening_selection_sha256"]
        != files[f"{ASSEMBLY}/candidates.jsonl"]
        or payloads[f"{ASSEMBLY}/candidates.jsonl"] != release.candidate_bytes(corpus)
    ):
        raise ValueError("Scoped pass does not bind the qualifying continuation")


def _verify_ordinary_payloads(artifact_root):
    """Check the pinned ordinary receipt graph without rerunning the screen."""
    ordinary = artifact_root / source.RUN
    verified = {}
    prepared = set()

    def visit(key, pin):
        if key in verified:
            if verified[key] != pin:
                raise ValueError("Ordinary evidence receipt has conflicting pins")
            return
        receipt, _ = _receipt_files(ordinary, key, pin)
        verified[key] = pin
        if key == source.execution.INITIAL_KEY:
            return

        prepare_pin = receipt.get("prepare_sha256")
        if prepare_pin and prepare_pin not in prepared:
            preparation = json.loads(
                _owned_bytes(ordinary, "receipt.json", prepare_pin)
            )
            for filename, digest in preparation["files"].items():
                _owned_bytes(ordinary, filename, digest)
            prepared.add(prepare_pin)

        parents = receipt["parents"]
        stage, name = key.split("/", 1)
        if stage in review._FILES:
            parents = {f"{parent}/{name}": sha for parent, sha in parents.items()}
            parents[f"screens/{name}"] = receipt["screen_sha256"]
        for parent, sha in parents.items():
            visit(parent, sha)
        for path, sha in receipt.get("review_evidence", {}).items():
            if path == source.execution.OPENING_PROOF:
                _owned_bytes(ordinary, path, sha)
            else:
                visit(path.removesuffix("/receipt.json"), sha)

    for name in source.HELD_TRANCHES:
        for stage in ("requests", "qualifications"):
            key = f"{stage}/{name}"
            visit(key, source.PINS[f"{source.RUN}/{key}/receipt.json"])
    for key in (source.ASSEMBLY_PATH, source.RELEASE_PATH):
        _receipt_files(artifact_root, key, source.PINS[f"{key}/receipt.json"])

    predecessor = Path(source.PLAN15_PASS).parents[1]
    passed, _ = _receipt_files(
        artifact_root, f"{predecessor}/scoped-pass", source.PINS[source.PLAN15_PASS]
    )
    previous = artifact_root / predecessor
    _owned_bytes(previous, REPLAY_APPROVAL, passed["parents"]["replay"])
    qualification, _ = _receipt_files(
        previous, QUALIFICATION, passed["parents"]["qualification"]
    )
    _receipt_files(previous, ASSEMBLY, qualification["parents"]["assembly"])
    _receipt_files(
        previous,
        source.execution.SOURCE_INITIAL,
        source.PINS[f"{source.RUN}/{source.execution.INITIAL_KEY}/receipt.json"],
    )


def _dispatch_design(run, participants):
    raw = _owned_bytes(run, "operator/wave11-design-audit.json", DESIGN_AUDIT_SHA256)
    audit = json.loads(raw)
    if audit.get("run_dir") != str(run):
        raise ValueError("Wave 11 design audit names a different run directory")

    prepared = {}
    binding = {"pass_sha256": PASS_SHA256, "plan_sha256": source.PLAN_SHA256}
    prepared_paths = {
        "scale-2022/config.json": "config",
        "scale-2022/manifest.parquet": "manifest",
        "scale-2022/references.parquet": "references",
    }
    for path, pin in source.PINS.items():
        data = _owned_bytes(run.parent, path, pin)
        if name := prepared_paths.get(path):
            prepared[name] = data
            binding[f"{name}_sha256"] = pin
    manifest = pl.read_parquet(prepared["manifest"])
    references = pl.read_parquet(prepared["references"])
    codes = manifest.filter(pl.col("wave") == 11)["code"].to_list()
    if len(codes) != WAVE11_CODES or len(set(codes)) != WAVE11_CODES:
        raise ValueError("Invalid frozen Wave 11 code inventory")
    design_bytes = _owned_bytes(
        run, "operator/wave11-design.json", audit["design_sha256"]
    )
    design = validate_design(manifest, references, json.loads(design_bytes), wave=11)
    if design_bytes != _json(design):
        raise ValueError("Invalid canonical Wave 11 design")
    auditor = review._identity(audit["reviewer_id"])
    incompatible = participants | WAVE11_INELIGIBLE | {REPLAY_REVIEWER, *DESIGNERS}
    if auditor != DESIGN_AUDITOR or auditor in incompatible:
        raise ValueError("Independent Wave 11 design auditor required")
    binding["design_sha256"] = _hash(design_bytes)
    if raw != _json(
        {
            **binding,
            "schema_version": 1,
            "decision": "approved",
            "designers": list(DESIGNERS),
            "reviewer_id": auditor,
            "approved_codes": codes,
            "run_dir": str(run),
        }
    ):
        raise ValueError("Wave 11 design audit differs from the frozen release")
    return (
        (json.loads(prepared["config"]), references, manifest),
        codes,
        design,
        binding,
    )


def _initial_requests(run, files, prepared, codes, design, binding, *, reopen):
    binding.update(
        run=str(run),
        replay_sha256=REPLAY_SHA256,
        design_audit_sha256=DESIGN_AUDIT_SHA256,
        target_qualification_sha256=files[
            f"{source.TARGET_QUALIFICATION}/receipt.json"
        ],
        qualification_sha256=files[f"{QUALIFICATION}/receipt.json"],
        assembly_sha256=files[f"{ASSEMBLY}/receipt.json"],
        comparison_sha256=files[f"{QUALIFICATION}/comparison.json"],
        continuation_sha256=files[f"{ASSEMBLY}/continuation.json"],
        opening_corpus_sha256=files[f"{ASSEMBLY}/corpus.parquet"],
        opening_selection_sha256=files[f"{ASSEMBLY}/candidates.jsonl"],
    )
    ledger = ScaleLedger(run, (*prepared, _hash(_json(binding))))
    cohort = {code: design[code] for code in codes}
    metadata, payloads = ledger._request_contents(
        _dispatch(11, 1, "initial"),
        11,
        1,
        "initial",
        cohort,
        ledger._initial_slots(cohort),
        {},
        ReviewState(evidence=(), released_wave=11),
    )
    batches = metadata["batches"]
    if (
        metadata["attempted"] != WAVE11_REQUESTS
        or len(batches) != WAVE11_CODES
        or set(batches.values()) != set(codes)
    ):
        raise ValueError("Invalid Wave 11 request allocation")
    ordered_payloads = {name: payloads[name] for name in ("design.json", "slots.json")}
    for code in codes:
        name = f"{code}.jsonl"
        raw = payloads[name]
        rows = [json.loads(line) for line in raw.splitlines()]
        if [(row["slot"], row["format"]) for row in rows] != list(
            release.SLOT_FORMAT.items()
        ):
            raise ValueError("Invalid Wave 11 slot formats")
        ordered_payloads[name] = raw
    ordered_payloads["dispatch.json"] = _json(
        {**metadata, **binding, "manifest_order": codes}
    )
    _publish_node(run, WAVE11_INITIAL, ordered_payloads, binding, existing_only=reopen)
    return run / WAVE11_INITIAL / "receipt.json"


@contextmanager
def _verified_wave11_dispatch(run, replay_sha256, audit_sha256, *, reopen):
    """Authenticate the complete Plan 16 dispatch under its custodial lock."""
    root = _dispatch_root(run, replay_sha256, audit_sha256)
    with source._target_lock(root):
        _require_no_hold(root)
        if reopen:
            source._owned_path(root, f"{WAVE11_INITIAL}/receipt.json").stat()
        packet, nodes, payloads = _verified_replay(root)
        outcome, participants = _signed_scope_participants(root, packet["files"])
        _verified_continuation(packet, nodes, payloads, outcome)
        prepared, codes, design, binding = _dispatch_design(root, participants)
        _verify_ordinary_payloads(root.parent)
        receipt = _initial_requests(
            root, packet["files"], prepared, codes, design, binding, reopen=reopen
        )
        yield receipt, prepared, design, participants, outcome, payloads


def dispatch_wave11(
    run: Path, *, replay_sha256: str, audit_sha256: str, reopen: bool = False
) -> Path:
    """Export or reopen initial Wave 11 requests after a pinned scoped pass."""
    with _verified_wave11_dispatch(
        run, replay_sha256, audit_sha256, reopen=reopen
    ) as (receipt, *_):
        return receipt
