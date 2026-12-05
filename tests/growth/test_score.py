from dataclasses import replace
from math import sqrt

import polars as pl
import pytest

from labor_market_embeddings.growth.forecast import (
    EXPECTED,
    FAILURES,
    PREDICTIONS,
    ForecastResult,
)
from labor_market_embeddings.growth.panel import Panel, StudyPanels
from labor_market_embeddings.growth.score import score_study


def study(origins, regime="known"):
    """Each industry supplies employment and errors for selected, adapted and frozen."""
    expected, pred, features, targets = [], [], [], []
    for year, industries in enumerate(origins, 2018):
        for i, (jobs, ref, adapted, frozen) in enumerate(industries):
            code = str(i)
            key = (regime, year, i % 5 if regime == "transfer" else -1, code)
            expected.append(key)
            features.append((code, year, jobs, "31"))
            targets.append((code, year, year + 1, 1.0))
            for arm, error in {
                "selected": ref,
                "hierarchy": ref,
                "hierarchy_leaf": ref,
                "adapted": adapted,
                "frozen": frozen,
                "zero": 5,
                "persistence": 6,
            }.items():
                pred.append((*key, arm, 1.0 + error))
    frame = lambda rows, schema: pl.DataFrame(rows, schema=schema, orient="row")
    primary = ForecastResult(
        frame(pred[::-1], PREDICTIONS),
        frame(expected, EXPECTED),
        (),
        pl.DataFrame(schema=FAILURES),
    )
    panel = Panel(
        frame(features, ["code", "feature_year", "employment_t", "sector_code"]),
        frame(targets[::-1], ["code", "feature_year", "target_year", "growth"]),
    )
    recent = replace(
        primary,
        predictions=primary.predictions.clear(),
        expected_keys=primary.expected_keys.clear(),
    )
    return {
        "primary": primary,
        "recent": recent,
        "panels": StudyPanels(panel, panel, *[pl.DataFrame()] * 3),
        "stable_codes": frozenset({"0"}),
    }


def test_equal_origin_and_within_origin_employment_weighting():
    scored = score_study(**study([[(1, 2, 0, 0), (3, 2, 2, 0)], [(100, 4, 0, 0)]]))

    def rmse(arm, weighting):
        return scored.summary.filter(
            pl.col("reference").is_null(),
            arm=arm,
            weighting=weighting,
            population="primary",
        )["rmse"].item()

    assert rmse("selected", "equal") == pytest.approx(sqrt(10))
    assert rmse("adapted", "employment") == pytest.approx(sqrt(1.5))


def test_all_arms_omitting_same_expected_key_and_partial_transfer():
    args = study([[(1, 2, 1, 1)] * 5], "transfer")
    result = args["primary"]
    args["primary"] = replace(
        result, predictions=result.predictions.filter(pl.col("code") != "2")
    )
    scored = score_study(**args)
    assert {"missing_arm_rows", "incomplete_transfer_origin"} <= set(
        scored.failures["reason"]
    )
    assert scored.paired.is_empty()
    assert scored.summary.filter(regime="transfer").is_empty()
    assert scored.origin_losses.filter(scope="partial_fold").height


def test_duplicate_predictions_rejected():
    args = study([[(1, 2, 1, 1)]])
    result = args["primary"]
    args["primary"] = replace(
        result, predictions=pl.concat([result.predictions, result.predictions.head(1)])
    )
    with pytest.raises(ValueError, match="duplicate"):
        score_study(**args)


@pytest.mark.parametrize(
    "rows,status,attribution",
    [
        ([[(1, 2, 1, 0.9)]] * 5, "follow_up", False),
        ([[(1, 2, 1, 1.001)]] * 5, "follow_up", True),
        ([[(1, 2, 1, 1.001)]] * 4, "inconclusive", False),
        ([[(1, 2, 0, 3), (100, 2, 2.1, 3)]] * 5, "retain_reference", True),
        ([[(1, 4, 0, 3)]] + [[(1, 1, 1.1, 3)]] * 4, "inconclusive", True),
        (
            [
                [(1, 1, 1.1, 3)],
                [(1, 2, 1, 3)],
                [(1, 2, 1, 3)],
                [(1, 1, 1.1, 3)],
                [(1, 1, 1.1, 3)],
            ],
            "inconclusive",
            True,
        ),
    ],
)
def test_decision_guards(rows, status, attribution):
    decision = score_study(**study(rows)).decision
    assert decision["primary_status"] == status
    assert decision["adaptation_gain_supported"] is attribution


