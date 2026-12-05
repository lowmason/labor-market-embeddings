"""Release-aware forecast schedules and reference-only calibration."""

from dataclasses import dataclass
from datetime import date
from statistics import mean, stdev
from typing import Literal

import polars as pl

from .panel import Panel

_KEYS = ("code", "feature_year")
_OUTER_YEARS = range(2018, 2025)
_CALIBRATION_YEARS = range(2013, 2018)
_FOLDS = range(5)
_MIN_INNER_YEARS = 4
_MIN_PRIMARY_ORIGINS = 5
_PRACTICAL_MSE_FRACTION = 0.0396


@dataclass(frozen=True)
class InnerSplit:
    validation_year: int
    heldout_fold: int | None
    train_keys: pl.DataFrame
    validation_keys: pl.DataFrame
    excluded_groups: frozenset[str]


@dataclass(frozen=True)
class OuterSplit:
    regime: Literal["known", "transfer"]
    origin_year: int
    heldout_fold: int | None
    train_keys: pl.DataFrame
    forecast_keys: pl.DataFrame
    inner_candidates: tuple[tuple[InnerSplit, ...], ...]
    reason: str | None
    excluded_groups: frozenset[str]


def assign_group_folds(stable_groups: pl.DataFrame) -> pl.DataFrame:
    """Round-robin the stable four-digit groups in each sector."""
    return (
        stable_groups.select("sector_code", "group_code")
        .unique()
        .sort("sector_code", "group_code")
        .with_columns(
            ((pl.col("group_code").cum_count().over("sector_code") - 1) % len(_FOLDS))
            .cast(pl.Int64)
            .alias("fold")
        )
        .sort("group_code")
    )


def _origin_dates(features: pl.DataFrame) -> dict[int, date]:
    dates = features.select("feature_year", "origin_date").drop_nulls().unique()
    return {
        year: releases[0]
        for year, releases in dates.group_by("feature_year").agg("origin_date").iter_rows()
        if len(releases) == 1
    }


def _dated_rows(panel: Panel) -> pl.DataFrame:
    return (
        panel.features.filter(pl.col("origin_date").is_not_null())
        .join(panel.targets, on=_KEYS, how="inner")
        .filter(pl.col("target_available_date").is_not_null() & pl.col("growth").is_finite())
    )


def _training_rows(rows: pl.DataFrame, year: int, cutoff: date) -> pl.DataFrame:
    return rows.filter(
        (pl.col("feature_year") < year)
        & (pl.col("origin_date") <= cutoff)
        & (pl.col("target_available_date") <= cutoff)
    )


def _known_rows(rows: pl.DataFrame, training: pl.DataFrame) -> pl.DataFrame:
    return rows.join(training.select("code"), on="code", how="semi")


def _keys(rows: pl.DataFrame) -> pl.DataFrame:
    return rows.select(*_KEYS).sort(*_KEYS)


def _inner_rotations(
    year: int,
    training: pl.DataFrame,
    scoring: pl.DataFrame,
    outer_fold: int | None,
    groups_by_fold: dict[int, frozenset[str]],
) -> tuple[InnerSplit, ...]:
    if outer_fold is None:
        validation = _known_rows(scoring, training)
        if training["feature_year"].n_unique() < _MIN_INNER_YEARS or validation.is_empty():
            return ()
        return (InnerSplit(year, None, _keys(training), _keys(validation), frozenset()),)

    rotations = []
    for fold in _FOLDS:
        if fold == outer_fold:
            continue
        excluded = groups_by_fold[outer_fold] | groups_by_fold[fold]
        train = training.filter(~pl.col("fold").is_in([outer_fold, fold]))
        validation = scoring.filter(pl.col("fold") == fold)
        if train["feature_year"].n_unique() < _MIN_INNER_YEARS or validation.is_empty():
            return ()
        rotations.append(InnerSplit(year, fold, _keys(train), _keys(validation), excluded))
    return tuple(rotations)


