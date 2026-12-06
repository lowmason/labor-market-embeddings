import math
from dataclasses import replace

import polars as pl
import pytest

from labor_market_embeddings.state_growth.panel import StudyPanel
from labor_market_embeddings.state_growth.score import score_study
from labor_market_embeddings.state_growth.splits import StudySplit

ARMS = (
    "joint",
    "selected_reference",
    "additive",
    "separate",
    "exact_pair",
    "bilinear",
    "state_sector",
    "zero",
    "persistence",
)


def sample(errors, *, held=False, scope="primary"):
    features, splits, preds, support, totals = [], [], [], [], []
    for year, values in enumerate(errors, 2018):
        for i, value in enumerate(values):
            state, code = "01", str(i)
            features.append(
                {
                    "state": state,
                    "code": code,
                    "feature_year": year,
                    "sector_code": "11",
                    "employment": 3 if i == 0 else 1,
                }
            )
            ident = {
                "scope": scope,
                "regime": "heldout_pair" if held else "known_pair",
                "fold": i if held else -1,
                "origin_year": year,
                "width": 16 if scope == "primary" else 0,
            }
            key = {"state": state, "code": code}
            support.append(
                dict(
                    **ident,
                    **key,
                    pair_outcomes=0,
                    other_state_pairs=4,
                    other_industry_pairs=2,
                )
            )
            for arm in ARMS if scope == "primary" else ("zero", "persistence"):
                preds.append(
                    dict(
                        **ident,
                        **key,
                        arm=arm,
                        prediction=float(value if arm == "joint" else 10),
                        fallback_reason=None,
                    )
                )
        totals.append(
            {
                "year": year,
                "state": None,
                "possible_pairs": 8,
                "private_jobs": 200,
                "disclosed_jobs": 100,
            }
        )
        for fold in range(5) if held else [-1]:
            keys = pl.DataFrame(features).filter(pl.col("feature_year") == year)
            if held:
                keys = keys.filter(pl.col("code") == str(fold))
            keys = keys.select("state", "code", "feature_year")
            splits.append(
                StudySplit(
                    scope,
                    ident["regime"],
                    year,
                    fold,
                    keys.clear(),
                    keys,
                    keys,
                    (),
                    None,
                )
            )
    f = pl.DataFrame(features)
    panel = StudyPanel(
        f.clear(),
        f,
        f.select("state", "code", "feature_year").with_columns(growth=pl.lit(0.0)),
        pl.DataFrame(totals),
        (),
        (),
        {},
    )
    return [
        pl.DataFrame(preds),
        tuple(splits),
        {scope: panel},
        pl.DataFrame(support),
        pl.DataFrame(),
    ]


def test_scores_equal_origins_and_origin_normalized_jobs():
    result = score_study(*sample([[1, 3], [4]]))
    joint = result.summary.filter(arm="joint").row(0, named=True)
    assert joint["rmse"] == pytest.approx(math.sqrt((5 + 16) / 2))
    assert joint["weighted_rmse"] == pytest.approx(math.sqrt((3 + 16) / 2))


@pytest.mark.parametrize(
    "reason", ["missing", "duplicate", "nonfinite", "unexpected", "scored_fallback"]
)
def test_incomplete_fold_excluded_from_paired_primary(reason):
    args = sample([[1] * 5], held=True)
    p = args[0]
    bad = (pl.col("arm") == "joint") & (pl.col("fold") == 2)
    if reason == "missing":
        args[0] = p.filter(~bad)
        s = args[1][2]
        args[1] = (
            *args[1][:2],
            replace(s, score_keys=s.score_keys.clear()),
            *args[1][3:],
        )
    elif reason in ("duplicate", "unexpected"):
        row = p.filter(bad)
        if reason == "unexpected":
            row = row.with_columns(code=pl.lit("outside"))
        args[0] = pl.concat([p, row])
    elif reason == "nonfinite":
        args[0] = p.with_columns(
            prediction=pl.when(bad).then(float("inf")).otherwise(pl.col("prediction"))
        )
    else:
        args[0] = p.with_columns(
            fallback_reason=pl.when(bad).then(pl.lit("unsupported"))
        )
    result = score_study(*args)
    assert result.summary.is_empty()
    assert reason in result.failures["reason"]
    assert {"partial_raw", "partial_matched"} <= set(result.origin_losses["population"])


def test_selected_reference_uses_each_fold_family():
    args = sample([[1] * 5], held=True)
    args[0] = args[0].with_columns(
        prediction=pl.when(
            pl.col("arm").is_in(["selected_reference", "additive"])
            & (pl.col("fold") == 0)
        )
        .then(0.0)
        .otherwise(pl.col("prediction"))
    )
    result = score_study(*args)
    assert result.summary.filter(arm="selected_reference")[
        "rmse"
    ].item() == pytest.approx(math.sqrt(80))


@pytest.mark.parametrize(
    "values,status",
    [
        ([9] * 4, "inconclusive"),
        ([9] * 5, "follow_up"),
        ([9.9] * 5, "retain_reference"),
        ([1, 10, 10, 10, 10], "inconclusive"),
        ([1, 11, 11, 11, 11], "inconclusive"),
    ],
)
def test_separate_decision_guards(values, status):
    result = score_study(*sample([[x] for x in values]))
    assert result.decisions["status"].item() == status


