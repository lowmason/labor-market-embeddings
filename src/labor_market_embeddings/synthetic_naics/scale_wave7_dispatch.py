"""Rebuild the Plan 12 pass before publishing or reading initial Wave 7 requests."""

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_wave5, scale_wave5_release, scale_wave6_requalification_release
from . import scale_wave6_slot16 as cohort
from . import scale_wave6_slot16_release as qualification
from .cli import _hash, _json
from .scale_design import validate_design
from .scale_ledger import ReviewState, ScaleLedger, _dispatch, _ndjson, _publish
from .scale_requalification import _owned_path, _verified_node
from .scale_resume import _owned_bytes
from .scale_review import _identity
from .scale_wave6_slot16_operator import require_no_hold

# Independently approved digests are installed only after their evidence exists.
REPLAY_SHA256 = "1e9a55143a15e68f96cbd1b18135585a88cd8f110a6818a265a6c93fa256de7e"
DESIGN_AUDIT_SHA256 = "79354c5c544b210b2154d1e293b5bd8e3ffd134ae13318b8c75f6894c85f2e48"
INITIAL = (7, 1, "initial")
NAME = _dispatch(*INITIAL)
KEY = f"requests/{NAME}"
RELEASE = Path("operator/release")


def _plan11_activity(old):
    """Read the activity receipt bound by the signed Plan 11 hold."""
    operator = _owned_path(old.root.parent, "operator")
    hold = json.loads(_owned_bytes(operator, "hold-replay.json", cohort.HOLD_SHA))
    report = json.loads(
        _owned_bytes(
            operator, "held-proposal/report.json", hold["proposal_files"]["report.json"]
        )
    )
    activity = _owned_path(old.root, cohort.prior.ACTIVITY)
    return activity, json.loads(
        _owned_bytes(activity, "receipt.json", report["activity_sha256"])
    )


def _plan11_reviewers(old):
    """Recover identities from the signed hold and its frozen activity review lineage."""
    activity, receipt = _plan11_activity(old)
    submission = json.loads(
        _owned_bytes(activity, "decisions.json", receipt["files"]["decisions.json"])
    )
    actors = {_identity(submission["auditor_id"])}
    for stage, filename, field in (
        ("locked-primary", "judgments.jsonl", "reviewer_id"),
        ("locked-secondary", "judgments.jsonl", "reviewer_id"),
        ("review-labels", "resolutions.jsonl", "resolver_id"),
    ):
        node = Path(stage) / old.cohort
        key = str(node / "receipt.json")
        locked = json.loads(
            _owned_bytes(old.root, key, receipt["review_evidence"][key])
        )
        rows = _owned_bytes(old.root, node / filename, locked["files"][filename])
        actors.update(_identity(json.loads(line)[field]) for line in rows.splitlines())
    return actors


def _verified_pass_and_selection(current):
    """Recompute the qualification and verify its separately pinned cold replay."""
    require_no_hold(current.root)
    run = current.root.parent
    corpus, report, history, auditor = qualification._reviewed_selection(current)
    rebuilt = qualification._proposal_payloads(current, corpus, report)
    proposal = _owned_path(run, RELEASE / "proposal")
    if {p.name for p in proposal.iterdir()} != set(rebuilt):
        raise ValueError("Frozen proposal inventory differs from rebuilt proposal")
    frozen = {
        name: _owned_bytes(run, RELEASE / "proposal" / name, _hash(raw))
        for name, raw in rebuilt.items()
    }
    comparison = _owned_path(run, RELEASE / "comparison.json").read_bytes()
    cold = scale_wave5_release._approved_bytes(
        run, RELEASE / "cold-review.json", REPLAY_SHA256
    )
    actors = scale_wave5._activity_actors(current, source_actors=current.source_actors)
    result = scale_wave6_requalification_release._replayed(
        corpus,
        report,
        rebuilt,
        frozen,
        comparison,
        cold,
        REPLAY_SHA256,
        actors | {auditor} | _plan11_reviewers(current.plan11),
    )
    passed = {
        **result,
        **cohort._bindings(),
        "stage": "wave6-slot16-requalification",
        "preflight_sha256": cohort.PREFLIGHT_SHA,
        "cohort_request_sha256": current.request_digest,
    }
    return passed, (corpus, report, history, auditor)


