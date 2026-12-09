"""Inventory producer evidence without reading evidence payloads."""

import hashlib
import json
import re
import subprocess
from functools import cache
from itertools import product
from pathlib import Path

_ROLES = {"training", "development", "calibration", "sealed_judge"}
_FREEZE = (
    "candidate",
    "reference",
    "support_rules",
    "practical_margins",
    "uncertainty_method",
)


def _hex(value, length=64):
    return (
        isinstance(value, str)
        and re.fullmatch(f"[0-9a-f]{{{length}}}", value) is not None
    )


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _manifest(root, spec, members):
    if not spec:
        return "missing"
    relative = Path(spec["path"])
    path = root / relative
    if (
        relative.name != "outputs.json"
        or relative.is_absolute()
        or ".." in relative.parts
    ):
        raise ValueError("Expected a relative detached outputs.json")
    if path.resolve() != root.resolve() / relative:
        raise ValueError("Detached manifest must not traverse symlinks")
    if not path.is_file():
        return "missing"
    raw = path.read_bytes()
    if _digest(raw) != spec["sha256"]:
        return "mismatch"
    actual = json.loads(raw)
    if not members or not all(
        _hex(pin) and actual.get(name, {}).get("sha256") == pin
        for name, pin in members.items()
    ):
        return "member_mismatch"
    return "verified"


def _receipt(root, pin, admission=False):
    if not pin:
        return "missing", None
    path = Path(pin["path"])
    prefix = ("specs", "receipts") if admission else ("specs",)
    if (
        path.parts[: len(prefix)] != prefix
        or ".." in path.parts
        or path.suffix != (".json" if admission else ".md")
        or not _hex(pin["commit"], 40)
    ):
        raise ValueError("Expected pinned producer decision metadata")
    if not (root / ".git").exists():
        return "missing", None
    result = subprocess.run(
        ["git", "-C", str(root), "cat-file", "blob", f"{pin['commit']}:{path}"],
        capture_output=True,
        check=False,
    )
    if result.returncode:
        return "missing", None
    if _digest(result.stdout) != pin["sha256"]:
        return "mismatch", None
    return "verified", json.loads(result.stdout) if admission else None


def _lineage(sources, key, trail=()):
    if key in trail:
        raise ValueError(f"Evidence lineage cycle at {key}")
    result = {key}
    for parent in sources.get(key, {}).get("upstream_ids", []):
        result.update(_lineage(sources, parent, (*trail, key)))
    return result


def _assigned(value):
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value not in {"unassigned", "unresolved", "unknown", "pending"}
        and not value.startswith("pending:")
    )


def _independent(root, development, consumer, sources, lineage, resolve):
    status, approval = _receipt(root, development.get("receipt"), admission=True)
    if status != "verified" or not approval:
        return False
    fields = (
        "consumer",
        "source_id",
        "release",
        "partition",
        "role",
        "assignment",
        "lineage_ids",
    )
    if any(development.get(k) != approval.get(k) for k in fields):
        return False
    if not all(
        _assigned(approval.get(k)) for k in ("source_id", "release", "partition")
    ):
        return False
    upstream = approval.get("lineage_ids")
    if not isinstance(upstream, list):
        return False
    source_id = approval["source_id"]
    dev_lineage = _lineage(sources, source_id)
    if not lineage.isdisjoint(dev_lineage):
        return False
    if set(upstream) != dev_lineage - {source_id}:
        return False
    if not all(
        sources.get(node, {}).get("lineage_complete") is True for node in dev_lineage
    ):
        return False
    selected = resolve(source_id, consumer, "development")
    if selected is None:
        return False
    if (
        selected["release"] != approval["release"]
        or selected["partition"] != approval["partition"]
        or selected["admission_receipt"] != development["receipt"]
        or selected["disposition"] != "eligible"
    ):
        return False
    return (
        approval.get("consumer") == consumer
        and approval.get("role") == "development"
        and approval.get("assignment") == "approved"
    )


