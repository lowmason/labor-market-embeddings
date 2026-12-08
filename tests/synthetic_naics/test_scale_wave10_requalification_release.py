"""Exercise scoped Wave 10 release and replay failures with fictional evidence."""

import importlib
import json
from dataclasses import replace
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release, scale_review
from labor_market_embeddings.synthetic_naics import (
    scale_wave10_requalification as source,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json


@pytest.fixture
def release():
    try:
        return importlib.import_module(
            "labor_market_embeddings.synthetic_naics.scale_wave10_requalification_release"
        )
    except ModuleNotFoundError as error:
        pytest.fail(f"Wave 10 release interface unavailable: {error}")


@pytest.fixture
def scope(tmp_path, monkeypatch, release):
    code = source.TARGET_CODE
    digest = "a" * 64
    rows = [
        {
            "example_id": eid,
            "code": code,
            "description": text,
            "format": scale_release.SLOT_FORMAT[slot],
            "slot": slot,
            "activity_id": f"activity_{slot}",
            "source_locators": ["fictional"],
            "alternative_code": None,
            "distinguishing_fact": None,
            "prompt_revision": "fixture",
            "model_version": "fixture",
            "generation_config": '{"generator_id":"fixture-generator"}',
            "batch_sha256": digest,
            "judgment_sha256": digest,
            "activity_sha256": digest,
            "provenance": "synthetic",
        }
        for eid, slot, text in (
            ("incumbent", 1, "Loads parts onto circuit boards."),
            ("displaceable", 10, "Populates digital control boards."),
        )
    ]
    corpus = pl.DataFrame(rows, schema=scale_release.CORPUS_SCHEMA)
    attempts = corpus.with_columns(
        pl.lit(True).alias("active"),
        pl.lit(True).alias("mechanically_eligible"),
        pl.col("description")
        .map_elements(source.normalize, return_dtype=pl.String)
        .alias("normalized_text"),
    )
    held_coverage = {
        "confirmed_activity_ids": ["activity_1", "activity_10"],
        "passes": False,
        "scope_exception": None,
    }
    gaps = [
        {"code": code, "slot": slot}
        for slot in scale_release.SLOT_FORMAT
        if slot not in (1, 10)
    ]
    summary = {
        "wave": 10,
        "decision": "stop",
        "sequence": source.TERMINAL_SEQUENCE,
        "activity_coverage": {code: held_coverage},
        "pending_semantic_codes": [code],
        "exhausted_semantic_codes": [code],
        "deferred_semantic_codes": [],
        "unrepairable_semantic_codes": [],
        "recurring_pairs": [],
        "failed_rate_waves": [],
        "first_round": {"passes": True},
        "wave_rates": {"10": {"passes": True}},
        "quota_deficits": gaps,
        "repairs": [],
    }
    manifest = pl.DataFrame({"code": [code], "wave": [10]})
    old_report = scale_release.coverage_report(corpus, manifest, [summary], None)
    old_report.update(
        counts={
            "attempted": 2,
            "generated": 2,
            "screened": 2,
            "mechanically_eligible": 2,
            "reviewed": 2,
            "reconciled": 2,
            "secondary_reviews": 1,
            "retry_attempts": 0,
            "admitted": 2,
        },
        review_outcomes={"exact": 2},
    )
    protection = {
        "protected_ids": ["incumbent"],
        "predecessor_ids": ["incumbent"],
        "opened_codes": [code],
        "boundary_groups": [],
        "required_activity_counts": {},
    }
    stop = SimpleNamespace(
        artifact_root=tmp_path,
        ledger=SimpleNamespace(
            opening=SimpleNamespace(fresh_reviews=set()), _passed=set()
        ),
        attempts=attempts,
        corpus=corpus,
        manifest=manifest,
        report=old_report,
        summary=summary,
        review_history=scale_review.ReviewHistory(),
        protection=protection,
        protected_ids=frozenset(protection["protected_ids"]),
    )
    run = tmp_path / source.RUN_NAME
    run.mkdir()
    crosswalk = tuple(
        {
            "example_id": row["example_id"],
            "operation_id": source.COMPONENT_LOADING,
            "canonical_row_sha256": _hash(_json(row)),
        }
        for row in rows
    )
    decision = source.ScopeDecision(
        "scope_exception",
        digest,
        digest,
        {"reviewer_id": "fixture-source", "witness_ids": ["incumbent"]},
        {"auditor_id": "fixture-auditor"},
        crosswalk,
        None,
        None,
    )
    evidence = source.TargetEvidence(
        decision,
        "pass",
        0,
        crosswalk,
        run / source.TARGET_QUALIFICATION / "receipt.json",
        digest,
    )
    monkeypatch.setattr(release, "_authenticate_stop", lambda _: None)
    monkeypatch.setattr(source, "verify_wave10_stop", lambda _: stop)
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: decision)
    monkeypatch.setattr(source, "_qualify_target", lambda *_, **__: evidence)
    monkeypatch.setattr(source, "ATTEMPT_COUNT", 2)
    monkeypatch.setattr(source, "OPENED_COUNT", 1)
    monkeypatch.setattr(source, "OPENED_GAPS", len(gaps))
    monkeypatch.setattr(source, "UNOPENED_SLOTS", 0)
    monkeypatch.setattr(source, "ADMITTED_COUNT", 2)
    monkeypatch.setattr(source, "RECURRING_PAIR_COUNT", 0)
    monkeypatch.setattr(release, "_ordinary_review_roles", lambda _: set())

    def isolated_comparison(directory, output):
        raw = json.loads((directory / "comparison-template.json").read_bytes())
        for arm in ("baseline", "augmented"):
            raw[arm].update(
                status="clear",
                role_counts=scale_release.ROLE_COUNTS,
                match_counts={
                    role: {"exact": 0, "near_duplicate": 0}
                    for role in scale_release.ROLE_COUNTS
                },
            )
        output.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", isolated_comparison)
    return stop, run, evidence


