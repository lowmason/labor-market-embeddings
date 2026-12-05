from datetime import date

import polars as pl
import pytest

from labor_market_embeddings.state_growth.panel import build_panels
from labor_market_embeddings.state_growth.sources import StateInputs
from labor_market_embeddings.state_growth.splits import enumerate_splits


def inputs():
    years = range(2022, 2026)
    codes = ["311111", "311112", "311113", "311114", "311115", "311116"]
    metadata = pl.DataFrame({"code": codes}).with_columns(
        *[
            pl.lit("31").alias(col)
            for col in ("sector_code", "ancestor3", "group_code", "ancestor5")
        ]
    )
    bridge = metadata.select(
        pl.col("code").alias("source_code"),
        pl.col("code").alias("canonical_code"),
        pl.lit("test").alias("source_locator"),
        pl.lit(2022).alias("vintage"),
    )
    detail = (
        pl.DataFrame({"year": years})
        .join(metadata.select(pl.col("code").alias("native_code")), how="cross")
        .with_columns(
            pl.lit("01").alias("state"),
            pl.lit(58).alias("agglvl_code"),
            pl.lit("").alias("disclosure_code"),
            pl.lit(100).alias("employment"),
            pl.lit(10).alias("establishments"),
            pl.lit(1200).alias("wages"),
        )
    )
    totals = detail.unique("year").with_columns(pl.lit(1000).alias("employment"))
    return StateInputs(
        detail,
        totals,
        bridge,
        metadata,
        pl.DataFrame({"state_fips": ["01"], "division_code": ["6"]}),
        {y: date(y + 1, 8, 1) for y in years},
        {},
    )


@pytest.mark.parametrize("future", ["suppressed", "observed_zero"])
def test_future_disclosure_only_changes_score_keys(future):
    from dataclasses import replace

    data = inputs()
    mask = (pl.col("year") == 2025) & (pl.col("native_code") == "311111")
    field, value = (
        ("disclosure_code", "N") if future == "suppressed" else ("employment", 0)
    )
    changed = data.detail.with_columns(
        pl.when(mask).then(pl.lit(value)).otherwise(pl.col(field)).alias(field)
    )
    original, modified = [
        enumerate_splits(build_panels(item)["recent"], "recent")[0]
        for item in (data, replace(data, detail=changed))
    ]
    assert ("01", "311111", 2024) in original.prediction_keys.rows()
    assert modified.prediction_keys.equals(original.prediction_keys)
    assert modified.score_keys.height == original.score_keys.height - 1
    assert ("01", "311111", 2024) not in modified.score_keys.rows()


def test_coverage_partitions_all_statuses_and_aggregates():
    from dataclasses import replace

    data = inputs()
    detail = data.detail.filter(pl.col("native_code") != "311116").with_columns(
        pl.when(pl.col("native_code") == "311112")
        .then(pl.lit("N"))
        .otherwise(pl.lit(""))
        .alias("disclosure_code"),
        pl.when(pl.col("native_code") == "311113")
        .then(0)
        .otherwise(pl.col("employment"))
        .alias("employment"),
        pl.when(pl.col("native_code") == "311114")
        .then(-1)
        .when(pl.col("native_code") == "311115")
        .then(None)
        .otherwise(1)
        .alias("wages"),
    )
    coverage = build_panels(replace(data, detail=detail))["recent"].coverage.filter(
        pl.col("year") == 2024
    )
    for row in coverage.to_dicts():
        assert row["possible_pairs"] == 6
        assert all(
            row[name + "_pairs"] == 1
            for name in [
                "absent",
                "suppressed",
                "invalid_measures",
                "missing_measures",
                "observed_zero",
                "positive",
            ]
        )
        assert (
            row["private_jobs"] - row["disclosed_jobs"] == row["residual_jobs"] == 700
        )
    assert coverage.height == 2


def test_lag_uses_only_employment_and_requires_a_released_year():
    from dataclasses import replace
    from math import log

    data = inputs()
    detail = data.detail.with_columns(
        pl.when(pl.col("year") == 2022)
        .then(0)
        .otherwise(pl.col("wages"))
        .alias("wages"),
        pl.when(pl.col("year") == 2022)
        .then(50)
        .otherwise(pl.col("employment"))
        .alias("employment"),
    )
    data = replace(data, detail=detail)
    recent = build_panels(data)["recent"]
    row = recent.features.filter(pl.col("feature_year") == 2023).row(0, named=True)
    assert row["lagged_growth"] == pytest.approx(100 * log(2))
    assert row["log_wages"] == pytest.approx(log(1200))
    assert recent.targets.filter(pl.col("feature_year") == 2022)["growth"][
        0
    ] == pytest.approx(100 * log(2))
    late = replace(data, release_dates=data.release_dates | {2022: date(2025, 1, 1)})
    assert (
        build_panels(late)["recent"]
        .features.filter(pl.col("feature_year") == 2023)
        .is_empty()
    )
