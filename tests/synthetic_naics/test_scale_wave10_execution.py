"""Check the source-bound Wave 10 ledger and its bounded dispatch."""

import shutil
from pathlib import Path

import pytest

from labor_market_embeddings.synthetic_naics import scale_cli


@pytest.fixture
def signed_source(tmp_path):
    from labor_market_embeddings.synthetic_naics import scale_wave10_execution as wave10

    artifacts = Path(__file__).resolve().parents[4] / "synthetic-naics"
    original = artifacts / wave10.SOURCE
    if not original.is_dir():
        pytest.skip("Local signed Plan 15 dispatch is unavailable")
    source = tmp_path / original.name
    for name in (
        "wave10-initial",
        "scoped-pass",
        "qualification",
        "assembly",
        "operator",
    ):
        shutil.copytree(original / name, source / name)
    shutil.copyfile(original / "replay-approval.json", source / "replay-approval.json")
    frozen = tmp_path / "scale-2022"
    frozen.mkdir()
    for name in ("config.json", "manifest.parquet", "references.parquet"):
        shutil.copyfile(artifacts / "scale-2022" / name, frozen / name)
    return source


def test_wave10_cli_preserves_dispatch_and_limits_reopens(signed_source):
    from labor_market_embeddings.synthetic_naics import scale_wave10_execution as wave10

    root = signed_source.parent / wave10.RUN_NAME
    scale_cli.main(["execute-wave10", "--run-dir", str(root)])
    ledger = scale_cli.open_ledger(root)
    design, slots, receipt, digest = ledger.read_requests(10, 1)
    assert digest == wave10.INITIAL_SHA256
    assert len(design) == 100
    assert receipt["attempted"] == len(slots) == 2500
    code = receipt["manifest_order"][0]
    file = f"{code}.jsonl"
    assert (root / wave10.INITIAL_KEY / file).read_bytes() == (
        signed_source / "wave10-initial" / file
    ).read_bytes()
    with pytest.raises(ValueError, match="bounded"):
        ledger.requests(11, 1, "initial", {})


@pytest.mark.parametrize(
    "relative",
    (
        "replay-approval.json",
        "operator/wave10-design-audit.json",
        "assembly/continuation.json",
    ),
)
def test_wave10_reopen_reauthenticates_source(signed_source, relative):
    from labor_market_embeddings.synthetic_naics import scale_wave10_execution as wave10

    root = signed_source.parent / wave10.RUN_NAME
    with wave10.verified_execution(root, prepare=True):
        pass
    (signed_source / relative).write_bytes(b"{}")
    with pytest.raises(ValueError), wave10.verified_execution(root):
        pytest.fail("Changed source was accepted")
