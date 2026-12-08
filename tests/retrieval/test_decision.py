"""Fixture-only workload calibration and frozen advancement decisions."""

import json
from dataclasses import replace

import polars as pl
import pytest

from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.decision import (
    OperatingPoint,
    apply_calibration,
    calibrate_actions,
    classify_comparison,
    freeze_comparison,
)
from labor_market_embeddings.retrieval.references import RankBatch
from labor_market_embeddings.retrieval.scorecard import paired_intervals, score_panel

ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")
LEAF, MISS = "311111", "321111"
MANIFEST = CandidateManifest(
    pl.DataFrame({
        "code": ["31-33", "311", "321", LEAF, MISS],
        "parent_code": [None, "31-33", "31-33", "311", "321"],
        "level": [2, 3, 3, 6, 6],
    }),
    pl.DataFrame(), pl.DataFrame(), "fixture",
)
TARGET = OperatingPoint(2, 1, 25., 2., .10)
REFERENCE = "a" * 64


def ranks(prefix, gaps, *, misses=()):
    keys = [f"{prefix}-case-{position}" for position in range(len(gaps))]
    rows = []
    for position, gap in enumerate(gaps):
        if gap is None:
            continue
        for arm in ARMS:
            confidence = gap[arm] if isinstance(gap, dict) else gap
            codes = (MISS, LEAF) if (position, arm) in misses else (LEAF, MISS)
            rows.extend([(keys[position], arm, codes[0], 1, confidence),
                         (keys[position], arm, codes[1], 2, 0.)])
    return RankBatch(
        pl.DataFrame(rows, orient="row", schema={
            "case_id": pl.String, "arm": pl.String, "code": pl.String,
            "rank": pl.Int64, "score": pl.Float64,
        }),
        pl.DataFrame({"case_id": keys, "status": ["unscorable" if gap is None else "ranked" for gap in gaps]}),
        {},
    )


def groups(batch, prefix, weights=None):
    keys = batch.query_status["case_id"]
    return pl.DataFrame({
        "case_id": keys,
        "cluster_id": [f"{prefix}-cluster-{index}" for index in range(len(keys))],
        "weight": weights if weights is not None else [1.] * len(keys),
    })


def panel(batch, calibrated, *, target=TARGET, track="adjudicated", **fields):
    keys = batch.query_status["case_id"]
    cases = pl.DataFrame({
        "case_id": keys, "judgment": ["leaf" if track == "adjudicated" else "filed"] * len(keys),
        "leaves": [[LEAF]] * len(keys), "ancestor": [None] * len(keys), "phrase_id": keys, **fields,
    })
    return score_panel(
        batch, cases, MANIFEST, track=track, input_depth=target.input_depth,
        display_depth=target.display_depth, actions=apply_calibration(batch, calibrated),
    )


@pytest.fixture
def comparison_inputs():
    calibration_batch = ranks("cal", [.1, .2, .3, .4])
    calibration = calibrate_actions(calibration_batch, groups(calibration_batch, "cal"), TARGET, weighting="pair")
    estimate_batch = ranks("est", [.15, .25, .35, .45])
    return panel(estimate_batch, calibration), {
        "operating_point": TARGET,
        "supported_precision": True,
        "precision_basis_digest": "e" * 64,
        "reference_digest": REFERENCE,
        "calibration": calibration,
        "estimate_groups": groups(estimate_batch, "est"),
        "primary_weighting": "pair",
    }


def test_calibration_keeps_tied_weight_together_and_reuses_threshold():
    target = replace(TARGET, referrals_per_100=40.)
    batch = ranks("cal", [None, .1, .1, .2])
    weights = groups(batch, "cal", [1., 1.5, .5, 2.])
    calibrated = calibrate_actions(batch, weights, target)
    arm = calibrated.arms[0]
    assert arm.realized_referrals_per_100 == 60.
    assert arm.calibration_deviation_per_100 == 20.
    assert calibrated.split_digest == calibrate_actions(batch, weights.reverse(), target).split_digest
    estimate = ranks("est", [.15, .2, .3, None])
    actions = apply_calibration(estimate, calibrated)
    assert actions.filter(pl.col("arm") == "bm25")["action"].to_list() == [
        "refer", "display", "display", "refer",
    ]
    assert actions["broader_code"].dtype == pl.String
    assert actions["broader_code"].null_count() == 16


