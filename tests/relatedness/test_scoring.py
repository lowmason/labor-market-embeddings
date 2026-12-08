"""Authored reference-scoring examples with no producer records."""

from math import log2

import polars as pl
import pytest

from labor_market_embeddings.relatedness.panel import Panel, PanelScope
from labor_market_embeddings.relatedness.scoring import (
    historical_part,
    historical_report,
    reference_orders,
    score_references,
)

A = "311111"


def fixture_panel(codes, rows, anchors=(A,)):
    scope = PanelScope(
        "fixture",
        "distinct_ein",
        "authored",
        20,
        (2023, 2025),
        tuple(codes),
        frozenset(anchors),
        frozenset((a, b) for a, b, _, _ in rows),
        "a" * 64,
        "b" * 64,
    )
    return Panel(
        pl.DataFrame(
            rows, schema=["anchor", "partner", "j", "support_state"], orient="row"
        ),
        pl.DataFrame({"code": codes, "n": 10, "m": 2}),
        scope,
        "c" * 64,
    )


def frame(rows, names):
    return pl.DataFrame(rows, schema=names.split(), orient="row")


def test_rank_ten_tie_with_unavailable_partner():
    codes = [str(320000 + i) for i in range(12)]
    panel = fixture_panel(
        [A, *codes],
        [
            (
                A,
                b,
                None if i == 11 else int(i == 10),
                "suppressed" if i == 11 else "observed" if i == 10 else "absent",
            )
            for i, b in enumerate(codes)
        ],
    )
    orders = frame(
        [(A, b, "tree", min(i + 1, 10)) for i, b in enumerate(codes)],
        "anchor partner arm tie_group",
    )
    gains = frame(
        [(A, b, int(i == 10)) for i, b in enumerate(codes[:-1])], "anchor partner gain"
    )
    result = score_references(
        panel, orders, gains, anchor_codes=[A], partner_codes=codes
    )
    assert result.per_anchor["ndcg"].item() == pytest.approx(0.5 / log2(11))
    assert result.coverage["unavailable_partners"] == 1
    with pytest.raises(ValueError):
        score_references(
            panel, orders, gains.head(1), anchor_codes=[A], partner_codes=codes
        )


def test_historical_ties_and_zero_ideal():
    codes = [str(i) for i in range(311111, 311118)]
    anchors = [a for a in codes if historical_part(a) == "validation"]
    rows = [
        (
            a,
            b,
            int(a == anchors[0] and b == codes[-1]),
            "observed" if a == anchors[0] and b == codes[-1] else "absent",
        )
        for a in anchors
        for b in codes
        if a != b
    ]
    panel = fixture_panel(codes, rows, anchors)
    orders = frame(
        [
            (a, b, arm, 1)
            for a, b, _, _ in rows
            for arm in ("tree", "text", "centered_text")
        ],
        "anchor partner arm tie_group",
    )
    report = historical_report(panel, orders, seed=83)
    assert report["reference"] == "tree"
    assert report["margin"] == 0.05 * report["headline"]
    assert report["coverage"]["positive_ideal_anchors"] == 1
    assert report["coverage"]["anchors"] == len(anchors)
    assert report["conditional_anchor_diagnostic"]["draws"] == 1999


@pytest.mark.parametrize(
    "prefix,neighbor,sector",
    [("31", "32", "31-33"), ("44", "45", "44-45"), ("48", "49", "48-49")],
)
def test_tree_text_breaks_only_tree_ties(prefix, neighbor, sector):
    codes = [prefix + "1111", neighbor + "1111", neighbor + "2111", "111111"]
    parents = {}
    for code in codes:
        for depth in (6, 5, 4):
            parents[code[:depth]] = code[: depth - 1]
        parents[code[:3]] = "11" if code == "111111" else sector
    nodes = frame(list(parents.items()), "code parent_code")
    panel = fixture_panel(
        codes, [(codes[0], b, 0, "absent") for b in codes[1:]], codes[:1]
    )
    vectors = pl.DataFrame(
        {"code": codes, "vector": [[1.0, 0.0], [-1.0, 0.0], [0.0, 1.0], [1.0, 0.0]]}
    )
    orders = reference_orders(
        panel,
        nodes,
        vectors,
        development_popularity=dict.fromkeys(codes, 2),
        authored_fixture=True,
    )
    assert orders.filter(pl.col("arm") == "tree_text").sort("tie_group")[
        "partner"
    ].to_list() == [codes[2], codes[1], codes[3]]
    with pytest.raises(ValueError):
        reference_orders(panel, nodes, vectors, development_popularity={})


