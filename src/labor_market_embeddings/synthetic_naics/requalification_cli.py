"""Operate the targeted synthetic NAICS wave one continuation."""

import argparse
import json
from pathlib import Path

from .scale_requalification import (
    POLICY,
    assemble_requalification,
    freeze_cohort,
    open_continuation,
    prepare_continuation,
    publish_qualification,
    verify_resume,
)
from .scale_review import export_review, lock_pass, qualify


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    requests = commands.add_parser("requests")
    requests.add_argument("--audit", type=Path, required=True)
    ingest = commands.add_parser("ingest")
    ingest.add_argument("--batch-id", required=True)
    ingest.add_argument("--responses", type=Path, required=True)
    ingest.add_argument("--model-version", required=True)
    ingest.add_argument("--generation-config", type=Path, required=True)
    screen = commands.add_parser("screen")
    review = commands.add_parser("review")
    lock = commands.add_parser("lock-pass")
    lock.add_argument(
        "--pass", dest="phase", choices=("primary", "secondary"), required=True
    )
    lock.add_argument("--judgments", type=Path, required=True)
    qualification = commands.add_parser("qualify")
    qualification.add_argument("--resolutions", type=Path)
    qualification.add_argument("--activities", type=Path)
    assemble = commands.add_parser("assemble")
    report = commands.add_parser("report")
    report.add_argument("--comparison", type=Path)
    resume = commands.add_parser("verify-resume")
    resume.add_argument("--qualification", type=Path, required=True)
    resume.add_argument("--sha256", required=True)
    for command in (
        prepare,
        requests,
        ingest,
        screen,
        review,
        lock,
        qualification,
        assemble,
        report,
        resume,
    ):
        command.add_argument("--parent-run-dir", type=Path, required=True)
        command.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    policy = json.loads(POLICY.read_bytes())
    if args.command == "prepare":
        print(prepare_continuation(args.parent_run_dir, args.run_dir, policy=policy))
        return
    if args.command == "requests":
        receipt = freeze_cohort(
            args.parent_run_dir, args.run_dir, args.audit, policy=policy
        )
        print(json.dumps(receipt["batches"], sort_keys=True))
        return
    if args.command == "assemble":
        print(
            assemble_requalification(args.parent_run_dir, args.run_dir, policy=policy)
        )
        return
    if args.command == "report":
        print(
            publish_qualification(
                args.parent_run_dir,
                args.run_dir,
                comparison_path=args.comparison,
                policy=policy,
            )
        )
        return
    if args.command == "verify-resume":
        result = verify_resume(
            args.parent_run_dir,
            args.run_dir,
            args.qualification,
            expected_sha256=args.sha256,
            policy=policy,
        )
        print(json.dumps(result, sort_keys=True))
        return
    ledger = open_continuation(args.parent_run_dir, args.run_dir, policy=policy)
    cohort = (1, 1, "initial")
    if args.command == "ingest":
        ledger.ingest(
            args.batch_id,
            args.responses.read_bytes(),
            args.model_version,
            json.loads(args.generation_config.read_bytes()),
        )
    elif args.command == "screen":
        ledger.screen(*cohort)
    elif args.command == "review":
        export_review(ledger, *cohort)
    elif args.command == "lock-pass":
        lock_pass(ledger, *cohort, args.phase, args.judgments)
    else:
        result = qualify(
            ledger, *cohort, resolutions=args.resolutions, activities=args.activities
        )
        print(f"provisional-{result}" if args.activities is not None else result)


if __name__ == "__main__":
    main()
