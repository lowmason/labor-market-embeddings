"""Project the verified Plan 12 release into the ordinary scale review ledger."""

import json
from collections import defaultdict
from copy import deepcopy

import polars as pl

from . import scale_wave6_requalification as requalification
from .cli import _hash
from .scale_requalification import _owned_path
from .scale_resume import _owned_bytes
from .scale_review import _frame, _joined, _pairs
from .scale_wave5 import _definition
from .scale_wave6 import Wave6Opening
from .scale_wave7_dispatch import _plan11_activity

PRIOR_SELECTED = 14_937
PRIOR_GAPS = 63
DIAGNOSTIC_NAME = "w006-requalified"
OPENING_NAME = "w006-slot16"

_ROW_BINDING = (
    "code",
    "slot",
    "format",
    "activity_id",
    "description",
    "batch_sha256",
    "judgment_sha256",
)


def _project_activity_audits(
    corpus,
    original,
    reviewed,
    signed,
    plans,
    digest,
    auditor,
    *,
    qualified_activity_sha256,
    witness_adopter,
    scope_reviewer,
):
    """Bind ordinary audit rows to the independently reviewed signed selection."""
    selected = corpus.partition_by("code", as_dict=True)
    if set(original["code"]) != {c for (c,) in selected}:
        raise ValueError("Missing historical activity audit for selected codes")
    projected = []
    for previous in original.iter_rows(named=True):
        code = previous["code"]
        rows = selected[code,]
        ids = set(rows["example_id"])
        review_ids = {reviewed[eid]["review_id"] for eid in ids}
        boundaries = set(previous["boundary_review_ids"]) & review_ids
        amended = signed.get(code)
        audit = dict(previous)
        if amended:
            scope = set(amended["incumbent"]) | set(amended["fresh"].values())
            witnesses = set(amended["boundaries"].values())
            if amended["passes"] is not True or scope != ids or not witnesses <= ids:
                raise ValueError(f"Missing signed Plan 12 activity witness for {code}")
            boundaries.update(reviewed[eid]["review_id"] for eid in witnesses)
            exception = plans.get(code, {}).get("scope_exception")
            audit.update(
                auditor_id=previous["auditor_id"] if exception else auditor,
                rationale=exception
                or "Plan 12 verified selected residential activity and boundary witnesses.",
                diversity_verified=True,
                scope_exception=exception,
                activity_sha256=(
                    previous["activity_sha256"]
                    if exception
                    else qualified_activity_sha256
                ),
                audit_provenance={
                    "basis": "signed Plan 12 opening projection",
                    "authority_sha256": digest,
                    "source_activity_sha256": previous["activity_sha256"],
                    "source_auditor_id": previous.get("auditor_id"),
                    "witness_adopter_id": witness_adopter,
                    "scope_reviewer_id": scope_reviewer if exception else None,
                },
            )
        audit.update(
            review_ids=sorted(review_ids),
            rejected_review_ids=[],
            confirmed_activity_ids=sorted(set(rows["activity_id"])),
            boundary_review_ids=sorted(boundaries),
        )
        projected.append(audit)
    return _frame(projected)


def _historical_plans(source):
    parent = source.parent
    original = {**parent.opening.plans, **parent.read_requests(6, 1)[0]}
    homes, hogs = requalification.HOMES, requalification.HOGS
    residential = source.design[homes]
    base = original[homes]
    original[homes] = {
        **residential,
        "activities": {**base["activities"], **residential["activities"]},
        "activity_locators": {
            **base["activity_locators"],
            **residential["activity_locators"],
        },
    }
    locator = _definition(68)
    if (hogs, locator) not in set(
        source.references.filter(pl.col("kind") == "definition")
        .select("code", "locator")
        .iter_rows()
    ):
        raise ValueError("Missing the approved live hog production citation")
    original[hogs] = {
        **original[hogs],
        "scope_exception": source.plan11.preflight["source_decisions"][hogs]["finding"],
        "scope_exception_locators": [locator],
    }
    return original


def _locked_review_counts(root, cohort, evidence):
    counts = {}
    for label, phase, filename in (
        ("disagreements", "review-disagreements", "packet.jsonl"),
        ("adjudications", "review-labels", "resolutions.jsonl"),
    ):
        key = f"{phase}/{cohort}/receipt.json"
        receipt = json.loads(_owned_bytes(root, key, evidence[key]))
        payload = _owned_bytes(
            root, f"{phase}/{cohort}/{filename}", receipt["files"][filename]
        )
        counts[label] = len(payload.splitlines())
    return counts


