"""Fictional scoped cohort and parent-custody regressions."""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_cli, scale_wave5
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_requalification as scoped,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_ledger import SLOT_FORMAT
from labor_market_embeddings.synthetic_naics.scale_review import ReviewHistory


def test_fixed_schedule_excludes_hogs_and_additions():
    slots = scoped.approved_slots()
    assert [(r["code"], r["slot"], r["format"], r["activity_id"]) for r in slots] == [
        ("623990", s, SLOT_FORMAT[s], "B") for s in (16, 22, 25)
    ]
    with pytest.raises(ValueError, match="slot"):
        scoped.validate_slots([*slots, {**slots[-1], "slot": 24}])


def test_parent_selection_is_equal_in_all_fields():
    selected = pl.DataFrame({"code": ["112210"], "slot": [1], "description": ["first"]})
    with pytest.raises(ValueError, match="selected"):
        scoped._check_selection(
            selected.with_columns(pl.lit("changed").alias("description")),
            selected,
            None,
        )


def test_raw_current_activity_must_match_locked_decisions():
    decisions = [{"code": "112210", "review_ids": ["r"]}]
    with pytest.raises(ValueError, match="activity"):
        scoped._check_audits(
            decisions, [{"code": "112210", "review_ids": []}], decisions
        )


def test_required_close_witness_cannot_move_or_lose_activity():
    w = {
        "code": "623990",
        "slot": 23,
        "example_id": "old",
        "review_id": "r",
        "description_sha256": "digest",
        "label_receipt_sha256": "label",
        "activity_receipt_sha256": scoped.STOP_SHA,
        "original_activity_id": "old-A",
        "reviewed_activity_id": "A",
        "alternative_code": "624110",
        "independent_exact": True,
    }
    row = {
        "code": "623990",
        "slot": 23,
        "example_id": "old",
        "description": "text",
        "format": SLOT_FORMAT[23],
        "activity_id": "old-A",
        "activity_sha256": scoped.STOP_SHA,
        "judgment_sha256": "label",
    }
    label = {
        **row,
        "active": True,
        "mechanically_eligible": True,
        "assigned_code": "623990",
        "outcome": "exact",
        "independent_exact": True,
        "alternative_code": "624110",
        "review_id": "r",
        "description_sha256": "digest",
    }
    audit = {
        "review_ids": ["r"],
        "boundary_review_ids": ["r"],
        "rejected_review_ids": [],
        "confirmed_activity_ids": ["old-A"],
        "independent_of_generation": True,
    }
    scoped._check_witness(w, row, label, audit)
    for changed, labeled, decision in [
        ({**row, "slot": 24}, label, audit),
        (row, {**label, "description": "different"}, audit),
        (row, {**label, "independent_exact": False}, audit),
        (row, label, {**audit, "review_ids": []}),
    ]:
        with pytest.raises(ValueError, match="witness"):
            scoped._check_witness(w, changed, labeled, decision)


def signed_decisions():
    return {
        scoped.HOGS: {
            "approved_fresh_slots": [],
            "old_to_reviewed": {f"112210-a{i}": "A" for i in (1, 2, 3)},
            "decision": "approve_single_activity",
            "confirmed_close_slots": [23, 24, 25],
        },
        scoped.HOMES: {
            "approved_fresh_slots": [16, 22, 25],
            "old_to_reviewed": {f"623990-a{i}": "A" for i in (1, 2)},
            "decision": "approve_two_activity_test",
            "confirmed_close_slots": [23, 24],
            "fresh_close_alternative": "561210",
        },
    }


@pytest.fixture
def fictional_cohort(tmp_path, monkeypatch):

    root = tmp_path / scoped.PARENT_NAME
    root.mkdir()
    run = tmp_path / scoped.RUN_NAME / "cohort"
    evidence_dir = tmp_path / ".sdd" / "plan"
    evidence_dir.mkdir(parents=True)
    plan = tmp_path / scoped.PLAN_FILE
    plan.parent.mkdir(parents=True)
    plan.write_bytes(b"approved fictional plan")
    monkeypatch.setattr(scoped, "PLAN_SHA", _hash(plan.read_bytes()))
    evidence = {
        "schema_version": 1,
        "verdict": "pass",
        "reviewer_id": "independent",
        "designer_id": "plan11-design",
        "independent_of_design": True,
        "independent_of_generation": True,
        "plan_sha256": scoped.PLAN_SHA,
        "evidence": {},
        "source_decisions": signed_decisions(),
        "witnesses": [],
        "occupied_replacements": [],
    }
    refs = []
    for code, definition, indices in [
        ("623990", 1841, [18473, 18477, 18480, 18483, 18472]),
        ("624110", 1845, []),
        ("624221", 1854, []),
        ("561210", 1654, []),
    ]:
        refs.append(
            (
                code,
                "definition",
                scale_wave5._definition(definition),
                "Fictional " + code,
            )
        )
        refs.extend(
            (code, "index", scale_wave5._index(i), f"Fictional item {i}")
            for i in indices
        )
    parent = SimpleNamespace(
        config={"style_guidance": "fictional"},
        references=pl.DataFrame(
            refs, schema=["code", "kind", "locator", "text"], orient="row"
        ),
        manifest=pl.DataFrame({"code": ["623990"], "sector_code": ["62"]}),
    )

    evidence["design_sha256"] = _hash(_json(scoped.approved_design(parent.references)))
    signed = evidence_dir / "preflight.json"
    signed.write_bytes(_json(evidence))
    monkeypatch.setattr(scoped, "PREFLIGHT_SHA", _hash(signed.read_bytes()))

    @contextmanager
    def verified(parent_root, submission):
        assert parent_root == root
        yield (
            parent,
            ReviewHistory(),
            pl.DataFrame({"slot_id": ["old"], "example_id": ["old"]}),
            pl.DataFrame(),
        )

    monkeypatch.setattr(scoped, "_verified_parent", verified)
    return root, run, evidence_dir, signed, evidence


