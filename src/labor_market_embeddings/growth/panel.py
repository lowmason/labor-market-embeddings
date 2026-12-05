"""Qualify national private QCEW observations on the common NAICS 2022 frame."""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log

import polars as pl

from .naics import BridgeResult, NaicsData
from .sources import VerifiedInputs

_YEARS = range(2012, 2026)
_RECENT_YEARS = range(2022, 2026)
_TOTAL, _SECTOR, _PARENT, _DETAIL = 11, 14, 17, 18
_ANCESTORS = ("sector_code", "ancestor3", "group_code", "ancestor5")
# BLS defines separate residential and nonresidential cells for these groups.
# https://www.bls.gov/cew/additional-resources/bls-and-qcew-naics-differences.htm
_TRADE_GROUPS = frozenset("""
    23811 23812 23813 23814 23815 23816 23817 23819 23821 23822 23829
    23831 23832 23833 23834 23835 23839 23891 23899
""".split())
_ESTABLISHMENT_COUNT = "annual_avg_estabs_count"
_LEGACY_ESTABLISHMENT_COUNT = "annual_avg_estabs"
_SOURCE_FIELDS = {
    "area_fips": pl.String,
    "own_code": pl.Int64,
    "size_code": pl.Int64,
    "industry_code": pl.String,
    "agglvl_code": pl.Int64,
    "year": pl.Int64,
    "qtr": pl.String,
    "disclosure_code": pl.String,
    "annual_avg_emplvl": pl.Int64,
    "total_annual_wages": pl.Int64,
}
_KEY = {"code": pl.String, "feature_year": pl.Int64}
_FEATURES = {
    **_KEY,
    "employment_t": pl.Int64,
    **dict.fromkeys(("lagged_growth", "log_employment", "log_establishments", "log_wages"), pl.Float64),
    **dict.fromkeys(_ANCESTORS, pl.String),
    "origin_date": pl.Date,
    "source_code": pl.String,
    "source_level": pl.Int64,
}
_TARGETS = {
    **_KEY,
    "target_year": pl.Int64,
    "target_available_date": pl.Date,
    "growth": pl.Float64,
}


@dataclass(frozen=True)
class Panel:
    features: pl.DataFrame
    targets: pl.DataFrame


@dataclass(frozen=True)
class StudyPanels:
    primary: Panel
    recent: Panel
    coverage: pl.DataFrame
    reconciliation: pl.DataFrame
    observations: pl.DataFrame

    @property
    def scoring_blocked(self) -> bool:
        """Tell the qualification consumer whether a published year failed reconciliation."""
        return bool(self.reconciliation["reconciliation_failed"].any())


@dataclass(frozen=True)
class _Observation:
    code: str
    level: int
    suppressed: bool
    employment: int | None
    establishments: int | None
    wages: int | None

    @property
    def disclosed(self) -> bool:
        return not self.suppressed and self.employment is not None and self.wages is not None

    @property
    def employed(self) -> bool:
        return (
            not self.suppressed and self.employment is not None and self.employment > 0
            and (self.level != _PARENT or self.disclosed)
        )


_Cells = dict[tuple[int, str], _Observation]
_Observations = dict[str, _Observation | None]
_IndustryMap = dict[int, dict[str, str]]
_Lineages = dict[str, tuple[str, str, str, str]]


def _vintage(year: int) -> int:
    if year < 2017:
        return 2012
    return 2017 if year < 2022 else 2022


