from dataclasses import replace
from datetime import date

import polars as pl
import pytest

from labor_market_embeddings.growth.panel import Panel
from labor_market_embeddings.growth.splits import (
    assign_group_folds,
    enumerate_splits,
    prefit_resolution,
)

CODES = ["111111", "111112", "111211", "111311", "111411", "111511"]


@pytest.fixture
def panel():
    keys = [(code, year) for code in CODES for year in range(2013, 2025)]
    features = pl.DataFrame(keys, schema=["code", "feature_year"], orient="row").with_columns(
        pl.col("code").str.slice(0, 2).alias("sector_code"),
        pl.col("code").str.slice(0, 4).alias("group_code"),
        pl.date("feature_year", 6, 1).alias("origin_date"),
        pl.lit(0.0).alias("lagged_growth"),
    )
    targets = features.select(
        "code",
        "feature_year",
        (pl.col("feature_year") + 1).alias("target_year"),
        pl.date(pl.col("feature_year") + 1, 6, 1).alias("target_available_date"),
        pl.lit(10.0).alias("growth"),
    )
    return Panel(features, targets)


def _outer(panel, year, fold=None):
    groups = assign_group_folds(panel.features)
    return next(
        split
        for split in enumerate_splits(panel, groups)
        if split.origin_year == year and split.heldout_fold == fold
    )


def _target_date(panel, code, year, release):
    row = (pl.col("feature_year") == year) & (pl.col("code") == code)
    return replace(panel, targets=panel.targets.with_columns(
        pl.when(row).then(release).otherwise(pl.col("target_available_date"))
        .alias("target_available_date")
    ))


def test_group_assignment_restarts_within_sector(panel):
    groups = pl.concat([
        panel.features.select("sector_code", "group_code"),
        pl.DataFrame({"sector_code": ["21", "21"], "group_code": ["2122", "2111"]}),
    ])
    assert assign_group_folds(groups.reverse()).rows() == [
        ("11", "1111", 0), ("11", "1112", 1), ("11", "1113", 2),
        ("11", "1114", 3), ("11", "1115", 4), ("21", "2111", 0), ("21", "2122", 1),
    ]


def test_later_release_does_not_enter_training(panel):
    panel = _target_date(panel, "111112", 2017, date(2018, 6, 2))
    outer = _outer(panel, 2018)
    assert ("111111", 2017) in outer.train_keys.rows()
    assert ("111112", 2017) not in outer.train_keys.rows()
    assert [inner[0].validation_year for inner in outer.inner_candidates] == [2017]
    assert ("111112", 2017) not in outer.inner_candidates[0][0].validation_keys.rows()


def test_inner_fit_obeys_its_own_release_cutoff(panel):
    panel = _target_date(panel, "111112", 2017, date(2018, 6, 2))
    panel = _target_date(panel, "111111", 2017, None)
    outer = _outer(panel, 2019)
    assert ("111112", 2017) in outer.train_keys.rows()
    assert ("111111", 2017) not in outer.train_keys.rows()
    assert ("111112", 2017) not in outer.inner_candidates[0][0].train_keys.rows()


def test_missing_training_year_for_latest_inner_fit_falls_back(panel):
    targets = panel.targets.with_columns(
        pl.when(pl.col("feature_year").is_in([2013, 2017]))
        .then(date(2019, 6, 1)).otherwise(pl.col("target_available_date"))
        .alias("target_available_date")
    )
    # At 2018 only three earlier training years qualify. At 2017, however,
    # its own date cutoff also excludes 2013, so neither candidate qualifies.
    outer = _outer(replace(panel, targets=targets), 2019)
    assert outer.inner_candidates == ()
    assert outer.reason


def test_inner_transfer_requires_every_rotation_and_falls_back(panel):
    targets = panel.targets.filter(
        (pl.col("feature_year") != 2018) | (pl.col("code") != "111511")
    )
    outer = _outer(replace(panel, targets=targets), 2019, 0)
    assert outer.excluded_groups == {"1111"}
    assert [candidate[0].validation_year for candidate in outer.inner_candidates] == [2017]
    assert {inner.heldout_fold for inner in outer.inner_candidates[0]} == {1, 2, 3, 4}
    for inner in outer.inner_candidates[0]:
        assert len(inner.excluded_groups) == 2
        assert outer.excluded_groups < inner.excluded_groups
        assert not any(code[:4] in inner.excluded_groups for code, _ in inner.train_keys.rows())


def test_outer_transfer_uses_only_its_heldout_group_for_forecasts(panel):
    outer = _outer(panel, 2019, 0)
    assert outer.reason is None
    assert {code[:4] for code, _ in outer.train_keys.rows()} == {
        "1112", "1113", "1114", "1115",
    }
    assert outer.forecast_keys.rows() == [("111111", 2019), ("111112", 2019)]


def test_missing_outer_transfer_targets_do_not_change_forecast_keys(panel):
    original = _outer(panel, 2019, 0)
    targets = panel.targets.filter(
        (pl.col("feature_year") != 2019) | ~pl.col("code").is_in(["111111", "111112"])
    )
    without_targets = _outer(replace(panel, targets=targets), 2019, 0)
    assert without_targets.reason is None
    assert original.forecast_keys.equals(without_targets.forecast_keys)


def test_missing_outer_target_does_not_change_forecast_keys(panel):
    original = _outer(panel, 2018)
    targets = panel.targets.with_columns(
        pl.when((pl.col("feature_year") == 2018) & (pl.col("code") == CODES[0]))
        .then(None).otherwise(pl.col("growth")).alias("growth")
    )
    without_target = _outer(replace(panel, targets=targets), 2018)
    assert original.forecast_keys.equals(without_target.forecast_keys)


def test_missing_origin_is_retained_as_unsupported(panel):
    features = panel.features.with_columns(
        pl.when(pl.col("feature_year") == 2018).then(None)
        .otherwise(pl.col("origin_date")).alias("origin_date")
    )
    outer = _outer(replace(panel, features=features), 2018)
    assert outer.reason
    assert outer.train_keys.is_empty()


def test_resolution_uses_calibration_origins_only(panel):
    panel = replace(panel, features=panel.features.with_columns(
        pl.when(pl.col("feature_year") >= 2018)
        .then(100.0).otherwise(pl.col("lagged_growth")).alias("lagged_growth")
    ))
    splits = enumerate_splits(panel, assign_group_folds(panel.features))
    result = prefit_resolution(panel, splits)
    assert result["calibration_years"] == [2013, 2014, 2015, 2016, 2017]
    assert result["practical_mse_change"] == pytest.approx(3.96)
    assert result["sample_sd"] == 0.0
    assert result["qualified_origin_count"] == 7
    targets = panel.targets.filter(pl.col("feature_year") >= 2017)
    unresolved = prefit_resolution(replace(panel, targets=targets), ())
    assert unresolved["calibration_years"] == [2017]
    assert unresolved["resolution"] == "unresolved"
    assert unresolved["descriptive_only"]


def test_resolution_uses_sample_standard_deviation(panel):
    features = panel.features.with_columns(
        pl.when(pl.col("feature_year") == 2014).then(10.0)
        .otherwise(pl.col("lagged_growth")).alias("lagged_growth")
    )
    targets = panel.targets.filter(pl.col("feature_year").is_in([2013, 2014]))
    result = prefit_resolution(Panel(features, targets), ())
    assert [row["paired_mse_difference"] for row in result["calibration_losses"]] == [0.0, 100.0]
    assert result["sample_sd"] == pytest.approx(70.710678)
    assert result["resolution"] == "limited"