def test_calibration_uses_each_arms_top_two_gap():
    batch = ranks("cal", [.1, .2, .3, .4])
    # All top scores for one arm are offset equally. Their rank gaps stay unchanged.
    scored = replace(batch, rankings=batch.rankings.with_columns(
        pl.when(pl.col("arm") == "bm25").then(pl.col("score") + 2.).otherwise(pl.col("score")).alias("score"),
    ))
    calibrated = calibrate_actions(scored, groups(batch, "cal"), TARGET)
    bm25, other = calibrated.arms[:2]
    assert bm25.threshold == pytest.approx(other.threshold)
    estimate = ranks("est", [.15, .21, .4, dict.fromkeys(ARMS, .15) | {"bm25": .25}])
    actions = apply_calibration(estimate, calibrated)
    assert actions.filter(pl.col("case_id") == "est-case-3").sort("arm")["action"].to_list() == [
        "display", "refer", "refer", "refer",
    ]


@pytest.mark.parametrize(("target_rate", "action"), [(0., "display"), (100., "refer")])
def test_calibration_supports_endpoint_workloads(target_rate, action):
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), replace(TARGET, referrals_per_100=target_rate))
    # A lower margin than any calibration gap must still display at the zero-workload endpoint.
    estimate = ranks("est", [0., .6])
    assert apply_calibration(estimate, calibrated)["action"].to_list() == [action] * 8


def test_unscorable_estimation_still_covers_every_arm():
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET)
    actions = apply_calibration(ranks("est", [None]), calibrated)
    assert actions.sort("arm")["arm"].to_list() == list(ARMS)
    assert actions["action"].to_list() == ["refer"] * len(ARMS)


@pytest.mark.parametrize("corruption", ["missing_case", "missing_cluster", "zero_weight", "partial_arm"])
def test_calibration_rejects_incomplete_groups_weights_or_rankings(corruption):
    batch = ranks("cal", [.1, .2, .3, .4])
    table = groups(batch, "cal")
    if corruption == "missing_case":
        table = table.tail(3)
    elif corruption == "missing_cluster":
        table = table.with_columns(pl.lit(None, dtype=pl.String).alias("cluster_id"))
    elif corruption == "zero_weight":
        table = table.with_columns(pl.lit(0.).alias("weight"))
    else:
        batch = replace(batch, rankings=batch.rankings.tail(batch.rankings.height - 1))
    with pytest.raises(ValueError):
        calibrate_actions(batch, table, TARGET)


def test_frozen_comparator_ties_break_by_id_and_receipt_hides_split_keys(comparison_inputs):
    scores, options = comparison_inputs
    rule = freeze_comparison(scores, **options)
    assert rule.status == "frozen"
    assert rule.comparator == "bm25"
    assert rule.receipt["reference_digest"] == REFERENCE
    assert rule.receipt["primary_metric"] == "end_to_end_display_hit"
    assert rule.receipt["primary_weighting"] == "pair"
    assert rule.receipt["interval"]["confidence"] == .95
    assert rule.receipt["interval"]["bootstrap_draws"] == 10_000
    receipt = json.dumps(rule.receipt, allow_nan=False)
    for prefix in ("cal-case", "cal-cluster", "est-case", "est-cluster"):
        assert prefix not in receipt
    reverse = freeze_comparison(scores, **(options | {"estimate_groups": options["estimate_groups"].reverse()}))
    assert reverse.digest == rule.digest
    changed = freeze_comparison(scores, **(options | {"reference_digest": "b" * 64}))
    assert changed.digest != rule.digest


