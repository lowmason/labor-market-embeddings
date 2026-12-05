"""Command-line interface for the national NAICS growth study."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="naics-growth")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, inputs in (
        ("fetch", ("catalog",)),
        ("qualify", ("inputs",)),
        ("forecast", ("qualification",)),
        ("score", ("qualification", "forecasts")),
    ):
        sub = commands.add_parser(name)
        for option in (*inputs, "out"):
            sub.add_argument(f"--{option}", type=Path, required=True)
        if name == "forecast":
            sub.add_argument("--device", default="cpu")
    args = parser.parse_args(argv)
    from .run import freeze_forecasts, qualify, real_text, score_forecasts
    from .sources import acquire_inputs, read_catalog

    if args.command == "fetch":
        path = acquire_inputs(read_catalog(args.catalog), args.out)
    elif args.command == "qualify":
        path = qualify(args.inputs, args.out)
    elif args.command == "forecast":
        text = real_text(
            args.qualification, args.out.parent / "checkpoints", args.device
        )
        path = freeze_forecasts(args.qualification, args.out, text)
    else:
        path = score_forecasts(args.qualification, args.forecasts, args.out)
    receipt = json.loads(path.read_bytes())
    artifacts = (
        receipt.get("tables", {}).values()
        if "tables" in receipt
        else receipt["entries"]
    )
    for artifact in artifacts:
        if artifact.get("path"):
            print(path.parent / artifact["path"])
    print(path)
    return 0
