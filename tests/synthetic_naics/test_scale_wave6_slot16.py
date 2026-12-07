"""Fictional, independently pinned single-slot custody fixtures."""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_wave5 as five
from labor_market_embeddings.synthetic_naics import scale_wave6_requalification as prior
from labor_market_embeddings.synthetic_naics import scale_wave6_slot16 as scoped
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_review import ReviewHistory


@pytest.fixture
def adoption():
    row = {
        "code": "623990",
        "slot": 25,
        "format": "close_code",
        "activity_id": "B",
        "example_id": scoped.ADOPTIONS[25],
        "description": "Fictional residence.",
        "activity_sha256": "a",
        "judgment_sha256": "j",
    }
    digest = _hash(row["description"].encode())
    label = {
        "example_id": row["example_id"],
        "review_id": "p",
        "second_review_id": "s",
        "outcome": "exact",
        "independent_exact": True,
        "needs_second_review": True,
        "assigned_code": "623990",
        "description_sha256": digest,
    }
    judgment = {
        "review_id": "p",
        "assigned_code": "623990",
        "description_sha256": digest,
        "reviewer_id": "first",
        "review_pass": "primary",
    }
    second = dict(
        judgment, review_id="s", reviewer_id="second", review_pass="secondary"
    )
    activity = {
        "example_id": row["example_id"],
        "review_id": "p",
        "activity_id": "B",
        "description_sha256": digest,
        "confirmed": True,
        "boundary_confirmed": True,
    }
    return row, row.copy(), label, judgment, second, activity


@pytest.mark.parametrize(
    "change", ["unchanged", "text", "lineage", "missing secondary", "wrong boundary"]
)
def test_adoption_requires_original_locked_evidence(adoption, change):
    signed, selected, label, primary, secondary, activity = adoption
    if change == "text":
        selected["description"] += " Changed."
    elif change == "lineage":
        selected["judgment_sha256"] = "substitute"
    elif change == "missing secondary":
        secondary = {}
    elif change == "wrong boundary":
        activity["boundary_confirmed"] = False
    args = signed, selected, label, primary, secondary, activity, "561210"
    if change == "unchanged":
        scoped._check_adoption(*args)
    else:
        with pytest.raises(ValueError, match="adopt"):
            scoped._check_adoption(*args)


@pytest.fixture
def dry(tmp_path, monkeypatch):
    root = tmp_path / prior.PARENT_NAME
    root.mkdir()
    run = tmp_path / scoped.RUN_NAME / "cohort"
    evidence = tmp_path / ".sdd" / "fiction"
    evidence.mkdir(parents=True)
    plan = tmp_path / scoped.PLAN_FILE
    plan.parent.mkdir(parents=True)
    plan.write_bytes(b"Fictional plan")
    monkeypatch.setattr(scoped, "PLAN_SHA", _hash(plan.read_bytes()))
    refs = []
    for code, number, indices in [
        ("623990", 1841, [18472, 18473, 18477, 18480, 18483]),
        ("624110", 1845, []),
        ("624221", 1854, []),
        ("561210", 1654, [17364, 17365]),
    ]:
        refs.append((code, "definition", five._definition(number), "Fiction"))
        refs.extend((code, "index", five._index(i), "Fiction") for i in indices)
    parent = SimpleNamespace(
        config={"style_guidance": "fiction"},
        manifest=pl.DataFrame({"code": ["623990"], "sector_code": ["62"]}),
        references=pl.DataFrame(
            refs, schema=["code", "kind", "locator", "text"], orient="row"
        ),
    )
    signed = dict(
        scoped._bindings(),
        evidence={},
        schema_version=1,
        verdict="pass",
        independent_of_design=True,
        independent_of_generation=True,
        designer_id="plan12-design-controller",
        reviewer_id="fictional-review",
        slots=scoped.approved_slots(),
        design_sha256=_hash(_json(scoped.approved_design(parent.references))),
        adopted_rows=[],
        witnesses=[],
        source_decisions={},
    )
    preflight = evidence / "preflight.json"
    preflight.write_bytes(_json(signed))
    monkeypatch.setattr(scoped, "PREFLIGHT_SHA", _hash(preflight.read_bytes()))

    @contextmanager
    def sources(path, review):
        assert path == root
        yield (
            SimpleNamespace(
                parent=parent,
                parent_history=ReviewHistory(),
                qualification_source_actors=set(),
                prior_corpus=pl.DataFrame(),
            ),
            pl.DataFrame({"slot_id": ["old"], "example_id": ["old"]}),
        )

    monkeypatch.setattr(scoped, "_verified_sources", sources)
    return root, run, evidence, preflight, signed


