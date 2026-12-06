"""Prepare immutable generation requests and import one code batch at a time."""

import argparse
import hashlib
import io
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .generate import build_requests, import_responses
from .inputs import load_eligible_inputs
from .review import (
    REVIEW_SEED,
    confusion_followup,
    draw_review_sample,
    grouped_yield,
    packets,
    reconcile,
    score_review,
    yield_counts,
)
from .screen import comparison_receipt, normalize, screen_candidates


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


def _rounds(run):
    chain = []
    seen = set()
    while run:
        path = run.resolve()
        if path in seen:
            raise ValueError("Cyclic prepare lineage")
        seen.add(path)
        receipt, requests, digest = _requests(path)
        if chain:
            child = chain[-1][1]
            if (
                child["previous_receipt_sha256"] != digest
                or child["attempt"] != receipt["attempt"] + 1
                or child["pilot_id"] != receipt["pilot_id"]
            ):
                raise ValueError("Invalid previous prepare lineage")
        chain.append((path, receipt, requests, digest))
        run = Path(receipt["previous_run"]) if receipt["previous_run"] else None
    return list(reversed(chain))


def _candidate_history(chain):
    origins = {}
    versions = {}
    batches = {}
    active_ids = set(chain[-1][2]["example_id"])
    for path, receipt, requests, digest in chain:
        for code, record in receipt["batches"].items():
            attempt = record["origin_attempt"]
            subset = requests.filter(pl.col("code") == code)
            subset_hash = _hash(subset.write_ndjson().encode())
            if attempt == receipt["attempt"]:
                origins[(code, attempt)] = (digest, subset_hash)
            parent = _origin_parent(record, digest)
            if (
                origins.get((code, attempt)) != (parent, subset_hash)
                or record["example_ids"] != subset["example_id"].to_list()
            ):
                raise ValueError(f"Invalid prepare batch lineage for {code}")
            directory = path / "batches" / code
            if not directory.exists() and path != chain[-1][0]:
                continue
            raw = (directory / "receipt.json").read_bytes()
            batch = json.loads(raw)
            if (
                batch["schema_version"] != 1
                or batch["batch_id"] != code
                or batch["origin_attempt"] != attempt
                or batch["parent_receipt_sha256"] != parent
                or batch["request_subset_sha256"] != subset_hash
                or batch["attempted"] != subset.height
                or batch["prompt_revision"] != record["prompt_revision"]
            ):
                raise ValueError(f"Invalid candidate lineage for {code}")
            files = batch["files"]
            responses = _verified(
                directory, "responses.jsonl", files["responses.jsonl"]
            )
            candidates = _verified(
                directory, "candidates.jsonl", files["candidates.jsonl"]
            )
            expected = import_responses(
                subset,
                pl.read_ndjson(responses, infer_schema_length=None),
                model_version=batch["model_version"],
                generation_config=batch["generation_config"],
            )
            if expected.write_ndjson().encode() != candidates:
                raise ValueError(
                    f"Candidate ledger differs from verified responses for {code}"
                )
            batch_key = f"{attempt}/{code}"
            if batches.setdefault(batch_key, _hash(raw)) != _hash(raw):
                raise ValueError(f"Conflicting receipts for carried batch {code}")
            for row in expected.iter_rows(named=True):
                eid = row["example_id"]
                versions[eid] = dict(
                    row, active=eid in active_ids, origin_attempt=attempt
                )
    if not active_ids <= versions.keys():
        raise ValueError("Incomplete active inventory")
    return pl.DataFrame(list(versions.values()), infer_schema_length=None).sort(
        "example_id"
    ), batches


def _artifact_set(directory, parent_hash, files, metadata=None):
    receipt = {
        "schema_version": 1,
        "parent_receipt_sha256": parent_hash,
        "files": {name: _hash(data) for name, data in files.items()},
        **(metadata or {}),
    }
    with TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / "publication"
        stage.mkdir()
        for name, data in files.items():
            (stage / name).write_bytes(data)
        payload = _json(receipt)
        (stage / "receipt.json").write_bytes(payload)
        _publish(stage, directory)
    return _hash(payload)


