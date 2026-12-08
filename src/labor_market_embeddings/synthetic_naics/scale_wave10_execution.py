"""Execute Wave 10 from the authenticated Plan 15 dispatch."""

import json
from contextlib import contextmanager
from functools import cached_property
from pathlib import Path
from threading import get_ident

from . import scale_wave9_execution as previous
from . import scale_wave9_requalification_release as release
from .cli import _hash
from .scale_ledger import _dispatch
from .scale_resume import _owned_bytes, _owned_path
from .scale_wave7_requalification import _receipt_files
from .scale_wave8_execution import REPAIR_ROUNDS

RUN_NAME = "scale-2022-wave10-execution"
SOURCE = release.source.RUN_NAME
SOURCE_INITIAL = "wave10-initial"
INITIAL_NAME = _dispatch(10, 1, "initial")
INITIAL_KEY = f"requests/{INITIAL_NAME}"
INITIAL_SHA256 = "b60099998781bb0209e1d04c69c54c56bf58322eb57baa09e7b5ff0d821dc4c6"
OPENING_PROOF = "opening/w009-requalified/receipt.json"
TRANCHES = (
    INITIAL_NAME,
    *(_dispatch(10, i, "repair") for i in range(2, REPAIR_ROUNDS + 2)),
)


def is_execution_dir(run):
    run = Path(run)
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _check_assembly(source, initial):
    qualified, files = _receipt_files(
        source, "qualification", initial["qualification_sha256"]
    )
    if (
        qualified["parents"]["assembly"] != initial["assembly_sha256"]
        or _hash(files["comparison.json"]) != initial["comparison_sha256"]
    ):
        raise ValueError("Wave 10 lacks the authenticated Census comparison")
    _, assembly = _receipt_files(source, "assembly", initial["assembly_sha256"])
    for filename, pin in (
        ("corpus.parquet", "opening_corpus_sha256"),
        ("candidates.jsonl", "opening_selection_sha256"),
        ("continuation.json", "continuation_sha256"),
    ):
        if _hash(assembly[filename]) != initial[pin]:
            raise ValueError("Wave 10 opening selection or history changed")
    return assembly, json.loads(files["report.json"])


def _source_proof(source, initial):
    if _owned_path(source, "hold").exists():
        raise ValueError("Plan 15 source release is held")
    approval = _owned_bytes(source, "replay-approval.json", release.REPLAY_SHA256)
    replay = json.loads(approval)
    receipt, status = _receipt_files(source, "scoped-pass", release.PASS_SHA256)
    if (
        initial["pass_sha256"] != release.PASS_SHA256
        or initial["replay_sha256"] != release.REPLAY_SHA256
        or initial["design_audit_sha256"] != release.DESIGN_AUDIT_SHA256
        or receipt["parents"]
        != {
            "replay": release.REPLAY_SHA256,
            "qualification": initial["qualification_sha256"],
        }
        or replay["decision"] != "pass"
        or replay["reviewer_id"] != release.REPLAY_REVIEWER
        or json.loads(status["status.json"])
        != {"decision": "pass", "wave": 9, "fitting_status": "out_of_scope"}
    ):
        raise ValueError("Wave 10 requires the authenticated Plan 15 pass")
    _check_assembly(source, initial)
    return _owned_bytes(source, "scoped-pass/receipt.json", release.PASS_SHA256)


class Wave10Execution(previous.Wave9Execution):
    """Retain Plan 4 gating and replay with the sealed Wave 10 request bytes."""

    wave = 10
    tranches = TRANCHES
    initial_key = INITIAL_KEY
    initial_stage = SOURCE_INITIAL
    initial_sha = INITIAL_SHA256
    approval_role = "Plan 15 design and opening"

    @cached_property
    def opening(self):
        from .scale_wave10_opening import Wave10Opening

        return Wave10Opening(
            self.source.parent / previous.RUN_NAME,
            self.source,
            INITIAL_SHA256,
            opening_proof=self.opening_proof,
        )

    @property
    def opening_proof(self):
        return OPENING_PROOF, release.PASS_SHA256

    def _verified_dispatch(self):
        return verified_execution(self.root)

    def _check_dispatch_root(self):
        previous._check_root(self.root, RUN_NAME, TRANCHES)
        self._check_current_evidence()

    def _check_current_evidence(self):
        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        _owned_bytes(self.root, OPENING_PROOF, release.PASS_SHA256)
        _owned_bytes(self.source, "scoped-pass/receipt.json", release.PASS_SHA256)
        _owned_bytes(self.source, f"{SOURCE_INITIAL}/receipt.json", INITIAL_SHA256)


@contextmanager
def verified_execution(run, *, prepare=False):
    """Verify signed artifacts on entry and hold the Plan 15 lock across the operation."""
    run = Path(run).absolute()
    previous._check_root(run, RUN_NAME, TRANCHES)
    source = _owned_path(run.parent, SOURCE)
    release._dispatch_inputs(source, release.REPLAY_SHA256, release.DESIGN_AUDIT_SHA256)
    with release._release_lock(source):
        initial, files = previous._initial_receipt(
            source, SOURCE_INITIAL, INITIAL_SHA256, SOURCE_INITIAL
        )
        proof = _source_proof(source, initial)
        config = json.loads(
            _owned_bytes(run.parent, "scale-2022/config.json", initial["config_sha256"])
        )
        manifest, refs, codes, design, audited = release._audited_design(source)
        if (
            any(initial[key] != value for key, value in audited.items())
            or codes != initial["manifest_order"]
            or design != json.loads(files["design.json"])
        ):
            raise ValueError(
                "Wave 10 request design differs from its authenticated audit"
            )
        binding = {
            "schema_version": 1,
            "stage": "wave10-execution",
            "run_dir": str(run),
            "source_run": str(source),
            "source_initial_sha256": INITIAL_SHA256,
            "config_sha256": initial["config_sha256"],
            "files": {OPENING_PROOF: release.PASS_SHA256},
        }
        if prepare:
            files["receipt.json"] = _owned_bytes(
                source, f"{SOURCE_INITIAL}/receipt.json", INITIAL_SHA256
            )
            previous._prepare(run, binding, proof, files, INITIAL_KEY)
        roles = {*release.DESIGNERS, release.DESIGN_AUDITOR, release.REPLAY_REVIEWER}
        ledger = Wave10Execution(run, (config, refs, manifest), design, binding, roles)
        ledger._source_lock_owner = get_ident()
        token = previous._CURRENT.set(ledger)
        try:
            ledger._verify(INITIAL_KEY)
            yield ledger
        finally:
            ledger._source_lock_owner = None
            previous._CURRENT.reset(token)


def prepare_execution(run):
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
