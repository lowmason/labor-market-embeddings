"""Dated manifests for known pairs and held-out state-industry combinations."""

from dataclasses import dataclass

import polars as pl

from .panel import KEYS, PAIR, StudyPanel


@dataclass(frozen=True)
class InnerSplit:
    validation_year: int
    fold: int
    fit_keys: pl.DataFrame
    validation_keys: pl.DataFrame


@dataclass(frozen=True)
class StudySplit:
    scope: str
    regime: str
    origin_year: int
    fold: int
    fit_keys: pl.DataFrame
    prediction_keys: pl.DataFrame
    score_keys: pl.DataFrame
    inner: tuple[InnerSplit, ...]
    reason: str | None


def _supported(candidates, train, fold):
    if fold == -1:
        return candidates.join(train.select(PAIR).unique(), on=PAIR, how="semi")
    return candidates.filter(
        (pl.col("fold") == fold)
        & pl.col("state").is_in(train["state"].unique().implode())
        & pl.col("code").is_in(train["code"].unique().implode())
    )


def _released(rows, year, dates):
    return rows.filter(
        (pl.col("feature_year") < year) & (pl.col("label_date") <= dates[year])
    )


def _keys(rows):
    return rows.select(KEYS).sort(KEYS)


def _inner(train, outer_fold, dates):
    rotations = [-1] if outer_fold == -1 else [i for i in range(5) if i != outer_fold]
    for year in sorted(train["feature_year"].unique(), reverse=True):
        released = _released(train, year, dates)
        candidates = train.filter(pl.col("feature_year") == year)
        results = []
        for fold in rotations:
            fit = released.filter(pl.col("fold") != fold)
            if fit["feature_year"].n_unique() < 4:
                break
            validation = _supported(candidates, fit, fold)
            if validation.is_empty():
                break
            results.append(InnerSplit(year, fold, _keys(fit), _keys(validation)))
        else:
            return tuple(results)
    return ()


def enumerate_splits(panel: StudyPanel, scope: str) -> tuple[StudySplit, ...]:
    """Freeze outer keys and the latest supported set of dated inner rotations."""
    origins = {"primary": range(2018, 2025), "recent": (2024,)}[scope]
    state_index = {s: i for i, s in enumerate(sorted(panel.state_codes))}
    code_index = {c: i for i, c in enumerate(sorted(panel.industry_codes))}
    features = panel.features.select(KEYS).with_columns(
        (
            (
                pl.col("state").replace_strict(state_index)
                + pl.col("code").replace_strict(code_index)
            )
            % 5
        ).alias("fold")
    )
    labeled = features.join(
        panel.targets.select(*KEYS, "label_date"), on=KEYS, validate="1:1"
    )
    splits = []
    for year in origins:
        history = _released(labeled, year, panel.release_dates)
        if scope == "recent":
            history = history.filter(pl.col("feature_year") == 2023)
        current = features.filter(pl.col("feature_year") == year)
        scoreable = labeled.filter(pl.col("feature_year") == year).select(KEYS)
        for fold in range(-1, 5):
            fit = history.filter(pl.col("fold") != fold)
            prediction = _keys(_supported(current, fit, fold))
            score = prediction.join(scoreable, on=KEYS, how="semi").sort(KEYS)
            inner = _inner(fit, fold, panel.release_dates) if scope == "primary" else ()
            reason = (
                "no supported inner validation year"
                if scope == "primary" and not inner
                else None
            )
            splits.append(
                StudySplit(
                    scope,
                    "known_pair" if fold == -1 else "heldout_pair",
                    year,
                    fold,
                    _keys(fit),
                    prediction,
                    score,
                    inner,
                    reason,
                )
            )
    return tuple(splits)