def verified_review(run):
    """Load the private key and screened ledger after checking both packet mappings."""
    _, _, prepare_hash = _requests(run)
    directory = run / "review"
    receipt = json.loads((directory / "receipt.json").read_bytes())
    revision = receipt["screening_revision"]
    screening = screening_directory(run, revision)
    raw = (screening / "receipt.json").read_bytes()
    screen_receipt = json.loads(raw)
    if revision and (
        screen_receipt["base_screening_sha256"]
        != _hash((run / "screening/receipt.json").read_bytes())
        or screen_receipt["files"]["collision_resolutions.json"] != revision
    ):
        raise ValueError("Invalid adjudicated screening lineage")
    if (
        screen_receipt["parent_receipt_sha256"] != prepare_hash
        or receipt["parent_receipt_sha256"] != _hash(raw)
        or receipt["seed"] != REVIEW_SEED
    ):
        raise ValueError("Invalid review lineage")
    screened = pl.read_parquet(
        _verified(
            screening,
            "candidates.parquet",
            screen_receipt["files"]["candidates.parquet"],
        )
    )
    files = {
        name: _verified(directory, name, receipt["files"][name])
        for name in (
            "primary.csv",
            "secondary.csv",
            "private_key.csv",
            "references.csv",
            "instructions.txt",
        )
    }
    key = pl.read_csv(
        files["private_key.csv"],
        schema_overrides={
            "review_id": pl.String,
            "second_review_id": pl.String,
            "example_id": pl.String,
            "needs_second_review": pl.Boolean,
        },
    )
    eligible = screened.filter(pl.col("active") & pl.col("mechanically_eligible"))
    if (
        key["example_id"].n_unique() != key.height
        or not set(key["example_id"]) <= set(eligible["example_id"])
        or not key["needs_second_review"].equals(key["second_review_id"].is_not_null())
    ):
        raise ValueError("Invalid private key membership")
    for name, expected in zip(
        ("primary.csv", "secondary.csv"),
        packets(key, eligible, seed=REVIEW_SEED),
        strict=True,
    ):
        if files[name] != expected.write_csv().encode():
            raise ValueError("Blind packet differs from the private key")
    return key, screened


def _prior_texts(chain):
    reviewed = set()
    for path, _, _, _ in chain:
        if (path / "review").is_dir():
            key, screened = verified_review(path)
            reviewed.update(key.join(screened, on="example_id")["normalized_text"])
    return reviewed


def _resolutions(path):
    if path is None:
        return {}, b"[]\n"
    rows = pl.read_csv(path, infer_schema=False)
    if set(rows.columns) != {"normalized_text", "selected_example_id", "rationale"}:
        raise ValueError("Invalid collision resolution columns")
    choices = {}
    for row in rows.iter_rows(named=True):
        key = row["normalized_text"]
        if (
            not key
            or normalize(key) != key
            or key in choices
            or not (row["rationale"] or "").strip()
        ):
            raise ValueError("Invalid collision resolution or missing rationale")
        choices[key] = row["selected_example_id"]
    return choices, _json(rows.sort("normalized_text").to_dicts())


def _yield_table(screened):
    groups = ["origin_attempt", "active", "code", "format"]
    totals = screened.group_by(groups).agg(
        pl.len().alias("attempted"),
        pl.col("mechanically_eligible").sum().alias("eligible"),
    )
    reasons = screened.explode("rejection_reasons").with_columns(
        pl.col("rejection_reasons").fill_null("none")
    )
    counts = reasons.group_by(*groups, "rejection_reasons").len(name="reason_count")
    return totals.join(counts, on=groups).sort(*groups, "rejection_reasons")


def screening_directory(run, revision):
    if revision is None:
        return run / "screening"
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{64}", revision):
        raise ValueError("Invalid screening revision")
    return run / "screening-revisions" / revision


def _publish_screening(
    directory, parent, screened, decisions, role_counts, role_digest, metadata
):
    buffer = io.BytesIO()
    screened.write_parquet(buffer)
    pending = comparison_receipt(screened, role_counts, role_table_sha256=role_digest)
    return _artifact_set(
        directory,
        parent,
        {
            "candidates.parquet": buffer.getvalue(),
            "yield.csv": _yield_table(screened).write_csv().encode(),
            "collision_resolutions.json": decisions,
            "index_comparison.json": _json(pending),
        },
        metadata,
    )


