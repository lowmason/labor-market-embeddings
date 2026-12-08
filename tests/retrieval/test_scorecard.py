"""Arithmetic and dependence contracts on authored benchmark cases."""

from dataclasses import replace

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import RankBatch
from labor_market_embeddings.retrieval.scorecard import paired_intervals, score_panel


ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")
A, B, C = "311111", "321111", "441111"
MANIFEST = CandidateManifest(
    pl.DataFrame({
        "code": ["31-33", "44-45", "311", "321", A, B, C],
        "parent_code": [None, None, "31-33", "31-33", "311", "321", "44-45"],
        "level": [2, 2, 3, 3, 6, 6, 6],
    }),
    pl.DataFrame(), pl.DataFrame(), "fixture",
)


def inputs(judgments, orders=None, choices=None, **extra):
    count = len(judgments)
    keys = [f"q{i}" for i in range(count)]
    cases = pl.DataFrame({
        "case_id": keys, "judgment": [j[0] for j in judgments],
        "leaves": [j[1] for j in judgments], "ancestor": [j[2] for j in judgments],
        "phrase_id": keys, **extra,
    }, schema_overrides={"leaves": pl.List(pl.String), "ancestor": pl.String})
    orders = orders or [[A, B, C]] * count
    choices = choices or ["display"] * count
    rankings, actions = [], []
    for i, key in enumerate(keys):
        for arm in ARMS:
            ordering = orders[i].get(arm, [A, B, C]) if isinstance(orders[i], dict) else orders[i]
            for rank, code in enumerate(ordering, 1):
                rankings.append((key, arm, code, rank, 4.0 - rank))
            choice = choices[i].get(arm, "display") if isinstance(choices[i], dict) else choices[i]
            action, broader = choice if isinstance(choice, tuple) else (choice, None)
            actions.append((key, arm, action, broader))
    batch = RankBatch(pl.DataFrame(rankings, orient="row", schema={
        "case_id": pl.String, "arm": pl.String, "code": pl.String, "rank": pl.Int64, "score": pl.Float64,
    }), pl.DataFrame({"case_id": keys, "status": ["ranked" if order else "unscorable" for order in orders]}), {})
    return batch, cases, pl.DataFrame(actions, orient="row", schema=dict.fromkeys(
        ["case_id", "arm", "action", "broader_code"], pl.String,
    ))


def score(frames, track="adjudicated"):
    batch, cases, actions = frames
    return score_panel(batch, cases, MANIFEST, track=track, input_depth=3, display_depth=1, actions=actions)


def cell(table, metric, arm="bm25", group="all", weighting="pair"):
    return table.filter(
        (pl.col("metric") == metric) & (pl.col("arm") == arm)
        & (pl.col("group") == group) & (pl.col("weighting") == weighting)
    ).row(0, named=True)


def test_best_acceptable_ranks_action_errors_and_all_case_resolution():
    panel = score(inputs([("leaf", [B, C], None), ("ancestor", [], "31-33"), ("insufficient", [], None)],
                         choices=["display", "display", "refer"]))
    metrics = panel.aggregates
    for metric, num, den in [
        ("input_hit", 1, 1), ("display_hit", 0, 1), ("mrr", .5, 1),
        ("end_to_end_display_hit", 0, 1), ("accepted_error", 2, 2), ("referrals_per_100", 1, 3),
        ("action_display", 2, 3), ("action_refer", 1, 3), ("action_clarify", 0, 3),
        ("judgment_leaf", 1, 3), ("judgment_ancestor", 1, 3), ("judgment_insufficient", 1, 3),
    ]:
        row = cell(metrics, metric)
        assert (row["numerator"], row["denominator"], row["eligible_count"]) == (num, den, den)
    assert cell(metrics, "referrals_per_100")["estimate"] == pytest.approx(100 / 3)
    assert cell(metrics, "action_refer", group="judgment=insufficient")["estimate"] == 1
    assert panel.case_metrics.select("case_id", "arm").unique().height == 12


def test_hierarchy_uses_published_paths_and_exact_broader_code():
    metrics = score(inputs(
        [("leaf", [B, C], None), ("leaf", [C], None), ("ancestor", [], "31-33"), ("ancestor", [], "311")],
        choices=["display", "display", ("broader", "31-33"), ("broader", "31-33")],
    )).aggregates
    assert cell(metrics, "lca_level", group="judgment=leaf")["estimate"] == 1
    assert cell(metrics, "broader_agreement")["estimate"] == .5
    assert cell(metrics, "action_broader")["numerator"] == 2


