"""Deletion-only Wave 8 qualification and independent replay authentication."""

import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release as release
from . import scale_wave8_requalification as source
from .cli import _hash, _json
from .scale_resume import _owned_bytes, _owned_path
from .scale_wave5_release import verify_clear_comparison
from .scale_wave7_requalification_qualification import _publish_node
from .scale_wave7_requalification_release import _release_lock, survivor_subset

COUNTS_SHA256 = "e60e51c255dd7fa371e9a12ef1b8ed78e7bebda4d7d3f67a3338276483bb4e45"
SURVIVOR_SHA256 = "734735d569a8140dc96b0355a87f0179813324fd59cea68e4d3554e412e5e566"
REPLAY_SHA256 = "dc97bcacb73b822a68814f9c7224c81c3e3bef0804ef5e806ffbcfa11657dcc2"
REPLAY_REVIEWER = "plan14-independent-replay-reviewer"


def _selection(stop, wire):
    corpus = survivor_subset(stop.corpus, wire)
    if not 0 < corpus.height < stop.corpus.height:
        raise ValueError("Expected a strict survivor subset")
    source.check_protection(stop.protection, corpus)
    return corpus


def _opened_gaps(corpus, opened):
    return opened * len(release.SLOT_FORMAT) - corpus.height


def _check_exclusion(run, wire, exclusion):
    payloads = {"counts.json": _json(exclusion), "survivors.jsonl": wire}
    if (
        _hash(wire) != SURVIVOR_SHA256
        or _hash(payloads["counts.json"]) != COUNTS_SHA256
        or not release._same_wave8_artifacts(run / "exclusion", payloads)
    ):
        raise ValueError("Unbound exclusion evidence")


def _aggregate_report(stop, corpus, assembly, comparison):
    manifest = stop.manifest.filter(pl.col("wave") <= 8)
    latest = stop.report["wave_qualifications"][-1]
    report = release.coverage_report(
        corpus, manifest, [latest], comparison, assembly_sha256=assembly
    )
    exceptions = sum(
        n == 1 for n in stop.protection["required_activity_counts"].values()
    )
    if (
        set(report["blocking_gates"]) != {"full_inventory", "quota_slots"}
        or report["intended_codes"] != 800
        or exceptions != 44
        or len(latest["recurring_pairs"]) != 12
        or any(
            latest[key]
            for key in (
                "pending_semantic_codes",
                "exhausted_semantic_codes",
                "deferred_semantic_codes",
                "unrepairable_semantic_codes",
            )
        )
        or corpus.select("code", "slot").n_unique() != corpus.height
        or any(
            release.SLOT_FORMAT.get(slot) != fmt
            for slot, fmt in corpus.select("slot", "format").iter_rows()
        )
    ):
        raise ValueError("Survivor qualification held")
    gaps = _opened_gaps(corpus, report["intended_codes"])
    if sum(entry["deficit"] for entry in report["deficits"]) != gaps:
        raise ValueError("Inconsistent quota totals")
    return {
        "schema_version": 1,
        "wave": 8,
        "decision": "pass",
        "status": "partial",
        "blocking_gates": report["blocking_gates"],
        "comparison_status": "clear",
        "fitting_status": "out_of_scope",
        "opened_codes": report["intended_codes"],
        "opened_quota_gaps": gaps,
        "full_quota_gaps": release.CODE_COUNT * len(release.SLOT_FORMAT)
        - corpus.height,
        "counts": {**stop.report["counts"], "admitted": corpus.height},
        "wave8_activity_codes": len(stop.protection["activities"]),
        "wave8_scope_exceptions": exceptions,
        "resolved_recurring_pairs": len(latest["recurring_pairs"]),
        "semantic_failures": 0,
        "fixed_rate_failures": 0,
        "first_round_sha256": _hash(_json(latest["first_round"])),
        "wave_rates_sha256": _hash(_json(latest["wave_rates"])),
        "query_column": "description",
    }


def _check_source(stop):
    """Verify the public stop object's mutable inputs against its signed source."""
    _, files = source._receipt_files(
        stop.artifact_root,
        source.RELEASE_PATH,
        source.PINS[f"{source.RELEASE_PATH}/receipt.json"],
    )
    manifest_path = "scale-2022/manifest.parquet"
    manifest = _owned_bytes(
        stop.artifact_root, manifest_path, source.PINS[manifest_path]
    )
    if (
        not stop.corpus.equals(pl.read_parquet(files["corpus.parquet"]))
        or _json(stop.report) != files["report.json"]
        or not stop.manifest.equals(pl.read_parquet(manifest))
        or _hash(_json(stop.protection))
        != release._wave8_binding()["protection_sha256"]
    ):
        raise ValueError("Signed qualification inputs changed")


