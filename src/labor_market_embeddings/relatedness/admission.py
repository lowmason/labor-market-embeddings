"""Stage 6 admission through independently enrolled custodian procedures."""

import json
import math
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO

import polars as pl

from labor_market_embeddings.retrieval.admission import (
    ReadPermit,
    _digest,
    _filename,
    _make_permit,
    metadata_digest,
    run_admitted_read,
)

from .qualification import VerifiedReceipt

CONSUMER = "specs/industry-shared-employer-judge-qualification.md"
ROLES = {
    "historical_validation": "P-JUDGE-DEV",
    "development_selection": "P-JUDGE-DEV",
    "support_receipt": "P-RECORDS-SUPPORT",
    "employer_selection": "P-RECORDS-EMPLOYER",
    "employer_confirmation": "P-RECORDS-EMPLOYER",
}
PARTITIONS = MappingProxyType(
    {
        "historical_validation": "validation",
        "development_selection": "development",
        "support_receipt": "support",
        "employer_selection": "selection",
        "employer_confirmation": "confirmation",
    }
)
Consumer = Callable[[Mapping[str, BinaryIO]], tuple[Path, ...]]


@dataclass(frozen=True)
class VerifiedRoute:
    """Operator-installed purpose-specific approval and reviewed consumer factory.

    The factory binds the approved key/field filter, disclosure reducer and atomic
    writer to a single prevalidated destination. Never resolve it from input JSON.
    """

    admission_path: Path
    freeze_path: Path
    admission_digest: str
    freeze_digest: str
    authority_digest: str
    universe_digest: str
    revision: str
    verifier: str
    reduce: Callable[[Mapping], Mapping]
    output_fields: Mapping[str, tuple[str, float, float]]
    table_keys: Mapping[str, tuple[tuple[str, ...], frozenset[tuple]]]
    receipt_digest: str
    partition: str


# Enroll only independently verified releases. There is no operational enrollment yet.
_ROUTES: Mapping[str, VerifiedRoute] = MappingProxyType({})


def verified_route(purpose):
    if purpose not in ROLES or purpose not in _ROUTES:
        raise ValueError("no independently verified Stage 6 release for this purpose")
    return _ROUTES[purpose]


def authorize_stage6(
    admission: Mapping, freeze: Mapping, *, purpose: str
) -> ReadPermit:
    if purpose not in ROLES or admission.get("role") != ROLES[purpose]:
        raise ValueError("wrong Stage 6 purpose or role")
    route = verified_route(purpose)
    if (
        route.partition != PARTITIONS[purpose]
        or admission.get("partition") != route.partition
        or freeze.get("partition") != route.partition
    ):
        raise ValueError("partition is outside the Stage 6 purpose-specific grant")
    if (
        metadata_digest(admission) != _digest(route.admission_digest)
        or metadata_digest(freeze) != _digest(route.freeze_digest)
        or admission.get("consumer") != CONSUMER
        or admission.get("revision") != route.revision
        or admission.get("verified_by") != route.verifier
        or admission.get("authority_digest") != _digest(route.authority_digest)
        or admission.get("status") != "admitted"
        or admission.get("purpose") != purpose
        or freeze.get("purpose") != purpose
        or freeze.get("admission_digest") != route.admission_digest
        or freeze.get("candidate_digest") != _digest(route.universe_digest)
    ):
        raise ValueError(
            "assignment, provenance or freeze differs from verified release"
        )
    for field in (
        "count_attestation",
        "group_attestation",
        "co6_digest",
        "receipt_digest",
        "projection_digest",
        "pre_score_digest",
    ):
        if _digest(admission.get(field)) != freeze.get(field):
            raise ValueError(f"missing or mismatched {field}")
    if admission["receipt_digest"] != _digest(route.receipt_digest) or set(
        route.table_keys
    ) - set(admission["members"]):
        raise ValueError("grant differs from verified receipt or table inventory")
    if ROLES[purpose] == "P-JUDGE-DEV" and set(route.table_keys) != set(
        admission["members"]
    ):
        raise ValueError("missing exact development keys")
    if ROLES[purpose] != "P-JUDGE-DEV" and (
        route.table_keys or len(admission["members"]) != 1
    ):
        raise ValueError(
            "support and employer procedures require one custodian receipt"
        )
    if route.table_keys:
        pinned_keys = {
            name: {"columns": columns, "rows": sorted(keys)}
            for name, (columns, keys) in route.table_keys.items()
        }
        if metadata_digest(pinned_keys) != admission["eligible_keys_digest"]:
            raise ValueError("approved keys differ from enrolled projection")
    if admission["projection_digest"] != metadata_digest(admission["projection"]):
        raise ValueError("CO6 projection differs from approved fields")
    if purpose == "employer_confirmation":
        for field in ("selection_digest", "disjointness_digest"):
            if _digest(admission.get(field)) != freeze.get(field):
                raise ValueError("confirmation lacks frozen selection or disjointness")
    if (
        admission.get("allowed_outputs") != ["receipt.json"]
        or admission.get("public_outputs") != []
    ):
        raise ValueError("only one private aggregate receipt is allowed")
    if ROLES[purpose] == "P-JUDGE-DEV" and set(admission["members"]) != {
        "ita_co_ownership.parquet",
        "co_ownership_marginals.parquet",
    }:
        raise ValueError("both development members required")
    for field in ("source_root", "output_root", "audit_root"):
        path = Path(admission[field])
        if path != path.resolve() or not path.is_dir():
            raise ValueError("assigned root must be an existing canonical directory")
    return _make_permit(
        admission,
        freeze,
        "shared_employer",
        _digest(freeze.get("reference_digest")),
        ROLES[purpose],
        frozenset({ROLES[purpose]}),
        frozenset(),
        CONSUMER,
    )