def _read_year(inputs: VerifiedInputs, year: int) -> _Cells | None:
    try:
        path = inputs.file(f"qcew_{year}")
    except KeyError:
        return None
    with path.open(encoding="utf-8-sig", newline="") as source:
        header = next(csv.reader(source), ())
    establishment_count = _ESTABLISHMENT_COUNT
    if establishment_count not in header and _LEGACY_ESTABLISHMENT_COUNT in header:
        establishment_count = _LEGACY_ESTABLISHMENT_COUNT
    fields = _SOURCE_FIELDS | {establishment_count: pl.Int64}
    raw = pl.read_csv(path, columns=list(fields), schema_overrides=fields)
    rows = raw.filter(
        (pl.col("area_fips") == "US000") & (pl.col("own_code") == 5) & (pl.col("size_code") == 0)
        & pl.col("agglvl_code").is_between(_TOTAL, _DETAIL)
    )
    if rows.filter((pl.col("year") != year) | (pl.col("qtr") != "A")).height:
        raise ValueError(f"Unexpected QCEW year or quarter in {path}")
    cells = {}
    for row in rows.iter_rows(named=True):
        level, code = row["agglvl_code"], row["industry_code"]
        if (level, code) in cells:
            raise ValueError(f"Duplicate QCEW source cell: {year}, {code}, level {level}")
        cells[level, code] = _Observation(
            code, level, bool(row["disclosure_code"]), row["annual_avg_emplvl"],
            row[establishment_count], row["total_annual_wages"],
        )
    return cells


def _trade_parent(
    code: str, parent: str | None, children: Counter[str], cells: _Cells,
) -> _Observation | None:
    if parent is None or parent not in _TRADE_GROUPS or code != parent + "0" or children[parent] != 1:
        return None
    if not all((_DETAIL, parent + suffix) in cells for suffix in ("1", "2")):
        return None
    return cells.get((_PARENT, parent))


def _annual_observations(
    year: int, cells: _Cells, leaves: dict[int, dict[str, str | None]],
) -> _Observations:
    parents = leaves.get(_vintage(year), {})
    children = Counter(parent for parent in parents.values() if parent is not None)
    return {
        code: cells.get((_DETAIL, code)) or _trade_parent(code, parent, children, cells)
        for code, parent in parents.items()
    }


def _reason(row: _Observation | None) -> str:
    if row is None:
        return "missing"
    if row.suppressed:
        return "suppressed"
    measures = (row.employment, row.establishments, row.wages)
    if None in measures:
        return "missing"
    if min(measures) < 0:
        return "invalid"
    if 0 in measures:
        return "observed_zero"
    return "eligible"


def _panel(
    inputs: VerifiedInputs,
    years: range,
    observations: dict[int, _Observations],
    mappings: _IndustryMap,
    ancestors: _Lineages,
) -> Panel:
    matched = {
        (canonical, year): observations[year][native]
        for year in years
        for native, canonical in mappings.get(_vintage(year), {}).items()
    }
    features, targets = [], []
    for (code, year), current in sorted(matched.items()):
        previous = matched.get((code, year - 1))
        origin = inputs.release_date(year)
        previous_release = inputs.release_date(year - 1)
        lag_available = previous_release is not None and origin is not None and previous_release <= origin
        if _reason(current) != "eligible" or previous is None or not previous.employed or not lag_available:
            continue
        employment = log(current.employment)
        features.append((
            code, year, current.employment, 100 * (employment - log(previous.employment)),
            employment, log(current.establishments), log(current.wages), *ancestors[code], origin,
            current.code, current.level,
        ))
        future = matched.get((code, year + 1))
        release = inputs.release_date(year + 1)
        if future is not None and future.employed and release is not None:
            targets.append((code, year, year + 1, release, 100 * (log(future.employment) - employment)))
    return Panel(
        pl.DataFrame(features, schema=_FEATURES, orient="row"),
        pl.DataFrame(targets, schema=_TARGETS, orient="row"),
    )


def _raw_detail(
    cells: _Cells, leaves: dict[str, str | None], observations: _Observations,
) -> tuple[dict[str, _Observation], set[str]]:
    detail = {code: cell for (level, code), cell in cells.items() if level == _DETAIL}
    contradictions = set()
    for parent in _TRADE_GROUPS:
        direct_code = parent + "0"
        split_codes = (parent + "1", parent + "2")
        # A synthetic suffix is a distinct BLS cell only if Census does not assign it here.
        if any(code in leaves for code in split_codes):
            continue
        direct = detail.get(direct_code)
        split = [detail[code] for code in split_codes if code in detail]
        split_complete = len(split) == 2 and all(row.disclosed for row in split)
        direct_complete = direct is not None and direct.disclosed
        if split_complete or (not direct_complete and len(split) == 2):
            detail.pop(direct_code, None)
            comparison = direct if direct_complete else observations.get(direct_code)
            if split_complete and comparison is not None and comparison.disclosed:
                employment_gap = comparison.employment - sum(row.employment for row in split)
                wage_gap = comparison.wages - sum(row.wages for row in split)
                if abs(employment_gap) > 0.5 * (len(split) + 1) or wage_gap != 0:
                    contradictions.add(direct_code)
        elif direct_complete:
            for code in split_codes:
                detail.pop(code, None)
        elif split:
            detail.pop(direct_code, None)
    return detail, contradictions