def test_restricted_frame_recomputes_ideal():
    codes = [A, "311112", "311113"]
    panel = fixture_panel(codes, [(A, b, 1, "observed") for b in codes[1:]])
    gains = frame([(A, codes[1], 1), (A, codes[2], 2)], "anchor partner gain")
    orders = frame(
        [
            (A, b, arm, i + 1)
            for arm in ("tree", "text")
            for i, b in enumerate(codes[1:])
        ],
        "anchor partner arm tie_group",
    )
    result = score_references(
        panel, orders, gains, anchor_codes=[A], partner_codes=codes[:2]
    )
    assert result.per_anchor["idcg"].to_list() == [1.0, 1.0]
    assert result.per_anchor["ndcg"].to_list() == [1.0, 1.0]


def test_unresolved_cell_is_excluded_for_every_arm():
    codes = [A, "311112", "311113"]
    panel = fixture_panel(codes, [(A, b, 1, "observed") for b in codes[1:]])
    orders = frame(
        [(A, b, arm, 1) for b in codes[1:] for arm in ("tree", "text")],
        "anchor partner arm tie_group",
    )
    gains = frame(
        [(A, codes[1], 1.0, "resolved"), (A, codes[2], None, "unavailable")],
        "anchor partner gain gain_state",
    )
    card = score_references(panel, orders, gains, anchor_codes=[A], partner_codes=codes)
    assert card.coverage["unresolved_gains"] == 1
    assert card.per_anchor["eligible_partners"].to_list() == [1, 1]
    with pytest.raises(ValueError, match="incomplete order"):
        score_references(
            panel, orders.slice(1), gains, anchor_codes=[A], partner_codes=codes
        )
    with pytest.raises(ValueError, match="duplicate"):
        score_references(
            panel,
            pl.concat([orders, orders.head(1)]),
            gains,
            anchor_codes=[A],
            partner_codes=codes,
        )


def test_d9_refuses_unpinned_snapshots_before_parsing():
    from labor_market_embeddings.relatedness.scoring import verified_d9

    with pytest.raises(ValueError, match="pins"):
        verified_d9(b"unverified parquet bytes", b"unverified provenance")


def test_absent_partner_rejects_positive_gain():
    b = "311112"
    panel = fixture_panel([A, b], [(A, b, 0, "absent")])
    orders = frame([(A, b, "tree", 1)], "anchor partner arm tie_group")
    gains = frame([(A, b, 1.0)], "anchor partner gain")
    with pytest.raises(ValueError, match="absent"):
        score_references(panel, orders, gains, anchor_codes=[A], partner_codes=[b])


def test_matched_sensitivity_keeps_arms_when_restriction_loses_all_positive_ideals():
    from labor_market_embeddings.relatedness.scoring import matched_anchor_sensitivity

    b, c = "311112", "311113"
    panel = fixture_panel([A, b, c], [(A, b, 1, "observed"), (A, c, 0, "absent")])
    orders = frame(
        [(A, p, arm, 1) for p in [b, c] for arm in ("text", "tree")],
        "anchor partner arm tie_group",
    )
    gains = frame([(A, b, 1.0), (A, c, 0.0)], "anchor partner gain")
    full = score_references(
        panel, orders, gains, anchor_codes=[A], partner_codes=[b, c]
    )
    restricted = score_references(
        panel, orders, gains, anchor_codes=[A], partner_codes=[c]
    )
    assert matched_anchor_sensitivity(full, restricted).rows() == [
        ("text", 0, None, None),
        ("tree", 0, None, None),
    ]


def test_historical_split_known_answers():
    assert historical_part("311111") == "sealed"
    assert historical_part("311112") == "validation"


def ranking_fixture():
    codes = [A, "311112", "311113"]
    nodes = frame(
        [(c, "31111") for c in codes]
        + [("31111", "3111"), ("3111", "311"), ("311", "31-33")],
        "code parent_code",
    )
    panel = fixture_panel(codes, [(A, c, 0, "absent") for c in codes[1:]])
    vectors = pl.DataFrame(
        {
            "code": [*codes, "311114"],
            "vector": [[-1.0, 0.0], [-3.0, 3.0], [2.0, 0.0], [2.0, 2.0]],
        }
    )
    return panel, nodes, vectors


def test_centering_includes_non_candidate_table_leaves():
    panel, nodes, vectors = ranking_fixture()
    orders = reference_orders(
        panel, nodes, vectors, development_popularity={}, authored_fixture=True
    )
    # The table mean is (0, 1.25). Removing the fourth leaf reverses this ordering.
    assert orders.filter(pl.col("arm") == "centered_text").sort("tie_group")[
        "partner"
    ].to_list() == ["311112", "311113"]


def test_popularity_ranks_the_larger_frozen_partner_count_first():
    panel, nodes, vectors = ranking_fixture()
    orders = reference_orders(
        panel,
        nodes,
        vectors,
        development_popularity={A: 1, "311112": 2, "311113": 8},
        authored_fixture=True,
    )
    assert orders.filter(pl.col("arm") == "popularity").sort("tie_group")[
        "partner"
    ].to_list() == ["311113", "311112"]