@pytest.mark.parametrize(
    "arm", ["zero", "persistence", "state_sector", "selected_reference"]
)
def test_comparison_guards(arm):
    args = sample([[9]] * 5)
    args[0] = args[0].with_columns(
        prediction=pl.when(pl.col("arm") == arm)
        .then(0.0)
        .otherwise(pl.col("prediction"))
    )
    result = score_study(*args)
    assert result.decisions["status"].item() == (
        "inconclusive" if arm == "selected_reference" else "retain_reference"
    )


def test_weighted_guard_and_recent_scope():
    args = sample([[13, 1]] * 5)
    assert score_study(*args).decisions["status"].item() == "retain_reference"
    assert score_study(*sample([[1]], scope="recent")).decisions.is_empty()


def test_common_widths_overlap_and_qualification_counts():
    known = sample([[1] * 5])
    held = sample([[2] * 5], held=True)
    known[1] = (replace(known[1][0], score_keys=known[1][0].score_keys.head(4)),)
    preds = pl.concat([known[0], held[0]])
    support = pl.concat([known[3], held[3]])
    result = score_study(
        pl.concat(
            [preds.with_columns(width=pl.lit(w, dtype=pl.Int64)) for w in (16, 32, 64)]
        ),
        (*known[1], *held[1]),
        known[2],
        pl.concat(
            [
                support.with_columns(width=pl.lit(w, dtype=pl.Int64))
                for w in (16, 32, 64)
            ]
        ),
        pl.DataFrame(),
    )
    c = result.coverage.filter(regime="known_pair", width=16).row(0, named=True)
    assert (
        c["supported_rows"],
        c["scoreable_rows"],
        c["complete_jobs"],
        c["complete_private_jobs_pct"],
    ) == (5, 4, 6, 3.0)
    s = result.strata.filter(
        regime="known_pair", width=16, dimension="state", arm="joint"
    ).row(0, named=True)
    assert (s["supported_jobs"], s["scoreable_jobs"]) == (7, 6)
    assert set(result.overlap["rows"]) == {4}
    assert set(result.width_checks.filter(regime="heldout_pair")["rows"]) == {5}
    assert result.decisions.height == 2


def test_missing_fold_preserves_partial_fold_losses():
    args = sample([[1] * 5], held=True)
    args[1] = args[1][:-1]
    args[0] = args[0].filter(pl.col("fold") != 4)
    result = score_study(*args)
    assert result.summary.is_empty()
    assert set(result.origin_losses.filter(population="partial_matched")["fold"]) == {
        None,
        0,
        1,
        2,
        3,
    }
    assert "missing_fold" in result.failures["reason"]


def test_scored_fallback_available_in_raw_diagnostics():
    args = sample([[1, 2]])
    args[0] = args[0].with_columns(
        fallback_reason=pl.when(
            (pl.col("arm") == "joint") & (pl.col("code") == "0")
        ).then(pl.lit("unsupported"))
    )
    result = score_study(*args)
    raw = result.origin_losses.filter(
        pl.col("fold").is_null(), population="partial_raw", arm="joint"
    )
    assert raw["rows"].item() == 2
    paired = result.origin_losses.filter(
        pl.col("fold").is_null(), population="partial_matched", arm="joint"
    )
    assert paired["rows"].item() == 1


def test_empty_outputs_have_named_columns():
    result = score_study(*sample([[1]]))
    assert {"arm", "fit_years", "reason", "count"} <= set(result.failures.columns)
    assert {"arm", "mse", "weighted_mse"} <= set(result.overlap.columns)


def test_width_checks_require_all_planned_widths():
    args = sample([[1] * 5], held=True)
    for i in (0, 3):
        args[i] = pl.concat(
            [args[i], args[i].with_columns(width=pl.lit(63, dtype=pl.Int64))]
        )
    result = score_study(*args)
    assert result.width_checks.is_empty()
    assert set(result.coverage["width"]) == {16, 32, 64}
    assert set(result.failures.filter(reason="missing_width")["width"]) == {32, 64}
    assert 63 in result.failures.filter(reason="unexpected_identity")["width"]
    assert result.decisions["width"].item() == 16


def test_duplicate_fold_pairs_excluded_from_pooled_matched():
    args = sample([[1] * 5], held=True)
    first, second, third, *remaining = args[1]
    keys = pl.concat(
        [first.prediction_keys, second.prediction_keys, third.prediction_keys]
    )
    args[1] = (
        replace(first, prediction_keys=keys, score_keys=keys),
        second,
        third,
        *remaining,
    )
    for i in (0, 3):
        copies = (
            args[i]
            .filter(pl.col("fold").is_in([1, 2]))
            .with_columns(fold=pl.lit(0, dtype=pl.Int64))
        )
        args[i] = pl.concat([args[i], copies])
    result = score_study(*args)
    assert (
        result.failures.filter(reason="duplicate_across_folds", width=16)[
            "count"
        ].item()
        == 2
    )
    losses = result.origin_losses.filter(width=16, arm="joint")
    assert (
        losses.filter(pl.col("fold").is_null(), population="partial_matched")[
            "rows"
        ].item()
        == 3
    )
    assert losses.filter(fold=0, population="partial_raw")["rows"].item() == 3


def test_injected_fixture_recipe_uses_first_width_for_decision():
    args = sample([[1] * 5])
    for i in (0, 3):
        args[i] = pl.concat(
            [args[i].with_columns(width=pl.lit(w, dtype=pl.Int64)) for w in (2, 3)]
        )
    result = score_study(*args, _primary_widths=(2, 3))
    assert set(result.width_checks["width"]) == {2, 3}
    assert result.decisions["width"].item() == 2