def test_reference_selection_uses_prespecified_weighting(comparison_inputs):
    _, options = comparison_inputs
    calibration_batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(
        calibration_batch, groups(calibration_batch, "cal", [1., .25, .20, 2.55]), TARGET, weighting="record",
    )
    weighted_estimate = ranks("est", [.15, .25, .35, .45], misses=[
        (1, "bm25"), (2, "char_trigram"), (1, "fusion"), (1, "frozen_dense"),
    ])
    scores = panel(weighted_estimate, calibrated, record_weight=[1., .25, .20, 2.55])
    rule = freeze_comparison(scores, **(options | {"primary_weighting": "record", "calibration": calibrated}))
    assert rule.comparator == "char_trigram"
    assert rule.receipt["arms"]["char_trigram"]["accepted_error"] == pytest.approx(.20 / 3)


def test_freeze_records_both_deviations_when_no_arm_meets_fixed_workload(comparison_inputs):
    _, options = comparison_inputs
    target = replace(TARGET, referrals_per_100=40.)
    calibration_batch = ranks("cal", [None, .1, .1, .2])
    calibrated = calibrate_actions(
        calibration_batch, groups(calibration_batch, "cal", [1., 1.5, .5, 2.]), target, weighting="record",
    )
    scores = panel(ranks("est", [.15, .2, .3, None]), calibrated, target=target, record_weight=[1.] * 4)
    rule = freeze_comparison(scores, **(options | {
        "operating_point": target, "calibration": calibrated, "primary_weighting": "record",
    }))
    assert rule.status == "pending"
    assert rule.comparator is None
    assert "no_eligible_comparator" in rule.pending_reasons
    arm = rule.receipt["arms"]["bm25"]
    assert arm["calibration_deviation_per_100"] == 20.
    assert arm["estimation_deviation_per_100"] == 10.
    assert "workload_guardrail" in arm["ineligible_reasons"]


def test_no_comparator_when_all_arms_exceed_accepted_error(comparison_inputs):
    _, options = comparison_inputs
    estimate = ranks("est", [.15, .25, .35, .45], misses=[(1, arm) for arm in ARMS])
    rule = freeze_comparison(panel(estimate, options["calibration"]), **options)
    assert rule.comparator is None and "no_eligible_comparator" in rule.pending_reasons
    assert "accepted_error_guardrail" in rule.receipt["arms"]["bm25"]["ineligible_reasons"]


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("operating_point", None, "missing_operating_point"),
    ("supported_precision", False, "unsupported_precision"),
    ("precision_basis_digest", None, "missing_precision_basis_receipt"),
    ("precision_basis_digest", "invalid", "invalid_precision_basis_receipt"),
    ("calibration", None, "missing_calibration"),
    ("reference_digest", "", "missing_reference_receipt"),
])
def test_missing_freeze_input_leaves_advancement_pending(comparison_inputs, field, value, reason):
    scores, options = comparison_inputs
    rule = freeze_comparison(scores, **(options | {field: value}))
    assert rule.status == "pending" and rule.comparator is None
    assert reason in rule.pending_reasons
    assert classify_comparison(
        rule, gain_interval_pp=(2.1, 5.0), accepted_error=.1, realized_referrals_per_100=25.,
    ) == "pending"


@pytest.mark.parametrize(("issue", "reason"), [
    ("overlap", "calibration_estimation_overlap"),
    ("same_case", "calibration_estimation_overlap"),
    ("missing_group", "estimation_dependence_unverifiable"),
    ("missing_case", "estimation_case_coverage"),
    ("extra_case", "estimation_case_coverage"),
])
def test_estimation_requires_exact_case_coverage_and_disjoint_groups(comparison_inputs, issue, reason):
    scores, options = comparison_inputs
    group_table = options["estimate_groups"]
    if issue == "overlap":
        group_table = group_table.with_columns(pl.col("cluster_id").replace("est-cluster-0", "cal-cluster-0"))
    elif issue == "same_case":
        group_table = group_table.with_columns(pl.col("case_id").replace("est-case-0", "cal-case-0"))
        scores = replace(scores, case_metrics=scores.case_metrics.with_columns(
            pl.col("case_id").replace("est-case-0", "cal-case-0"),
        ))
    elif issue == "missing_group":
        group_table = group_table.with_columns(pl.lit(None, dtype=pl.String).alias("cluster_id"))
    elif issue == "missing_case":
        group_table = group_table.tail(3)
    else:
        group_table = pl.concat([group_table, group_table.head(1).with_columns(pl.lit("extra").alias("case_id"))])
    rule = freeze_comparison(scores, **(options | {"estimate_groups": group_table}))
    assert rule.status == "pending" and rule.comparator is None
    assert reason in rule.pending_reasons


