"""Resume the ordinary scale ledger from one independently verified opening wave."""

import fcntl
import json
import os
from collections import Counter
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_ledger import SLOT_FORMAT, ScaleLedger, _dispatch, screen_snapshot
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

    wave = 1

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


WAVE3_PROOF = "opening/w003-requalified/receipt.json"
WAVE4_TRANCHES = ("w004-r1-initial", "w004-r2-repair", "w004-r3-repair")
_VERIFIED_DISPATCH = ContextVar("verified_wave3_dispatch", default=None)


@contextmanager
def _locked_wave3_sources(run, binding):
    from .scale_wave3 import _read_preflight

    child = Path(binding["continuation_dir"])
    sources = json.loads(_read_preflight(child)["source-fingerprints.json"])
    roots = {child.resolve(), *(Path(root).resolve() for root in sources["roots"])}
    with ExitStack() as stack:
        for root in sorted(roots):
            _separate_roots(root, run)
            descriptor = os.open(root, os.O_RDONLY)
            stack.callback(os.close, descriptor)
            fcntl.flock(descriptor, fcntl.LOCK_SH)
        yield


def _wave3_snapshot(run, binding):
    from .scale_wave3 import open_cohort, verify_fingerprints
    from .scale_wave3_selection import verified_qualification

    if binding.get("run_dir") != str(run.resolve()):
        raise ValueError("Wave 3 dispatch belongs to a different output directory")
    child = Path(binding["continuation_dir"])
    parent_dir = Path(binding["parent_dir"])
    _separate_roots(child, run)
    _separate_roots(parent_dir, run)
    qualification = Path(binding["qualification"])
    if qualification.resolve() != qualification or not qualification.is_relative_to(
        child / "requalifications"
    ):
        raise ValueError("Qualification outside its bound continuation")
    ledger = open_cohort(child)
    if (
        ledger.parent.root.resolve() != parent_dir
        or ledger.prepare_sha256 != binding["cohort_sha256"]
    ):
        raise ValueError("Qualification belongs to a different stopped lineage")
    verify_fingerprints(ledger)
    corpus, report, history = verified_qualification(
        ledger, qualification, binding["expected_sha256"]
    )
    if report.get("decision") != "pass" or report.get("comparison_status") != "clear":
        raise ValueError("Wave 3 qualification is held")
    return ledger, corpus, report, history


class Wave3Opening(Opening):
    wave = 3

    def __init__(self, snapshot, digest):
        ledger, corpus, report, history = snapshot
        parent = ledger.parent
        old = parent.opening
        self.report = report
        self.history = deepcopy(history)
        self.history.evidence = [(WAVE3_PROOF, digest)]
        self.sequence = max(ledger.parent_history.sequences.values()) + 1
        last = self.history.qualifications[-1]
        if last["decision"] != "pass" or set(last["wave_rates"]) != {"1", "2", "3"}:
            raise ValueError("Missing cumulative wave 3 passing history")
        self.screen = ledger.read_full_screen()
        self.incumbents = set(self.screen["example_id"])
        self.retired = self.incumbents - set(corpus["example_id"])
        # Keep every historical text for the mechanical screen. Only the ordinary
        # surviving selection is eligible to carry forward into another assembly.
        self.screen = self.screen.with_columns(
            (pl.col("active") & ~pl.col("example_id").is_in(self.retired)).alias(
                "active"
            )
        )
        self.plans = dict(old.plans)
        for wave in (2, 3):
            self.plans.update(parent.read_requests(wave, 1)[0])
        self.plans.update(ledger.design)
        self.original_request = old.original_request
        self.spent = set(old.spent)
        self.fresh_reviews = old.fresh_reviews | set(
            history.judged.filter(
                pl.col("example_id").is_in(
                    ledger.read_screen(3, 1)[0]["example_id"].to_list()
                )
            )["review_id"]
        )
        self.request_order = dict(old.request_order)
        self.source_roots = dict(old.source_roots)
        for source in (parent, ledger):
            for name in source._names("requests"):
                req, sha = source._verify(f"requests/{name}")
                self.spent.update(
                    (req["round"], code) for code in req["batches"].values()
                )
                reviews = dict(ledger.parent_history.evidence)
                sequence = (
                    ledger.parent_history.sequences[name]
                    if source is parent
                    else self.sequence
                )
                self.request_order[sha] = (
                    sequence,
                    max(
                        (
                            ledger.parent_history.sequences.get(
                                Path(k).parent.name, old.sequence
                            )
                            for k, d in req["review_evidence"].items()
                            if reviews.get(k) == d
                        ),
                        default=self.sequence - 1 if source is ledger else old.sequence,
                    ),
                )
            for name in source._names("responses"):
                raw = (source.root / "responses" / name / "receipt.json").read_bytes()
                self.source_roots[_hash(raw)] = source.root

    def check_coverage(self, code, coverage, selected):
        from .scale_wave3 import TARGETS as wave3_targets

        super().check_coverage(code, coverage, selected)
        if code in wave3_targets:
            counts = Counter(row["activity_id"] for row in selected)
            coverage["passes"] &= all(
                counts[a] >= 2 for a in self.plans[code]["activities"]
            )


