"""Run bounded Wave 9 qualification from the sealed Plan 14 requests."""

import json
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from . import scale_wave8_execution as predecessor
from . import scale_wave8_requalification_release as release
from .cli import _hash, _json, _publish
from .scale_ledger import _dispatch
from .scale_resume import (
    REVIEW_STAGES,
    Wave4Dispatch,
    _check_output_paths,
    _owned_bytes,
    _owned_path,
)
from .scale_review import _identity
from .scale_wave7_requalification import _receipt_files

RUN_NAME = "scale-2022-wave9-execution"
SOURCE = "scale-2022-wave8-requalification"
SOURCE_INITIAL = "wave9-initial"
INITIAL_NAME = _dispatch(9, 1, "initial")
INITIAL_KEY = f"requests/{INITIAL_NAME}"
INITIAL_SHA256 = "df2725016fca93ec4673fd63d1a71897119734feb5761db29d1e8771870d095c"
PASS_SHA256 = "9491d1b17a19ffcb4b971567e4309d8f7989f0921c02cbf4c09a0f0a52b53255"
OPENING_PROOF = "opening/w008-requalified/receipt.json"
TRANCHES = (
    INITIAL_NAME,
    *(_dispatch(9, i, "repair") for i in range(2, predecessor.REPAIR_ROUNDS + 2)),
)
_CURRENT = ContextVar("wave9_execution", default=None)


def is_execution_dir(run):
    run = Path(run)
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _check_root(run, run_name=RUN_NAME, tranches=TRANCHES):
    if run.name != run_name or run != run.resolve():
        raise ValueError(f"Expected the execution ledger at {run_name}")
    _check_output_paths(run)
    for stage in ("requests", "responses", "screens", *REVIEW_STAGES):
        for path in (run / stage).glob("*"):
            name = path.name.split(".", 1)[0] if stage == "responses" else path.name
            if name not in tranches:
                raise ValueError("Only bounded tranche artifacts are authorized")


def _initial_receipt(root, key, initial_sha=INITIAL_SHA256, stage=SOURCE_INITIAL):
    frozen, files = _receipt_files(root, key, initial_sha)
    metadata = json.loads(files["dispatch.json"])
    if frozen["stage"] != stage or any(
        metadata[name] != digest for name, digest in frozen["parents"].items()
    ):
        raise ValueError("Wave 9 dispatch differs from its signed parents")
    return {**metadata, "files": frozen["files"]}, files


def _source_proof(source, initial):
    release._dispatch_inputs(source, release.REPLAY_SHA256, release.DESIGN_AUDIT_SHA256)
    if _owned_path(source, "hold").exists():
        raise ValueError("Plan 14 source release is held")
    _owned_bytes(source, "replay-approval.json", release.REPLAY_SHA256)
    auditor = _owned_bytes(
        source, "operator/wave9-design-audit.json", release.DESIGN_AUDIT_SHA256
    )
    _receipt_files(source, "qualification", initial["qualification_sha256"])
    _, status = _receipt_files(source, "scoped-pass", PASS_SHA256)
    if json.loads(status["status.json"]) != {
        "decision": "pass",
        "wave": 8,
        "fitting_status": "out_of_scope",
    }:
        raise ValueError("Plan 14 scoped pass is required")
    audit = json.loads(auditor)
    prior_roles = {
        _identity(identity)
        for identity in (
            *audit["designers"],
            audit["reviewer_id"],
            release.REPLAY_REVIEWER,
        )
    }
    return _owned_bytes(source, "scoped-pass/receipt.json", PASS_SHA256), prior_roles


def _prepare(run, binding, proof, files, initial_key=INITIAL_KEY):
    if run.exists():
        return
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / run.name
        request = stage / initial_key
        request.mkdir(parents=True)
        for name, raw in files.items():
            (request / name).write_bytes(raw)
        (proof_path,) = binding["files"]
        opening = stage / proof_path
        opening.parent.mkdir(parents=True)
        opening.write_bytes(proof)
        (stage / "receipt.json").write_bytes(_json(binding))
        _publish(stage, run)


