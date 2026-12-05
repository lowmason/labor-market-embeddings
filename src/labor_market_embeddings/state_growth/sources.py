"""Authenticate statewide QCEW inputs and project private annual cells."""

import json
import re
from dataclasses import dataclass
from datetime import date
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo

import polars as pl

CATALOG_SHA256 = "e9e3cc04cf0bb1391f39e0a39a10cb1eadf0e58678bd4b6b03d78f35ddcdb34e"
YEARS = tuple(range(2012, 2026))
DETAIL_LEVEL = 58
TOTAL_LEVEL = 51
PRIVATE_OWNERSHIP = 5
ALL_SIZES = 0
ROW_IDENTITY = {"area_fips": pl.String, "year": pl.Int64, "qtr": pl.String}
QCEW_COLUMNS = {
    **ROW_IDENTITY,
    "own_code": pl.Int64,
    "industry_code": pl.String,
    "agglvl_code": pl.Int64,
    "size_code": pl.Int64,
    "disclosure_code": pl.String,
    "annual_avg_estabs_count": pl.Int64,
    "annual_avg_emplvl": pl.Int64,
    "total_annual_wages": pl.Int64,
}


@dataclass(frozen=True)
class StateInputs:
    """Projected observations and provenance for the pinned statewide frame."""

    detail: pl.DataFrame
    totals: pl.DataFrame
    bridge: pl.DataFrame
    code_text: pl.DataFrame
    states: pl.DataFrame
    release_dates: dict[int, date]
    identities: dict[str, str]


def _verify_bytes(content: bytes, expected: str, label: str) -> bytes:
    if sha256(content).hexdigest() != expected:
        raise ValueError(f"SHA-256 verification failed for {label}")
    return content


def _annual_members(zipped: ZipFile, year: int, areas: tuple[str, ...]) -> dict[str, ZipInfo]:
    filename = re.compile(rf"{year}\.annual ([A-Za-z0-9]{{5}})(?: .+)?\.csv")
    members = {}
    for member in zipped.infolist():
        match = filename.fullmatch(PurePosixPath(member.filename).name)
        if member.is_dir() or match is None or match[1] not in areas:
            continue
        area = match[1]
        if area in members:
            raise ValueError(f"Duplicate annual ZIP member for {year} {area}")
        members[area] = member
    if missing := set(areas) - members.keys():
        raise ValueError(f"Missing annual ZIP members for {year}: {sorted(missing)}")
    return members


def _read_annual_rows(
    content: bytes, area: str, year: int, columns: dict[str, pl.DataType]
) -> pl.DataFrame:
    rows = pl.read_csv(content, columns=list(columns), schema_overrides=columns)
    matching_identity = (
        (pl.col("area_fips") == area) & (pl.col("year") == year) & (pl.col("qtr") == "A")
    )
    if rows.is_empty() or not rows.select(matching_identity.fill_null(False).all()).item():
        raise ValueError(f"Invalid annual row identity for {year} {area}")
    return rows


def _private_cells(content: bytes, state: str, year: int) -> pl.DataFrame:
    rows = _read_annual_rows(content, f"{state}000", year, QCEW_COLUMNS)
    return rows.filter(
        (pl.col("own_code") == PRIVATE_OWNERSHIP)
        & (pl.col("size_code") == ALL_SIZES)
        & pl.col("agglvl_code").is_in([TOTAL_LEVEL, DETAIL_LEVEL])
    ).select(
        pl.lit(state).alias("state"),
        pl.col("industry_code").alias("native_code"),
        "year",
        "agglvl_code",
        "disclosure_code",
        pl.col("annual_avg_emplvl").alias("employment"),
        pl.col("annual_avg_estabs_count").alias("establishments"),
        pl.col("total_annual_wages").alias("wages"),
    )


def _project_members(
    zipped: ZipFile, year: int, states: tuple[str, ...], national_sha256: str
) -> tuple[pl.DataFrame, pl.DataFrame]:
    if not states or len(set(states)) != len(states):
        raise ValueError("Expected a nonempty list of unique state FIPS codes")
    areas = tuple(f"{state}000" for state in states)
    members = _annual_members(zipped, year, (*areas, "US000"))
    national = _verify_bytes(zipped.read(members["US000"]), national_sha256, f"{year} US000")
    _read_annual_rows(national, "US000", year, ROW_IDENTITY)
    cells = pl.concat(
        [
            _private_cells(zipped.read(members[area]), state, year)
            for state, area in zip(states, areas, strict=True)
        ]
    )
    native_key = ["state", "year", "agglvl_code", "native_code"]
    if cells.select(native_key).n_unique() != cells.height:
        raise ValueError(f"Duplicate statewide QCEW source key in {year}")
    disclosed = pl.col("disclosure_code").fill_null("").is_in(["", " "])
    suppressed = (pl.col("disclosure_code") == "N").fill_null(False)
    if not cells.filter(~(disclosed | suppressed)).is_empty():
        raise ValueError(f"Invalid statewide QCEW disclosure code in {year}")
    totals = cells.filter(pl.col("agglvl_code") == TOTAL_LEVEL)
    valid_totals = totals.filter(
        disclosed & (pl.col("native_code") == "10") & (pl.col("employment") > 0)
    )
    if totals.height != len(states) or set(valid_totals["state"]) != set(states):
        raise ValueError(f"Expected one disclosed positive level-51 total per state in {year}")
    detail = cells.filter(
        (pl.col("agglvl_code") == DETAIL_LEVEL)
        & pl.col("native_code").str.contains(r"^[0-9]{6}$")
    )
    return detail, totals


