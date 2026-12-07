"""The held Wave 9 checkpoint must fail closed before any new publication."""

import hashlib
import io
from unittest.mock import Mock

import polars as pl
import pytest


@pytest.fixture
def stop():
    from labor_market_embeddings.synthetic_naics import scale_wave9_requalification

    return scale_wave9_requalification


@pytest.mark.parametrize("replacement", [None, b"replaced"])
def test_pin_failure_precedes_publication(tmp_path, monkeypatch, stop, replacement):
    monkeypatch.setattr(stop, "PINS", {"anchor": hashlib.sha256(b"signed").hexdigest()})
    if replacement:
        (tmp_path / "anchor").write_bytes(replacement)
    with pytest.raises((OSError, ValueError)):
        stop.verify_wave9_stop(tmp_path)
    assert not (tmp_path / stop.RUN_NAME).exists()


def test_replay_rejects_new_publication(tmp_path, stop):
    from types import SimpleNamespace

    ledger = SimpleNamespace(root=tmp_path)
    replay = stop._ReceiptReplay(ledger)
    with pytest.raises(ValueError):
        replay._publish_node("assemblies/other", {}, {})
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "change",
    [
        "move_exact",
        "move_near",
        "arm",
        "extra_arm",
        "role",
        "wave",
        "tranche",
        "initial_count",
        "repair_count",
        "attempts",
        "comparison_bytes",
        "happy",
    ],
)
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
            ("augmented", 22232, 0, 1),
        ]
    }
    comparison.update(
        assembly_sha256="a", baseline_sha256="b", input_sha256="c", schema_version=1
    )
    summary = {
        "wave": 9,
        "dispatch": "w009-r2-repair",
        "decision": "pass",
        "quota_deficits": [None] * 268,
    }
    if change == "move_exact":
        comparison["augmented"]["match_counts"]["validation"]["exact"] = 0
        comparison["augmented"]["match_counts"]["test"]["exact"] = 1
    elif change == "move_near":
        comparison["augmented"]["match_counts"]["test"]["exact"] = 1
        comparison["augmented"]["match_counts"]["test"]["near_duplicate"] = 0
    elif change == "extra_arm":
        comparison["unexpected"] = comparison["baseline"]
    elif change == "arm":
        comparison["baseline"]["candidate_count"] = 22232
    elif change == "role":
        comparison["augmented"]["role_counts"]["test"] = 3012
    elif change == "wave":
        summary["wave"] = 8
    elif change == "tranche":
        summary["dispatch"] = "w009-r3-repair"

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
        stop.RELEASE_PATH,
        {
            "corpus.parquet": corpus.getvalue(),
            "report.json": stop._json(
                {
                    "counts": {"attempted": 24379},
                    "wave_qualifications": [{"resolution_examples": {}}],
                }
            ),
        },
    )
    node(stop.QUALIFICATION, {"summary.json": stop._json(summary)})
    replay = {
        "assembly": str(tmp_path / stop.ASSEMBLY_PATH),
        "release": str(tmp_path / stop.RELEASE_PATH),
        "digests": {"assembly": assembly, "release": release},
    }
    write(f"{stop.HANDOFF}/verified-replay.json", stop._json(replay))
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
    if change in {
        "initial_count",
        "repair_count",
        "attempts",
        "comparison_bytes",
        "happy",
    }:
        from contextlib import nullcontext
        from types import SimpleNamespace

        ledger = SimpleNamespace(
            root=tmp_path / stop.RUN, manifest=None, references=None
        )
        ledger._names = lambda stage: list(stop.HELD_TRANCHES)

        def requests(wave, round_no, tranche):
            count = 2500 if round_no == 1 else 242
            return (
                None,
                None,
                {"attempted": count - (change == tranche + "_count")},
                None,
            )

        ledger.read_requests = requests
        monkeypatch.setattr(
            stop.execution, "verified_execution", lambda run: nullcontext(ledger)
        )
        monkeypatch.setattr(stop, "_protection", lambda *args: {})
        original = stop._receipt_files

        def stage_files(root, key, pin):
            if key == stop.ASSEMBLY_PATH:
                return {"screen_sha256": "screen", "qualification_sha256": {}}, {}
            if key.startswith("screens/"):
                rows = range(24378 if change == "attempts" else 24379)
                return {}, {
                    "screened.jsonl": pl.DataFrame({"example_id": rows})
                    .write_ndjson()
                    .encode()
                }
            return original(root, key, pin)

        monkeypatch.setattr(stop, "_receipt_files", stage_files)

        def compare(directory, output):
            assert (directory / "candidates.jsonl").read_bytes() == b""
            assert (directory / "comparison-template.json").read_bytes() == b"{}"
            output.write_bytes(
                b"changed" if change == "comparison_bytes" else stop._json(comparison)
            )

        monkeypatch.setattr(stop, "_repeat_comparison", compare)
        publish = Mock(
            side_effect=[tmp_path / stop.ASSEMBLY_PATH, tmp_path / stop.RELEASE_PATH]
        )
        monkeypatch.setattr(stop.scale_release, "publish_local", publish)
        if change == "happy":
            result = stop.verify_wave9_stop(tmp_path)
            assert publish.call_count == 2
            assert result.attempts.height == 24379
        else:
            with pytest.raises(ValueError):
                stop.verify_wave9_stop(tmp_path)
        assert not (tmp_path / stop.RUN_NAME).exists()
        return
    publish = Mock(side_effect=AssertionError("held fixture reached publication"))
    monkeypatch.setattr(stop.scale_release, "publish_local", publish)
    expected = (
        "held qualification" if change in ("wave", "tranche") else "held comparison"
    )
    with pytest.raises(ValueError, match=expected):
        stop.verify_wave9_stop(tmp_path)
    publish.assert_not_called()
    assert not (tmp_path / stop.RUN_NAME).exists()


