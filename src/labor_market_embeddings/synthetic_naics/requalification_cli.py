"""Operate the targeted synthetic NAICS wave one continuation."""

import argparse
import json
from pathlib import Path

from .scale_requalification import POLICY, freeze_cohort, prepare_continuation


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    requests = commands.add_parser("requests")
    requests.add_argument("--audit", type=Path, required=True)
    for command in (prepare, requests):
        command.add_argument("--parent-run-dir", type=Path, required=True)
        command.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    policy = json.loads(POLICY.read_bytes())
    if args.command == "prepare":
        print(prepare_continuation(args.parent_run_dir, args.run_dir, policy=policy))
    else:
        receipt = freeze_cohort(
            args.parent_run_dir, args.run_dir, args.audit, policy=policy
        )
        print(json.dumps(receipt["batches"], sort_keys=True))


if __name__ == "__main__":
    main()
