"""Carry the signed Plan 16 selection and the ordinary Wave 10 history forward."""

import json
from collections import defaultdict

import polars as pl

from . import scale_review as review
from . import scale_wave10_execution as predecessor
from . import scale_wave10_requalification as source
from . import scale_wave10_requalification_release as release
from .cli import _hash, _json
from .scale_ledger import SLOT_FORMAT
from .scale_resume import _owned_bytes
from .scale_wave7_requalification import _receipt_files
from .scale_wave9_opening import (
    Wave9Opening,
    _historical_stages,
    _project_activities,
    _survivor_screen,
)

OPENING_NAME = "w010-requalified"
RESOLUTION_WITNESS_COUNT = 18


def _project_scope(plan, audit, source_record):
    exception = source_record["rationale"]
    return (
        {
            **plan,
            "scope_exception": exception,
            "scope_exception_locators": sorted(source_record["eligible_sources"]),
        },
        {**audit, "scope_exception": exception, "diversity_verified": True},
    )


class Wave11Opening(Wave9Opening):
    """Use the full archived screen and protect the signed historical incumbents."""

    wave = 10
    bounded_wave = 11
    opening_name = OPENING_NAME
    expected_counts = (source.ADMITTED_COUNT, source.ATTEMPT_COUNT, source.OPENED_COUNT)

    def __init__(self, source_root, payloads, initial_sha, *, opening_proof):
        self.corpus = pl.read_parquet(payloads["assembly/corpus.parquet"])
        self.report = json.loads(payloads["qualification/report.json"])
        summary = json.loads(payloads["assembly/selection-qualification.json"])
        continuation = json.loads(payloads["assembly/continuation.json"])
        with predecessor.verified_execution(source_root.parent / source.RUN) as parent:
            self._load_history(parent, continuation, initial_sha)
            source._check_attempts(parent, self.screen, self.history, self.report)
            self._project_history(parent, source_root, continuation, summary)
        self._seal_history(summary, opening_proof)

    def _load_history(self, parent, continuation, initial_sha):
        self.prior_opening = previous = parent.opening
        stages = _historical_stages(
            parent.root,
            source.HELD_TRANCHES,
            source.PINS[f"{source.QUALIFICATION}/receipt.json"],
            source.PINS[source.PLAN15_PASS],
        )
        self.history, terminal, attempts = source._read_history(parent, stages=stages)
        source._check_terminal(self.history.qualifications[-1], terminal)
        archived = pl.read_ndjson(
            _owned_bytes(
                parent.root.parent,
                continuation["attempt_history_path"],
                continuation["attempt_history_sha256"],
            ),
            infer_schema_length=None,
        )
        if (
            not attempts.equals(archived)
            or archived.height != continuation["attempt_count"]
            or release._held_review_history_digest(self.history)
            != continuation["held_review_history_sha256"]
        ):
            raise ValueError(
                "Wave 11 opening differs from the signed attempt or review history"
            )
        self.incumbents = set(self.corpus["example_id"])
        self.retired = set(archived["example_id"]) - self.incumbents
        self.screen = _survivor_screen(archived, self.corpus)
        self.original_request = previous.original_request
        self.fresh_reviews = previous.fresh_reviews.copy()
        self.source_roots = previous.source_roots.copy()
        self.request_order = previous.request_order.copy()
        wave_attempts = archived.filter(pl.col("wave") == self.wave)
        self.spent = previous.spent | set(wave_attempts.select("round", "code").iter_rows())
        for name, stage in zip(source.HELD_TRANCHES, stages, strict=True):
            receipt, *_ = stage
            request = receipt["parents"][f"requests/{name}"]
            sequence = receipt["sequence"]
            self.request_order[request] = (sequence, sequence - 1)
            self.source_roots.update(
                (digest, parent.root)
                for path, digest in receipt["parents"].items()
                if path.startswith("responses/")
            )
        self.sequence = source.TERMINAL_SEQUENCE + 1
        self.request_order[initial_sha] = (self.sequence + 1, self.sequence)
        self.plans = {**previous.plans, **parent.read_requests(self.wave, 1)[0]}

    def _check_response_custody(self):
        missing = set(self.screen["batch_sha256"]) - self.source_roots.keys()
        fields = (
            "wave",
            "round",
            "tranche",
            "code",
            "batch_id",
            "batch_sha256",
            "generation_config",
        )
        scoped = self.screen.filter(pl.col("batch_sha256").is_in(list(missing)))
        for identity in scoped.select(fields).unique().iter_rows():
            if self.scoped_generators_for(*identity) is None:
                raise ValueError("Wave 11 opening lacks historical response custody")

    def _project_history(self, parent, source_root, continuation, summary):
        self.historical_wave_rates = summary["wave_rates"]
        self._check_inventory(summary)
        self._check_response_custody()
        _, reviewed = review._joined(self.screen, self.history.judged)
        self.selected_ids = defaultdict(set)
        self._verify_selection(reviewed)
        code = source.TARGET_CODE
        scope = source._scope_input(source_root, "source", source.SCOPE_SOURCE_SHA256)
        source._check_citations(parent.references, scope)
        _, target = _receipt_files(
            source_root,
            source.TARGET_QUALIFICATION,
            continuation["target_qualification_sha256"],
        )
        crosswalk = json.loads(target["crosswalk.json"])
        retained = self.corpus.filter(pl.col("code") == code).sort("slot").to_dicts()
        for proof, row in zip(crosswalk, retained, strict=True):
            evidence = reviewed[row["example_id"]]
            if (
                proof["canonical_row_sha256"] != _hash(_json(row))
                or proof["review_id"] != evidence["review_id"]
                or proof["historical_activity_id"] != row["activity_id"]
                or proof["operation_id"] != source.COMPONENT_LOADING
                or proof["coverage_confirmed"] is not True
            ):
                raise ValueError(
                    "Scoped activity audit differs from signed retained evidence"
                )
        audits = {
            row["code"]: row for row in self.history.activities.iter_rows(named=True)
        }
        self.plans[code], audits[code] = _project_scope(
            self.plans[code], audits[code], scope
        )
        self.history.activities = _project_activities(
            review._frame(list(audits.values())), self.corpus, reviewed
        )
        boundaries = {
            rid
            for audit in self.history.activities.iter_rows(named=True)
            for rid in audit["boundary_review_ids"]
        }
        replayed = review._pairs(
            reviewed.values(), boundaries, continuation_review_ids=self.fresh_reviews
        )
        annotations = {"boundaries", "corrective_action", "unverified_boundaries"}
        expected = [
            {key: value for key, value in pair.items() if key not in annotations}
            for pair in summary["recurring_pairs"]
        ]
        by_review = {row["review_id"]: row for row in reviewed.values()}
        witnesses = {
            rid: by_review[rid]["example_id"]
            for pair in replayed
            for ids in pair["resolution_review_ids"].values()
            for rid in ids
        }
        if (
            replayed != expected
            or len(replayed) != source.RECURRING_PAIR_COUNT
            or any(pair["status"] != "resolved" for pair in replayed)
            or len(witnesses) != RESOLUTION_WITNESS_COUNT
            or witnesses != summary["resolution_examples"]
            or not set(witnesses.values()) <= self.incumbents
        ):
            raise ValueError("Wave 11 opening recurring-pair evidence changed")

    def _seal_history(self, summary, opening_proof):
        code = source.TARGET_CODE
        signed = summary["activity_coverage"]
        coverage = {}
        for audit in self.history.activities.iter_rows(named=True):
            current_code = audit["code"]
            prior = signed[current_code]
            scope_matches = (
                prior["scope_exception"] is True
                if current_code == code
                else prior["scope_exception"] == audit["scope_exception"]
            )
            confirmed = set(audit["confirmed_activity_ids"])
            if (
                not prior["passes"]
                or not scope_matches
                or not confirmed <= set(prior["confirmed_activity_ids"])
            ):
                raise ValueError(
                    f"Missing signed Wave 11 opening coverage for {current_code}"
                )
            coverage[current_code] = {
                **prior,
                "confirmed_activity_ids": audit["confirmed_activity_ids"],
                "scope_exception": audit["scope_exception"],
            }
        occupied = set(self.corpus.select("code", "slot").iter_rows())
        gaps = [
            {"code": code, "slot": slot}
            for code in sorted(self.plans)
            for slot in SLOT_FORMAT
            if (code, slot) not in occupied
        ]
        ordinary = self.history.qualifications[-1]
        if (
            self.sequence != summary["sequence"]
            or len(gaps) != self.report["opened_quota_gaps"]
            or gaps != summary["quota_deficits"]
            or summary["first_round"] != ordinary["first_round"]
            or self.historical_wave_rates != ordinary["wave_rates"]
            or coverage.keys() != signed.keys()
        ):
            raise ValueError("Wave 11 opening differs from the signed qualification")
        self.history.qualifications.append(
            {
                **summary,
                "dispatch": self.opening_name,
                "activity_coverage": coverage,
                "new_primary_reviews": 0,
                "secondary_reviews": 0,
                "disagreements": 0,
                "adjudications": 0,
            }
        )
        self.history.sequences[self.opening_name] = self.sequence
        self.history.evidence = [opening_proof]