def _sample(args):
    run = args.run_dir
    chain = _rounds(run)
    _, receipt, _, parent = chain[-1]
    conf = json.loads(_verified(run, "config.json", receipt["config_sha256"]))
    refs = load_eligible_inputs(
        *(Path(receipt["input_paths"][k]) for k in ("descriptions", "index", "roles")),
        conf,
    )
    if not set(refs["kind"]) <= {"title", "definition", "index"}:
        raise ValueError("Unexpected reference kind in eligible projection")
    history, batches = _candidate_history(chain)
    choices, decisions = _resolutions(args.collision_resolutions)
    revision = _hash(decisions) if choices else None
    if (run / "review").is_dir():
        frozen = json.loads((run / "review/receipt.json").read_bytes())[
            "screening_revision"
        ]
        if args.collision_resolutions and revision != frozen:
            raise ValueError(
                "The review packet is frozen against a different screening revision"
            )
        if frozen and not args.collision_resolutions:
            decisions = _verified(
                screening_directory(run, frozen), "collision_resolutions.json", frozen
            )
            choices = {
                r["normalized_text"]: r["selected_example_id"]
                for r in json.loads(decisions)
            }
            revision = frozen
    role_counts = {
        k: conf["sources"]["index_roles"]["counts"][k] for k in ("validation", "test")
    }
    role_digest = conf["sources"]["index_roles"]["sha256"]
    screened = screen_candidates(history, refs)
    screening_hash = _publish_screening(
        screening_directory(run, None),
        parent,
        screened,
        b"[]\n",
        role_counts,
        role_digest,
        {"batch_receipts": batches},
    )
    if revision:
        directory = screening_directory(run, revision)
        directory.parent.mkdir(exist_ok=True)
        screened = screen_candidates(history, refs, resolutions=choices)
        screening_hash = _publish_screening(
            directory,
            parent,
            screened,
            decisions,
            role_counts,
            role_digest,
            {"batch_receipts": batches, "base_screening_sha256": screening_hash},
        )
    if args.comparison_receipt:
        evidence = comparison_receipt(
            screened,
            role_counts,
            json.loads(args.comparison_receipt.read_bytes()),
            role_table_sha256=role_digest,
        )
        if evidence["status"] != "unavailable":
            comparison_dir = (
                run / "index-comparison-revisions" / revision
                if revision
                else run / "index-comparison"
            )
            comparison_dir.parent.mkdir(exist_ok=True)
            _artifact_set(
                comparison_dir,
                screening_hash,
                {"index_comparison.json": _json(evidence)},
            )
    key = draw_review_sample(
        screened, seed=REVIEW_SEED, prior_reviewed_texts=_prior_texts(chain[:-1])
    )
    primary, secondary = packets(key, screened, seed=REVIEW_SEED)
    instructions = (
        "Review independently with the supplied Census 2022 reference file. Record review_id, "
        "your stable reviewer_id, your best six-digit code or a broader/ambiguous judgment, "
        "a short rationale and the cited Census locator. The two passes require distinct reviewers.\n"
    )
    _artifact_set(
        run / "review",
        screening_hash,
        {
            "private_key.csv": key.write_csv().encode(),
            "primary.csv": primary.write_csv().encode(),
            "secondary.csv": secondary.write_csv().encode(),
            "references.csv": refs.write_csv().encode(),
            "instructions.txt": instructions.encode(),
        },
        {"seed": REVIEW_SEED, "screening_revision": revision},
    )


def _first_yield(chain, screened, references):
    first, _, requests, prepare_hash = chain[0]
    missing_rows = []
    if (first / "screening/receipt.json").exists():
        directory = first / "screening"
        receipt = json.loads((directory / "receipt.json").read_bytes())
        if receipt["parent_receipt_sha256"] != prepare_hash:
            raise ValueError("Invalid initial screening lineage")
        frame = pl.read_parquet(
            _verified(
                directory, "candidates.parquet", receipt["files"]["candidates.parquet"]
            )
        )
    elif len(chain) == 1:
        frame = screened
    else:
        # Sampling froze all verified receipts, including originals carried into
        # later rounds. Recompute eligibility with only first-round peers present.
        originals = screened.filter(pl.col("origin_attempt") == 1).with_columns(
            pl.lit(True).alias("active")
        )
        frame = (
            screen_candidates(originals, references) if originals.height else originals
        )
        missing = requests.join(frame.select("example_id"), on="example_id", how="anti")
        missing_rows = [
            dict(
                row,
                origin_attempt=1,
                active=True,
                response_status="missing",
                mechanically_eligible=False,
                rejection_reasons=["missing_response"],
            )
            for row in missing.select("code", "format").to_dicts()
        ]
    rows = frame.filter(pl.col("active")).to_dicts() + missing_rows
    return {**yield_counts(rows), "by_attempt_code_format": grouped_yield(rows)}


def _earlier_confusions(chain):
    prior = {}
    for run, _, _, _ in chain[:-1]:
        published = run / "report.json"
        if not published.exists():
            continue
        directory = published.resolve().parent
        if directory.parent != run / "reports":
            raise ValueError("Invalid historical report location")
        review = (run / "review/receipt.json").read_bytes()
        locked = (run / "judgments/receipt.json").read_bytes()
        receipt = json.loads((directory / "receipt.json").read_bytes())
        if json.loads(locked)["parent_receipt_sha256"] != _hash(review) or receipt[
            "parent_receipt_sha256"
        ] != _hash(locked):
            raise ValueError("Invalid historical report linkage")
        report = json.loads(
            _verified(directory, "report.json", receipt["files"]["report.json"])
        )
        for finding in report["confusion_followup"]:
            if finding["status"] == "resolved":
                prior.pop(tuple(finding["codes"]), None)
        for finding in report["recurring_confusion"]:
            prior[tuple(finding["codes"])] = finding
    return list(prior.values())