class Wave7Opening(Wave6Opening):
    """Carry verified Plan 12 selections, all prior attempts and frozen rates."""

    wave = 6
    bounded_wave = 7

    def __init__(self, source, selection, *, opening_proof):
        self.corpus, self.report, history, auditor = selection
        self.prior_opening = source.parent.opening
        self.sequence = history.sequences[OPENING_NAME]
        self.historical_wave_rates = self.report["historical_wave_rates"]
        if (
            self.report["precomparison_pass"] is not True
            or self.corpus.height != PRIOR_SELECTED
            or len(self.report["quota_deficits"]) != PRIOR_GAPS
            or set(self.historical_wave_rates) != set(map(str, range(1, 7)))
            or not all(rate["passes"] for rate in self.historical_wave_rates.values())
        ):
            raise ValueError("Plan 12 opening differs from its signed pass inventory")

        self.screen = source.read_full_screen()
        self.incumbents = set(self.corpus["example_id"])
        self.retired = set(self.screen["example_id"]) - self.incumbents
        _, reviewed = _joined(self.screen, history.judged)
        self.selected_ids = defaultdict(set)
        self._verify_selection(reviewed)
        self.screen = self.screen.with_columns(
            pl.col("example_id").is_in(self.incumbents).alias("active")
        )
        self.plans = _historical_plans(source)
        self.spent = self.prior_opening.spent.copy()
        self.request_order = self.prior_opening.request_order.copy()
        self.source_roots = self.prior_opening.source_roots.copy()
        self.original_request = self.prior_opening.original_request
        self.fresh_reviews = self.prior_opening.fresh_reviews | {
            row["review_id"]
            for row in reviewed.values()
            if row["origin"] in {source.plan11.fresh_origin, source.fresh_origin}
        }
        self._bind_wave6_origins(source, history)
        self.history = deepcopy(history)
        self.history.activities = _project_activity_audits(
            self.corpus,
            history.activities,
            reviewed,
            self.report["activity_coverage"],
            self.plans,
            opening_proof[1],
            auditor,
            qualified_activity_sha256=self.report["activity_sha256"],
            witness_adopter=source.preflight["reviewer_id"],
            scope_reviewer=source.plan11.preflight["reviewer_id"],
        )
        self.history.evidence = [opening_proof]
        self._append_qualifications(source)

    def _verify_selection(self, reviewed):
        for row in self.corpus.iter_rows(named=True):
            eid = row["example_id"]
            evidence = reviewed.get(eid, {})
            if (
                not evidence.get("active")
                or not evidence.get("mechanically_eligible")
                or evidence.get("outcome") != "exact"
                or any(evidence.get(field) != row[field] for field in _ROW_BINDING)
            ):
                raise ValueError(f"Missing current evidence for prior example {eid}")
            self.selected_ids[row["code"]].add(eid)

    def _bind_wave6_origins(self, source, history):
        reviewed = {
            eid: (generated, dispatched)
            for eid, generated, dispatched in history.judged.select(
                "example_id", "generated_sequence", "dispatch_review_sequence"
            ).iter_rows()
        }
        pending = defaultdict(set)
        for eid, request in self.screen.select(
            "example_id", "request_sha256"
        ).iter_rows():
            if request not in self.request_order and eid in reviewed:
                pending[request].add(reviewed[eid])
        qualification_order = {
            sha: history.sequences.get(path.split("/")[1], 0)
            for path, sha in source.parent_history.evidence
        }
        for ledger in (source.parent, source.plan11, source):
            for name in ledger._names("requests"):
                request, digest = ledger._verify(f"requests/{name}")
                observed = pending[digest]
                if len(observed) > 1:
                    raise ValueError("Conflicting historical request order")
                sequence = history.sequences[
                    name
                    if ledger is source.parent
                    else DIAGNOSTIC_NAME
                    if ledger is source.plan11
                    else OPENING_NAME
                ]
                prior = max(
                    (
                        qualification_order.get(sha, 0)
                        for sha in request["review_evidence"].values()
                    ),
                    default=0,
                )
                self.request_order[digest] = next(iter(observed), (sequence, prior))
                self.spent.update(
                    (request["round"], code) for code in request["batches"].values()
                )
            for name in ledger._names("responses"):
                raw = _owned_path(
                    ledger.root, f"responses/{name}/receipt.json"
                ).read_bytes()
                self.source_roots[_hash(raw)] = ledger.root
        if (
            not set(self.screen["request_sha256"]) <= self.request_order.keys()
            or not set(self.screen["batch_sha256"]) <= self.source_roots.keys()
        ):
            raise ValueError("Missing historical Wave 6 batch or request origin")

    def _append_qualifications(self, source):
        bounds = {
            rid
            for group in self.history.activities["boundary_review_ids"]
            for rid in group
        }
        _, reviewed = _joined(self.screen, self.history.judged)
        pairs = _pairs(
            reviewed.values(), bounds, continuation_review_ids=self.fresh_reviews
        )
        if pairs != self.report["recurring_pairs"]:
            raise ValueError(
                "Ordinary Wave 7 opening differs from signed recurring-pair evidence"
            )
        prior = self.history.qualifications[-1]
        selected_by_code = self.corpus.partition_by("code", as_dict=True)
        coverage = {}
        for audit in self.history.activities.iter_rows(named=True):
            code = audit["code"]
            check = {
                "confirmed_activity_ids": audit["confirmed_activity_ids"],
                "scope_exception": audit["scope_exception"],
                "passes": audit["diversity_verified"]
                and len(audit["confirmed_activity_ids"])
                >= (1 if audit["scope_exception"] else 2),
            }
            self.check_coverage(code, check, selected_by_code[code,].to_dicts())
            if check["passes"] is not True:
                raise ValueError(f"Missing signed activity coverage for {code}")
            coverage[code] = check
        diagnostic_sequence = self.history.sequences[DIAGNOSTIC_NAME]
        _, diagnostic_activity = _plan11_activity(source.plan11)
        activity = json.loads(
            _owned_bytes(
                source.root,
                f"{requalification.ACTIVITY}/receipt.json",
                self.report["activity_sha256"],
            )
        )
        self.history.qualifications.append(
            {
                "dispatch": DIAGNOSTIC_NAME,
                "sequence": diagnostic_sequence,
                "wave": self.wave,
                "decision": "hold",
                "first_round": self.historical_wave_rates["6"],
                "wave_rates": self.historical_wave_rates,
                "failed_rate_waves": [],
                "quota_deficits": deepcopy(self.report["quota_deficits"]),
                **self._scoped_review_counts(
                    source.plan11, diagnostic_sequence, diagnostic_activity
                ),
            }
        )
        self.history.qualifications.append(
            {
                **prior,
                "dispatch": OPENING_NAME,
                "sequence": self.sequence,
                "decision": "pass",
                "first_round": self.historical_wave_rates["6"],
                "wave_rates": self.historical_wave_rates,
                "failed_rate_waves": [],
                "pending_semantic_codes": [],
                "exhausted_semantic_codes": [],
                "deferred_semantic_codes": [],
                "unrepairable_semantic_codes": [],
                "activity_coverage": coverage,
                "recurring_pairs": pairs,
                "quota_deficits": deepcopy(self.report["quota_deficits"]),
                "repairs": [],
                **self._scoped_review_counts(source, self.sequence, activity),
            }
        )

    def _scoped_review_counts(self, source, sequence, activity):
        judged = self.history.judged.filter(pl.col("sequence") == sequence)
        return {
            "new_primary_reviews": judged.height,
            "secondary_reviews": int(judged["needs_second_review"].sum()),
            **_locked_review_counts(
                source.root, source.cohort, activity["review_evidence"]
            ),
        }

    def check_coverage(self, code, coverage, selected):
        if code not in self.selected_ids:
            return
        self.prior_opening.check_coverage(code, coverage, selected)
        by_id = {row["example_id"]: row for row in selected}
        dropped = sorted(self.selected_ids[code] - by_id.keys())
        if dropped:
            coverage["missing_prior_example_ids"] = dropped
            coverage["passes"] = False
        signed = self.report["activity_coverage"].get(code)
        if signed:
            incumbent = signed["incumbent"]
            fresh = signed["fresh"]
            boundaries = signed["boundaries"]
            coverage.update(
                incumbent=[eid for eid in incumbent if eid in by_id],
                fresh={slot: eid for slot, eid in fresh.items() if eid in by_id},
                boundaries={
                    slot: eid for slot, eid in boundaries.items() if eid in by_id
                },
            )
            coverage["passes"] &= coverage["scope_exception"] == self.plans[code].get(
                "scope_exception"
            )
