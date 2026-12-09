"""Qualification on authored aggregate receipts only."""

from copy import deepcopy
from dataclasses import asdict, replace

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


def pre_score():
    return {
        "qualification": {
            "criteria": asdict(QualificationCriteria()),
            "min_j": [1, 2, 3],
            "shrink": [2, 5],
        }
    }


def views():
    def view(frame, n):
        return {
            "support_digest": pin(frame),
            "matched_anchors": n,
            "matched_peer_cells": n * 4,
            "arms": list(ARMS),
            "scores": dict.fromkeys(ARMS, 0.4),
        }

    return {
        frame: {gain: view(frame, n) for gain in ("binary", "continuity", "successor")}
        for frame, n in (("original", 6), ("matched", 4))
    }


def selection(criteria=None, edit=None):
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
        "frame_digest": metadata_digest(pre_score()),
        "pre_score": pre_score(),
        "groups": ["a", "b"],
        "ein_overlap": 0,
        "sealed_ein_overlap": 0,
        "grid": grid,
        "pooled_rebuild": {
            "2/5": {
                "scores": dict.fromkeys(ARMS, 0.4),
                "rankings_digest": pin("orders"),
                "views": views(),
                "sensitivities": sensitivities(),
            }
        },
    }
    if edit:
        edit(body)
    receipt = verified("employer_selection", body)
    return select_rule(
        [DevelopmentResult(g, receipt) for g in body["groups"]],
        criteria=criteria or QualificationCriteria(),
        frame_digest=metadata_digest(pre_score()),
    )


def inputs():
    frozen = freeze_selection(
        selection(),
        pre_score=pre_score(),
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
    result = assess(frozen, conf, *rest)
    assert result["disposition"] == "pending"
    assert "invalid draw frequency" in result["reasons"]


def test_freeze_rejects_displaced_pre_score_metadata():
    with pytest.raises(ValueError):
        freeze_selection(
            selection(),
            pre_score={**pre_score(), "population": "changed"},
            confirmation_scope={"group": "c", "purpose": "employer_confirmation"},
        )


def test_thresholds_cannot_change_after_selection_admission():
    changed = replace(QualificationCriteria(), effective_eins=1)
    assert selection(changed).status == "pending"
    with pytest.raises(ValueError):
        freeze_selection(
            replace(selection(), criteria=changed),
            pre_score=pre_score(),
            confirmation_scope={"purpose": "employer_confirmation", "group": "c"},
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("support_digest", pin("other")),
        ("matched_anchors", 3),
        ("arms", list(reversed(ARMS))),
        ("matched_peer_cells", 8),
    ],
)
def test_gain_views_require_identical_matched_support(field, value):
    def edit(body):
        body["pooled_rebuild"]["2/5"]["views"]["matched"]["binary"][field] = value

    assert selection(edit=edit).status == "pending"


def test_zero_anchor_means_are_undefined():
    def edit(body):
        for view in body["pooled_rebuild"]["2/5"]["views"]["matched"].values():
            view.update(matched_anchors=0, scores=dict.fromkeys(ARMS))

    result = selection(edit=edit)
    assert result.status == "selected"
    assert result.evidence["views"]["matched"]["successor"]["scores"]["tree"] is None


def test_all_invalid_draws_are_a_measured_failure():
    frozen, conf, *rest = inputs()
    conf["interval"].update(invalid_draws=1999, usable_draws=0)
    conf["interval"]["contrasts"][0].update(lower=None, upper=None)
    result = assess(frozen, conf, *rest)
    assert result["disposition"] == "unsupported"
    assert "invalid draw frequency" in result["reasons"]
    assert result["findings"]["interval"]["half_width"] is None


def test_missing_interval_cannot_hide_measured_coverage_failure():
    frozen, conf, *rest = inputs()
    del conf["interval"]
    conf["coverage"]["positive_anchors"] = 2
    assert assess(frozen, conf, *rest)["disposition"] == "unsupported"


@pytest.mark.parametrize(
    "key,value,reason",
    [
        ("effective_supporting_clusters", 99, "effective supporting EINs"),
        ("invalid_draws", 100, "invalid draw frequency"),
        ("upper", 0.071, "paired half-width"),
        ("point", 0, "paired point advantage"),
    ],
)
def test_measured_precision_gates(key, value, reason):
    f, c, *rest = inputs()
    data = c["interval"]
    if key == "invalid_draws":
        data.update(invalid_draws=value, usable_draws=1999 - value)
    elif key in ("upper", "point"):
        data["contrasts"][0][key] = value
    else:
        data[key] = value
    assert reason in assess(f, c, *rest)["reasons"]


