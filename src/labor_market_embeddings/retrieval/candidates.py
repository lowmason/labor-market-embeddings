"""Authenticate the NAICS 2022 candidate universe and its field lineage."""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import fastexcel
import polars as pl

from ..growth.naics import CENSUS_HEADER_ROW, _DETAILED, _clean, _read_structure
from ..synthetic_naics.inputs import (
    _FIRST_DATA_ROW,
    _authenticated_index_rows,
    _read_workbook,
    _verified_bytes,
)

_VINTAGE = 2022
_RECEIPT_NAME = "candidate-manifest.json"
_NODE_COLUMNS = ("code", "parent_code", "level")
_FIELD_ORDER = {name: order for order, name in enumerate(("title", "definition", "example", "index"))}
_FIELD_SCHEMA = {
    "code": pl.String,
    "field": pl.String,
    "text": pl.String,
    "locator": pl.String,
    "entry_id": pl.Int64,
    "role": pl.String,
}
_EXCLUSION_SCHEMA = dict.fromkeys(
    ("source_code", "destination_code", "destination_literal", "text", "locator"), pl.String,
)
_SECTION_NAMES = {
    "illustrative examples": "example",
    "cross references": "exclusion",
    "exclusions": "exclusion",
    "index entries": "index",
}
_SECTION_HEADING = re.compile(
    r"^\s*(Illustrative Examples|Cross[- ]References|Exclusions|Index Entries)\s*(?:[:.]|$)\s*",
    re.IGNORECASE,
)
_EXCLUSION_LEAD_IN = re.compile(r".+\bengaged\s+in\s*(?:--+|[–—])", re.IGNORECASE)
_DESTINATION_START = re.compile(
    r"\b(?:classified\s+(?:in|under)|see|refer\s+to)\s+", re.IGNORECASE,
)
_CODE = r"[0-9]{2}-[0-9]{2}|[0-9]{2,6}"
_CODE_TOKEN = re.compile(rf"(?<![\w-])(?:{_CODE})(?![\w-])")
_DESTINATION_CODE = re.compile(
    r"^(?:(?:the\s+)?(?:U\.S\.\s+)?(?:Industr(?:y Groups?|ies|y)|Subsectors?|Sectors?|NAICS)"
    rf"\s+)?(?:codes?\s+)?(?:\()?({_CODE})(?![\w-])",
    re.IGNORECASE,
)
_PARENTHETICAL_CODE = re.compile(rf"\(({_CODE})\)\s*[.;]?$")
_DESTINATION_SEPARATOR = re.compile(
    r"[,;]\s*(?:(?:and/or|and|or)\s+)?|\s+(?:and/or|and|or)\s+", re.IGNORECASE,
)
_TITLE_SCOPE = re.compile(
    r"^(?:the\s+)?(U\.S\.\s+Industry|Industry Group|Industry|Subsector|Sector)\s+",
    re.IGNORECASE,
)
_SCOPE_LEVELS = {
    "sector": {2},
    "subsector": {3},
    "industry group": {4},
    "industry": {5, 6},
    "u.s. industry": {6},
}
_FieldRow = tuple[str, str, str, str, int | None, str | None]
_ExclusionRow = tuple[str, str | None, str, str, str]


@dataclass(frozen=True)
class CandidateManifest:
    """The official nodes, scorer fields, and directional exclusions."""

    nodes: pl.DataFrame
    fields: pl.DataFrame
    exclusions: pl.DataFrame
    digest: str
    source_pins: dict[str, dict] = field(default_factory=dict)
    index_counts: dict[str, int] = field(default_factory=dict)
    compound_exclusion_count: int = 0
    exclusion_sections_without_payload: int = 0

    @property
    def leaf_codes(self) -> tuple[str, ...]:
        return tuple(self.nodes.filter(pl.col("level") == 6)["code"].sort())


def _load_structure(path: Path, pins: dict) -> pl.DataFrame:
    content = _verified_bytes(path, "structure_2022", pins["sha256"])
    try:
        nodes = _read_structure(path, _VINTAGE, sheet_name=pins["sheet"], content=content)
    except (fastexcel.FastExcelError, pl.exceptions.ColumnNotFoundError) as exc:
        raise ValueError("structure_2022: cannot read pinned sheet or headers") from exc
    if nodes.filter(pl.col("level") == 6).height != pins["leaf_count"]:
        raise ValueError("structure_2022: unexpected leaf count")
    return nodes