def _sector_for_code(code: str, sectors: dict[str, str]) -> str:
    if code in sectors:
        return sectors[code]
    prefix = code[:2]
    return {
        "31": "31-33", "32": "31-33", "33": "31-33",
        "44": "44-45", "45": "44-45", "48": "48-49", "49": "48-49",
    }.get(prefix, prefix)


def _contradictory_sectors(
    cells: _Cells, disclosed: dict[str, _Observation], missing: set[str], sectors: dict[str, str],
) -> set[str]:
    detail_by_sector = defaultdict(list)
    for code, row in disclosed.items():
        detail_by_sector[_sector_for_code(code, sectors)].append(row)
    partial_sectors = {_sector_for_code(code, sectors) for code in missing}
    contradictions = set()
    for (level, sector), total in cells.items():
        if level != _SECTOR or not total.disclosed:
            continue
        detail = detail_by_sector[sector]
        employment_gap = total.employment - sum(row.employment for row in detail)
        wage_gap = total.wages - sum(row.wages for row in detail)
        allowance = 0.5 * (len(detail) + 1)
        if sector in partial_sectors:
            contradiction = employment_gap < -allowance or wage_gap < 0
        else:
            contradiction = abs(employment_gap) > allowance or wage_gap != 0
        if contradiction:
            contradictions.add(sector)
    return contradictions