def test_filed_panel_does_not_select_an_adjudicated_reference(comparison_inputs):
    _, options = comparison_inputs
    estimate = ranks("est", [.15, .25, .35, .45])
    filed = panel(estimate, options["calibration"], track="filed")
    # A shared scorecard schema can carry a null adjudicated metric on filed rows.
    shared_schema = replace(filed, case_metrics=filed.case_metrics.with_columns(
        pl.lit(None, dtype=pl.Float64).alias("end_to_end_display_hit"),
    ))
    rule = freeze_comparison(shared_schema, **options)
    assert rule.comparator is None and "missing_adjudicated_panel" in rule.pending_reasons


def test_missing_weighting_and_scorecard_depth_mismatch_hold_selection(comparison_inputs):
    scores, options = comparison_inputs
    weighted = freeze_comparison(scores, **(options | {"primary_weighting": "population"}))
    assert weighted.comparator is None and "unsupported_primary_weighting" in weighted.pending_reasons
    wrong_depths = replace(scores, case_metrics=scores.case_metrics.with_columns(pl.lit(3).alias("input_depth")))
    rule = freeze_comparison(wrong_depths, **options)
    assert rule.comparator is None and "estimation_depth_mismatch" in rule.pending_reasons


@pytest.mark.parametrize(("interval", "error", "workload", "expected"), [
    ((2.1, 5.0), .10, 25., "advance"),
    ((1., 3.), .10, 25., "inconclusive"),
    ((2., 3.), .10, 25., "inconclusive"),
    ((1., 2.), .10, 25., "inconclusive"),
    ((-1., 1.9), .10, 25., "retain_reference"),
    ((2.1, 5.0), .11, 25., "retain_reference"),
    ((2.1, 5.0), .10, 25.00001, "retain_reference"),
    ((2.1, 5.0), .10, 24., "retain_reference"),
    (None, .10, 25., "pending"),
    ((5., 2.1), .10, 25., "pending"),
    ((float("nan"), 5.), .10, 25., "pending"),
    ((2.1, 5.0), None, 25., "pending"),
    ((2.1, 5.0), .10, None, "pending"),
])
def test_stage5_classification_at_fixed_workload(comparison_inputs, interval, error, workload, expected):
    scores, options = comparison_inputs
    rule = freeze_comparison(scores, **options)
    assert classify_comparison(
        rule, gain_interval_pp=interval, accepted_error=error, realized_referrals_per_100=workload,
    ) == expected


def test_missing_margin_preserves_other_approved_settings(comparison_inputs):
    scores, options = comparison_inputs
    target = replace(TARGET, minimum_gain_pp=None)
    rule = freeze_comparison(scores, **(options | {"operating_point": target}))
    assert rule.status == "pending" and "missing_minimum_gain" in rule.pending_reasons
    assert rule.receipt["operating_point"]["referrals_per_100"] == TARGET.referrals_per_100


def test_rule_binds_sampling_design_weights_and_external_receipts(comparison_inputs):
    scores, options = comparison_inputs
    ordinary = freeze_comparison(scores, **options)
    with_receipts = freeze_comparison(
        scores,
        **(options | {
            "estimate_groups": options["estimate_groups"].with_columns(pl.lit("cluster").alias("design_method")),
            "precision_basis_digest": "b" * 64,
            "candidate_selection_digest": "c" * 64,
        }),
    )
    receipt = with_receipts.receipt
    assert with_receipts.status == "frozen"
    assert receipt["estimation_split_digest"] == ordinary.receipt["estimation_split_digest"]
    assert receipt["estimation_design_digest"] != ordinary.receipt["estimation_design_digest"]
    assert receipt["estimation_weight_digest"]
    assert receipt["precision"]["basis_digest"] == "b" * 64
    assert receipt["candidate_selection_digest"] == "c" * 64


