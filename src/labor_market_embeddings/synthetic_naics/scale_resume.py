"""Resume the ordinary scale ledger from one independently verified opening wave."""

import json
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_ledger import SLOT_FORMAT, ScaleLedger, screen_snapshot
from .scale_requalification import (
    COHORT,
    PARENT_ROUNDS,
    TARGETS,
    TOURS,
    WATER,
    _owned_path,
    _separate_roots,
    combined_opening_reviews,
    verified_opening,
)
from .scale_review import _FILES as REVIEW_STAGES
from .scale_review import ReviewHistory, read_review_history, review_state

OPENING = "opening/w001-requalified/receipt.json"


class Opening:
    """Read-only evidence reconstructed while the stopped and requalified roots are locked."""

    def __init__(self, snapshot, report, digest):
        ledger, _, _, corpus, _ = snapshot
        parent = ledger.parent_history
        child = read_review_history(ledger, require_latest=True)
        judged, activities = combined_opening_reviews(parent, child)
        self.sequence = max(parent.sequences.values()) + 1
        self.report = report
        self.screen = ledger.read_full_screen()
        self.fresh_reviews = set(child.judged["review_id"])
        self.retired = set(
            self.screen.filter(
                (pl.col("origin") == "parent") & pl.col("code").is_in(TARGETS)
            )["example_id"]
        )
        self.incumbents = set(
            self.screen.filter(pl.col("origin") == "parent")["example_id"]
        )
        self.original_request = ledger.parent._verify(f"requests/{COHORT}")
        original = ledger.parent.read_requests(1, 1)[0]
        revised = ledger.read_requests(1, 1)[0]
        self.plans = {**original, **revised}
        self.spent = set()
        self.request_order = {}
        self.source_roots = {}
        parent_order = {
            digest: parent.sequences[Path(path).parent.name]
            for path, digest in parent.evidence
        }
        for source, names in ((ledger.parent, PARENT_ROUNDS), (ledger, (COHORT,))):
            for name in names:
                req, sha = source._verify(f"requests/{name}")
                order = (
                    parent.sequences[name] if source is ledger.parent else self.sequence
                )
                reviewed_before_export = (
                    max(
                        (
                            parent_order[d]
                            for d in req["review_evidence"].values()
                            if d in parent_order
                        ),
                        default=0,
                    )
                    if source is ledger.parent
                    else max(parent.sequences.values())
                )
                self.request_order[sha] = (order, reviewed_before_export)
                self.spent.update(
                    (req["round"], code) for code in req["batches"].values()
                )
        for origin, sha in (
            self.screen.select("origin", "batch_sha256").unique().iter_rows()
        ):
            self.source_roots[sha] = (
                ledger.parent.root if origin == "parent" else ledger.root
            )
        occupied = set(corpus.select("code", "slot").iter_rows())
        gaps = [
            {"code": c, "slot": s}
            for c in sorted(self.plans)
            for s in SLOT_FORMAT
            if (c, s) not in occupied
        ]
        summary = {
            **child.qualifications[-1],
            "dispatch": "w001-requalified",
            "decision": "pass",
            "sequence": self.sequence,
            "first_round": report["historical_first_round"],
            "wave_rates": {"1": report["historical_first_round"]},
            "quota_deficits": gaps,
            "repairs": [{**gap, "reason": "quota"} for gap in gaps],
            "activity_coverage": {
                c: {**a, "confirmed_activity_ids": sorted(a["selected_counts"])}
                for c, a in report["activity_coverage"].items()
            },
            "recurring_pairs": report["recurring_pairs"],
        }
        self.history = ReviewHistory(
            judged=judged,
            activities=activities,
            qualifications=[*parent.qualifications, summary],
            evidence=[(OPENING, digest)],
            original_eligible=parent.original_eligible | child.original_eligible,
            sequences={"w001-requalified": self.sequence},
        )

    def review_history(self):
        return deepcopy(self.history)

    def screen_candidates(self, candidates, references, confirmed_ids):
        screened = screen_snapshot(
            candidates,
            references,
            confirmed_ids=set(confirmed_ids),
            incumbent_ids=self.incumbents,
        )
        return screened.with_columns(
            (pl.col("active") & ~pl.col("example_id").is_in(self.retired)).alias(
                "active"
            ),
            pl.col("origin").fill_null("resumed"),
        )

    def check_coverage(self, code, coverage, selected):
        """Keep the stricter approved requalification activity criteria live."""
        counts = Counter(row["activity_id"] for row in selected)
        if code == WATER:
            coverage["passes"] &= all(
                counts[a] >= 2 for a in ("still", "naturally_carbonated")
            )
        elif code == TOURS:
            coverage["passes"] &= bool(
                coverage["scope_exception"] == self.plans[TOURS]["scope_exception"]
                and counts["tour_assembly"]
            )


def _sources(run, binding):
    if str(run.resolve()) != binding["run_dir"]:
        raise ValueError("Resume ledger belongs to a different output directory")
    parent = Path(binding["parent_dir"])
    child = Path(binding["continuation_dir"])
    for source in (parent, child):
        _separate_roots(source, run)
    return verified_opening(
        parent,
        child,
        Path(binding["qualification"]),
        expected_sha256=binding["expected_sha256"],
        policy=binding["policy"],
    )


def _check_output_paths(run):
    # The writer may share a filesystem with the preserved source ledgers.
    # Reject aliases before inspecting or publishing any managed artifact.
    _owned_path(run, "receipt.json")
    for stage in (
        "opening",
        "requests",
        "responses",
        "screens",
        *REVIEW_STAGES,
        "assemblies",
        "releases",
    ):
        directory = _owned_path(run, stage)
        if directory.exists() and any(
            path.is_symlink() for path in directory.rglob("*")
        ):
            raise ValueError("Resume evidence is outside its expected location")


def prepare_resume(args):
    run = args.run_dir
    binding = {
        "schema_version": 1,
        "stage": "resume",
        "run_dir": str(run.resolve()),
        "parent_dir": str(args.parent_run_dir.resolve()),
        "continuation_dir": str(args.continuation_run_dir.resolve()),
        "qualification": str(args.qualification.resolve()),
        "expected_sha256": args.expected_sha256,
        "policy": json.loads(args.policy.read_bytes()),
        "files": {OPENING: args.expected_sha256},
    }
    _check_output_paths(run)
    with _sources(run, binding):
        run.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=run.parent) as temporary:
            stage = Path(temporary) / "resume"
            proof = stage / OPENING
            proof.parent.mkdir(parents=True)
            proof.write_bytes(
                _verified(
                    args.qualification.parent,
                    args.qualification.name,
                    args.expected_sha256,
                )
            )
            (stage / "receipt.json").write_bytes(_json(binding))
            if run.exists() and not (run / "receipt.json").is_file():
                raise ValueError(
                    "Resume output directory already exists without a binding"
                )
            _publish(stage, run)


class ResumedLedger(ScaleLedger):
    def __init__(self, run, prepared, opening, binding):
        super().__init__(run, prepared, review_state)
        self.opening = opening
        self.binding = binding

    @contextmanager
    def _publication_lock(self):
        with super()._publication_lock():
            _check_output_paths(self.root)
            yield

    def _check_prepare(self, seen):
        super()._check_prepare(seen)
        seen[f"requests/{COHORT}"] = self.opening.original_request

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=True
    ):
        # A long-lived worker can ingest many batches from one ledger. Dispatch always
        # takes a fresh proof, including on replay, under both source read locks.
        with _sources(self.root, self.binding):
            return super().requests(
                wave, round_no, tranche, design, require_prior_qualification=True
            )


def open_resumed(run: Path) -> ScaleLedger:
    _check_output_paths(run)
    raw = (run / "receipt.json").read_bytes()
    binding = json.loads(raw)
    if binding.get("files") != {OPENING: binding["expected_sha256"]}:
        raise ValueError("Resume ledger differs from its bound qualification")
    _verified(run, OPENING, binding["expected_sha256"])
    with _sources(run, binding) as (snapshot, report):
        ledger = snapshot[0]
        opening = Opening(snapshot, report, binding["expected_sha256"])
        prepared = (
            ledger.parent.config,
            ledger.references,
            ledger.manifest,
            _hash(raw),
        )
        return ResumedLedger(run, prepared, opening, binding)
