"""Run the bounded Wave 8 execution from the frozen Plan 13 dispatch."""

import fcntl
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from . import scale_wave7_execution as predecessor
from . import scale_wave7_requalification as source
from .cli import _hash, _json, _publish
from .scale_ledger import SLOT_FORMAT, ScaleLedger, _dispatch
from .scale_resume import (
    REVIEW_STAGES,
    Wave4Dispatch,
    _check_output_paths,
    _owned_bytes,
)
from .scale_review import review_state
from .scale_wave6 import Wave6Execution

RUN_NAME = "scale-2022-wave8-execution"
PASS_SHA256 = "74847b6b54e691f69dafacc04807bf85d28c14acfaaec3b3a661d18f96d0df74"
INITIAL_SHA256 = "8a8279d3ee096c09d4cf6b5e473a39101a7b0fbadf2ecfb5f687e8f6fa4d8dea"
CONFIG_SHA256 = "a8061cdf9ea0b1d43573950acbd07ff15daec2829e96b7f58d8e3f0d14ef1fe4"
OPENING_NAME = "w007-requalified"
OPENING_PASS = f"opening/{OPENING_NAME}/receipt.json"
INITIAL_NAME = _dispatch(8, 1, "initial")
INITIAL_KEY = f"requests/{INITIAL_NAME}"
INITIAL_CODE_COUNT = 100
REPAIR_ROUNDS = 2
ATTEMPTS_PER_REPAIR = 5
TRANCHES = (
    INITIAL_NAME,
    *(_dispatch(8, round_no, "repair") for round_no in range(2, REPAIR_ROUNDS + 2)),
)
_CURRENT = ContextVar("wave8_execution", default=None)


def is_execution_dir(run):
    run = Path(run)
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _check_root(run):
    if run != run.resolve() or run.name != RUN_NAME:
        raise ValueError(f"Expected the execution ledger at {RUN_NAME}")
    _check_output_paths(run)
    for stage in ("requests", "responses", "screens", *REVIEW_STAGES):
        for path in (run / stage).glob("*"):
            name = path.name.split(".", 1)[0] if stage == "responses" else path.name
            if name not in TRANCHES:
                raise ValueError("Only bounded Wave 8 tranche artifacts are authorized")


def _initial_receipt(root, key):
    frozen, files = source._receipt_files(root, key, INITIAL_SHA256)
    metadata = json.loads(files["dispatch.json"])
    if frozen["stage"] != "wave8-initial" or any(
        metadata[name] != digest for name, digest in frozen["parents"].items()
    ):
        raise ValueError("Frozen Wave 8 dispatch differs from its signed parents")
    return {**metadata, "files": frozen["files"]}, files


def _verify_initial(receipt, files, passed, manifest):
    codes = manifest.filter(pl.col("wave") == 8)["code"].to_list()
    design = json.loads(files["design.json"])
    slots = ScaleLedger._initial_slots(codes)
    required = {"assembly_sha256", "comparison_sha256", "cold_review_sha256"}
    if (
        len(set(codes)) != INITIAL_CODE_COUNT
        or len(codes) != INITIAL_CODE_COUNT
        or receipt["manifest_order"] != codes
        or list(design) != codes
        or receipt["batches"] != {f"{INITIAL_NAME}.{code}": code for code in codes}
        or receipt["attempted"] != len(slots)
        or receipt["wave"] != 8
        or receipt["round"] != 1
        or receipt["tranche"] != "initial"
        or receipt["parents"]
        or receipt["review_evidence"]
        or receipt["pass_sha256"] != PASS_SHA256
        or receipt["design_sha256"] != _hash(files["design.json"])
        or any(receipt[key] != passed[key] for key in required)
        or files["slots.json"] != _json(slots)
        or set(files)
        != {
            "design.json",
            "dispatch.json",
            "slots.json",
            *(f"{c}.jsonl" for c in codes),
        }
    ):
        raise ValueError("Initial Wave 8 differs from its signed manifest and slots")
    ids = set()
    for code in codes:
        rows = [json.loads(line) for line in files[f"{code}.jsonl"].splitlines()]
        if len(rows) != len(SLOT_FORMAT) or any(
            row["code"] != code
            or row["wave"] != 8
            or row["round"] != 1
            or row["attempt"] != 1
            or row["tranche"] != "initial"
            or row["slot"] != slot
            or row["format"] != fmt
            or row["example_id"] in ids
            for row, (slot, fmt) in zip(rows, SLOT_FORMAT.items(), strict=True)
        ):
            raise ValueError(
                "Frozen Wave 8 batch identities or slot allocations changed"
            )
        ids.update(row["example_id"] for row in rows)
    if len(ids) != receipt["attempted"]:
        raise ValueError("Frozen Wave 8 request IDs must be globally distinct")
    return design


def _publish_opening(run, binding, pass_bytes, files):
    if run.exists():
        return
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / RUN_NAME
        request = stage / INITIAL_KEY
        request.mkdir(parents=True)
        for name, raw in files.items():
            (request / name).write_bytes(raw)
        proof = stage / OPENING_PASS
        proof.parent.mkdir(parents=True)
        proof.write_bytes(pass_bytes)
        (stage / "receipt.json").write_bytes(_json(binding))
        _publish(stage, run)


