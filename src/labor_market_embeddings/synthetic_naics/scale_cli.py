"""Prepare verified inputs for local synthetic NAICS scale runs."""

import argparse
import json
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified, screening_directory
from .inputs import load_eligible_inputs
from .scale_design import build_manifest, pilot_design
from .scale_ledger import ScaleLedger
from .scale_release import publish_local
from .scale_review import export_review, lock_pass, qualify, review_state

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


def _ledger_stage(run):
    from .scale_resume import is_wave4_dispatch_dir, is_wave5_dispatch_dir
    from .scale_wave6 import is_execution_dir
    from .scale_wave6_requalification import RUN_NAME as wave6_child_name
    from .scale_wave7_dispatch import is_dispatch
    from .scale_wave7_execution import is_execution_dir as is_wave7_execution_dir
    from .scale_wave8_execution import is_execution_dir as is_wave8_execution_dir
    from .scale_wave9_execution import is_execution_dir as is_wave9_execution_dir
    from .scale_wave10_execution import is_execution_dir as is_wave10_execution_dir
    from .scale_wave11_execution import is_execution_dir as is_wave11_execution_dir

    if is_wave11_execution_dir(run):
        return "wave11-execution"
    if is_wave10_execution_dir(run):
        return "wave10-execution"
    if is_wave9_execution_dir(run):
        return "wave9-execution"
    if is_wave8_execution_dir(run):
        return "wave8-execution"
    if is_wave7_execution_dir(run):
        return "wave7-execution"
    if is_dispatch(run):
        return "wave7-dispatch"
    if run.name == "cohort" and run.parent.name == wave6_child_name:
        return "wave6-cohort"
    if is_execution_dir(run):
        return "wave6-execution"
    if is_wave5_dispatch_dir(run):
        return "wave5-dispatch"
    if is_wave4_dispatch_dir(run):
        return "wave4-dispatch"
    return json.loads((run / "receipt.json").read_bytes()).get("stage")


def open_ledger(run: Path) -> ScaleLedger:
    """Open a ledger rooted in the verified prepare inputs."""
    stage = _ledger_stage(run)
    if stage == "wave11-execution":
        from .scale_wave11_execution import open_execution

        return open_execution(run)
    if stage == "wave10-execution":
        from .scale_wave10_execution import open_execution

        return open_execution(run)
    if stage == "wave9-execution":
        from .scale_wave9_execution import open_execution

        return open_execution(run)
    if stage == "wave8-execution":
        from .scale_wave8_execution import open_execution

        return open_execution(run)
    if stage == "wave7-execution":
        from .scale_wave7_execution import open_execution

        return open_execution(run)
    if stage == "wave7-dispatch":
        from .scale_wave7_dispatch import Wave7Dispatch

        return Wave7Dispatch(run)
    if stage == "wave6-cohort":
        from .scale_wave6_requalification import open_cohort

        return open_cohort(run)
    if stage == "wave6-execution":
        from .scale_wave6 import open_execution

        return open_execution(run)
    if stage == "wave5-dispatch":
        from .scale_resume import open_wave5_dispatch

        return open_wave5_dispatch(run)
    if stage == "wave4-dispatch":
        from .scale_resume import open_wave4_dispatch

        return open_wave4_dispatch(run)
    if stage == "wave5-cohort":
        from .scale_wave5 import open_cohort

        return open_cohort(run)
    if stage == "wave4-cohort":
        from .scale_wave4 import open_cohort

        return open_cohort(run)
    if stage == "wave3-cohort":
        from .scale_wave3 import open_cohort

        return open_cohort(run)
    if stage == "wave3-dispatch":
        from .scale_resume import open_wave3_dispatch

        return open_wave3_dispatch(run)
    if stage == "resume":
        from .scale_resume import open_resumed

        return open_resumed(run)
    prepared = load_prepared(run)
    if "continuation" in prepared[0]:
        raise ValueError("Use the requalification CLI for a continuation run")
    return ScaleLedger(run, prepared, review_state)