def verified_pass(current):
    """Return the independently verified Plan 12 pass."""
    return _verified_pass_and_selection(current)[0]


def _approved_design(current, pass_digest):
    run = current.root.parent
    frozen = run.parent
    for filename, digest in (
        ("manifest", scale_wave5.MANIFEST_SHA),
        ("references", scale_wave5.REFERENCES_SHA),
    ):
        _owned_bytes(frozen, f"scale-2022/{filename}.parquet", digest)
    raw = _owned_path(run, "operator/wave7-design.json").read_bytes()
    design = validate_design(
        current.manifest, current.references, json.loads(raw), wave=7
    )
    codes = current.manifest.filter(pl.col("wave") == 7)["code"].to_list()
    if raw != _json(design) or len(codes) != 100 or len(set(codes)) != 100:
        raise ValueError("Expected normalized design for 100 Wave 7 manifest codes")
    audit = scale_wave5_release._approved_bytes(
        run, "operator/wave7-design-audit.json", DESIGN_AUDIT_SHA256
    )
    signed = json.loads(audit)
    designers = signed.get("designers")
    if not isinstance(designers, list) or not designers:
        raise ValueError("Design audit requires named designers")
    reviewer = signed.get("reviewer_id")
    if len({_identity(name) for name in [*designers, reviewer]}) != len(designers) + 1:
        raise ValueError("Design audit requires an independent reviewer")
    binding = {
        "design_sha256": _hash(raw),
        "pass_sha256": pass_digest,
        "manifest_sha256": scale_wave5.MANIFEST_SHA,
        "references_sha256": scale_wave5.REFERENCES_SHA,
    }
    if audit != _json(
        {
            **binding,
            "schema_version": 1,
            "decision": "approved",
            "approved_codes": codes,
            "designers": designers,
            "reviewer_id": reviewer,
        }
    ):
        raise ValueError("Design audit differs from current release, design or inputs")
    return {code: design[code] for code in codes}, {
        **binding,
        "design_audit_sha256": DESIGN_AUDIT_SHA256,
        "cold_review_sha256": REPLAY_SHA256,
    }


def is_dispatch(run):
    suffix = (cohort.RUN_NAME, "dispatch")
    return run.parts[-2:] == suffix or run.resolve().parts[-2:] == suffix


