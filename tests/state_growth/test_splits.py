from dataclasses import replace
from datetime import date, timedelta

import polars as pl

from labor_market_embeddings.state_growth.panel import StudyPanel
from labor_market_embeddings.state_growth.splits import enumerate_splits


def panel(codes=tuple(str(i) for i in range(10))):
    states = ("01", "02", "03")
    dates = {y: date(y + 1, 8, 1) for y in range(2012, 2026)}
    rows = pl.DataFrame(
        [(s, c, y) for y in range(2013, 2025) for s in states for c in codes[:10]],
        schema=["state", "code", "feature_year"],
        orient="row",
    )
    targets = rows.with_columns(
        pl.col("feature_year")
        .replace_strict({y: dates[y + 1] for y in range(2013, 2025)})
        .alias("label_date")
    )
    return StudyPanel(
        pl.DataFrame(), rows, targets, pl.DataFrame(), states, codes, dates
    )


def test_release_boundary_and_pair_rotations():
    p = panel()
    late = (
        (pl.col("state") == "01")
        & (pl.col("code") == "1")
        & (pl.col("feature_year") == 2017)
    )
    new_pair = (pl.col("state") == "02") & (pl.col("code") == "2")
    targets = p.targets.filter(
        ~((new_pair | (pl.col("state") == "03")) & (pl.col("feature_year") < 2018))
    ).with_columns(
        pl.when(late)
        .then(p.release_dates[2018] + timedelta(days=1))
        .otherwise(pl.col("label_date"))
        .alias("label_date")
    )
    splits = enumerate_splits(replace(p, targets=targets), "primary")[:6]
    known = splits[0]
    assert ("01", "0", 2017) in known.fit_keys.rows()
    assert ("01", "1", 2017) not in known.fit_keys.rows()
    assert ("02", "2", 2018) not in known.prediction_keys.rows()
    assert ("02", "2", 2018) in splits[4].prediction_keys.rows()
    for outer in splits[1:]:
        assert "03" not in outer.prediction_keys["state"]

        def folds(keys):
            return {
                (p.state_codes.index(s) + p.industry_codes.index(c)) % 5
                for s, c, _ in keys.rows()
            }

        assert outer.fold not in folds(outer.fit_keys)
        assert len(outer.inner) == 4
        for inner in outer.inner:
            assert folds(inner.fit_keys).isdisjoint({outer.fold, inner.fold})
            assert folds(inner.validation_keys) == {inner.fold}


def test_latest_supported_inner_year_is_frozen():
    p = panel()
    allowed = p.targets.filter(pl.col("feature_year") != 2022)
    # 2023 labels exist only for a pair with no released training history.
    novel = (pl.col("code") == "9") & (pl.col("state") == "01")
    allowed = allowed.filter((pl.col("feature_year") == 2023) == novel)
    known = enumerate_splits(replace(p, targets=allowed), "primary")[-6]
    assert known.inner[0].validation_year == 2021
    early = allowed.filter(pl.col("feature_year") <= 2016)
    assert enumerate_splits(replace(p, targets=early), "primary")[-6].reason


def test_recent_fold_uses_full_codebook():
    p = panel(tuple(f"{i:06}" for i in range(1012)))
    for rows in [p.features, p.features.filter(pl.col("code") != "000001")]:
        splits = enumerate_splits(replace(p, features=rows), "recent")
        assert ("02", "000005", 2024) in splits[2].prediction_keys.rows()
        assert splits[2].inner == ()
        assert set(splits[2].fit_keys["feature_year"]) == {2023}
