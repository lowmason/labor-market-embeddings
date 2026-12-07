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


@pytest.fixture
def qualified_stop(stop, tmp_path, monkeypatch):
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
    return stop, run, approval


def test_scoped_pass_requires_intact_replayed_files(qualified_stop, monkeypatch):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash

    stop, run, approval = qualified_stop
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


def test_wave9_rejects_untrusted_invocation(tmp_path):
    with pytest.raises(ValueError, match="pinned"):
        scoped.dispatch_wave9(tmp_path, replay_sha256="0" * 64, audit_sha256="1" * 64)
    assert not (tmp_path / "hold").exists()


@pytest.fixture
def wave9_inputs(qualified_stop, monkeypatch):
    from test_scale_ledger import plan

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    stop, run, approval = qualified_stop
    monkeypatch.setattr(scoped, "REPLAY_SHA256", _hash(approval))
    passed = scoped.scoped_pass(stop, run, approval)
    monkeypatch.setattr(scoped.source, "verify_wave8_stop", lambda root: stop)
    operator = run / "operator"
    operator.mkdir()
    frozen = run.parent / "scale-2022"
    frozen.mkdir()
    codes = [f"110{i:03}" for i in reversed(range(100))]
    design = {c: plan(c, codes[(i + 1) % 100]) for i, c in enumerate(codes)}
    manifest = pl.DataFrame({"code": codes, "sector_code": "11", "wave": 9})
    references = pl.DataFrame(
        {
            "code": codes,
            "kind": "definition",
            "locator": codes,
            "text": [f"Fictional activity {c}" for c in codes],
        }
    )
    config = scale_cli.SCALE_CONFIG.read_bytes()
    (frozen / "config.json").write_bytes(config)
    monkeypatch.setattr(scoped.source.execution, "CONFIG_SHA256", _hash(config))
    raw = _json(design)
    (operator / "wave9-design.json").write_bytes(raw)
    audit = {
        "schema_version": 1,
        "decision": "approved",
        "pass_sha256": _hash(passed.read_bytes()),
        "design_sha256": _hash(raw),
        "approved_codes": codes,
        "designers": ["designer"],
        "reviewer_id": "plan14-wave9-source-auditor",
    }
    for name, frame in (("manifest", manifest), ("references", references)):
        path = frozen / f"{name}.parquet"
        frame.write_parquet(path)
        pin = _hash(path.read_bytes())
        monkeypatch.setitem(scoped.source.PINS, f"scale-2022/{name}.parquet", pin)
        audit[f"{name}_sha256"] = pin
    raw = _json(audit)
    (operator / "wave9-design-audit.json").write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    return run, {"replay_sha256": _hash(approval), "audit_sha256": _hash(raw)}, codes


def test_wave9_initial_export_and_verified_reopen(wave9_inputs):
    import json

    run, pins, codes = wave9_inputs
    with pytest.raises(ValueError):
        scoped.dispatch_wave9(run, **pins, reopen=True)
    assert not (run / "wave9-initial").exists()
    receipt = scoped.dispatch_wave9(run, **pins)
    data = json.loads((receipt.parent / "dispatch.json").read_bytes())
    assert data["manifest_order"] == codes
    assert data["attempted"] == 2500
    assert data["run"] == str(run)
    assert data["plan_sha256"] == scoped.PLAN_SHA256
    assert scoped.dispatch_wave9(run, **pins, reopen=True) == receipt
    (receipt.parent / f"{codes[-1]}.jsonl").write_bytes(b"wrong batch")
    for reopen in (True, False):
        with pytest.raises(ValueError):
            scoped.dispatch_wave9(run, **pins, reopen=reopen)
    assert not (run / "hold").exists()


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "target",
    [
        "hold",
        "comparison",
        "replay-approval.json",
        "operator/wave9-design.json",
        "operator/wave9-design-audit.json",
        "manifest.parquet",
        "references.parquet",
        "substitute",
    ],
)
def test_wave9_drift_blocks_export_and_reopen(wave9_inputs, cached, target):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, codes = wave9_inputs
    if cached:
        scoped.dispatch_wave9(run, **pins)
    if target == "hold":
        (run / "hold").mkdir()
    elif target == "comparison":
        path = run / "qualification/comparison.json"
        comparison = json.loads(path.read_bytes())
        comparison["augmented"]["match_counts"]["test"]["exact"] = 1
        path.write_bytes(_json(comparison))
    elif target == "substitute":
        path = run / "operator/wave9-design.json"
        design = json.loads(path.read_bytes())
        design[codes[0]]["activities"]["a"] = "fabricate fictional spheres"
        path.write_bytes(_json(design))
        audit_path = run / "operator/wave9-design-audit.json"
        audit = json.loads(audit_path.read_bytes())
        audit["design_sha256"] = _hash(path.read_bytes())
        audit_path.write_bytes(_json(audit))
        pins["audit_sha256"] = _hash(audit_path.read_bytes())
    elif target.endswith(".parquet"):
        (run.parent / "scale-2022" / target).write_bytes(b"replaced")
    else:
        (run / target).write_bytes(b"{}")
    with pytest.raises(ValueError):
        scoped.dispatch_wave9(run, **pins, reopen=cached)
    assert (run / "wave9-initial").exists() == cached
    assert (run / "hold").exists() == (
        target == "hold" or (not cached and target != "substitute")
    )


