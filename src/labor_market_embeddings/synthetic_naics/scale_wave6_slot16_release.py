"""Qualification of one compact replacement against original and adopted selections."""

import json

import polars as pl

from . import scale_wave5 as scoped
from . import scale_wave6_requalification as prior
from . import scale_wave6_requalification_release as shared
from . import scale_wave6_slot16 as cohort
from .cli import _hash, _json
from .scale_requalification import _owned_path, _verified_node
from .scale_resume import _owned_bytes
from .scale_review import _identity
from .scale_wave6_slot16_operator import (
    _inventory,
    hold_on_history_conflict,
    require_no_hold,
)

EXPECTED_INVENTORY = {
    "selected_rows": 14_937,
    "opened_codes": 600,
    "quota_gaps": 63,
    "recurring_pairs": 4,
}

ACTIVITY_FIELDS = (
    "primary_residential_care",
    "staffed_overnight_supervision",
    "daily_personal_care",
    "own_structured_noncorrectional_program",
)


def _evidence(ledger):
    return shared._evidence(ledger, slots=cohort.approved_slots())


def _packet(ledger, fresh, judged, evidence):
    packet = shared._packet(ledger, fresh, judged, evidence)
    packet.update(
        plan_sha256=cohort.PLAN_SHA, required_activity_findings=list(ACTIVITY_FIELDS)
    )
    return packet


def activity_packet(ledger):
    with ledger._current_cohort() as current:
        _, fresh, judged, evidence = _evidence(current)
        return _packet(current, fresh, judged, evidence)


def _activity_contents(ledger, submission, packet):
    stripped = []
    findings = {}
    for answer in submission["decisions"]:
        evidence = {field: answer.get(field) for field in ACTIVITY_FIELDS}
        if any(type(value) is not bool for value in evidence.values()):
            raise ValueError(
                "A separate activity finding is required for every criterion"
            )
        if answer["confirmed"] and not all(evidence.values()):
            raise ValueError(
                "Confirmation requires every primary residential-care and program finding"
            )
        if answer["confirmed"] and packet["rows"][0]["response_status"] != "generated":
            raise ValueError("A failed generation cannot confirm residential care")
        stripped.append({k: v for k, v in answer.items() if k not in ACTIVITY_FIELDS})
        findings[answer["example_id"]] = evidence
    actors = scoped._activity_actors(ledger, source_actors=ledger.source_actors)
    metadata, _, decisions = scoped._activity_contents(
        ledger,
        {**submission, "decisions": stripped},
        packet,
        actors=actors,
        boundary_slot=None,
    )
    for eid, decision in decisions.items():
        decision.update(findings[eid])
    canonical = {**submission, "decisions": [decisions[e] for e in sorted(decisions)]}
    return metadata, {"decisions.json": _json(canonical)}, decisions


def publish_activity(ledger, submission):
    with ledger._current_cohort() as current, current._publication_lock():
        packet = activity_packet(current)
        metadata, files, _ = _activity_contents(current, submission, packet)
        return current._publish_node(prior.ACTIVITY, metadata, files)


def _read_activity(ledger, packet):
    root = _owned_path(ledger.root, prior.ACTIVITY)
    receipt = json.loads(_owned_path(root, "receipt.json").read_bytes())
    submission = json.loads(
        _owned_bytes(root, "decisions.json", receipt["files"]["decisions.json"])
    )
    metadata, files, decisions = _activity_contents(ledger, submission, packet)
    verified = _verified_node(ledger, prior.ACTIVITY, metadata, files)
    return decisions, _hash(_json(verified)), _identity(submission["auditor_id"])


def _changed_slots(parent, current):
    before = {(r["code"], r["slot"]): r for r in parent.iter_rows(named=True)}
    after = {(r["code"], r["slot"]): r for r in current.iter_rows(named=True)}
    return {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}


def _selection(ledger, full, fresh, child, decisions, digest):
    old = ledger.plan11
    adopted = {
        slot: (eid, old.diagnostic_decisions[eid])
        for slot, eid in cohort.ADOPTIONS.items()
    }
    prior_reviews = old.diagnostic_history.judged.filter(
        pl.col("example_id").is_in(list(old.diagnostic_decisions))
    )["review_id"]
    corpus, report, history = shared._selection(
        ledger,
        full,
        fresh,
        child,
        decisions,
        digest,
        base=old.diagnostic_corpus,
        history=old.diagnostic_history,
        slots=cohort.approved_slots(),
        adopted=adopted,
        expected_secondary=1,
        sequence_name="w006-slot16",
        prior_review_ids=prior_reviews,
    )
    changed = _changed_slots(ledger.prior_corpus, corpus)
    opened = ledger.manifest.filter(pl.col("wave") <= 6)["code"].n_unique()
    wave7_exports = sum(
        name.startswith("w007-")
        for source in (ledger, old, ledger.parent)
        for name in source._names("requests")
    )
    inventory = {
        "selected_rows": corpus.height,
        "opened_codes": opened,
        "quota_gaps": len(report["quota_deficits"]),
        "recurring_pairs": len(report["recurring_pairs"]),
    }
    preserved = (
        wave7_exports == 0
        and inventory == EXPECTED_INVENTORY
        and changed == {(prior.HOMES, s) for s in prior.REPLACEMENTS}
        and _changed_slots(old.diagnostic_corpus, corpus) == {(prior.HOMES, 16)}
    )
    attempt = fresh.row(0, named=True)
    eid = attempt["example_id"]
    label = child.row(0, named=True) if child.height else {}
    report.update(
        slot16_attempt={
            "example_id": eid,
            "response_status": attempt["response_status"],
            "mechanically_eligible": attempt["mechanically_eligible"],
            "rejection_reasons": attempt["rejection_reasons"],
            "outcome": label.get("outcome"),
            "review_id": label.get("review_id"),
            "second_review_id": label.get("second_review_id"),
            "activity_confirmed": decisions[eid]["confirmed"],
            "selected": eid in corpus["example_id"],
        },
        opened_codes=opened,
        selected_rows=corpus.height,
        changed_slots=[list(k) for k in sorted(changed)],
        replacements_verified=preserved,
        wave7_request_exports=wave7_exports,
    )
    if not preserved:
        report.update(decision="hold", precomparison_pass=False)
    if report["decision"] == "hold":
        # Holds describe the current inventory, including sibling dispatch exports.
        # Successful replay retains the checkpoint taken before initial dispatch.
        exports = _inventory(ledger.root.parent)
        report.update(
            wave7_request_exports=len(exports),
            replacements_verified=preserved and not exports,
        )
    return corpus, report, history


def _reviewed_selection(current):
    require_no_hold(current.root)
    full, fresh, child, evidence = _evidence(current)
    decisions, digest, auditor = _read_activity(
        current, _packet(current, fresh, child, evidence)
    )
    return (*_selection(current, full, fresh, child, decisions, digest), auditor)


def build_selection(ledger):
    with hold_on_history_conflict(ledger.root), ledger._current_cohort() as current:
        return _reviewed_selection(current)[:3]


def _proposal_payloads(ledger, corpus, report):
    return shared._proposal_payloads(
        ledger,
        corpus,
        report,
        binding={
            **cohort._bindings(),
            "preflight_sha256": cohort.PREFLIGHT_SHA,
            "stage": "wave6-slot16-requalification-proposal",
        },
    )


def build_proposal(ledger):
    with hold_on_history_conflict(ledger.root), ledger._current_cohort() as current:
        corpus, report, _, _ = _reviewed_selection(current)
        return _proposal_payloads(current, corpus, report)
