"""Execute Wave 7 in independent custody from the signed Plan 12 dispatch."""

import fcntl
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from . import scale_wave7_dispatch as dispatch
from .cli import _hash, _json, _publish
from .scale_ledger import SLOT_FORMAT, ScaleLedger, _dispatch
from .scale_requalification import _owned_path, _verified_node
from .scale_resume import (
    REVIEW_STAGES,
    Wave4Dispatch,
    _check_output_paths,
    _owned_bytes,
)
from .scale_review import review_state
from .scale_wave6 import Wave6Execution

RUN_NAME = "scale-2022-wave7-execution"
PASS_SHA256 = "2af336f15ba5318f9ef61368759174ad84c562ad286b04545c780e0bdf4ada51"
INITIAL_SHA256 = "feb74858f851fff5c9c05b6ea2fada14940f11c88179be4ecee3a0360ab91b1b"
OPENING_PASS = "opening/w006-slot16/receipt.json"
INITIAL_CODE_COUNT = 100
REPAIR_ROUNDS = 2
ATTEMPTS_PER_REPAIR = 5
TRANCHES = (
    dispatch.NAME,
    *(_dispatch(7, number, "repair") for number in range(2, REPAIR_ROUNDS + 2)),
)
_CURRENT = ContextVar("wave7_execution", default=None)


def is_execution_dir(run):
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _check_root(run):
    if run.absolute() != run.resolve() or run.name != RUN_NAME:
        raise ValueError(f"Expected the execution ledger at {RUN_NAME}")
    _check_output_paths(run)
    for stage in ("requests", "responses", "screens", *REVIEW_STAGES):
        directory = run / stage
        for path in directory.glob("*"):
            tranche = path.name.split(".", 1)[0] if stage == "responses" else path.name
            if tranche not in TRANCHES:
                raise ValueError("Only bounded Wave 7 tranche artifacts are authorized")


def _signed_request(root):
    directory = _owned_path(root, dispatch.KEY)
    raw = _owned_bytes(directory, "receipt.json", INITIAL_SHA256)
    receipt = json.loads(raw)
    if {p.name for p in directory.iterdir()} != {"receipt.json", *receipt["files"]}:
        raise ValueError("Initial Wave 7 request payload inventory changed")
    files = {
        name: _owned_bytes(directory, name, sha)
        for name, sha in receipt["files"].items()
    }
    return receipt, {"receipt.json": raw, **files}


def _verified_initial(run, current):
    ledger, binding, metadata, expected, passed, selection = dispatch._contents(
        run, current
    )
    if binding["pass_sha256"] != PASS_SHA256:
        raise ValueError("Plan 12 pass differs from the authorized Wave 7 input")
    pass_bytes = _owned_bytes(run.parent, dispatch.RELEASE / "pass.json", PASS_SHA256)
    dispatch._inventory(run, expected)
    _owned_bytes(run, "receipt.json", ledger.prepare_sha256)
    dispatch._check_evidence(run, binding, passed)
    receipt = _verified_node(ledger, dispatch.KEY, metadata, expected)
    signed, files = _signed_request(run)
    order = current.manifest.filter(pl.col("wave") == 7)["code"].to_list()
    slots = ScaleLedger._initial_slots(order)
    if (
        receipt != signed
        or len(order) != INITIAL_CODE_COUNT
        or len(set(order)) != INITIAL_CODE_COUNT
        or signed["manifest_order"] != order
        or signed["attempted"] != INITIAL_CODE_COUNT * len(SLOT_FORMAT)
        or signed["batches"] != {f"{dispatch.NAME}.{code}": code for code in order}
        or signed["parents"] != {}
        or signed["review_evidence"] != {"receipt.json": ledger.prepare_sha256}
        or _json(slots) != files["slots.json"]
        or any(
            len(files[f"{code}.jsonl"].splitlines()) != len(SLOT_FORMAT)
            for code in order
        )
    ):
        raise ValueError(
            "Initial Wave 7 requests differ from the signed manifest and slots"
        )
    return (
        binding,
        passed,
        pass_bytes,
        json.loads(files["design.json"]),
        files,
        selection,
    )


def _publish_opening(run, binding, pass_bytes, files):
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / RUN_NAME
        request = stage / dispatch.KEY
        request.mkdir(parents=True)
        for name, raw in files.items():
            (request / name).write_bytes(raw)
        proof = stage / OPENING_PASS
        proof.parent.mkdir(parents=True)
        proof.write_bytes(pass_bytes)
        (stage / "receipt.json").write_bytes(_json(binding))
        _publish(stage, run)