@contextmanager
def _batch_ledger(run):
    stage = _ledger_stage(run)
    if stage == "wave11-execution":
        from .scale_wave11_execution import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave10-execution":
        from .scale_wave10_execution import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave9-execution":
        from .scale_wave9_execution import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave8-execution":
        from .scale_wave8_execution import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave7-execution":
        from .scale_wave7_execution import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave6-cohort":
        from .scale_wave6_requalification import verified_cohort

        with verified_cohort(run) as ledger:
            yield ledger
    elif stage == "wave6-execution":
        from .scale_wave6 import verified_execution

        with verified_execution(run) as ledger:
            yield ledger
    elif stage == "wave5-dispatch":
        from .scale_resume import verified_wave5_dispatch

        with verified_wave5_dispatch(run) as ledger:
            yield ledger
    elif stage == "wave4-dispatch":
        from .scale_resume import verified_wave4_dispatch

        with verified_wave4_dispatch(run) as ledger:
            yield ledger
    elif stage == "wave5-cohort":
        from .scale_wave5 import verified_cohort

        with verified_cohort(run) as ledger:
            yield ledger
    elif stage == "wave4-cohort":
        from .scale_wave4 import verified_cohort

        with verified_cohort(run) as ledger:
            yield ledger
    elif stage == "wave3-dispatch":
        from .scale_resume import verified_wave3_dispatch

        with verified_wave3_dispatch(run) as ledger:
            yield ledger
    else:
        yield open_ledger(run)


def _requests(args):
    with _batch_ledger(args.run_dir) as ledger:
        receipt = ledger.requests(
            args.wave,
            args.round,
            args.tranche,
            json.loads(args.design.read_bytes()),
            require_prior_qualification=True,
        )
    batches = receipt["batches"]
    if "manifest_order" in receipt:
        ordered = {code: batch for batch, code in batches.items()}
        batches = {ordered[code]: code for code in receipt["manifest_order"]}
    print(json.dumps(batches, sort_keys="manifest_order" not in receipt))


def _ingest(args):
    with _batch_ledger(args.run_dir) as ledger:
        ledger.ingest(
            args.batch_id,
            args.responses.read_bytes(),
            args.model_version,
            json.loads(args.generation_config.read_bytes()),
        )


def _screen(args):
    with _batch_ledger(args.run_dir) as ledger:
        ledger.screen(
            args.wave, args.round, args.tranche, require_prior_qualification=True
        )


def _review(args):
    with _batch_ledger(args.run_dir) as ledger:
        export_review(ledger, args.wave, args.round, args.tranche)


def _lock_pass(args):
    with _batch_ledger(args.run_dir) as ledger:
        lock_pass(
            ledger,
            args.wave,
            args.round,
            args.tranche,
            args.phase,
            args.judgments,
        )


def _qualify(args):
    with _batch_ledger(args.run_dir) as ledger:
        print(
            qualify(
                ledger,
                args.wave,
                args.round,
                args.tranche,
                args.judgments,
                args.resolutions,
                args.activities,
            )
        )


def _publish_report(args):
    from .scale_wave6 import is_execution_dir as is_wave6_execution_dir
    from .scale_wave7_execution import is_execution_dir as is_wave7_execution_dir
    from .scale_wave8_execution import is_execution_dir as is_wave8_execution_dir
    from .scale_wave9_execution import is_execution_dir as is_wave9_execution_dir
    from .scale_wave10_execution import is_execution_dir as is_wave10_execution_dir
    from .scale_wave11_execution import is_execution_dir as is_wave11_execution_dir

    context = (
        _batch_ledger(args.run_dir)
        if any(
            check(args.run_dir)
            for check in (
                is_wave6_execution_dir,
                is_wave7_execution_dir,
                is_wave8_execution_dir,
                is_wave9_execution_dir,
                is_wave10_execution_dir,
                is_wave11_execution_dir,
            )
        )
        else nullcontext(open_ledger(args.run_dir))
    )
    with context as ledger:
        print(
            publish_local(
                ledger,
                report=args.command == "report",
                comparison_path=getattr(args, "comparison", None),
            )
        )


def _wave8_initial(args):
    from .scale_wave7_requalification_release import QualificationPaths, dispatch_wave8

    q = QualificationPaths(args.parent_run_dir, args.run_dir, args.source_design)
    result = dispatch_wave8(
        q,
        cold_sha256=args.cold_sha256,
        audit_sha256=args.audit_sha256,
        reopen=args.reopen,
    )
    print(json.dumps(result, sort_keys=True))


def _wave9_initial(args):
    from .scale_wave8_requalification_release import dispatch_wave9

    print(
        dispatch_wave9(
            args.run_dir,
            replay_sha256=args.replay_sha256,
            audit_sha256=args.audit_sha256,
            reopen=args.reopen,
        )
    )


