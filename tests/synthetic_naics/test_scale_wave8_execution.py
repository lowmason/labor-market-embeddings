"""Protect the signed Wave 8 request and predecessor evidence boundaries."""

import importlib
import json
import shutil
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics.cli import _hash
from labor_market_embeddings.synthetic_naics.scale_ledger import SLOT_FORMAT


@pytest.fixture(scope="module")
def frozen_root():
    root = Path(__file__).resolve().parents[4] / "synthetic-naics"
    if not (root / "scale-2022-wave7-requalification/wave8-initial").is_dir():
        pytest.skip("Local signed Plan 13 archives are unavailable")
    return root


def test_execution_preserves_signed_initial_dispatch(frozen_root, tmp_path):
    module = importlib.import_module(
        "labor_market_embeddings.synthetic_naics.scale_wave8_execution"
    )
    source = tmp_path / "scale-2022-wave7-requalification"
    initial = source / "wave8-initial"
    archive = frozen_root / source.name
    shutil.copytree(archive / initial.name, initial)
    (source / "operator").mkdir()
    for name in (
        "pass.json",
        "cold-review.json",
        "wave8-design-audit.json",
        "comparison.json",
    ):
        shutil.copy2(archive / "operator" / name, source / "operator" / name)
    shutil.copytree(archive / "survivor-proposal", source / "survivor-proposal")
    prepared = tmp_path / "scale-2022"
    prepared.mkdir()
    for name in ("config.json", "manifest.parquet", "references.parquet"):
        shutil.copy2(frozen_root / prepared.name / name, prepared / name)
    run = tmp_path / module.RUN_NAME
    with module.verified_execution(run, prepare=True) as ledger:
        design, slots, receipt, digest = ledger.read_requests(8, 1)
        assert digest == module.INITIAL_SHA256
        assert receipt["attempted"] == len(slots) == 2_500
        assert receipt["manifest_order"] == list(design)
        frozen_code = next(iter(design))
        batch, request_key, batch_digest = ledger.read_batch(
            f"{module.INITIAL_NAME}.{frozen_code}"
        )
        raw = (initial / f"{frozen_code}.jsonl").read_bytes()
        assert (run / request_key / f"{frozen_code}.jsonl").read_bytes() == raw
        assert (run / request_key / "receipt.json").read_bytes() == (
            initial / "receipt.json"
        ).read_bytes()
        assert receipt["files"][f"{frozen_code}.jsonl"] == _hash(raw)
        assert batch_digest == digest
        assert batch.equals(pl.read_ndjson(raw))
        assert dict(batch.select("slot", "format").iter_rows()) == SLOT_FORMAT
        with pytest.raises(ValueError, match="bounded"):
            ledger.requests(9, 1, "initial", {})
    comparison = source / "operator/comparison.json"
    original_comparison = comparison.read_bytes()
    comparison.write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum|digest|mismatch"):
        module.open_execution(run)
    comparison.write_bytes(original_comparison)
    (initial / f"{frozen_code}.jsonl").write_bytes(
        raw.replace(b'"slot":1', b'"slot":2')
    )
    with pytest.raises(ValueError, match="checksum|digest|mismatch"):
        module.open_execution(run)


def test_opening_projects_the_complete_signed_selection(frozen_root):
    module = importlib.import_module(
        "labor_market_embeddings.synthetic_naics.scale_wave8_execution"
    )
    opening_module = importlib.import_module(
        "labor_market_embeddings.synthetic_naics.scale_wave8_opening"
    )
    source = frozen_root / "scale-2022-wave7-requalification"
    passed = json.loads((source / "operator/pass.json").read_bytes())
    opening = opening_module.Wave8Opening(
        frozen_root / "scale-2022-wave7-execution",
        source,
        passed,
        opening_proof=(module.OPENING_PASS, module.PASS_SHA256),
    )
    corpus = pl.read_parquet(source / "survivor-proposal/corpus.parquet")
    assert opening.corpus.equals(corpus)
    assert opening.preserve_selection(corpus).equals(corpus)
    assert opening.screen.filter(pl.col("active"))["example_id"].n_unique() == 17_427
    assert opening.screen.height > 17_427
    assert len(opening.report["recurring_pairs"]) == 9
    assert all(
        pair["status"] == "resolved" for pair in opening.report["recurring_pairs"]
    )
    assert opening.history.evidence == [(module.OPENING_PASS, module.PASS_SHA256)]


def test_cross_code_collision_reopens_signed_prior_slot():
    from labor_market_embeddings.synthetic_naics.scale_ledger import screen_snapshot
    from labor_market_embeddings.synthetic_naics.scale_wave8_opening import Wave8Opening

    refs = pl.DataFrame(
        {
            "code": ["110001", "110002"],
            "kind": ["definition", "definition"],
            "locator": ["one", "two"],
            "text": ["fictional category one", "fictional category two"],
        }
    )
    candidates = pl.DataFrame(
        {
            "example_id": ["prior", "new"],
            "code": ["110001", "110002"],
            "wave": [7, 8],
            "round": [1, 1],
            "slot": [1, 1],
            "origin": ["opening", None],
            "description": ["Make red shapes", "Make RED shapes!"],
            "response_status": ["generated", "generated"],
        }
    )
    opening = Wave8Opening.__new__(Wave8Opening)
    opening.incumbents = {"prior"}
    opening.retired = set()
    opening.corpus = candidates.head(1)
    opening.screen = screen_snapshot(candidates.head(1), refs, confirmed_ids={"prior"})

    screened = opening.screen_candidates(candidates, refs, {"prior"})
    assert not screened["mechanically_eligible"].any()
    assert screened["rejection_reasons"].to_list() == [["cross_code_collision"]] * 2
    assert opening.preserve_selection(candidates.head(0)).is_empty()
