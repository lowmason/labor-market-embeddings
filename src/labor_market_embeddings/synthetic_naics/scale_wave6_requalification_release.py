"""Qualify the signed Wave 6 replacements and bind their independent counts-only replay."""

import io
import json
from dataclasses import replace

import polars as pl

from . import scale_wave5 as scoped
from . import scale_wave6_requalification as cohort
from .cli import _hash, _json
from .scale_ledger import _dump
from .scale_release import candidate_bytes, comparison_template
from .scale_requalification import REVIEW_STAGE_FILES, _owned_path, _verified_node
from .scale_resume import _owned_bytes
from .scale_review import _identity, _joined, _pairs
from .scale_wave5_release import verify_clear_comparison
from .screen import normalize

COLD_CHECKS = (
    "scoped_selection",
    "activity_witnesses",
    "recurring_pairs",
    "preserved_history",
    "quota_accounting",
    "byte_identical_proposal",
    "independent_zero_comparison",
)


def _check_inventory(root):
    """Reject extra files or parallel qualification nodes hidden from receipt traversal."""
    name = cohort.COHORT
    nodes = {
        "design-audits": (name, {"audit.json"}),
        "requests": (name, {"design.json", "slots.json", f"{cohort.HOMES}.jsonl"}),
        "responses": (
            f"{name}.{cohort.HOMES}",
            {"responses.jsonl", "candidates.jsonl"},
        ),
        "screens": (name, {"screened.jsonl"}),
        "requalification-activities": (name, {"decisions.json"}),
        **{
            stage: (name, files)
            for stage, files in REVIEW_STAGE_FILES.items()
            if stage != "qualifications"
        },
    }
    if {p.name for p in root.iterdir()} - (nodes.keys() | {"receipt.json"}):
        raise ValueError("Unexpected scoped cohort root inventory")
    for stage, (node, files) in nodes.items():
        directory = _owned_path(root, stage)
        if not directory.exists():
            continue
        if not directory.is_dir() or {p.name for p in directory.iterdir()} != {node}:
            raise ValueError(f"Unexpected {stage} node inventory")
        path = _owned_path(root, directory.relative_to(root) / node)
        if not path.is_dir() or {p.name for p in path.iterdir()} != files | {
            "receipt.json"
        }:
            raise ValueError(f"Unexpected {stage} payload inventory")
        for filename in files | {"receipt.json"}:
            if not _owned_path(root, path.relative_to(root) / filename).is_file():
                raise ValueError(f"Invalid {stage} payload inventory")


def _evidence(ledger, *, slots=None):
    _check_inventory(ledger.root)
    latest, evidence, judged = scoped._reconciled(ledger)
    full = ledger.read_full_screen()
    fresh = full.filter(pl.col("origin") == ledger.fresh_origin)
    slots = cohort.approved_slots() if slots is None else slots
    if fresh.select(*slots[0]).sort("slot").to_dicts() != slots:
        raise ValueError("Unexpected scoped fresh slots")
    if _hash(_dump(fresh)) != latest[1]["files"]["screened.jsonl"]:
        raise ValueError("Fresh attempts differ from the verified screen")
    return full, fresh, judged, evidence


def _packet(ledger, fresh, judged, evidence):
    indexed, reviewed = _joined(fresh, judged)
    eligible = {
        eid
        for eid, row in indexed.items()
        if row["active"] and row["mechanically_eligible"]
    }
    if reviewed.keys() != eligible:
        raise ValueError(
            "Activity review requires the locked labels for every eligible fresh row"
        )
    rows = []
    for row in sorted(indexed.values(), key=lambda r: r["slot"]):
        label = reviewed.get(row["example_id"], {})
        generated = row["response_status"] == "generated"
        rows.append(
            {
                **{
                    key: row[key]
                    for key in (
                        "example_id",
                        "code",
                        "slot",
                        "format",
                        "activity_id",
                        "description",
                        "activity_locators",
                        "alternative_code",
                        "distinguishing_fact",
                        "contrast_locators",
                        "batch_sha256",
                        "response_status",
                        "mechanically_eligible",
                        "rejection_reasons",
                    )
                },
                "description_sha256": _hash(row["description"].encode())
                if generated
                else None,
                "review_id": label.get("review_id"),
                "judgment_sha256": label.get("judgment_sha256"),
                "outcome": label.get("outcome"),
                "independent_exact": label.get("independent_exact", False),
                "needs_second_review": label.get("needs_second_review", False),
            }
        )
    return {
        "plan_sha256": cohort.PLAN_SHA,
        "design": ledger.design,
        "request_sha256": ledger.request_digest,
        "review_evidence": evidence,
        "rows": rows,
    }


