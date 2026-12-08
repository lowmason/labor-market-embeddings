"""Exercise the Wave 11 entry points and scoped opening evidence."""

from contextlib import contextmanager

import pytest

from labor_market_embeddings.synthetic_naics import scale_cli


def test_wave11_cli_uses_verified_execution(tmp_path, monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave11_execution as wave11

    root = tmp_path / wave11.RUN_NAME
    ledger = object()

    @contextmanager
    def verified(run, *, prepare=False):
        assert run == root
        if prepare:
            root.mkdir()
        yield ledger

    monkeypatch.setattr(wave11, "verified_execution", verified)
    scale_cli.main(["execute-wave11", "--run-dir", str(root)])
    assert root.is_dir()
    assert scale_cli.open_ledger(root) is ledger
    with scale_cli._batch_ledger(root) as current:
        assert current is ledger


@pytest.mark.parametrize("wave, round_no, tranche", [(10, 3, "repair"), (11, 4, "repair")])
def test_wave11_rejects_requests_beyond_the_signed_budget(wave, round_no, tranche):
    from labor_market_embeddings.synthetic_naics import scale_wave11_execution as wave11

    execution = object.__new__(wave11.Wave11Execution)
    with pytest.raises(ValueError, match="bounded Wave 11|Invalid wave or round"):
        execution.requests(wave, round_no, tranche, {})


def test_scope_projection_keeps_original_activity_identifiers_and_digest():
    from labor_market_embeddings.synthetic_naics.scale_wave11_opening import (
        _project_scope,
    )

    plan = {"activities": {"activity_1": "Mount parts", "activity_2": "Populate a board"}}
    audit = {
        "diversity_verified": False,
        "scope_exception": None,
        "confirmed_activity_ids": ["activity_1", "activity_2"],
        "activity_sha256": "a" * 64,
    }
    source = {
        "eligible_sources": {"definition": {}, "index": {}},
        "rationale": "Both descriptions name the same population operation.",
    }
    projected_plan, projected_audit = _project_scope(plan, audit, source)

    assert projected_plan["activities"] == plan["activities"]
    assert projected_plan["scope_exception_locators"] == ["definition", "index"]
    assert projected_plan["scope_exception"] == source["rationale"]
    assert projected_audit == {
        **audit,
        "diversity_verified": True,
        "scope_exception": source["rationale"],
    }
    assert audit["scope_exception"] is None


def test_plan16_reopen_requires_the_execution_initial_pin(tmp_path):
    from labor_market_embeddings.synthetic_naics import scale_wave11_execution as wave11

    root = tmp_path / wave11.SOURCE / wave11.SOURCE_INITIAL
    root.mkdir(parents=True)
    (root / "receipt.json").write_text("{}")

    with pytest.raises(ValueError, match="Digest"):
        wave11._initial(root.parent)


@pytest.mark.parametrize("command", ["assemble", "report"])
def test_wave11_publication_runs_inside_verified_context(tmp_path, monkeypatch, command):
    from labor_market_embeddings.synthetic_naics import scale_wave11_execution as wave11

    ledger = object()
    locked = False

    @contextmanager
    def verified(run):
        nonlocal locked
        locked = True
        try:
            yield ledger
        finally:
            locked = False

    def publish(current, *, report, comparison_path):
        assert current is ledger and locked
        assert report is (command == "report")
        assert comparison_path is None
        return tmp_path

    monkeypatch.setattr(wave11, "verified_execution", verified)
    monkeypatch.setattr(scale_cli, "publish_local", publish)
    scale_cli.main([command, "--run-dir", str(tmp_path / wave11.RUN_NAME)])


def test_wave11_pass_repair_only_exports_scheduled_signed_quota_deficits():
    from labor_market_embeddings.synthetic_naics import scale_wave11_execution as wave11

    execution = object.__new__(wave11.Wave11Execution)
    slots = [
        {"code": "123456", "slot": 3, "repair_reason": "quota"},
        {"code": "123456", "slot": 4, "repair_reason": "quota"},
        {"code": "123456", "slot": 5, "repair_reason": "diversity"},
    ]
    summary = {
        "decision": "pass",
        "quota_deficits": [{"code": "123456", "slot": 3}, {"code": "987654", "slot": 1}],
    }

    assert execution._eligible_repair_slots(summary, slots) == slots[:1]
    with pytest.raises(ValueError, match="No unresolved"):
        execution._eligible_repair_slots(summary, slots[1:])
    with pytest.raises(ValueError, match="preceding needs_repair"):
        execution._eligible_repair_slots({**summary, "decision": "stop"}, slots)


def test_wave11_checks_scoped_custody_through_signed_generator_identity():
    import polars as pl

    from labor_market_embeddings.synthetic_naics.scale_wave8_opening import (
        SCOPED_TRANCHE,
        _ScopedEvidence,
    )
    from labor_market_embeddings.synthetic_naics.scale_wave11_opening import (
        Wave11Opening,
    )

    scoped = object.__new__(_ScopedEvidence)
    scoped.batch = "a" * 64
    scoped.settings = {"generator_id": "scoped-worker"}
    scoped.identities = {"scoped-worker"}
    scoped.batch_ids = {"scoped.123456": "123456"}
    opening = object.__new__(Wave11Opening)
    opening.scoped_generators_for = scoped.generators_for
    opening.source_roots = {"b" * 64: "ordinary"}
    opening.screen = pl.DataFrame(
        [
            {
                "wave": 7,
                "round": 1,
                "tranche": SCOPED_TRANCHE,
                "code": "123456",
                "batch_id": "scoped.123456",
                "batch_sha256": scoped.batch,
                "generation_config": '{"generator_id":"scoped-worker"}',
            },
            {
                "wave": 10,
                "round": 1,
                "tranche": "initial",
                "code": "654321",
                "batch_id": "w010-r1-initial.654321",
                "batch_sha256": "b" * 64,
                "generation_config": '{"generator_id":"ordinary-worker"}',
            },
        ]
    )

    opening._check_response_custody()
    opening.source_roots.clear()
    with pytest.raises(ValueError, match="lacks historical response custody"):
        opening._check_response_custody()

    opening.screen = opening.screen.head(1).with_columns(pl.lit("{}").alias("generation_config"))
    with pytest.raises(ValueError, match="Invalid historical scoped response identity"):
        opening._check_response_custody()