def _named_destination_codes(
    literal: str, levels: dict[str, int], titles: dict[str, set[str]],
) -> set[str]:
    name = _clean(literal).rstrip(".;").casefold()
    if name in titles:
        return titles[name]
    if scope := _TITLE_SCOPE.match(name):
        allowed = _SCOPE_LEVELS[scope[1]]
        return {code for code in titles.get(name[scope.end():], ()) if levels[code] in allowed}
    return set()


def _complete_destination_codes(
    literal: str, levels: dict[str, int], titles: dict[str, set[str]],
) -> set[str]:
    literal = literal.strip()
    named = _named_destination_codes(literal, levels, titles)
    if named:
        return named
    if leading := _DESTINATION_CODE.match(literal):
        code = leading[1]
        title = literal[leading.end():].lstrip(" ).,:;-–—")
        if code in levels and (not title or code in _named_destination_codes(title, levels, titles)):
            return {code}
    if trailing := _PARENTHETICAL_CODE.search(literal):
        code = trailing[1]
        if code in _named_destination_codes(literal[:trailing.start()], levels, titles):
            return {code}
    return set()


def _exclusion_destination(
    text: str, levels: dict[str, int], titles: dict[str, set[str]],
) -> tuple[str | None, str, bool]:
    cue = _DESTINATION_START.search(text)
    literal = text[cue.end():].strip() if cue else text
    # A complete official title can contain a conjunction or comma.
    complete = _complete_destination_codes(literal, levels, titles)
    if complete:
        return next(iter(complete)) if len(complete) == 1 else None, literal, False
    if len(_CODE_TOKEN.findall(literal)) > 1:
        return None, literal, True

    starts = [0]
    for separator in _DESTINATION_SEPARATOR.finditer(literal):
        if any(
            _complete_destination_codes(literal[start:separator.start()], levels, titles)
            for start in starts
        ):
            starts.append(separator.end())
    if any(_complete_destination_codes(literal[start:], levels, titles) for start in starts[1:]):
        return None, literal, True

    explicit_code = _DESTINATION_CODE.match(literal) or _PARENTHETICAL_CODE.search(literal)
    if explicit_code is not None and explicit_code[1] in levels:
        return explicit_code[1], literal, False
    return None, literal, False


def _description_fields(
    path: Path, pins: dict, nodes: pl.DataFrame, leaves: set[str],
) -> tuple[list[_FieldRow], list[_ExclusionRow], int, int]:
    sheet, locator = _read_workbook(path, "descriptions_2022", pins)
    levels = dict(nodes.select("code", "level").iter_rows())
    titles_by_name = defaultdict(set)
    for code, title in nodes.select("code", "title").iter_rows():
        titles_by_name[title.casefold()].add(code)

    fields = []
    exclusions = []
    title_codes = set()
    definition_codes = set()
    compound = 0
    empty_sections = 0
    pending_exclusion = False
    active_code = ""
    section = "definition"
    for row_number, (raw_code, raw_title, description) in enumerate(sheet.iter_rows(), _FIRST_DATA_ROW):
        code, title = _clean(raw_code), _clean(raw_title)
        location = f"{locator}!{row_number}"
        if code and code != active_code:
            active_code = code
            section = "definition"
            pending_exclusion = False
            if _DETAILED.fullmatch(code) and code not in leaves:
                raise ValueError(f"descriptions_2022: code outside structure at {location}")
        if active_code not in leaves:
            continue
        if code and title:
            if code in title_codes:
                raise ValueError(f"descriptions_2022: duplicate title at {location}")
            title_codes.add(code)
            fields.append((code, "title", title, location, None, None))

        definition = []
        for raw_line in (description or "").splitlines():
            line = raw_line.strip()
            if heading := _SECTION_HEADING.match(line):
                section = _SECTION_NAMES[heading[1].casefold().replace("-", " ")]
                pending_exclusion = section == "exclusion"
                empty_sections += int(pending_exclusion)
                line = line[heading.end():]
            if not line:
                continue
            if section == "definition":
                definition.append(_clean(line))
            elif section == "example":
                fields.append((active_code, "example", _clean(line), location, None, None))
            elif section == "exclusion" and not _EXCLUSION_LEAD_IN.fullmatch(line):
                destination, literal, has_multiple = _exclusion_destination(
                    line, levels, titles_by_name,
                )
                exclusions.append((active_code, destination, literal, line, location))
                compound += int(has_multiple)
                empty_sections -= int(pending_exclusion)
                pending_exclusion = False
        if definition:
            fields.append((active_code, "definition", " ".join(definition), location, None, None))
            definition_codes.add(active_code)

    if (
        len(definition_codes) != pins["code_count"]
        or definition_codes != leaves
        or title_codes != leaves
    ):
        raise ValueError("descriptions_2022: title and definition codes must cover the structure leaves")
    return fields, exclusions, compound, empty_sections