def test_zero_norm_candidate_has_no_cosine():
    panel, nodes, vectors = ranking_fixture()
    vectors = vectors.with_columns(
        pl.when(pl.col("code") == "311112")
        .then(pl.lit([0.0, 0.0]))
        .otherwise(pl.col("vector"))
        .alias("vector")
    )
    with pytest.raises(ValueError, match="zero norm"):
        reference_orders(
            panel, nodes, vectors, development_popularity={}, authored_fixture=True
        )


def historical_fixture(codes, anchors, links, rank):
    rows = [
        (a, b, links.get((a, b), 0), "observed" if (a, b) in links else "absent")
        for a in anchors
        for b in codes
        if a != b
    ]
    panel = fixture_panel(codes, rows, anchors)
    orders = frame(
        [
            (a, b, arm, rank(a, b, arm))
            for a, b, _, _ in rows
            for arm in ("tree", "text", "centered_text")
        ],
        "anchor partner arm tie_group",
    )
    return panel, orders


def test_historical_gain_divides_by_the_partner_marginal():
    a, b, c = "311112", "311114", "311115"
    panel, orders = historical_fixture(
        [a, b, c],
        [a],
        {(a, b): 1, (a, c): 1},
        lambda _a, partner, _arm: 1 if partner == b else 2,
    )
    marginals = panel.marginals.with_columns(
        pl.when(pl.col("code") == b).then(4).otherwise(pl.col("m")).alias("m")
    )
    panel = Panel(panel.pairs, marginals, panel.scope, panel.digest)
    report = historical_report(panel, orders, seed=83)
    discount = 1 / log2(3)
    assert report["headline"] == pytest.approx(
        (0.25 + 0.5 * discount) / (0.5 + 0.25 * discount)
    )


def test_auc_half_credit_for_tied_positive_negative_pair():
    a, b, c = A, "311112", "311113"
    panel = fixture_panel([a, b, c], [(a, b, 1, "observed"), (a, c, 0, "absent")])
    gains = frame([(a, b, 1.0), (a, c, 0.0)], "anchor partner gain")
    orders = frame(
        [(a, b, "tree", 1), (a, c, "tree", 1)], "anchor partner arm tie_group"
    )
    card = score_references(
        panel, orders, gains, anchor_codes=[a], partner_codes=[b, c]
    )
    assert card.per_anchor["auc"].item() == 0.5


def test_historical_interval_and_rank_twenty_for_a_late_relevant_partner():
    pool = [str(i) for i in range(311111, 311170)]
    anchors = [c for c in pool if historical_part(c) == "validation"][:8]
    others = [c for c in pool if historical_part(c) == "sealed"][:6]
    partner = others[0]

    def rank(a, b, arm):
        if b != partner:
            return 2
        return 3 if arm == "text" and a in anchors[4:] else 1

    panel, orders = historical_fixture(
        anchors + others, anchors, {(a, partner): 1 for a in anchors}, rank
    )
    report = historical_report(panel, orders, seed=83)
    # Four of eight anchors lose one full point. For the seeded 1,999 draws the
    # central 95% of counts runs from one to seven losses per eight anchors.
    assert report["conditional_anchor_diagnostic"]["intervals"][
        "text"
    ] == pytest.approx([-0.875, -0.125])
    text_at_20 = next(row for row in report["ndcg_at_20"] if row["arm"] == "text")
    assert text_at_20["ndcg"] == pytest.approx(0.5 * (1 + 1 / log2(14)))


def test_historical_sector_counts_include_zero_ideal_anchors():
    from dataclasses import replace

    a, b, c = "311112", "311113", "311114"
    panel, orders = historical_fixture([a, b, c], [a, b], {(a, c): 1}, lambda *_: 1)
    scope = replace(
        panel.scope, leaf_sectors=tuple((code, "31-33") for code in (a, b, c))
    )
    report = historical_report(
        Panel(panel.pairs, panel.marginals, scope, panel.digest), orders, seed=83
    )
    sector = next(row for row in report["sectors"] if row["arm"] == "tree")
    assert (sector["sector"], sector["anchors"], sector["positive_ideal_anchors"]) == (
        "31-33",
        2,
        1,
    )


def test_historical_report_requires_every_validation_peer():
    a, b, c = "311112", "311114", "311115"
    _panel, orders = historical_fixture([a, b, c], [a], {(a, b): 1}, lambda *_: 1)
    partial = fixture_panel([a, b, c], [(a, b, 1, "observed")], [a])
    with pytest.raises(ValueError, match="complete validation projection"):
        historical_report(partial, orders, seed=83)
