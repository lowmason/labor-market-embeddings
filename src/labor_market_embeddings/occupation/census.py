"""Load pinned Census occupation candidates and report at the survey's observed grain."""

import io
from pathlib import Path

import polars as pl

from .catalog import _verified_bytes

_NATIVE_EDITION = "Census OCC 2018"
_CATEGORY_KEYS = ("native_edition", "native_code")
_SPECIAL_CODES = {"9830", "9920"}
_MAPPING_ROUTES = {"detailed", "broad", "minor", "remainder"}


def load_census(reference_root: Path, config: dict, nodes: pl.DataFrame) -> pl.DataFrame:
    """Return one category per Census code with detailed SOC candidates and source lineage."""
    sources = config["sources"]
    payloads = {}
    for source_id in ("census_workbook", "census_categories", "census_soc_crosswalk"):
        source = sources[source_id]
        if source.get("taxonomy_edition") != _NATIVE_EDITION:
            raise ValueError(f"{source_id} requires the {_NATIVE_EDITION} taxonomy edition")
        payloads[source_id] = _verified_bytes(reference_root / source["path"], source["sha256"])
    if sources["census_soc_crosswalk"].get("target_taxonomy_edition") != "SOC 2018":
        raise ValueError("Census crosswalk requires a known SOC 2018 target edition")

    categories = pl.read_csv(io.BytesIO(payloads["census_categories"]), infer_schema=False).rename(
        {"census_occ": "native_code", "soc_code": "published_soc_reference"}
    )
    edges = pl.read_csv(io.BytesIO(payloads["census_soc_crosswalk"]), infer_schema=False).rename(
        {"census_occ_2018": "native_code", "soc_2018": "soc_code"}
    )
    codes = categories["native_code"]
    valid_codes = codes.str.contains(r"^[0-9]{4}$").fill_null(False).all()
    if codes.n_unique() != categories.height or not valid_codes:
        raise ValueError("Census categories require unique four-digit native codes")
    if set(categories.filter(pl.col("soc_level") == "none")["native_code"]) != _SPECIAL_CODES:
        raise ValueError("Census categories must retain 9830 and 9920 as unmapped special codes")

    detailed = nodes.filter((pl.col("level") == "detailed") & (pl.col("soc_vintage") == 2018))
    if nodes.schema["soc_code"] != pl.String or set(edges["soc_code"]) != set(detailed["soc_code"]):
        raise ValueError("Census crosswalk must reconcile to the detailed SOC 2018 targets")
    if edges.select("native_code", "soc_code").is_duplicated().any():
        raise ValueError("Census crosswalk contains duplicate candidate edges")
    published_levels = dict(categories.select("native_code", "soc_level").iter_rows())
    for code, via in edges.select("native_code", "via").unique().iter_rows():
        if via not in _MAPPING_ROUTES or published_levels.get(code) != via:
            raise ValueError(f"Census crosswalk route {via!r} conflicts with published category {code!r}")
    if set(edges["native_code"]) != set(codes) - _SPECIAL_CODES:
        raise ValueError("Census crosswalk must cover each nonspecial category")

    candidates = edges.group_by("native_code").agg(
        pl.col("soc_code").sort().alias("candidate_soc_codes"),
        pl.col("via").first().alias("mapping_path"),
    )
    return (
        categories.join(candidates, on="native_code", how="left", validate="1:1")
        .with_columns(
            pl.lit(_NATIVE_EDITION).alias("native_edition"),
            pl.col("candidate_soc_codes").fill_null(pl.lit([], dtype=pl.List(pl.String))),
            pl.col("mapping_path").fill_null("none"),
            pl.lit("census_categories").alias("source_id"),
            pl.lit(sources["census_categories"]["release"]).alias("source_release"),
            pl.lit("census_soc_crosswalk").alias("mapping_source_id"),
            pl.lit(sources["census_soc_crosswalk"]["release"]).alias("mapping_release"),
            pl.lit("census_workbook").alias("upstream_source_id"),
            pl.lit(sources["census_workbook"]["release"]).alias("upstream_release"),
        )
        .with_columns(
            pl.when(pl.col("candidate_soc_codes").list.len() == 0)
            .then(pl.lit("special"))
            .when(pl.col("candidate_soc_codes").list.len() == 1)
            .then(pl.lit("exact"))
            .otherwise(pl.lit("ambiguous"))
            .alias("status")
        )
        .drop("soc_level")
        .sort("native_code")
    )


def summarize_mapping_weight(observations: pl.DataFrame, mappings: pl.DataFrame) -> pl.DataFrame:
    """Summarize each observed group, leaving its total weight null if any weight is missing."""
    identifiers = observations["observation_id"]
    if identifiers.null_count() or identifiers.n_unique() != observations.height:
        raise ValueError("Census observation rows require unique nonnull observation_id values")
    # An all-null observed code or edition column can have the Polars Null type.
    observations = observations.with_columns(
        pl.col(key).cast(pl.String)
        for key in _CATEGORY_KEYS
        if observations.schema[key] == pl.Null
    )
    weight = pl.col("weight")
    return (
        observations.join(
            mappings.select(*_CATEGORY_KEYS, "status"), on=_CATEGORY_KEYS, how="left", validate="m:1"
        )
        .with_columns(pl.col("status").fill_null("unresolved"))
        .group_by(*_CATEGORY_KEYS, "status")
        .agg(
            pl.len().alias("observation_count"),
            pl.when(weight.null_count() == 0).then(weight.sum()).alias("weight"),
        )
        .sort(*_CATEGORY_KEYS, "status")
    )


def aggregate_predictions(
    predictions: pl.DataFrame, mappings: pl.DataFrame, *, native_edition: str
) -> pl.DataFrame:
    """Sum detailed SOC probabilities within a disjoint observed Census category."""
    if predictions["observation_id"].null_count():
        raise ValueError("Predictions require nonnull observation_id values")
    if predictions.select("observation_id", "soc_code").is_duplicated().any():
        raise ValueError("Duplicate prediction key (observation_id, soc_code)")
    if not predictions["probability"].is_finite().fill_null(False).all():
        raise ValueError("Prediction probabilities must be nonnull and finite")
    owners = (
        mappings.filter(pl.col("native_edition") == native_edition)
        .select(*_CATEGORY_KEYS, pl.col("candidate_soc_codes").alias("soc_code"))
        .explode("soc_code")
        .drop_nulls("soc_code")
        .unique()
    )
    overlaps = owners.filter(pl.col("soc_code").is_duplicated())["soc_code"].unique().sort().to_list()
    if overlaps:
        raise ValueError(f"Census category overlap in {native_edition!r} for SOC codes: {overlaps}")
    joined = predictions.join(owners, on="soc_code", how="left", validate="m:1")
    unmapped = joined.filter(pl.col("native_code").is_null())["soc_code"].unique().sort().to_list()
    if unmapped:
        raise ValueError(f"Unmapped SOC predictions for {native_edition!r}: {unmapped}")
    return (
        joined.group_by("observation_id", *_CATEGORY_KEYS)
        .agg(pl.col("probability").sum())
        .sort("observation_id", *_CATEGORY_KEYS)
    )
