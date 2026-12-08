import csv
import json
from hashlib import sha256
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import polars as pl
import pytest

from labor_market_embeddings.retrieval import candidates
from labor_market_embeddings.retrieval.candidates import load_candidates, write_candidate_manifest


def _workbook(path: Path, sheet: str, rows: list[tuple[str, ...]]) -> None:
    spreadsheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    xml_rows = []
    for number, row in enumerate(rows, 1):
        cells = "".join(
            f'<c r="{column}{number}" t="inlineStr"><is>'
            f'<t xml:space="preserve">{escape(value)}</t></is></c>'
            for column, value in zip("ABC", row)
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


def _roles(path: Path, *, code: str = "111110", allowed_role: str = "examples") -> None:
    with path.open("w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("entry_id", "code", "role"))
        writer.writerows([
            (1, code, allowed_role),
            (2, "111110", "validation"),
            (3, "111110", "test"),
        ])


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def sources(tmp_path):
    structure = tmp_path / "structure.xlsx"
    descriptions = tmp_path / "descriptions.xlsx"
    index = tmp_path / "index.xlsx"
    roles = tmp_path / "index_roles.csv"
    _workbook(structure, "Structure", [
        ("2022", "", ""),
        ("NAICS", "", ""),
        ("Change Indicator", "2022 NAICS Code", "2022 NAICS Title"),
        ("", "11", "AgricultureT"),
        ("", "111", "Crop ProductionT"),
        ("", "1111", "Oilseed and Grain FarmingT"),
        ("", "11111", "Soybean FarmingT"),
        ("", "111110", "Soybean Farming"),
        ("", "11112", "Oilseed FarmingT"),
        ("", "111120", "Oilseed Farming"),
        ("", "112", "Animal Production and AquacultureT"),
    ])
    _workbook(descriptions, "Descriptions", [
        ("Code", "Title", "Description"),
        (
            "111110", "Soybean Farming",
            "Growing soybeans.\n"
            "Illustrative Examples: Soybean seed production\n"
            "Cross-References. Establishments primarily engaged in--\n"
            "Growing other oilseeds--are classified in U.S. Industry 111120, Oilseed Farming.\n"
            "Combining crops--see Industries 111110 and 111120.\n"
            "Other activities--see a local classification.\n"
            "Index Entries: Reserved validation phrase",
        ),
        ("", "", "Reserved test phrase"),
        ("111120", "Oilseed Farming", "Growing fibrous oilseeds.\nCross-References."),
    ])
    _workbook(index, "Index", [
        ("NAICS22", "INDEX ITEM DESCRIPTION"),
        ("1111", "Index row outside detailed industries"),
        ("111110", "Soybean farms"),
        ("111110", "Reserved validation phrase"),
        ("111110", "Reserved test phrase"),
    ])
    _roles(roles)
    return structure, descriptions, index, roles, {
        "sources": {
            "structure_2022": {
                "sha256": _digest(structure), "sheet": "Structure", "header_row": 2,
                "leaf_count": 2,
            },
            "descriptions_2022": {
                "sha256": _digest(descriptions), "sheet": "Descriptions", "header_row": 0,
                "code_count": 2,
            },
            "index_2022": {
                "sha256": _digest(index), "sheet": "Index", "header_row": 0,
                "code_count": 1, "entry_count": 3, "eligible_count": 1, "reserved_count": 2,
            },
            "index_roles": {
                "sha256": _digest(roles), "counts": {"examples": 1, "validation": 1, "test": 1},
            },
        },
    }


def test_complete_universe_uses_structure_and_authenticates_index_rows(sources):
    manifest = load_candidates(*sources)

    assert manifest.leaf_codes == ("111110", "111120")
    assert manifest.nodes.filter(pl.col("level") == 6).rows() == [
        ("111110", "11111", 6),
        ("111120", "11112", 6),
    ]
    assert manifest.fields.filter(pl.col("field") == "index").rows() == [
        ("111110", "index", "Soybean farms", "index.xlsx:Index!3", 1, "examples"),
    ]


def test_description_sections_keep_examples_and_directional_exclusions(sources):
    manifest = load_candidates(*sources)

    assert manifest.fields.filter(pl.col("code") == "111110")["text"].to_list() == [
        "Soybean Farming", "Growing soybeans.", "Soybean seed production", "Soybean farms",
    ]
    assert manifest.fields.filter(pl.col("field") == "example").row(0) == (
        "111110", "example", "Soybean seed production", "descriptions.xlsx:Descriptions!2", None, None,
    )
    assert manifest.exclusions.rows() == [
        (
            "111110", "111120", "U.S. Industry 111120, Oilseed Farming.",
            "Growing other oilseeds--are classified in U.S. Industry 111120, Oilseed Farming.",
            "descriptions.xlsx:Descriptions!2",
        ),
        (
            "111110", None, "Industries 111110 and 111120.",
            "Combining crops--see Industries 111110 and 111120.", "descriptions.xlsx:Descriptions!2",
        ),
        (
            "111110", None, "a local classification.",
            "Other activities--see a local classification.", "descriptions.xlsx:Descriptions!2",
        ),
    ]


def test_public_receipt_contains_aggregate_coverage(sources, tmp_path):
    manifest = load_candidates(*sources)
    receipt_path = write_candidate_manifest(manifest, tmp_path / "receipt")
    receipt = json.loads(receipt_path.read_text())

    assert receipt["candidate_digest"] == manifest.digest == load_candidates(*sources).digest
    assert receipt["leaf_count"] == 2
    assert receipt["index_counts"] == {"rows": 3, "codes": 1, "eligible": 1, "reserved": 2}
    assert receipt["exclusion_counts"] == {
        "resolved": 1, "unresolved": 1, "compound": 1, "sections_without_payload": 1,
    }
    for text in ("Soybean farms", "Reserved validation phrase", "Growing other oilseeds", "111110"):
        assert text not in receipt_path.read_text()


def test_role_code_mismatch_refuses_to_write_receipt(sources, tmp_path):
    _, _, _, roles, config = sources
    _roles(roles, code="111120")
    config["sources"]["index_roles"]["sha256"] = _digest(roles)
    output = tmp_path / "receipt"

    with pytest.raises(ValueError, match="index_roles.*code mismatch"):
        write_candidate_manifest(load_candidates(*sources), output)

    assert not output.exists()


@pytest.mark.parametrize("source", ["structure_2022", "descriptions_2022", "index_2022", "index_roles"])
def test_bad_source_digest_refuses_to_write_receipt(sources, source, tmp_path):
    sources[-1]["sources"][source]["sha256"] = "0" * 64
    output = tmp_path / "receipt"

    with pytest.raises(ValueError, match=f"{source}.*SHA-256 mismatch"):
        write_candidate_manifest(load_candidates(*sources), output)

    assert not output.exists()


def test_named_references_can_point_to_an_official_hierarchy_node(sources):
    _, descriptions, _, _, config = sources
    _workbook(descriptions, "Descriptions", [
        ("Code", "Title", "Description"),
        (
            "111110", "Soybean Farming",
            "Growing soybeans.\n"
            "Exclusions: Diversified farms--see Oilseed and Grain Farming (1111).\n"
            "All crop producers--see Crop Production.",
        ),
        ("111120", "Oilseed Farming", "Growing fibrous oilseeds."),
    ])
    config["sources"]["descriptions_2022"]["sha256"] = _digest(descriptions)

    manifest = load_candidates(*sources)

    assert manifest.exclusions.select("source_code", "destination_code", "destination_literal").rows() == [
        ("111110", "1111", "Oilseed and Grain Farming (1111)."),
        ("111110", "111", "Crop Production."),
    ]


def test_compound_exclusions_preserve_named_and_coded_destinations(sources, tmp_path):
    _, descriptions, _, _, config = sources
    _workbook(descriptions, "Descriptions", [
        ("Code", "Title", "Description"),
        (
            "111110", "Soybean Farming",
            "Growing soybeans.\n"
            "Cross-References. Combined operations--see Crop Production and"
            " Oilseed and Grain Farming (1111).\n"
            "Grouped operations--see Crop Production and Oilseed and Grain Farming.\n"
            "Grain farms--see Oilseed and Grain Farming.\n"
            "All crop producers--see Subsector Crop Production.",
        ),
        ("111120", "Oilseed Farming", "Growing fibrous oilseeds."),
    ])
    config["sources"]["descriptions_2022"]["sha256"] = _digest(descriptions)

    manifest = load_candidates(*sources)

    assert manifest.exclusions.select("destination_code", "destination_literal").rows() == [
        (None, "Crop Production and Oilseed and Grain Farming (1111)."),
        (None, "Crop Production and Oilseed and Grain Farming."),
        ("1111", "Oilseed and Grain Farming."),
        ("111", "Subsector Crop Production."),
    ]
    receipt = json.loads(write_candidate_manifest(manifest, tmp_path / "receipt").read_text())
    assert receipt["exclusion_counts"] == {
        "resolved": 2, "unresolved": 0, "compound": 2, "sections_without_payload": 0,
    }


def test_structure_parses_the_verified_bytes_after_path_replacement(sources, monkeypatch):
    verify = candidates._verified_bytes

    def replace_after_verifying(path, source, expected_digest):
        content = verify(path, source, expected_digest)
        if source == "structure_2022":
            path.write_bytes(b"replacement bytes that did not pass the pin")
        return content

    monkeypatch.setattr(candidates, "_verified_bytes", replace_after_verifying)

    assert load_candidates(*sources).leaf_codes == ("111110", "111120")


def test_training_role_remains_eligible(sources):
    _, _, _, roles, config = sources
    _roles(roles, allowed_role="training")
    config["sources"]["index_roles"] = {
        "sha256": _digest(roles), "counts": {"training": 1, "validation": 1, "test": 1},
    }

    manifest = load_candidates(*sources)

    assert manifest.fields.filter(pl.col("field") == "index").rows() == [
        ("111110", "index", "Soybean farms", "index.xlsx:Index!3", 1, "training"),
    ]


@pytest.mark.parametrize(
    ("destination", "expected_code", "compound"),
    [
        ("Subsectors Crop Production and Animal Production and Aquaculture (112).", None, True),
        ("Crop Production (112).", None, False),
        ("Subsector 1111.", None, False),
        ("Subsector 112, Crop Production.", None, False),
        ("Subsector 112.", "112", False),
        ("Crop Production (111).", "111", False),
    ],
)
def test_destination_qualifiers_resolve_only_consistent_nodes(
    sources, destination, expected_code, compound,
):
    _, descriptions, _, _, config = sources
    _workbook(descriptions, "Descriptions", [
        ("Code", "Title", "Description"),
        ("111110", "Soybean Farming", f"Growing soybeans.\nCross-References. See {destination}"),
        ("111120", "Oilseed Farming", "Growing fibrous oilseeds."),
    ])
    config["sources"]["descriptions_2022"]["sha256"] = _digest(descriptions)

    manifest = load_candidates(*sources)

    assert manifest.exclusions.select("destination_code", "destination_literal").rows() == [
        (expected_code, destination),
    ]
    assert manifest.compound_exclusion_count == int(compound)
