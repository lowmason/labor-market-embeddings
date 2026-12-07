"""The held Wave 8 checkpoint must fail closed before any new publication."""

import hashlib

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


@pytest.mark.parametrize("drift", ["matrix", "arm", "role"])
def test_reject_changed_comparison(stop, drift):
    evidence = {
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
    stop._check_counts(evidence)
    if drift == "matrix":
        evidence["augmented"]["match_counts"]["test"]["near_duplicate"] = 0
    elif drift == "arm":
        evidence["baseline"]["candidate_count"] = 1
    else:
        evidence["augmented"]["role_counts"]["validation"] -= 1
    with pytest.raises(ValueError):
        stop._check_counts(evidence)


@pytest.mark.parametrize("change", [{"wave": 9}, {"dispatch": "w008-r3-repair"}])
def test_changed_wave_or_tranche_holds(stop, change):
    summary = {
        "wave": 8,
        "dispatch": "w008-r2-repair",
        "decision": "pass",
        "quota_deficits": [None] * 163,
    }
    stop._check_terminal(summary)
    with pytest.raises(ValueError):
        stop._check_terminal(summary | change)


def test_replay_rejects_new_publication(tmp_path, stop):
    from types import SimpleNamespace

    ledger = SimpleNamespace(root=tmp_path)
    replay = stop._ReceiptReplay(ledger)
    with pytest.raises(ValueError):
        replay._publish_node("assemblies/other", {}, {})
    assert not list(tmp_path.iterdir())
