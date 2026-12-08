"""Read official Census NAICS metadata and certify stable six-digit scope."""

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import fastexcel
import polars as pl

from .sources import ScopeRuling, VerifiedInputs

VINTAGES = (2012, 2017, 2022)
REVISIONS = tuple(zip(VINTAGES, VINTAGES[1:]))
CENSUS_HEADER_ROW = 2

_NODE_SCHEMA = {
    "vintage": pl.Int64,
    "code": pl.String,
    "level": pl.Int64,
    "title": pl.String,
    "parent_code": pl.String,
    "change_indicator": pl.String,
    "source_locator": pl.String,
}
_ANCESTOR_SCHEMA = dict.fromkeys(("sector_code", "ancestor3", "group_code", "ancestor5"), pl.String)
_LINK_SCHEMA = {
    "from_vintage": pl.Int64,
    "from_code": pl.String,
    "to_vintage": pl.Int64,
    "to_code": pl.String,
    "coverage": pl.String,
    "source_locator": pl.String,
    "from_qualifier": pl.String,
    "to_qualifier": pl.String,
}
_TEXT_SCHEMA = {"code": pl.String, "title": pl.String, "definition": pl.String} | _ANCESTOR_SCHEMA
_PHRASE_SCHEMA = dict.fromkeys(("code", "text", "kind", "source_locator"), pl.String)
_ACCEPTED_SCHEMA = {
    "vintage": pl.Int64,
    "source_code": pl.String,
    "canonical_code": pl.String,
    "source_locator": pl.String,
}
_EXCLUDED_SCHEMA = {"vintage": pl.Int64, "source_code": pl.String, "reason": pl.String}

_DETAILED = re.compile(r"[0-9]{6}")
_STRUCTURE_CODE = re.compile(r"(?:[0-9]{2,6}|[0-9]{2}-[0-9]{2})")
_CONCORDANCE_CODE = re.compile(r"(.*?)([0-9]{6})([^0-9]*)")
_PARTIAL = re.compile(r"^(?:\(\s*)?(?:part\b|pt\b|partial\b)", re.IGNORECASE)
_PARTIAL_SUFFIX = re.compile(r"\(\s*(?:part|pt\.?|partial)\s*\)$", re.IGNORECASE)
_DESCRIPTION_HEADING = re.compile(
    r"^\s*(Illustrative Examples|Cross[- ]References|Exclusions|Index Entries)\s*:\s*",
    re.IGNORECASE,
)


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


@dataclass(frozen=True)
class NaicsData:
    nodes: pl.DataFrame
    links: pl.DataFrame
    code_text: pl.DataFrame
    phrases: pl.DataFrame

    def ancestor_codes(self, code: str, vintage: int) -> tuple[str, str, str, str]:
        """Return the official sector, subsector, group and five-digit parent."""
        nodes = self.nodes.filter((pl.col("vintage") == vintage) & (pl.col("code") == code))
        if nodes.height != 1 or nodes.item(0, "level") != 6:
            raise KeyError(f"No detailed NAICS code {code!r} in {vintage}")
        if set(_ANCESTOR_SCHEMA).issubset(nodes.columns):
            return nodes.select(*_ANCESTOR_SCHEMA).row(0)
        parents = dict(
            self.nodes.filter(pl.col("vintage") == vintage).select("code", "parent_code").rows()
        )
        return _ancestors(code, parents)


@dataclass(frozen=True)
class BridgeResult:
    accepted: pl.DataFrame
    excluded: pl.DataFrame


def _sheet(
    path: Path, sheet: str | int, header_row: int, *, content: bytes | None = None
) -> tuple[pl.DataFrame, str]:
    workbook = fastexcel.read_excel(path if content is None else content)
    name = workbook.sheet_names[sheet] if isinstance(sheet, int) else sheet
    records = workbook.load_sheet(sheet, header_row=header_row, dtypes="string").to_polars()
    return records, f"{path.name}:{name}"