def test_origin_contrast_and_omission_range():
    scored = score_study(**study([[(1, 4, 2, 3)], [(1, 2, 1.5, 3)]]))
    contrast = scored.origin_losses.filter(
        arm="adapted", reference="selected", weighting="equal", origin_year=2018
    )
    assert contrast["mse_difference"].item() == -12
    assert contrast["relative_improvement"].item() == 0.5
    aggregate = scored.summary.filter(
        arm="adapted", reference="selected", weighting="equal"
    )
    assert aggregate["loo_min"].item() == 0.25
    assert aggregate["loo_max"].item() == 0.5


def test_missing_single_arm_preserves_standalone_reference():
    args = study([[(2, 4, 1, 2)]])
    result = args["primary"]
    args["primary"] = replace(
        result, predictions=result.predictions.filter(pl.col("arm") != "adapted")
    )
    scored = score_study(**args)
    assert scored.paired.is_empty()
    assert (
        scored.origin_losses.filter(
            scope="standalone", arm="selected", weighting="equal"
        )["mse"].item()
        == 16
    )


def test_recent_population_observability_and_tied_terciles():
    args = study([[(2, 4, 1, 2)] * 6])
    result = args["primary"]
    args["recent"] = replace(
        result,
        predictions=result.predictions.with_columns(regime=pl.lit("recent")),
        expected_keys=result.expected_keys.with_columns(regime=pl.lit("recent")),
    )
    panel = args["panels"].recent
    args["panels"] = replace(
        args["panels"],
        recent=replace(panel, targets=panel.targets.filter(pl.col("code") != "5")),
    )
    scored = score_study(**args)
    assert scored.paired.filter(population="recent_stable")["code"].to_list() == ["0"]
    assert scored.paired.filter(population="recent").height == 5
    sizes = scored.strata.filter(
        population="recent", dimension="employment_tercile", arm="selected"
    ).sort("level")
    assert sizes["scored_count"].to_list() == [2, 2, 1]
    assert (
        scored.origin_losses.filter(
            population="recent", arm="selected", weighting="equal"
        )["eligible_count"].item()
        == 6
    )


def test_transfer_pools_industries_before_computing_fold_losses():
    args = study([[(1, 3, 1, 2)] + [(1, 0, 0, 1)] * 5], "transfer")
    scored = score_study(**args)
    result = scored.summary.filter(arm="selected", weighting="equal")
    assert result["rmse"].item() == pytest.approx(sqrt(9 / 6))
    assert scored.paired.height == 6


def test_undefined_relative_gain_and_empty_population_reasons():
    args = study([[(1, 0, 0, 0)]])
    scored = score_study(**args)
    contrast = scored.summary.filter(
        arm="adapted", reference="selected", weighting="equal"
    )
    assert contrast["reason"].item() == "zero_reference_rmse"
    panel = args["panels"].primary
    args["panels"] = replace(
        args["panels"], primary=replace(panel, targets=panel.targets.clear())
    )
    scored = score_study(**args)
    assert set(scored.summary["reason"]) == {"empty_score_population"}


def test_tercile_membership_survives_missing_smallest_industry_target():
    # Only industry 2 has positive selected loss; it starts the middle tercile.
    args = study([[(jobs, 3 if jobs == 3 else 0, 1, 2) for jobs in range(1, 7)]])
    panel = args["panels"].primary
    args["panels"] = replace(
        args["panels"],
        primary=replace(panel, targets=panel.targets.filter(pl.col("code") != "0")),
    )
    scored = score_study(**args)
    sizes = scored.strata.filter(dimension="employment_tercile", arm="selected").sort(
        "level"
    )
    assert sizes["mse"].to_list() == [0, 4.5, 0]
    assert sizes["eligible_count"].to_list() == [2, 2, 2]
    assert sizes["scored_count"].to_list() == [1, 2, 2]
