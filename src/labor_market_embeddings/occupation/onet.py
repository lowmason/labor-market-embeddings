"""Load O*NET-SOC profiles and summarize them on the detailed SOC catalog."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import polars as pl

from .catalog import _verified_bytes

_ARCHIVE_SOURCE = "onet_archive"
_CROSSWALK_SOURCE = "onet_soc_crosswalk"
_NATIVE_EDITION = "O*NET-SOC 2019"

_CONTENT_COLUMNS = {
    "Occupation Data": {
        "O*NET-SOC Code": "native_code",
        "Title": "title",
        "Description": "text",
    },
    "Alternate Titles": {
        "O*NET-SOC Code": "native_code",
        "Alternate Title": "text",
        "Short Title": "short_title",
        "Source(s)": "title_sources",
    },
    "Task Statements": {
        "O*NET-SOC Code": "native_code",
        "Task ID": "task_id",
        "Task": "text",
        "Task Type": "task_type",
        "Incumbents Responding": "incumbents_responding",
        "Date": "date",
        "Domain Source": "domain_source",
    },
    "Tasks to DWAs": {
        "O*NET-SOC Code": "native_code",
        "Task ID": "task_id",
        "DWA ID": "dwa_id",
        "Date": "date",
        "Domain Source": "domain_source",
    },
    "DWA Reference": {
        "Element ID": "element_id",
        "IWA ID": "iwa_id",
        "DWA ID": "dwa_id",
        "DWA Title": "text",
    },
}
_PROFILE_TABLES = ("Work Activities", "Skills", "Knowledge", "Abilities")
_PROFILE_COLUMNS = {
    "O*NET-SOC Code": "native_code",
    "Element ID": "element_id",
    "Element Name": "element_name",
    "Scale ID": "scale_id",
    "Data Value": "native_value",
    "N": "n",
    "Standard Error": "standard_error",
    "Lower CI Bound": "lower_ci_bound",
    "Upper CI Bound": "upper_ci_bound",
    "Recommend Suppress": "recommend_suppress",
    "Not Relevant": "not_relevant",
    "Date": "date",
    "Domain Source": "domain_source",
}
_PROFILE_ID = ["field", "element_id", "scale_id"]
_GROUP = ["soc_code", *_PROFILE_ID]
_MIN_OBSERVED_FOR_SENSITIVITY = 2
_SUMMARY_COLUMNS = [
    *_GROUP,
    "weight_scheme",
    "excluded_child",
    "n_mapped",
    "n_observed",
    "observed_weight",
    "value",
]


def _archive_table(
    db: ZipFile, table: str, columns: dict[str, str], archive: dict
) -> pl.DataFrame:
    member = f"db_{archive['release'].replace('.', '_')}_text/{table}.txt"
    data = pl.read_csv(
        db.read(member), separator="\t", infer_schema=False, quote_char=None
    )
    return (
        data.select(pl.col(source).alias(name) for source, name in columns.items())
        .with_row_index("source_row", offset=2)
        .with_columns(
            pl.lit(table.lower().replace(" ", "_")).alias("field"),
            pl.lit(member).alias("source_member"),
            pl.lit(_ARCHIVE_SOURCE).alias("source_id"),
            pl.lit(archive["release"]).alias("release"),
            pl.lit(archive["taxonomy_edition"]).alias("taxonomy_edition"),
        )
    )


def _load_archive(payload: bytes, archive: dict) -> tuple[pl.DataFrame, pl.DataFrame]:
    with ZipFile(BytesIO(payload)) as db:
        content = pl.concat(
            [
                _archive_table(db, table, columns, archive)
                for table, columns in _CONTENT_COLUMNS.items()
            ],
            how="diagonal",
        )
        profiles = pl.concat(
            [
                _archive_table(db, table, _PROFILE_COLUMNS, archive)
                for table in _PROFILE_TABLES
            ]
        ).with_columns(pl.col("native_value").cast(pl.Float64).alias("value"))
    if profiles.select("native_code", *_PROFILE_ID).is_duplicated().any():
        raise ValueError("O*NET archive has duplicate native profile keys")
    return content, profiles


def _published_mapping(payload: bytes, nodes: pl.DataFrame) -> pl.DataFrame:
    crosswalk = (
        pl.read_csv(payload, infer_schema=False)
        .select(
            pl.col("O*NET-SOC 2019 Code").alias("native_code"),
            pl.col("2018 SOC Code").alias("soc_code"),
        )
        .with_row_index("crosswalk_source_row", offset=2)
    )
    blank_keys = crosswalk.filter(
        pl.col("native_code").str.strip_chars().fill_null("") == ""
    )
    if not blank_keys.is_empty():
        row = blank_keys["crosswalk_source_row"][0]
        raise ValueError(f"O*NET crosswalk has blank native code at source row {row}")
    assignments = crosswalk.unique(
        ["native_code", "soc_code"], keep="first", maintain_order=True
    )
    if assignments["native_code"].is_duplicated().any():
        raise ValueError("O*NET crosswalk has conflicting mappings for a native code")
    detailed_nodes = nodes.filter(pl.col("level") == "detailed").select("soc_code")
    invalid = assignments.join(detailed_nodes, on="soc_code", how="anti")
    if not invalid.is_empty():
        raise ValueError(
            f"O*NET crosswalk maps to non-detailed or unknown SOC: {invalid['soc_code'][0]}"
        )
    return assignments


def load_onet(
    reference_root: Path, config: dict, nodes: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    """Load separately pinned archive and publisher crosswalk using full native codes."""
    sources = config["sources"]
    archive, crosswalk = sources[_ARCHIVE_SOURCE], sources[_CROSSWALK_SOURCE]
    for source_id in (_ARCHIVE_SOURCE, _CROSSWALK_SOURCE):
        if sources[source_id].get("taxonomy_edition") != _NATIVE_EDITION:
            raise ValueError(
                f"{source_id} requires a known {_NATIVE_EDITION} taxonomy edition"
            )
    if crosswalk.get("target_taxonomy_edition") != "SOC 2018":
        raise ValueError(
            "O*NET crosswalk requires SOC 2018 as the target taxonomy edition"
        )

    archive_bytes = _verified_bytes(reference_root / archive["path"], archive["sha256"])
    crosswalk_bytes = _verified_bytes(
        reference_root / crosswalk["path"], crosswalk["sha256"]
    )
    content, profiles = _load_archive(archive_bytes, archive)
    mapping = _published_mapping(crosswalk_bytes, nodes)
    native_codes = (
        pl.concat(
            [
                content.select("native_code"),
                profiles.select("native_code"),
                mapping.select("native_code"),
            ]
        )
        .drop_nulls()
        .unique()
        .sort("native_code")
    )
    mapped = pl.col("soc_code").is_not_null()
    edges = native_codes.join(
        mapping, on="native_code", how="left", maintain_order="left"
    ).with_columns(
        pl.lit(archive["taxonomy_edition"]).alias("taxonomy_edition"),
        pl.lit(crosswalk["target_taxonomy_edition"]).alias("target_taxonomy_edition"),
        pl.lit(_ARCHIVE_SOURCE).alias("archive_source_id"),
        pl.lit(archive["release"]).alias("archive_release"),
        pl.lit(_CROSSWALK_SOURCE).alias("crosswalk_source_id"),
        pl.lit(crosswalk["release"]).alias("crosswalk_release"),
        pl.lit("publisher_crosswalk").alias("mapping_path"),
        pl.when(mapped)
        .then(pl.lit("mapped"))
        .otherwise(pl.lit("unresolved"))
        .alias("status"),
    )
    return edges, content, profiles


def _summarize_group(
    matched: pl.DataFrame, catalog: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame]:
    eligible = (
        pl.col("value").is_finite()
        & (pl.col("recommend_suppress").fill_null("") != "Y")
        & (pl.col("not_relevant").fill_null("") != "Y")
    )
    scored = matched.with_columns(
        pl.when(eligible).then(pl.col("value")).alias("eligible_value")
    )
    totals = scored.group_by(_GROUP).agg(
        pl.col("eligible_value").count().alias("n_observed"),
        pl.col("eligible_value").sum().alias("total"),
    )
    primary = catalog.join(totals, on="soc_code", how="left").with_columns(
        pl.col("n_observed").fill_null(0),
        pl.lit("equal").alias("weight_scheme"),
        pl.lit(None, dtype=pl.String).alias("excluded_child"),
    )
    sensitivity = (
        scored.filter(pl.col("eligible_value").is_not_null())
        .join(primary, on=_GROUP, how="inner")
        .filter(pl.col("n_observed") >= _MIN_OBSERVED_FOR_SENSITIVITY)
        .with_columns(
            pl.lit("leave_one_out").alias("weight_scheme"),
            pl.col("native_code").alias("excluded_child"),
            pl.col("n_mapped") - 1,
            pl.col("n_observed") - 1,
            pl.col("total") - pl.col("eligible_value"),
        )
        .select(primary.columns)
    )
    return primary, sensitivity


def aggregate_profiles(
    edges: pl.DataFrame, profiles: pl.DataFrame, detailed_codes: tuple[str, ...]
) -> pl.DataFrame:
    """Summarize each field, element and scale using the mapped children as the base population.

    In sensitivity rows both counts describe the population after the named child
    is removed. A null field, element and scale marks a SOC with no profile rows.
    """
    catalog = pl.DataFrame({"soc_code": detailed_codes}, schema={"soc_code": pl.String})
    children = (
        edges.select("native_code", "soc_code")
        .join(catalog, on="soc_code", how="semi")
        .unique()
    )
    counts = children.group_by("soc_code").len(name="n_mapped")
    catalog = catalog.join(counts, on="soc_code", how="left").with_columns(
        pl.col("n_mapped").fill_null(0)
    )
    matched = profiles.select(
        "native_code", *_PROFILE_ID, "value", "recommend_suppress", "not_relevant"
    ).join(children, on="native_code", how="inner", validate="m:1")
    primary, sensitivity = _summarize_group(matched, catalog)
    return (
        pl.concat([primary, sensitivity])
        .with_columns(
            pl.when(pl.col("n_mapped") > 0)
            .then(pl.col("n_observed") / pl.col("n_mapped"))
            .otherwise(0.0)
            .alias("observed_weight"),
            pl.when(pl.col("n_observed") > 0)
            .then(pl.col("total") / pl.col("n_observed"))
            .alias("value"),
        )
        .select(_SUMMARY_COLUMNS)
        .sort([*_GROUP, "weight_scheme", "excluded_child"])
    )