def _ancestors(code: str, parents: dict[str, str | None]) -> tuple[str, str, str, str]:
    lineage = []
    for _ in _ANCESTOR_SCHEMA:
        code = parents.get(code)
        if code is None:
            raise ValueError("Incomplete NAICS hierarchy for detailed industry")
        lineage.append(code)
    return tuple(reversed(lineage))


def _read_structure(
    path: Path, vintage: int, *, sheet_name: str | int = 0, content: bytes | None = None
) -> pl.DataFrame:
    sheet, locator = _sheet(path, sheet_name, CENSUS_HEADER_ROW, content=content)
    records = sheet.select("Change Indicator", f"{vintage} NAICS Code", f"{vintage} NAICS Title")
    parents = {}
    ancestors_by_level = {}
    rows = []
    for row_number, (indicator, code, title) in enumerate(records.iter_rows(), CENSUS_HEADER_ROW + 2):
        code = _clean(code)
        title = _clean(title)
        if not code and not title and not indicator:
            continue
        location = f"{locator}!{row_number}"
        if not _STRUCTURE_CODE.fullmatch(code) or code in parents or not title:
            raise ValueError(f"Invalid NAICS structure row at {location}: {code!r}, {title!r}")
        level = 2 if "-" in code else len(code)
        parent = ancestors_by_level.get(level - 1)
        if level > 2 and (
            parent is None
            or (level > 3 and code[:-1] != parent)
            or (level == 3 and not parent[:2] <= code[:2] <= parent[-2:])
        ):
            raise ValueError(f"Missing NAICS parent for {code} at {location}")
        ancestors_by_level = {
            depth: ancestor for depth, ancestor in ancestors_by_level.items() if depth < level
        }
        ancestors_by_level[level] = code
        parents[code] = parent
        # Census appends a trilateral T at levels 2–5. Keep literal acronym endings.
        if level < 6:
            title = re.sub(r"(?<=[^A-Z])T$", "", title).rstrip()
        lineage = _ancestors(code, parents) if level == 6 else (None,) * len(_ANCESTOR_SCHEMA)
        rows.append((vintage, code, level, title, parent, _clean(indicator) or None, location, *lineage))
    if not rows:
        raise ValueError(f"No NAICS structure records in {locator}")
    return pl.DataFrame(rows, schema=_NODE_SCHEMA | _ANCESTOR_SCHEMA, orient="row")


def _code_and_qualifier(value: str | None, location: str) -> tuple[str, str | None]:
    match = _CONCORDANCE_CODE.fullmatch(_clean(value))
    if match is None or any(character.isdigit() for character in match[1]):
        raise ValueError(f"Invalid six-digit NAICS concordance code at {location}: {value!r}")
    return match[2], _clean(f"{match[1]} {match[3]}") or None


def _scope(
    source_code: str,
    target_code: str,
    from_title: str,
    to_title: str,
    qualifiers: tuple[str | None, str | None],
    source: dict,
    target: dict,
    ruling: ScopeRuling | None,
) -> str:
    if (
        any(
            qualifier and (
                "*" in qualifier.split() or _PARTIAL.match(qualifier) or _PARTIAL_SUFFIX.search(qualifier)
            )
            for qualifier in qualifiers
        )
        or any(_PARTIAL.match(title) or _PARTIAL_SUFFIX.search(title) for title in (from_title, to_title))
        or (source_code == target_code and target["change_indicator"] == "***")
        or (ruling is not None and ruling.coverage == "partial")
    ):
        return "partial"
    if ruling is not None:
        return ruling.coverage
    if any(qualifiers) or from_title != source["title"] or to_title != target["title"]:
        return "unknown"
    if source_code == target_code and target["change_indicator"] in (None, "*"):
        return "full"
    if (
        source_code != target_code
        and target["change_indicator"] == "**"
        and from_title == to_title
    ):
        return "full"
    return "unknown"