@pytest.mark.parametrize("change", ["preflight", "raw audit", "staged request"])
def test_mid_prepare_mutation_leaves_no_published_cohort(
    fictional_cohort, monkeypatch, change
):
    root, run, evidence_dir, signed, evidence = fictional_cohort
    raw = root.parent / "raw-activity.jsonl"
    raw.write_bytes(b"original")
    evidence["evidence"][raw.name] = _hash(raw.read_bytes())
    signed.write_bytes(_json(evidence))
    monkeypatch.setattr(scoped, "PREFLIGHT_SHA", _hash(signed.read_bytes()))
    write_node = scoped.Wave6Cohort._publish_node

    def change_after_render(ledger, key, metadata, files):
        receipt = write_node(ledger, key, metadata, files)
        if key == f"requests/{scoped.COHORT}":
            assert not run.exists()
            if change == "staged request":
                (ledger.root / key / "slots.json").write_bytes(b"changed")
            else:
                (signed if change == "preflight" else raw).write_bytes(b"changed")
        return receipt

    monkeypatch.setattr(scoped.Wave6Cohort, "_publish_node", change_after_render)
    with pytest.raises(ValueError, match="Digest mismatch"):
        scoped.prepare_cohort(root, run, evidence_dir)
    assert not run.exists()


def test_active_cohort_rechecks_sibling_tranches(fictional_cohort):
    root, run, evidence_dir, _, _ = fictional_cohort
    scoped.prepare_cohort(root, run, evidence_dir)
    with scoped.verified_cohort(run) as current:
        (run / "requests" / "w006-r2-repair").mkdir()
        with pytest.raises(ValueError, match="inventory"):
            current.requests(6, 1, "initial", current.design)


def test_cohort_export_and_cached_replay_recheck_proof(fictional_cohort, monkeypatch):
    root, run, evidence_dir, signed, evidence = fictional_cohort
    signed.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Digest|preflight"):
        scoped.prepare_cohort(root, run, evidence_dir)
    assert not run.exists()
    signed.write_bytes(_json(evidence))

    with monkeypatch.context() as changed:
        approved = scoped.approved_design

        def unsigned(refs):
            design = approved(refs)
            design[scoped.HOMES]["activities"]["B"] = "Unsigned different design"
            return design

        changed.setattr(scoped, "approved_design", unsigned)
        with pytest.raises(ValueError, match="design"):
            scoped.prepare_cohort(root, run, evidence_dir)
        assert not run.exists()

    def payloads():
        return {
            p.name: p.read_bytes() for p in (run / "requests" / scoped.COHORT).iterdir()
        }

    scale_cli.main(
        [
            "wave6-cohort",
            "--parent-run-dir",
            str(root),
            "--run-dir",
            str(run),
            "--evidence-dir",
            str(evidence_dir),
        ]
    )
    ledger = scale_cli.open_ledger(run)
    before = payloads()
    assert set(before) == {"receipt.json", "slots.json", "design.json", "623990.jsonl"}
    assert [r["slot"] for r in json.loads(before["slots.json"])] == [16, 22, 25]
    assert ledger.requests(6, 1, "initial", ledger.design)["attempted"] == 3
    assert payloads() == before
    with scoped.verified_cohort(run) as current:
        signed.write_bytes(b"changed while the verified context is open")
        with pytest.raises(ValueError, match="Digest|preflight"):
            current.requests(6, 1, "initial", current.design)
        signed.write_bytes(_json(evidence))
    extra = run / "requests" / scoped.COHORT / "112210.jsonl"
    extra.write_bytes(b"unapproved hog request")
    with pytest.raises(ValueError, match="inventory"):
        ledger.requests(6, 1, "initial", ledger.design)
    extra.unlink()
    signed.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Digest|preflight"):
        ledger.requests(6, 1, "initial", ledger.design)


def test_signed_schedule_and_family_mapping_must_match_plan():
    decisions = signed_decisions()
    scoped._check_decisions(decisions)
    decisions[scoped.HOMES]["approved_fresh_slots"].append(24)
    with pytest.raises(ValueError, match="source decisions"):
        scoped._check_decisions(decisions)
    decisions[scoped.HOMES]["approved_fresh_slots"].pop()
    decisions[scoped.HOGS]["old_to_reviewed"]["112210-a2"] = "B"
    with pytest.raises(ValueError, match="source decisions"):
        scoped._check_decisions(decisions)


def test_changed_raw_parent_audit_blocks_publication(tmp_path, monkeypatch):
    parent = tmp_path / scoped.PARENT_NAME
    run = tmp_path / scoped.RUN_NAME / "cohort"
    audit = scoped.OPERATOR / "activity/decisions-1.jsonl"
    (tmp_path / audit).parent.mkdir(parents=True)
    (tmp_path / audit).write_bytes(b"changed raw decisions")
    review = {"evidence": {str(audit): _hash(b"original decisions")}}
    monkeypatch.setattr(scoped, "_authorization", lambda _: review)
    with pytest.raises(ValueError, match="Digest mismatch"):
        scoped.prepare_cohort(parent, run, tmp_path)
    assert not run.exists()