def activity_packet(ledger):
    """Return every fresh attempt and its frozen screen and label lineage for the independent activity auditor."""
    with ledger._current_cohort() as current:
        _, fresh, judged, evidence = _evidence(current)
        return _packet(current, fresh, judged, evidence)


def _actors(ledger):
    actors = {
        _identity(ledger.preflight[key]) for key in ("reviewer_id", "designer_id")
    }
    return scoped._activity_actors(ledger, source_actors=actors)


def _activity_contents(ledger, submission, packet):
    metadata, files, decisions = scoped._activity_contents(
        ledger, submission, packet, actors=_actors(ledger), boundary_slot=25
    )
    for row in packet["rows"]:
        if decisions[row["example_id"]]["confirmed"] and (
            row["response_status"] != "generated" or not row["description"].strip()
        ):
            raise ValueError("Activity confirmation requires a generated description")
    return metadata, files, decisions


def publish_activity(ledger, submission):
    """Seal every fresh attempt's independent, packet-bound work and boundary decision."""
    with ledger._current_cohort() as current, current._publication_lock():
        _, fresh, judged, evidence = _evidence(current)
        packet = _packet(current, fresh, judged, evidence)
        metadata, files, _ = _activity_contents(current, submission, packet)
        return current._publish_node(cohort.ACTIVITY, metadata, files)


def _read_activity(ledger, packet):
    root = _owned_path(ledger.root, cohort.ACTIVITY)
    receipt = json.loads(_owned_path(root, "receipt.json").read_bytes())
    submitted = json.loads(
        _owned_bytes(root, "decisions.json", receipt["files"]["decisions.json"])
    )
    metadata, files, decisions = _activity_contents(ledger, submitted, packet)
    verified = _verified_node(ledger, cohort.ACTIVITY, metadata, files)
    return decisions, _hash(_json(verified)), _identity(submitted["auditor_id"])


def _coverage(ledger, corpus, reviewed, admitted, decisions):
    selected = {(r["code"], r["slot"]): r for r in corpus.iter_rows(named=True)}
    coverage = {}
    for code in cohort.TARGETS:
        retained = []
        boundaries = {}
        for witness in ledger.witnesses:
            if witness["code"] != code:
                continue
            key = code, witness["slot"]
            eid = witness["example_id"]
            row, label = selected.get(key), reviewed.get(eid)
            if (
                not row
                or not label
                or not (
                    row["example_id"] == eid
                    and label["active"]
                    and label["mechanically_eligible"]
                    and label["outcome"] == "exact"
                    and label["description_sha256"] == witness["description_sha256"]
                    and label["review_id"] == witness["review_id"]
                    and row["activity_id"] == witness["original_activity_id"]
                    and witness["reviewed_activity_id"] == "A"
                )
            ):
                continue
            retained.append(eid)
            if (
                key in cohort.BOUNDARIES
                and label["independent_exact"]
                and label["alternative_code"] == cohort.BOUNDARIES[key]
            ):
                boundaries[str(key[1])] = eid
        fresh = {
            str(slot): r["example_id"] for (c, slot), r in admitted.items() if c == code
        }
        expected = set(cohort.REPLACEMENTS) if code == cohort.HOMES else set()
        close = admitted.get((code, 25))
        if (
            close
            and decisions[close["example_id"]]["boundary_confirmed"]
            and close["independent_exact"]
            and close["alternative_code"] == "561210"
        ):
            boundaries["25"] = close["example_id"]
        coverage[code] = {
            "incumbent": sorted(retained),
            "reviewed_incumbent_activity": "A",
            "fresh": fresh,
            "boundaries": boundaries,
            "passes": len(set(retained)) == 25 - len(expected)
            and fresh.keys() == {str(s) for s in expected}
            and boundaries.keys() == {"23", "24", "25"},
        }
    return coverage


def _current_pairs(ledger, reviewed, corpus, child, decisions, *, prior_review_ids=()):
    parent = ledger.parent_history
    boundaries = {
        rid for group in parent.activities["boundary_review_ids"] for rid in group
    }
    boundaries.update(
        d["review_id"] for d in decisions.values() if d["boundary_confirmed"]
    )
    selected = set(corpus["example_id"])
    pairs = _pairs(
        (
            {**r, "active": r["active"] and eid in selected}
            for eid, r in reviewed.items()
        ),
        boundaries,
        continuation_review_ids=ledger.parent.opening.fresh_reviews
        | set(child["review_id"])
        | set(prior_review_ids),
    )
    current = {tuple(p["codes"]): p for p in pairs}
    for old in parent.qualifications[-1]["recurring_pairs"]:
        match = current.get(tuple(old["codes"]))
        if not match or any(
            not set(ids) <= set(match["resolution_review_ids"].get(c, []))
            for c, ids in old["resolution_review_ids"].items()
        ):
            return pairs, False
    return pairs, all(p["status"] == "resolved" for p in pairs)


