"""Execute Wave 11 from the pinned Plan 16 dispatch."""

from contextlib import contextmanager
from functools import cached_property
from pathlib import Path
from threading import get_ident

from . import scale_wave9_execution as shared
from . import scale_wave10_execution as previous
from . import scale_wave10_requalification_release as release
from .scale_ledger import _dispatch
from .scale_resume import _owned_bytes, _owned_path
from .scale_wave8_execution import REPAIR_ROUNDS

RUN_NAME = "scale-2022-wave11-execution"
SOURCE = release.source.RUN_NAME
SOURCE_INITIAL = release.WAVE11_INITIAL
INITIAL_NAME = _dispatch(11, 1, "initial")
INITIAL_KEY = f"requests/{INITIAL_NAME}"
INITIAL_SHA256 = "da0280bd4deeaa44ae8820b12a78bd5cf3c65052dd6f0e7235db05ad8252bef9"
OPENING_PROOF = "opening/w010-requalified/receipt.json"
TRANCHES = (
    INITIAL_NAME,
    *(_dispatch(11, i, "repair") for i in range(2, REPAIR_ROUNDS + 2)),
)


def is_execution_dir(run):
    run = Path(run)
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _initial(root):
    return shared._initial_receipt(root, SOURCE_INITIAL, INITIAL_SHA256, SOURCE_INITIAL)


class Wave11Execution(previous.Wave10Execution):
    """Release the authenticated initial requests and two bounded repair tranches."""

    wave = 11
    tranches = TRANCHES
    initial_key = INITIAL_KEY
    initial_stage = SOURCE_INITIAL
    initial_sha = INITIAL_SHA256
    approval_role = "Plan 16 design and opening"

    @cached_property
    def opening(self):
        from .scale_wave11_opening import Wave11Opening

        with self._current_dispatch() as current:
            if current is not self:
                return current.opening
            return Wave11Opening(
                self.source,
                self._scoped_payloads,
                INITIAL_SHA256,
                opening_proof=self.opening_proof,
            )

    @property
    def opening_proof(self):
        return OPENING_PROOF, release.PASS_SHA256

    def _verified_dispatch(self):
        return verified_execution(self.root)

    def _check_dispatch_root(self):
        shared._check_root(self.root, RUN_NAME, TRANCHES)
        self._check_current_evidence()

    def _eligible_repair_slots(self, summary, slots):
        if summary["decision"] != "pass":
            return super()._eligible_repair_slots(summary, slots)
        deficits = {(row["code"], row["slot"]) for row in summary["quota_deficits"]}
        eligible = [
            slot
            for slot in slots
            if slot["repair_reason"] == "quota"
            and (slot["code"], slot["slot"]) in deficits
        ]
        if not eligible:
            raise ValueError(
                "No unresolved Wave 11 quota slots with an unspent code-round"
            )
        return eligible

    def _check_current_evidence(self):
        release._require_no_hold(self.source)
        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        _owned_bytes(self.root, OPENING_PROOF, release.PASS_SHA256)
        _owned_bytes(self.source, "scoped-pass/receipt.json", release.PASS_SHA256)
        _owned_bytes(self.source, f"{SOURCE_INITIAL}/receipt.json", INITIAL_SHA256)


@contextmanager
def verified_execution(run, *, prepare=False):
    """Hold verified Plan 16 custody throughout the Wave 11 operation."""
    run = Path(run).absolute()
    shared._check_root(run, RUN_NAME, TRANCHES)
    source = _owned_path(run.parent, SOURCE)
    with release._verified_wave11_dispatch(
        source, release.REPLAY_SHA256, release.DESIGN_AUDIT_SHA256, reopen=True
    ) as verified:
        _, prepared, design, participants, outcome, payloads = verified
        if outcome["disposition"] != "scope_exception" or outcome["request_count"] != 0:
            raise ValueError(
                "Wave 11 execution requires the pinned zero-request scope exception"
            )
        initial, files = _initial(source)
        proof = _owned_bytes(source, "scoped-pass/receipt.json", release.PASS_SHA256)
        binding = {
            "schema_version": 1,
            "stage": "wave11-execution",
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
            shared._prepare(run, binding, proof, files, INITIAL_KEY)
        roles = {*release.DESIGNERS, release.DESIGN_AUDITOR, release.REPLAY_REVIEWER}
        ledger = Wave11Execution(run, prepared, design, binding, roles | participants)
        ledger._scoped_payloads = payloads
        ledger._source_lock_owner = get_ident()
        token = shared._CURRENT.set(ledger)
        try:
            ledger._verify(INITIAL_KEY)
            yield ledger
        finally:
            ledger._source_lock_owner = None
            shared._CURRENT.reset(token)


def prepare_execution(run):
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
