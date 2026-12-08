"""The execution ledger uses the actual signed Wave 9 request identities."""

import shutil
from pathlib import Path

import pytest

from labor_market_embeddings.synthetic_naics import scale_wave9_execution as wave9


@pytest.fixture
def source_root(tmp_path):
    artifacts = Path(__file__).resolve().parents[4] / "synthetic-naics"
    original = artifacts / wave9.SOURCE
    if not (original / "wave9-initial").is_dir():
        pytest.skip("Local signed Plan 14 dispatch is unavailable")
    source = tmp_path / original.name
    for relative in (
        "wave9-initial",
        "scoped-pass",
        "qualification",
        "assembly",
    ):
        shutil.copytree(original / relative, source / relative)
    for relative in ("replay-approval.json", "operator/wave9-design-audit.json"):
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original / relative, target)
    shutil.copytree(
        artifacts / "scale-2022",
        tmp_path / "scale-2022",
        ignore=shutil.ignore_patterns(
            *(
                p.name
                for p in (artifacts / "scale-2022").iterdir()
                if p.name
                not in {"config.json", "manifest.parquet", "references.parquet"}
            )
        ),
    )
    return source


def test_signed_bytes_are_copied_and_later_waves_are_rejected(source_root):
    root = source_root.parent / wave9.RUN_NAME
    with wave9.verified_execution(root, prepare=True) as ledger:
        design, slots, receipt, digest = ledger.read_requests(9, 1)
        assert digest == wave9.INITIAL_SHA256
        assert len(design) == 100
        assert receipt["attempted"] == len(slots) == 2500
        code = receipt["manifest_order"][0]
        batch, request, found = ledger.read_batch(f"{wave9.INITIAL_NAME}.{code}")
        assert batch.height == 25 and found == digest
        assert (root / request / f"{code}.jsonl").read_bytes() == (
            source_root / "wave9-initial" / f"{code}.jsonl"
        ).read_bytes()
        with pytest.raises(ValueError, match="bounded"):
            ledger.requests(10, 1, "initial", {})


def test_reopen_rejects_tampered_opening_and_replay(source_root):
    root = source_root.parent / wave9.RUN_NAME
    with wave9.verified_execution(root, prepare=True):
        pass
    replay = source_root / "replay-approval.json"
    replay.write_bytes(b"{}")
    with pytest.raises(ValueError), wave9.verified_execution(root):
        pytest.fail("Reopen trusted changed replay approval")


def test_cli_bootstraps_and_reopens_only_the_wave9_execution(source_root):
    from labor_market_embeddings.synthetic_naics import scale_cli

    root = source_root.parent / wave9.RUN_NAME
    scale_cli.main(["execute-wave9", "--run-dir", str(root)])
    ledger = scale_cli.open_ledger(root)
    assert type(ledger) is wave9.Wave9Execution
    assert ledger.read_requests(9, 1)[3] == wave9.INITIAL_SHA256
    with pytest.raises(ValueError, match="bounded"):
        ledger.read_requests(8, 1)