def _wave10_initial(args):
    from .scale_wave9_requalification_release import dispatch_wave10

    print(
        dispatch_wave10(
            args.run_dir,
            replay_sha256=args.replay_sha256,
            audit_sha256=args.audit_sha256,
            reopen=args.reopen,
        )
    )


def _wave11_initial(args):
    from .scale_wave10_requalification_release import dispatch_wave11

    print(
        dispatch_wave11(
            args.run_dir,
            replay_sha256=args.replay_sha256,
            audit_sha256=args.audit_sha256,
            reopen=args.reopen,
        )
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    for name in ("descriptions", "index", "roles", "pilot-run-dir", "run-dir"):
        prepare.add_argument(f"--{name}", type=Path, required=True)
    prepare.set_defaults(handler=_prepare)
    from .scale_resume import prepare_resume, prepare_wave3_resume
    from .scale_wave3 import prepare_cohort

    cohort = commands.add_parser("wave3-cohort")
    for name in ("parent-run-dir", "run-dir"):
        cohort.add_argument(f"--{name}", type=Path, required=True)
    cohort.set_defaults(handler=lambda a: prepare_cohort(a.parent_run_dir, a.run_dir))

    from .scale_wave4 import prepare_cohort as prepare_wave4_cohort

    wave4 = commands.add_parser("wave4-cohort")
    for name in ("parent-run-dir", "run-dir"):
        wave4.add_argument(f"--{name}", type=Path, required=True)
    wave4.set_defaults(
        handler=lambda a: prepare_wave4_cohort(a.parent_run_dir, a.run_dir)
    )

    from .scale_wave5 import prepare_cohort as prepare_wave5_cohort

    wave5 = commands.add_parser("wave5-cohort")
    for name in ("parent-run-dir", "run-dir", "evidence-dir"):
        wave5.add_argument(f"--{name}", type=Path, required=True)
    wave5.set_defaults(
        handler=lambda a: prepare_wave5_cohort(
            a.parent_run_dir, a.run_dir, a.evidence_dir
        )
    )

    from .scale_wave6_requalification import prepare_cohort as prepare_wave6_cohort

    wave6_cohort = commands.add_parser("wave6-cohort")
    for name in ("parent-run-dir", "run-dir", "evidence-dir"):
        wave6_cohort.add_argument(f"--{name}", type=Path, required=True)
    wave6_cohort.set_defaults(
        handler=lambda a: prepare_wave6_cohort(
            a.parent_run_dir, a.run_dir, a.evidence_dir
        )
    )

    from .scale_resume import prepare_wave4_dispatch

    resume4 = commands.add_parser("resume-wave4")
    resume4.add_argument("--run-dir", type=Path, required=True)
    resume4.set_defaults(handler=lambda args: prepare_wave4_dispatch(args.run_dir))

    wave3 = commands.add_parser("resume-wave3")
    for name in ("parent-run-dir", "continuation-run-dir", "qualification", "run-dir"):
        wave3.add_argument(f"--{name}", type=Path, required=True)
    wave3.add_argument("--expected-sha256", required=True)
    wave3.set_defaults(handler=prepare_wave3_resume)

    resume = commands.add_parser("resume")
    for name in (
        "run-dir",
        "parent-run-dir",
        "continuation-run-dir",
        "qualification",
        "policy",
    ):
        resume.add_argument(f"--{name}", type=Path, required=True)
    resume.add_argument("--expected-sha256", required=True)
    resume.set_defaults(handler=prepare_resume)
    from .scale_wave6 import prepare_execution

    wave6 = commands.add_parser("execute-wave6")
    wave6.add_argument("--run-dir", type=Path, required=True)
    wave6.set_defaults(handler=lambda args: prepare_execution(args.run_dir))

    from .scale_wave7_execution import prepare_execution as prepare_wave7_execution

    wave7 = commands.add_parser("execute-wave7")
    wave7.add_argument("--run-dir", type=Path, required=True)
    wave7.set_defaults(handler=lambda args: prepare_wave7_execution(args.run_dir))

    from .scale_wave8_execution import prepare_execution as prepare_wave8_execution

    wave8_execution = commands.add_parser("execute-wave8")
    wave8_execution.add_argument("--run-dir", type=Path, required=True)
    wave8_execution.set_defaults(
        handler=lambda args: prepare_wave8_execution(args.run_dir)
    )

    from .scale_wave10_execution import prepare_execution as prepare_wave10_execution

    wave10_execution = commands.add_parser("execute-wave10")
    wave10_execution.add_argument("--run-dir", type=Path, required=True)
    wave10_execution.set_defaults(
        handler=lambda args: prepare_wave10_execution(args.run_dir)
    )

    from .scale_wave11_execution import prepare_execution as prepare_wave11_execution

    wave11_execution = commands.add_parser("execute-wave11")
    wave11_execution.add_argument("--run-dir", type=Path, required=True)
    wave11_execution.set_defaults(
        handler=lambda args: prepare_wave11_execution(args.run_dir)
    )

    from .scale_wave9_execution import prepare_execution as prepare_wave9_execution

    wave9_execution = commands.add_parser("execute-wave9")
    wave9_execution.add_argument("--run-dir", type=Path, required=True)
    wave9_execution.set_defaults(
        handler=lambda args: prepare_wave9_execution(args.run_dir)
    )

    wave8 = commands.add_parser(
        "wave8-initial",
        help="Verify Plan 13 and export or reopen initial Wave 8 requests",
    )
    for name in ("parent-run-dir", "run-dir", "source-design"):
        wave8.add_argument(f"--{name}", type=Path, required=True)
    wave8.add_argument(
        "--cold-sha256", required=True, help="Independently pinned cold replay digest"
    )
    wave8.add_argument(
        "--audit-sha256",
        required=True,
        help="Independently pinned Wave 8 design audit digest",
    )
    wave8.add_argument("--reopen", action="store_true")
    wave8.set_defaults(handler=_wave8_initial)

    wave9 = commands.add_parser(
        "wave9-initial", help="Open or verify initial Wave 9 requests"
    )
    wave9.add_argument("--run-dir", type=Path, required=True)
    wave9.add_argument("--replay-sha256", required=True)
    wave9.add_argument("--audit-sha256", required=True)
    wave9.add_argument("--reopen", action="store_true")
    wave9.set_defaults(handler=_wave9_initial)

    wave10 = commands.add_parser(
        "wave10-initial", help="Open or verify initial Wave 10 requests"
    )
    wave10.add_argument("--run-dir", type=Path, required=True)
    wave10.add_argument("--replay-sha256", required=True)
    wave10.add_argument("--audit-sha256", required=True)
    wave10.add_argument("--reopen", action="store_true")
    wave10.set_defaults(handler=_wave10_initial)

    wave11 = commands.add_parser(
        "wave11-initial", help="Open or verify initial Wave 11 requests"
    )
    wave11.add_argument("--run-dir", type=Path, required=True)
    wave11.add_argument("--replay-sha256", required=True)
    wave11.add_argument("--audit-sha256", required=True)
    wave11.add_argument("--reopen", action="store_true")
    wave11.set_defaults(handler=_wave11_initial)

    requests = commands.add_parser("requests")
    requests.add_argument("--design", type=Path, required=True)
    requests.set_defaults(handler=_requests)
    screen = commands.add_parser("screen")
    screen.set_defaults(handler=_screen)
    review = commands.add_parser("review")
    review.set_defaults(handler=_review)
    lock = commands.add_parser("lock-pass")
    lock.set_defaults(handler=_lock_pass)
    lock.add_argument(
        "--pass", dest="phase", choices=["primary", "secondary"], required=True
    )
    lock.add_argument("--judgments", type=Path, required=True)
    qualification = commands.add_parser("qualify")
    qualification.set_defaults(handler=_qualify)
    for name in ("judgments", "resolutions", "activities"):
        qualification.add_argument(f"--{name}", type=Path)
    for command in (requests, screen, review, lock, qualification):
        command.add_argument("--wave", type=int, required=True)
        command.add_argument("--round", type=int, required=True)
        command.add_argument("--tranche", default="initial")
    assemble = commands.add_parser("assemble")
    assemble.set_defaults(handler=_publish_report)
    report = commands.add_parser("report")
    report.add_argument("--comparison", type=Path)
    report.set_defaults(handler=_publish_report)
    ingest = commands.add_parser("ingest")
    ingest.set_defaults(handler=_ingest)
    ingest.add_argument("--batch-id", required=True)
    ingest.add_argument("--responses", type=Path, required=True)
    ingest.add_argument("--model-version", required=True)
    ingest.add_argument("--generation-config", type=Path, required=True)
    for command in (
        requests,
        screen,
        ingest,
        review,
        lock,
        qualification,
        assemble,
        report,
    ):
        command.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.handler(args)


if __name__ == "__main__":
    main()