def load_permit(route, purpose, admission, freeze):
    if (
        admission != route.admission_path
        or freeze != route.freeze_path
        or admission != admission.resolve()
        or freeze != freeze.resolve()
    ):
        raise ValueError("unassigned admission or freeze path")
    return authorize_stage6(
        json.loads(admission.read_bytes()),
        json.loads(freeze.read_bytes()),
        purpose=purpose,
    )


def validate_aggregate(body, schema):
    if not schema or set(body) != set(schema):
        raise ValueError("receipt differs from approved aggregate schema")
    for field, (kind, low, high) in schema.items():
        value = body[field]
        types = {"count": (int,), "metric": (float, int)}.get(kind, ())
        if (
            type(value) not in types
            or not math.isfinite(value)
            or not low <= value <= high
        ):
            raise ValueError("aggregate violates the approved disclosure limits")


def project_table(stream, fields, key_columns, keys):
    if not key_columns or not set(key_columns) <= set(fields):
        raise ValueError("incomplete key projection")
    if tuple(pl.read_parquet_schema(stream)) != fields:
        raise ValueError("table fields differ from the granted projection")
    stream.seek(0)
    frame = pl.read_parquet(stream, columns=list(fields))
    actual = frame.select(*key_columns).rows()
    if len(actual) != len(keys) or frozenset(actual) != keys:
        raise ValueError("table keys differ from the granted projection")
    return frame


def project_receipt(stream, fields, purpose, digest, authority):
    body = json.load(stream)
    if not isinstance(body, dict) or set(body) != set(fields):
        raise ValueError("receipt fields differ from approved projection")

    def verify(granted_purpose, actual):
        if granted_purpose != purpose or actual != _digest(digest):
            raise ValueError("receipt differs from producer-approved evidence")
        return _digest(authority)

    return VerifiedReceipt.from_verifier(body, purpose=purpose, verifier=verify)


@dataclass(frozen=True)
class _ApprovedConsumer:
    route: VerifiedRoute
    dest: Path
    permit: ReadPermit

    def __call__(self, streams):
        projected = {}
        for name, stream in streams.items():
            fields = self.permit.projection[name]
            if name in self.route.table_keys:
                projected[name] = project_table(
                    stream, fields, *self.route.table_keys[name]
                )
            else:
                projected[name] = project_receipt(
                    stream,
                    fields,
                    self.permit.purpose,
                    self.route.receipt_digest,
                    self.route.authority_digest,
                )
        body = dict(self.route.reduce(projected))
        validate_aggregate(body, self.route.output_fields)
        payload = json.dumps(body, allow_nan=False, sort_keys=True) + "\n"
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        root = os.open(self.dest.parent.parent, flags)
        try:
            os.mkdir(self.dest.parent.name, mode=0o700, dir_fd=root)
            directory = os.open(self.dest.parent.name, flags, dir_fd=root)
            try:
                with os.fdopen(
                    os.open(
                        ".receipt.tmp",
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                        0o600,
                        dir_fd=directory,
                    ),
                    "w",
                ) as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                os.link(
                    ".receipt.tmp",
                    self.dest.name,
                    src_dir_fd=directory,
                    dst_dir_fd=directory,
                )
                os.unlink(".receipt.tmp", dir_fd=directory)
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            os.close(root)
        return (self.dest,)


def approved_consumer(route, permit, run_id):
    return _ApprovedConsumer(
        route, permit.output_root / _filename(run_id) / "receipt.json", permit
    )


def run_admitted_stage6(
    permit: ReadPermit,
    *,
    source: Path,
    audit_dir: Path,
    run_id: str,
    operator: str,
    consume: Consumer,
) -> tuple[Path, ...]:
    route = verified_route(permit.purpose)
    # Reconstruct the permit to prevent a caller replacing its members or roots.

    if permit != load_permit(
        route, permit.purpose, route.admission_path, route.freeze_path
    ):
        raise ValueError("unrecognized permit")
    dest = permit.output_root / _filename(run_id) / "receipt.json"
    if (
        source != permit.source_root
        or audit_dir != permit.audit_root
        or dest != dest.resolve()
        or dest.parent.exists()
        or any(path != path.resolve() for path in (source, audit_dir))
    ):
        raise ValueError("displaced source or output destination")
    if (
        type(consume) is not _ApprovedConsumer
        or consume.route is not route
        or consume.dest != dest
        or consume.permit != permit
    ):
        raise ValueError("unapproved projection consumer")
    return run_admitted_read(
        permit,
        source=source,
        audit_dir=audit_dir,
        run_id=run_id,
        operator=operator,
        consume=consume,
    )