def _cohort_counts(fresh, reviewed, admitted):
    """Include the approved zero-generation code and formats with no requests."""
    grouped = []
    for code in cohort.TARGETS:
        for fmt in sorted(set(cohort.SLOT_FORMAT.values())):
            attempts = fresh.filter(
                (pl.col("code") == code) & (pl.col("format") == fmt)
            )
            labels = [
                reviewed[eid] for eid in attempts["example_id"] if eid in reviewed
            ]
            grouped.append(
                {
                    "code": code,
                    "format": fmt,
                    "attempted": attempts.height,
                    "generated": sum(attempts["response_status"] == "generated"),
                    "eligible": sum(attempts["mechanically_eligible"]),
                    "reviewed": len(labels),
                    "exact": sum(r["outcome"] == "exact" for r in labels),
                    "admitted": sum(
                        (code, slot) in admitted for slot in attempts["slot"]
                    ),
                }
            )
    counts = {
        key: sum(r[key] for r in grouped)
        for key in (
            "attempted",
            "generated",
            "eligible",
            "reviewed",
            "exact",
            "admitted",
        )
    }
    return counts, grouped


def _selection(
    ledger,
    full,
    fresh,
    child,
    decisions,
    digest,
    *,
    base=None,
    history=None,
    slots=None,
    adopted=None,
    expected_secondary=2,
    sequence_name="w006-requalified",
    prior_review_ids=(),
):
    parent = ledger.parent_history
    stop = parent.qualifications[-1]
    history = parent if history is None else history
    slots = cohort.approved_slots() if slots is None else slots
    judged = scoped._combined_judgments(history, child)
    _, reviewed = _joined(full, judged)
    corpus, admitted, valid = scoped._scoped_corpus(
        ledger.prior_corpus if base is None else base,
        full,
        reviewed,
        {eid: decision for eid, decision in decisions.items() if eid in reviewed},
        digest,
        slots=slots,
    )
    changed = []
    # Every retained row must still be the same active, exact, text-bound selection.
    for row in corpus.iter_rows(named=True):
        label = reviewed.get(row["example_id"])
        if not label or not (
            label["active"]
            and label["mechanically_eligible"]
            and label["outcome"] == "exact"
            and label["normalized_text"] == normalize(row["description"])
            and all(
                row[field] == label[field]
                for field in (
                    "code",
                    "slot",
                    "description",
                    "activity_id",
                    "format",
                    "judgment_sha256",
                    "batch_sha256",
                )
            )
        ):
            changed.append(row["example_id"])
    valid = valid and not changed
    combined = dict(admitted)
    coverage_decisions = dict(decisions)
    for slot, (eid, decision) in (adopted or {}).items():
        combined[(cohort.HOMES, slot)] = reviewed[eid]
        coverage_decisions[eid] = decision
    coverage = _coverage(ledger, corpus, reviewed, combined, coverage_decisions)
    activity_pass = all(c["passes"] for c in coverage.values()) and all(
        c["passes"]
        for code, c in stop["activity_coverage"].items()
        if code not in cohort.TARGETS
    )
    pairs, confusion_pass = _current_pairs(
        ledger,
        reviewed,
        corpus,
        child,
        coverage_decisions,
        prior_review_ids=prior_review_ids,
    )
    occupied = set(corpus.select("code", "slot").iter_rows())
    required = {
        (c, s)
        for c in ledger.manifest.filter(pl.col("wave") <= 6)["code"]
        for s in cohort.SLOT_FORMAT
    }
    gaps = [{"code": c, "slot": s} for c, s in sorted(required - occupied)]
    valid &= (
        gaps == stop["quota_deficits"] and corpus.height == ledger.prior_corpus.height
    )
    counts, grouped = _cohort_counts(fresh, reviewed, admitted)
    mechanical_pass = (
        counts["generated"] == counts["eligible"] == counts["attempted"] == len(slots)
    )
    exact_pass = (
        counts["reviewed"] == counts["exact"] == len(slots)
        and sum(child["needs_second_review"]) == expected_secondary
    )
    rates = stop["wave_rates"]
    passed = all(
        (
            mechanical_pass,
            exact_pass,
            valid,
            activity_pass,
            confusion_pass,
            all(r["passes"] for r in rates.values()),
        )
    )
    report = {
        "decision": "pending_comparison" if passed else "hold",
        "precomparison_pass": passed,
        "mechanical_pass": mechanical_pass,
        "exact_pass": exact_pass,
        "counts": counts,
        "cohort_counts_by_code_format": grouped,
        "inactive_or_changed_selected_ids": sorted(changed),
        "activity_sha256": digest,
        "activity_coverage": coverage,
        "activity_pass": activity_pass,
        "selection_pass": valid,
        "confusion_pass": confusion_pass,
        "recurring_pairs": pairs,
        "quota_deficits": gaps,
        "historical_wave_rates": rates,
        "historical_qualification_sha256": dict(parent.evidence),
    }
    history = replace(
        history,
        judged=judged,
        sequences={
            **history.sequences,
            sequence_name: max(history.sequences.values()) + 1,
        },
    )
    return corpus, report, history