class Wave8Execution(Wave6Execution):
    """Use Plan 4 screens and review with the signed Wave 8 request identities."""

    wave = 8
    tranches = TRANCHES

    def __init__(self, run, prepared, design, binding, passed):
        ScaleLedger.__init__(
            self, run, (*prepared, _hash(_json(binding))), review_state
        )
        # Opening is loaded on the first screen or assembly, after request-only work.
        del self.opening
        config = self.config
        if (
            config["replacement_rounds"] != REPAIR_ROUNDS
            or config["replacement_attempts_per_code_per_round"] != ATTEMPTS_PER_REPAIR
        ):
            raise ValueError("Wave 8 replacement budget must match Plan 4")
        self.design = design
        self._design_digest = _hash(_json(design))
        self.source = Path(binding["source_run"])
        self._passed = passed
        self._source_lock_owner = None
        self._request_digests = {}
        self._verified_payloads = {}

    @cached_property
    def opening(self):
        from .scale_wave8_opening import Wave8Opening

        return Wave8Opening(
            self.source.parent / predecessor.RUN_NAME,
            self.source,
            self._passed,
            opening_proof=self.opening_proof,
        )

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
        _owned_bytes(self.source, "operator/pass.json", PASS_SHA256)
        _owned_bytes(self.source, "wave8-initial/receipt.json", INITIAL_SHA256)

    def _design(self, wave, supplied):
        if wave != self.wave or _hash(_json(supplied)) != self._design_digest:
            raise ValueError("Wave 8 requires the signed design")
        return self.design

    def _verify(self, key, expected=None, *, seen=None):
        if key != INITIAL_KEY:
            return Wave4Dispatch._verify(self, key, expected, seen=seen)
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            if expected not in (None, INITIAL_SHA256):
                raise ValueError(
                    "Initial Wave 8 request differs from its expected digest"
                )
            seen = {} if seen is None else seen
            if key not in seen:
                self._check_current_evidence()
                self._check_prepare(seen)
                receipt, _ = _initial_receipt(self.root, key)
                seen[key] = receipt, INITIAL_SHA256
            return seen[key]

    def _publish_node(self, key, metadata, files):
        stage = key.split("/", 1)[0]
        if key == INITIAL_KEY:
            raise ValueError(
                "Initial Wave 8 requests originate in signed Plan 13 custody"
            )
        if stage == "responses":
            ((request, sha),) = metadata["parents"].items()
            receipt, _ = self._verify(request, sha)
            self._validate_generator_role(metadata["generation_config"], receipt)
            return Wave4Dispatch._publish_node(self, key, metadata, files)
        return super()._publish_node(key, metadata, files)


@contextmanager
def verified_execution(run, *, prepare=False):
    """Validate the signed request before generation and lock its source custody."""
    run = Path(run).absolute()
    _check_root(run)
    source_run = run.parent / source.RUN_NAME
    if source_run != source_run.resolve():
        raise ValueError("Wave 8 source custody is outside its expected location")
    fd = os.open(source_run, os.O_RDONLY)
    try:
        # Prepare takes an exclusive source lock so two bootstraps cannot race.
        fcntl.flock(fd, fcntl.LOCK_EX if prepare else fcntl.LOCK_SH)
        if (source_run / "release-hold").exists():
            raise ValueError("Plan 13 source release is held")
        pass_bytes = _owned_bytes(source_run, "operator/pass.json", PASS_SHA256)
        passed = json.loads(pass_bytes)
        if (
            passed["decision"] != "pass"
            or passed["stage"] != "wave7-requalification-pass"
        ):
            raise ValueError("Missing signed Plan 13 pass")
        request, files = _initial_receipt(source_run, "wave8-initial")
        for name, pin in (
            ("cold-review", "cold_review_sha256"),
            ("wave8-design-audit", "design_audit_sha256"),
        ):
            _owned_bytes(source_run, f"operator/{name}.json", request[pin])
        _owned_bytes(
            source_run, "operator/comparison.json", passed["comparison_sha256"]
        )
        source._receipt_files(
            source_run, "survivor-proposal", passed["survivor_receipt_sha256"]
        )
        config = json.loads(
            _owned_bytes(run.parent, "scale-2022/config.json", CONFIG_SHA256)
        )
        refs, manifest = (
            pl.read_parquet(
                _owned_bytes(
                    run.parent, f"scale-2022/{name}.parquet", request[f"{name}_sha256"]
                )
            )
            for name in ("references", "manifest")
        )
        design = _verify_initial(request, files, passed, manifest)
        binding = {
            "schema_version": 1,
            "stage": "wave8-execution",
            "run_dir": str(run),
            "source_run": str(source_run),
            "source_initial_sha256": INITIAL_SHA256,
            "config_sha256": CONFIG_SHA256,
            "files": {OPENING_PASS: PASS_SHA256},
        }
        ledger = Wave8Execution(run, (config, refs, manifest), design, binding, passed)
        if prepare:
            files["receipt.json"] = _owned_bytes(
                source_run, "wave8-initial/receipt.json", INITIAL_SHA256
            )
            _publish_opening(run, binding, pass_bytes, files)
            fcntl.flock(fd, fcntl.LOCK_SH)
        ledger._source_lock_owner = get_ident()
        token = _CURRENT.set(ledger)
        try:
            ledger._verify(INITIAL_KEY)
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _CURRENT.reset(token)
    finally:
        os.close(fd)


def prepare_execution(run):
    """Copy the original frozen requests and signed Plan 13 opening proof."""
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