def test_exception_preserves_selection_and_requires_a_pinned_approval(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    qualification = release.qualify_selection(stop, run, evidence)
    assert qualification == run / "qualification/receipt.json"
    assert pl.read_parquet(run / "assembly/corpus.parquet").equals(stop.corpus)
    continuation = json.loads((run / "assembly/continuation.json").read_bytes())
    assert continuation["attempt_count"] == 2
    assert continuation["attempt_history_sha256"] == source.PINS[source.SCREEN_PATH]

    approval = _json(release.independent_replay(stop, run, release.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    with pytest.raises(ValueError, match="untrusted"):
        release.scoped_pass(stop, run, approval)
    monkeypatch.setattr(release, "REPLAY_SHA256", _hash(approval))
    with pytest.raises(ValueError, match="untrusted"):
        release.scoped_pass(stop, run, approval + b" ")
    assert not (run / "scoped-pass").exists()
    assert release.scoped_pass(stop, run, approval).is_file()


@pytest.mark.parametrize("changed", ["corpus", "attempt", "pairs", "witness"])
def test_incomplete_cumulative_evidence_cannot_pass(scope, release, changed):
    stop, run, evidence = scope
    if changed == "corpus":
        stop.corpus = stop.corpus.with_columns(pl.lit("changed").alias("description"))
    elif changed == "attempt":
        stop.attempts = stop.attempts.head(1)
    elif changed == "pairs":
        stop.summary["recurring_pairs"] = [{"status": "open"}]
    else:
        stop.protection["predecessor_ids"] = ["missing"]

    with pytest.raises(ValueError):
        release.qualify_selection(stop, run, evidence)
    assert not (run / "qualification").exists()


def test_pass_requires_authenticated_scope_receipt(scope, release):
    stop, run, evidence = scope
    with pytest.raises(ValueError, match="target evidence"):
        release.qualify_selection(stop, run, replace(evidence, request_count=1))
    assert not (run / "qualification").exists()


@pytest.mark.parametrize("changed", ["stale", "nonzero", "survivor"])
def test_replay_rejects_changed_artifacts_without_publishing(scope, release, changed):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    comparison = run / "qualification/comparison.json"
    if changed == "survivor":
        (run / "assembly/candidates.jsonl").write_bytes(b"foreign wire")
    else:
        raw = json.loads(comparison.read_bytes())
        if changed == "stale":
            raw["assembly_sha256"] = "1" * 64
        else:
            raw["augmented"]["match_counts"]["test"]["exact"] = 1
            raw["augmented"]["status"] = "issue"
        comparison.write_bytes(_json(raw))

    with pytest.raises(ValueError):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)
    assert not (run / "scoped-pass").exists()


def test_fresh_nonzero_comparison_seals_only_aggregate_counts(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    compare = release._repeat_comparison

    def nonzero(directory, path):
        compare(directory, path)
        raw = json.loads(path.read_bytes())
        raw["baseline"]["match_counts"]["validation"]["near_duplicate"] = 1
        raw["baseline"]["status"] = "issue"
        path.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", nonzero)

    with pytest.raises(ValueError, match="Census comparison held"):
        release.qualify_selection(stop, run, evidence)
    counts = json.loads((run / "comparison-hold/counts.json").read_bytes())
    assert counts["baseline"]["validation"]["near_duplicate"] == 1
    assert not (run / "qualification").exists()

    monkeypatch.setattr(release, "_repeat_comparison", compare)
    with pytest.raises(ValueError, match="Census comparison held"):
        release.qualify_selection(stop, run, evidence)


def test_replacement_changes_one_same_slot_and_keeps_displaced_attempt(
    scope, release, monkeypatch
):
    stop, run, existing = scope
    decision = replace(
        existing.decision,
        disposition="second_activity",
        source={
            **existing.decision.source,
            "second_activity": {"id": "fictional_second_operation"},
        },
        slot=10,
        incumbent_id="displaceable",
    )
    before = stop.attempts.row(1, named=True)
    text = "Fictional evidence for the independently confirmed second operation."
    attempt = {
        **before,
        "example_id": "replacement",
        "description": text,
        "normalized_text": source.normalize(text),
        "activity_id": decision.source["second_activity"]["id"],
        "wave": 10,
        "round": 3,
        "tranche": "plan16-requalification",
    }
    seq = source.TERMINAL_SEQUENCE + 1
    judgment = {
        "review_id": "scoped-primary",
        "example_id": attempt["example_id"],
        "needs_second_review": True,
        "second_review_id": "scoped-secondary",
        "assigned_code": source.TARGET_CODE,
        "outcome": "exact",
        "description_sha256": _hash(text.encode()),
        "judgment_sha256": "b" * 64,
        "independent_exact": True,
        "sequence": seq,
        "generated_sequence": seq,
        "dispatch_review_sequence": seq - 1,
    }
    evidence = replace(
        existing,
        decision=decision,
        request_count=1,
        attempt=attempt,
        judgment=judgment,
        displaced_id=decision.incumbent_id,
    )
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: decision)
    monkeypatch.setattr(source, "_qualify_target", lambda *_, **__: evidence)
    release.qualify_selection(stop, run, evidence)

    assembly = run / "assembly"
    selected = pl.read_parquet(assembly / "corpus.parquet")
    assert selected["example_id"].to_list() == ["incumbent", "replacement"]
    assert selected.row(0, named=True) == stop.corpus.row(0, named=True)
    assert selected["slot"].to_list() == [1, 10]
    assert stop.attempts.row(1, named=True) == before
    excluded = json.loads((assembly / "selection-exclusion.json").read_bytes())
    assert excluded["eligible_for_future_selection"] is False
    assert excluded["displaced_row"] == stop.corpus.row(1, named=True)
    continuation = json.loads((assembly / "continuation.json").read_bytes())
    assert continuation["attempt_count"] == 3
    assert continuation["scoped_attempt_sha256"] == _hash(_json(attempt))
    assert continuation["selection_exclusion_sha256"] == _hash(_json(excluded))


def test_replay_requires_independence_from_scope_signers(scope, release, monkeypatch):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    overlapped = replace(
        evidence.decision,
        source={
            **evidence.decision.source,
            "reviewer_id": release.REPLAY_REVIEWER.upper(),
        },
    )
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: overlapped)
    monkeypatch.setattr(
        source,
        "_qualify_target",
        lambda *_, **__: replace(evidence, decision=overlapped),
    )

    with pytest.raises(ValueError, match="overlaps"):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)

    assert not (run / "scoped-pass").exists()