def _evaluate(row, policies, complete, decision):
    role = row["role"]
    restricted = policies & {
        "evaluation_only",
        "diagnostic_only",
        "descriptive_only",
        "reference_only",
        "title_only",
    }
    allowed = {
        "reference": "reference_only",
        "diagnostic": "diagnostic_only",
        "descriptive": "descriptive_only",
    }
    scoped_public_role = role in allowed and (
        (allowed[role] == row["policy"] and not restricted - {allowed[role]})
        or (
            row["policy"] == "public_taxonomy"
            and role == "reference"
            and not restricted
        )
    )
    if scoped_public_role:
        blockers = []
        if (
            row["manifest"] or role != "reference" or row["policy"] == "public_taxonomy"
        ) and row["manifest_status"] != "verified":
            blockers.append("missing_verified_manifest")
        needs_producer = (
            role in {"diagnostic", "descriptive"} or row["policy"] == "public_taxonomy"
        )
        if (needs_producer and not row["authority_receipts"]) or any(
            a["status"] != "verified" for a in row["authority_receipts"]
        ):
            blockers.append("unverified_authority")
        if blockers:
            return "unresolved", blockers
        return allowed[role], []
    if (
        role not in _ROLES
        or restricted - {"evaluation_only"}
        or ("evaluation_only" in policies and role != "sealed_judge")
    ):
        return "blocked", ["producer_role_exclusion"]
    blockers = []
    if any(receipt["status"] != "verified" for receipt in row["authority_receipts"]):
        blockers.append("unverified_authority")
    if row["consumer"] not in {"retrieval", "relatedness", "worker_prediction"} or row[
        "policy"
    ] not in {"unassigned", "evaluation_only", "other_consumer"}:
        blockers.append("unknown_assignment_scope")
    if row["upstream_verification_status"] != "verified":
        blockers.append("unverified_upstream_scope_or_exposure")
    if not complete:
        blockers.append("incomplete_lineage")
    if row["manifest_status"] != "verified":
        blockers.append("missing_verified_manifest")
    if (
        not decision
        or decision.get("assignment") != "approved"
        or not _hex(decision.get("consumer_commit"), 40)
    ):
        blockers.append("missing_scoped_assignment")
    if row["exposure_status"] != "unexposed":
        blockers.append("exposure_unresolved_or_exposed")
    if row["known_overlap"] or row["overlap_audit_status"] != "checked":
        blockers.append("overlap_unresolved_or_present")
    if not _hex(decision.get("split")):
        blockers.append("missing_split_receipt")
    if role == "sealed_judge":
        if row["scoring_freeze_status"] != "signed":
            blockers.append("missing_signed_scoring_freeze")
        if decision.get("judge_sha256") not in row["artifact_pins"].values():
            blockers.append("missing_judge_pin")
        if (
            "evaluation_only" in policies
            and row["independent_development_status"] != "assigned"
        ):
            blockers.append("missing_independent_development")
    if not blockers:
        return "eligible", []
    return ("blocked" if restricted or decision else "unresolved"), blockers