def _reviewed_selection(current):
    full, fresh, child, evidence = _evidence(current)
    decisions, digest, auditor = _read_activity(
        current, _packet(current, fresh, child, evidence)
    )
    corpus, report, history = _selection(current, full, fresh, child, decisions, digest)
    return corpus, report, history, auditor


def build_selection(ledger):
    """Return the scoped selection, qualification report and preserved history."""
    with ledger._current_cohort() as current:
        corpus, report, history, _ = _reviewed_selection(current)
        return corpus, report, history


def _proposal_payloads(ledger, corpus, report, *, binding=None):
    if report["selection_pass"] is not True:
        raise ValueError(
            "Cannot export a comparison handoff with invalid selected rows"
        )
    parquet = io.BytesIO()
    corpus.rechunk().write_parquet(parquet, row_group_size=16_384)
    files = {
        "corpus.parquet": parquet.getvalue(),
        "candidates.jsonl": candidate_bytes(corpus),
        "report.json": _json(report),
        "parent-rates.json": _json(report["historical_wave_rates"]),
    }
    identity = {
        "schema_version": 1,
        "stage": "wave6-requalification-proposal",
        "plan_sha256": cohort.PLAN_SHA,
        "preflight_sha256": cohort.PREFLIGHT_SHA,
        "cohort_prepare_sha256": ledger.prepare_sha256,
        "cohort_request_sha256": ledger.request_digest,
        "parent_stop_sha256": cohort.STOP_SHA,
        "parent_checkpoint_sha256": cohort.CHECKPOINT_SHA,
        "activity_sha256": report["activity_sha256"],
        **(binding or {}),
        "files": {k: _hash(v) for k, v in files.items()},
    }
    files["identity.json"] = _json(identity)
    files["comparison-template.json"] = _json(
        comparison_template(corpus, _hash(files["identity.json"]))
    )
    return files


def build_proposal(ledger):
    """Rebuild canonical assembly, corpus, qualification report and comparison handoff."""
    with ledger._current_cohort() as current:
        corpus, report, _, _ = _reviewed_selection(current)
        return _proposal_payloads(current, corpus, report)


def _replayed(
    corpus, report, rebuilt, proposal, comparison, cold, cold_sha256, contributors
):
    if not report["precomparison_pass"] or report["decision"] != "pending_comparison":
        raise ValueError("Held Wave 6 qualification cannot pass replay")
    if proposal != rebuilt:
        raise ValueError("Frozen proposal differs from independently reproduced bytes")
    assembly = _hash(rebuilt["identity.json"])
    verify_clear_comparison(corpus, assembly, comparison)
    if _hash(cold) != cold_sha256:
        raise ValueError("Independent cold replay differs from its trusted approval")
    attestation = json.loads(cold)
    reviewer = attestation.get("reviewer_id")
    if _identity(reviewer) in contributors:
        raise ValueError("Cold replay requires an independent reviewer")
    expected = {
        "schema_version": 1,
        "reviewer_id": reviewer,
        "decision": "pass",
        "checks": dict.fromkeys(COLD_CHECKS, True),
        "assembly_sha256": assembly,
        "proposal_files": {k: _hash(v) for k, v in rebuilt.items()},
        "comparison_sha256": _hash(comparison),
    }
    if cold != _json(expected):
        raise ValueError("Incomplete or stale independent Wave 6 replay")
    return {
        "schema_version": 1,
        "stage": "wave6-requalification",
        "decision": "pass",
        "plan_sha256": cohort.PLAN_SHA,
        "preflight_sha256": cohort.PREFLIGHT_SHA,
        "assembly_sha256": assembly,
        "proposal_files": expected["proposal_files"],
        "comparison_sha256": expected["comparison_sha256"],
        "cold_review_sha256": cold_sha256,
    }


def verified_replay(ledger, proposal, comparison, cold, *, cold_sha256):
    """Rebuild every payload and verify the pinned independent replay before passing."""
    with ledger._current_cohort() as current:
        corpus, report, _, auditor = _reviewed_selection(current)
        return _replayed(
            corpus,
            report,
            _proposal_payloads(current, corpus, report),
            proposal,
            comparison,
            cold,
            cold_sha256,
            _actors(current) | {auditor},
        )
