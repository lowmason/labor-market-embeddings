"""Bounded scoring contracts on authored cases and candidate rankings."""

from dataclasses import replace

import polars as pl
import pytest

from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import RankBatch
from labor_market_embeddings.retrieval.scorecard import paired_intervals
from labor_market_embeddings.retrieval.shortlist import BoundedArm, score_shortlists, take_candidates

LEAVES = [f"311{i:03d}" for i in range(1, 22)]
MANIFEST = CandidateManifest(
    pl.DataFrame({
        "code": ["311", *LEAVES],
        "parent_code": [None, *(["311"] * len(LEAVES))],
        "level": [3, *([6] * len(LEAVES))],
    }),
    pl.DataFrame(), pl.DataFrame(), "fixture",
)
RANK_SCHEMA = {
    "case_id": pl.String, "arm": pl.String, "code": pl.String,
    "rank": pl.Int64, "score": pl.Float64,
}


def _batch(arm, orders):
    return RankBatch(
        pl.DataFrame([
            (case, arm, code, rank, 1 / rank)
            for case, codes in orders.items()
            for rank, code in enumerate(codes, 1)
        ], orient="row", schema=RANK_SCHEMA),
        pl.DataFrame({
            "case_id": list(orders),
            "status": ["ranked" if codes else "unscorable" for codes in orders.values()],
        }),
        {},
    )


def _candidates(orders):
    return take_candidates(_batch("bm25", orders), MANIFEST, arm="bm25", scorer_digest="fixture-bm25")


def _cases(labels, **fields):
    return pl.DataFrame({
        "case_id": list(labels),
        "phrase_id": list(labels),
        "judgment": ["leaf" if label else "ancestor" for label in labels.values()],
        "leaves": [[label] if label else [] for label in labels.values()],
        "ancestor": [None if label else "311" for label in labels.values()],
        **fields,
    }, schema_overrides={"leaves": pl.List(pl.String), "ancestor": pl.String})


def _actions(choices):
    return pl.DataFrame(
        [(case, arm, action, None) for arm, actions in choices.items() for case, action in actions.items()],
        orient="row", schema=dict.fromkeys(["case_id", "arm", "action", "broader_code"], pl.String),
    )


def _score(arms, cases, choices):
    return score_shortlists(arms, cases, MANIFEST, track="adjudicated", actions=_actions(choices))


def _cell(table, metric, arm="control", weighting="pair"):
    return table.filter(
        (pl.col("metric") == metric) & (pl.col("group") == "all")
        & (pl.col("arm") == arm) & (pl.col("weighting") == weighting)
    ).row(0, named=True)


@pytest.mark.parametrize("change", ["foreign", "duplicate", "omitted"])
def test_rejects_foreign_duplicate_or_omitted_candidate(change):
    candidates = _candidates({"q": LEAVES})
    output = LEAVES[:19]
    last = {"foreign": LEAVES[20:21], "duplicate": LEAVES[18:19], "omitted": []}
    arm = BoundedArm("control", candidates, _batch("control", {"q": output + last[change]}), {})
    with pytest.raises(ValueError):
        _score([arm], _cases({"q": LEAVES[0]}), {"control": {"q": "display"}})


def test_keeps_input_rank_action_and_blank_misses():
    labels = dict(zip("abcdef", [LEAVES[i] for i in (0, 20, 5, 1, 2)] + [None], strict=True))
    reference = {key: LEAVES if key != "e" else [] for key in labels}
    output = {key: codes[:20] for key, codes in reference.items()}
    arm = BoundedArm("control", _candidates(reference), _batch("control", output), {})
    choices = dict(zip(labels, ["display", "display", "display", "refer", "refer", "display"], strict=True))
    panel = _score([arm], _cases(labels), {"control": choices})
    assert _cell(panel.aggregates, "end_to_end_display_hit")["estimate"] == pytest.approx(1 / 5)
    assert _cell(panel.aggregates, "input_hit")["estimate"] == pytest.approx(3 / 5)
    assert _cell(panel.aggregates, "accepted_error")["estimate"] == pytest.approx(3 / 4)
    assert panel.case_metrics.sort("case_id")["miss_stage"].to_list() == [
        "hit", "input", "rank", "action", "input", None,
    ]
    assert _cell(panel.aggregates, "mrr_at_20")["estimate"] == pytest.approx((1 + 1 / 6 + .5) / 5)
    assert _cell(panel.aggregates, "miss_stage_input")["numerator"] == 2
    assert "mrr" not in panel.case_metrics


def test_rejected_scorer_retains_input_hit():
    candidates = _candidates({"q": LEAVES})
    control = BoundedArm("control", candidates, _batch("control", {"q": LEAVES[:20]}), {})
    failed = BoundedArm("challenger", candidates, _batch("challenger", {"q": []}), {})
    panel = _score([control, failed], _cases({"q": LEAVES[0]}), {
        "control": {"q": "display"}, "challenger": {"q": "refer"},
    })
    row = panel.case_metrics.filter(pl.col("arm") == "challenger").row(0, named=True)
    assert row["input_hit"] == 1 and row["end_to_end_display_hit"] == 0
    assert row["miss_stage"] == "rank" and row["mrr_at_20"] == 0
    with pytest.raises(ValueError):
        _score([failed], _cases({"q": LEAVES[0]}), {"challenger": {"q": "display"}})


def test_reports_both_discordance_directions():
    candidates = _candidates({"a": LEAVES, "b": LEAVES})
    first = LEAVES[:20]
    second = first[5:] + first[:5]
    control = BoundedArm("control", candidates, _batch("control", {"a": first, "b": second}), {})
    challenger = BoundedArm("challenger", candidates, _batch("challenger", {"a": second, "b": first}), {})
    panel = _score([control, challenger], _cases({"a": LEAVES[0], "b": LEAVES[0]}, record_weight=[2, 5]), {
        arm: {"a": "display", "b": "display"} for arm in ("control", "challenger")
    })
    intervals = paired_intervals(
        panel, comparator="control", cluster_by_case=pl.DataFrame({"case_id": ["a", "b"], "cluster_id": ["a", "b"]}),
        replicates=20, seed=4,
    )
    row = _cell(intervals, "end_to_end_display_hit", "challenger", weighting="record")
    assert row["favorable_count"] == row["unfavorable_count"] == 1
    assert (row["favorable_weight"], row["unfavorable_weight"]) == pytest.approx((5, 2))
    assert row["estimate"] == pytest.approx(3 / 7)
    assert _cell(intervals, "mrr_at_20", "challenger")["estimate"] == 0


def test_candidate_digest_binds_order_scores_status_and_pins():
    batch = _batch("bm25", {"a": LEAVES, "b": []})
    candidates = take_candidates(batch, MANIFEST, arm="bm25", scorer_digest="fixture-bm25")
    reordered = replace(batch, rankings=batch.rankings.reverse(), query_status=batch.query_status.reverse())
    assert take_candidates(reordered, MANIFEST, arm="bm25", scorer_digest="fixture-bm25").digest == candidates.digest
    for revised, manifest, scorer in [
        (replace(batch, rankings=batch.rankings.with_columns(pl.col("score") + 1)), MANIFEST, "fixture-bm25"),
        (batch, replace(MANIFEST, digest="different"), "fixture-bm25"),
        (batch, MANIFEST, "different"),
    ]:
        assert take_candidates(revised, manifest, arm="bm25", scorer_digest=scorer).digest != candidates.digest
    assert candidates.inputs.columns == ["case_id", "code", "rank", "score"]
    assert candidates.inputs["code"].to_list() == LEAVES[:20]
