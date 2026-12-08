"""Scoped release regressions using ordinary synthetic fixtures only."""

from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release as release


@pytest.fixture
def scoped():
    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification_release,
    )

    return scale_wave9_requalification_release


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
def test_protected_evidence_required_even_after_clear_counts(scoped, stop, fixture_id):
    frame = stop.corpus.filter(pl.col("example_id") != fixture_id)
    with pytest.raises(ValueError):
        scoped._selection(stop, release.candidate_bytes(frame))


def test_quota_only_loss_preserves_slots_and_increases_total(scoped, stop):
    survivors = stop.corpus.filter(pl.col("example_id") != "d")
    rebuilt = scoped._selection(stop, release.candidate_bytes(survivors))
    assert rebuilt.equals(survivors)
    assert rebuilt.height == stop.corpus.height - 1


def test_wire_is_canonical_and_original(scoped, stop):
    wire = release.candidate_bytes(stop.corpus.filter(pl.col("example_id") != "d"))
    for altered in (
        wire.replace(b"fixture", b"revised"),
        b"\n".join(reversed(wire.splitlines())) + b"\n",
    ):
        with pytest.raises(ValueError):
            scoped._selection(stop, altered)


def test_unexplained_deletion_rejected(scoped, tmp_path):
    with pytest.raises(ValueError):
        scoped._check_exclusion(tmp_path, b'{"example_id":"fixture"}\n', {})


def test_comparison_cannot_be_rebound(scoped, stop):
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


def test_reviewer_must_be_eligible(scoped, tmp_path):
    with pytest.raises(ValueError, match="independent"):
        scoped.replay_packet(tmp_path, "live-operator")


@pytest.fixture
def qualified_stop(scoped, stop, tmp_path, monkeypatch):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    monkeypatch.setattr(scoped, "_check_source", lambda stop: None)
    monkeypatch.setattr(scoped, "_history_binding", lambda stop: {"attempt_count": 6})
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
    return stop, run, approval


def test_scoped_pass_requires_intact_replayed_files(
    scoped, qualified_stop, monkeypatch
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash

    stop, run, approval = qualified_stop
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval, existing_only=True)
    monkeypatch.setattr(scoped, "REPLAY_SHA256", _hash(approval))
    path = scoped.scoped_pass(stop, run, approval)
    assert path.is_file()
    assert scoped.scoped_pass(stop, run, approval, existing_only=True) == path
    (run / "assembly/corpus.parquet").write_bytes(b"rewritten provenance")
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval)
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }


def test_independent_replay_records_fixed_hold_and_blocks_reopen(
    scoped, stop, tmp_path, monkeypatch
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
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", failed)
    for _ in range(2):
        with pytest.raises(ValueError, match="^Wave 9 requalification held$"):
            scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    assert calls == [True]
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }


def test_continuation_requires_exact_approved_opening(scoped, stop, monkeypatch):
    survivors = stop.corpus.filter(pl.col("example_id") != "d")
    wire = release.candidate_bytes(survivors)
    monkeypatch.setattr(scoped, "_check_source", lambda _: None)
    with pytest.raises(ValueError):
        scoped.verify_opening_selection(stop, wire, survivors)
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", scoped._hash(wire))
    assert scoped.verify_opening_selection(stop, wire, survivors).equals(survivors)
    with pytest.raises(ValueError):
        scoped.verify_opening_selection(stop, wire, stop.corpus)


def test_missing_historical_attempt_is_rejected(scoped, stop):
    raw = stop.corpus.write_ndjson().encode()
    scoped._verify_attempts(stop.corpus, raw, expected_count=6)
    with pytest.raises(ValueError):
        scoped._verify_attempts(stop.corpus.head(5), raw, expected_count=6)


def test_gap_accounting_preserves_unopened_inventory(
    scoped,
):
    assert scoped._quota_totals(22230, 2) == (270, 2800, 3070)
    with pytest.raises(ValueError):
        scoped._quota_totals(22230, 1)


def test_independent_replay_reproduces_all_bound_evidence(
    scoped, qualified_stop, monkeypatch
):
    import json

    stop, run, approval = qualified_stop
    stop.assembly = run / "held"
    calls = []
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    counts = json.loads((run / "exclusion/counts.json").read_bytes())

    def exclude(candidates, template, data, roles, upstream, *, stop):
        calls.append((candidates, template, data, roles, upstream, stop))
        return wire, counts

    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(run / "upstream"))
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", exclude)
    packet = scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    assert calls == [
        (
            stop.assembly / "candidates.jsonl",
            stop.assembly / "comparison-template.json",
            run / "upstream/data",
            run / "upstream/conf/data/index_roles.csv",
            run / "upstream",
            stop,
        )
    ]
    assert scoped._json(packet) == approval
    assert packet["files"]["assembly/continuation.json"] == scoped._hash(
        (run / "assembly/continuation.json").read_bytes()
    )


