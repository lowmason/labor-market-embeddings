"""Use the signed Plan 14 survivor corpus and retain cumulative screen history."""

import json
from collections import defaultdict
from pathlib import Path

import polars as pl

from . import scale_review as review
from . import scale_wave8_execution as predecessor
from . import scale_wave8_requalification as source
from . import scale_wave8_requalification_release as release
from .cli import _hash, _json
from .scale_ledger import SLOT_FORMAT
from .scale_resume import _owned_bytes
from .scale_wave8_opening import Wave8Opening

OPENING_NAME = "w008-requalified"
PASS_SHA256 = "9491d1b17a19ffcb4b971567e4309d8f7989f0921c02cbf4c09a0f0a52b53255"


def _signed_corpus(run, pass_sha):
    passed, status = source._receipt_files(run, "scoped-pass", pass_sha)
    if pass_sha != PASS_SHA256 or json.loads(status["status.json"]) != {
        "decision": "pass",
        "wave": 8,
        "fitting_status": "out_of_scope",
    }:
        raise ValueError("Missing signed Plan 14 scoped pass")
    approval = json.loads(
        _owned_bytes(run, "replay-approval.json", release.REPLAY_SHA256)
    )
    if (
        approval["decision"] != "pass"
        or approval["reviewer_id"] != release.REPLAY_REVIEWER
        or passed["parents"]
        != {
            "replay": release.REPLAY_SHA256,
            "qualification": approval["files"]["qualification/receipt.json"],
        }
    ):
        raise ValueError("Missing independent Plan 14 approval")
    qualified, files = source._receipt_files(
        run, "qualification", passed["parents"]["qualification"]
    )
    report = json.loads(files["report.json"])
    assembly_sha = approval["files"]["assembly/receipt.json"]
    if (
        qualified["parents"]["assembly"] != assembly_sha
        or qualified["parents"]["held_qualification"]
        != source.PINS[f"{source.QUALIFICATION}/receipt.json"]
        or qualified["parents"]["held_release"]
        != source.PINS[f"{source.RELEASE_PATH}/receipt.json"]
        or report["decision"] != "pass"
        or report["comparison_status"] != "clear"
        or report["fitting_status"] != "out_of_scope"
    ):
        raise ValueError("Unexpected signed Wave 8 qualification")
    _, assembly = source._receipt_files(run, "assembly", assembly_sha)
    return pl.read_parquet(assembly["corpus.parquet"]), report


def _historical_stages(root, tranches, qualification_pin, parent_pin):
    """Follow ordinary tranches from the pinned terminal qualification."""
    stages = []
    for name in reversed(tranches):
        receipt, files = source._receipt_files(
            root, f"qualifications/{name}", qualification_pin
        )
        screen, frames = source._receipt_files(
            root, f"screens/{name}", receipt["screen_sha256"]
        )
        label_pin = receipt["parents"]["review-labels"]
        _, labels = source._receipt_files(root, f"review-labels/{name}", label_pin)
        stages.append(
            (
                screen,
                pl.read_ndjson(frames["screened.jsonl"], infer_schema_length=None),
                json.loads(files["summary.json"]),
                [
                    {**row, "judgment_sha256": label_pin}
                    for row in review._load_lines(labels["judged.jsonl"])
                ],
                [
                    {**row, "activity_sha256": qualification_pin}
                    for row in review._load_lines(files["activities.jsonl"])
                ],
            )
        )
        qualification_pin = receipt["prior_qualification"]
    if qualification_pin != parent_pin:
        raise ValueError("Historical parent qualification changed")
    return list(reversed(stages))


def _wave8_stages(root):
    """Replay the Wave 8 tranches for the existing Wave 9 operator."""
    return _historical_stages(
        root,
        source.HELD_TRANCHES,
        source.PINS[f"{source.QUALIFICATION}/receipt.json"],
        predecessor.PASS_SHA256,
    )


