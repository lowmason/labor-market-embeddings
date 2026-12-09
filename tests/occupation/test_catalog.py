import hashlib
import json

import polars as pl
import pytest

from labor_market_embeddings.occupation.catalog import load_catalog


@pytest.fixture
def catalog_case(tmp_path, monkeypatch):
    producer = tmp_path / "producer"
    references = tmp_path / "references"
    producer.mkdir()
    references.mkdir()

    levels = {"major": 23, "minor": 98, "broad": 459, "detailed": 867}
    rows = [
        (f"{index:02}-0000", "major", None) for index in range(1, levels["major"] + 1)
    ]
    rows[0] = ("29-0000", "major", None)
    for level, special, parent in (
        ("minor", "29-1200", "29-0000"),
        ("broad", "29-1210", "29-1200"),
        ("detailed", "29-1221", "29-1210"),
    ):
        rows.append((special, level, parent))
        rows.extend(
            (f"{level}-{index:04}", level, parent) for index in range(1, levels[level])
        )
    node_ids = {code: f"id-{index}" for index, (code, _, _) in enumerate(rows)}
    nodes = pl.DataFrame(
        {
            "node_id": [node_ids[code] for code, _, _ in rows],
            "system": "soc",
            "vintage": 2018,
            "level": [level for _, level, _ in rows],
            "code": list(node_ids),
            "title": list(node_ids),
        }
    )
    nodes.write_parquet(producer / "soc_nodes.parquet")
    pl.DataFrame(
        {
            "child_id": [node_ids[code] for code, _, parent in rows if parent],
            "parent_id": [node_ids[parent] for _, _, parent in rows if parent],
            "edge_type": "hierarchy",
        }
    ).write_parquet(producer / "soc_edges.parquet")
    pl.DataFrame(
        rows, schema=["code", "level", "parent_code"], orient="row"
    ).write_csv(references / "structure.csv")

    def sha256(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    manifest = producer / "outputs.json"
    manifest.write_text(
        json.dumps(
            {
                path.name: {"sha256": sha256(path), "size": path.stat().st_size}
                for path in producer.glob("*.parquet")
            }
        )
    )
    exclusion_text = "Excludes hospital administrators."
    definition_text = f"Treat children. {exclusion_text}"
    frames = {
        b"definitions": pl.DataFrame(
            {
                "SOC Code": ["29-1221"],
                "SOC Definition": [definition_text],
            }
        ),
        b"titles": pl.DataFrame(
            {
                "2018 SOC Code": ["29-1221", "29-1221", "99-9999"],
                "2018 SOC Direct Match Title": ["Children's doctor", "Pediatrician", "Unmatched"],
                "Illustrative Example": ["", "x", ""],
            }
        ),
    }

    class Workbook:
        def __init__(self, payload):
            self.payload = payload

        def load_sheet(self, sheet, *, header_row, dtypes):
            assert sheet == 0
            assert header_row == (7 if self.payload == b"definitions" else 0)
            assert dtypes == "string"
            return self

        def to_polars(self):
            return frames[self.payload]

    monkeypatch.setattr("fastexcel.read_excel", Workbook)
    (references / "definitions.xlsx").write_bytes(b"definitions")
    (references / "titles.xlsx").write_bytes(b"titles")
    config = {
        "producer_manifest": {"path": manifest.name, "sha256": sha256(manifest)},
        "sources": {
            source_id: {
                "path": name,
                "sha256": sha256(references / name),
                "release": "fixture-release",
                "taxonomy_edition": "SOC 2018",
            }
            for source_id, name in (
                ("soc_structure", "structure.csv"),
                ("soc_definitions", "definitions.xlsx"),
                ("soc_direct_match_titles", "titles.xlsx"),
            )
        },
    }
    return producer, references, config, exclusion_text, definition_text


def test_catalog_preserves_ancestry_and_content_fields(catalog_case):
    producer_root, reference_root, config, exclusion_text, definition_text = catalog_case
    nodes, content = load_catalog(producer_root, reference_root, config)
    parent_by_code = dict(nodes.select("soc_code", "parent_code").iter_rows())
    assert parent_by_code["29-1221"] == "29-1210"
    assert parent_by_code["29-0000"] is None
    assert {"definition", "direct_match_title", "example", "exclusion"} <= set(content["field"])
    assert content.filter(pl.col("field") == "exclusion")["text"].to_list() == [exclusion_text]
    assert content.filter(pl.col("field") == "definition")["text"].to_list() == [definition_text]
    assert content.filter(pl.col("field") == "example")["text"].to_list() == ["Pediatrician"]
    assert content.filter(
        (pl.col("field") == "direct_match_title") & (pl.col("text") == "Pediatrician")
    )["source_row"].to_list() == [3]
    assert content.filter(pl.col("soc_code").is_null()).select(
        "native_code", "source_id", "release", "source_row"
    ).rows() == [("99-9999", "soc_direct_match_titles", "fixture-release", 4)]


def test_catalog_rejects_mismatched_member(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    member = producer_root / "soc_nodes.parquet"
    member.write_bytes(member.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="soc_nodes.parquet"):
        load_catalog(producer_root, reference_root, config)


def test_catalog_rejects_mismatched_detached_manifest(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    manifest = producer_root / "outputs.json"
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="outputs.json"):
        load_catalog(producer_root, reference_root, config)
