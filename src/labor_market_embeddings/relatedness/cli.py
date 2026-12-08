"""Documentary replay and purpose-bound Stage 6 operator."""

import argparse
import hashlib
import json
from pathlib import Path

from .admission import (
    ROLES,
    approved_consumer,
    load_permit,
    run_admitted_stage6,
    verified_route,
)
from .panel import published_reconciliation

_PUBLIC_PIN = "8c1fd74bfb1d9b4477c2d02115233127d0e1c0ac772788da8ef7d467a961f70b"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest="mode", required=True)
    public = modes.add_parser("public")
    public.add_argument("--config", type=Path, required=True)
    public.add_argument("--out", type=Path, required=True)
    admitted = modes.add_parser("admitted")
    admitted.add_argument("--purpose", choices=ROLES, required=True)
    for name in ("admission", "freeze"):
        admitted.add_argument("--" + name, type=Path, required=True)
    for name in ("run-id", "operator"):
        admitted.add_argument("--" + name, required=True)
    args = parser.parse_args(argv)
    if args.mode == "public":
        documentary = (
            Path(__file__).resolve().parents[3] / "config/shared_employer_2022.json"
        )
        if (
            args.config.absolute() != documentary
            or args.config.resolve() != documentary
        ):
            raise ValueError("unassigned documentary config")
        data = args.config.read_bytes()
        if hashlib.sha256(data).hexdigest() != _PUBLIC_PIN:
            raise ValueError("unrecognized documentary config")
        receipt = published_reconciliation(json.loads(data))
        with args.out.open("x", encoding="utf-8") as output:
            output.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    else:
        route = verified_route(args.purpose)
        permit = load_permit(route, args.purpose, args.admission, args.freeze)
        run_admitted_stage6(
            permit,
            source=permit.source_root,
            audit_dir=permit.audit_root,
            run_id=args.run_id,
            operator=args.operator,
            consume=approved_consumer(route, permit, args.run_id),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