def test_history_binding_authenticates_complete_signed_file(
    scoped, stop, tmp_path, monkeypatch
):

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    history = tmp_path / scoped.source.RUN / "screens/w009-r2-repair"
    history.mkdir(parents=True)
    frame = pl.DataFrame({"example_id": list(range(24379))})
    raw = frame.write_ndjson().encode()
    (history / "screened.jsonl").write_bytes(raw)
    screen = _json({"files": {"screened.jsonl": _hash(raw)}})
    (history / "receipt.json").write_bytes(screen)
    root_key = scoped.source.ASSEMBLY_PATH
    assembly = tmp_path / root_key
    assembly.mkdir(parents=True)
    receipt = _json({"screen_sha256": _hash(screen)})
    (assembly / "receipt.json").write_bytes(receipt)
    monkeypatch.setitem(scoped.source.PINS, f"{root_key}/receipt.json", _hash(receipt))
    stop.artifact_root = tmp_path
    stop.attempts = frame
    assert scoped._history_binding(stop) == {
        "attempt_count": 24379,
        "screen_receipt_sha256": _hash(screen),
        "attempt_history_path": f"{scoped.source.RUN}/screens/w009-r2-repair/screened.jsonl",
        "attempt_history_sha256": _hash(raw),
    }
    (history / "screened.jsonl").write_bytes(raw.splitlines(keepends=True)[0])
    with pytest.raises(ValueError):
        scoped._history_binding(stop)


def test_qualifier_rejects_stale_fresh_comparison(scoped, qualified_stop, monkeypatch):
    import json

    stop, run, _ = qualified_stop
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    receipt = json.loads((run / "exclusion/counts.json").read_bytes())

    (run / "qualification").rename(run / "prior-qualification")

    def compare(_, out):
        evidence = json.loads(
            (run / "prior-qualification/comparison.json").read_bytes()
        )
        evidence["assembly_sha256"] = "a" * 64
        out.write_bytes(scoped._json(evidence))

    monkeypatch.setattr(scoped.source, "_repeat_comparison", compare)
    with pytest.raises(ValueError, match="held"):
        scoped.qualify_survivors(stop, wire, receipt, run)
    assert (run / "hold/status.json").read_bytes() == scoped._json(
        {"stage": "qualification", "decision": "hold"}
    )


@pytest.mark.parametrize("changed", ["selection", "receipt", "inventory"])
def test_exclusion_requires_both_pins_and_published_bytes(
    scoped, qualified_stop, changed
):
    import json

    _, run, _ = qualified_stop
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    receipt = json.loads((run / "exclusion/counts.json").read_bytes())
    if changed == "selection":
        wire = b"".join(wire.splitlines(keepends=True)[1:])
        (run / "exclusion/survivors.jsonl").write_bytes(wire)
    elif changed == "receipt":
        receipt = {"fixture": False}
        (run / "exclusion/counts.json").write_bytes(scoped._json(receipt))
    else:
        (run / "exclusion/unexpected").touch()
    with pytest.raises(ValueError):
        scoped._check_exclusion(run, wire, receipt)


def test_ineligible_replay_publishes_hold_before_comparison(
    scoped, stop, tmp_path, monkeypatch
):
    stop.artifact_root = tmp_path
    stop.assembly = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    run.mkdir()
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(
        release,
        "run_wave9_contributor_exclusion",
        lambda *a, **kw: pytest.fail("exclusion reached"),
    )
    for reviewer in ("live-operator", scoped.REPLAY_REVIEWER):
        with pytest.raises(ValueError, match="^Wave 9 requalification held$"):
            scoped.independent_replay(stop, run, reviewer)
        assert (run / "hold/status.json").read_bytes() == scoped._json(
            {"stage": "independent_replay", "decision": "hold"}
        )


def test_post_export_replay_cannot_create_hold(scoped, stop, tmp_path):
    stop.artifact_root = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    (run / "wave10-initial").mkdir(parents=True)
    with pytest.raises(ValueError, match="already exists"):
        scoped.independent_replay(stop, run, "live-operator")
    assert not (run / "hold").exists()