class Wave3Dispatch(ScaleLedger):
    """Consume a current, replayed pass at the ordinary request boundary."""

    def __init__(self, run, binding, snapshot):
        ledger = snapshot[0]
        super().__init__(
            run,
            (
                ledger.parent.config,
                ledger.references,
                ledger.manifest,
                _hash(_json(binding)),
            ),
            review_state,
        )
        self.binding = binding
        self.opening = Wave3Opening(snapshot, binding["expected_sha256"])
        self._wave4_digests = {}

    @contextmanager
    def _current_dispatch(self):
        if _VERIFIED_DISPATCH.get() is self and self._source_locks_held:
            yield self
            return
        with verified_wave3_dispatch(self.root) as current:
            if current.prepare_sha256 != self.prepare_sha256:
                raise ValueError("Dispatch binding differs from the opened ledger")
            yield current

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=True
    ):
        with self._current_dispatch() as current:
            return current._qualified_requests(wave, round_no, tranche, design)

    def read_batch(self, batch_id):
        with self._current_dispatch() as current:
            return ScaleLedger.read_batch(current, batch_id)

    def ingest(self, batch_id, raw, model_version, settings):
        with self._current_dispatch() as current:
            return ScaleLedger.ingest(current, batch_id, raw, model_version, settings)

    def _qualified_requests(self, wave, round_no, tranche, design):
        if _dispatch(wave, round_no, tranche) not in WAVE4_TRANCHES:
            raise ValueError(
                "The wave 3 pass releases only the bounded wave 4 tranches"
            )
        return super().requests(
            wave, round_no, tranche, design, require_prior_qualification=True
        )

    def _plan_request(
        self,
        wave,
        round_no,
        cohort,
        latest,
        seen,
        prior_requests,
        *,
        require_prior_qualification,
    ):
        prefix = WAVE4_TRANCHES[: round_no - 1]
        if tuple(prior_requests) != prefix or (latest and latest[1]) != (
            prefix[-1] if prefix else None
        ):
            raise ValueError(
                "Wave 4 tranches require the preceding qualified dispatch in order"
            )
        slots, parents, state = super()._plan_request(
            wave,
            round_no,
            cohort,
            latest,
            seen,
            prior_requests,
            require_prior_qualification=True,
        )
        evidence = dict(state.evidence)
        if evidence.get(WAVE3_PROOF) != self.binding["expected_sha256"] or set(
            evidence
        ) != {WAVE3_PROOF, *(f"qualifications/{name}/receipt.json" for name in prefix)}:
            raise ValueError("Wave 4 request lacks the bound qualification history")
        return slots, parents, state

    def _design(self, wave, supplied):
        from .scale_wave3 import WAVE4_DESIGN_SHA256

        checked = super()._design(wave, supplied)
        if wave != 4 or _hash(_json(checked)) != WAVE4_DESIGN_SHA256:
            raise ValueError("Wave 4 requires its approved manifest design")
        return {
            c: checked[c] for c in self.manifest.filter(pl.col("wave") == wave)["code"]
        }

    def _verify(self, key, expected=None, *, seen=None):
        seen = {} if seen is None else seen
        if not key.startswith("requests/") or key in seen:
            return super()._verify(key, expected, seen=seen)
        name = key.removeprefix("requests/")
        if name not in WAVE4_TRANCHES:
            raise ValueError(
                "Wave 3 qualification releases only the bounded wave 4 tranches"
            )
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            round_no = WAVE4_TRANCHES.index(name) + 1
            if name not in self._wave4_digests:
                self._wave4_digests[name] = self._canonical_wave4_digest(round_no, seen)
            canonical = self._wave4_digests[name]
            if expected is not None and expected != canonical:
                raise ValueError(
                    "Parent digest differs from the canonical wave 4 request"
                )
            receipt, digest = super()._verify(key, canonical, seen=seen)
            if round_no > 1:
                previous = WAVE4_TRANCHES[round_no - 2]
                self._verify_locked_review(
                    previous,
                    receipt["review_evidence"][
                        f"qualifications/{previous}/receipt.json"
                    ],
                )
            return receipt, digest

    def _verify_locked_review(self, name, qualification_digest):
        # The canonical repair receipt pins the qualification and its entire review DAG.
        # Check all live payloads even when the expensive request rendering is cached.
        pending = [("qualifications", qualification_digest)]
        checked = set()
        while pending:
            stage, digest = pending.pop()
            if (stage, digest) in checked:
                continue
            directory = _owned_path(self.root, Path(stage) / name)
            record = json.loads(_verified(directory, "receipt.json", digest))
            for filename, checksum in record["files"].items():
                _verified(directory, filename, checksum)
            pending.extend(record["parents"].items())
            checked.add((stage, digest))

    def _request_contents(
        self, name, wave, round_no, tranche, cohort, slots, parents, state
    ):
        metadata, files = super()._request_contents(
            name, wave, round_no, tranche, cohort, slots, parents, state
        )
        scheduled = set(metadata["batches"].values())
        return {
            **metadata,
            "manifest_order": [c for c in cohort if c in scheduled],
        }, files

    def _canonical_wave4_digest(self, round_no, seen):
        from .scale_requalification import _verified_node
        from .scale_wave3 import WAVE4_DESIGN_SHA256

        directory = _owned_path(self.root, f"requests/{WAVE4_TRANCHES[0]}")
        design = json.loads(_verified(directory, "design.json", WAVE4_DESIGN_SHA256))
        cohort = self._design(4, design)
        prefix = WAVE4_TRANCHES[: round_no - 1]
        latest = None
        # Only screens before the request may contribute slots or qualification evidence.
        for offset, prior in enumerate(prefix, 1):
            receipt, digest = self._verify(f"screens/{prior}", seen=seen)
            if receipt["previous_screen"] != (latest and latest[1]) or (
                receipt["sequence"] != self.opening.sequence + offset
            ):
                raise ValueError("Broken wave 4 screen sequence")
            latest = receipt["sequence"], prior, receipt, digest
        slots, parents, state = self._plan_request(
            4, round_no, cohort, latest, seen, prefix, require_prior_qualification=True
        )
        name = WAVE4_TRANCHES[round_no - 1]
        metadata, files = self._request_contents(
            name,
            4,
            round_no,
            "initial" if round_no == 1 else "repair",
            cohort,
            slots,
            parents,
            state,
        )
        return _hash(_json(_verified_node(self, f"requests/{name}", metadata, files)))

    def _publish_node(self, key, metadata, files):
        if key.startswith(("assemblies/", "releases/")) and self._names("screens"):
            raise ValueError(
                "Later selection requires a new isolated exclusion and comparison"
            )
        return super()._publish_node(key, metadata, files)