def _read_concordance(
    path: Path,
    old: int,
    new: int,
    detailed: dict,
    rulings: dict,
) -> pl.DataFrame:
    sheet, locator = _sheet(path, 0, CENSUS_HEADER_ROW)
    from_code, from_title, to_code, to_title = sheet.columns[:4]
    if (
        from_code != f"{old} NAICS Code"
        or not from_title.startswith(f"{old} NAICS Title")
        or to_code != f"{new} NAICS Code"
        or to_title != f"{new} NAICS Title"
    ):
        raise ValueError(f"Unexpected concordance headers in {locator}")
    rows = []
    for row_number, cells in enumerate(sheet.select(*sheet.columns[:4]).iter_rows(), CENSUS_HEADER_ROW + 2):
        if not any(_clean(cell) for cell in cells):
            continue
        location = f"{locator}!{row_number}"
        source_code, source_qualifier = _code_and_qualifier(cells[0], location)
        target_code, target_qualifier = _code_and_qualifier(cells[2], location)
        source, target = detailed.get((old, source_code)), detailed.get((new, target_code))
        if source is None or target is None:
            raise ValueError(f"Concordance references code outside the Census structure at {location}")
        ruling = rulings.get((old, source_code, new, target_code))
        coverage = _scope(
            source_code, target_code, _clean(cells[1]), _clean(cells[3]),
            (source_qualifier, target_qualifier), source, target, ruling,
        )
        evidence = [location, source["source_locator"], target["source_locator"]]
        if ruling is not None:
            evidence.append(ruling.source_locator)
        rows.append((old, source_code, new, target_code, coverage, " | ".join(evidence),
                     source_qualifier, target_qualifier))
    if not rows:
        raise ValueError(f"No concordance records in {locator}")
    return pl.DataFrame(rows, schema=_LINK_SCHEMA, orient="row")


def _description_lines(description: str | None, section: str) -> Iterator[tuple[str, str]]:
    for line in (description or "").splitlines():
        heading = _DESCRIPTION_HEADING.match(line)
        if heading:
            section = "example" if heading[1].casefold() == "illustrative examples" else "excluded"
            line = line[heading.end():]
        yield section, _clean(line)


def _read_descriptions(path: Path, leaves: set[str]) -> tuple[dict[str, str], list]:
    sheet, locator = _sheet(path, "2022_NAICS_Descriptions", 0)
    definitions = defaultdict(list)
    examples = []
    active_code = None
    section = "definition"
    for row_number, (code, description) in enumerate(sheet.select("Code", "Description").iter_rows(), 2):
        code = _clean(code)
        if code and code != active_code:
            active_code = code
            section = "definition"
        if active_code not in leaves:
            continue
        for section, text in _description_lines(description, section):
            if text and section == "definition":
                definitions[active_code].append(text)
            if text and section == "example":
                examples.append((active_code, text, "example", f"{locator}!{row_number}"))
    return {code: " ".join(lines) for code, lines in definitions.items()}, examples


def _read_index(path: Path, leaves: set[str]) -> list:
    sheet, locator = _sheet(path, "2022NAICS", 0)
    rows = []
    for row_number, (code, phrase) in enumerate(
        sheet.select("NAICS22", "INDEX ITEM DESCRIPTION").iter_rows(), 2
    ):
        code = _clean(code)
        phrase = _clean(phrase)
        if code in leaves and phrase:
            rows.append((code, phrase, "index", f"{locator}!{row_number}"))
    return rows