def test_single_estimation_cluster_cannot_support_paired_comparison(comparison_inputs):
    scores, options = comparison_inputs
    only_one = options["estimate_groups"].with_columns(pl.lit("shared").alias("cluster_id"))
    rule = freeze_comparison(scores, **(options | {"estimate_groups": only_one}))
    assert rule.status == "pending" and rule.comparator is None
    assert "insufficient_clusters" in rule.pending_reasons


def test_apply_calibration_rejects_reused_case_keys():
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET)
    with pytest.raises(ValueError, match="overlap"):
        apply_calibration(batch, calibrated)


def test_explicit_owner_workload_tolerance_changes_the_guardrail(comparison_inputs):
    _, options = comparison_inputs
    target = replace(TARGET, workload_tolerance_per_100=2.)
    cal_batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(cal_batch, groups(cal_batch, "cal"), target, weighting="pair")
    scores = panel(ranks("est", [.15, .25, .35, .45]), calibrated, target=target)
    rule = freeze_comparison(scores, **(options | {"operating_point": target, "calibration": calibrated}))
    assert classify_comparison(
        rule, gain_interval_pp=(2.1, 5.0), accepted_error=.1, realized_referrals_per_100=27.,
    ) == "advance"
    assert classify_comparison(
        rule, gain_interval_pp=(2.1, 5.0), accepted_error=.1, realized_referrals_per_100=27.001,
    ) == "retain_reference"


def test_individual_calibration_thresholds_match_each_arm():
    gaps = [
        dict.fromkeys(ARMS, .1) | {"bm25": 1.},
        dict.fromkeys(ARMS, .2) | {"bm25": 2.},
        dict.fromkeys(ARMS, .3) | {"bm25": 3.},
        dict.fromkeys(ARMS, .4) | {"bm25": 4.},
    ]
    batch = ranks("cal", gaps)
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET)
    assert {arm.arm: arm.threshold for arm in calibrated.arms} == {
        "bm25": 2., "char_trigram": .2, "frozen_dense": .2, "fusion": .2,
    }
    actions = apply_calibration(ranks("est", [.5]), calibrated).sort("arm")
    assert actions["action"].to_list() == ["refer", "display", "display", "display"]


def test_selected_reference_maximizes_coverage_after_referral(comparison_inputs):
    _, options = comparison_inputs
    target = replace(TARGET, referrals_per_100=100/3, max_accepted_error=.25)
    gaps = [.1, .2, .3, .4, .5, .6]
    batch = ranks("cal", gaps)
    calibrated = calibrate_actions(batch, groups(batch, "cal"), target, weighting="pair")
    # The raw five-hit winner loses an accepted leaf, whereas the other arms
    # miss only on the two referred cases and display four acceptable leaves.
    estimate = ranks("est", gaps, misses=[(2, "bm25"), *((index, arm) for index in range(2) for arm in ARMS[1:])])
    scores = panel(estimate, calibrated, target=target)
    rule = freeze_comparison(scores, **(options | {
        "operating_point": target, "calibration": calibrated, "estimate_groups": groups(estimate, "est"),
    }))
    assert rule.comparator == "char_trigram"


def test_undefined_accepted_error_excludes_an_all_referral_arm(comparison_inputs):
    _, options = comparison_inputs
    target = replace(TARGET, referrals_per_100=100.)
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), target, weighting="pair")
    estimate = ranks("est", [None] * 4)
    scores = panel(estimate, calibrated, target=target)
    rule = freeze_comparison(scores, **(options | {"operating_point": target, "calibration": calibrated}))
    assert rule.status == "pending" and rule.comparator is None
    assert "undefined_accepted_error" in rule.receipt["arms"]["bm25"]["ineligible_reasons"]


def test_calibration_requires_at_least_one_scorable_case():
    batch = ranks("cal", [None, None])
    with pytest.raises(ValueError, match="scorable"):
        calibrate_actions(batch, groups(batch, "cal"), TARGET)


def test_calibration_weighting_cannot_change_at_freeze(comparison_inputs):
    scores, options = comparison_inputs
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET, weighting="phrase")
    rule = freeze_comparison(scores, **(options | {"calibration": calibrated}))
    assert rule.comparator is None and "calibration_weighting_mismatch" in rule.pending_reasons


