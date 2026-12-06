"""Prepare immutable generation requests and import one code batch at a time."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .generate import build_requests, import_responses
from .inputs import load_eligible_inputs


def _json(value):
    return (
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _verified(directory, name, digest):
    data = (directory / name).read_bytes()
    if _hash(data) != digest:
        raise ValueError(f"Digest mismatch for {directory.name}/{name}")
    return data


def _publish(stage, destination):
    """Rename one complete directory, accepting byte-identical stage replays."""
    try:
        stage.rename(destination)
    except OSError:
        if not destination.is_dir():
            raise
        for file in stage.rglob("*"):
            if file.is_file():
                prior = destination / file.relative_to(stage)
                if not prior.is_file() or prior.read_bytes() != file.read_bytes():
                    raise ValueError(
                        f"Conflicting immutable publication at {prior}"
                    ) from None


def _requests(run):
    receipt_bytes = (run / "receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    _verified(run, "config.json", receipt["config_sha256"])
    data = _verified(run, "requests.jsonl", receipt["requests_sha256"])
    return receipt, pl.read_ndjson(data, infer_schema_length=None), _hash(receipt_bytes)


def _check_revision(config, prior_config, replaced, requests, previous):
    if config["sources"] != prior_config["sources"]:
        raise ValueError("Revision changed pinned sources")
    quota_columns = ["code", "format"]

    def quotas(frame):
        return frame.group_by(quota_columns).len().sort(quota_columns)

    if not quotas(requests).equals(quotas(previous)):
        raise ValueError("Revision changed per-code format quotas")
    def effective_plan(design, code):
        return {"prompt_revision": design["prompt_revision"], **design["cohort"][code]}

    for code in config["cohort"].keys() - replaced:
        if effective_plan(config, code) != effective_plan(prior_config, code):
            raise ValueError(f"Revision changed the carried design for {code}")

    def carried(frame):
        return (
            frame.filter(~pl.col("code").is_in(replaced))
            .drop("example_id")
            .sort("code", "slot")
        )

    if not carried(requests).equals(carried(previous)):
        raise ValueError("Revision changed frozen carried prompts or assignments")


def _origin_parent(batch_record, prepare_hash):
    return batch_record.get("origin_prepare_sha256", prepare_hash)


def _prepare(args):
    config = json.loads(args.config.read_bytes())
    pilot_id = config["pilot_id"]
    plans = config["cohort"]
    replace = set(plans)
    attempt = 1
    previous_hash = None
    prior = args.previous_run
    if bool(prior) != bool(args.replace_codes):
        raise ValueError(
            "Both previous run and replacement codes are required for revision"
        )
    if prior:
        receipt, previous, previous_hash = _requests(prior)
        replace = set(args.replace_codes.split(","))
        if prior.resolve() == args.run_dir.resolve() or not replace <= plans.keys():
            raise ValueError(
                "Expected a fresh revision directory and known replacement codes"
            )
        if receipt["pilot_id"] != pilot_id or set(previous["code"]) != plans.keys():
            raise ValueError("Revision changed pilot or cohort")
        attempt = receipt["attempt"] + 1
    references = load_eligible_inputs(args.descriptions, args.index, args.roles, config)
    requests = build_requests(references, config, pilot_id=pilot_id, attempt=attempt)
    if prior:
        prior_config = json.loads(
            _verified(prior, "config.json", receipt["config_sha256"])
        )
        _check_revision(config, prior_config, replace, requests, previous)
        requests = pl.concat(
            [
                requests.filter(pl.col("code").is_in(replace)),
                previous.filter(~pl.col("code").is_in(replace)),
            ]
        )
    requests = requests.sort("code", "slot")
    args.run_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.run_dir.parent) as tmp:
        stage = Path(tmp) / "publication"
        stage.mkdir()
        data = requests.write_ndjson().encode()
        (stage / "requests.jsonl").write_bytes(data)
        (stage / "config.json").write_bytes(_json(config))
        batches = {}
        for (code,), batch in requests.partition_by("code", as_dict=True).items():
            batches[code] = {
                "origin_attempt": attempt
                if code in replace
                else receipt["batches"][code]["origin_attempt"],
                "example_ids": batch["example_id"].to_list(),
                "prompt_revision": batch["prompt_revision"][0],
            }
            if code not in replace:
                batches[code]["origin_prepare_sha256"] = _origin_parent(
                    receipt["batches"][code], previous_hash
                )
            if prior and code not in replace and (prior / "batches" / code).is_dir():
                source = prior / "batches" / code
                frozen = json.loads((source / "receipt.json").read_bytes())
                if (
                    frozen["parent_receipt_sha256"]
                    != batches[code]["origin_prepare_sha256"]
                ):
                    raise ValueError(f"Prior batch parent mismatch for {code}")
                if frozen["request_subset_sha256"] != _hash(
                    batch.write_ndjson().encode()
                ):
                    raise ValueError(f"Prior batch digest mismatch for {code}")
                for name, digest in frozen["files"].items():
                    _verified(source, name, digest)
                shutil.copytree(source, stage / "batches" / code)
        (stage / "receipt.json").write_bytes(
            _json(
                {
                    "schema_version": 1,
                    "source_sha256": {
                        k: v["sha256"] for k, v in config["sources"].items()
                    },
                    "pilot_id": pilot_id,
                    "attempt": attempt,
                    "previous_receipt_sha256": previous_hash,
                    "previous_run": str(prior.resolve()) if prior else None,
                    "input_paths": {
                        key: str(getattr(args, key).resolve())
                        for key in ("descriptions", "index", "roles")
                    },
                    "replace_codes": sorted(replace),
                    "config_sha256": _hash(_json(config)),
                    "requests_sha256": _hash(data),
                    "batches": batches,
                }
            )
        )
        _publish(stage, args.run_dir)


def _ingest(args):
    receipt, requests, parent_hash = _requests(args.run_dir)
    code = args.batch_id
    if code not in receipt["batches"]:
        raise ValueError("Unknown batch ID")
    batch = requests.filter(pl.col("code") == code)
    raw = args.responses.read_bytes()
    responses = pl.read_ndjson(raw, infer_schema_length=None)
    settings = json.loads(args.generation_config.read_bytes())
    ledger = import_responses(
        batch, responses, model_version=args.model_version, generation_config=settings
    )
    root = args.run_dir / "batches"
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "publication"
        stage.mkdir()
        files = {
            "responses.jsonl": raw,
            "candidates.jsonl": ledger.write_ndjson().encode(),
        }
        for name, data in files.items():
            (stage / name).write_bytes(data)
        (stage / "receipt.json").write_bytes(
            _json(
                {
                    "schema_version": 1,
                    "parent_receipt_sha256": _origin_parent(
                        receipt["batches"][code], parent_hash
                    ),
                    "origin_attempt": receipt["batches"][code]["origin_attempt"],
                    "batch_id": code,
                    "prompt_revision": batch["prompt_revision"][0],
                    "model_version": args.model_version,
                    "generation_config": settings,
                    "attempted": ledger.height,
                    "request_subset_sha256": _hash(batch.write_ndjson().encode()),
                    "files": {name: _hash(data) for name, data in files.items()},
                }
            )
        )
        _publish(stage, root / code)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    for name in ("descriptions", "index", "roles", "config", "run-dir"):
        prepare.add_argument(f"--{name}", type=Path, required=True)
    prepare.add_argument("--previous-run", type=Path)
    prepare.add_argument("--replace-codes")
    prepare.set_defaults(action=_prepare)
    ingest = commands.add_parser("ingest")
    for name in ("run-dir", "responses", "generation-config"):
        ingest.add_argument(f"--{name}", type=Path, required=True)
    ingest.add_argument("--batch-id", required=True)
    ingest.add_argument("--model-version", required=True)
    ingest.set_defaults(action=_ingest)
    args = parser.parse_args(argv)
    args.action(args)


if __name__ == "__main__":
    main()