def _reconcile(
    year: int,
    cells: _Cells | None,
    observations: _Observations,
    leaves: dict[str, str | None],
    primary: dict[str, str],
    sectors: dict[str, str],
) -> dict:
    total = (cells or {}).get((_TOTAL, "10"))
    detail, contradictory_trades = _raw_detail(cells or {}, leaves, observations)
    disclosed = {code: row for code, row in detail.items() if row.disclosed}
    covered = {
        row.code: row for code, row in observations.items()
        if code in primary and row is not None and row.disclosed
    }
    # Assign published native cells to the covered scope of a selected specialty trade parent
    # independently of the number of rows entering the raw national sum.
    accepted_scope = set(covered)
    for row in covered.values():
        group = row.code[:5]
        if group in _TRADE_GROUPS and row.code in (group, group + "0"):
            accepted_scope.update(code for code in (group + "1", group + "2") if code not in leaves)
    excluded = [row for code, row in disclosed.items() if code not in accepted_scope]
    missing = {code for code in detail if code not in disclosed}
    for code, row in observations.items():
        if row is None or not row.disclosed:
            # A withheld direct row can coexist with disclosed BLS children in the raw comparison.
            if code[:5] in _TRADE_GROUPS and all(
                child in disclosed and child not in leaves for child in (code[:5] + "1", code[:5] + "2")
            ) and code == code[:5] + "0":
                continue
            missing.add(code)
    contradictory_sectors = _contradictory_sectors(cells or {}, disclosed, missing, sectors)
    raw_employment = sum(row.employment for row in disclosed.values())
    raw_wages = sum(row.wages for row in disclosed.values())
    usable_total = total is not None and total.disclosed
    allowance = 0.5 * (len(disclosed) + 1) if usable_total else None
    employment_gap = total.employment - raw_employment if usable_total else None
    wage_gap = total.wages - raw_wages if usable_total else None
    missing_employment = max(0, employment_gap) if usable_total and missing else 0
    missing_wages = max(0, wage_gap) if usable_total and missing else 0
    employment_rounding = (
        employment_gap if allowance is not None and abs(employment_gap) <= allowance
        and (not missing or employment_gap < 0) else 0
    )
    unexplained_employment = employment_gap - missing_employment - employment_rounding if usable_total else None
    unexplained_wages = wage_gap - missing_wages if usable_total else None
    failed = cells is not None and (
        not usable_total or unexplained_employment != 0 or unexplained_wages != 0
        or bool(contradictory_trades) or bool(contradictory_sectors)
        or any(row.employment < 0 or row.wages < 0 for row in disclosed.values())
    )
    status = "reconciled"
    if cells is None:
        status = "source_missing"
    elif failed:
        status = "failed"
    elif missing:
        status = "partial"
    return {
        "year": year,
        "vintage": _vintage(year),
        "published_employment": total.employment if usable_total else None,
        "published_wages": total.wages if usable_total else None,
        "raw_disclosed_employment": raw_employment,
        "raw_disclosed_wages": raw_wages,
        "primary_disclosed_employment": sum(row.employment for row in covered.values()),
        "primary_disclosed_wages": sum(row.wages for row in covered.values()),
        "excluded_employment": sum(row.employment for row in excluded),
        "excluded_wages": sum(row.wages for row in excluded),
        "raw_covered_employment": raw_employment - sum(row.employment for row in excluded),
        "raw_covered_wages": raw_wages - sum(row.wages for row in excluded),
        "missing_employment": missing_employment if usable_total else None,
        "missing_wages": missing_wages if usable_total else None,
        "unexplained_employment": unexplained_employment,
        "unexplained_wages": unexplained_wages,
        "independently_rounded_detail_rows": len(disclosed),
        "employment_rounding_allowance": allowance,
        "employment_rounding": employment_rounding if usable_total else None,
        "unavailable_mass": bool(missing) or not usable_total,
        "reconciliation_failed": failed,
        "status": status,
        "missing_codes": "|".join(sorted(missing)),
        "excluded_codes": "|".join(sorted(row.code for row in excluded)),
        "raw_codes": "|".join(sorted(detail)),
        "contradictory_sectors": "|".join(sorted(contradictory_sectors)),
        "contradictory_trade_codes": "|".join(sorted(contradictory_trades)),
    }


def _coverage_cells(
    name, panel, years, cells_by_year, observations, mappings, leaf_sectors, primary_mapping,
):
    features = set(panel.features.select(*_KEY).iter_rows())
    targets = set(panel.targets.select(*_KEY).iter_rows())
    for year in years:
        cells = cells_by_year[year] or {}
        vintage = _vintage(year)
        mapping = mappings.get(vintage, {})
        for native, row in observations[year].items():
            canonical = mapping.get(native)
            sector = leaf_sectors[vintage, native]
            denominator = cells.get((_SECTOR, sector))
            entered = (canonical, year) in features and (canonical, year - 1) not in features
            exited = (canonical, year) not in features and (canonical, year - 1) in features
            yield {
                "panel": name,
                "year": year,
                "sector_code": sector,
                "native_code": native,
                "code": canonical,
                "source_code": row.code if row else None,
                "source_level": row.level if row else None,
                "reason": _reason(row) if canonical else "excluded",
                "availability_reason": _reason(row),
                "feature_eligible": (canonical, year) in features,
                "entered_feature_eligibility": entered,
                "exited_feature_eligibility": exited,
                "stable_cohort": native in primary_mapping[vintage],
                "target_available": (canonical, year) in targets,
                "disclosed_employment": row.employment if row and not row.suppressed else None,
                "denominator_employment": denominator.employment if denominator and not denominator.suppressed else None,
            }


