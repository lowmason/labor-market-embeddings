"""Prepare verified inputs for local synthetic NAICS scale runs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified, screening_directory
from .inputs import load_eligible_inputs
from .scale_design import build_manifest, pilot_design

_CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
PILOT_CONFIG = _CONFIG_DIR / "synthetic_naics_pilot.json"
SCALE_CONFIG = _CONFIG_DIR / "synthetic_naics_scale.json"
_PREPARED_FILES = ("config.json", "references.parquet", "manifest.parquet")


def _pilot_config(run: Path, pins: dict, source_config: dict) -> tuple[dict, str]:
    report_file = (run / "report.json").resolve()
    if report_file.parent.parent != (run / "reports").resolve():
        raise ValueError(
            "Final pilot report must resolve inside the run's reports directory"
        )
    report = json.loads(
        _verified(report_file.parent, report_file.name, pins["report_sha256"])
    )
    report_receipt = json.loads(
        _verified(report_file.parent, "receipt.json", pins["report_receipt_sha256"])
    )
    if (
        report.get("decision") != "scale"
        or report_receipt.get("files", {}).get("report.json") != pins["report_sha256"]
    ):
        raise ValueError(
            "Pilot report must authorize scale and match its final receipt"
        )
    for file, digest in report_receipt["files"].items():
        if file != "report.json":
            _verified(report_file.parent, file, digest)

    # Follow the frozen pilot report back to the preparation that locked its plans.
    parent = report_receipt
    for directory in (run / "judgments", run / "review"):
        parent = _pilot_parent(directory, parent)
    screening = screening_directory(run, parent.get("screening_revision"))
    parent = _pilot_parent(screening, parent)
    prepare = _pilot_parent(run, parent)
    config_hash = prepare["config_sha256"]
    config = json.loads(_verified(run, "config.json", config_hash))
    source_hashes = {
        key: value["sha256"] for key, value in source_config["sources"].items()
    }
    if (
        prepare["attempt"] != pins["attempt"]
        or prepare["pilot_id"] != config["pilot_id"]
        or config["pilot_id"] != source_config["pilot_id"]
        or config["sources"] != source_config["sources"]
        or prepare["source_sha256"] != source_hashes
        or config["cohort"].keys() != source_config["cohort"].keys()
    ):
        raise ValueError(
            "Final pilot configuration differs from its pinned source or lineage"
        )
    return config, config_hash


def _pilot_parent(directory: Path, child: dict) -> dict:
    raw = (directory / "receipt.json").read_bytes()
    if _hash(raw) != child.get("parent_receipt_sha256"):
        raise ValueError(f"Invalid pilot receipt lineage at {directory.name}")
    return json.loads(raw)


def _prepare(args: argparse.Namespace) -> None:
    settings_raw = SCALE_CONFIG.read_bytes()
    settings = json.loads(settings_raw)
    pilot_pins = settings["pilot"]
    source_config = json.loads(
        _verified(
            PILOT_CONFIG.parent, PILOT_CONFIG.name, pilot_pins["source_config_sha256"]
        )
    )
    pilot_config, pilot_config_hash = _pilot_config(
        args.pilot_run_dir, pilot_pins, source_config
    )
    references = load_eligible_inputs(
        args.descriptions, args.index, args.roles, source_config
    )
    if (
        references.filter(pl.col("kind") == "index").height
        != settings["eligible_index_count"]
    ):
        raise ValueError("Unexpected eligible index reference count")
    manifest = build_manifest(references, set(pilot_config["cohort"]), settings)
    cohort = pilot_design(pilot_config["cohort"], manifest, references)
    config = {**settings, "sources": source_config["sources"], "pilot_cohort": cohort}

    args.run_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.run_dir.parent) as temporary:
        stage = Path(temporary) / "prepare"
        stage.mkdir()
        (stage / "config.json").write_bytes(_json(config))
        references.write_parquet(stage / "references.parquet")
        manifest.write_parquet(stage / "manifest.parquet")
        receipt = {
            "schema_version": 1,
            "stage": "prepare",
            "run_id": settings["run_id"],
            "settings_sha256": _hash(settings_raw),
            "pilot_report_sha256": pilot_pins["report_sha256"],
            "pilot_report_receipt_sha256": pilot_pins["report_receipt_sha256"],
            "pilot_config_sha256": pilot_config_hash,
            "source_sha256": {
                key: pins["sha256"] for key, pins in config["sources"].items()
            },
            "files": {
                file: _hash((stage / file).read_bytes()) for file in _PREPARED_FILES
            },
        }
        (stage / "receipt.json").write_bytes(_json(receipt))
        _publish(stage, args.run_dir)


def load_prepared(
    run: Path, *, expected_receipt_sha256: str | None = None
) -> tuple[dict, pl.DataFrame, pl.DataFrame, str]:
    """Read verified config, references, manifest and the prepare receipt digest."""
    raw = (run / "receipt.json").read_bytes()
    receipt_hash = _hash(raw)
    if expected_receipt_sha256 is not None and receipt_hash != expected_receipt_sha256:
        raise ValueError("Digest mismatch for scale prepare receipt")
    receipt = json.loads(raw)
    if (
        receipt.get("schema_version") != 1
        or receipt.get("stage") != "prepare"
        or set(receipt.get("files", {})) != set(_PREPARED_FILES)
    ):
        raise ValueError("Invalid scale prepare receipt")
    files = {
        file: _verified(run, file, receipt["files"][file]) for file in _PREPARED_FILES
    }
    return (
        json.loads(files["config.json"]),
        pl.read_parquet(files["references.parquet"]),
        pl.read_parquet(files["manifest.parquet"]),
        receipt_hash,
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    for name in ("descriptions", "index", "roles", "pilot-run-dir", "run-dir"):
        prepare.add_argument(f"--{name}", type=Path, required=True)
    prepare.set_defaults(handler=_prepare)
    args = parser.parse_args(argv)
    args.handler(args)


if __name__ == "__main__":
    main()
