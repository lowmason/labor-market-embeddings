"""Bind the targeted wave-one continuation to its stopped parent and design audit."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_cli import SCALE_CONFIG, load_prepared
from .scale_design import validate_design
from .scale_ledger import SLOT_FORMAT, ScaleLedger, _dump, freeze_requests
from .scale_review import _FILES as REVIEW_STAGE_FILES
from .scale_review import read_review_history, review_state

POLICY = SCALE_CONFIG.with_name("synthetic_naics_wave1_requalification.json")
WATER, TOURS = "312112", "561520"
TARGETS = (WATER, TOURS)
COHORT = "w001-r1-initial"
STOP = "w001-r3-repair"
PARENT_ROUNDS = (COHORT, "w001-r2-repair", STOP)
AUDIT = f"design-audits/{COHORT}"


def _release_lineage(parent, pins):
    release = parent.root / "releases" / pins["release_id"]
    receipt = json.loads(_verified(release, "receipt.json", pins["snapshot_sha256"]))
    binding = {
        k: pins[k]
        for k in ("assembly_sha256", "assembly_receipt_sha256", "comparison_sha256")
    }
    files = {
        "report.json": pins["report_sha256"],
        "corpus.parquet": pins["corpus_sha256"],
    }
    if (
        receipt
        != {
            "stage": "releases",
            "schema_version": 1,
            "prepare_sha256": parent.prepare_sha256,
            **binding,
            "files": files,
        }
        or _hash(_json(binding)) != pins["release_id"]
    ):
        raise ValueError("Snapshot differs from the pinned release lineage")
    report = json.loads(_verified(release, "report.json", files["report.json"]))
    _verified(release, "corpus.parquet", files["corpus.parquet"])
    if (
        report["status"] != "partial"
        or any(report[key] != val for key, val in binding.items())
        or _hash(_json(report["comparison"])) != pins["comparison_sha256"]
    ):
        raise ValueError("Expected the pinned partial report and comparison")
    folder = parent.root / "assemblies" / pins["assembly_sha256"]
    assembly = json.loads(
        _verified(folder, "receipt.json", pins["assembly_receipt_sha256"])
    )
    identity = {
        key: value
        for key, value in assembly.items()
        if key not in {"stage", "schema_version", "files"}
    }
    if (
        _hash(_json(identity)) != pins["assembly_sha256"]
        or assembly["stage"] != "assemblies"
        or assembly["prepare_sha256"] != parent.prepare_sha256
        or assembly["corpus_sha256"] != pins["corpus_sha256"]
        or assembly["pending_batches"]
        or assembly["pending_review_sha256"]
        or set(assembly["files"]) != {"comparison-template.json", "candidates.jsonl"}
        or assembly["files"]["candidates.jsonl"] != assembly["candidate_sha256"]
    ):
        raise ValueError("Invalid parent assembly lineage")
    for name, digest in assembly["files"].items():
        _verified(folder, name, digest)
    return assembly


def _verify_parent(parent_run, run, pins):
    if run.resolve().is_relative_to(
        parent_run.resolve()
    ) or parent_run.resolve().is_relative_to(run.resolve()):
        raise ValueError("Parent and continuation roots must be separate")
    prepared = load_prepared(parent_run, expected_receipt_sha256=pins["prepare_sha256"])
    parent = ScaleLedger(parent_run, prepared, review_state)
    _verified(parent_run, "manifest.parquet", pins["manifest_sha256"])
    _verified(parent_run / "qualifications" / STOP, "receipt.json", pins["stop_sha256"])
    assembly = _release_lineage(parent, pins)

    for stage in ("requests", "screens", "qualifications"):
        if parent._names(stage) != sorted(PARENT_ROUNDS):
            raise ValueError(
                "Parent advanced or departed from the stopped three-round history"
            )
    latest, seen = parent._history()
    if latest[1] != STOP or latest[3] != assembly["screen_sha256"]:
        raise ValueError("Final parent screen differs from the pinned assembly")
    batches = {
        batch
        for name in PARENT_ROUNDS
        for batch in seen[f"requests/{name}"][0]["batches"]
    }
    if set(parent._names("responses")) != batches:
        raise ValueError("Unexpected parent response outside stopped history")
    history = read_review_history(parent, require_latest=True)
    last = history.qualifications[-1]
    failed = {
        code for code, row in last["activity_coverage"].items() if not row["passes"]
    }
    if (
        assembly["qualification_sha256"] != dict(history.evidence)
        or history.evidence[-1]
        != (f"qualifications/{STOP}/receipt.json", pins["stop_sha256"])
        or last["dispatch"] != STOP
        or last["wave"] != 1
        or last["decision"] != "stop"
        or last["failed_rate_waves"]
        or any(p["status"] != "resolved" for p in last["recurring_pairs"])
        or set(last["exhausted_semantic_codes"]) != set(TARGETS)
        or set(last["pending_semantic_codes"]) != set(TARGETS)
        or failed != set(TARGETS)
    ):
        raise ValueError(
            "Expected a wave one stop for only the two audited diversity failures"
        )
    return parent


def _audit_packet(parent, policy, references_sha256):
    manifest = parent.manifest.filter(pl.col("code").is_in(TARGETS))
    plans = validate_design(manifest, parent.references, policy["design"], wave=1)
    if (
        set(plans[WATER]["activities"]) != {"still", "naturally_carbonated"}
        or "scope_exception" in plans[WATER]
        or set(plans[TOURS]["activities"]) != {"tour_assembly"}
    ):
        raise ValueError("Unapproved continuation activities or water scope exception")
    locators = set()
    for plan in plans.values():
        locators.update(plan.get("scope_exception_locators", []))
        for cited in plan["activity_locators"].values():
            locators.update(cited)
        for contrast in plan["contrasts"]:
            locators.update(contrast["source_locators"])
    evidence = parent.references.filter(
        pl.col("locator").is_in(sorted(locators))
        & pl.col("kind").is_in(["definition", "index"])
    )
    return {
        "design": plans,
        "design_sha256": _hash(_json(plans)),
        "references_sha256": references_sha256,
        "evidence": evidence.select("code", "kind", "locator", "text")
        .sort("code", "kind", "locator")
        .to_dicts(),
        "designer_ids": policy["designer_ids"],
        "generator_ids": policy["generator_ids"],
    }


def _prepare_inputs(parent_run, run, policy):
    parent = _verify_parent(parent_run, run, policy["parent"])
    parent_receipt = json.loads(
        _verified(parent_run, "receipt.json", parent.prepare_sha256)
    )
    files = {
        name: _verified(parent_run, name, parent_receipt["files"][name])
        for name in ("manifest.parquet", "references.parquet")
    }
    packet = _audit_packet(
        parent, policy, parent_receipt["files"]["references.parquet"]
    )
    if parent.config["run_id"] == policy["run_id"]:
        raise ValueError("Continuation needs a distinct run identity")
    config = {
        **parent.config,
        "run_id": policy["run_id"],
        "prompt_revision": policy["prompt_revision"],
        "pilot_cohort": {},
        "continuation": policy["parent"],
    }
    files["config.json"] = _json(config)
    receipt = {
        "schema_version": 1,
        "stage": "prepare",
        "run_id": policy["run_id"],
        "continuation": policy["parent"],
        "policy_sha256": _hash(_json(policy)),
        "files": {name: _hash(raw) for name, raw in files.items()},
        "audit_packet_sha256": _hash(_json(packet)),
    }
    files.update({"receipt.json": _json(receipt), "audit-packet.json": _json(packet)})
    return files


def prepare_continuation(parent_run: Path, run: Path, *, policy: dict) -> Path:
    """Publish the immutable child preparation and eligible design-audit handoff."""
    files = _prepare_inputs(parent_run, run, policy)
    run.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / "prepare"
        stage.mkdir()
        for name, raw in files.items():
            (stage / name).write_bytes(raw)
        _publish(stage, run)
    return run / "receipt.json"


class _ContinuationLedger(ScaleLedger):
    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=False
    ):
        raise ValueError("Continuation requests require the audited fixed cohort")


def _open_inputs(parent_run, run, policy):
    files = _prepare_inputs(parent_run, run, policy)
    prepared = load_prepared(run, expected_receipt_sha256=_hash(files["receipt.json"]))
    packet = json.loads(
        _verified(run, "audit-packet.json", _hash(files["audit-packet.json"]))
    )
    ledger = _ContinuationLedger(run, prepared, review_state)
    return ledger, packet


def _cohort_exists(ledger):
    """Check published nodes under the lock before interpreting a missing cohort."""
    requests = ledger._names("requests")
    if set(requests) - {COHORT}:
        raise ValueError("Unexpected request tranche in fixed continuation")
    if COHORT in requests:
        return True
    downstream = ("responses", "screens", *REVIEW_STAGE_FILES, "assemblies", "releases")
    if any(ledger._names(stage) for stage in downstream):
        raise ValueError("Missing request cohort for existing downstream evidence")
    return False


def open_continuation(parent_run: Path, run: Path, *, policy: dict) -> ScaleLedger:
    """Revalidate the stopped parent, full child inventory and any locked cohort."""
    ledger, packet = _open_inputs(parent_run, run, policy)
    with ledger._publication_lock():
        if _cohort_exists(ledger):
            raw = (run / AUDIT / "audit.json").read_bytes()
            _validate_audit(json.loads(raw), packet)
            _publish_cohort(ledger, packet, raw)
    return ledger


def _validate_audit(audit, packet):
    if not isinstance(audit, dict) or any(
        audit.get(k) != packet[k] for k in ("design_sha256", "references_sha256")
    ):
        raise ValueError(
            "Design audit does not bind the current design and eligible references"
        )
    actor = audit.get("auditor_id")
    contributors = {
        name.strip().casefold()
        for name in packet["designer_ids"] + packet["generator_ids"]
    }
    if (
        not isinstance(actor, str)
        or not actor.strip()
        or actor.strip().casefold() in contributors
    ):
        raise ValueError("Independent design auditor required")
    decisions = audit.get("decisions")
    if not isinstance(decisions, dict) or set(decisions) != set(TARGETS):
        raise ValueError("Design audit decisions must cover both codes")
    for code, plan in packet["design"].items():
        decision = decisions[code]
        if (
            not isinstance(decision, dict)
            or decision.get("approved") is not True
            or not isinstance(decision.get("activities"), list)
            or sorted(decision["activities"]) != sorted(plan["activities"])
            or decision.get("scope_exception") != plan.get("scope_exception")
            or decision.get("contrast_facts")
            != [c["distinguishing_fact"] for c in plan["contrasts"]]
            or not isinstance(decision.get("rationale"), str)
            or not decision["rationale"].strip()
        ):
            raise ValueError(f"Incomplete or negative design audit for {code}")


def _slots(design):
    still = {1, 2, 3, 4, 9, 10, 11, 12, 13, 18, 19}
    slots = []
    for code in TARGETS:
        for slot, fmt in SLOT_FORMAT.items():
            if fmt == "close_code":
                activity = design[code]["contrasts"][slot - 23]["activity_id"]
            elif code == TOURS:
                activity = "tour_assembly"
            else:
                activity = "still" if slot in still else "naturally_carbonated"
            slots.append(
                {
                    "code": code,
                    "slot": slot,
                    "format": fmt,
                    "attempt": 1,
                    "activity_id": activity,
                }
            )
    return slots


def _publish_cohort(ledger, packet, raw):
    audit_key = ledger.root / AUDIT
    key = f"requests/{COHORT}"
    if (ledger.root / key).exists() and not (audit_key / "receipt.json").is_file():
        raise ValueError("Missing locked design audit")
    audit = ledger._publish_node(
        AUDIT,
        {
            "design_sha256": packet["design_sha256"],
            "references_sha256": packet["references_sha256"],
        },
        {"audit.json": raw},
    )
    design = packet["design"]
    slots = _slots(design)
    frame = freeze_requests(
        ledger.references,
        design,
        pl.DataFrame(slots),
        run_id=ledger.config["run_id"],
        prompt_revision=ledger.config["prompt_revision"],
        style_guidance=ledger.config["style_guidance"],
    )
    frame = frame.join(
        ledger.manifest.select("code", "sector_code"), on="code", maintain_order="left"
    ).with_columns(
        pl.lit(1).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )
    files = {"design.json": _json(design), "slots.json": _json(slots)}
    for code in TARGETS:
        files[f"{code}.jsonl"] = _dump(frame.filter(pl.col("code") == code))
    return ledger._publish_node(
        key,
        {
            "wave": 1,
            "round": 1,
            "tranche": "initial",
            "parents": {},
            "batches": {f"{COHORT}.{code}": code for code in TARGETS},
            "attempted": frame.height,
            "audit_sha256": _hash(raw),
            "review_evidence": {f"{AUDIT}/receipt.json": _hash(_json(audit))},
        },
        files,
    )


def freeze_cohort(
    parent_run: Path, run: Path, audit_path: Path, *, policy: dict
) -> dict:
    """Lock a positive independent decision before publishing either request batch."""
    ledger, packet = _open_inputs(parent_run, run, policy)
    raw = audit_path.read_bytes()
    _validate_audit(json.loads(raw), packet)
    with ledger._publication_lock():
        _cohort_exists(ledger)
        return _publish_cohort(ledger, packet, raw)
