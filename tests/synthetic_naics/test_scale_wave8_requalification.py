"""The held Wave 8 checkpoint must fail closed before any new publication."""

import hashlib
import io
from unittest.mock import Mock

import polars as pl
import pytest


@pytest.fixture
def stop():
    from labor_market_embeddings.synthetic_naics import scale_wave8_requalification

    return scale_wave8_requalification


@pytest.mark.parametrize("replacement", [None, b"replaced"])
def test_pin_failure_precedes_publication(tmp_path, monkeypatch, stop, replacement):
    monkeypatch.setattr(stop, "PINS", {"anchor": hashlib.sha256(b"signed").hexdigest()})
    if replacement:
        (tmp_path / "anchor").write_bytes(replacement)
    with pytest.raises((OSError, ValueError)):
        stop.verify_wave8_stop(tmp_path)
    assert not (tmp_path / stop.RUN_NAME).exists()


def test_replay_rejects_new_publication(tmp_path, stop):
    from types import SimpleNamespace

    ledger = SimpleNamespace(root=tmp_path)
    replay = stop._ReceiptReplay(ledger)
    with pytest.raises(ValueError):
        replay._publish_node("assemblies/other", {}, {})
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("change", ["matrix", "arm", "role", "wave", "tranche"])
def test_loader_holds_before_replay_publication(tmp_path, monkeypatch, stop, change):
    comparison = {
        arm: {
            "candidate_count": count,
            "role_counts": {"test": 3013, "validation": 4042},
            "match_counts": {
                "test": {"exact": hits, "near_duplicate": near},
                "validation": {"exact": near, "near_duplicate": 0},
            },
        }
        for arm, count, hits, near in [
            ("baseline", 0, 0, 0),
            ("augmented", 19837, 3, 1),
        ]
    }
    summary = {
        "wave": 8,
        "dispatch": "w008-r2-repair",
        "decision": "pass",
        "quota_deficits": [None] * 163,
    }
    if change == "matrix":
        comparison["augmented"]["match_counts"]["test"]["near_duplicate"] = 0
    elif change == "arm":
        comparison["baseline"]["candidate_count"] = 19837
    elif change == "role":
        comparison["augmented"]["role_counts"]["test"] = 3012
    elif change == "wave":
        summary["wave"] = 9
    else:
        summary["dispatch"] = "w008-r3-repair"

    def write(relative, raw):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def node(relative, payloads):
        digests = {
            name: write(f"{relative}/{name}", raw) for name, raw in payloads.items()
        }
        receipt = stop._json({"files": digests})
        return {**digests, "receipt.json": write(f"{relative}/receipt.json", receipt)}

    corpus = io.BytesIO()
    pl.DataFrame({"example_id": ["fictional"]}).write_parquet(corpus)
    assembly = node(
        stop.ASSEMBLY_PATH, {"candidates.jsonl": b"", "comparison-template.json": b"{}"}
    )
    release = node(
        stop.RELEASE_PATH, {"corpus.parquet": corpus.getvalue(), "report.json": b"{}"}
    )
    node(stop.QUALIFICATION, {"summary.json": stop._json(summary)})
    replay = {
        "assembly": str(tmp_path / stop.ASSEMBLY_PATH),
        "release": str(tmp_path / stop.RELEASE_PATH),
        "digests": {"assembly": assembly, "release": release},
    }
    write(f"{stop.HANDOFF}/cold-replay.json", stop._json(replay))
    write(f"{stop.HANDOFF}/comparison.json", stop._json(comparison))
    for name in stop.PINS:
        if not (tmp_path / name).exists():
            write(name, b"fixture")
    monkeypatch.setattr(
        stop,
        "PINS",
        {
            name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
            for name in stop.PINS
        },
    )
    publish = Mock(side_effect=AssertionError("held fixture reached publication"))
    monkeypatch.setattr(stop.scale_release, "publish_local", publish)
    expected = (
        "held qualification" if change in ("wave", "tranche") else "held comparison"
    )
    with pytest.raises(ValueError, match=expected):
        stop.verify_wave8_stop(tmp_path)
    publish.assert_not_called()