def test_unrecognized_design_is_pending_without_disclosing_input_labels(comparison_inputs):
    scores, options = comparison_inputs
    unknown = options["estimate_groups"].with_columns(pl.lit("private-identifier").alias("design_method"))
    rule = freeze_comparison(scores, **(options | {"estimate_groups": unknown}))
    assert rule.status == "pending" and "unsupported_design" in rule.pending_reasons
    assert "private-identifier" not in json.dumps(rule.receipt)


def test_undeclared_calibration_weighting_holds_comparison(comparison_inputs):
    scores, options = comparison_inputs
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET)
    rule = freeze_comparison(scores, **(options | {"calibration": calibrated}))
    assert rule.status == "pending" and rule.comparator is None
    assert "missing_calibration_weighting" in rule.pending_reasons


@pytest.fixture
def producer_replicate_comparison(comparison_inputs):
    _, options = comparison_inputs
    batch = ranks("cal", [.1, .2, .3, .4])
    calibrated = calibrate_actions(batch, groups(batch, "cal"), TARGET, weighting="population")
    estimate = ranks("est", [.15, .25, .35, .45])
    scores = panel(estimate, calibrated, inclusion_probability=[1.] * 4)
    design = groups(estimate, "est").with_columns(
        pl.lit("bootstrap_replicate_weights").alias("design_method"),
        pl.Series("replicate_weights", [[1., 0., 1.], [1., 2., 0.], [1., 0., 2.], [1., 2., 1.]]),
    )
    return scores, options | {
        "calibration": calibrated, "primary_weighting": "population", "estimate_groups": design,
    }


def test_producer_replicate_design_freezes_actual_draw_count(producer_replicate_comparison):
    scores, options = producer_replicate_comparison
    rule = freeze_comparison(scores, **options)
    assert rule.status == "frozen"
    assert rule.receipt["interval"]["bootstrap_draws"] == 3
    assert rule.receipt["interval"]["sampling_design"] == "bootstrap_replicate_weights"


def test_scalar_replicate_weights_are_pending_with_invalid_design_reason(producer_replicate_comparison):
    scores, options = producer_replicate_comparison
    bad = options["estimate_groups"].with_columns(pl.lit(1.).alias("replicate_weights"))
    rule = freeze_comparison(scores, **(options | {"estimate_groups": bad}))
    assert rule.status == "pending" and rule.comparator is None
    assert "invalid_replicate_weights" in rule.pending_reasons


def test_primary_coverage_needs_more_than_one_contributing_cluster(comparison_inputs):
    _, options = comparison_inputs
    estimate = ranks("est", [.15, .25, .35, .45])
    scores = panel(
        estimate, options["calibration"],
        judgment=["insufficient", "leaf", "leaf", "leaf"], leaves=[[], [LEAF], [LEAF], [LEAF]],
    )
    design = options["estimate_groups"].with_columns(
        pl.Series("cluster_id", ["no-leaf", "shared-leaf", "shared-leaf", "shared-leaf"]),
    )
    rule = freeze_comparison(scores, **(options | {"estimate_groups": design}))
    assert rule.status == "pending" and rule.comparator is None
    assert "insufficient_primary_clusters" in rule.pending_reasons
    assert rule.receipt["primary_contributing_clusters"] == 1
    assert rule.receipt["arms"]["bm25"]["end_to_end_display_hit"] == 1.


def test_pair_calibration_requires_uniform_weights_up_to_positive_scaling():
    batch = ranks("cal", [.1, .2, .3, .4])
    unit = calibrate_actions(batch, groups(batch, "cal"), TARGET, weighting="pair")
    scaled = calibrate_actions(batch, groups(batch, "cal", [2.5] * 4), TARGET, weighting="pair")
    assert scaled.arms == unit.arms
    unequal = groups(batch, "cal", [.5, .5, 1., 2.])
    with pytest.raises(ValueError, match="Pair calibration weights must be uniform"):
        calibrate_actions(batch, unequal, TARGET, weighting="pair")