def enumerate_splits(panel: Panel, groups: pl.DataFrame) -> tuple[OuterSplit, ...]:
    """Return the planned known-industry origins and five transfer folds per origin."""
    groups_by_fold = {
        fold: frozenset(groups.filter(pl.col("fold") == fold)["group_code"])
        for fold in _FOLDS
    }
    features = panel.features.join(groups, on=("sector_code", "group_code"), how="left")
    dates = _origin_dates(features)
    labels = _dated_rows(Panel(features, panel.targets))
    training_by_year = {
        year: _training_rows(labels, year, cutoff) for year, cutoff in dates.items()
    }

    splits = []
    for year in _OUTER_YEARS:
        cutoff = dates.get(year)
        training = training_by_year.get(year, labels.head(0))
        forecasts = features.filter(
            (pl.col("feature_year") == year) & pl.col("origin_date").is_not_null()
        )
        scoring_by_year = {}
        if cutoff is not None:
            for validation_year in sorted(dates, reverse=True):
                if validation_year < year and dates[validation_year] <= cutoff:
                    scoring_by_year[validation_year] = labels.filter(
                        (pl.col("feature_year") == validation_year)
                        & (pl.col("target_available_date") <= cutoff)
                    )

        for fold in (None, *_FOLDS):
            if fold is None:
                outer_train = training
                outer_forecast = _known_rows(forecasts, outer_train)
                excluded = frozenset()
            else:
                outer_train = training.filter(pl.col("fold") != fold)
                outer_forecast = forecasts.filter(pl.col("fold") == fold)
                excluded = groups_by_fold[fold]

            candidates = tuple(
                rotations
                for validation_year, scoring in scoring_by_year.items()
                if (rotations := _inner_rotations(
                    validation_year,
                    training_by_year[validation_year],
                    scoring,
                    fold,
                    groups_by_fold,
                ))
            )

            reason = None
            if cutoff is None:
                reason = "missing or conflicting origin date"
            elif outer_train.is_empty():
                reason = "no eligible training rows"
            elif outer_forecast.is_empty():
                reason = "no eligible forecast rows"
            elif not candidates:
                reason = "no qualified inner validation year"

            splits.append(OuterSplit(
                regime="known" if fold is None else "transfer",
                origin_year=year,
                heldout_fold=fold,
                train_keys=_keys(outer_train),
                forecast_keys=_keys(outer_forecast),
                inner_candidates=candidates,
                reason=reason,
                excluded_groups=excluded,
            ))
    return tuple(splits)


def prefit_resolution(panel: Panel, splits: tuple[OuterSplit, ...]) -> dict[str, object]:
    """Report reference variation and primary support before fitting text models."""
    labels = _dated_rows(panel)
    qualified_years = sorted({
        split.origin_year
        for split in splits
        if split.regime == "known"
        and split.origin_year in _OUTER_YEARS
        and split.reason is None
        and not split.forecast_keys.join(labels.select(*_KEYS), on=_KEYS, how="semi").is_empty()
    })
    carried_forward_error = pl.col("growth") - pl.col("lagged_growth")
    paired_difference = pl.col("zero_growth_mse") - pl.col("carried_forward_mse")
    calibration = (
        labels.filter(
            pl.col("feature_year").is_in(_CALIBRATION_YEARS)
            & pl.col("lagged_growth").is_finite()
        )
        .group_by("feature_year")
        .agg(
            pl.len().alias("row_count"),
            pl.col("growth").pow(2).mean().alias("zero_growth_mse"),
            carried_forward_error.pow(2).mean().alias("carried_forward_mse"),
        )
        .with_columns(paired_difference.alias("paired_mse_difference"))
        .sort("feature_year")
    )
    carried_forward = calibration["carried_forward_mse"].to_list()
    mean_carried_forward = mean(carried_forward) if carried_forward else None
    practical_change = (
        _PRACTICAL_MSE_FRACTION * mean_carried_forward
        if mean_carried_forward is not None
        else None
    )
    sample_sd = stdev(calibration["paired_mse_difference"]) if calibration.height >= 2 else None
    resolution = "unresolved"
    if sample_sd is not None and practical_change is not None:
        resolution = "limited" if sample_sd > practical_change else "adequate"
    return {
        "qualified_origin_count": len(qualified_years),
        "qualified_origin_years": qualified_years,
        "descriptive_only": len(qualified_years) < _MIN_PRIMARY_ORIGINS,
        "calibration_years": calibration["feature_year"].to_list(),
        "calibration_losses": calibration.to_dicts(),
        "mean_carried_forward_mse": mean_carried_forward,
        "practical_mse_change": practical_change,
        "sample_sd": sample_sd,
        "resolution": resolution,
    }
