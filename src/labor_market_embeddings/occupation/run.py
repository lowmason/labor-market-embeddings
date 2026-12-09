"""Publish the verified Stage 9 public occupation reference bundle."""

import argparse
import ctypes
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from ..retrieval.admission import metadata_digest
from .catalog import load_catalog
from .census import load_census
from .evidence import inventory_evidence
from .onet import aggregate_profiles, load_onet


def _publish(directory: Path, out: Path) -> None:
    """Atomically rename without replacing even an empty competing directory."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        result = libc.renamex_np(os.fsencode(directory), os.fsencode(out), 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        result = libc.renameat2(-100, os.fsencode(directory), -100, os.fsencode(out), 1)
    elif os.name == "nt":
        directory.rename(out)
        return
    else:
        raise OSError("Atomic no-replace directory rename unavailable on this platform")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), out)


def _json(path, document):
    path.write_text(json.dumps(document, sort_keys=True, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def _roles(producer_root, config):
    rows = inventory_evidence(producer_root, config)
    for row in rows:
        if row["manifest"] and row["manifest_status"] != "verified":
            raise ValueError(f"{row['source_id']} manifest: {row['manifest_status']}")
        for authority in row["authority_receipts"]:
            if authority["status"] != "verified":
                raise ValueError(f"{row['source_id']} authority: {authority}")
    return sorted(rows, key=lambda r: tuple(r[k] for k in
                  ("consumer", "source_id", "release", "partition", "role")))


def build_stage9(config_path: Path, producer_root: Path, reference_root: Path, out: Path) -> Path:
    """Verify inputs and publish a complete bundle under a previously unused path."""
    if os.path.lexists(out):
        raise FileExistsError(out)
    raw = config_path.read_bytes()
    config = json.loads(raw)
    roles = _roles(producer_root, config["evidence"])
    nodes, content = load_catalog(producer_root, reference_root, config["catalog"])
    detailed = nodes.filter(pl.col("level") == "detailed")["soc_code"]
    mappings, native, profiles = load_onet(reference_root, config["onet"], nodes)
    aggregate = aggregate_profiles(mappings, profiles, tuple(detailed))
    census = load_census(reference_root, config["census"], nodes)
    tables = {
        "soc_catalog": nodes.sort("soc_code"),
        "occupation_content": content.sort("source_id", "source_row", "field", "text"),
        "onet_mappings": mappings.sort("native_code"),
        "onet_content": native.sort("field", "source_row"),
        "onet_child_profiles": profiles.sort("native_code", "field", "element_id", "scale_id"),
        "onet_soc_profiles": aggregate,
        "census_mappings": census.sort("native_code"),
    }
    field_counts = {}
    for field in ("definition", "example", "exclusion", "direct_match_title"):
        rows = content.filter(pl.col("field") == field)
        covered = rows["soc_code"].drop_nulls().n_unique()
        field_counts[field] = {"rows": len(rows), "covered": covered,
                               "absent": len(detailed) - covered,
                               "unmatched_rows": rows["soc_code"].null_count()}
    census_counts = Counter(dict.fromkeys(("exact", "ambiguous", "special", "unmatched"), 0))
    census_counts.update(census["status"])
    onet_counts = Counter(dict.fromkeys(("mapped", "unresolved"), 0))
    onet_counts.update(mappings["status"])
    report = {
        "schema_version": 1,
        "config_sha256": hashlib.sha256(raw).hexdigest(),
        "input_lock_digest": metadata_digest(config),
        "release_metadata": config,
        "detailed_soc_count": len(detailed),
        "census_2018": {"codes": len(census), "special_codes": (census["status"] == "special").sum(),
                       "mapped_soc": census["candidate_soc_codes"].explode().drop_nulls().n_unique()},
        "mapping_counts": {"census": census_counts, "onet": onet_counts},
        "row_counts": {name: len(table) for name, table in tables.items()},
        "bls_field_coverage": field_counts,
        "onet_socs_without_profiles": aggregate.filter(pl.col("field").is_null()).height,
        "onet_profile_summary_rows": Counter(aggregate["weight_scheme"]),
        "onet_profile_native_occupations": profiles["native_code"].n_unique(),
        "onet_profile_absent_soc_by_field": {
            field: len(detailed) - aggregate.filter(
                (pl.col("field") == field) & (pl.col("weight_scheme") == "equal")
                & (pl.col("n_observed") > 0)
            )["soc_code"].n_unique() for field in sorted(set(profiles["field"]))
        },
        "onet_native_fields": Counter(native["field"]),
        "onet_profile_fields": Counter(profiles["field"]),
        "onet_profile_weight": {"scheme": "equal among mapped children",
                                "sensitivity": "leave_one_out",
                                "per_record_coverage": ["n_mapped", "n_observed", "observed_weight"]},
        "survey_weight_availability": config["census"].get("observation_coverage", {}),
        "disposition_totals": Counter(row["disposition"] for row in roles),
        "downstream_gates": [{k: row[k] for k in ("consumer", "source_id", "release", "partition",
                              "role", "disposition", "blockers", "known_overlap", "exposure_status",
                              "admission_status", "sealed_read_gate")} for row in roles],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent, prefix=f".{out.name}-") as stage:
        directory = Path(stage) / "bundle"
        directory.mkdir()
        for name, table in tables.items():
            table.write_parquet(directory / f"{name}.parquet", row_group_size=65536)
        _json(directory / "source_roles.json", roles)
        _json(directory / "report.json", report)
        manifest = {}
        for path in sorted(directory.iterdir()):
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            manifest[path.name] = {"size": path.stat().st_size, "sha256": digest}
        _json(directory / "outputs.json", manifest)
        _publish(directory, out)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("config", "producer-root", "reference-root", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    build_stage9(args.config, args.producer_root, args.reference_root, args.out)


if __name__ == "__main__":
    main()