def test_fresh_independent_nonzero_blocks_an_existing_approval(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    approval = _json(release.independent_replay(stop, run, release.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    monkeypatch.setattr(release, "REPLAY_SHA256", _hash(approval))
    original = (run / "qualification/comparison.json").read_bytes()
    compare = release._repeat_comparison

    def nonzero(directory, path):
        compare(directory, path)
        raw = json.loads(path.read_bytes())
        raw["augmented"]["match_counts"]["test"]["exact"] = 1
        raw["augmented"]["status"] = "issue"
        path.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", nonzero)
    with pytest.raises(ValueError, match="Census comparison held"):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)

    assert (run / "qualification/comparison.json").read_bytes() == original
    counts = json.loads((run / "comparison-hold/counts.json").read_bytes())
    assert counts["augmented"]["test"] == {"exact": 1, "near_duplicate": 0}
    with pytest.raises(ValueError, match="Census comparison held"):
        release.scoped_pass(stop, run, approval)
    assert not (run / "scoped-pass").exists()


@pytest.mark.parametrize("changed_outcome", [False, True])
def test_pair_replay_preserves_signed_repair_annotations(
    scope, release, monkeypatch, changed_outcome
):
    stop, _, evidence = scope
    code = source.TARGET_CODE
    other = "334412"
    incumbent = stop.attempts.row(0, named=True)
    witness = {
        **incumbent,
        "slot": 23,
        "round": 2,
        "format": "close_code",
        "alternative_code": other,
        "distinguishing_fact": "Components are installed on bare boards.",
    }
    misses = [
        {
            **incumbent,
            "example_id": f"miss-{i}",
            "description": text,
            "normalized_text": source.normalize(text),
            "active": False,
            "round": 1,
        }
        for i, text in enumerate(("Fabricates bare boards.", "Etches board traces."), 1)
    ]
    stop.attempts = pl.concat(
        [pl.DataFrame([witness]), stop.attempts.tail(1), pl.DataFrame(misses)],
        how="diagonal_relaxed",
    )
    stop.corpus = stop.attempts.head(2).select(scale_release.CORPUS_SCHEMA.keys())
    stop.review_history.judged = pl.DataFrame(
        [
            {
                "example_id": row["example_id"],
                "review_id": review_id,
                "needs_second_review": exact,
                "second_review_id": "witness-second" if exact else None,
                "assigned_code": code if exact else other,
                "outcome": "exact" if exact else "different_code",
                "description_sha256": _hash(row["description"].encode()),
                "judgment_sha256": "a" * 64,
                "independent_exact": exact,
                "sequence": i,
                "generated_sequence": i,
                "dispatch_review_sequence": i - 1,
            }
            for i, (row, review_id, exact) in enumerate(
                [
                    (misses[0], "wrong-1", False),
                    (misses[1], "wrong-2", False),
                    (witness, "witness-review", True),
                ],
                1,
            )
        ],
        schema=scale_review.JUDGED_SCHEMA,
    )
    stop.review_history.activities = pl.DataFrame(
        {"boundary_review_ids": [["witness-review"]]}
    )
    stop.ledger.opening.fresh_reviews.add("witness-review")
    pair = {
        "codes": [other, code],
        "affected_codes": [code],
        "wrong_review_ids": ["wrong-1", "wrong-2"],
        "latest_distinct_miss": 2,
        "distinct_descriptions": 3 if changed_outcome else 2,
        "resolution_review_ids": {code: ["witness-review"]},
        "status": "resolved",
        "boundaries": {code: {"alternative_code": other}},
        "corrective_action": "Keep the independently reviewed close-code witness.",
        "unverified_boundaries": {},
    }
    stop.summary["recurring_pairs"] = [pair]
    stop.summary["quota_deficits"] = [
        {"code": code, "slot": slot}
        for slot in scale_release.SLOT_FORMAT
        if slot not in (10, 23)
    ]
    monkeypatch.setattr(source, "ATTEMPT_COUNT", 4)
    monkeypatch.setattr(source, "RECURRING_PAIR_COUNT", 1)

    if changed_outcome:
        with pytest.raises(ValueError, match="Global review history changed"):
            release._qualify_history(stop, stop.corpus, evidence)
    else:
        _, summary = release._qualify_history(stop, stop.corpus, evidence)
        assert summary["recurring_pairs"] == [pair]
        assert summary["resolution_examples"] == {"witness-review": "incumbent"}


@pytest.mark.parametrize(
    "participant", ["plan16-task3-implementer", "plan16-live-operator"]
)
def test_replay_rejects_live_operator_or_implementer_even_if_configured(
    scope, release, monkeypatch, participant
):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    monkeypatch.setattr(release, "REPLAY_REVIEWER", participant)

    with pytest.raises(ValueError, match="independent replay reviewer"):
        release.independent_replay(stop, run, participant)