@contextmanager
def _source(run):
    if not is_dispatch(run) or run.resolve() != run.absolute():
        raise ValueError("Expected the canonical Plan 12 dispatch directory")
    child = _owned_path(run.parent, "cohort")
    fd = os.open(child, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        with cohort.verified_cohort(child) as current:
            yield current
    finally:
        os.close(fd)


def _contents(run, current):
    passed, selection = _verified_pass_and_selection(current)
    digest = _hash(_json(passed))
    _owned_bytes(run.parent, RELEASE / "pass.json", digest)
    design, binding = _approved_design(current, digest)
    receipt = {
        "schema_version": 1,
        "stage": "wave7-dispatch",
        "run_dir": str(run.resolve()),
        **binding,
    }
    ledger = ScaleLedger(
        run,
        (
            current.parent.config,
            current.references,
            current.manifest,
            _hash(_json(receipt)),
        ),
    )
    metadata, files = ledger._request_contents(
        NAME,
        *INITIAL,
        design,
        ledger._initial_slots(design),
        {},
        ReviewState(
            evidence=(("receipt.json", ledger.prepare_sha256),), released_wave=7
        ),
    )
    if (
        metadata["attempted"] != 2500
        or any(len(files[f"{code}.jsonl"].splitlines()) != 25 for code in design)
        or set(metadata["batches"].values()) != set(design)
    ):
        raise ValueError("Expected 100 initial Wave 7 batches of 25 slots")
    return (
        ledger,
        receipt,
        {**metadata, "manifest_order": list(design)},
        files,
        passed,
        selection,
    )


def _check_evidence(run, binding, passed):
    child = run.parent
    for name, digest in passed["proposal_files"].items():
        _owned_bytes(child, RELEASE / "proposal" / name, digest)
    for path, digest in (
        (RELEASE / "comparison.json", passed["comparison_sha256"]),
        (RELEASE / "cold-review.json", binding["cold_review_sha256"]),
        (RELEASE / "pass.json", binding["pass_sha256"]),
        ("operator/wave7-design.json", binding["design_sha256"]),
        ("operator/wave7-design-audit.json", binding["design_audit_sha256"]),
    ):
        _owned_bytes(child, path, digest)
    for name in ("references", "manifest"):
        _owned_bytes(
            child.parent, f"scale-2022/{name}.parquet", binding[f"{name}_sha256"]
        )
    require_no_hold(child / "cohort")


def _inventory(run, files):
    if {p.name for p in run.iterdir()} - {"receipt.json", "requests"}:
        raise ValueError("Unexpected content in initial Wave 7 dispatch")
    requests = _owned_path(run, "requests")
    if requests.exists() and {p.name for p in requests.iterdir()} - {NAME}:
        raise ValueError("Unexpected Wave 7 request tranche")
    path = _owned_path(run, KEY)
    if path.exists() and {p.name for p in path.iterdir()} != {"receipt.json", *files}:
        raise ValueError("Changed initial Wave 7 request inventory")


class Wave7Dispatch:
    """Expose only initial request publication and verified receipt and batch reads."""

    allow_local_publication = False

    def __init__(self, run):
        if run.resolve() != run.absolute():
            raise ValueError("Expected the canonical Plan 12 dispatch directory")
        self.root = run.absolute()

    def _access(self, wave, round_no, tranche, supplied=None, *, publish=False):
        if (wave, round_no, tranche) != INITIAL:
            raise ValueError("Plan 12 permits only initial Wave 7 requests")
        run = self.root
        with _source(run) as current:
            ledger, binding, metadata, files, passed, _ = _contents(run, current)
            if publish and _json(supplied) != files["design.json"]:
                raise ValueError("Initial requests require the audited design")
            if publish and not run.exists():
                with TemporaryDirectory(dir=run.parent) as temp:
                    stage = Path(temp) / "dispatch"
                    stage.mkdir()
                    (stage / "receipt.json").write_bytes(_json(binding))
                    _publish(stage, run)
            with ledger._publication_lock():
                _inventory(run, files)
                _owned_bytes(run, "receipt.json", ledger.prepare_sha256)
                _check_evidence(run, binding, passed)
                if publish and not (run / KEY).exists():
                    ledger._publish_node(KEY, metadata, files)
                receipt = _verified_node(ledger, KEY, metadata, files)
                return receipt, files

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=True
    ):
        return self._access(wave, round_no, tranche, design, publish=True)[0]

    def read_requests(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        receipt, files = self._access(wave, round_no, tranche)
        digest = _hash(_json(receipt))
        if expected_sha256 is not None and expected_sha256 != digest:
            raise ValueError("Initial Wave 7 request digest differs")
        return (
            json.loads(files["design.json"]),
            json.loads(files["slots.json"]),
            receipt,
            digest,
        )

    def read_batch(self, batch_id):
        receipt, files = self._access(*INITIAL)
        if batch_id not in receipt["batches"]:
            raise ValueError("Unknown Wave 7 batch")
        code = receipt["batches"][batch_id]
        return _ndjson(files[f"{code}.jsonl"]), KEY, _hash(_json(receipt))

    def _publication_lock(self):
        raise ValueError("Plan 12 permits only initial Wave 7 requests")

    def screen(self, *args, **kwargs):
        raise ValueError("Plan 12 permits only initial Wave 7 requests")

    def ingest(self, *args, **kwargs):
        raise ValueError("Plan 12 permits only initial Wave 7 requests")
