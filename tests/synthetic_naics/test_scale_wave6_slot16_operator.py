"""Conflicting evidence cannot disappear behind a failed qualification invocation."""

import json
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_wave6_slot16 as cohort
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_slot16_release as release,
)


@pytest.mark.parametrize("dirty", [False, True])
def test_screen_conflict_records_hold_and_rechecks_dispatch(tmp_path, dirty):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave6_slot16_operator as operator,
    )

    root = tmp_path / cohort.RUN_NAME / "cohort"
    root.mkdir(parents=True)
    (tmp_path / cohort.prior.RUN_NAME).mkdir()
    (tmp_path / cohort.prior.PARENT_NAME).mkdir()
    unexpected = root.parent / "dispatch" / "requests" / "w007-r1-initial"
    if dirty:
        unexpected.mkdir(parents=True)

    def screen(*args):
        old = pl.DataFrame({"example_id": ["duplicate"], "description": ["old"]})
        cohort._unique_history(
            old, old.with_columns(pl.lit("changed").alias("description"))
        )

    ledger = SimpleNamespace(root=root, screen=screen)
    with pytest.raises(ValueError, match="Conflicting historical"):
        operator.screen_or_hold(ledger)
    path = root.parent / "operator" / operator.HOLD_FILE
    record = json.loads(path.read_bytes())
    assert record["decision"] == "hold"
    assert record["wave7_request_directories"] == int(dirty)
    assert record["zero_wave7_exports_verified"] is (not dirty)
    original = path.read_bytes()
    if not dirty:
        unexpected.mkdir(parents=True)
    with pytest.raises(ValueError, match="1 Wave 7"):
        operator.require_no_hold(root)
    with pytest.raises(ValueError, match="hold"):
        release.build_proposal(ledger)
    assert path.read_bytes() == original