@pytest.mark.parametrize(
    "change", ["unchanged", "extra slot", "diagnostic parent", "stale signature"]
)
def test_publish_or_reopen_single_request(dry, monkeypatch, change):
    root, run, evidence, preflight, signed = dry
    if change == "extra slot":
        signed["slots"] += prior.approved_slots()[1:]
    elif change == "diagnostic parent":
        signed["parent_checkpoint_sha256"] = scoped.ASSEMBLY_SHA
    elif change == "stale signature":
        signed["reviewer_id"] = "changed"
    preflight.write_bytes(_json(signed))
    if change != "stale signature":
        monkeypatch.setattr(scoped, "PREFLIGHT_SHA", _hash(preflight.read_bytes()))
    if change != "unchanged":
        with pytest.raises(ValueError):
            scoped.prepare_cohort(root, run, evidence)
        assert not run.exists()
        return
    ledger = scoped.prepare_cohort(root, run, evidence)
    batch_id = f"{prior.COHORT}.623990"
    _, node, _ = ledger.read_batch(batch_id)
    payload = run / node / "623990.jsonl"
    first = payload.read_bytes()
    assert len(first.splitlines()) == 1
    assert json.loads(first)["slot"] == 16
    with scoped.verified_cohort(run) as cached:
        _, node, _ = cached.read_batch(batch_id)
        assert (cached.root / node / "623990.jsonl").read_bytes() == first


def test_original_wave6_generator_cannot_adopt():
    screen = pl.DataFrame(
        {"wave": [6], "generation_config": ['{"worker_id":"FICTIONAL-GENERATOR"}']}
    )
    with pytest.raises(ValueError, match="generation"):
        scoped._check_generation_independence("fictional-generator", screen)


def test_changed_signed_evidence_before_rename_blocks_publication(dry, monkeypatch):
    root, run, evidence, preflight, signed = dry
    raw = root.parent / "fictional-evidence"
    raw.write_bytes(b"original")
    signed["evidence"][raw.name] = _hash(raw.read_bytes())
    preflight.write_bytes(_json(signed))
    monkeypatch.setattr(scoped, "PREFLIGHT_SHA", _hash(preflight.read_bytes()))
    publish = scoped.Slot16Cohort._publish_node

    def change_after_freeze(ledger, key, metadata, files):
        receipt = publish(ledger, key, metadata, files)
        if key == f"requests/{prior.COHORT}":
            raw.write_bytes(b"changed")
        return receipt

    monkeypatch.setattr(scoped.Slot16Cohort, "_publish_node", change_after_freeze)
    with pytest.raises(ValueError, match="Digest mismatch"):
        scoped.prepare_cohort(root, run, evidence)
    assert not run.exists()


@pytest.mark.parametrize("change", ["sibling request", "signed preflight"])
def test_request_rechecks_active_custody(dry, change):
    root, run, evidence, preflight, _ = dry
    scoped.prepare_cohort(root, run, evidence)
    with scoped.verified_cohort(run) as cached:
        if change == "sibling request":
            (run / "requests" / "w006-r2-repair").mkdir()
        else:
            preflight.write_bytes(b"stale")
        with pytest.raises(ValueError):
            cached.read_batch(f"{prior.COHORT}.623990")


def test_history_collapses_identical_attempts_and_refuses_conflicts():
    old = pl.DataFrame({"example_id": ["old"], "description": ["original"]})
    rows = pl.DataFrame({"example_id": ["new", "new"], "description": ["one", "one"]})
    assert scoped._unique_history(old, rows)["example_id"].to_list() == ["old", "new"]
    with pytest.raises(ValueError, match="Conflicting"):
        scoped._unique_history(
            old, rows.with_columns(pl.Series("description", ["one", "two"]))
        )