@pytest.mark.parametrize(
    "field,value",
    [("clusters_per_draw", 149), ("total_clusters", 201), ("extrapolation", "")],
)
def test_reduced_design_requires_same_population_and_assumption(field, value):
    f, c, d, m, p = inputs()
    (d if field == "extrapolation" else d["reduced"])[field] = value
    m["precision_digest"] = metadata_digest(d)
    assert assess(f, c, d, m, p)["disposition"] == "pending"


def test_asymmetric_proxy_and_scoped_path():
    f, c, d, m, p = inputs()
    c["interval"]["contrasts"][0].update(lower=0.035, upper=0.085)
    d["confirmation_digest"] = metadata_digest(c)
    m["precision_digest"] = metadata_digest(d)
    assert assess(f, c, d, m, p)["disposition"] == "unsupported"
    m["absolute_margin"] = 0.045
    p.update(mode="scoped_records", reviewable_scope_digest=pin("scope"))
    assert assess(f, c, d, m, p)["disposition"] == "qualified"


def test_population_reference_uses_tree_alternative_and_flips_direction():
    def edit(body):
        body["pooled_rebuild"]["2/5"]["scores"]["popularity"] = 0.8

    f, c, d, m, p = inputs()
    f = freeze_selection(
        selection(edit=edit),
        pre_score=pre_score(),
        confirmation_scope=f["confirmation_scope"],
    )
    for receipt in (c, d, m, p):
        receipt["freeze_digest"] = f["digest"]
    for data in (c["interval"], d["reduced"]):
        data["contrasts"][0].update(point=-0.04, lower=-0.07, upper=-0.01)
    d["confirmation_digest"] = metadata_digest(c)
    m["precision_digest"] = metadata_digest(d)
    assert assess(f, c, d, m, p)["disposition"] == "qualified"


@pytest.mark.parametrize(
    "field,value,status",
    [
        ("both_j_positive", 0, "unsupported"),
        ("common_positive_union", 0, "pending"),
        ("null_checks_passed", [False, True], "unsupported"),
    ],
)
def test_grid_failure_or_undefined(field, value, status):
    def edit(body):
        for row in body["grid"].values():
            row[field] = value

    assert selection(edit=edit).status == status


def test_overlapping_confirmation_never_uses_authenticated_precision():
    frozen, conf, design, margin, path = inputs()
    conf["selection_ein_overlap"] = 1
    design["confirmation_digest"] = metadata_digest(conf)
    margin["precision_digest"] = metadata_digest(design)
    result = assess(frozen, conf, design, margin, path)
    assert result["disposition"] == "pending"
    assert "precision" not in result["authorized_provenance"]


def test_failed_confirmation_preserves_permitted_findings():
    frozen, conf, *rest = inputs()
    conf["replicated"] = 0
    result = assess(frozen, conf, *rest)
    assert result["disposition"] == "unsupported"
    findings = result["findings"]
    assert findings["lost_pairs"] == conf["lost_pairs"]
    assert set(findings["sensitivities"]) == {"singleton", "high_breadth"}
    assert findings["scope_limits"] == conf["scope_limits"]
    assert result["unresolved"] == []


def test_all_invalid_receipt_reports_missing_gates_and_surviving_sensitivity():
    frozen, conf, *rest = inputs()
    conf["interval"].update(invalid_draws=1999, usable_draws=0)
    del conf["interval"]["contrasts"]
    del conf["sensitivities"]["singleton"]
    del conf["scope_limits"]
    result = assess(frozen, conf, *rest)
    assert result["disposition"] == "unsupported"
    assert "invalid draw frequency" in result["reasons"]
    assert {
        "paired half-width",
        "paired point advantage",
        "singleton sensitivity",
        "scope limits",
    } <= set(result["unresolved"])
    assert result["findings"]["interval"]["invalid_fraction"] == 1
    assert set(result["findings"]["sensitivities"]) == {"high_breadth"}
    assert result["findings"]["lost_pairs"] == 1