def test_blank_and_referred_leaf_stay_in_coverage_with_null_accepted_error():
    metrics = score(inputs([("leaf", [A], None)] * 2, orders=[[A, B, C], []],
                           choices=["refer", "clarify"])).aggregates
    assert cell(metrics, "display_hit")["estimate"] == .5
    assert cell(metrics, "end_to_end_display_hit")["estimate"] == 0
    assert cell(metrics, "accepted_error")["estimate"] is None
    assert cell(metrics, "missing_rank")["numerator"] == 1
    assert cell(metrics, "lca_level")["denominator"] == 1


def test_filed_metrics_and_weighted_denominators_include_only_authorized_strata():
    judgments = [("filed", [A], None)] * 5
    panel = score(inputs(
        judgments, orders=[[A, B, C], [A, B, C], [A, B, C], [C, B, A], [C, B, A]],
        phrase_id=["repeat", "repeat", "repeat", "other", "other"], record_weight=[1, 2, 3, 4, 5],
        inclusion_probability=[1., 1., 1., .5, .5], exact_copy=[True] * 3 + [False] * 2,
        employer_id=["private"] * 5,
    ), "filed")
    for weighting, numerator, denominator in [("pair", 3, 5), ("phrase", 1, 2),
                                              ("record", 6, 15), ("population", 3, 7)]:
        row = cell(panel.aggregates, "hit_at_1", weighting=weighting)
        assert (row["numerator"], row["denominator"]) == pytest.approx((numerator, denominator))
    for metric in ("hit_at_5", "hit_at_10", "input_hit"):
        assert cell(panel.aggregates, metric)["estimate"] == 1
    assert cell(panel.aggregates, "mrr")["estimate"] == pytest.approx((3 + 2 / 3) / 5)
    assert cell(panel.aggregates, "hit_at_1", group="exact_copy=true")["estimate"] == 1
    assert all("private" not in group for group in panel.aggregates["group"])


@pytest.mark.parametrize("corrupt", ["missing_arm", "duplicate_case", "foreign_leaf", "rank_gap", "track",
                                     "bad_weight", "bad_probability", "bad_status", "duplicate_action"])
def test_incomparable_panel_rejected(corrupt):
    batch, cases, actions = inputs([("leaf", [A], None)])
    if corrupt == "missing_arm":
        actions = actions.filter(pl.col("arm") != "fusion")
    elif corrupt == "duplicate_case":
        cases = pl.concat([cases, cases])
    elif corrupt == "foreign_leaf":
        batch = replace(batch, rankings=batch.rankings.with_columns(pl.col("code").replace({C: "999999"})))
    elif corrupt == "rank_gap":
        batch = replace(batch, rankings=batch.rankings.with_columns((pl.col("rank") + 1).alias("rank")))
    elif corrupt == "track":
        cases = cases.with_columns(pl.lit("filed").alias("judgment"))
    elif corrupt == "bad_weight":
        cases = cases.with_columns(pl.lit(float("inf")).alias("record_weight"))
    elif corrupt == "bad_probability":
        cases = cases.with_columns(pl.lit(1.1).alias("inclusion_probability"))
    elif corrupt == "bad_status":
        batch = replace(batch, query_status=batch.query_status.with_columns(pl.lit("unscorable").alias("status")))
    else:
        actions = pl.concat([actions, actions.head(1)])
    with pytest.raises(ValueError):
        score((batch, cases, actions))


def paired_fixture():
    return score(inputs([("leaf", [A], None)] * 4, orders=[
        {"fusion": [C, B, A]}, {"fusion": [C, B, A]}, [A, B, C], [A, B, C],
    ], inclusion_probability=[1., 1., .5, .5]))


def intervals(panel, grouping, replicates=400):
    return paired_intervals(panel, comparator="bm25", cluster_by_case=grouping, replicates=replicates, seed=4)


def test_groups_resampled_together_and_paired_by_case_with_matching_weights():
    panel = paired_fixture()
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "a", "b", "c"]})
    rows = intervals(panel, groups)
    row = cell(rows, "end_to_end_display_hit", "fusion")
    assert row["paired_count"] == 4 and row["cluster_count"] == 3
    assert row["effective_clusters"] == pytest.approx(16 / 6)
    assert row["estimate"] == -.5
    # Under 3 cluster draws the upper endpoint is 0 and the lower endpoint is -1.
    assert (row["lower"], row["upper"]) == (-1, 0)
    assert cell(rows, "mrr", "fusion", weighting="population")["effective_clusters"] == 3
    assert rows.equals(intervals(panel, groups.reverse()))
    assert cell(rows, "mrr", "char_trigram")["lower"] == cell(rows, "mrr", "char_trigram")["upper"] == 0


@pytest.mark.parametrize("method, clusters, strata, reason", [
    ("cluster", [None, "a", "b", "c"], None, "incomplete_linkage"),
    ("cluster", ["a"] * 4, None, "insufficient_clusters"),
    ("stratified_cluster", ["a", "a", "b", "c"], ["x", "y", "x", "y"], "cluster_crosses_strata"),
    ("stratified_cluster", ["a", "a", "b", "c"], ["x", "x", "y", "y"], "insufficient_clusters"),
    ("brr", ["a", "b", "c", "d"], None, "unsupported_design"),
])
def test_intervals_keep_point_estimates_when_design_cannot_support_bounds(method, clusters, strata, reason):
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": clusters,
                           "design_method": [method] * 4})
    if strata:
        groups = groups.with_columns(pl.Series("design_stratum", strata))
    row = cell(intervals(paired_fixture(), groups), "end_to_end_display_hit", "fusion")
    assert (row["estimate"], row["lower"], row["upper"], row["reason"]) == (-.5, None, None, reason)
    assert row["unlinked_count"] == clusters.count(None)


def test_stratified_draws_and_producer_bootstrap_weights():
    panel = paired_fixture()
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "b", "c", "d"],
                           "design_stratum": ["x", "x", "y", "y"]})
    row = cell(intervals(panel, groups), "end_to_end_display_hit", "fusion")
    assert (row["lower"], row["upper"]) == (-.5, -.5)
    groups = groups.with_columns(pl.lit("bootstrap_replicate_weights").alias("design_method"),
                                 pl.Series("replicate_weights", [[2., 0.], [0., 1.], [2., 0.], [0., 4.]]))
    row = cell(intervals(panel, groups, 2), "end_to_end_display_hit", "fusion", weighting="population")
    assert row["estimate"] == pytest.approx(-1 / 3)
    assert (row["lower"], row["upper"]) == pytest.approx(np.quantile([-.5, -.2], [.025, .975]))
    assert cell(intervals(panel, groups, 2), "end_to_end_display_hit", "fusion")["reason"] == "unsupported_weighting"


def test_paired_accepted_error_retains_different_arm_denominators():
    panel = score(inputs([("leaf", [A], None)] * 4,
                         orders=[[C, B, A], [A, B, C], [C, B, A], [A, B, C]],
                         choices=[{"fusion": "refer"}, {"bm25": "refer"}, "display", "display"]))
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["u", "u", "v", "v"]})
    row = cell(intervals(panel, groups), "accepted_error", "fusion")
    assert (row["paired_count"], row["arm_denominator"], row["comparator_denominator"]) == (4, 3, 3)
    assert row["estimate"] == pytest.approx(-1 / 3)
    assert (row["lower"], row["upper"]) == (-1, 0)


def test_all_blank_queries_and_unknown_phrase_keep_pair_and_record_outcomes():
    panel = score(inputs([("leaf", [A], None), ("insufficient", [], None)], orders=[[], []],
                         choices=["refer", "refer"], phrase_id=[None, "known"], record_weight=[3., 2.]))
    assert cell(panel.aggregates, "end_to_end_display_hit", weighting="record")["denominator"] == 3
    assert cell(panel.aggregates, "referrals_per_100")["estimate"] == 100
    assert cell(panel.aggregates, "lca_level")["estimate"] is None
    assert panel.aggregates.filter((pl.col("group") == "all") & (pl.col("weighting") == "phrase")).is_empty()


def test_shared_employer_with_opposing_differences_stays_together_in_every_draw():
    # Each paired cluster contains exactly one fusion win and one loss.
    panel = score(inputs([("leaf", [A], None)] * 4, orders=[
        {"bm25": [B, C, A]}, {"fusion": [B, C, A]}, {"bm25": [B, C, A]}, {"fusion": [B, C, A]},
    ]))
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "a", "b", "b"]})
    row = cell(intervals(panel, groups), "end_to_end_display_hit", "fusion")
    assert (row["estimate"], row["lower"], row["upper"]) == (0, 0, 0)


def test_undefined_replicate_denominator_keeps_observed_conditional_ratio():
    panel = score(inputs([("leaf", [A], None)] * 4, choices=["display", "refer", "refer", "refer"]))
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "b", "c", "d"]})
    row = cell(intervals(panel, groups), "accepted_error", "fusion")
    assert row["estimate"] == 0 and row["lower"] is None and row["upper"] is None
    assert row["defined_replicates"] < 400


@pytest.mark.parametrize("declare, weights, reason", [
    (False, [[1., 0.], [1., 0.], [0., 2.], [0., 2.]], "replicate_design_unspecified"),
    (True, [[1., 0.], [0., 1.], [0., 2.], [0., 2.]], "replicates_split_clusters"),
    (True, [[1., 0.], [1., 0.], [0., -2.], [0., 2.]], "invalid_replicate_weights"),
])
def test_replicate_receipt_never_falls_back_to_an_unapproved_design(declare, weights, reason):
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "a", "b", "b"],
                           "replicate_weights": weights})
    if declare:
        groups = groups.with_columns(pl.lit("bootstrap_replicate_weights").alias("design_method"))
    row = cell(intervals(paired_fixture(), groups, 2), "mrr", "fusion", weighting="population")
    assert (row["reason"], row["lower"], row["upper"]) == (reason, None, None)


def test_suppressed_population_interval_without_sampling_design_preserves_estimate():
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "a", "b", "c"]})
    row = cell(intervals(paired_fixture(), groups), "end_to_end_display_hit", "fusion", weighting="population")
    assert row["estimate"] == pytest.approx(-1 / 3)
    assert row["reason"] == "population_sampling_design_unspecified" and row["lower"] is None
    explicit = groups.with_columns(pl.lit("cluster").alias("design_method"))
    assert cell(intervals(paired_fixture(), explicit), "mrr", "fusion", weighting="population")["reason"] is None


@pytest.mark.parametrize("judgment, leaves, ancestor", [
    ("leaf", [], None), ("leaf", ["999999"], None), ("leaf", [A], "311"),
    ("ancestor", [], A), ("insufficient", [A], None),
])
def test_judgments_require_their_supported_official_target_type(judgment, leaves, ancestor):
    with pytest.raises(ValueError):
        score(inputs([(judgment, leaves, ancestor)]))


def test_rank_permutation_and_status_coverage_are_both_required():
    batch, cases, actions = inputs([("leaf", [A], None)])
    missing_case = replace(batch, query_status=batch.query_status.head(0))
    duplicate_leaf = replace(batch, rankings=batch.rankings.with_columns(pl.lit(A).alias("code")))
    missing_arm = replace(batch, rankings=batch.rankings.filter(pl.col("arm") != "fusion"))
    for invalid in (missing_case, duplicate_leaf, missing_arm):
        with pytest.raises(ValueError):
            score((invalid, cases, actions))


def test_workload_depths_and_interval_seed_travel_with_the_result():
    panel = paired_fixture()
    for table in (panel.case_metrics, panel.aggregates):
        assert table.select("input_depth", "display_depth").unique().rows() == [(3, 1)]
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "a", "b", "c"]})
    result = intervals(panel, groups)
    assert result.select("input_depth", "display_depth", "seed", "replicates").unique().rows() == [(3, 1, 4, 400)]


def test_exact_match_uses_leaf_level_above_shared_sector_and_subsector():
    panel = score(inputs([("leaf", [B, A], None)]))
    assert cell(panel.aggregates, "lca_level")["estimate"] == 6


def test_each_bootstrap_ratio_uses_its_own_reselected_accepted_cases():
    # Within cluster u, fusion accepts one wrong case and bm25 accepts two with one wrong.
    # Within cluster v, both arms make zero errors. Their combined observed risks tie.
    panel = score(inputs([("leaf", [A], None)] * 4, orders=[[C, B, A], [A, B, C], [A, B, C], [A, B, C]],
                         choices=["display", {"fusion": "refer"}, "display", {"bm25": "refer"}]))
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["u", "u", "v", "v"]})
    row = cell(intervals(panel, groups), "accepted_error", "fusion")
    assert (row["estimate"], row["lower"], row["upper"]) == (0, 0, .5)