def _survivor_screen(screen, corpus):
    ids = corpus["example_id"]
    available = screen.filter(pl.col("active") & pl.col("mechanically_eligible"))[
        "example_id"
    ]
    if ids.n_unique() != len(ids) or not set(ids) <= set(available):
        raise ValueError("Unavailable or duplicate prior survivor")
    return screen.with_columns(
        pl.col("example_id").is_in(ids.implode()).alias("active")
    )


def _project_activities(activities, corpus, reviewed):
    evidence = defaultdict(list)
    for eid, code in corpus.select("example_id", "code").iter_rows():
        evidence[code].append(reviewed[eid])
    projected = []
    for audit in activities.iter_rows(named=True):
        rows = evidence.pop(audit["code"], [])
        confirmed = {row["activity_id"] for row in rows}
        reviews = {row["review_id"] for row in rows}
        if (
            not audit["diversity_verified"]
            or not reviews <= set(audit["review_ids"])
            or not confirmed <= set(audit["confirmed_activity_ids"])
            or len(confirmed) < (1 if audit["scope_exception"] else 2)
        ):
            raise ValueError("Invalid survivor activity evidence")
        projected.append(
            {
                **audit,
                "confirmed_activity_ids": sorted(confirmed),
                "review_ids": sorted(reviews),
                "rejected_review_ids": [],
                "boundary_review_ids": sorted(
                    reviews.intersection(audit["boundary_review_ids"])
                ),
            }
        )
    if evidence:
        raise ValueError("Missing survivor activity evidence")
    return review._frame(projected)


