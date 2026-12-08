"""Project the verified Plan 15 selection onto the complete Wave 9 history."""

import json

import polars as pl

from . import scale_wave9_execution as predecessor
from . import scale_wave9_requalification as source
from . import scale_wave9_requalification_release as release
from .scale_resume import _owned_bytes
from .scale_wave9_opening import Wave9Opening
from .scale_wave10_execution import (
    INITIAL_SHA256,
    SOURCE_INITIAL,
    _check_assembly,
)


def _signed_corpus(run, pass_sha):
    initial, _ = predecessor._initial_receipt(
        run, SOURCE_INITIAL, INITIAL_SHA256, SOURCE_INITIAL
    )
    assembly, report = _check_assembly(run, initial)
    if pass_sha != release.PASS_SHA256 or (
        report["wave"],
        report["decision"],
        report["comparison_status"],
        report["fitting_status"],
    ) != (9, "pass", "clear", "out_of_scope"):
        raise ValueError("Wave 10 requires the scoped Plan 15 qualification")
    return pl.read_parquet(assembly["corpus.parquet"]), report


class Wave10Opening(Wave9Opening):
    """Preserve complete screen history and use only signed selection as incumbents."""

    wave = 9
    bounded_wave = 10
    opening_name = "w009-requalified"
    held_tranches = source.HELD_TRANCHES
    held_qualification = source.PINS[f"{source.QUALIFICATION}/receipt.json"]
    held_parent = predecessor.PASS_SHA256
    corpus_reader = staticmethod(_signed_corpus)
    expected_counts = (22_230, 24_379, 900)

    def __init__(self, parent_root, source_root, initial_sha, *, opening_proof):
        with predecessor.verified_execution(parent_root) as parent:
            self._load(parent, source_root, initial_sha, opening_proof)
        initial, _ = predecessor._initial_receipt(
            source_root, SOURCE_INITIAL, INITIAL_SHA256, SOURCE_INITIAL
        )
        continuation = json.loads(
            _owned_bytes(
                source_root,
                "assembly/continuation.json",
                initial["continuation_sha256"],
            )
        )
        raw = _owned_bytes(
            parent_root.parent,
            continuation["attempt_history_path"],
            continuation["attempt_history_sha256"],
        )
        archived = pl.read_ndjson(raw, infer_schema_length=None)
        if archived.height != continuation["attempt_count"] or not self.screen.drop(
            "active"
        ).equals(archived.drop("active")):
            raise ValueError("Wave 10 opening differs from the signed attempt history")