def _attach_confusion_notes(result, raw, locators):
    fields = {
        "code_a",
        "code_b",
        "reference_locator",
        "distinction",
        "observed_problem",
        "corrective_action",
    }
    notes = pl.read_csv(raw, infer_schema=False)
    if set(notes.columns) != fields:
        raise ValueError(f"Expected confusion note fields: {sorted(fields)}")
    observed = {tuple(row["codes"]): row for row in result["recurring_confusion"]}
    for row in notes.iter_rows(named=True):
        pair = (row["code_a"], row["code_b"])
        if (
            pair not in observed
            or "diagnosis" in observed[pair]
            or row["reference_locator"] not in locators
            or any(not (value or "").strip() for value in row.values())
        ):
            raise ValueError(f"Invalid or duplicated confusion diagnosis for {pair}")
        observed[pair]["diagnosis"] = row


def _report(args):
    run = args.run_dir
    chain = _rounds(run)
    receipt = chain[-1][1]
    config = json.loads(_verified(run, "config.json", receipt["config_sha256"]))
    directory = run / "review"
    review_raw = (directory / "receipt.json").read_bytes()
    files = json.loads(review_raw)["files"]
    refs = pl.read_csv(
        _verified(directory, "references.csv", files["references.csv"]),
        infer_schema=False,
    )
    config.update(
        reference_codes=set(refs["code"]), reference_locators=set(refs["locator"])
    )
    raw = {
        f"{phase}.csv": getattr(args, phase).read_bytes()
        for phase in ("primary", "secondary", "resolutions")
    }
    frames = {name: pl.read_csv(data, infer_schema=False) for name, data in raw.items()}
    for phase in ("primary", "secondary"):
        frame = frames[f"{phase}.csv"]
        if set(frame["review_pass"]) != {phase}:
            raise ValueError(f"Incorrect review round in {phase} file")
    judgments = pl.concat([frames["primary.csv"], frames["secondary.csv"]])
    resolutions = frames["resolutions.csv"]
    key = pl.read_csv(
        _verified(directory, "private_key.csv", files["private_key.csv"]),
        infer_schema=False,
    ).with_columns(
        pl.col("needs_second_review")
        .str.to_lowercase()
        .replace_strict({"true": True, "false": False})
    )
    reconcile(key, judgments, resolutions, config)
    locked = _artifact_set(run / "judgments", _hash(review_raw), raw)
    key, screened = verified_review(run)
    activity_bytes = args.activity_checks.read_bytes()
    comparison_bytes = args.comparison.read_bytes() if args.comparison else None
    result = score_review(
        key,
        judgments,
        resolutions,
        screened,
        config,
        comparison=json.loads(comparison_bytes)
        if comparison_bytes is not None
        else None,
        activity_checks=pl.read_csv(activity_bytes, infer_schema=False),
    )
    result["yield"]["first_attempt"] = _first_yield(chain, screened, refs)
    result["confusion_followup"] = confusion_followup(
        _earlier_confusions(chain), result
    )
    if any(r["status"] != "resolved" for r in result["confusion_followup"]):
        result["decision"] = "revise"
    evidence = {"activity_checks.csv": activity_bytes}
    if args.confusion_notes:
        raw_notes = args.confusion_notes.read_bytes()
        _attach_confusion_notes(result, raw_notes, config["reference_locators"])
        evidence["confusion_notes.csv"] = raw_notes
    if comparison_bytes is not None:
        evidence["comparison.json"] = comparison_bytes
    version = _hash(
        _json(
            {
                "judgments_sha256": locked,
                "evidence": {name: _hash(data) for name, data in evidence.items()},
            }
        )
    )
    destination = run / "reports" / version
    destination.parent.mkdir(exist_ok=True)
    _artifact_set(destination, locked, {"report.json": _json(result), **evidence})
    # The initial result remains addressable when comparison evidence arrives later.
    try:
        (run / "report.json").symlink_to(destination.relative_to(run) / "report.json")
    except FileExistsError:
        pass
    print(destination / "report.json")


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
    sample = commands.add_parser("sample")
    sample.add_argument("--run-dir", type=Path, required=True)
    sample.add_argument("--collision-resolutions", type=Path)
    sample.add_argument("--comparison-receipt", type=Path)
    sample.set_defaults(action=_sample)
    report = commands.add_parser("report")
    for name in ("run-dir", "primary", "secondary", "resolutions", "activity-checks"):
        report.add_argument("--" + name, type=Path, required=True)
    report.add_argument("--comparison", type=Path)
    report.add_argument("--confusion-notes", type=Path)
    report.set_defaults(action=_report)
    args = parser.parse_args(argv)
    args.action(args)


if __name__ == "__main__":
    main()
