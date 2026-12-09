import hashlib
import json
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.occupation.catalog import load_catalog
from labor_market_embeddings.retrieval.admission import metadata_digest


@pytest.fixture
def catalog_case(tmp_path, monkeypatch, request):
    producer = tmp_path / "producer"
    references = tmp_path / "references"
    producer.mkdir()
    references.mkdir()

    published = getattr(request, "param", False)
    if published:
        reference = (
            Path(__file__).resolve().parents[2]
            / "artifacts/occupation/reference-inputs/soc_2018.csv"
        )
        if not reference.exists():
            pytest.skip("Pinned public SOC 2018 structure has not been staged")
        snapshot = reference.read_bytes()
        assert hashlib.sha256(snapshot).hexdigest() == (
            "61b156bef08783f1bae6d9adaa3f2ad0fa7a3742c6685262ff34c5b2c85a9b39"
        )
        (references / "structure.csv").write_bytes(snapshot)
        rows = pl.read_csv(reference).select("code", "level", "parent_code").rows()
    else:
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
    if not published:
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
    unsigned_payload = bytearray(member.read_bytes())
    unsigned_payload[0] ^= 1
    member.write_bytes(unsigned_payload)
    with pytest.raises(ValueError, match="soc_nodes.parquet"):
        load_catalog(producer_root, reference_root, config)


def test_catalog_rejects_mismatched_detached_manifest(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    manifest = producer_root / "outputs.json"
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="outputs.json"):
        load_catalog(producer_root, reference_root, config)


@pytest.mark.parametrize("name", ["soc_nodes.parquet", "soc_edges.parquet"])
def test_catalog_rejects_wrong_member_size_with_valid_digest(catalog_case, name):
    producer_root, reference_root, config, _, _ = catalog_case
    manifest = producer_root / "outputs.json"
    members = json.loads(manifest.read_bytes())
    members[name]["size"] += 1
    manifest.write_text(json.dumps(members))
    config["producer_manifest"]["sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=rf"[Ss]ize mismatch.*{name}"):
        load_catalog(producer_root, reference_root, config)


def _set_definition_correction(config, code, before):
    replacements = {code: {"before": before, "after": "clinic managers"}}
    config["sources"]["soc_definitions"]["errata"] = {
        "source_id": "bls_soc_2018_errata_2020",
        "release_date": "2020-04",
        "replacements": replacements,
        "replacements_sha256": metadata_digest(replacements),
    }


def test_catalog_applies_errata_before_extracting_exclusion(catalog_case):
    producer_root, reference_root, config, _, definition_text = catalog_case
    _set_definition_correction(config, "29-1221", "hospital administrators")

    _, content = load_catalog(producer_root, reference_root, config)

    corrected = content.filter(pl.col("correction_id").is_not_null())
    assert corrected.select("field", "text", "source_text", "correction_id").rows() == [
        (
            "definition",
            "Treat children. Excludes clinic managers.",
            definition_text,
            "bls_soc_2018_errata_2020",
        ),
        (
            "exclusion",
            "Excludes clinic managers.",
            definition_text,
            "bls_soc_2018_errata_2020",
        ),
    ]


@pytest.mark.parametrize(
    ("code", "before"),
    [
        ("29-1221", "stale expected text"),
        ("29-1221", " "),
        ("99-9999", "hospital administrators"),
    ],
)
def test_catalog_rejects_errata_that_do_not_match_exactly_once(catalog_case, code, before):
    producer_root, reference_root, config, _, _ = catalog_case
    _set_definition_correction(config, code, before)
    with pytest.raises(ValueError, match=rf"errata.*{code}"):
        load_catalog(producer_root, reference_root, config)


def _write_producer_member(root, config, name, table):
    path = root / name
    table.write_parquet(path)
    manifest = root / "outputs.json"
    members = json.loads(manifest.read_bytes())
    members[name] = {"size": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest.write_text(json.dumps(members))
    config["producer_manifest"]["sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        ("two-parents", "multiple parent edges"),
        ("wrong-level", "one immediate parent"),
        ("wrong-ancestry", "differ from the pinned"),
    ],
)
def test_catalog_rejects_invalid_hierarchy(catalog_case, problem, error):
    producer_root, reference_root, config, _, _ = catalog_case
    nodes = pl.read_parquet(producer_root / "soc_nodes.parquet")
    node_ids = dict(nodes.select("code", "node_id").iter_rows())
    edges = pl.read_parquet(producer_root / "soc_edges.parquet")
    child = pl.col("child_id") == node_ids["29-1221"]
    if problem == "two-parents":
        edges = pl.concat([edges, edges.filter(child)])
    else:
        code = "29-1200" if problem == "wrong-level" else "broad-0001"
        edges = edges.with_columns(
            parent_id=pl.when(child).then(pl.lit(node_ids[code])).otherwise(pl.col("parent_id"))
        )
    _write_producer_member(producer_root, config, "soc_edges.parquet", edges)
    with pytest.raises(ValueError, match=error):
        load_catalog(producer_root, reference_root, config)


def test_catalog_rejects_wrong_level_counts(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    name = "soc_nodes.parquet"
    nodes = pl.read_parquet(producer_root / name).filter(pl.col("code") != "detailed-0001")
    _write_producer_member(producer_root, config, name, nodes)
    with pytest.raises(ValueError, match="Unexpected SOC 2018 level counts"):
        load_catalog(producer_root, reference_root, config)


def test_catalog_rejects_unpinned_reference_bytes(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    path = reference_root / config["sources"]["soc_definitions"]["path"]
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="SHA-256 mismatch.*definitions.xlsx"):
        load_catalog(producer_root, reference_root, config)


@pytest.mark.parametrize("name", ["soc_nodes.parquet", "soc_edges.parquet"])
def test_catalog_rejects_wrong_member_digest_with_valid_size(catalog_case, name):
    producer_root, reference_root, config, _, _ = catalog_case
    manifest = producer_root / "outputs.json"
    members = json.loads(manifest.read_bytes())
    members[name]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(members))
    config["producer_manifest"]["sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match=rf"SHA-256 mismatch.*{name}"):
        load_catalog(producer_root, reference_root, config)


def test_catalog_uses_a_derived_release_and_preserves_workbook_release(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    _set_definition_correction(config, "29-1221", "hospital administrators")
    _, content = load_catalog(producer_root, reference_root, config)
    corrected = content.filter(pl.col("correction_id").is_not_null())
    assert corrected["release"].unique().to_list() == ["fixture-release + BLS 2020-04 errata"]
    assert corrected["source_release"].unique().to_list() == ["fixture-release"]


def test_catalog_rejects_unpinned_errata_replacements(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    _set_definition_correction(config, "29-1221", "hospital administrators")
    errata = config["sources"]["soc_definitions"]["errata"]
    errata["replacements"]["29-1221"]["after"] = "different text"
    with pytest.raises(ValueError, match="SHA-256 mismatch for SOC definition errata"):
        load_catalog(producer_root, reference_root, config)


@pytest.mark.parametrize("catalog_case", [True], indirect=True)
def test_catalog_replays_full_published_hierarchy(catalog_case):
    producer_root, reference_root, config, _, _ = catalog_case
    nodes, _ = load_catalog(producer_root, reference_root, config)
    structure = pl.read_csv(reference_root / "structure.csv").select(
        pl.col("code").alias("soc_code"), "level", "parent_code"
    )
    assert nodes.select(structure.columns).equals(structure.sort("soc_code"))
