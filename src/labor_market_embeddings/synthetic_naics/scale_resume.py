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
from threading import get_ident

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_ledger import (
    SLOT_FORMAT,
    ReviewState,
    ScaleLedger,
    _dispatch,
    _dump,
    _generator_ids,
    _ndjson,
    screen_snapshot,
)
from .scale_requalification import (
    COHORT,
    PARENT_ROUNDS,
    TARGETS,
    TOURS,
    WATER,
    _owned_path,
    _separate_roots,
    _verified_node,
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


def _verify_locked_review(ledger, name, qualification_digest):
    # The canonical repair receipt pins the qualification and its entire review DAG.
    # Check all live payloads even when the expensive request rendering is cached.
    pending = [("qualifications", qualification_digest)]
    checked = set()
    while pending:
        stage, digest = pending.pop()
        if (stage, digest) in checked:
            continue
        relative = Path(stage) / name
        record = json.loads(
            _owned_bytes(ledger.root, relative / "receipt.json", digest)
        )
        for filename, checksum in record["files"].items():
            _owned_bytes(ledger.root, relative / filename, checksum)
        pending.extend(record["parents"].items())
        checked.add((stage, digest))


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
                _verify_locked_review(
                    self,
                    previous,
                    receipt["review_evidence"][
                        f"qualifications/{previous}/receipt.json"
                    ],
                )
            return receipt, digest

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


WAVE4_CHECKPOINT_SHA256 = (
    "4b061639e3fc3974d9c4110e955d4e6d8cd262120800681a75ea094071aab722"
)
WAVE4_REPLAY_SHA256 = "242e7ef5d0b24561a9a300b2123eb562f925f5ed9d6ed39be0a5b352bd8838c1"
WAVE5_DESIGN_SHA256 = "a6b5bd243195abad5c75b45103ebd75857909cd6abe2b1fd29d0f53b69f42937"
WAVE5_AUDIT_SHA256 = "afa211e73b994a488b81822b4b21615e594798120d688878e0190e410c218e76"
WAVE4_PROOF = "opening/w004-requalified/receipt.json"
WAVE5_TRANCHES = ("w005-r1-initial", "w005-r2-repair", "w005-r3-repair")
WAVE5_REQUEST = f"requests/{WAVE5_TRANCHES[0]}"
_WAVE4_DISPATCH = ContextVar("wave4_dispatch", default=None)


def is_wave4_dispatch_dir(run):
    from .scale_wave4 import COHORT_PATH

    return run.resolve().parts[-2:] == (COHORT_PATH.parent.name, "dispatch")


def _check_wave4_dispatch_root(run):
    if run.absolute() != run.resolve() or not is_wave4_dispatch_dir(run):
        raise ValueError("Expected the wave 4 continuation's own dispatch directory")


def _wave4_binding(run):
    _check_wave4_dispatch_root(run)
    return {
        "schema_version": 1,
        "stage": "wave4-dispatch",
        "run_dir": str(run.resolve()),
        "checkpoint_sha256": WAVE4_CHECKPOINT_SHA256,
        "replay_sha256": WAVE4_REPLAY_SHA256,
        "design_sha256": WAVE5_DESIGN_SHA256,
        "design_audit_sha256": WAVE5_AUDIT_SHA256,
        "files": {WAVE4_PROOF: WAVE4_CHECKPOINT_SHA256},
    }


def _owned_bytes(root, relative, digest):
    path = _owned_path(root, relative)
    return _verified(path.parent, path.name, digest)


def _wave4_checkpoint(root):
    replay = json.loads(
        _owned_bytes(root, "operator/final-replay.json", WAVE4_REPLAY_SHA256)
    )
    files = replay["files"]
    fixed = {
        "receipt.json",
        "report.json",
        "corpus.parquet",
        "comparison.json",
        "exclusion.json",
        "surviving-candidates.jsonl",
    }
    checkpoint = _owned_path(root, f"qualifications/{WAVE4_CHECKPOINT_SHA256}")
    if (
        replay["decision"] != "pass"
        or replay["checkpoint_sha256"] != WAVE4_CHECKPOINT_SHA256
        or files.get("receipt.json") != WAVE4_CHECKPOINT_SHA256
        or set(files) != fixed
        or {p.name for p in checkpoint.iterdir()} != fixed
    ):
        raise ValueError("Incomplete or held wave 4 checkpoint replay")
    payload = {name: _owned_bytes(checkpoint, name, sha) for name, sha in files.items()}
    for phase in ("isolated-first", "isolated-replay"):
        for name in ("exclusion.json", "surviving-candidates.jsonl"):
            _owned_bytes(root, f"operator/census/{phase}/{name}", files[name])
    return payload


def _verify_wave4_selection(ledger, payload):
    from .scale_release import candidate_bytes, coverage_report
    from .scale_wave4 import COHORT, build_selection

    root = ledger.root.parent
    receipt = json.loads(payload["receipt.json"])
    parent = ledger.policy["parent"]
    _owned_bytes(
        ledger.root,
        f"qualifications/{COHORT}/receipt.json",
        receipt["cohort_qualification_sha256"],
    )
    _owned_bytes(
        root,
        "operator/census/held-replay.json",
        receipt["historical_comparison_sha256"],
    )
    proposal = json.loads(
        _owned_bytes(
            root,
            "operator/census/proposed-receipt.json",
            receipt["proposal_assembly_sha256"],
        )
    )
    _owned_bytes(
        root, "operator/proposed-candidates.jsonl", receipt["proposal_candidate_sha256"]
    )
    _owned_bytes(
        root, "operator/census/proposed-corpus.parquet", proposal["corpus_sha256"]
    )
    file_pins = {
        "candidate_sha256": "surviving-candidates.jsonl",
        "corpus_sha256": "corpus.parquet",
        "exclusion_sha256": "exclusion.json",
        "comparison_sha256": "comparison.json",
        "report_sha256": "report.json",
    }
    if (
        receipt["decision"] != "pass"
        or receipt["prepare_sha256"] != ledger.prepare_sha256
        or receipt["parent_stop_sha256"] != parent["stop_sha256"]
        or receipt["parent_checkpoint_sha256"] != parent["checkpoint_sha256"]
        or receipt["historical_comparison_sha256"]
        != parent["checkpoint_files"]["comparison.json"]
        or proposal["candidate_sha256"] != receipt["proposal_candidate_sha256"]
        or any(receipt[key] != _hash(payload[name]) for key, name in file_pins.items())
    ):
        raise ValueError("Wave 4 checkpoint differs from the verified lineage")
    corpus, score, history = build_selection(
        ledger, payload["surviving-candidates.jsonl"]
    )
    report = coverage_report(
        corpus,
        ledger.manifest,
        history.qualifications,
        json.loads(payload["comparison.json"]),
        assembly_sha256=receipt["assembly_sha256"],
    )
    opened = ledger.manifest.filter(pl.col("wave") <= 4)
    report.update(
        requalification=score,
        census_exclusion=json.loads(payload["exclusion.json"]),
        opened_codes=opened.height,
        opened_quota_gaps=opened.height * len(SLOT_FORMAT) - corpus.height,
        decision="pass",
    )
    if (
        not all(
            score[g] for g in ("precomparison_pass", "activity_pass", "confusion_pass")
        )
        or set(report["failed_activity_codes"]) & set(opened["code"])
        or report["unresolved_confusion_codes"]
        or {"unique_queries", "row_evidence"} & set(report["blocking_gates"])
        or report["comparison_status"] != "clear"
        or payload["report.json"] != _json(report)
        or candidate_bytes(corpus) != payload["surviving-candidates.jsonl"]
        or not corpus.equals(pl.read_parquet(payload["corpus.parquet"]))
    ):
        raise ValueError(
            "Wave 4 selection, witnesses or comparison do not support dispatch"
        )
    return corpus, report, history


@contextmanager
def _wave4_sources(run):
    from .scale_wave4 import verified_cohort

    root = run.parent
    design = json.loads(
        _owned_bytes(root, "operator/wave5-design.json", WAVE5_DESIGN_SHA256)
    )
    audit = json.loads(
        _owned_bytes(root, "operator/wave5-design-audit.json", WAVE5_AUDIT_SHA256)
    )
    if (
        audit["decision"] != "approved"
        or audit["audited_design"]["sha256"] != WAVE5_DESIGN_SHA256
    ):
        raise ValueError("Wave 5 design lacks independent approval")
    payload = _wave4_checkpoint(root)
    child = _owned_path(root, "cohort")
    with verified_cohort(child) as ledger:
        fd = os.open(child, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            ledger.verify_progress()
            selection = _verify_wave4_selection(ledger, payload)
            yield ledger, design, payload["receipt.json"], selection
        finally:
            os.close(fd)


def prepare_wave4_dispatch(run):
    binding = _wave4_binding(run)
    _check_output_paths(run)
    with _wave4_sources(run) as (_, _, receipt, _):
        if run.exists() and not (run / "receipt.json").is_file():
            raise ValueError("Dispatch directory exists without its bound receipt")
        with TemporaryDirectory(dir=run.parent) as temp:
            stage = Path(temp) / "dispatch"
            proof = stage / WAVE4_PROOF
            proof.parent.mkdir(parents=True)
            proof.write_bytes(receipt)
            (stage / "receipt.json").write_bytes(_json(binding))
            _publish(stage, run)


class Wave4Opening(Opening):
    """Carry the final Wave 4 selection and the complete verified attempt history."""

    wave = 4
    bounded_wave = 5

    def __init__(self, source, selection):
        corpus, self.report, history = selection
        parent = source.parent
        self.prior_opening = parent.opening
        self.history = deepcopy(history)
        self.history.evidence = [(WAVE4_PROOF, WAVE4_CHECKPOINT_SHA256)]
        last = self.history.qualifications[-1]
        self.sequence = self.history.sequences["w004-requalified"]
        if (
            last["decision"] != "pass"
            or last["sequence"] != self.sequence
            or set(last["wave_rates"]) != {"1", "2", "3", "4"}
        ):
            raise ValueError("Missing cumulative wave 4 passing history")
        self.historical_wave_rates = last["wave_rates"]
        self.screen = source.read_full_screen()
        self.incumbents = set(corpus["example_id"])
        self.retired = set(self.screen["example_id"]) - self.incumbents
        self.screen = self.screen.with_columns(
            (pl.col("active") & pl.col("example_id").is_in(self.incumbents)).alias(
                "active"
            )
        )
        self.plans = {
            **self.prior_opening.plans,
            **parent.read_requests(4, 1)[0],
            **source.design,
        }
        self.original_request = self.prior_opening.original_request
        self.spent = self.prior_opening.spent.copy()
        self.fresh_reviews = self.prior_opening.fresh_reviews | set(
            history.judged.filter(
                pl.col("example_id").is_in(
                    self.screen.filter(pl.col("origin") == "wave4_fresh")[
                        "example_id"
                    ].to_list()
                )
            )["review_id"]
        )
        self.request_order = self.prior_opening.request_order.copy()
        self.source_roots = self.prior_opening.source_roots.copy()
        parent_history = source.parent_history
        evidence_order = {
            digest: parent_history.sequences[Path(path).parent.name]
            for path, digest in parent_history.evidence
        }
        for ledger in (parent, source):
            for name in ledger._names("requests"):
                request, digest = ledger._verify(f"requests/{name}")
                self.spent.update(
                    (request["round"], code) for code in request["batches"].values()
                )
                self.request_order[digest] = (
                    parent_history.sequences[name]
                    if ledger is parent
                    else self.sequence,
                    max(
                        (
                            evidence_order[sha]
                            for sha in request["review_evidence"].values()
                            if sha in evidence_order
                        ),
                        default=self.prior_opening.sequence
                        if ledger is parent
                        else self.sequence - 1,
                    ),
                )
            for name in ledger._names("responses"):
                raw = _owned_path(
                    ledger.root, f"responses/{name}/receipt.json"
                ).read_bytes()
                self.source_roots[_hash(raw)] = ledger.root

    def check_coverage(self, code, coverage, selected):
        from .scale_wave4 import TARGET

        self.prior_opening.check_coverage(code, coverage, selected)
        if code == TARGET:
            counts = Counter(row["activity_id"] for row in selected)
            coverage["passes"] &= not coverage["scope_exception"] and all(
                counts[a] >= 2 for a in self.plans[code]["activities"]
            )


class Wave4Dispatch(ScaleLedger):
    """Continue the approved Wave 5 design from the frozen Wave 4 pass."""

    allow_local_publication = False
    wave = 5
    tranches = WAVE5_TRANCHES

    @property
    def opening_proof(self):
        return WAVE4_PROOF, WAVE4_CHECKPOINT_SHA256

    def _verified_dispatch(self):
        return verified_wave4_dispatch(self.root)

    def _check_dispatch_root(self):
        _check_wave4_dispatch_root(self.root)

    def __init__(self, run, source, design, binding, selection):
        super().__init__(
            run,
            (
                source.parent.config,
                source.references,
                source.manifest,
                _hash(_json(binding)),
            ),
            review_state,
        )
        normalized = super()._design(5, design)
        if _hash(_json(normalized)) != WAVE5_DESIGN_SHA256:
            raise ValueError("Wave 5 design differs from the approved manifest design")
        self.design = {
            code: normalized[code]
            for code in self.manifest.filter(pl.col("wave") == 5)["code"]
        }
        self.opening = Wave4Opening(source, selection)
        self._source_lock_owner = None
        self._request_digests = {}
        self._verified_payloads = {}

    def _holds_source_locks(self):
        return _WAVE4_DISPATCH.get() is self and self._source_lock_owner == get_ident()

    @contextmanager
    def _current_dispatch(self):
        if self._holds_source_locks():
            yield self
        else:
            with self._verified_dispatch() as ledger:
                if ledger.prepare_sha256 != self.prepare_sha256:
                    raise ValueError("Dispatch binding differs from the opened ledger")
                yield ledger

    @contextmanager
    def _publication_lock(self):
        if not self._holds_source_locks():
            raise ValueError(
                f"Publication requires verified Wave {self.wave - 1} source locks"
            )
        with super()._publication_lock():
            self._check_dispatch_root()
            _check_output_paths(self.root)
            yield

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=True
    ):
        self._check_tranche(wave, round_no, tranche)
        with self._current_dispatch() as current:
            return ScaleLedger.requests(
                current,
                wave,
                round_no,
                tranche,
                design,
                require_prior_qualification=True,
            )

    def _check_tranche(self, wave, round_no, tranche):
        name = _dispatch(wave, round_no, tranche)
        if name not in self.tranches:
            raise ValueError(
                f"The Wave {self.wave - 1} pass releases only the bounded Wave {self.wave} tranches"
            )

    def _design(self, wave, supplied):
        if wave != 5 or _hash(_json(supplied)) != WAVE5_DESIGN_SHA256:
            raise ValueError("Wave 5 design differs from its approved digest")
        return self.design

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
        prefix = self.tranches[: round_no - 1]
        if tuple(prior_requests) != prefix or (latest and latest[1]) != (
            prefix[-1] if prefix else None
        ):
            raise ValueError(
                f"Wave {self.wave} tranches require the preceding qualified dispatch in order"
            )
        if round_no == 1:
            return (
                self._initial_slots(cohort),
                {},
                ReviewState(evidence=(self.opening_proof,), released_wave=self.wave),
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
        proof_path, proof_digest = self.opening_proof
        if evidence.get(proof_path) != proof_digest or set(evidence) != {
            proof_path,
            *(f"qualifications/{name}/receipt.json" for name in prefix),
        }:
            raise ValueError(
                f"Wave {self.wave} repair lacks the bound qualification history"
            )
        previous = Path("qualifications") / prefix[-1]
        receipt = json.loads(
            _owned_bytes(
                self.root,
                previous / "receipt.json",
                evidence[str(previous / "receipt.json")],
            )
        )
        summary = json.loads(
            _owned_bytes(
                self.root, previous / "summary.json", receipt["files"]["summary.json"]
            )
        )
        return self._eligible_repair_slots(summary, slots), parents, state

    def _eligible_repair_slots(self, summary, slots):
        if summary["decision"] != "needs_repair":
            raise ValueError(
                f"Wave {self.wave} repair requires the preceding needs_repair qualification"
            )
        return slots

    def _request_contents(
        self, name, wave, round_no, tranche, cohort, slots, parents, state
    ):
        metadata, files = super()._request_contents(
            name, wave, round_no, tranche, cohort, slots, parents, state
        )
        scheduled = set(metadata["batches"].values())
        return {
            **metadata,
            "manifest_order": [code for code in cohort if code in scheduled],
        }, files

    def _canonical_request(self, name, seen):
        round_no = self.tranches.index(name) + 1
        prefix = self.tranches[: round_no - 1]
        latest = None
        for offset, prior in enumerate(prefix, 1):
            receipt, digest = self._verify(f"screens/{prior}", seen=seen)
            if receipt["previous_screen"] != (latest and latest[1]) or (
                receipt["sequence"] != self.opening.sequence + offset
            ):
                raise ValueError(f"Broken Wave {self.wave} screen sequence")
            latest = receipt["sequence"], prior, receipt, digest
        slots, parents, state = self._plan_request(
            self.wave,
            round_no,
            self.design,
            latest,
            seen,
            prefix,
            require_prior_qualification=True,
        )
        metadata, files = self._request_contents(
            name,
            self.wave,
            round_no,
            "initial" if round_no == 1 else "repair",
            self.design,
            slots,
            parents,
            state,
        )
        receipt = _verified_node(self, f"requests/{name}", metadata, files)
        return _hash(_json(receipt))

    def _verify_response_contents(self, name, receipt, seen):
        ((request_key, request_digest),) = receipt["parents"].items()
        request = seen[request_key][0]
        if name not in request["batches"]:
            raise ValueError(
                f"Wave {self.wave} response batch differs from verified request"
            )
        code = request["batches"][name]
        filename = f"{code}.jsonl"
        frozen = _ndjson(
            _owned_bytes(
                self.root, Path(request_key) / filename, request["files"][filename]
            )
        )
        raw = _owned_bytes(
            self.root,
            f"responses/{name}/responses.jsonl",
            receipt["files"]["responses.jsonl"],
        )
        settings = receipt["generation_config"]
        _generator_ids(settings)
        return self._response_contents(
            name,
            raw,
            receipt["model_version"],
            settings,
            frozen,
            request_key,
            request_digest,
        )

    def _verify_screen_contents(self, name, receipt, seen):
        round_no = self.tranches.index(name) + 1
        latest = None
        if round_no > 1:
            previous = self.tranches[round_no - 2]
            record, digest = self._verify(f"screens/{previous}", seen=seen)
            latest = record["sequence"], previous, record, digest
        metadata, history = self._screen_contents(
            name,
            self.wave,
            round_no,
            receipt["tranche"],
            latest,
            seen,
            require_prior_qualification=True,
        )
        filename = "screened.jsonl"
        raw = _owned_bytes(
            self.root, f"screens/{name}/{filename}", receipt["files"][filename]
        )
        first_row = json.loads(raw[: raw.index(b"\n")])
        if not isinstance(first_row, dict) or first_row.keys() != set(history.columns):
            raise ValueError(
                f"screens/{name} field inventory differs from verified inputs"
            )
        # Polars may infer a different field order when decoding a large NDJSON screen.
        return metadata, {filename: _dump(history.select(list(first_row)))}

    def _verify(self, key, expected=None, *, seen=None):
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            stage, name = key.split("/", 1)
            dispatch = name.split(".", 1)[0] if stage == "responses" else name
            if dispatch not in self.tranches:
                raise ValueError(
                    f"Only bounded Wave {self.wave} tranches are available"
                )
            directory = _owned_path(self.root, key)
            if directory.exists() and any(
                path.is_symlink() for path in directory.iterdir()
            ):
                raise ValueError(
                    f"Wave {self.wave} evidence is outside its expected location"
                )
            seen = {} if seen is None else seen
            if stage != "requests":
                receipt, digest = super()._verify(key, expected, seen=seen)
                if self._verified_payloads.get(key) != digest:
                    if stage == "responses":
                        metadata, files = self._verify_response_contents(
                            name, receipt, seen
                        )
                    else:
                        metadata, files = self._verify_screen_contents(
                            name, receipt, seen
                        )
                    try:
                        _verified_node(self, key, metadata, files)
                    except ValueError as exc:
                        raise ValueError(f"{key} differs from verified inputs") from exc
                    self._verified_payloads[key] = digest
                return receipt, digest
            if name not in self._request_digests:
                self._request_digests[name] = self._canonical_request(name, seen)
            canonical = self._request_digests[name]
            if expected is not None and expected != canonical:
                raise ValueError(f"Unexpected wave {self.wave} request receipt")
            receipt, digest = super()._verify(key, canonical, seen=seen)
            for prior in self.tranches[: self.tranches.index(name)]:
                _verify_locked_review(
                    self,
                    prior,
                    receipt["review_evidence"][f"qualifications/{prior}/receipt.json"],
                )
            return receipt, digest

    def _publish_node(self, key, metadata, files):
        stage, name = key.split("/", 1)
        dispatch = name.split(".", 1)[0] if stage == "responses" else name
        if (
            not self._holds_source_locks()
            or stage not in {"requests", "responses", "screens", *REVIEW_STAGES}
            or dispatch not in self.tranches
        ):
            raise ValueError(
                f"Only verified Wave {self.wave} tranche artifacts may be published here"
            )
        return super()._publish_node(key, metadata, files)

    def read_batch(self, batch_id):
        with self._current_dispatch() as current:
            return ScaleLedger.read_batch(current, batch_id)

    def read_requests(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        with self._current_dispatch() as current:
            return ScaleLedger.read_requests(
                current, wave, round_no, tranche, expected_sha256=expected_sha256
            )

    def _review_history_context(self):
        return self._current_dispatch()

    def latest_screen(self):
        with self._current_dispatch() as current:
            return ScaleLedger.latest_screen(current)

    def read_screen(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        with self._current_dispatch() as current:
            return ScaleLedger.read_screen(
                current, wave, round_no, tranche, expected_sha256=expected_sha256
            )

    def ingest(self, batch_id, raw, model_version, settings):
        with self._current_dispatch() as current:
            _check_output_paths(current.root)
            return ScaleLedger.ingest(current, batch_id, raw, model_version, settings)

    def screen(self, wave, round_no, tranche, *, require_prior_qualification=False):
        self._check_tranche(wave, round_no, tranche)
        with self._current_dispatch() as current:
            return ScaleLedger.screen(
                current, wave, round_no, tranche, require_prior_qualification=True
            )


@contextmanager
def verified_wave4_dispatch(run):
    binding = _wave4_binding(run)
    _check_output_paths(run)
    _owned_bytes(run, "receipt.json", _hash(_json(binding)))
    _owned_bytes(run, WAVE4_PROOF, WAVE4_CHECKPOINT_SHA256)
    with _wave4_sources(run) as (source, design, _, selection):
        ledger = Wave4Dispatch(run, source, design, binding, selection)
        ledger._source_lock_owner = get_ident()
        token = _WAVE4_DISPATCH.set(ledger)
        try:
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _WAVE4_DISPATCH.reset(token)


def open_wave4_dispatch(run):
    with verified_wave4_dispatch(run) as ledger:
        return ledger


WAVE5_PROOF = "opening/w005-requalified/receipt.json"
WAVE6_INITIAL = (6, 1, "initial")
WAVE6_REQUEST = f"requests/{_dispatch(*WAVE6_INITIAL)}"
_WAVE5_DISPATCH = ContextVar("wave5_dispatch", default=None)


def is_wave5_dispatch_dir(run):
    from .scale_wave5 import RUN_NAME

    suffix = (RUN_NAME, "dispatch")
    return run.parts[-2:] == suffix or run.resolve().parts[-2:] == suffix


def _check_wave5_dispatch_root(run):
    if run.absolute() != run.resolve() or not is_wave5_dispatch_dir(run):
        raise ValueError("Expected the Plan 9 continuation's own dispatch directory")
    _check_output_paths(run)
    stages = ("responses", "screens", *REVIEW_STAGES, "assemblies", "releases")
    if any((run / stage).exists() for stage in stages):
        raise ValueError("The Plan 9 dispatcher permits only initial Wave 6 requests")
    requests = run / "requests"
    if requests.exists() and (
        not requests.is_dir() or set(requests.iterdir()) - {run / WAVE6_REQUEST}
    ):
        raise ValueError("Unexpected request outside the initial Wave 6 tranche")


@contextmanager
def _wave5_sources(run):
    from .scale_wave5 import verified_cohort
    from .scale_wave5_release import verified_release

    _check_wave5_dispatch_root(run)
    child = _owned_path(run.parent, "cohort")
    fd = os.open(child, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        with verified_cohort(child) as source:
            receipt, design = verified_release(run.parent, source)
            proof = _json(receipt)
            binding = {
                "schema_version": 1,
                "stage": "wave5-dispatch",
                "run_dir": str(run.resolve()),
                "files": {WAVE5_PROOF: _hash(proof)},
            }
            yield source, design, binding, proof
    finally:
        os.close(fd)


def _publish_wave5_binding(run, binding, proof):
    if run.exists():
        return
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / "dispatch"
        path = stage / WAVE5_PROOF
        path.parent.mkdir(parents=True)
        path.write_bytes(proof)
        (stage / "receipt.json").write_bytes(_json(binding))
        _publish(stage, run)


def prepare_wave5_dispatch(run):
    """Publish the deterministic Plan 9 pass after verifying the frozen evidence."""
    with verified_wave5_dispatch(run, prepare=True):
        pass


class Wave5Dispatch(ScaleLedger):
    """Open only the initial Wave 6 requests authorized by the Plan 9 pass."""

    allow_local_publication = False

    def __init__(self, run, source, design, binding):
        super().__init__(
            run,
            (
                source.parent.config.copy(),
                source.references,
                source.manifest,
                _hash(_json(binding)),
            ),
        )
        self.design = design
        self._source_lock_owner = None
        self._binding = self.root, self.prepare_sha256
        self._proof_digest = binding["files"][WAVE5_PROOF]
        metadata, files = self._render_initial_request(design, self._proof_digest)
        self._frozen_request = json.dumps(metadata), tuple(files.items())

    @contextmanager
    def _current_dispatch(self):
        if (self.root, self.prepare_sha256) != self._binding:
            raise ValueError("Plan 9 dispatch binding changed in memory")
        if _WAVE5_DISPATCH.get() is self and self._source_lock_owner == get_ident():
            yield self
        else:
            with verified_wave5_dispatch(self.root) as current:
                if current.prepare_sha256 != self.prepare_sha256:
                    raise ValueError("Plan 9 pass differs from the opened ledger")
                yield current

    def _render_initial_request(self, design, proof_digest):
        state = ReviewState(evidence=((WAVE5_PROOF, proof_digest),), released_wave=6)
        name = Path(WAVE6_REQUEST).name
        metadata, files = self._request_contents(
            name,
            *WAVE6_INITIAL,
            design,
            self._initial_slots(design),
            {},
            state,
        )
        ordered_batches = {
            batch: metadata["batches"][batch]
            for batch in (f"{name}.{code}" for code in design)
        }
        return {
            **metadata,
            "batches": ordered_batches,
            "manifest_order": list(design),
        }, files

    def _initial_request(self):
        metadata, files = self._frozen_request
        return json.loads(metadata), dict(files)

    def _check_current_evidence(self):
        from .scale_wave5_release import verify_release_artifacts

        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        proof = _owned_bytes(self.root, WAVE5_PROOF, self._proof_digest)
        verify_release_artifacts(self.root.parent, json.loads(proof))

    def _verify_initial_request(self, expected=None):
        from .scale_requalification import _verified_node

        _check_wave5_dispatch_root(self.root)
        metadata, files = self._initial_request()
        directory = _owned_path(self.root, WAVE6_REQUEST)
        if {p.name for p in directory.iterdir()} != {"receipt.json", *files}:
            raise ValueError("Initial Wave 6 request has a changed payload inventory")
        receipt = _verified_node(self, WAVE6_REQUEST, metadata, files)
        digest = _hash(_json(receipt))
        if expected is not None and digest != expected:
            raise ValueError("Initial Wave 6 request differs from its expected digest")
        self._check_current_evidence()
        return receipt, digest

    def _verify(self, key, expected=None, *, seen=None):
        if key != WAVE6_REQUEST:
            raise ValueError(
                "The Plan 9 dispatcher permits only initial Wave 6 requests"
            )
        with self._current_dispatch() as current:
            return current._verify_initial_request(expected)

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=True
    ):
        if _dispatch(wave, round_no, tranche) != Path(WAVE6_REQUEST).name:
            raise ValueError(
                "The Plan 9 dispatcher permits only initial Wave 6 requests"
            )
        with self._current_dispatch() as current:
            metadata, files = current._initial_request()
            if _json(design) != files["design.json"]:
                raise ValueError("Initial Wave 6 requires the audited design")
            with ScaleLedger._publication_lock(current):
                if (current.root / WAVE6_REQUEST).exists():
                    return current._verify_initial_request()[0]
                _check_wave5_dispatch_root(current.root)
                current._check_current_evidence()
                return ScaleLedger._publish_node(
                    current, WAVE6_REQUEST, metadata, files
                )

    def read_batch(self, batch_id):
        with self._current_dispatch() as current:
            return ScaleLedger.read_batch(current, batch_id)

    def read_requests(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        with self._current_dispatch() as current:
            return ScaleLedger.read_requests(
                current, wave, round_no, tranche, expected_sha256=expected_sha256
            )

    def ingest(self, batch_id, raw, model_version, settings):
        raise ValueError("The Plan 9 dispatcher permits only initial Wave 6 requests")

    def _publish_node(self, key, metadata, files):
        raise ValueError("The Plan 9 dispatcher permits only initial Wave 6 requests")

    def _publication_lock(self):
        raise ValueError("The Plan 9 dispatcher permits only initial Wave 6 requests")


@contextmanager
def verified_wave5_dispatch(run, *, prepare=False):
    with _wave5_sources(run) as (source, design, binding, proof):
        if prepare:
            _publish_wave5_binding(run, binding, proof)
        _owned_bytes(run, "receipt.json", _hash(_json(binding)))
        _owned_bytes(run, WAVE5_PROOF, _hash(proof))
        ledger = Wave5Dispatch(run, source, design, binding)
        ledger._source_lock_owner = get_ident()
        token = _WAVE5_DISPATCH.set(ledger)
        try:
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _WAVE5_DISPATCH.reset(token)


def open_wave5_dispatch(run):
    with verified_wave5_dispatch(run) as ledger:
        return ledger