def project_annual(
    archive: Path, year: int, states: tuple[str, ...], national_sha256: str
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Project one annual ZIP for the given two-character state FIPS codes."""
    with ZipFile(archive) as zipped:
        return _project_members(zipped, year, states, national_sha256)


def _release_dates(records: list[dict]) -> dict[int, date]:
    if len(records) != len(YEARS) or {record["year"] for record in records} != set(YEARS):
        raise ValueError("Expected one statewide annual archive for each year from 2012 to 2025")
    dates = {}
    for record in records:
        year = record["year"]
        expected_url = f"https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_by_area.zip"
        if record["url"] != expected_url:
            raise ValueError(f"Unexpected QCEW archive authority or path for {year}")
        release = date.fromisoformat(record["released_on"])
        if release.year != year + 1:
            raise ValueError(f"Invalid QCEW annual release date for {year}")
        dates[year] = release
    return dates


def _load_stage1(
    stage1: Path, digest: str
) -> tuple[pl.DataFrame, pl.DataFrame, dict[str, str]]:
    receipt = json.loads(_verify_bytes(stage1.read_bytes(), digest, str(stage1)))
    if receipt["stage"] != "qualification" or receipt["blocked_reason"] is not None:
        raise ValueError(f"Expected successful Stage 1 qualification at {stage1}")
    tables = []
    identities = {}
    for key in ("stable_bridge", "code_text"):
        record = receipt["tables"][key]
        filename = record["path"]
        if filename != f"{key}.parquet":
            raise ValueError(f"Invalid Stage 1 table path for {key}: {filename!r}")
        table = stage1.parent / filename
        content = _verify_bytes(table.read_bytes(), record["sha256"], str(table))
        tables.append(pl.read_parquet(content))
        identities[f"{key}_sha256"] = record["sha256"]
    bridge, code_text = tables
    return bridge, code_text, identities


def _load_states(state_reference: Path, digest: str, state_fips: tuple[str, ...]) -> pl.DataFrame:
    content = _verify_bytes(state_reference.read_bytes(), digest, str(state_reference))
    states = (
        pl.read_csv(content, schema_overrides={"state_fips": pl.String})
        .filter(pl.col("entity_type").is_in(["state", "district"]))
        .sort("state_fips")
    )
    if tuple(states["state_fips"]) != state_fips:
        raise ValueError("State reference does not match the pinned jurisdiction list")
    return states


def load_inputs(catalog: Path, archives: Path, stage1: Path, state_reference: Path) -> StateInputs:
    """Authenticate the frozen retrospective inputs before returning their frames."""
    receipt = json.loads(_verify_bytes(catalog.read_bytes(), CATALOG_SHA256, str(catalog)))
    records = receipt["source_archives"]
    release_dates = _release_dates(records)
    state_fips = tuple(receipt["state_fips"])
    identities = {
        "catalog_sha256": CATALOG_SHA256,
        "stage_1_qualification_sha256": receipt["stage_1_qualification_sha256"],
        "state_reference_sha256": receipt["state_reference_sha256"],
    }
    details, totals = [], []
    for record in sorted(records, key=lambda record: record["year"]):
        year = record["year"]
        path = archives / f"{year}.zip"
        archive_digest = record["sha256"]
        national_digest = record["national_member_sha256"]
        with path.open("rb") as archive:
            if file_digest(archive, "sha256").hexdigest() != archive_digest:
                raise ValueError(f"SHA-256 verification failed for {path}")
            with ZipFile(archive) as zipped:
                detail, total = _project_members(zipped, year, state_fips, national_digest)
        details.append(detail)
        totals.append(total)
        identities[f"archive_{year}_sha256"] = archive_digest
        identities[f"national_member_{year}_sha256"] = national_digest

    bridge, code_text, table_identities = _load_stage1(
        stage1, identities["stage_1_qualification_sha256"]
    )
    states = _load_states(state_reference, identities["state_reference_sha256"], state_fips)
    return StateInputs(
        pl.concat(details),
        pl.concat(totals),
        bridge,
        code_text,
        states,
        release_dates,
        identities | table_identities,
    )