@pytest.mark.parametrize("difference", ["file", "receipt"])
def test_receipt_replay_rejects_different_bytes(
    tmp_path, stop, monkeypatch, difference
):
    from types import SimpleNamespace

    ledger = SimpleNamespace(root=tmp_path / stop.RUN, prepare_sha256="prepare")
    name = f"assemblies/{stop.ASSEMBLY}"
    files = {"held.txt": b"signed"}
    receipt = {
        "schema_version": 1,
        "stage": "assemblies",
        "prepare_sha256": "prepare",
        "files": {"held.txt": stop._hash(b"signed")},
    }
    pin = stop._hash(stop._json(receipt))
    monkeypatch.setattr(stop, "PINS", {f"{stop.ASSEMBLY_PATH}/receipt.json": pin})
    monkeypatch.setattr(stop, "_receipt_files", lambda *args: (receipt, files))
    replay = stop._ReceiptReplay(ledger)
    assert replay._publish_node(name, {}, files) == receipt
    metadata = {"unexpected": 1} if difference == "receipt" else {}
    payload = files if difference == "receipt" else {"held.txt": b"replacement"}
    with pytest.raises(ValueError, match="differs"):
        replay._publish_node(name, metadata, payload)


@pytest.mark.parametrize(
    "change", ["none", "carried", "missing_activity", "exception", "repair", "side"]
)
def test_signed_protection_inventory(stop, monkeypatch, tmp_path, change):
    from types import SimpleNamespace

    manifest = pl.DataFrame(
        {
            "code": [str(i) for i in range(1012)],
            "wave": [8] * 800 + [9] * 100 + [10] * 112,
        }
    )
    fresh = [str(i) for i in range(800, 900)]
    pairs = [("325611", "325620"), ("332618", "332999")] + [
        (str(i), str(i + 1)) for i in range(12)
    ]
    fresh[:2] = [pairs[0][0], pairs[1][1]]
    codes = manifest["code"].to_list()
    codes[800:900] = fresh
    manifest = manifest.with_columns(pl.Series("code", codes))
    ids = [str(i) for i in range(22232)]
    assigned = [codes[i % 800] for i in range(19833)]
    assigned += [fresh[i % 100] for i in range(2399)]
    alternatives = [None] * len(ids)
    resolution = {}
    recurring = []
    for index, (left, right) in enumerate(pairs):
        side = right if index == 1 else left
        witness = assigned.index(side)
        alternatives[witness] = left if side == right else right
        resolution["review-" + side] = ids[witness]
        recurring.append(
            {
                "status": "resolved",
                "codes": [left, right],
                "affected_codes": [side],
                "resolution_review_ids": {side: ["review-" + side]},
            }
        )
    corpus = pl.DataFrame(
        {
            "example_id": ids,
            "description": ids,
            "code": assigned,
            "alternative_code": alternatives,
            "format": ["close_code"] * len(ids),
            "activity_sha256": ["repair"] * len(ids),
        }
    )
    ledger = SimpleNamespace(
        manifest=manifest,
        root=tmp_path,
        opening=SimpleNamespace(corpus=corpus.head(19833)),
        design={code: {"activities": {"a": "activity"}} for code in fresh},
    )
    groups = {
        code: {"a": [ids[19833 + i]], "b": [ids[19933 + i]]}
        for i, code in enumerate(fresh)
    }
    groups[fresh[-1]].pop("b")
    coverage = {
        code: {
            "passes": True,
            "scope_exception": code == fresh[-1],
            "confirmed_activity_ids": list(groups[code]),
        }
        for code in fresh
    }
    pins = {"qualifications/w009-r2-repair/receipt.json": "repair"}
    if change == "carried":
        ledger.opening.corpus = ledger.opening.corpus.with_columns(
            pl.lit("changed").alias("description")
        )
    elif change == "missing_activity":
        groups[fresh[0]].pop("b")
    elif change == "exception":
        coverage[fresh[-1]]["confirmed_activity_ids"] = ["uncited"]
    elif change == "repair":
        pins["qualifications/w009-r2-repair/receipt.json"] = "initial"
    elif change == "side":
        resolution.pop("review-0")
    monkeypatch.setattr(stop, "_activity_groups", lambda *args: groups)
    summary = {"activity_coverage": coverage, "recurring_pairs": recurring}
    if change == "none":
        result = stop._protection(ledger, corpus, summary, pins, resolution)
        assert len(result["predecessor_ids"]) == 19833
        assert len(result["opened_codes"]) == 900
        assert len(result["boundary_groups"]) == 14
    else:
        with pytest.raises(ValueError):
            stop._protection(ledger, corpus, summary, pins, resolution)