class Wave9Opening(Wave8Opening):
    """Expose Plan 14's verified selection as the Wave 9 historical prefix."""

    wave = 8
    bounded_wave = 9
    opening_name = OPENING_NAME
    held_tranches = source.HELD_TRANCHES
    held_qualification = source.PINS[f"{source.QUALIFICATION}/receipt.json"]
    held_parent = predecessor.PASS_SHA256
    corpus_reader = staticmethod(_signed_corpus)
    expected_counts = (19_833, 21_637, 800)

    def __init__(self, parent_root, source_root, initial_sha, *, opening_proof):
        with predecessor.verified_execution(parent_root) as parent:
            self._load(parent, source_root, initial_sha, opening_proof)

    def _load(self, parent, source_root, initial_sha, opening_proof):
        self.corpus, self.report = self.corpus_reader(source_root, opening_proof[1])
        self.prior_opening = previous = parent.opening
        self.original_request = previous.original_request
        self.history = previous.review_history()
        self.source_roots = dict(previous.source_roots)
        self.request_order = dict(previous.request_order)
        self.spent = set(previous.spent)
        self.fresh_reviews = previous.fresh_reviews.copy()
        activities = {r["code"]: r for r in self.history.activities.to_dicts()}
        all_judgments = []
        stages = _historical_stages(
            parent.root, self.held_tranches, self.held_qualification, self.held_parent
        )
        for name, (rec, _, summary, judgments, changed) in zip(
            self.held_tranches, stages, strict=True
        ):
            request = rec["parents"][f"requests/{name}"]
            sequence = rec["sequence"]
            self.request_order[request] = (sequence, sequence - 1)
            self.source_roots.update(
                (digest, parent.root)
                for path, digest in rec["parents"].items()
                if path.startswith("responses/")
            )
            self.history.sequences[name] = sequence
            self.history.qualifications.append(summary)
            all_judgments.extend(judgments)
            activities.update((r["code"], r) for r in changed)
        _, initial, _, _, _ = stages[0]
        _, terminal, summary, _, _ = stages[-1]
        self.sequence = summary["sequence"]
        self.request_order[initial_sha] = (self.sequence + 1, self.sequence)
        self.historical_wave_rates = summary["wave_rates"]
        self.history.original_eligible.update(
            initial.filter(
                (pl.col("wave") == self.wave) & pl.col("mechanically_eligible")
            )["example_id"]
        )
        self.history.judged = review._combine(self.history.judged, all_judgments)
        self.incumbents = set(self.corpus["example_id"])
        self.retired = set(terminal["example_id"]) - self.incumbents
        self.screen = _survivor_screen(terminal, self.corpus)
        self.plans = {**previous.plans, **parent.read_requests(self.wave, 1)[0]}
        self._check_inventory(summary)
        _, reviewed = review._joined(self.screen, self.history.judged)
        self.selected_ids = defaultdict(set)
        self._verify_selection(reviewed)
        self.history.activities = _project_activities(
            review._frame(list(activities.values())), self.corpus, reviewed
        )
        self._seal_history(summary, reviewed, opening_proof)

    def _check_inventory(self, summary):
        prior = self.prior_opening.corpus
        retained = self.corpus.filter(
            pl.col("example_id").is_in(prior["example_id"].implode())
        )
        codes = set(self.corpus["code"])
        counts = self.report["counts"]
        admitted, attempted, opened = self.expected_counts
        if (
            (self.corpus.height, counts["admitted"]) != (admitted, admitted)
            or (self.screen.height, counts["attempted"]) != (attempted, attempted)
            or (len(codes), self.report["opened_codes"]) != (opened, opened)
            or set(self.plans) != codes
            or not retained.equals(prior)
            or not set(self.screen["request_sha256"]) <= self.request_order.keys()
            or _hash(_json(summary["first_round"])) != self.report["first_round_sha256"]
            or _hash(_json(self.historical_wave_rates))
            != self.report["wave_rates_sha256"]
            or summary["decision"] != "pass"
            or set(self.historical_wave_rates) != set(map(str, range(1, self.wave + 1)))
            or not all(rate["passes"] for rate in self.historical_wave_rates.values())
        ):
            raise ValueError(
                f"Wave {self.bounded_wave} opening history differs from the signed inventory"
            )

    def _seal_history(self, summary, reviewed, opening_proof):
        boundary_ids = set(self.history.activities["boundary_review_ids"].explode())
        pairs = review._pairs(
            reviewed.values(), boundary_ids, continuation_review_ids=self.fresh_reviews
        )
        if (
            len(pairs) != self.report["resolved_recurring_pairs"]
            or [pair["codes"] for pair in pairs]
            != [pair["codes"] for pair in summary["recurring_pairs"]]
            or any(pair["status"] != "resolved" for pair in pairs)
        ):
            raise ValueError("Opening recurring-pair evidence changed")
        occupied = set(self.corpus.select("code", "slot").iter_rows())
        quota = [
            {"code": code, "slot": slot}
            for code in sorted(self.plans)
            for slot in SLOT_FORMAT
            if (code, slot) not in occupied
        ]
        if len(quota) != self.report["opened_quota_gaps"]:
            raise ValueError("Invalid signed opening quota")
        coverage = {
            audit["code"]: {
                **summary["activity_coverage"][audit["code"]],
                "confirmed_activity_ids": audit["confirmed_activity_ids"],
            }
            for audit in self.history.activities.iter_rows(named=True)
        }
        self.history.qualifications[-1] = {
            **summary,
            "dispatch": self.opening_name,
            "activity_coverage": coverage,
            "recurring_pairs": pairs,
            "quota_deficits": quota,
            "repairs": [{**gap, "reason": "quota"} for gap in quota],
        }
        self.history.sequences[Path(opening_proof[0]).parent.name] = self.sequence
        self.history.evidence = [opening_proof]

    def check_coverage(self, code, coverage, selected):
        if code in self.prior_opening.selected_ids:
            self.prior_opening.check_coverage(code, coverage, selected)
        if code in self.selected_ids:
            scope = self.history.qualifications[-1]["activity_coverage"][code]
            coverage["passes"] &= (
                coverage["scope_exception"] == scope["scope_exception"]
            )

    def scoped_generators_for(self, *identity):
        return self.prior_opening.scoped_generators_for(*identity)
