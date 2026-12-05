from pathlib import Path
from types import SimpleNamespace

import fastexcel
import polars as pl
import pytest

from labor_market_embeddings.growth.naics import (
    _read_descriptions,
    _read_index,
    build_stable_bridge,
    read_naics,
)
from labor_market_embeddings.growth.sources import ScopeRuling, VerifiedInputs


@pytest.fixture
def codebook(monkeypatch):
    def read(*, extra=(), rulings=(), change_title=False, coded_example=False):
        sheets = {}
        for vintage, leaf in [(2012, "311111"), (2017, "311112"), (2022, "311113")]:
            nodes = [
                (None, "31-33", "ManufacturingT"),
                (None, "311", "FoodT"),
                (None, "3111", "Animal FoodT"),
                (None, "31111", "Animal FoodT"),
                ("**", leaf, "Feed" if change_title and vintage == 2022 else "Pet Food"),
                (None, "311119", "Other PET"),
            ]
            sheets[f"structure_{vintage}"] = pl.DataFrame(
                nodes,
                schema=["Change Indicator", f"{vintage} NAICS Code", f"{vintage} NAICS Title"],
                orient="row",
            )
        for old, new in [(2012, 2017), (2017, 2022)]:
            rows = [("311119", "Other PET", "311119", "Other PET")]
            if old == 2012:
                rows.append(("311111", "Pet Food", "311112", "Pet Food"))
            else:
                rows.append(("311112", "Pet Food", "311113", "Feed" if change_title else "Pet Food"))
                rows.extend(extra)
            sheets[f"concordance_{old}_{new}"] = pl.DataFrame(
                rows,
                schema=[
                    f"{old} NAICS Code",
                    f"{old} NAICS Title\n(and specific piece of the industry)",
                    f"{new} NAICS Code",
                    f"{new} NAICS Title",
                ],
                orient="row",
            )
        sheets["descriptions_2022"] = pl.DataFrame(
            {
                "Code": ["311113", None, "311113" if coded_example else None, None, None, "31111", None],
                "Description": [
                    "Manufacturing ration mixtures.\n\nIllustrative Examples:",
                    None,
                    "Making dry kibble",
                    "Cross-References:",
                    "Manufacturing livestock feeds",
                    "Industry definition",
                    "Higher-level text",
                ],
            }
        )
        sheets["index_2022"] = pl.DataFrame(
            {
                "NAICS22": ["311113", "31111"],
                "INDEX ITEM DESCRIPTION": ["Making wet pet food", "Broad industry label"],
            }
        )
        names = {"descriptions_2022": "2022_NAICS_Descriptions", "index_2022": "2022NAICS"}

        def open_excel(path):
            source = path.name
            name = names.get(source, "Official worksheet")

            def load_sheet(sheet, *, header_row, dtypes):
                assert dtypes == "string"
                if source in names:
                    assert sheet == name and header_row == 0
                else:
                    assert sheet == 0 and header_row == 2
                return SimpleNamespace(to_polars=lambda: sheets[source])

            return SimpleNamespace(load_sheet=load_sheet, sheet_names=[name])

        monkeypatch.setattr(fastexcel, "read_excel", open_excel)
        files = {source: Path(source) for source in sheets}
        return read_naics(VerifiedInputs(files, {}, (), rulings))

    return read


def test_unchanged_spelling_with_partial_inflow_is_excluded(codebook):
    ruling = ScopeRuling(2017, "311119", 2022, "311119", "full", "BLS revision row")
    naics = codebook(
        extra=[("311112*", "Part of Pet Food", "311119", "Other PET")], rulings=(ruling,)
    )
    marked = naics.links.filter(pl.col("from_qualifier") == "*").row(0, named=True)
    assert (marked["from_code"], marked["coverage"]) == ("311112", "partial")

    bridge = build_stable_bridge(naics)
    assert "311119" not in bridge.accepted["canonical_code"].to_list()
    assert bridge.excluded.filter(pl.col("source_code") == "311119").height == 3


@pytest.mark.parametrize(
    ("marked_code", "title"),
    [
        ("pt. 311112", "Pet Food"),
        ("311112 (part)", "Pet Food"),
        ("311112 * (part)", "Pet Food"),
        ("311112", "Pet Food (part)"),
        ("311112", "Pet Food (pt.)"),
    ],
)
def test_full_ruling_cannot_override_partial_evidence(codebook, marked_code, title):
    ruling = ScopeRuling(2017, "311112", 2022, "311113", "full", "BLS revision row")
    naics = codebook(
        extra=[(marked_code, title, "311113", "Pet Food")], rulings=(ruling,)
    )
    bridge = build_stable_bridge(naics)
    assert "311113" not in bridge.accepted["canonical_code"].to_list()
    assert bridge.excluded.filter(pl.col("source_code") == "311113").item(0, "reason") == "partial"


def test_verified_direct_recode_composes_both_legs(codebook):
    bridge = build_stable_bridge(codebook())
    rows = bridge.accepted.filter(pl.col("canonical_code") == "311113").sort("vintage")
    assert rows.select("vintage", "source_code", "canonical_code").rows() == [
        (2012, "311111", "311113"),
        (2017, "311112", "311113"),
        (2022, "311113", "311113"),
    ]


def test_unresolved_recode_requires_cited_ruling(codebook):
    assert "311113" not in build_stable_bridge(codebook(change_title=True)).accepted[
        "canonical_code"
    ].to_list()
    ruling = ScopeRuling(2017, "311112", 2022, "311113", "full", "BLS direct conversion row")
    bridge = build_stable_bridge(codebook(change_title=True, rulings=(ruling,)))
    assert "BLS direct conversion row" in bridge.accepted.filter(
        (pl.col("canonical_code") == "311113") & (pl.col("vintage") == 2017)
    ).item(0, "source_locator")


@pytest.mark.parametrize("coded_example", [False, True])
def test_examples_end_at_cross_references(codebook, coded_example):
    naics = codebook(coded_example=coded_example)
    assert naics.phrases.select("code", "text", "kind").rows() == [
        ("311113", "Making dry kibble", "example"),
        ("311113", "Making wet pet food", "index"),
    ]
    assert naics.phrases["source_locator"].str.contains("2022").all()
    assert naics.code_text.select("code", "definition").rows() == [
        ("311113", "Manufacturing ration mixtures."),
        ("311119", "Other PET"),
    ]


def test_merged_sector_uses_explicit_parent(codebook):
    naics = codebook()
    assert naics.ancestor_codes("311113", 2022) == ("31-33", "311", "3111", "31111")
    assert naics.nodes.filter((pl.col("vintage") == 2022) & (pl.col("code") == "311")).item(
        0, "parent_code"
    ) == "31-33"


def test_text_readers_use_official_xlsx_headers_and_row_numbers():
    fixtures = Path(__file__).parent / "fixtures" / "naics"
    leaves = {"311113"}
    definitions, examples = _read_descriptions(fixtures / "descriptions.xlsx", leaves)
    assert definitions == {"311113": "Manufacturing ration mixtures."}
    assert examples == [
        ("311113", "Making dry kibble", "example", "descriptions.xlsx:2022_NAICS_Descriptions!4")
    ]
    assert _read_index(fixtures / "index.xlsx", leaves) == [
        ("311113", "Making wet pet food", "index", "index.xlsx:2022NAICS!2")
    ]
