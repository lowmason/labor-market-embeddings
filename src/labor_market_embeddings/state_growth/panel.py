"""Statewide QCEW observations, origin-available features, and dated outcomes."""

from dataclasses import dataclass
from datetime import date

import polars as pl

from ..growth.panel import _vintage
from .sources import StateInputs

PAIR = ["state", "code"]
KEYS = [*PAIR, "feature_year"]
HIERARCHY = ["sector_code", "ancestor3", "group_code", "ancestor5"]
STATUSES = (
    "absent",
    "suppressed",
    "missing_measures",
    "invalid_measures",
    "observed_zero",
    "positive",
)


@dataclass(frozen=True)
class StudyPanel:
    observations: pl.DataFrame
    features: pl.DataFrame
    targets: pl.DataFrame
    coverage: pl.DataFrame
    state_codes: tuple[str, ...]
    industry_codes: tuple[str, ...]
    release_dates: dict[int, date]


def _observations(inputs, mapping, dates):
    years = pl.DataFrame(
        {
            "year": list(dates),
            "vintage": [_vintage(y) for y in dates],
            "release_date": list(dates.values()),
        }
    )
    states = inputs.states.select(pl.col("state_fips").alias("state"), "division_code")
    universe = years.join(mapping, on="vintage").join(states, how="cross")
    native_key = ["state", "year", "native_code"]
    rows = universe.join(inputs.detail, on=native_key, how="left", validate="1:1")
    if rows.select(*PAIR, "year").n_unique() != rows.height:
        raise ValueError("Duplicate canonical state-industry-year")
    visible = pl.col("agglvl_code").is_not_null() & (
        pl.col("disclosure_code").fill_null("") != "N"
    )
    measures = pl.col("employment", "establishments", "wages")
    return rows.with_columns(
        pl.when(pl.col("agglvl_code").is_null())
        .then(pl.lit("absent"))
        .when(~visible)
        .then(pl.lit("suppressed"))
        .when(pl.any_horizontal(measures.is_null()))
        .then(pl.lit("missing_measures"))
        .when(pl.any_horizontal(measures < 0))
        .then(pl.lit("invalid_measures"))
        .when(pl.any_horizontal(measures == 0))
        .then(pl.lit("observed_zero"))
        .otherwise(pl.lit("positive"))
        .alias("status"),
        (visible & pl.col("employment").is_not_null()).alias("employment_disclosed"),
        (visible & (pl.col("employment") > 0))
        .fill_null(False)
        .alias("employment_positive"),
    )


def _coverage(rows, totals):
    by_state = (
        rows.group_by("state", "year")
        .agg(
            pl.len().alias("possible_pairs"),
            *[
                (pl.col("status") == name).sum().alias(name + "_pairs")
                for name in STATUSES
            ],
            pl.col("employment_disclosed").sum().alias("disclosed_pairs"),
            pl.col("employment")
            .filter(pl.col("employment_disclosed"))
            .sum()
            .alias("disclosed_jobs"),
        )
        .join(
            totals.select("state", "year", pl.col("employment").alias("private_jobs")),
            on=["state", "year"],
            how="left",
            validate="1:1",
        )
    )
    if (
        by_state["private_jobs"].null_count()
        or by_state.filter(
            pl.sum_horizontal([s + "_pairs" for s in STATUSES])
            != pl.col("possible_pairs")
        ).height
    ):
        raise ValueError(
            "Incomplete state-year coverage partition or missing denominator"
        )
    annual = (
        by_state.group_by("year")
        .agg(pl.exclude("state").sum())
        .with_columns(pl.lit(None, dtype=pl.String).alias("state"))
    )
    return (
        pl.concat([by_state, annual.select(by_state.columns)])
        .with_columns(
            (pl.col("private_jobs") - pl.col("disclosed_jobs")).alias("residual_jobs"),
            (100 * pl.col("disclosed_jobs") / pl.col("private_jobs")).alias(
                "private_jobs_coverage_pct"
            ),
        )
        .sort("year", "state")
    )


def _panel(inputs, mapping, dates):
    rows = _observations(inputs, mapping, dates)
    employed = rows.filter(pl.col("employment_positive"))
    current = rows.filter(pl.col("status") == "positive").rename(
        {"year": "feature_year", "release_date": "origin_date"}
    )
    lag = employed.select(
        *PAIR,
        (pl.col("year") + 1).alias("feature_year"),
        pl.col("release_date").alias("lag_date"),
        pl.col("employment").log().alias("lag_log"),
    )
    features = (
        current.join(lag, on=KEYS, validate="1:1")
        .filter(pl.col("lag_date") <= pl.col("origin_date"))
        .join(
            inputs.code_text.select("code", *HIERARCHY),
            on="code",
            validate="m:1",
            how="left",
        )
        .select(
            *KEYS,
            "origin_date",
            "employment",
            (100 * (pl.col("employment").log() - pl.col("lag_log"))).alias(
                "lagged_growth"
            ),
            *[
                pl.col(field).log().alias("log_" + field)
                for field in ("employment", "establishments", "wages")
            ],
            "division_code",
            *HIERARCHY,
        )
        .sort(KEYS)
    )
    if features.select(pl.any_horizontal(pl.col(HIERARCHY).is_null()).any()).item():
        raise ValueError("Missing official hierarchy for a feature row")
    future = employed.select(
        *PAIR,
        (pl.col("year") - 1).alias("feature_year"),
        pl.col("year").alias("target_year"),
        pl.col("release_date").alias("label_date"),
        pl.col("employment").log().alias("next_log"),
    )
    targets = (
        employed.select(
            *PAIR,
            pl.col("year").alias("feature_year"),
            pl.col("employment").log().alias("current_log"),
        )
        .join(future, on=KEYS, validate="1:1")
        .select(
            *KEYS,
            "target_year",
            "label_date",
            (100 * (pl.col("next_log") - pl.col("current_log"))).alias("growth"),
        )
        .sort(KEYS)
    )
    return StudyPanel(
        rows,
        features,
        targets,
        _coverage(rows, inputs.totals),
        tuple(sorted(inputs.states["state_fips"])),
        tuple(sorted(mapping["code"].unique())),
        dates,
    )


def build_panels(inputs: StateInputs) -> dict[str, StudyPanel]:
    """Construct the stable primary frame and the full recent codebook frame."""
    stable = inputs.bridge.rename(
        {"canonical_code": "code", "source_code": "native_code"}
    )
    recent = inputs.code_text.select(
        "code", pl.col("code").alias("native_code"), pl.lit(2022).alias("vintage")
    )
    return {
        "primary": _panel(inputs, stable, inputs.release_dates),
        "recent": _panel(
            inputs, recent, {y: d for y, d in inputs.release_dates.items() if y >= 2022}
        ),
    }
