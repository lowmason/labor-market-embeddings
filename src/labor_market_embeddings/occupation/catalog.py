"""Load pinned SOC 2018 identity, ancestry, and content."""

import hashlib
import io
import json
import re
from collections.abc import Iterator
from pathlib import Path

import fastexcel
import polars as pl

from ..retrieval.admission import metadata_digest

_LEVEL_COUNTS = {"major": 23, "minor": 98, "broad": 459, "detailed": 867}
_PARENT_LEVEL = {"major": None, "minor": "major", "broad": "minor", "detailed": "broad"}
_CONTENT_SCHEMA = {
    "field": pl.String,
    "text": pl.String,
    "source_id": pl.String,
    "release": pl.String,
    "source_release": pl.String,
    "native_code": pl.String,
    "source_row": pl.UInt32,
    "source_text": pl.String,
    "correction_id": pl.String,
}
_EXCLUSION = re.compile(r"(?:^|(?<=[.!?])\s+)(Excludes\b.*?(?:\.(?=\s|$)|$))", re.DOTALL)
_EXAMPLES = re.compile(r"^\s*Illustrative Examples?\s*:\s*(.*)$", re.IGNORECASE | re.MULTILINE)


def _verified_bytes(path: Path, sha256: str) -> bytes:
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != sha256:
        raise ValueError(f"SHA-256 mismatch for {path}")
    return payload


def _producer_tables(root: Path, pin: dict) -> tuple[pl.DataFrame, pl.DataFrame]:
    manifest_path = root / pin["path"]
    members = json.loads(_verified_bytes(manifest_path, pin["sha256"]))
    nodes_name, edges_name = "soc_nodes.parquet", "soc_edges.parquet"
    verified_members = []
    for name in (nodes_name, edges_name):
        if name not in members:
            raise ValueError(f"{manifest_path} has no pin for {name}")
        path = manifest_path.parent / name
        payload = _verified_bytes(path, members[name]["sha256"])
        if len(payload) != members[name]["size"]:
            raise ValueError(f"Size mismatch for {path}")
        verified_members.append(payload)
    nodes, edges = (pl.read_parquet(io.BytesIO(payload)) for payload in verified_members)
    return nodes, edges


def _validate_nodes(nodes: pl.DataFrame) -> None:
    if nodes.schema["code"] != pl.String:
        raise ValueError("Stage 4 SOC codes must be strings")
    for key in ("node_id", "code"):
        if nodes[key].null_count() or nodes[key].n_unique() != nodes.height:
            raise ValueError(f"Stage 4 SOC nodes require a unique nonnull {key}")
    if set(nodes.select("system", "vintage").iter_rows()) != {("soc", 2018)}:
        raise ValueError("Stage 4 nodes must belong to SOC 2018")
    counts = dict(nodes.group_by("level").len().iter_rows())
    if counts != _LEVEL_COUNTS:
        raise ValueError(f"Unexpected SOC 2018 level counts: {counts}")


def _hierarchy(nodes: pl.DataFrame, edges: pl.DataFrame) -> pl.DataFrame:
    _validate_nodes(nodes)
    hierarchy = edges.filter(pl.col("edge_type") == "hierarchy").select("child_id", "parent_id")
    node_ids = set(nodes["node_id"])
    if not (set(hierarchy["child_id"]) | set(hierarchy["parent_id"])) <= node_ids:
        raise ValueError("Stage 4 SOC hierarchy contains an unknown child or parent ID")
    if hierarchy["child_id"].n_unique() != hierarchy.height:
        raise ValueError("Stage 4 SOC hierarchy contains multiple parent edges for a child")
    parents = nodes.select(
        pl.col("node_id").alias("parent_id"),
        pl.col("code").alias("parent_code"),
        pl.col("level").alias("parent_level"),
    )
    joined = nodes.join(hierarchy, left_on="node_id", right_on="child_id", how="left").join(
        parents, on="parent_id", how="left", validate="m:1"
    )
    for level, parent_level in joined.select("level", "parent_level").iter_rows():
        if parent_level != _PARENT_LEVEL[level]:
            raise ValueError("Stage 4 SOC hierarchy requires one immediate parent per nonmajor node")
    return joined.select(
        pl.col("code").alias("soc_code"),
        "title",
        "level",
        "parent_code",
        pl.col("vintage").alias("soc_vintage"),
    ).sort("soc_code")


