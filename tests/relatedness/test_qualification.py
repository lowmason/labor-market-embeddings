"""Qualification on authored aggregate receipts only."""

from copy import deepcopy

import pytest

from labor_market_embeddings.relatedness.qualification import (
    DevelopmentResult,
    QualificationCriteria,
    VerifiedReceipt,
    clears_margin,
    freeze_selection,
    qualify,
    select_rule,
)
from labor_market_embeddings.relatedness.scoring import ARMS
from labor_market_embeddings.retrieval.admission import metadata_digest


def pin(name):
    return metadata_digest({"name": name})


def verified(purpose, body):
    # The test registry represents the custodian verifier with authored receipts.
    return VerifiedReceipt.from_verifier(
        body,
        purpose=purpose,
        verifier=lambda p, digest: pin(p) if digest == metadata_digest(body) else None,
    )


def sensitivities():
    row = {
        "matched_peer_cells": 10,
        "removed_clusters": 0,
        "removed_pair_mass": 2,
        "matched": [
            {"arm": arm, "matched_anchors": 6, "ndcg": 0.4, "ndcg_right": 0.39}
            for arm in ARMS
        ],
    }
    return dict.fromkeys(("singleton", "high_breadth"), row)


def selection():
    counts = {"anchors": 10, "positive_anchors": 6, "observable_share": 0.8}
    grid = {}
    for j in (1, 2, 3):
        for shrink in (2, 5):
            grid[f"{j}/{shrink}"] = {
                "coverage": [counts, counts],
                "both_j_positive": int(j > 1),
                "common_positive_union": 2,
                "lost_pairs": 3,
                "null_checks_passed": [True, True],
            }
    body = {
        "frame_digest": pin("frame"),
        "groups": ["a", "b"],
        "ein_overlap": 0,
        "sealed_ein_overlap": 0,
        "grid": grid,
        "pooled_rebuild": {
            "2/5": {
                "scores": dict.fromkeys(ARMS, 0.4),
                "rankings_digest": pin("orders"),
                "views": {
                    key: {"matched_anchors": 6, "scores": dict.fromkeys(ARMS, 0.4)}
                    for key in ("binary", "continuity", "matched")
                },
                "sensitivities": sensitivities(),
            }
        },
    }
    receipt = verified("employer_selection", body)
    return select_rule(
        [DevelopmentResult(g, receipt) for g in body["groups"]],
        criteria=QualificationCriteria(),
        frame_digest=pin("frame"),
    )


def inputs():
    frozen = freeze_selection(
        selection(),
        pre_score={"name": "frame"},
        confirmation_scope={"group": "c", "purpose": "employer_confirmation"},
    )
    common = {"freeze_digest": frozen["digest"]}
    conf = {
        **common,
        "group": "c",
        "selection_ein_overlap": 0,
        "sealed_ein_overlap": 0,
        "rankings_digest": pin("orders"),
        "coverage": {"anchors": 10, "positive_anchors": 6, "observable_share": 0.8},
        "replicated": 1,
        "common_selection_links": 2,
        "lost_pairs": 1,
        "null_checks_passed": True,
        "sensitivities": sensitivities(),
        "scope_limits": "Partial portfolios",
        "interval": interval(200),
    }
    precision = {
        **common,
        "confirmation_digest": metadata_digest(conf),
        "reduced": interval(150),
        "dependence": "Whole EIN draws",
        "proxy_limits": "Only fixed reference scores and observed links",
        "extrapolation": "Challenger contrast must have comparable variance",
    }
    decision = {
        **common,
        "precision_digest": metadata_digest(precision),
        "absolute_margin": 0.04,
        "before_candidate_scoring": True,
    }
    path = {
        **common,
        "mode": "custodian_paired_draws",
        "commitment_digest": pin("commitment"),
        "both_frozen_arms_same_draws": True,
    }
    return frozen, conf, precision, decision, path


def interval(n):
    return {
        "contrasts": [
            {
                "left": "tree",
                "right": "popularity",
                "point": 0.04,
                "lower": 0.01,
                "upper": 0.07,
            }
        ],
        "total_clusters": 200,
        "clusters_per_draw": n,
        "usable_draws": 1900,
        "invalid_draws": 99,
        "effective_supporting_clusters": 100,
        "draw_effective_support": [80] * 1999,
    }


def assess(freeze, conf, precision, margin, path):
    def wrap(role, data):
        return verified(role, data) if isinstance(data, dict) else data

    return qualify(
        freeze,
        wrap("employer_confirmation", conf),
        precision=wrap("precision", precision),
        margin=wrap("owner_margin", margin),
        stage7_path=wrap("stage7_path", path),
    )


def test_selection_uses_recurrence_coverage_and_fixed_arm_priority():
    result = selection()
    assert (result.winning_rule, result.reference) == ("2/5", "tree")
    assert len(result.grid) == 6


def test_shared_ein_refuses_confirmation():
    frozen, conf, *rest = inputs()
    before = deepcopy(frozen)
    conf["selection_ein_overlap"] = 1
    assert assess(frozen, conf, *rest)["disposition"] == "pending"
    assert frozen == before


def test_measured_failure_preserves_frozen_choice():
    frozen, conf, *rest = inputs()
    conf["replicated"] = 0
    assert assess(frozen, conf, *rest)["disposition"] == "unsupported"
    assert frozen["selection"]["winning_rule"] == "2/5"


@pytest.mark.parametrize("index,value", [(2, True), (3, None), (4, None)])
def test_incomplete_precision_or_margin_cannot_qualify(index, value):
    args = list(inputs())
    args[index] = value
    assert assess(*args)["disposition"] == "pending"


def test_confirmation_boundary():
    assert assess(*inputs())["disposition"] == "qualified"
    assert not clears_margin(0.04, 0.04)


def test_shortened_draw_budget_cannot_qualify():
    frozen, conf, *rest = inputs()
    conf["interval"].update(
        usable_draws=19, invalid_draws=1, draw_effective_support=[80] * 20
    )
    assert assess(frozen, conf, *rest)["disposition"] == "pending"


def test_freeze_rejects_displaced_pre_score_metadata():
    with pytest.raises(ValueError):
        freeze_selection(
            selection(),
            pre_score={"frame_digest": pin("frame"), "population": "changed"},
            confirmation_scope={"group": "c", "purpose": "employer_confirmation"},
        )