def inventory_evidence(producer_root: Path, config: dict) -> list[dict]:
    """Resolve scoped roles from public manifests, pinned decisions and upstream restrictions."""
    sources = config["sources"]

    @cache
    def authority(key):
        pin = config.get("authorities", {}).get(key)
        if not pin:
            return {"authority_id": key, "status": "missing"}
        return {**pin, "status": _receipt(producer_root, pin)[0]}

    def scoped(source, field, consumer, role):
        mapping = source.get(field, {})
        if consumer in mapping:
            return mapping[consumer].get(role)
        return mapping.get(role)

    @cache
    def resolve(key, consumer, role):
        source = sources.get(key)
        if (
            not source
            or consumer not in source.get("consumers", [source["consumer"]])
            or role not in source["roles"]
        ):
            return None
        lineage = _lineage(sources, key)
        parents = [sources.get(node, {}) for node in sorted(lineage)]
        manifest = source.get("manifest")
        members = source.get("members", {})
        status = _manifest(producer_root, manifest, members)
        partition = scoped(source, "partitions", consumer, role) or f"pending:{role}"
        scope = dict(
            consumer=consumer,
            source_id=key,
            release=source["release"],
            partition=partition,
            role=role,
        )
        pin = scoped(source, "admissions", consumer, role)
        receipt_status, decision = _receipt(producer_root, pin, admission=True)
        if decision and (
            not _assigned(partition)
            or not _assigned(scope["release"])
            or any(decision.get(k) != v for k, v in scope.items())
        ):
            receipt_status, decision = "scope_mismatch", None
        decision = decision or {}
        overlap = decision.get("overlap", {})
        known = set(overlap.get("cases", []))
        for parent in parents:
            known.update(parent.get("known_overlap", []))
        ancestors, edges_verified = parent_decisions(source, consumer)
        for ancestor in ancestors:
            known.update(ancestor["known_overlap"])
        freeze = decision.get("freeze", {})
        dev = decision.get("independent_development", {})
        independent = role == "sealed_judge" and _independent(
            producer_root, dev, scope["consumer"], sources, lineage, resolve
        )
        inherited_exposure = any(
            p.get("exposure_status") == "exposed" for p in [*parents, *ancestors]
        )
        row = {
            **{
                k: v
                for k, v in source.items()
                if k not in {"roles", "partitions", "admissions", "members"}
            },
            **scope,
            "lineage_ids": sorted(lineage - {key}),
            "manifest_status": status,
            "artifact_pins": members,
            "authority_receipts": [authority(k) for k in source.get("authorities", [])],
            "admission_receipt": pin,
            "admission_status": receipt_status,
            "decision": decision or None,
            "known_overlap": sorted(known),
            "overlap_audit_status": "checked"
            if overlap.get("checked") is True and isinstance(overlap.get("cases"), list)
            else "unresolved",
            "exposure_status": "exposed"
            if inherited_exposure
            else decision.get("exposure", "unresolved"),
            "independent_development_status": "assigned"
            if independent
            else "unresolved",
            "scoring_freeze_status": "signed"
            if decision.get("signed_by") and all(_hex(freeze.get(k)) for k in _FREEZE)
            else "unresolved",
            "sealed_read_gate": "closed",
            "opening_log_required": role == "sealed_judge",
        }
        complete = all(p.get("lineage_complete") is True for p in parents)
        row["upstream_verification_status"] = (
            "verified" if edges_verified else "unresolved"
        )
        policies = {p.get("policy") for p in parents}
        row["disposition"], row["blockers"] = _evaluate(
            row, policies, complete, decision
        )
        return row

    def parent_decisions(source, consumer):
        required = set(source.get("upstream_ids", []))
        edges = [
            e
            for e in source.get("upstream_partitions", [])
            if e.get("consumer", consumer) == consumer
        ]
        complete = {edge["source_id"] for edge in edges} == required
        ancestors = []
        for edge in edges:
            if edge["source_id"] not in required:
                continue
            parent = sources.get(edge["source_id"], {})
            release, partition = edge.get("release"), edge.get("partition")
            if (
                not _assigned(release)
                or release != parent.get("release")
                or not _assigned(partition)
            ):
                complete = False
                continue
            roles = [
                role
                for role in parent.get("roles", [])
                if scoped(parent, "partitions", consumer, role) == partition
            ]
            matched = [
                r
                for role in roles
                if (r := resolve(edge["source_id"], consumer, role)) is not None
            ]
            if not matched or not all(
                r["admission_status"] == "verified"
                and r["exposure_status"] == "unexposed"
                and r["decision"].get("assignment") == "approved"
                and r["overlap_audit_status"] == "checked"
                and r["upstream_verification_status"] == "verified"
                for r in matched
            ):
                complete = False
            ancestors.extend(matched)
        return ancestors, complete

    rows = []
    for key, source in sources.items():
        consumers = source.get("consumers", [source["consumer"]])
        for consumer, role in product(consumers, source["roles"]):
            rows.append(resolve(key, consumer, role))
    return rows