class Wave9Execution(predecessor.Wave8Execution):
    """Keep the bounded Plan 4 mechanics behind the authenticated Wave 9 export."""

    wave = 9
    tranches = TRANCHES
    initial_key = INITIAL_KEY
    initial_stage = SOURCE_INITIAL
    initial_sha = INITIAL_SHA256
    approval_role = "Plan 14 design and opening"

    @cached_property
    def opening(self):
        from .scale_wave9_opening import Wave9Opening

        return Wave9Opening(
            self.source.parent / predecessor.RUN_NAME,
            self.source,
            INITIAL_SHA256,
            opening_proof=self.opening_proof,
        )

    @property
    def opening_proof(self):
        return OPENING_PROOF, PASS_SHA256

    def _holds_source_locks(self):
        return _CURRENT.get() is self and self._source_lock_owner == get_ident()

    def _verified_dispatch(self):
        return verified_execution(self.root)

    def _check_dispatch_root(self):
        _check_root(self.root)
        self._check_current_evidence()

    def _check_current_evidence(self):
        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        _owned_bytes(self.root, OPENING_PROOF, PASS_SHA256)
        _owned_bytes(self.source, "scoped-pass/receipt.json", PASS_SHA256)
        _owned_bytes(self.source, f"{SOURCE_INITIAL}/receipt.json", INITIAL_SHA256)

    def _design(self, wave, supplied):
        if wave != self.wave or _hash(_json(supplied)) != self._design_digest:
            raise ValueError(f"Wave {self.wave} requires the signed design")
        return self.design

    def _verify(self, key, expected=None, *, seen=None):
        if key != self.initial_key:
            return Wave4Dispatch._verify(self, key, expected, seen=seen)
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            if expected not in (None, self.initial_sha):
                raise ValueError(
                    f"Initial Wave {self.wave} request differs from its expected digest"
                )
            seen = {} if seen is None else seen
            if key not in seen:
                self._check_current_evidence()
                self._check_prepare(seen)
                receipt, _ = _initial_receipt(
                    self.root, key, self.initial_sha, self.initial_stage
                )
                seen[key] = receipt, self.initial_sha
            return seen[key]

    def _publish_node(self, key, metadata, files):
        if key == self.initial_key:
            raise ValueError(
                f"Initial Wave {self.wave} requests originate in a signed dispatch"
            )
        return super()._publish_node(key, metadata, files)

    def _prior_roles(self, evidence):
        roles = super()._prior_roles(evidence)
        roles[self.approval_role].update(self._passed)
        return roles


@contextmanager
def verified_execution(run, *, prepare=False):
    """Lock Plan 14 custody and verify the pinned request and authorization bytes."""
    run = Path(run).absolute()
    _check_root(run)
    source = _owned_path(run.parent, SOURCE)
    with release._release_lock(source):
        initial, files = _initial_receipt(source, SOURCE_INITIAL)
        proof, prior_roles = _source_proof(source, initial)
        if initial["pass_sha256"] != PASS_SHA256:
            raise ValueError("Wave 9 initial receipt lacks its signed scoped pass")
        config = json.loads(
            _owned_bytes(run.parent, "scale-2022/config.json", initial["config_sha256"])
        )
        refs, manifest = (
            pl.read_parquet(
                _owned_bytes(
                    run.parent, f"scale-2022/{name}.parquet", initial[f"{name}_sha256"]
                )
            )
            for name in ("references", "manifest")
        )
        design = json.loads(files["design.json"])
        if manifest.filter(pl.col("wave") == 9)["code"].to_list() != initial[
            "manifest_order"
        ] or set(design) != set(initial["manifest_order"]):
            raise ValueError("Wave 9 request manifest differs from its signed design")
        binding = {
            "schema_version": 1,
            "stage": "wave9-execution",
            "run_dir": str(run),
            "source_run": str(source),
            "source_initial_sha256": INITIAL_SHA256,
            "config_sha256": initial["config_sha256"],
            "files": {OPENING_PROOF: PASS_SHA256},
        }
        if prepare:
            files["receipt.json"] = _owned_bytes(
                source, f"{SOURCE_INITIAL}/receipt.json", INITIAL_SHA256
            )
            _prepare(run, binding, proof, files)
        ledger = Wave9Execution(
            run, (config, refs, manifest), design, binding, prior_roles
        )
        ledger._source_lock_owner = get_ident()
        token = _CURRENT.set(ledger)
        try:
            ledger._verify(INITIAL_KEY)
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _CURRENT.reset(token)


def prepare_execution(run):
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
