"""Command-line stages for the retrospective statewide study."""

import argparse
from pathlib import Path

from .run import freeze_forecasts, qualify, score_forecasts


def main() -> None:
    parser = argparse.ArgumentParser(prog="state-naics-growth")
    commands = parser.add_subparsers(dest="stage", required=True)
    for name, args in [
        ("qualify", ("catalog", "archives", "stage1", "state-reference", "out")),
        ("references", ("qualification", "frozen", "out")),
        ("forecast", ("qualification", "frozen", "references", "out")),
        ("score", ("qualification", "forecasts", "out")),
    ]:
        sub = commands.add_parser(name)
        for arg in args:
            sub.add_argument("--" + arg, type=Path, required=True)
    options = vars(parser.parse_args())
    stage = options.pop("stage")
    func = {
        "qualify": qualify,
        "references": freeze_forecasts,
        "forecast": freeze_forecasts,
        "score": score_forecasts,
    }[stage]
    try:
        print(func(**options))
    except (ValueError, OSError, AssertionError, KeyError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