def _coverage(observations: pl.DataFrame) -> pl.DataFrame:
    return observations.group_by("panel", "year", "sector_code", "reason").agg(
        pl.len().alias("industry_count"),
        (pl.col("reason") == "eligible").sum().alias("eligible_count"),
        (pl.col("availability_reason") == "missing").sum().alias("missing_count"),
        pl.col("feature_eligible").sum().alias("feature_count"),
        (pl.col("feature_eligible") & pl.col("stable_cohort")).sum().alias("stable_feature_count"),
        pl.col("entered_feature_eligibility").sum().alias("entered_feature_count"),
        pl.col("exited_feature_eligibility").sum().alias("exited_feature_count"),
        pl.col("target_available").sum().alias("target_count"),
        pl.col("disclosed_employment").sum(),
        pl.col("denominator_employment").drop_nulls().first(),
        (pl.col("disclosed_employment").is_null().any()
         | pl.col("denominator_employment").is_null().any()).alias("unavailable_mass"),
    ).with_columns(
        pl.lit("published_national_private_sector").alias("denominator_scope"),
        pl.when(pl.col("denominator_employment") > 0)
        .then(pl.col("disclosed_employment") / pl.col("denominator_employment"))
        .alias("disclosed_employment_share"),
    ).sort("panel", "year", "sector_code", "reason")


def build_panels(inputs: VerifiedInputs, naics: NaicsData, bridge: BridgeResult) -> StudyPanels:
    """Build annual qualification diagnostics and separate feature and target tables."""
    leaves = defaultdict(dict)
    leaf_sectors = {}
    ancestors = {}
    for vintage, code, parent in naics.nodes.filter(pl.col("level") == 6).select(
        "vintage", "code", "parent_code"
    ).iter_rows():
        if not code.isascii() or not code.isdecimal() or len(code) != 6 or code == "999999":
            continue
        if code in leaves[vintage]:
            raise ValueError(f"Duplicate Census identity: {vintage}, {code}")
        leaves[vintage][code] = parent
        lineage = naics.ancestor_codes(code, vintage)
        leaf_sectors[vintage, code] = lineage[0]
        if vintage == 2022:
            ancestors[code] = lineage

    primary_mapping = defaultdict(dict)
    for vintage, native, canonical in bridge.accepted.select("vintage", "source_code", "canonical_code").iter_rows():
        mapping = primary_mapping[vintage]
        if native not in leaves[vintage] or canonical not in ancestors or native in mapping:
            raise ValueError(f"Unresolved NAICS bridge identity: {vintage}, {native}, {canonical}")
        mapping[native] = canonical
    for vintage, mapping in primary_mapping.items():
        if len(set(mapping.values())) != len(mapping):
            raise ValueError(f"Non-unique NAICS bridge destination in {vintage}")

    cells = {year: _read_year(inputs, year) for year in _YEARS}
    observations = {year: _annual_observations(year, cells[year] or {}, leaves) for year in _YEARS}
    reconciliation = [
        _reconcile(
            year, cells[year], observations[year], leaves[_vintage(year)], primary_mapping[_vintage(year)],
            {code: leaf_sectors[_vintage(year), code] for code in observations[year]},
        )
        for year in _YEARS
    ]
    recent_mapping = {2022: {code: code for code in ancestors}}
    primary = _panel(inputs, _YEARS, observations, primary_mapping, ancestors)
    recent = _panel(inputs, _RECENT_YEARS, observations, recent_mapping, ancestors)
    coverage_cells = pl.DataFrame(
        [
            *_coverage_cells(
                "primary", primary, _YEARS, cells, observations, primary_mapping, leaf_sectors, primary_mapping,
            ),
            *_coverage_cells(
                "recent", recent, _RECENT_YEARS, cells, observations, recent_mapping, leaf_sectors, primary_mapping,
            ),
        ],
        schema={
            **dict.fromkeys(("panel", "sector_code", "native_code", "code", "source_code",
                             "reason", "availability_reason"), pl.String),
            **dict.fromkeys(("year", "source_level", "disclosed_employment", "denominator_employment"), pl.Int64),
            **dict.fromkeys((
                "feature_eligible", "entered_feature_eligibility", "exited_feature_eligibility", "stable_cohort",
                "target_available",
            ), pl.Boolean),
        },
    ).sort("panel", "year", "native_code")
    return StudyPanels(primary, recent, _coverage(coverage_cells), pl.DataFrame(reconciliation), coverage_cells)
