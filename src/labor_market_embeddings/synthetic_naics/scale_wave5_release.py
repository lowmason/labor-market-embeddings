"""Verify the independently reproduced Plan 9 pass and initial Wave 6 design."""

import io
import json
from pathlib import Path

import polars as pl

from . import scale_wave5
from .cli import _hash, _json
from .scale_design import validate_design
from .scale_release import _comparison, _digest, candidate_bytes
from .scale_resume import _owned_bytes

OPERATOR = "operator/plan9"
ASSEMBLY_SHA256 = "5b12a95cf67d3eb6bb6faddd807ee22b6ca1db09b2c5a620ec1c2baa77e17263"
COMPARISON_SHA256 = "d4a35939e229944ce29ff36701278008d248743692c177d5ae962e89bf6d92a0"
PARENT_COMPARISON_SHA256 = (
    "a36696270c7d0d59e9500b7f54d91ed74e303ca1b7513dd0456e7f5edbf4b30b"
)
COLD_REVIEW_SHA256 = "d55300eb6ec7231f2505f441dce517d3ba422de4ae678787d4347302592381cd"
WAVE6_DESIGN_SHA256 = "4a5578c05adb5852a31d9506073cf56b30a83344ff8402682f2b21ebfc793346"
WAVE6_AUDIT_SHA256 = "d683c39581c56df6cb21dbeb3adb68fb5bef76bd91e8056b90acbb3bc853a156"
WAVE6_CODE_COUNT = 100
COLD_REVIEWER = "cold_replay9"
COLD_CHECKS = (
    "byte_identical_replay",
    "preserved_history",
    "all_activity_witnesses",
    "zero_recurring_pairs",
    "quota_accounting",
    "complete_zero_census",
)


def _approved_bytes(root, filename, digest):
    if not _digest(digest):
        raise ValueError(f"Missing trusted approval for {filename}")
    return _owned_bytes(root, filename, digest)


def verify_clear_comparison(corpus, assembly, raw):
    """Check complete zero counts in all roles and both arms with the pinned method."""
    evidence = json.loads(raw)
    status, _ = _comparison(corpus, assembly, evidence)
    if status != "clear" or _json(evidence) != raw:
        raise ValueError("Census evidence must be canonical, complete, and zero")


def _proposal_payloads(source, corpus, report, parent_rates):
    parquet = io.BytesIO()
    corpus.write_parquet(parquet)
    payloads = {
        "corpus.parquet": parquet.getvalue(),
        "candidates.jsonl": candidate_bytes(corpus),
        "report.json": _json(report),
        "parent-rates.json": _json(parent_rates),
    }
    identity = {
        "schema_version": 1,
        "cohort_prepare_sha256": source.prepare_sha256,
        "cohort_request_sha256": source.request_digest,
        "parent_stop_sha256": scale_wave5.STOP_SHA,
        "parent_checkpoint_sha256": scale_wave5.CHECKPOINT_SHA,
        "activity_sha256": report["activity_sha256"],
        "corpus_sha256": _hash(payloads["corpus.parquet"]),
        "candidate_sha256": _hash(payloads["candidates.jsonl"]),
        "qualification_report_sha256": _hash(payloads["report.json"]),
        "parent_rates_sha256": _hash(payloads["parent-rates.json"]),
    }
    return {**payloads, "identity.json": _json(identity)}


def _verify_proposal(root, source):
    corpus, report, history = scale_wave5.build_selection(source)
    coverage = report["activity_coverage"]
    if (
        report["precomparison_pass"] is not True
        or set(coverage) != scale_wave5.HELD_CODES
        or any(entry["passes"] is not True for entry in coverage.values())
        or any(not coverage[code]["boundary"] for code in scale_wave5.BOUNDARY)
        or any(pair["status"] != "resolved" for pair in report["recurring_pairs"])
    ):
        raise ValueError(
            "Plan 9 selection requires every activity witness and closed pair"
        )
    parent_rates = source.parent_history.qualifications[-1]["wave_rates"]
    if (
        history.qualifications != source.parent_history.qualifications
        or history.evidence != source.parent_history.evidence
        or report["historical_wave_rates"] != parent_rates
    ):
        raise ValueError("Plan 9 selection changed the preserved qualification history")
    payloads = _proposal_payloads(source, corpus, report, parent_rates)
    hashes = {name: _hash(raw) for name, raw in payloads.items()}
    assembly = hashes["identity.json"]
    if assembly != ASSEMBLY_SHA256:
        raise ValueError(
            "Plan 9 selection differs from the independently replayed assembly"
        )
    for filename, digest in hashes.items():
        _owned_bytes(root, f"{OPERATOR}/proposal/{filename}", digest)
    raw = _owned_bytes(root, f"{OPERATOR}/proposal/comparison.json", COMPARISON_SHA256)
    verify_clear_comparison(corpus, assembly, raw)
    return {**hashes, "comparison.json": COMPARISON_SHA256}


