"""Command-line entry point for public fixture and admitted development runs."""

import argparse
import json
import sys
from pathlib import Path

from .candidates import load_candidates
from .references import fit_references
from .rerank import load_pair_scorer
from .run import run_development, run_preflight
from .shortlist_run import run_shortlist_operation, run_shortlist_preflight


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Stage 4 commands {preflight,develop}. Stage 5 commands {shortlist-preflight,shortlist-run}.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "develop", "shortlist-preflight", "shortlist-run"):
        sub = commands.add_parser(name)
        for option in ("config", "structure", "descriptions", "index", "roles", "out"):
            sub.add_argument("--" + option, type=Path, required=True)
        sub.add_argument("--device", default="cpu")
        if name.startswith("shortlist-"):
            sub.add_argument("--shortlist-config", type=Path, required=True)
        if name in {"develop", "shortlist-run"}:
            if name == "develop":
                sub.add_argument("--track", choices=("filed", "adjudicated"), required=True)
            else:
                sub.add_argument("--purpose", choices=("fit", "development", "final", "filed"), required=True)
            for option in ("admission", "freeze", "source"):
                sub.add_argument("--" + option, type=Path, required=True)
            for option in ("run-id", "operator"):
                sub.add_argument("--" + option, required=True)
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text())
        manifest = load_candidates(args.structure, args.descriptions, args.index, args.roles, config)
        references = fit_references(manifest, config, device=args.device)
        if args.command == "preflight":
            receipt = run_preflight(manifest, references, out=args.out)
        elif args.command == "shortlist-preflight":
            shortlist = json.loads(args.shortlist_config.read_text())
            scorer = load_pair_scorer(shortlist, device=args.device)
            receipt = run_shortlist_preflight(references, shortlist, scorer=scorer, out=args.out)
        elif args.command == "shortlist-run":
            freeze = json.loads(args.freeze.read_text())
            if freeze["device"] != args.device:
                raise ValueError("Requested device differs from the freeze")
            receipt = run_shortlist_operation(
                references,
                json.loads(args.shortlist_config.read_text()),
                purpose=args.purpose,
                admission=json.loads(args.admission.read_text()),
                freeze=freeze,
                source=args.source,
                out=args.out,
                operator=args.operator,
                run_id=args.run_id,
            )
        else:
            receipt = run_development(
                references,
                track=args.track,
                admission=json.loads(args.admission.read_text()),
                freeze=json.loads(args.freeze.read_text()),
                source=args.source,
                authorized_out=args.out,
                run_id=args.run_id,
                operator=args.operator,
            )
    except Exception as exc:  # noqa: BLE001 -- redact every protected parser failure
        # Native parser exceptions may contain row values or paths.
        print(f"Run refused or failed ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(receipt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