def read_naics(inputs: VerifiedInputs) -> NaicsData:
    """Read frozen Census structure, concordance, definition and index workbooks."""
    nodes = pl.concat(_read_structure(inputs.file(f"structure_{vintage}"), vintage) for vintage in VINTAGES)
    detailed = {
        (row["vintage"], row["code"]): row
        for row in nodes.filter(pl.col("level") == 6).iter_rows(named=True)
    }
    # Catalog rulings for ambiguous scope can cite the BLS QCEW 2022 revision table:
    # https://data.bls.gov/cew/apps/bls_naics/naics2022.zip
    rulings = {}
    for ruling in inputs.scope_rulings:
        key = (ruling.from_vintage, ruling.from_code, ruling.to_vintage, ruling.to_code)
        if key in rulings:
            raise ValueError(f"Duplicate NAICS scope ruling: {key}")
        rulings[key] = ruling
    links = pl.concat(
        _read_concordance(inputs.file(f"concordance_{old}_{new}"), old, new, detailed, rulings)
        for old, new in REVISIONS
    )
    latest = nodes.filter((pl.col("vintage") == 2022) & (pl.col("level") == 6))
    leaves = set(latest["code"])
    definitions, examples = _read_descriptions(inputs.file("descriptions_2022"), leaves)
    index = _read_index(inputs.file("index_2022"), leaves)
    code_text = latest.with_columns(
        pl.col("code").replace_strict(definitions, default=None, return_dtype=pl.String)
        .fill_null(pl.col("title"))
        .alias("definition")
    ).select(*_TEXT_SCHEMA).sort("code")
    phrases = pl.DataFrame([*examples, *index], schema=_PHRASE_SCHEMA, orient="row")
    return NaicsData(nodes, links, code_text, phrases)


def build_stable_bridge(naics: NaicsData) -> BridgeResult:
    """Compose complete, bijective scope transfers across both revisions."""
    detailed = {
        (vintage, code): locator
        for vintage, code, locator in naics.nodes.filter(pl.col("level") == 6)
        .with_columns(
            pl.col("source_locator") if "source_locator" in naics.nodes.columns
            else pl.lit(None).alias("source_locator")
        ).select("vintage", "code", "source_locator").iter_rows()
        if _DETAILED.fullmatch(code) and code != "999999"
    }
    outbound = defaultdict(set)
    inbound = defaultdict(set)
    edges = defaultdict(list)
    for row in naics.links.iter_rows(named=True):
        source = (row["from_vintage"], row["from_code"])
        target = (row["to_vintage"], row["to_code"])
        if (source[0], target[0]) in REVISIONS:
            outbound[source].add(target)
            inbound[target].add(source)
            edges[source, target].append(row)

    verified = {}
    reasons = defaultdict(set)
    for (source, target), rows in edges.items():
        issues = set()
        if len(outbound[source]) > 1:
            issues.add("split")
        if len(inbound[target]) > 1:
            issues.add("merge")
        if any(row["coverage"] == "partial" for row in rows):
            issues.add("partial")
        if any(row["coverage"] != "full" for row in rows) and "partial" not in issues:
            issues.add("unknown_scope")
        if source not in detailed or target not in detailed:
            issues.add("outside_structure")
        if issues:
            reasons[source].update(issues)
            reasons[target].update(issues)
        else:
            verified[source] = (target, " | ".join(dict.fromkeys(row["source_locator"] for row in rows)))

    accepted = {}
    for source in sorted(verified):
        if source[0] != VINTAGES[0]:
            continue
        middle, first_evidence = verified[source]
        if middle not in verified:
            continue
        target, second_evidence = verified[middle]
        for key, evidence in (
            (source, f"{first_evidence} -> {second_evidence}"),
            (middle, second_evidence),
            (target, detailed[target] or second_evidence),
        ):
            if key in accepted:
                raise ValueError(f"Non-unique composed NAICS bridge key: {key}")
            accepted[key] = (target[1], evidence)

    excluded = [
        (*key, ";".join(sorted(reasons[key])) if key in reasons else "incomplete_bridge")
        for key in sorted(detailed.keys() - accepted.keys())
    ]
    rows = [(*key, *accepted[key]) for key in sorted(accepted)]
    return BridgeResult(
        pl.DataFrame(rows, schema=_ACCEPTED_SCHEMA, orient="row"),
        pl.DataFrame(excluded, schema=_EXCLUDED_SCHEMA, orient="row"),
    )