def _qualify(stop, wire, exclusion, run, *, existing_only, repeat):
    _check_exclusion(run, wire, exclusion)
    _check_source(stop)
    corpus = _selection(stop, wire).rechunk()
    buffer = io.BytesIO()
    corpus.write_parquet(buffer)
    parents = {
        "held_release": source.PINS[f"{source.RELEASE_PATH}/receipt.json"],
        "held_qualification": source.PINS[f"{source.QUALIFICATION}/receipt.json"],
        "exclusion": COUNTS_SHA256,
        "survivors": SURVIVOR_SHA256,
    }
    assembly = _hash(_json({**parents, "corpus": _hash(buffer.getvalue())}))
    template = _json(release.comparison_template(corpus, assembly))
    assembly_receipt = _publish_node(
        run,
        "assembly",
        {
            "corpus.parquet": buffer.getvalue(),
            "candidates.jsonl": wire,
            "comparison-template.json": template,
        },
        parents,
        existing_only=existing_only,
    )
    if repeat:
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory / "candidates.jsonl").write_bytes(wire)
            (directory / "comparison-template.json").write_bytes(template)
            output = directory / "comparison.json"
            source._repeat_comparison(directory, output)
            raw = output.read_bytes()
    else:
        raw = _owned_path(run, "qualification/comparison.json").read_bytes()
    verify_clear_comparison(corpus, assembly, raw)
    report = _aggregate_report(stop, corpus, assembly, json.loads(raw))
    _publish_node(
        run,
        "qualification",
        {"report.json": _json(report), "comparison.json": raw},
        {**parents, "assembly": assembly_receipt},
        existing_only=existing_only,
    )
    return run / "qualification/receipt.json"


def _bound_run(stop, run):
    expected = _owned_path(stop.artifact_root, source.RUN_NAME)
    if Path(run).resolve() != expected.resolve():
        raise ValueError("Unexpected scoped release location")
    return expected


def _gate(run, stage, action, existing_only):
    with _release_lock(run):
        if _owned_path(run, "hold").exists():
            raise ValueError("Wave 8 requalification held")
        try:
            return action()
        except (Exception, pl.exceptions.PanicException):
            if not existing_only:
                _publish_node(
                    run,
                    "hold",
                    {"status.json": _json({"stage": stage, "decision": "hold"})},
                    {},
                )
    raise ValueError("Wave 8 requalification held")


def qualify_survivors(
    stop: source.Wave8Stop,
    survivor_bytes: bytes,
    exclusion_receipt: dict,
    run: Path,
    *,
    existing_only=False,
) -> Path:
    """Derive a release from verified ordinary evidence and a fresh isolated comparison."""
    run = _bound_run(stop, run)
    return _gate(
        run,
        "qualification",
        lambda: _qualify(
            stop,
            survivor_bytes,
            exclusion_receipt,
            run,
            existing_only=existing_only,
            repeat=True,
        ),
        existing_only,
    )


def _require_reviewer(reviewer_id):
    if reviewer_id != REPLAY_REVIEWER:
        raise ValueError("Eligible independent replay reviewer required")


def independent_replay(stop: source.Wave8Stop, run: Path, reviewer_id: str) -> dict:
    """Reproduce both isolated comparisons from the reviewer's cold verified stop."""
    _require_reviewer(reviewer_id)
    run = _bound_run(stop, run)

    def replay():
        upstream = Path(os.environ["NAICS_EMBEDDER_REPO"])
        wire, exclusion = release.run_wave8_contributor_exclusion(
            stop.assembly / "candidates.jsonl",
            stop.assembly / "comparison-template.json",
            upstream / "data",
            upstream / "conf/data/index_roles.csv",
            upstream,
            stop=stop,
        )
        _qualify(stop, wire, exclusion, run, existing_only=True, repeat=True)
        return replay_packet(run, reviewer_id)

    return _gate(run, "independent_replay", replay, existing_only=False)


def replay_packet(run, reviewer_id):
    """Bind the independent reviewer's attestation to the complete release evidence."""
    _require_reviewer(reviewer_id)
    files = (
        "assembly/receipt.json",
        "assembly/corpus.parquet",
        "assembly/candidates.jsonl",
        "assembly/comparison-template.json",
        "qualification/receipt.json",
        "qualification/report.json",
        "qualification/comparison.json",
        "exclusion/counts.json",
        "exclusion/survivors.jsonl",
    )
    return {
        "schema_version": 1,
        "reviewer_id": reviewer_id,
        "decision": "pass",
        "checks": [
            "immutable_stop_replayed",
            "isolated_exclusion_reproduced",
            "survivor_qualification_replayed",
            "isolated_zero_comparison_reproduced",
        ],
        "files": {name: _hash(_owned_path(run, name).read_bytes()) for name in files},
    }


def scoped_pass(stop, run, approval: bytes, *, existing_only=False):
    """Authenticate the independent replay and reconstruct the release without dispatch."""
    run = _bound_run(stop, run)

    def authenticate():
        if not REPLAY_SHA256 or _hash(approval) != REPLAY_SHA256:
            raise ValueError("Replay approval is untrusted")
        if _owned_bytes(run, "replay-approval.json", REPLAY_SHA256) != approval:
            raise ValueError("Replay approval changed")
        wire = _owned_bytes(run, "exclusion/survivors.jsonl", SURVIVOR_SHA256)
        exclusion = json.loads(
            _owned_bytes(run, "exclusion/counts.json", COUNTS_SHA256)
        )
        _qualify(stop, wire, exclusion, run, existing_only=True, repeat=False)
        packet = replay_packet(run, json.loads(approval)["reviewer_id"])
        if approval != _json(packet):
            raise ValueError("Replay packet differs")
        _publish_node(
            run,
            "scoped-pass",
            {
                "status.json": _json(
                    {
                        "decision": "pass",
                        "wave": 8,
                        "fitting_status": "out_of_scope",
                    }
                )
            },
            {
                "replay": REPLAY_SHA256,
                "qualification": packet["files"]["qualification/receipt.json"],
            },
            existing_only=existing_only,
        )
        return run / "scoped-pass/receipt.json"

    return _gate(run, "independent_replay", authenticate, existing_only)
