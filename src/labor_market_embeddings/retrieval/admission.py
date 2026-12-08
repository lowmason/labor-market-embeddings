"""Admission and audit of protected development projections for the owner-text study."""

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO, Literal

CONSUMER = "specs/industry-owner-text-retrieval-benchmark.md"
FILED_MEMBERS = {"ita_text_pairs.parquet", "ita_text_pair_codes.parquet"}
REQUIRED_SCOPES = {
    "R-FILED-DEV": {"R-FILED-DEV"},
    "R-ADJ-SAMPLE": {"R-ADJ-SAMPLE"},
    "R-ADJ-JUDGMENTS": {"R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS"},
    "R-ADJ-DEV": {"R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS", "R-ADJ-DEV"},
}
USE_SCOPES = {
    "linked_filed": {"R-ADJ-LINK", "R-FILED-DEV"},
    "linkage": {"R-ADJ-LINK"},
    "secondary_context": {"secondary_context"},
    "publication": {"R-ADJ-PUBLISH"},
}


def metadata_digest(metadata: dict) -> str:
    """SHA-256 of compact sorted-key JSON, with ASCII escaping and no nonfinite numbers."""
    return hashlib.sha256(
        json.dumps(
            metadata, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def _text(record: dict, field: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing or invalid {field}")
    return value


def _digest(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("invalid SHA-256")
    return value


def _filename(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]*", value
    ):
        raise ValueError("expected a single release filename or run identifier")
    return value


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(x, str) and x.strip() for x in value
    ):
        raise ValueError("expected a list of nonempty strings")
    if len(set(value)) != len(value):
        raise ValueError("duplicate entries")
    return tuple(value)


@dataclass(frozen=True)
class ReadPermit:
    consumer: str
    revision: str
    receipt: str
    verified_by: str
    verified_at: str
    track: str
    role: str
    partition: str
    release: str
    manifest: str
    manifest_digest: str
    members: Mapping[str, str]
    projection: Mapping[str, tuple[str, ...]]
    eligible_keys_digest: str | None
    sampling_rule_digest: str | None
    source_root: Path
    audit_root: Path
    output_root: Path
    grouping: str
    scopes: frozenset[str]
    uses: frozenset[str]
    allowed_outputs: tuple[str, ...]
    public_outputs: tuple[str, ...]
    purpose: str
    admission_digest: str
    reference_digest: str
    freeze_digest: str
    sole_run_id: str | None = None


def _scope(
    admission: dict, freeze: dict, track: str, role: str
) -> tuple[frozenset, frozenset]:
    if track not in {"filed", "adjudicated"} or admission.get("track") != track:
        raise ValueError("wrong track")
    if role not in REQUIRED_SCOPES or (role == "R-FILED-DEV") != (track == "filed"):
        raise ValueError("wrong development role")
    partitions = {"validation"} if track == "filed" else {"validation", "development"}
    if admission.get("partition") not in partitions:
        raise ValueError("wrong development partition")
    scopes = frozenset(_strings(admission.get("scopes")))
    uses = frozenset(_strings(freeze.get("uses")))
    required = set(REQUIRED_SCOPES[role])
    if not uses <= USE_SCOPES.keys():
        raise ValueError("unrecognized use")
    if track == "filed" and uses - {"publication"}:
        raise ValueError(
            "linked or secondary adjudication requires an adjudication admission"
        )
    if track == "adjudicated":
        for use in uses:
            required.update(USE_SCOPES[use])
    if not required <= scopes:
        raise ValueError("missing role-specific authority")
    return scopes, uses


def _projection(admission: dict, freeze: dict, track: str):
    members = admission.get("members")
    fields = admission.get("projection")
    if not isinstance(members, dict) or not members:
        raise ValueError("missing member pins")
    if (
        not isinstance(fields, dict)
        or set(fields) != set(members)
        or fields != freeze.get("projection")
    ):
        raise ValueError("frozen projection must match the admitted members and fields")
    if track == "filed" and set(members) != FILED_MEMBERS:
        raise ValueError("both and only the assigned filed members are required")
    pins = {_filename(name): _digest(pin) for name, pin in members.items()}
    projection = {name: _strings(columns) for name, columns in fields.items()}
    if not all(projection.values()) or admission.get("manifest") in members:
        raise ValueError("incomplete release inventory or projection")
    return MappingProxyType(pins), MappingProxyType(projection)


def authorize_read(
    admission: dict,
    freeze: dict,
    *,
    track: Literal["filed", "adjudicated"],
    reference_digest: str,
) -> ReadPermit:
    """Check the verified assignment and frozen metadata before opening any artifact."""
    if not isinstance(admission, dict) or not isinstance(freeze, dict):
        raise TypeError("admission and study freeze must both be JSON objects")
    if admission.get("status") != "admitted" or admission.get("consumer") != CONSUMER:
        raise ValueError("missing producer assignment for this study")
    assignment_pin = metadata_digest(admission)
    if freeze.get("admission_digest") != assignment_pin:
        raise ValueError("study freeze names a different admission")
    if freeze.get("reference_digest") != _digest(reference_digest):
        raise ValueError("study freeze names a different scorer")
    role = _text(admission, "role")
    scopes, uses = _scope(admission, freeze, track, role)
    return _make_permit(admission, freeze, track, reference_digest, role, scopes, uses, CONSUMER)


def _make_permit(admission, freeze, track, reference_digest, role, scopes, uses, consumer):
    """Construct the common byte-read contract after the study-specific authority checks."""
    assignment_pin = metadata_digest(admission)
    pins, projection = _projection(admission, freeze, track if consumer == CONSUMER else "stage5")
    verified_at = _text(admission, "verified_at")
    if datetime.fromisoformat(verified_at).utcoffset() is None:
        raise ValueError("verification time requires a time zone")
    _digest(freeze.get("candidate_digest"))
    for field in (
        "scoring",
        "tie_rule",
        "strata",
        "thresholds",
        "uncertainty",
        "output_terms",
        "decision",
    ):
        _text(freeze, field)
    sampling = role == "R-ADJ-SAMPLE"
    population_field = "sampling_rule_digest" if sampling else "eligible_keys_digest"
    population_digest = _digest(admission.get(population_field))
    if population_digest != freeze.get(population_field):
        raise ValueError("case universe differs from the verified assignment")
    if role == "R-ADJ-DEV" or "secondary_context" in uses:
        _digest(freeze.get("judgments_digest"))
    roots = {}
    for field in ("source_root", "audit_root", "output_root"):
        path = Path(_text(admission, field))
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("admitted roots must be absolute")
        roots[field] = path.resolve()
    if len(set(roots.values())) != len(roots):
        raise ValueError("source, audit and output directories must be distinct")
    allowed = tuple(map(_filename, _strings(admission.get("allowed_outputs"))))
    publishable = set(map(_filename, _strings(admission.get("public_outputs"))))
    public = tuple(map(_filename, _strings(freeze.get("public_outputs"))))
    if not set(public) <= publishable <= set(allowed) or bool(public) != (
        "publication" in uses
    ):
        raise ValueError("publication scope differs from the frozen use")
    return ReadPermit(
        consumer=consumer,
        revision=_text(admission, "revision"),
        receipt=_text(admission, "receipt"),
        verified_by=_text(admission, "verified_by"),
        verified_at=verified_at,
        track=track,
        role=role,
        partition=admission["partition"],
        release=_text(admission, "release"),
        manifest=_filename(admission.get("manifest")),
        manifest_digest=_digest(admission.get("manifest_digest")),
        members=pins,
        projection=projection,
        eligible_keys_digest=None if sampling else population_digest,
        sampling_rule_digest=population_digest if sampling else None,
        grouping=_text(admission, "grouping"),
        scopes=scopes,
        uses=uses,
        allowed_outputs=allowed,
        public_outputs=public,
        purpose=_text(freeze, "purpose"),
        admission_digest=assignment_pin,
        reference_digest=reference_digest,
        freeze_digest=metadata_digest(freeze),
        **roots,
    )


def _open_member(stack, directory: int, name: str):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    handle = stack.enter_context(os.fdopen(fd, "rb"))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        raise ValueError("admitted artifact must be a regular file")
    return handle


def _check_bytes(handle: BinaryIO, pin: str) -> None:
    handle.seek(0)
    if hashlib.file_digest(handle, "sha256").hexdigest() != pin:
        raise ValueError("artifact failed byte authentication")
    handle.seek(0)


def _destination_paths(permit, run_id, paths):
    if not isinstance(paths, tuple) or not all(isinstance(p, Path) for p in paths):
        raise ValueError("consumer must return planned destination paths")
    allowed = {permit.output_root / run_id / name for name in permit.allowed_outputs}
    if len(set(paths)) != len(paths) or any(
        p not in allowed or p != p.resolve() for p in paths
    ):
        raise ValueError("out-of-scope output destination")
    return paths


def run_admitted_read(
    permit: ReadPermit,
    *,
    source: Path,
    audit_dir: Path,
    run_id: str,
    operator: str,
    consume: Callable[[Mapping[str, BinaryIO]], tuple[Path, ...]],
) -> tuple[Path, ...]:
    """Log one opening; deliver verified snapshots to a trusted, projection-limited consumer."""
    if (
        source.resolve() != permit.source_root
        or audit_dir.resolve() != permit.audit_root
    ):
        raise ValueError("source and audit destinations must match the admission")
    _filename(run_id)
    if permit.sole_run_id is not None and run_id != permit.sole_run_id:
        raise ValueError("Sealed assignment names a different single-use run identifier")
    if not isinstance(operator, str) or not operator.strip():
        raise ValueError("missing operator")
    log_path = permit.audit_root / f"{run_id}.jsonl"
    with os.fdopen(
        os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as log:

        def record(status, **details):
            event = dict(
                status=status,
                date=datetime.now(UTC).isoformat(),
                run_id=run_id,
                **details,
            )
            log.write(json.dumps(event, sort_keys=True) + "\n")
            log.flush()
            os.fsync(log.fileno())

        record(
            "opening",
            operator=operator,
            purpose=permit.purpose,
            consumer=permit.consumer,
            revision=permit.revision,
            receipt=permit.receipt,
            verified_by=permit.verified_by,
            verified_at=permit.verified_at,
            track=permit.track,
            role=permit.role,
            release=permit.release,
            partition=permit.partition,
            manifest=permit.manifest,
            manifest_digest=permit.manifest_digest,
            members=dict(permit.members),
            eligible_keys_digest=permit.eligible_keys_digest,
            sampling_rule_digest=permit.sampling_rule_digest,
            admission_digest=permit.admission_digest,
            freeze_digest=permit.freeze_digest,
            reference_digest=permit.reference_digest,
        )
        try:
            audit_fd = os.open(
                permit.audit_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            )
            try:
                os.fsync(audit_fd)
            finally:
                os.close(audit_fd)
            with ExitStack() as stack:
                directory = os.open(
                    permit.source_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
                )
                stack.callback(os.close, directory)
                _check_bytes(
                    _open_member(stack, directory, permit.manifest),
                    permit.manifest_digest,
                )
                streams = {}
                for name, pin in permit.members.items():
                    original = _open_member(stack, directory, name)
                    # Verify the actual stream handed to the parser even if the producer rewrites a file.
                    snapshot = stack.enter_context(
                        tempfile.TemporaryFile(dir=permit.audit_root)
                    )
                    shutil.copyfileobj(original, snapshot)
                    _check_bytes(snapshot, pin)
                    streams[name] = snapshot
                outputs = _destination_paths(
                    permit, run_id, consume(MappingProxyType(streams))
                )
        except BaseException as exc:
            record("failed", error_type=type(exc).__name__, outputs=[])
            raise
        record("success", outputs=[str(path) for path in outputs])
        return outputs
