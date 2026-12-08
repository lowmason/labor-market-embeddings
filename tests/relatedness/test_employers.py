"""Custodian arithmetic on authored employer histories."""

from dataclasses import replace
from itertools import permutations

import polars as pl

from labor_market_embeddings.relatedness.employers import (
    NullBudget,
    NullEstimate,
    estimate_expected,
    paired_cluster_intervals,
    rebuild_counts,
    successor_gains,
    support_sensitivities,
)
from labor_market_embeddings.relatedness.panel import PanelScope

A, B, C, D = "311111", "311119", "311211", "311212"
CODES = (A, B, C, D)
SMALL = NullBudget(chains=2, burn=2, states=8, spacing=1)


def fixture(histories):
    rows = pl.DataFrame(histories, schema=["cluster_id", "year", "code"], orient="row")
    keys = frozenset(permutations(CODES, 2))
    scope = PanelScope(
        "fixture",
        "distinct_ein",
        "authored",
        rows["cluster_id"].n_unique(),
        (2023, 2025),
        CODES,
        frozenset(CODES),
        keys,
        "a" * 64,
        "b" * 64,
    )
    return rows, scope


def portfolio():
    rows, scope = fixture(
        [
            (str(i), 2023, b)
            for i, pair in enumerate([(A, B), (C, D), (A, B), (C, D)])
            for b in pair
        ]
    )
    orders = pl.DataFrame(
        [
            (a, b, arm, 1)
            for a, b in sorted(scope.eligible_support_keys)
            for arm in ("x", "y")
        ],
        schema=["anchor", "partner", "arm", "tie_group"],
        orient="row",
    )
    return rows, scope, orders


def test_same_year_distinct_ein():
    rows, scope = fixture(
        [
            ("x", 2023, A),
            ("x", 2023, B),
            ("x", 2024, A),
            ("x", 2024, B),
            ("y", 2023, A),
            ("y", 2024, C),
        ]
    )
    for weights, target in [(None, 1), ({"x": 2}, 2)]:
        panel = rebuild_counts(rows, scope, multiplicity=weights)
        counts = {(a, b): j for a, b, j, _ in panel.pairs.iter_rows()}
        assert counts[A, B] == counts[B, A] == target and counts[A, C] == 0
        assert panel.marginals.filter(pl.col("code") == A)["m"].item() == target
        assert panel.scope.n_total == 2


def test_null_preserves_degree_and_year_mask_marginals():
    from collections import Counter

    import numpy as np

    from labor_market_embeddings.relatedness.employers import _mask_edges, _switch_sweep

    rows, scope, _ = portfolio()
    rows = pl.concat(
        [rows, rows.head(3).with_columns(pl.lit(2024, dtype=pl.Int64).alias("year"))]
    )
    edges = _mask_edges(rows, scope)

    def invariants():
        return (
            Counter((mask, e) for mask, group in edges.items() for e, _ in group),
            Counter((mask, c) for mask, group in edges.items() for _, c in group),
        )

    initial = invariants()
    rng = np.random.default_rng(22)
    accepted = 0
    for _ in range(10):
        accepted += _switch_sweep(edges, rng, 1)[0]
        assert initial == invariants()
        pairs = [edge for group in edges.values() for edge in group]
        assert len(pairs) == len(set(pairs))
    assert accepted
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    assert estimate.cells.height == len(scope.eligible_support_keys)
    assert estimate.receipt["primary"]["retained_states"] == 16


def test_gain_edges():
    rows, scope = fixture(
        [(str(i), 2023, b) for i in range(4) for b in (A, B)] + [("0", 2023, C)]
    )
    panel = rebuild_counts(rows, scope)
    cells = panel.pairs.select("anchor", "partner").with_columns(
        pl.when(pl.col("partner") == A).then(0.0).otherwise(2.0).alias("expected"),
        pl.lit("stable").alias("null_status"),
    )
    gains = successor_gains(
        panel, NullEstimate(cells, {}, panel.digest), min_j=1, shrink=2
    )
    values = {(a, b): (g, s) for a, b, g, s in gains.iter_rows()}
    assert values[A, B] == (0.5, "resolved")
    assert values[A, C] == (0.0, "resolved")
    assert values[B, A] == (None, "unavailable")


def test_cluster_replay_and_invalid_draws():
    rows, scope, orders = portfolio()
    rule = {"budget": SMALL, "draws": 24, "min_j": 1, "shrink": 2}
    result = paired_cluster_intervals(rows, scope, orders, rule=rule, seed=6012022)
    assert result == paired_cluster_intervals(
        rows.reverse(), scope, orders, rule=rule, seed=6012022
    )
    assert result["invalid_draws"] > 0 and result["usable_draws"] > 0
    assert result["invalid_draws"] + result["usable_draws"] == 24
    assert result["contrasts"][0]["lower"] == result["contrasts"][0]["upper"] == 0


def test_singleton_and_high_breadth_sensitivity():
    rows, scope, orders = portfolio()
    result = support_sensitivities(
        rows,
        scope,
        orders,
        rule={"budget": SMALL, "min_j": 1, "shrink": 2},
        seed=6012022,
        breadth_cut=1,
    )
    assert result["high_breadth"]["removed_clusters"] == 4
    assert result["singleton"]["min_j"] == 2
    assert all(
        len(result[key]["matched"]) == 2 for key in ("high_breadth", "singleton")
    )


def test_switch_preserves_same_year_multi_industry_marginal():
    import numpy as np

    from labor_market_embeddings.relatedness.employers import _mask_edges, _switch_sweep

    rows, scope = fixture([("alone", 2023, A), ("multi", 2023, B), ("multi", 2023, C)])
    edges = _mask_edges(rows, scope)
    assert _switch_sweep(edges, np.random.default_rng(22), 20)[0] == 0
    assert edges[1] == [("alone", A), ("multi", B), ("multi", C)]


def test_reduced_sample_precision_and_mirror_certification():
    rows, scope, orders = portfolio()
    scope = replace(
        scope,
        anchor_keys=frozenset([A]),
        eligible_support_keys=frozenset([(A, B), (A, C)]),
    )
    assert rebuild_counts(rows, scope).scope.hidden_mirror_keys == {(B, A), (C, A)}
    rule = {
        "budget": replace(SMALL, stage=4),
        "draws": 4,
        "min_j": 1,
        "shrink": 2,
        "sample_fraction": 0.75,
    }
    result = paired_cluster_intervals(rows, scope, orders, rule=rule, seed=6012022)
    assert result["clusters_per_draw"] == 3
    assert len(result["draw_effective_support"]) == 4


def test_immobile_null_has_exact_expectation():
    rows, scope = fixture(
        [("x", 2023, A), ("x", 2023, B), ("y", 2023, A), ("y", 2023, B)]
    )
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    assert estimate.receipt["structurally_fixed"]
    assert (
        estimate.cells.filter((pl.col("anchor") == A) & (pl.col("partner") == B))[
            "expected"
        ].item()
        == 2
    )


def test_nearest_rank_cut_and_tied_cutoff():
    from labor_market_embeddings.relatedness.employers import selection_breadth_cut

    rows, scope = fixture([(str(i), 2023, A) for i in range(100)] + [("0", 2023, B)])
    assert selection_breadth_cut(rows, scope) == 1
    rows, scope, orders = portfolio()
    result = support_sensitivities(
        rows,
        scope,
        orders,
        rule={"budget": SMALL, "min_j": 1, "shrink": 2},
        seed=6012022,
        breadth_cut=selection_breadth_cut(rows, scope),
    )
    assert (
        result["high_breadth"]["removed_pair_mass"]
        == result["high_breadth"]["removed_clusters"]
        == 0
    )


def test_sensitivity_reports_common_peers_and_lost_singletons():
    rows, scope, orders = portfolio()
    extra = pl.DataFrame(
        [("extra", 2023, A), ("extra", 2023, C)], schema=rows.schema, orient="row"
    )
    result = support_sensitivities(
        pl.concat([rows, extra]),
        replace(scope, n_total=5),
        orders,
        rule={"budget": SMALL, "min_j": 1, "shrink": 2},
        seed=6012022,
        breadth_cut=2,
    )
    assert result["singleton"]["removed_pair_mass"] == 1
    assert result["singleton"]["matched_peer_cells"] <= len(scope.eligible_support_keys)


def test_high_breadth_tied_cut_keeps_frozen_pair_mass():
    rows, scope, orders = portfolio()
    extra = pl.DataFrame(
        [("extra", 2023, A), ("extra", 2023, C)], schema=rows.schema, orient="row"
    )
    result = support_sensitivities(
        pl.concat([rows, extra]),
        replace(scope, n_total=5),
        orders,
        rule={"budget": SMALL, "min_j": 2, "shrink": 2},
        seed=6012022,
        breadth_cut=2,
    )
    assert result["high_breadth"]["removed_clusters"] == 0
    assert result["high_breadth"]["removed_pair_mass"] == 0
    assert result["singleton"]["removed_pair_mass"] == 1


def test_reject_expected_counts_from_other_population_or_counts():
    import pytest

    rows, scope, _ = portfolio()
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    different_counts = rows.with_columns(
        pl.when((pl.col("cluster_id") == "0") & (pl.col("code") == A))
        .then(pl.lit(C))
        .otherwise(pl.col("code"))
        .alias("code")
    )
    for panel in (
        rebuild_counts(rows, replace(scope, population="other population")),
        rebuild_counts(different_counts, scope),
    ):
        with pytest.raises(ValueError, match="panel digest"):
            successor_gains(panel, estimate, min_j=1, shrink=2)


def test_null_binding_distinguishes_histories_with_identical_observed_counts():
    import pytest

    rows, scope = fixture(
        [("x", 2023, A), ("x", 2023, B), ("y", 2023, C), ("y", 2023, D)]
    )
    other = rows.with_columns(
        (pl.col("year") + (pl.col("cluster_id") == "y")).alias("year")
    )
    panel = rebuild_counts(rows, scope)
    changed = rebuild_counts(other, scope)
    assert panel.pairs.equals(changed.pairs)
    assert panel.marginals.equals(changed.marginals)
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    with pytest.raises(ValueError, match="panel digest"):
        successor_gains(changed, estimate, min_j=1, shrink=2)
    assert estimate.receipt["panel_digest"] == panel.digest
    renamed = rows.reverse().with_columns(
        pl.col("cluster_id").replace({"x": "z", "y": "a"})
    )
    assert rebuild_counts(renamed, scope).digest == panel.digest


def test_null_binding_weights_match_expanded_histories():
    rows, scope = fixture([("x", 2023, A), ("y", 2024, A)])
    early = rebuild_counts(rows, scope, multiplicity={"x": 2})
    late = rebuild_counts(rows, scope, multiplicity={"y": 2})
    assert early.digest != late.digest
    expanded = rows.with_columns(pl.lit(2023, dtype=pl.Int64).alias("year"))
    assert rebuild_counts(expanded, scope).digest == early.digest


def test_doubled_budget_proposal_counts_include_burn_and_spacing():
    rows, scope, _ = portfolio()
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    edges = rows.height
    primary = edges * (SMALL.burn + SMALL.states * SMALL.spacing)
    for name, attempts in (("primary", primary), ("doubled", 2 * primary)):
        assert [c["proposals"] for c in estimate.receipt[name]["chains"]] == [
            attempts
        ] * SMALL.chains


def test_individually_unstable_cell_is_unavailable_at_global_stability_floor(
    monkeypatch,
):
    from itertools import combinations

    import pytest

    from labor_market_embeddings.relatedness import employers

    codes = (*CODES, "311213", "311221", "311224")
    pairs = list(combinations(codes, 2))[:20]
    rows, scope = fixture(
        [(str(i), 2023, c) for i, pair in enumerate(pairs) for c in pair]
    )
    scope = replace(
        scope,
        leaf_codes=codes,
        anchor_keys=frozenset(codes),
        eligible_support_keys=frozenset(pairs),
    )

    def chain_means(initial, budget, seed, scale):
        means = dict.fromkeys(pairs, 1.0)
        if scale == 2:
            means[pairs[0]] = 2.0
        return means, {"chains": [{"accepted": 10, "proposals": 100}]}

    monkeypatch.setattr(employers, "_run_chains", chain_means)
    estimate = estimate_expected(rows, scope, seed=6012022, budget=SMALL)
    assert estimate.receipt["stable_positive_fraction"] == pytest.approx(0.95)
    cells = {(a, b): (e, s) for a, b, e, s in estimate.cells.iter_rows()}
    assert cells[pairs[0]] == (None, "unavailable")
    assert all(cells[pair] == (1.0, "stable") for pair in pairs[1:])


def test_paired_draw_quantiles_coverage_and_unequal_cluster_weights(monkeypatch):
    import pytest

    from labor_market_embeddings.relatedness import employers
    from labor_market_embeddings.relatedness.scoring import Scorecard

    # Condition on known judge scores to test inference independently of null Monte Carlo.
    rows, scope = fixture(
        [("wide", 2023, c) for c in CODES] + [("narrow", 2023, c) for c in (A, B)]
    )
    _, _, orders = portfolio()
    positive_pairs = {(A, B), (A, C), (B, D)}
    gains = pl.DataFrame(
        [
            (a, b, float(tuple(sorted((a, b))) in positive_pairs), "resolved")
            for a, b in sorted(scope.eligible_support_keys)
        ],
        schema=["anchor", "partner", "gain", "gain_state"],
        orient="row",
    )

    def scored_draw(rows, scope, orders, rule, seed, budget, **kwargs):
        draw = budget.draw
        # Draw 21 has one remaining positive anchor out of four and must be excluded.
        retained = 1 if draw == 21 else len(CODES)
        per_anchor = pl.DataFrame(
            {"anchor": CODES, "idcg": [1.0] * retained + [0.0] * (4 - retained)}
        )
        means = pl.DataFrame({"arm": ["x", "y"], "ndcg": [draw / 25.0, 0.0]})
        return (
            None,
            gains,
            Scorecard(per_anchor, means, {"positive_ideal_anchors": retained}),
        )

    monkeypatch.setattr(employers, "_score", scored_draw)
    result = paired_cluster_intervals(
        rows, scope, orders, rule={"draws": 21, "budget": SMALL}, seed=6012022
    )
    # The two EINs contribute 3 and 1 distinct positive pairs.
    assert result["effective_supporting_clusters"] == pytest.approx(16 / 10)
    assert result["usable_draws"] == 20
    assert result["invalid_draws"] == 1
    interval = result["contrasts"][0]
    # Linear interpolation on the 20 evenly spaced paired differences 1/25,...,20/25.
    assert interval["lower"] == pytest.approx((1 + 19 * 0.025) / 25)
    assert interval["upper"] == pytest.approx((1 + 19 * 0.975) / 25)


def test_precision_draws_freeze_confirmation_mobile_null(monkeypatch):
    from labor_market_embeddings.relatedness import employers

    rows, scope, orders = portfolio()
    orders = orders.with_columns(
        pl.when(pl.col("arm") == "x")
        .then(pl.col("partner").rank("dense"))
        .otherwise(pl.col("partner").rank("dense", descending=True))
        .cast(pl.Int64)
        .alias("tie_group")
    )
    score = employers._score
    calls = []

    def track(rows, scope, orders, rule, seed, budget, **frame):
        panel, gains, card = score(rows, scope, orders, rule, seed, budget, **frame)
        calls.append(
            (budget.stage, budget.group, budget.draw, panel.scope.n_total, gains, frame)
        )
        return panel, gains, card

    monkeypatch.setattr(employers, "_score", track)
    rule = {
        "draws": 2,
        "min_j": 1,
        "shrink": 2,
        "budget": replace(SMALL, stage=3, group=1),
    }
    full = paired_cluster_intervals(rows, scope, orders, rule=rule, seed=6012022)
    confirmation_calls = calls.copy()
    calls.clear()
    reduced_rule = dict(
        rule, sample_fraction=0.75, budget=replace(SMALL, stage=4, group=1)
    )
    reduced = paired_cluster_intervals(
        rows, scope, orders, rule=reduced_rule, seed=6012022
    )
    assert [call[:4] for call in calls] == [(3, 1, 0, 4), (4, 1, 1, 3), (4, 1, 2, 3)]
    assert calls[0][4].equals(confirmation_calls[0][4])
    assert calls[1][5]["frozen"] == confirmation_calls[1][5]["frozen"]
    assert calls[1][5]["anchors"] == confirmation_calls[1][5]["anchors"]
    assert reduced["full_positive_anchors"] == full["full_positive_anchors"] > 0
    assert reduced["contrasts"][0]["point"] == full["contrasts"][0]["point"]
