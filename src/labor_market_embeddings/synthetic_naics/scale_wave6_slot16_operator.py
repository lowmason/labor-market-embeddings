"""Record a historical conflict independently of the qualification graph it invalidates."""

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from . import scale_wave6_slot16 as cohort
from .cli import _json
from .scale_requalification import _owned_path

HOLD_FILE = "conflicting-history-hold.json"
HISTORY_CONFLICT = "Conflicting historical records for one attempt ID"


def _run(cohort_root):
    run = cohort_root.parent
    if (
        run.name != cohort.RUN_NAME
        or cohort_root.name != "cohort"
        or cohort_root.resolve() != cohort_root.absolute()
        or not cohort_root.is_dir()
    ):
        raise ValueError("Expected canonical Plan 12 cohort for operator evidence")
    return run


def _inventory(run):
    roots = [
        run,
        _owned_path(run.parent, cohort.prior.RUN_NAME),
        _owned_path(run.parent, cohort.prior.PARENT_NAME),
    ]
    matches = []
    for root in roots:
        if not root.is_dir():
            raise ValueError(
                "Missing qualification predecessor during Wave 7 export check"
            )
        for directory, dirs, files in os.walk(root, onerror=_raise_walk_error):
            directory = Path(directory)
            if directory.name == "requests":
                matches.extend(
                    str((directory / name).relative_to(run.parent))
                    for name in dirs + files
                    if name.startswith("w007-")
                )
            # A linked subtree cannot establish a clean inventory.
            if any((directory / name).is_symlink() for name in dirs):
                raise ValueError("Linked directory in Wave 7 inventory")
    return sorted(matches)


def _raise_walk_error(error):
    raise error


def require_no_hold(cohort_root):
    run = _run(cohort_root)
    marker = _owned_path(run, "operator/" + HOLD_FILE)
    if marker.exists():
        matches = _inventory(run)
        raise ValueError(
            f"Plan 12 historical conflict hold is terminal; {len(matches)} Wave 7 request directories now present"
        )


def _record_hold(run):
    operator = _owned_path(run, "operator")
    operator.mkdir(exist_ok=True)
    marker = _owned_path(operator, HOLD_FILE)
    try:
        matches = _inventory(run)
        inventory_error = None
    except (OSError, ValueError) as error:
        matches = None
        inventory_error = str(error)
    record = {
        "schema_version": 1,
        "decision": "hold",
        "reason": HISTORY_CONFLICT,
        **cohort._bindings(),
        "preflight_sha256": cohort.PREFLIGHT_SHA,
        "wave7_requests_at_hold": matches,
        "wave7_request_directories": len(matches) if matches is not None else None,
        "inventory_error": inventory_error,
        "zero_wave7_exports_verified": matches == [],
    }
    if marker.exists():
        return
    with TemporaryDirectory(dir=operator) as temporary:
        staged = Path(temporary) / HOLD_FILE
        with staged.open("wb") as out:
            out.write(_json(record))
            out.flush()
            os.fsync(out.fileno())
        try:
            os.link(staged, marker)
        except FileExistsError:
            # Concurrent discovery preserves the first observed inventory.
            return
        directory_fd = os.open(operator, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)


@contextmanager
def hold_on_history_conflict(cohort_root):
    require_no_hold(cohort_root)
    try:
        yield
        require_no_hold(cohort_root)
    except ValueError as error:
        # Match the exact diagnostic also emitted by already-running Task 2 custody code.
        if error.args == (HISTORY_CONFLICT,):
            _record_hold(_run(cohort_root))
        raise


def screen_or_hold(ledger):
    with hold_on_history_conflict(ledger.root):
        return ledger.screen(6, 1, "initial")