def prepare_wave3_resume(args):
    run = args.run_dir
    child = args.continuation_run_dir.resolve()
    binding = {
        "schema_version": 1,
        "stage": "wave3-dispatch",
        "run_dir": str(run.resolve()),
        "parent_dir": str(args.parent_run_dir.resolve()),
        "continuation_dir": str(child),
        "cohort_sha256": _hash(_owned_path(child, "receipt.json").read_bytes()),
        "qualification": str(args.qualification.resolve()),
        "expected_sha256": args.expected_sha256,
        "files": {WAVE3_PROOF: args.expected_sha256},
    }
    _check_output_paths(run)
    with _locked_wave3_sources(run, binding):
        _wave3_snapshot(run, binding)
        run.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=run.parent) as temporary:
            stage = Path(temporary) / "dispatch"
            proof = stage / WAVE3_PROOF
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
                raise ValueError("Dispatch root already exists without a binding")
            _publish(stage, run)


@contextmanager
def verified_wave3_dispatch(run):
    _check_output_paths(run)
    binding = json.loads((run / "receipt.json").read_bytes())
    if binding.get("run_dir") != str(run.resolve()):
        raise ValueError("Wave 3 dispatch belongs to a different output directory")
    if binding.get("files") != {WAVE3_PROOF: binding["expected_sha256"]}:
        raise ValueError("Invalid wave 3 dispatch binding")
    _verified(run, WAVE3_PROOF, binding["expected_sha256"])
    with _locked_wave3_sources(run, binding):
        ledger = Wave3Dispatch(run, binding, _wave3_snapshot(run, binding))
        ledger._source_locks_held = True
        token = _VERIFIED_DISPATCH.set(ledger)
        try:
            yield ledger
        finally:
            ledger._source_locks_held = False
            _VERIFIED_DISPATCH.reset(token)


def open_wave3_dispatch(run):
    with verified_wave3_dispatch(run) as ledger:
        return ledger