def _reconcile_structure(nodes: pl.DataFrame, payload: bytes) -> None:
    official = pl.read_csv(
        io.BytesIO(payload), schema_overrides={"code": pl.String, "parent_code": pl.String}
    )
    official_hierarchy = official.select("code", "level", "parent_code").rename({"code": "soc_code"})
    actual_hierarchy = nodes.select(official_hierarchy.columns)
    if not actual_hierarchy.equals(official_hierarchy.sort("soc_code")):
        raise ValueError("Stage 4 SOC codes or ancestry differ from the pinned SOC 2018 structure")


def _sheet(payload: bytes, header_row: int) -> pl.DataFrame:
    return (
        fastexcel.read_excel(payload)
        .load_sheet(0, header_row=header_row, dtypes="string")
        .to_polars()
        .with_row_index("source_row", offset=header_row + 2)
    )


def _definitions(
    payload: bytes, errata: dict
) -> Iterator[tuple[str, int, str, str, str | None, str | None]]:
    rows = _sheet(payload, header_row=7).select("SOC Code", "SOC Definition", "source_row")
    replacements = errata.get("replacements", {})
    if errata and metadata_digest(replacements) != errata.get("replacements_sha256"):
        raise ValueError("SHA-256 mismatch for SOC definition errata replacements")
    pending = set(replacements)
    for code, definition, row in rows.iter_rows():
        if not definition or not definition.strip():
            continue
        source_text = correction_id = None
        if code in replacements:
            replacement = replacements[code]
            if code not in pending or definition.count(replacement["before"]) != 1:
                raise ValueError(f"SOC definition errata expected one exact match for {code}")
            pending.remove(code)
            source_text = definition
            correction_id = errata["source_id"]
            definition = definition.replace(replacement["before"], replacement["after"])
        yield code, row, "definition", definition, source_text, correction_id
        for match in _EXCLUSION.finditer(definition):
            yield code, row, "exclusion", match[1], source_text, correction_id
        for match in _EXAMPLES.finditer(definition):
            yield code, row, "example", match[1], source_text, correction_id
    if pending:
        raise ValueError(f"SOC definition errata have no workbook rows for {', '.join(sorted(pending))}")


def _titles(payload: bytes) -> Iterator[tuple[str, int, str, str]]:
    rows = _sheet(payload, header_row=0).select(
        "2018 SOC Code", "2018 SOC Direct Match Title", "Illustrative Example", "source_row"
    )
    for code, title, flag, row in rows.iter_rows():
        marker = (flag or "").strip().lower()
        if marker not in {"", "x"}:
            raise ValueError(f"Unknown SOC illustrative example flag at row {row}: {flag!r}")
        if title and title.strip():
            yield code, row, "direct_match_title", title
            if marker:
                yield code, row, "example", title


def load_catalog(
    producer_root: Path, reference_root: Path, config: dict
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Verify and load the catalog section. Preserve unmatched content with a null SOC code."""
    nodes = _hierarchy(*_producer_tables(producer_root, config["producer_manifest"]))
    sources = config["sources"]
    payloads = {}
    for source_id in ("soc_structure", "soc_definitions", "soc_direct_match_titles"):
        source = sources[source_id]
        if source.get("taxonomy_edition") != "SOC 2018":
            raise ValueError(f"{source_id} requires a known SOC 2018 taxonomy edition")
        path = reference_root / source["path"]
        payloads[source_id] = _verified_bytes(path, source["sha256"])
    _reconcile_structure(nodes, payloads["soc_structure"])

    definitions = sources["soc_definitions"]
    definition_release = definitions["release"]
    errata = definitions.get("errata", {})
    derived_release = (
        f"{definition_release} + BLS {errata['release_date']} errata" if errata else definition_release
    )
    rows = [
        (
            field, value, "soc_definitions", derived_release, definition_release,
            code, row, source_text, correction_id,
        )
        for code, row, field, value, source_text, correction_id in _definitions(
            payloads["soc_definitions"], errata
        )
    ]
    title_release = sources["soc_direct_match_titles"]["release"]
    rows.extend(
        (field, value, "soc_direct_match_titles", title_release, title_release, code, row, None, None)
        for code, row, field, value in _titles(payloads["soc_direct_match_titles"])
    )
    content = pl.DataFrame(rows, schema=_CONTENT_SCHEMA, orient="row")
    detailed_codes = nodes.filter(pl.col("level") == "detailed")["soc_code"]
    content = content.with_columns(
        pl.when(pl.col("native_code").is_in(detailed_codes.implode()))
        .then(pl.col("native_code"))
        .otherwise(None)
        .alias("soc_code")
    ).select("soc_code", *_CONTENT_SCHEMA)
    return nodes, content