def _source_pins(sources: dict) -> dict[str, dict]:
    pins = {}
    for source, expected_header in (
        ("structure_2022", CENSUS_HEADER_ROW),
        ("descriptions_2022", 0),
        ("index_2022", 0),
    ):
        workbook = sources[source]
        if workbook["header_row"] != expected_header:
            raise ValueError(f"{source}: unexpected header row")
        pins[source] = {key: workbook[key] for key in ("sha256", "sheet", "header_row")}
    role_pins = sources["index_roles"]
    pins["index_roles"] = {
        key: role_pins[key] for key in ("sha256", "revision", "path", "entry_id_origin") if key in role_pins
    }
    if role_pins.get("entry_id_origin", 0) != 0:
        raise ValueError("index_roles: expected zero-based data row IDs")
    return pins


def _canonical_json(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def load_candidates(
    structure: Path, descriptions: Path, index: Path, roles: Path, config: dict,
) -> CandidateManifest:
    """Build one manifest from authenticated public sources and authorized index roles."""
    sources = config["sources"]
    source_pins = _source_pins(sources)
    structure_nodes = _load_structure(structure, sources["structure_2022"])
    leaves = set(structure_nodes.filter(pl.col("level") == 6)["code"])
    field_rows, exclusion_rows, compound, empty_sections = _description_fields(
        descriptions, sources["descriptions_2022"], structure_nodes, leaves,
    )
    index_pins = sources["index_2022"]
    index_rows = _authenticated_index_rows(index, index_pins, roles, sources["index_roles"], leaves)
    index_counts = {
        "rows": index_pins["entry_count"],
        "codes": index_pins["code_count"],
        "eligible": len(index_rows),
        "reserved": index_pins["entry_count"] - len(index_rows),
    }
    if any(index_counts[key] != index_pins[f"{key}_count"] for key in ("eligible", "reserved")):
        raise ValueError("index_2022: unexpected eligible or reserved row count")
    field_rows.extend(
        (row.code, "index", row.text, row.locator, row.entry_id, row.role) for row in index_rows
    )
    nodes = structure_nodes.select(*_NODE_COLUMNS).sort("code")
    fields = pl.DataFrame(field_rows, schema=_FIELD_SCHEMA, orient="row").sort(
        "code", pl.col("field").replace_strict(_FIELD_ORDER), maintain_order=True,
    )
    exclusions = pl.DataFrame(exclusion_rows, schema=_EXCLUSION_SCHEMA, orient="row")
    digest = sha256(_canonical_json({
        "vintage": _VINTAGE,
        "sources": source_pins,
        "nodes": nodes.to_dicts(),
        "fields": fields.to_dicts(),
        "exclusions": exclusions.to_dicts(),
        "index_counts": index_counts,
        "compound_exclusion_count": compound,
        "exclusion_sections_without_payload": empty_sections,
    })).hexdigest()
    return CandidateManifest(
        nodes, fields, exclusions, digest, source_pins, index_counts, compound, empty_sections,
    )


def write_candidate_manifest(manifest: CandidateManifest, out: Path) -> Path:
    """Write aggregate provenance and coverage to a public receipt."""
    exclusion_resolved = manifest.exclusions["destination_code"].is_not_null().sum()
    receipt = {
        "vintage": _VINTAGE,
        "candidate_digest": manifest.digest,
        "sources": manifest.source_pins,
        "node_count": manifest.nodes.height,
        "leaf_count": len(manifest.leaf_codes),
        "field_counts": dict(Counter(manifest.fields["field"])),
        "index_counts": manifest.index_counts,
        "exclusion_counts": {
            "resolved": exclusion_resolved,
            "unresolved": (
                manifest.exclusions.height - exclusion_resolved - manifest.compound_exclusion_count
            ),
            "compound": manifest.compound_exclusion_count,
            "sections_without_payload": manifest.exclusion_sections_without_payload,
        },
    }
    if manifest.exclusion_sections_without_payload:
        receipt["exclusion_coverage_note"] = (
            "The pinned descriptions workbook has cross-reference or exclusion headings "
            "without destination clauses."
        )

    out.mkdir(parents=True, exist_ok=True)
    destination = out / _RECEIPT_NAME
    with TemporaryDirectory(dir=out) as staging:
        staged = Path(staging) / _RECEIPT_NAME
        staged.write_bytes(_canonical_json(receipt) + b"\n")
        staged.replace(destination)
    return destination