def _verify_parent_comparison(root, source):
    checkpoint = (
        Path(scale_wave5.PARENT_NAME)
        / "operator/wave-5/cumulative"
        / scale_wave5.CHECKPOINT_SHA
    )
    frozen = _owned_bytes(
        root.parent, checkpoint / "comparison.json", PARENT_COMPARISON_SHA256
    )
    parent = _owned_bytes(
        root, f"{OPERATOR}/parent-comparison.json", PARENT_COMPARISON_SHA256
    )
    if parent != frozen:
        raise ValueError("Plan 9 parent counts differ from the frozen checkpoint")
    verify_clear_comparison(
        source.prior_corpus, json.loads(frozen)["assembly_sha256"], parent
    )


def _verify_cold_review(root, proposal):
    expected = {
        "schema_version": 1,
        "reviewer": COLD_REVIEWER,
        "approved": True,
        "assembly_sha256": ASSEMBLY_SHA256,
        "proposal_files": proposal,
        "parent_comparison_sha256": PARENT_COMPARISON_SHA256,
        "checks": dict.fromkeys(COLD_CHECKS, True),
    }
    raw = _approved_bytes(root, f"{OPERATOR}/cold-review.json", COLD_REVIEW_SHA256)
    if raw != _json(expected):
        raise ValueError("Cold review differs from the verified Plan 9 evidence")


def _verified_design(root, source):
    raw = _approved_bytes(root, f"{OPERATOR}/wave6-design.json", WAVE6_DESIGN_SHA256)
    approved = validate_design(
        source.manifest, source.references, json.loads(raw), wave=6
    )
    codes = source.manifest.filter(pl.col("wave") == 6)["code"].to_list()
    if raw != _json(approved) or len(codes) != WAVE6_CODE_COUNT:
        raise ValueError("Initial Wave 6 requires the full normalized manifest design")
    audit_raw = _approved_bytes(
        root, f"{OPERATOR}/wave6-design-audit.json", WAVE6_AUDIT_SHA256
    )
    audit = json.loads(audit_raw)
    designers = audit.get("designers")
    reviewer = audit.get("reviewer_id")
    if (
        not isinstance(designers, list)
        or len(designers) != 2
        or any(
            not isinstance(name, str) or not name.strip()
            for name in [*designers, reviewer]
        )
        or len({name.strip().casefold() for name in [*designers, reviewer]}) != 3
    ):
        raise ValueError("Wave 6 requires two designers and an independent reviewer")
    expected = {
        "schema_version": 1,
        "decision": "approved",
        "reviewer_id": reviewer,
        "designers": designers,
        "design_sha256": WAVE6_DESIGN_SHA256,
        "references_sha256": scale_wave5.REFERENCES_SHA,
        "manifest_sha256": scale_wave5.MANIFEST_SHA,
        "approved_codes": sorted(codes),
    }
    if audit_raw != _json(expected):
        raise ValueError("Wave 6 audit differs from the verified manifest design")
    return {code: approved[code] for code in codes}


def verified_release(root, source):
    """Return the canonical pass receipt and audited design after replay."""
    design = _verified_design(root, source)
    proposal = _verify_proposal(root, source)
    _verify_parent_comparison(root, source)
    _verify_cold_review(root, proposal)
    receipt = {
        "schema_version": 1,
        "stage": "wave5-requalification",
        "decision": "pass",
        "plan_sha256": scale_wave5.PLAN_SHA,
        "cohort_prepare_sha256": source.prepare_sha256,
        "cohort_request_sha256": source.request_digest,
        "parent_stop_sha256": scale_wave5.STOP_SHA,
        "parent_checkpoint_sha256": scale_wave5.CHECKPOINT_SHA,
        "assembly_sha256": ASSEMBLY_SHA256,
        "proposal_files": proposal,
        "parent_comparison_sha256": PARENT_COMPARISON_SHA256,
        "cold_review_sha256": COLD_REVIEW_SHA256,
        "wave6_design_sha256": WAVE6_DESIGN_SHA256,
        "wave6_design_audit_sha256": WAVE6_AUDIT_SHA256,
    }
    return receipt, design


def verify_release_artifacts(root, receipt):
    """Check the unlocked operator files against the current verified pass."""
    files = {
        **{
            f"proposal/{name}": digest
            for name, digest in receipt["proposal_files"].items()
        },
        "parent-comparison.json": receipt["parent_comparison_sha256"],
        "cold-review.json": receipt["cold_review_sha256"],
        "wave6-design.json": receipt["wave6_design_sha256"],
        "wave6-design-audit.json": receipt["wave6_design_audit_sha256"],
    }
    for filename, digest in files.items():
        _owned_bytes(root, f"{OPERATOR}/{filename}", digest)