def test_producer_replicates_must_preserve_each_primary_denominator(producer_replicate_comparison):
    _, options = producer_replicate_comparison
    estimate = ranks("est", [.15, .25, .35, .45])
    scores = panel(
        estimate, options["calibration"], inclusion_probability=[1.] * 4,
        judgment=["insufficient", "leaf", "leaf", "leaf"], leaves=[[], [LEAF], [LEAF], [LEAF]],
    )
    # The second draw retains the only stratum but gives weight only to the
    # insufficient case, which contributes no acceptable-leaf denominator.
    design = options["estimate_groups"].with_columns(
        pl.Series("replicate_weights", [[1., 1., 1.], [1., 0., 1.], [1., 0., 1.], [1., 0., 1.]]),
    )
    rule = freeze_comparison(scores, **(options | {"estimate_groups": design}))
    assert rule.status == "pending" and rule.comparator is None
    assert "undefined_primary_replicate_denominator" in rule.pending_reasons
    assert rule.receipt["primary_zero_weight_replicates"] == 1
    assert rule.receipt["interval"]["bootstrap_draws"] == 3
    assert rule.receipt["arms"]["bm25"]["end_to_end_display_hit"] == 1.


@pytest.mark.parametrize(
    "strata,expected_defined",
    [
        (None, 9348),
        (["low", "low", "high", "high"], 10000),
        (["a", "b", "a", "b"], None),
        ("shared-clusters", 10000),
    ],
)
def test_primary_support_matches_seeded_scorecard_draws(strata, expected_defined):
    target = replace(TARGET, referrals_per_100=50.0)
    cal = ranks("cal", [0.1, 0.2, 0.3, 0.4])
    fitted = calibrate_actions(cal, groups(cal, "cal"), target, weighting="pair")
    est = ranks("est", [0.1, 0.2, 0.3, 0.4])
    scores = panel(
        est,
        fitted,
        target=target,
        judgment=["insufficient", "insufficient", "leaf", "leaf"],
        leaves=[[], [], [LEAF], [LEAF]],
    )
    grouping = groups(est, "est")
    if strata == "shared-clusters":
        grouping = grouping.with_columns(pl.Series("cluster_id", ["g1", "g2", "g1", "g2"]))
    elif strata:
        grouping = grouping.with_columns(pl.Series("design_stratum", strata))
    grouping = grouping.reverse()
    scores = replace(scores, case_metrics=scores.case_metrics.reverse())
    options = {
        "operating_point": target,
        "supported_precision": True,
        "precision_basis_digest": "f" * 64,
        "calibration": fitted,
        "estimate_groups": grouping,
        "primary_weighting": "pair",
        "reference_digest": REFERENCE,
    }
    cells = paired_intervals(scores, comparator="bm25", cluster_by_case=grouping, seed=73)
    primary = cells.filter(
        (pl.col("metric") == "end_to_end_display_hit")
        & (pl.col("weighting") == "pair")
        & (pl.col("group") == "all")
    )
    (defined,) = primary["defined_replicates"].unique().to_list()
    if expected_defined is not None:
        assert defined == expected_defined
    if defined < 10000:
        assert freeze_comparison(scores, **options).status == "pending"
    rule = freeze_comparison(scores, **options, bootstrap_seed=73)
    assert rule.receipt["interval"]["seed"] == 73
    assert rule.receipt["primary_zero_weight_replicates"] == 10000 - defined
    if defined < 10000:
        assert rule.comparator is None and "undefined_primary_replicate_denominator" in rule.pending_reasons
    else:
        assert rule.status == "frozen" and rule.comparator == "bm25"


@pytest.mark.parametrize("arm,observed", [("", []), ("unexpected", ["bm25"]), ("bm25", ARMS)])
def test_explicit_calibration_arm_requires_matching_single_arm_batch(arm, observed):
    batch = ranks("cal", [.5] if observed else [None])
    batch = RankBatch(batch.rankings.filter(pl.col("arm").is_in(observed)), batch.query_status, {})
    with pytest.raises(ValueError, match="arm"):
        calibrate_actions(batch, groups(batch, "cal"), TARGET, arm=arm)
