"""Authenticate Census sources and project references permitted for generation."""

import csv
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

import fastexcel
import polars as pl

from ..growth.naics import _DETAILED, _clean, _description_lines, _sheet

_REFERENCE_SCHEMA = dict.fromkeys(("code", "kind", "text", "locator"), pl.String)
_CENSUS_HEADERS = {
    "descriptions_2022": ("Code", "Title", "Description"),
    "index_2022": ("NAICS22", "INDEX ITEM DESCRIPTION"),
}
_ALLOWED_ROLES = frozenset({"examples", "training"})
_KNOWN_ROLES = _ALLOWED_ROLES | {"validation", "test"}
_FIRST_DATA_ROW = 2
_Reference = tuple[str, str, str, str]


class _EligibleIndexRow(NamedTuple):
    code: str
    text: str
    locator: str
    entry_id: int
    role: str


def _verified_bytes(path: Path, source: str, expected_sha256: str) -> bytes:
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"{source}: cannot read source file {path.name}") from exc
    if sha256(content).hexdigest() != expected_sha256:
        raise ValueError(f"{source}: SHA-256 mismatch for {path.name}")
    return content


def _read_workbook(path: Path, source: str, pins: dict) -> tuple[pl.DataFrame, str]:
    content = _verified_bytes(path, source, pins["sha256"])
    try:
        sheet, locator = _sheet(path, pins["sheet"], 0, content=content)
    except fastexcel.FastExcelError as exc:
        raise ValueError(f"{source}: cannot read pinned sheet {pins['sheet']}") from exc
    headers = _CENSUS_HEADERS[source]
    if not set(headers).issubset(sheet.columns):
        raise ValueError(f"{source}: unexpected sheet headers")
    return sheet.select(*headers), locator


def _description_rows(path: Path, pins: dict) -> tuple[list[_Reference], set[str]]:
    sheet, locator = _read_workbook(path, "descriptions_2022", pins)
    references = []
    titles = set()
    definitions = set()
    active_code = ""
    section = "definition"
    for row_number, (raw_code, raw_title, description) in enumerate(sheet.iter_rows(), _FIRST_DATA_ROW):
        code, title = _clean(raw_code), _clean(raw_title)
        location = f"{locator}!{row_number}"
        if code and code != active_code:
            active_code = code
            section = "definition"
        if not _DETAILED.fullmatch(active_code):
            continue
        if code and title:
            if code in titles:
                raise ValueError(f"descriptions_2022: duplicate title at {location}")
            titles.add(code)
            references.append((code, "title", title, location))
        lines = []
        for section, text in _description_lines(description, section):
            if text and section == "definition":
                lines.append(text)
        if lines:
            definitions.add(active_code)
            references.append((active_code, "definition", " ".join(lines), location))
    if len(definitions) != pins["code_count"]:
        raise ValueError("descriptions_2022: unexpected definition count")
    if titles != definitions:
        raise ValueError("descriptions_2022: detailed title and definition code sets differ")
    return references, definitions


def _read_roles(path: Path, pins: dict) -> dict[int, tuple[str, str]]:
    content = _verified_bytes(path, "index_roles", pins["sha256"])
    mapped = {}
    try:
        reader = csv.reader(content.decode("utf-8").splitlines())
        if next(reader, None) != ["entry_id", "code", "role"]:
            raise ValueError("unexpected headers")
        for raw_id, code, role in reader:
            entry_id = int(raw_id)
            if entry_id in mapped:
                raise ValueError("duplicate entry ID")
            if role not in _KNOWN_ROLES:
                raise ValueError("unknown role")
            mapped[entry_id] = (code, role)
    except (ValueError, csv.Error) as exc:
        raise ValueError(f"index_roles: malformed manifest ({exc})") from exc
    return mapped


def _authenticated_index_rows(
    path: Path, pins: dict, roles_path: Path, role_pins: dict, detailed: set[str]
) -> list[_EligibleIndexRow]:
    sheet, locator = _read_workbook(path, "index_2022", pins)
    entries = {
        entry_id: _clean(code)
        for entry_id, (code, phrase) in enumerate(sheet.iter_rows())
        if _clean(code) in detailed and phrase and phrase.strip()
    }
    if len(entries) != pins["entry_count"]:
        raise ValueError("index_2022: unexpected entry count")
    if len(set(entries.values())) != pins["code_count"]:
        raise ValueError("index_2022: unexpected code count")

    roles = _read_roles(roles_path, role_pins)
    if roles.keys() != entries.keys():
        raise ValueError("index_roles: entry IDs do not cover exactly the eligible Census index rows")
    if any(entries[entry_id] != code for entry_id, (code, _) in roles.items()):
        raise ValueError("index_roles: code mismatch with the Census index")
    if Counter(role for _, role in roles.values()) != role_pins["counts"]:
        raise ValueError("index_roles: unexpected role counts")

    phrases = sheet["INDEX ITEM DESCRIPTION"]
    return [
        _EligibleIndexRow(
            code, _clean(phrases[entry_id]), f"{locator}!{entry_id + _FIRST_DATA_ROW}",
            entry_id, roles[entry_id][1],
        )
        for entry_id, code in entries.items()
        if roles[entry_id][1] in _ALLOWED_ROLES
    ]


def load_eligible_inputs(descriptions: Path, index: Path, roles: Path, config: dict) -> pl.DataFrame:
    """Load titles, definition chunks, and examples- or training-role index references."""
    sources = config["sources"]
    definition_rows, detailed = _description_rows(descriptions, sources["descriptions_2022"])
    index_rows = _authenticated_index_rows(
        index, sources["index_2022"], roles, sources["index_roles"], detailed,
    )
    definition_rows.extend((row.code, "index", row.text, row.locator) for row in index_rows)
    return pl.DataFrame(definition_rows, schema=_REFERENCE_SCHEMA, orient="row")
