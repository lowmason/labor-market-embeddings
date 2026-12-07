"""Scoped release regressions using ordinary synthetic fixtures only."""

from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release as release
from labor_market_embeddings.synthetic_naics import (
    scale_wave8_requalification_release as scoped,
)


@pytest.fixture
def stop():
    corpus = pl.DataFrame(
        {
            "example_id": list("abcdef"),
            "description": [f"fixture {i}" for i in range(6)],
            "code": ["A", "B", "B", "B", "B", "C"],
            "slot": [1, 1, 2, 3, 4, 1],
        }
    )
    return SimpleNamespace(
        corpus=corpus,
        protection={
            "predecessor_ids": ["a"],
            "opened_codes": list("ABC"),
            "boundary_groups": [["b"]],
            "activities": {"B": {"1": ["b", "d"], "2": ["c"]}},
            "required_activity_counts": {"B": 2},
        },
    )


@pytest.mark.parametrize("fixture_id", list("abcf"))
def test_protected_evidence_required_even_after_clear_counts(stop, fixture_id):
    frame = stop.corpus.filter(pl.col("example_id") != fixture_id)
    with pytest.raises(ValueError):
        scoped._selection(stop, release.candidate_bytes(frame))


def test_quota_only_loss_preserves_slots_and_increases_total(stop):
    survivors = stop.corpus.filter(pl.col("example_id") != "d")
    rebuilt = scoped._selection(stop, release.candidate_bytes(survivors))
    assert rebuilt.equals(survivors)
    assert scoped._opened_gaps(rebuilt, 3) == scoped._opened_gaps(stop.corpus, 3) + 1


def test_wire_is_canonical_and_original(stop):
    wire = release.candidate_bytes(stop.corpus.head(5))
    for altered in (
        wire.replace(b"fixture", b"revised"),
        b"\n".join(reversed(wire.splitlines())) + b"\n",
    ):
        with pytest.raises(ValueError):
            scoped._selection(stop, altered)


def test_unexplained_deletion_rejected(tmp_path):
    with pytest.raises(ValueError):
        scoped._check_exclusion(tmp_path, b'{"example_id":"fixture"}\n', {})


def test_comparison_cannot_be_rebound(stop):
    from labor_market_embeddings.synthetic_naics.cli import _json

    template = release.comparison_template(stop.corpus, "a" * 64)
    for arm in ("baseline", "augmented"):
        template[arm].update(
            status="clear",
            role_counts=release.ROLE_COUNTS,
            match_counts={
                role: {"exact": 0, "near_duplicate": 0} for role in release.ROLE_COUNTS
            },
        )
    scoped.verify_clear_comparison(stop.corpus, "a" * 64, _json(template))
    with pytest.raises(ValueError):
        scoped.verify_clear_comparison(stop.corpus, "b" * 64, _json(template))


def test_reviewer_must_be_eligible(tmp_path):
    with pytest.raises(ValueError, match="independent"):
        scoped.replay_packet(tmp_path, "live-operator")


def test_scoped_pass_requires_intact_replayed_files(stop, tmp_path, monkeypatch):
    import json
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    monkeypatch.setattr(scoped, "_check_source", lambda stop: None)
    stop.artifact_root = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    (run / "exclusion").mkdir(parents=True)
    wire = release.candidate_bytes(stop.corpus.filter(pl.col("example_id") != "d"))
    receipt = {"fixture": True}
    (run / "exclusion/survivors.jsonl").write_bytes(wire)
    (run / "exclusion/counts.json").write_bytes(_json(receipt))
    monkeypatch.setattr(scoped, "COUNTS_SHA256", _hash(_json(receipt)))
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", _hash(wire))
    monkeypatch.setattr(scoped, "_aggregate_report", lambda *args: {"decision": "pass"})

    def compare(directory, output):
        evidence = json.loads((directory / "comparison-template.json").read_bytes())
        for arm in ("baseline", "augmented"):
            evidence[arm].update(
                status="clear",
                role_counts=release.ROLE_COUNTS,
                match_counts={
                    role: {"exact": 0, "near_duplicate": 0}
                    for role in release.ROLE_COUNTS
                },
            )
        output.write_bytes(_json(evidence))

    monkeypatch.setattr(scoped.source, "_repeat_comparison", compare)
    path = scoped.qualify_survivors(stop, wire, receipt, run)
    assert (
        scoped.qualify_survivors(stop, wire, receipt, run, existing_only=True) == path
    )
    approval = _json(scoped.replay_packet(run, scoped.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval, existing_only=True)
    monkeypatch.setattr(scoped, "REPLAY_SHA256", _hash(approval))
    path = scoped.scoped_pass(stop, run, approval)
    assert scoped.scoped_pass(stop, run, approval, existing_only=True) == path
    (run / "assembly/corpus.parquet").write_bytes(b"rewritten provenance")
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval)
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }


def test_independent_replay_records_fixed_hold_and_blocks_reopen(
    stop, tmp_path, monkeypatch
):
    import json

    stop.artifact_root = tmp_path
    stop.assembly = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    run.mkdir()
    calls = []

    def failed(*args, **kwargs):
        calls.append(True)
        raise ValueError("private fixture diagnostic")

    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(release, "run_wave8_contributor_exclusion", failed)
    with pytest.raises(ValueError, match="independent"):
        scoped.independent_replay(stop, run, "live-operator")
    assert not (run / "hold").exists()
    for _ in range(2):
        with pytest.raises(ValueError, match="^Wave 8 requalification held$"):
            scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    assert calls == [True]
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }
