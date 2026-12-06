import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest

from labor_market_embeddings.synthetic_naics.inputs import load_eligible_inputs


def write_workbook(path, sheet, rows):
    spreadsheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    xml_rows = []
    for number, row in enumerate(rows, 1):
        cells = "".join(
            f'<c r="{column}{number}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
            for column, value in zip("ABC", row, strict=False)
            if value
        )
        xml_rows.append(f'<row r="{number}">{cells}</row>')

    with ZipFile(path, "w") as archive:
        archive.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{package}">'
            f'<Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{spreadsheet}" xmlns:r="{office}"><sheets>'
            f'<sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{package}">'
            f'<Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{spreadsheet}"><sheetData>{"".join(xml_rows)}</sheetData></worksheet>',
        )


def write_index_fixture(index, discarded_row):
    write_workbook(index, "Index", [
        ("NAICS22", "INDEX ITEM DESCRIPTION"),
        ("311113", "An examples phrase"),
        discarded_row,
        ("311113", "Held-out sentinel"),
        ("311113", "A training phrase"),
        ("311113", "Test sentinel"),
    ])


@pytest.fixture
def sources(tmp_path):
    descriptions = tmp_path / "descriptions.xlsx"
    index = tmp_path / "index.xlsx"
    roles = tmp_path / "alternate_roles.csv"
    write_workbook(descriptions, "Descriptions", [
        ("Code", "Title", "Description"),
        ("311113", "Example industry", "Opening definition.\nAnother line on the same row."),
        ("", "", "Continued definition."),
        ("", "", "Illustrative Examples: An illustrative example"),
        ("", "", "Cross-References: A cross-reference"),
        ("", "", "Another cross-reference"),
        ("311119", "Definition-only industry", "A definition without index entries."),
    ])
    write_index_fixture(index, discarded_row=("", ""))
    role_rows = [
        (0, "311113", "examples"),
        (2, "311113", "validation"),
        (3, "311113", "training"),
        (4, "311113", "test"),
    ]
    write_roles(roles, role_rows)
    config = {"sources": {
        "descriptions_2022": {"sha256": digest(descriptions), "sheet": "Descriptions", "code_count": 2},
        "index_2022": {"sha256": digest(index), "sheet": "Index", "entry_count": 4, "code_count": 1},
        "index_roles": {"sha256": digest(roles), "counts": dict(Counter(row[2] for row in role_rows))},
    }}
    return descriptions, index, roles, config, role_rows


def write_roles(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("entry_id", "code", "role"))
        writer.writerows(rows)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def test_frozen_roles_follow_physical_rows(sources):
    descriptions, index, roles, config, _ = sources
    projected = load_eligible_inputs(descriptions, index, roles, config)

    assert projected.columns == ["code", "kind", "text", "locator"]
    assert projected.filter(projected["kind"] == "index").rows() == [
        ("311113", "index", "An examples phrase", "index.xlsx:Index!2"),
        ("311113", "index", "A training phrase", "index.xlsx:Index!5"),
    ]
    assert projected.filter(projected["code"] == "311119").rows() == [
        ("311119", "title", "Definition-only industry", "descriptions.xlsx:Descriptions!7"),
        ("311119", "definition", "A definition without index entries.", "descriptions.xlsx:Descriptions!7"),
    ]


@pytest.mark.parametrize(
    ("drift", "source", "reason"),
    [
        ("bad descriptions bytes", "descriptions_2022", "SHA-256"),
        ("bad index bytes", "index_2022", "SHA-256"),
        ("bad roles bytes", "index_roles", "SHA-256"),
        ("duplicate role", "index_roles", "duplicate"),
        ("missing role", "index_roles", "entry IDs"),
        ("extra role", "index_roles", "entry IDs"),
        ("unknown role", "index_roles", "unknown role"),
        ("mismatched code", "index_roles", "code mismatch"),
        ("wrong role counts", "index_roles", "role counts"),
        ("wrong definition code count", "descriptions_2022", "definition count"),
        ("wrong index entry count", "index_2022", "entry count"),
        ("wrong index code count", "index_2022", "code count"),
        ("wrong sheet", "index_2022", "sheet"),
    ],
)
def test_input_drift_refuses_projection(sources, drift, source, reason):
    descriptions, index, roles, config, rows = sources
    pins = config["sources"][source]
    if drift.endswith("bytes"):
        pins["sha256"] = "0" * 64
    elif drift == "wrong definition code count" or drift == "wrong index code count":
        pins["code_count"] += 1
    elif drift == "wrong index entry count":
        pins["entry_count"] += 1
    elif drift == "wrong sheet":
        pins["sheet"] = "Missing"
    else:
        if drift == "duplicate role":
            rows.append(rows[0])
        elif drift == "missing role":
            rows.pop()
        elif drift == "extra role":
            rows.append((1, "311113", "test"))
        elif drift == "unknown role":
            rows[1] = (2, "311113", "unapproved")
        elif drift == "mismatched code":
            rows[1] = (2, "311119", "validation")
        elif drift == "wrong role counts":
            rows[1] = (2, "311113", "training")
        write_roles(roles, rows)
        pins["sha256"] = digest(roles)

    with pytest.raises(ValueError, match=f"{source}.*{reason}"):
        load_eligible_inputs(descriptions, index, roles, config)


def test_definition_sections_keep_physical_locators(sources):
    descriptions, index, roles, config, _ = sources

    projected = load_eligible_inputs(descriptions, index, roles, config)

    assert projected.filter(projected["kind"] == "definition").rows() == [
        ("311113", "definition", "Opening definition. Another line on the same row.", "descriptions.xlsx:Descriptions!2"),
        ("311113", "definition", "Continued definition.", "descriptions.xlsx:Descriptions!3"),
        ("311119", "definition", "A definition without index entries.", "descriptions.xlsx:Descriptions!7"),
    ]


@pytest.mark.parametrize("phrase", ["   ", "\u00a0"], ids=["ascii-space", "nonbreaking-space"])
def test_whitespace_only_phrase_keeps_later_physical_role_ids(sources, phrase):
    descriptions, index, roles, config, _ = sources
    write_index_fixture(index, discarded_row=("311113", phrase))
    config["sources"]["index_2022"]["sha256"] = digest(index)

    projected = load_eligible_inputs(descriptions, index, roles, config)

    assert projected.filter(projected["kind"] == "index").rows() == [
        ("311113", "index", "An examples phrase", "index.xlsx:Index!2"),
        ("311113", "index", "A training phrase", "index.xlsx:Index!5"),
    ]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "descriptions_2022",
            {
                "sha256": "6222c4d87dcf984970e0ff8a49862ed54b546b089d03956be3f285900cd3d66c",
                "sheet": "2022_NAICS_Descriptions",
                "code_count": 1012,
            },
        ),
        (
            "index_2022",
            {
                "sha256": "6506b37b9546dd9cec1f8b79e0b38b68e547a5cce5fd6f8332d35024dbd6cd63",
                "sheet": "2022NAICS",
                "code_count": 1010,
                "entry_count": 20373,
            },
        ),
        (
            "index_roles",
            {
                "sha256": "05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a",
                "counts": {"examples": 6118, "training": 7200, "validation": 4042, "test": 3013},
            },
        ),
    ],
)
def test_production_source_pins_match_approved_sources(source, expected):
    root = Path(__file__).resolve().parents[2]
    config = json.loads((root / "config" / "synthetic_naics_pilot.json").read_text())

    assert config["sources"][source] == expected