def _opening(source, selection, proof):
    from .scale_wave7_opening import Wave7Opening

    return Wave7Opening(source, selection, opening_proof=proof)


class Wave7Execution(Wave6Execution):
    """Bound Plan 4 generation and qualification to the three Wave 7 tranches."""

    wave = 7
    tranches = TRANCHES

    def __init__(
        self, run, source, design, binding, selection, dispatch_binding, passed
    ):
        config = source.parent.config
        if (
            config["replacement_rounds"] != REPAIR_ROUNDS
            or config["replacement_attempts_per_code_per_round"] != ATTEMPTS_PER_REPAIR
        ):
            raise ValueError("Wave 7 replacement budget must match Plan 4")
        ScaleLedger.__init__(
            self,
            run,
            (config, source.references, source.manifest, _hash(_json(binding))),
            review_state,
        )
        self.design = design
        self._design_digest = _hash(_json(design))
        self.opening = _opening(source, selection, self.opening_proof)
        self.source_dispatch = Path(binding["source_dispatch"])
        self.source_prepare_sha256 = binding["source_prepare_sha256"]
        self._dispatch_binding = dispatch_binding
        self._passed = passed
        self._source_lock_owner = None
        self._request_digests = {}
        self._verified_payloads = {}

    @property
    def opening_proof(self):
        return OPENING_PASS, PASS_SHA256

    def _holds_source_locks(self):
        return _CURRENT.get() is self and self._source_lock_owner == get_ident()

    def _verified_dispatch(self):
        return verified_execution(self.root)

    def _check_dispatch_root(self):
        _check_root(self.root)
        self._check_current_evidence()

    def _check_current_evidence(self):
        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        _owned_bytes(self.root, OPENING_PASS, PASS_SHA256)
        _owned_bytes(self.source_dispatch, "receipt.json", self.source_prepare_sha256)
        dispatch._check_evidence(
            self.source_dispatch, self._dispatch_binding, self._passed
        )

    def _design(self, wave, supplied):
        if wave != self.wave or _hash(_json(supplied)) != self._design_digest:
            raise ValueError("Wave 7 requires the signed design")
        return self.design

    def _verify(self, key, expected=None, *, seen=None):
        if key != dispatch.KEY:
            return Wave4Dispatch._verify(self, key, expected, seen=seen)
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            if expected not in (None, INITIAL_SHA256):
                raise ValueError(
                    "Initial Wave 7 request differs from its expected digest"
                )
            seen = {} if seen is None else seen
            if key not in seen:
                self._check_current_evidence()
                self._check_prepare(seen)
                receipt, _ = _signed_request(self.root)
                dispatch._inventory(self.source_dispatch, receipt["files"])
                _signed_request(self.source_dispatch)
                # The unchanged receipt keeps its original dispatch prepare digest.
                seen[key] = receipt, INITIAL_SHA256
            return seen[key]

    def _publish_node(self, key, metadata, files):
        if key == dispatch.KEY:
            raise ValueError(
                "Initial Wave 7 requests originate in the Plan 12 dispatch"
            )
        return super()._publish_node(key, metadata, files)


@contextmanager
def verified_execution(run, *, prepare=False):
    """Open the execution root under verified Plan 12 source locks."""
    run = Path(run).absolute()
    _check_root(run)
    source_dispatch = run.parent / dispatch.cohort.RUN_NAME / "dispatch"
    with (
        dispatch._source(source_dispatch) as source,
        _verified_from_source(run, source_dispatch, source, prepare=prepare) as ledger,
    ):
        yield ledger


@contextmanager
def _verified_from_source(run, source_dispatch, source, *, prepare):
    """Bind the signed dispatch while the caller holds the Plan 12 cohort lock."""
    fd = os.open(source_dispatch, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        source_binding, passed, pass_bytes, design, files, selection = (
            _verified_initial(source_dispatch, source)
        )
        receipt = {
            "schema_version": 1,
            "stage": "wave7-execution",
            "run_dir": str(run),
            "source_dispatch": str(source_dispatch),
            "source_prepare_sha256": _hash(_json(source_binding)),
            "source_initial_sha256": INITIAL_SHA256,
            "files": {OPENING_PASS: PASS_SHA256},
        }
        ledger = Wave7Execution(
            run, source, design, receipt, selection, source_binding, passed
        )
        if prepare:
            _publish_opening(run, receipt, pass_bytes, files)
        ledger._source_lock_owner = get_ident()
        token = _CURRENT.set(ledger)
        try:
            ledger._verify(dispatch.KEY)
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _CURRENT.reset(token)
    finally:
        os.close(fd)


def prepare_execution(run):
    """Copy the verified opening and initial requests into the execution root."""
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