def test_wave9_cli_verifies_stop(wave9_inputs, monkeypatch):
    from unittest.mock import Mock

    from labor_market_embeddings.synthetic_naics import scale_cli

    run, pins, _ = wave9_inputs
    verify = Mock(wraps=scoped.source.verify_wave8_stop)
    monkeypatch.setattr(scoped.source, "verify_wave8_stop", verify)
    scale_cli.main(
        [
            "wave9-initial",
            "--run-dir",
            str(run),
            "--replay-sha256",
            pins["replay_sha256"],
            "--audit-sha256",
            pins["audit_sha256"],
        ]
    )
    verify.assert_called_once_with(run.parent)


def test_wave9_rejects_path_alias_without_holding_run(wave9_inputs):
    run, pins, _ = wave9_inputs
    alias = run.parent / "alias"
    alias.symlink_to(run.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="location"):
        scoped.dispatch_wave9(alias / run.name, **pins)
    assert not (run / "hold").exists()


def test_wave9_requires_independent_source_audit_even_with_pin(
    wave9_inputs, monkeypatch
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, _ = wave9_inputs
    path = run / "operator/wave9-design-audit.json"
    audit = json.loads(path.read_bytes())
    audit["designers"] = [" PLAN14-WAVE9-SOURCE-AUDITOR "]
    raw = _json(audit)
    path.write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    pins["audit_sha256"] = _hash(raw)
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave9(run, **pins)
    assert not (run / "wave9-initial").exists()


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "auditor", ["alternate-auditor", " PLAN14-INDEPENDENT-REPLAY-REVIEWER "]
)
def test_wave9_reserved_auditor(wave9_inputs, monkeypatch, cached, auditor):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, _ = wave9_inputs
    if cached:
        scoped.dispatch_wave9(run, **pins)
    path = run / "operator/wave9-design-audit.json"
    audit = json.loads(path.read_bytes())
    audit["reviewer_id"] = auditor
    raw = _json(audit)
    path.write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    pins["audit_sha256"] = _hash(raw)
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave9(run, **pins, reopen=cached)
    assert (run / "wave9-initial").exists() == cached


def test_failed_qualification_rerun_preserves_sealed_export(
    wave9_inputs, qualified_stop
):
    run, pins, _ = wave9_inputs
    stop, _, approval = qualified_stop
    receipt = scoped.dispatch_wave9(run, **pins)
    original = receipt.read_bytes()
    with pytest.raises(ValueError):
        scoped.qualify_survivors(stop, b"stale selection", {}, run)
    assert not (run / "hold").exists()
    scoped.scoped_pass(stop, run, approval, existing_only=True)
    assert scoped.dispatch_wave9(run, **pins, reopen=True).read_bytes() == original