def test_insufficient_leaf_display_is_an_error_and_all_three_alternatives_are_workload():
    panel = score(inputs([("insufficient", [], None), ("ancestor", [], "311"), ("leaf", [A], None),
                          ("insufficient", [], None)],
                         choices=["display", ("broader", "311"), "clarify", "refer"]))
    errors = cell(panel.aggregates, "accepted_error")
    assert (errors["numerator"], errors["denominator"]) == (1, 1)
    assert cell(panel.aggregates, "referrals_per_100")["estimate"] == 75
    for action in ("display", "broader", "clarify", "refer"):
        assert cell(panel.aggregates, f"action_{action}")["numerator"] == 1


def test_zero_coded_sampling_stratum_is_preserved():
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "b", "c", "d"],
                           "design_stratum": [0, 0, 1, 1]})
    row = cell(intervals(paired_fixture(), groups), "end_to_end_display_hit", "fusion")
    assert (row["reason"], row["lower"], row["upper"]) == (None, -.5, -.5)


def test_stratum_labels_normalize_before_grouping_and_never_export_unknown_literals():
    panel = score(inputs([("leaf", [A], None)] * 5,
                         employer_exposure=["seen", None, "unknown", "EMPLOYER-UNAPPROVED", " SEEN "],
                         exact_copy=[True, False, None, None, True],
                         copy_stratum=["exact_copy", "near_copy", "other", "unapproved text", None]))
    metrics = panel.aggregates
    for name, count in [("employer_exposure=unknown", 3), ("employer_exposure=seen", 2),
                        ("exact_copy=unknown", 2), ("copy_stratum=unknown", 2)]:
        assert cell(metrics, "mrr", group=name)["eligible_count"] == count
    assert metrics.select("arm", "group", "weighting", "metric").is_duplicated().sum() == 0
    assert not any("unapproved" in group.casefold() for group in metrics["group"])
    groups = pl.DataFrame({"case_id": [f"q{i}" for i in range(5)], "cluster_id": [f"g{i}" for i in range(5)]})
    bounds = intervals(panel, groups)
    assert cell(bounds, "mrr", "fusion", group="employer_exposure=unknown")["paired_count"] == 3


def test_incomplete_optional_weight_sources_preserve_supported_groups_and_report_coverage():
    panel = score(inputs([("leaf", [A], None)] * 3, exact_copy=[True, True, False],
                         record_weight=[2., 4., None], inclusion_probability=[1., .5, None]))
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2"], "cluster_id": ["a", "b", "c"],
                           "design_method": ["cluster"] * 3})
    for table in [panel.aggregates, intervals(panel, groups)]:
        all_rows = table.filter(pl.col("group") == "all")
        assert set(all_rows["weighting"]) == {"pair", "phrase"}
        row = cell(table, "mrr", "fusion")
        for prefix in ("record", "population"):
            assert (row[f"{prefix}_weight_status"], row[f"{prefix}_weight_count"]) == ("incomplete", 2)
        subgroup = cell(table, "mrr", "fusion", group="exact_copy=true", weighting="population")
        assert subgroup["population_weight_status"] == "supported" and subgroup["population_weight_count"] == 2
    assert cell(panel.aggregates, "mrr", group="exact_copy=true", weighting="record")["denominator"] == 6
    assert cell(panel.aggregates, "mrr", group="exact_copy=true", weighting="population")["denominator"] == 3


def test_producer_replicates_must_represent_every_declared_sampling_stratum():
    groups = pl.DataFrame({"case_id": ["q0", "q1", "q2", "q3"], "cluster_id": ["a", "b", "c", "d"],
                           "design_stratum": ["x", "x", "y", "y"], "design_method": ["bootstrap_replicate_weights"] * 4,
                           "replicate_weights": [[2., 0.], [2., 0.], [0., 4.], [0., 4.]]})
    row = cell(intervals(paired_fixture(), groups, 2), "end_to_end_display_hit", "fusion", weighting="population")
    assert row["estimate"] == pytest.approx(-1 / 3)
    assert (row["lower"], row["upper"], row["reason"]) == (None, None, "replicate_omits_stratum")
