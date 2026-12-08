"""Bind the targeted wave-one continuation to its stopped parent and design audit."""

import fcntl
import io
import json
import os
from collections import Counter
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .review import _rate
from .scale_cli import _PREPARED_FILES, SCALE_CONFIG, load_prepared
from .scale_design import validate_design
from .scale_ledger import (
    SLOT_FORMAT,
    ScaleLedger,
    _counts,
    _deficits,
    _dispatch,
    _dump,
    _first_round,
    _generator_ids,
    freeze_requests,
    screen_snapshot,
)
from .scale_release import (
    QUOTAS,
    _comparison,
    candidate_bytes,
    comparison_template,
    select_corpus,
)
from .scale_review import _FILES as REVIEW_STAGE_FILES
from .scale_review import (
    ReviewHistory,
    _identity,
    _joined,
    _pairs,
    read_pending_review,
    read_review_history,
    review_state,
)

POLICY = SCALE_CONFIG.with_name("synthetic_naics_wave1_requalification.json")
WATER, TOURS = "312112", "561520"
TARGETS = (WATER, TOURS)
COHORT = "w001-r1-initial"
STOP = "w001-r3-repair"
PARENT_ROUNDS = (COHORT, "w001-r2-repair", STOP)
AUDIT = f"design-audits/{COHORT}"

_CHILD_NODE_FILES = {
    AUDIT: {"audit.json"},
    f"requests/{COHORT}": {
        "design.json",
        "slots.json",
        *(f"{code}.jsonl" for code in TARGETS),
    },
    **{
        f"responses/{COHORT}.{code}": {"responses.jsonl", "candidates.jsonl"}
        for code in TARGETS
    },
    f"screens/{COHORT}": {"screened.jsonl"},
    **{f"{stage}/{COHORT}": files for stage, files in REVIEW_STAGE_FILES.items()},
}


def _owned_path(root, relative):
    path = root / relative
    if path.resolve() != root.resolve() / relative:
        raise ValueError("Frozen evidence is outside its expected location")
    return path


def _check_child_paths(run):
    """Establish ownership of the fixed graph before shared ledger readers open it."""
    for name in ("receipt.json", "audit-packet.json", *_PREPARED_FILES):
        _owned_path(run, name)
    for key, files in _CHILD_NODE_FILES.items():
        node = _owned_path(run, key)
        if node.exists():
            for name in ("receipt.json", *files):
                _owned_path(run, Path(key) / name)


def _instance_id(run):
    receipt = json.loads(_owned_path(run, "receipt.json").read_bytes())
    value = receipt.get("instance_id")
    if not isinstance(value, str) or len(value) != 32:
        raise ValueError("Missing or invalid continuation instance ID")
    identifier = UUID(value)
    if identifier.version != 4 or identifier.hex != value:
        raise ValueError("Invalid continuation instance ID")
    return value


def _read_locked_audit(run, key=AUDIT):
    audit = Path(key)
    receipt_path = _owned_path(run, audit / "receipt.json")
    receipt = json.loads(receipt_path.read_bytes())
    payload = _owned_path(run, audit / "audit.json")
    return _verified(payload.parent, payload.name, receipt["files"]["audit.json"])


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


def _separate_roots(parent_run, run):
    if run.resolve().is_relative_to(
        parent_run.resolve()
    ) or parent_run.resolve().is_relative_to(run.resolve()):
        raise ValueError("Parent and continuation roots must be separate")


def _verify_parent(parent_run, run, pins):
    _separate_roots(parent_run, run)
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
    return parent, history, latest[3]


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


def _prepare_inputs(parent_run, run, policy, instance_id):
    parent, history, screen_digest = _verify_parent(parent_run, run, policy["parent"])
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
        "instance_id": instance_id,
        "run_id": policy["run_id"],
        "prompt_revision": policy["prompt_revision"],
        "pilot_cohort": {},
        "continuation": policy["parent"],
    }
    files["config.json"] = _json(config)
    receipt = {
        "schema_version": 1,
        "stage": "prepare",
        "instance_id": instance_id,
        "run_id": policy["run_id"],
        "continuation": policy["parent"],
        "policy_sha256": _hash(_json(policy)),
        "files": {name: _hash(raw) for name, raw in files.items()},
        "audit_packet_sha256": _hash(_json(packet)),
    }
    files.update({"receipt.json": _json(receipt), "audit-packet.json": _json(packet)})
    return files, parent, history, screen_digest


def prepare_continuation(parent_run: Path, run: Path, *, policy: dict) -> Path:
    """Publish the immutable child preparation and eligible design-audit handoff."""
    _separate_roots(parent_run, run)
    run.parent.mkdir(parents=True, exist_ok=True)
    # The child inode does not exist on first prepare. Its parent serializes creation.
    fd = os.open(run.parent, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _check_child_paths(run)
        if run.exists() and any(run.iterdir()):
            instance_id = _instance_id(run)
        else:
            instance_id = uuid4().hex
        files, *_ = _prepare_inputs(parent_run, run, policy, instance_id)
        with TemporaryDirectory(dir=run.parent) as temporary:
            stage = Path(temporary) / "prepare"
            stage.mkdir()
            for name, raw in files.items():
                (stage / name).write_bytes(raw)
            _publish(stage, run)
    finally:
        os.close(fd)
    return run / "receipt.json"


def screen_requalification(
    historical: pl.DataFrame,
    fresh: pl.DataFrame,
    references: pl.DataFrame,
    *,
    confirmed_ids: set[str],
) -> pl.DataFrame:
    """Re-screen both histories. Retired targets keep their mechanical result and lose admission."""
    incumbent_ids = set(historical["example_id"])
    combined = pl.concat([historical, fresh], how="diagonal_relaxed")
    screened = screen_snapshot(
        combined, references, confirmed_ids=confirmed_ids, incumbent_ids=incumbent_ids
    )
    retired = pl.col("example_id").is_in(incumbent_ids) & pl.col("code").is_in(TARGETS)
    return screened.with_columns(
        (pl.col("active") & ~retired).alias("active"),
        pl.when(pl.col("example_id").is_in(incumbent_ids))
        .then(pl.lit("parent"))
        .otherwise(pl.lit("fresh"))
        .alias("origin"),
    )


_ROLE_FILES = {
    "locked-primary": ("judgments.jsonl", "reviewer_id"),
    "locked-secondary": ("judgments.jsonl", "reviewer_id"),
    "review-labels": ("resolutions.jsonl", "resolver_id"),
    "qualifications": ("activities.jsonl", "auditor_id"),
}


def _provisional_state(ledger, latest):
    return replace(review_state(ledger, latest), released_wave=1, repairs=())


class _ContinuationLedger(ScaleLedger):
    wave = 1
    cohort = COHORT
    targets = TARGETS
    audit = AUDIT
    parent_stop = (1, 3, "repair")

    def __init__(
        self, run, prepared, parent, parent_history, parent_screen_sha256, packet
    ):
        super().__init__(run, prepared, _provisional_state)
        self.parent = parent
        self.parent_history = parent_history
        self.parent_screen_sha256 = parent_screen_sha256
        self.confirmed_ids = set(
            parent_history.judged.filter(pl.col("outcome") == "exact")["example_id"]
        )
        self.planned_generators = {
            _identity(actor) for actor in packet["generator_ids"]
        }

    def _check_prepare(self, seen):
        if "prepare" not in seen:
            _check_child_paths(self.root)
        super()._check_prepare(seen)

    @contextmanager
    def _publication_lock(self):
        with super()._publication_lock():
            _check_child_paths(self.root)
            yield

    def _check_roles(self, pending_key=None, pending_metadata=None, pending_files=None):
        """Validate the complete actor sets, both before publication and on replay."""
        design_auditor = _identity(
            json.loads(_read_locked_audit(self.root, self.audit))["auditor_id"]
        )
        generation = self.planned_generators.copy()
        for code in self.targets:
            key = f"responses/{self.cohort}.{code}"
            directory = self.root / key
            if key == pending_key:
                settings = pending_metadata["generation_config"]
            elif directory.exists():
                settings = json.loads((directory / "receipt.json").read_bytes())[
                    "generation_config"
                ]
            else:
                continue
            generation.update(_generator_ids(settings))
        if design_auditor in generation:
            raise ValueError("Generation must be independent of the design auditor")
        previous = generation.copy()
        for stage, (filename, field) in _ROLE_FILES.items():
            key = f"{stage}/{self.cohort}"
            directory = self.root / key
            if key == pending_key:
                raw = pending_files[filename]
            elif directory.exists():
                receipt = json.loads((directory / "receipt.json").read_bytes())
                raw = _verified(directory, filename, receipt["files"][filename])
            else:
                continue
            team = {
                _identity(json.loads(line)[field]) for line in raw.splitlines() if line
            }
            if previous & team:
                raise ValueError(f"{stage} requires independent actor identities")
            previous.update(team)

    def _publish_node(self, key, metadata, files):
        if key.split("/")[0] in {"responses", *_ROLE_FILES}:
            self._check_roles(key, metadata, files)
        return super()._publish_node(key, metadata, files)

    _screen_histories = staticmethod(screen_requalification)

    def _screen_evidence(self, seen):
        request_key = f"requests/{self.cohort}"
        request, digest = self._verify(request_key, seen=seen)
        parents, frames = self._response_frames(request_key, request, digest, seen)
        historical, parent_digest = self.parent.read_screen(
            *self.parent_stop, expected_sha256=self.parent_screen_sha256
        )
        full = self._screen_histories(
            historical,
            pl.concat(frames, how="diagonal_relaxed"),
            self.references,
            confirmed_ids=self.confirmed_ids,
        )
        fresh = full.filter(
            pl.col("example_id").is_in(
                pl.concat(frames, how="diagonal_relaxed")["example_id"].to_list()
            )
        )
        counts, reasons = _counts(fresh)
        metadata = {
            "wave": self.wave,
            "round": 1,
            "tranche": "initial",
            "sequence": 1,
            "previous_screen": None,
            "parents": {request_key: digest, **parents},
            "review_evidence": request["review_evidence"],
            "first_round": _first_round(fresh),
            "counts": counts,
            "reasons": reasons,
            "deficits": _deficits(fresh, self.config["format_quotas"]),
            "parent_screen_sha256": parent_digest,
            "full_screen_sha256": _hash(_dump(full)),
            "rejections": full.filter(~pl.col("mechanically_eligible"))
            .select(
                "origin", "example_id", "code", "normalized_text", "rejection_reasons"
            )
            .to_dicts(),
        }
        return full, metadata, {"screened.jsonl": _dump(fresh)}

    def screen(self, wave, round_no, tranche, *, require_prior_qualification=False):
        if _dispatch(wave, round_no, tranche) != self.cohort:
            raise ValueError("Expected the fixed continuation cohort")
        with self._publication_lock():
            _, metadata, files = self._screen_evidence({})
            return self._publish_node(f"screens/{self.cohort}", metadata, files)

    def _verify_screen(self, receipt, seen):
        full, metadata, files = self._screen_evidence(seen)
        expected = {
            "schema_version": 1,
            "stage": "screens",
            "prepare_sha256": self.prepare_sha256,
            **metadata,
            "files": {name: _hash(raw) for name, raw in files.items()},
        }
        if receipt != expected:
            raise ValueError("Child screen differs from the recomputed full history")
        self._check_roles()
        return full

    def read_full_screen(self):
        """Return all original attempts after verifying the frozen fresh projection."""
        seen = {}
        receipt, _ = super()._verify(f"screens/{self.cohort}", seen=seen)
        return self._verify_screen(receipt, seen)

    def _verify(self, key, expected=None, *, seen=None):
        seen = {} if seen is None else seen
        cached = key in seen
        receipt, digest = super()._verify(key, expected, seen=seen)
        if not cached and key.startswith("screens/"):
            self._verify_screen(receipt, seen)
        if not cached and key.startswith("responses/"):
            # Re-derive candidates from the frozen requests and original response bytes.
            raw = _verified(
                self.root / key, "responses.jsonl", receipt["files"]["responses.jsonl"]
            )
            self.ingest(
                receipt["batch_id"],
                raw,
                receipt["model_version"],
                receipt["generation_config"],
            )
        return receipt, digest

    def verify_progress(self):
        for stage in ("screens", *REVIEW_STAGE_FILES):
            if set(self._names(stage)) - {self.cohort}:
                raise ValueError("Unexpected continuation tranche")
        expected_batches = {f"{self.cohort}.{code}" for code in self.targets}
        batches = self._names("responses")
        if set(batches) - expected_batches:
            raise ValueError("Unexpected continuation response batch")
        self._check_roles()
        latest = self.latest_screen()
        if latest is None:
            seen = {}
            for batch in batches:
                self._verify(f"responses/{batch}", seen=seen)
            if any(self._names(stage) for stage in REVIEW_STAGE_FILES):
                raise ValueError("Missing child screen for locked reviews")
        elif self._names("qualifications"):
            read_review_history(self, require_latest=True)
        else:
            read_pending_review(self, *latest, ReviewHistory())

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=False
    ):
        raise ValueError("Continuation requests require the audited fixed cohort")


def _open_inputs(parent_run, run, policy, *, ledger_type=_ContinuationLedger):
    _check_child_paths(run)
    files, parent, history, digest = _prepare_inputs(
        parent_run, run, policy, _instance_id(run)
    )
    prepared = load_prepared(run, expected_receipt_sha256=_hash(files["receipt.json"]))
    packet = json.loads(
        _verified(run, "audit-packet.json", _hash(files["audit-packet.json"]))
    )
    ledger = ledger_type(run, prepared, parent, history, digest, packet)
    return ledger, packet


def _cohort_exists(ledger):
    """Check published nodes under the lock before interpreting a missing cohort."""
    requests = ledger._names("requests")
    if set(requests) - {COHORT}:
        raise ValueError("Unexpected request tranche in fixed continuation")
    if COHORT in requests:
        return True
    downstream = (
        "responses",
        "screens",
        *REVIEW_STAGE_FILES,
        "assemblies",
        "releases",
        "requalifications",
    )
    if any(ledger._names(stage) for stage in downstream):
        raise ValueError("Missing request cohort for existing downstream evidence")
    return False


def open_continuation(parent_run: Path, run: Path, *, policy: dict) -> ScaleLedger:
    """Revalidate the stopped parent, full child inventory and any locked cohort."""
    ledger, packet = _open_inputs(parent_run, run, policy)
    with ledger._publication_lock():
        if _cohort_exists(ledger):
            raw = _read_locked_audit(run)
            _validate_audit(json.loads(raw), packet)
            _publish_cohort(ledger, packet, raw)
            ledger.verify_progress()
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


def score_cohort(fresh: pl.DataFrame, judged: pl.DataFrame, *, targets=TARGETS) -> dict:
    """Measure the fixed cohort. Every eligible ID must have its bound final label."""
    indexed, reviewed = _joined(fresh, judged)
    slots = Counter((r["code"], r["slot"], r["format"]) for r in indexed.values())
    expected = Counter(
        (code, slot, fmt) for code in targets for slot, fmt in SLOT_FORMAT.items()
    )
    if slots != expected:
        raise ValueError("Expected exactly the frozen 25 slots for each target")
    eligible = {eid for eid, r in indexed.items() if r["mechanically_eligible"]}
    if eligible != reviewed.keys():
        raise ValueError("Eligible and reconciled candidate identities differ")

    def by_format(rows):
        return {
            fmt: _rate([r for r in rows if r["format"] == fmt], 80) for fmt in QUOTAS
        }

    by_code = {}
    for code in targets:
        rows = [r for r in reviewed.values() if r["code"] == code]
        by_code[code] = {
            "attempted": 25,
            "eligible": len(rows),
            "mechanical_yield": len(rows) / 25,
            "mechanical_pass": len(rows) >= 20,
            "exact": _rate(rows, 0)["exact"],
            "reviewed": len(rows),
            "by_format": by_format(rows),
        }
    overall = _rate(reviewed.values(), 90)
    formats = by_format(reviewed.values())

    def fraction(counts):
        return counts["exact"] / counts["reviewed"] if counts["reviewed"] else None

    return {
        "exact_rates": {
            "overall": fraction(overall),
            "by_format": {fmt: fraction(counts) for fmt, counts in formats.items()},
        },
        "by_code": by_code,
        "by_format": formats,
        "overall": overall,
        "mechanical_pass": all(c["mechanical_pass"] for c in by_code.values()),
        "exact_pass": overall["passes"] and all(f["passes"] for f in formats.values()),
    }


def _selected_activities(corpus, activities, tour_scope_exception):
    counts = Counter(corpus.select("code", "activity_id").iter_rows())
    coverage = {}
    for audit in activities.iter_rows(named=True):
        code = audit["code"]
        selected = {a: counts[code, a] for a in sorted(audit["confirmed_activity_ids"])}
        exception = audit["scope_exception"]
        if code == WATER:
            enough = not exception and all(
                selected.get(a, 0) >= 2 for a in ("still", "naturally_carbonated")
            )
        elif code == TOURS:
            enough = (
                bool(exception)
                and exception == tour_scope_exception
                and selected.get("tour_assembly", 0) >= 1
            )
        else:
            enough = sum(n > 0 for n in selected.values()) >= (1 if exception else 2)
        coverage[code] = {
            "selected_counts": selected,
            "scope_exception": exception,
            "passes": audit["diversity_verified"] and enough,
        }
    return coverage


def combined_opening_reviews(parent, child):
    # The child's dispatch was authorized by the parent stop. Child reviews occurred later.
    offset = max(parent.sequences.values())
    fresh_judged = child.judged.with_columns(
        pl.col("sequence", "generated_sequence", "dispatch_review_sequence") + offset
    )
    judged = pl.concat([parent.judged, fresh_judged], how="diagonal_relaxed")
    activities = pl.concat(
        [parent.activities.filter(~pl.col("code").is_in(TARGETS)), child.activities],
        how="diagonal_relaxed",
    )
    return judged, activities


def _reconcile_selection(full, parent, child, manifest, *, tour_scope_exception):
    judged, activities = combined_opening_reviews(parent, child)
    if set(activities["code"]) != set(manifest.filter(pl.col("wave") == 1)["code"]):
        raise ValueError("Missing opening-wave activity evidence")
    _, reviewed = _joined(full, judged)
    boundaries = {rid for ids in activities["boundary_review_ids"] for rid in ids}
    pairs = _pairs(
        reviewed.values(),
        boundaries,
        continuation_review_ids=set(child.judged["review_id"]),
    )
    corpus = select_corpus(full, judged, activities, manifest, recurring_pairs=pairs)
    corpus = corpus.join(
        full.select("example_id", "origin"),
        on="example_id",
        validate="1:1",
        maintain_order="left",
    ).join(
        judged.select("example_id", "review_id"),
        on="example_id",
        validate="1:1",
        maintain_order="left",
    )
    retained = set(corpus["review_id"])
    for pair in pairs:
        evidence = pair["resolution_review_ids"]
        for code, ids in evidence.items():
            evidence[code] = sorted(retained.intersection(ids))
        pair["status"] = "resolved" if all(evidence.values()) else "open"
    return corpus, _selected_activities(corpus, activities, tour_scope_exception), pairs


def _assembly_summary(
    ledger, full, parent, child, corpus, coverage, pairs, screen, pins
):
    fresh = full.filter(pl.col("origin") == "fresh")
    scored = score_cohort(fresh, child.judged)
    history = child.qualifications[-1]
    outcomes = Counter(child.judged["outcome"])
    counts = {
        "attempted": fresh.height,
        "generated": sum(r["generated"] for r in screen["counts"]),
        "screened": fresh.height,
        "eligible": sum(r["eligible"] for r in screen["counts"]),
        "reviewed": child.judged.height,
        **{
            outcome: outcomes[outcome]
            for outcome in ("exact", "broader_ambiguous", "different_code")
        },
        "admitted": corpus.filter(pl.col("origin") == "fresh").height,
    }
    prior_path = ledger.parent.root / "releases" / pins["release_id"]
    incumbent = pl.read_parquet(
        _verified(prior_path, "corpus.parquet", pins["corpus_sha256"])
    )
    occupied = set(corpus.select("code", "slot").iter_rows())
    reopened = set(incumbent.select("code", "slot").iter_rows()) - occupied
    per_format = Counter(corpus.select("code", "format").iter_rows())
    opening_codes = sorted(ledger.manifest.filter(pl.col("wave") == 1)["code"])
    deficits = [
        {"code": c, "format": fmt, "deficit": quota - per_format[c, fmt]}
        for c in opening_codes
        for fmt, quota in QUOTAS.items()
        if per_format[c, fmt] < quota
    ]
    activity_pass = all(c["passes"] for c in coverage.values())
    confusion_pass = all(p["status"] == "resolved" for p in pairs)
    return {
        **scored,
        "activity_pass": activity_pass,
        "confusion_pass": confusion_pass,
        "precomparison_pass": scored["mechanical_pass"]
        and scored["exact_pass"]
        and activity_pass
        and confusion_pass,
        "activity_coverage": coverage,
        "recurring_pairs": pairs,
        "counts": counts,
        "rejection_reasons": screen["reasons"],
        "screen_counts": screen["counts"],
        "cross_code_quarantines": full.filter(
            pl.col("rejection_reasons").list.contains("cross_code_collision")
        )
        .select("origin", "example_id", "code", "slot")
        .to_dicts(),
        "secondary_reviews": history["secondary_reviews"],
        "initial_agreements": history["secondary_reviews"] - history["disagreements"],
        "disagreements": history["disagreements"],
        "adjudications": history["adjudications"],
        "historical_first_round": parent.qualifications[0]["first_round"],
        "assembly_admitted": corpus.height,
        "manifest_sha256": pins["manifest_sha256"],
        "manifest_codes": ledger.manifest.height,
        "manifest_slots": ledger.manifest.height * len(SLOT_FORMAT),
        "deficits": deficits,
        "reopened_slots": [{"code": c, "slot": s} for c, s in sorted(reopened)],
        "fitting_status": "out_of_scope",
        "activity_audit_rejections": {
            code: len(rejected)
            for code, rejected in child.activities.select(
                "code", "rejected_review_ids"
            ).iter_rows()
        },
    }


def _build_assembly(ledger, policy):
    full = ledger.read_full_screen()
    screen, screen_sha = ledger.read_screen_receipt(1, 1, "initial")
    parent = ledger.parent_history
    child = read_review_history(ledger, require_latest=True)
    corpus, coverage, pairs = _reconcile_selection(
        full,
        parent,
        child,
        ledger.manifest,
        tour_scope_exception=policy["design"][TOURS]["scope_exception"],
    )
    pins = policy["parent"]
    summary = _assembly_summary(
        ledger, full, parent, child, corpus, coverage, pairs, screen, pins
    )
    buffer = io.BytesIO()
    corpus.write_parquet(buffer)
    files = {
        "corpus.parquet": buffer.getvalue(),
        "candidates.jsonl": candidate_bytes(corpus),
        "summary.json": _json(summary),
    }
    identity = {
        "prepare_sha256": ledger.prepare_sha256,
        "parent_stop_sha256": pins["stop_sha256"],
        "design_audit_sha256": screen["review_evidence"][f"{AUDIT}/receipt.json"],
        "screen_sha256": screen_sha,
        "full_screen_sha256": screen["full_screen_sha256"],
        "parent_review_sha256": dict(parent.evidence),
        "child_review_sha256": dict(child.evidence),
        "corpus_sha256": _hash(files["corpus.parquet"]),
        "candidate_sha256": _hash(files["candidates.jsonl"]),
        "summary_sha256": _hash(files["summary.json"]),
    }
    assembly = _hash(_json(identity))
    files["comparison-template.json"] = _json(comparison_template(corpus, assembly))
    return assembly, identity, files, corpus, summary


def assemble_requalification(parent_run: Path, run: Path, *, policy: dict) -> Path:
    """Freeze the verified joint selection, fresh cohort gates and isolated handoff."""
    ledger = open_continuation(parent_run, run, policy=policy)
    with ledger._publication_lock():
        assembly, identity, files, _, _ = _build_assembly(ledger, policy)
        key = f"assemblies/{assembly}"
        ledger._publish_node(key, identity, files)
        return run / key


def _verified_node(ledger, key, metadata, files):
    """Compare canonical receipts and all payloads to the independently rebuilt node."""
    expected = {
        "schema_version": 1,
        "stage": key.split("/")[0],
        "prepare_sha256": ledger.prepare_sha256,
        **metadata,
        "files": {name: _hash(raw) for name, raw in files.items()},
    }
    for name, digest in {
        "receipt.json": _hash(_json(expected)),
        **expected["files"],
    }.items():
        path = _owned_path(ledger.root, Path(key) / name)
        _verified(path.parent, path.name, digest)
    return expected


class _FrozenContinuation(_ContinuationLedger):
    """Direct the existing cohort and response rebuilds to a verification-only sink."""

    def _publish_node(self, key, metadata, files):
        return _verified_node(self, key, metadata, files)

    def publish_final(self, key, metadata, files):
        destination = self.root / key
        if destination.resolve() != self.root.resolve() / key:
            raise ValueError("Qualification is outside its expected location")
        if destination.exists():
            return _verified_node(self, key, metadata, files)
        return super()._publish_node(key, metadata, files)


@contextmanager
def _qualification_snapshot(parent_run, run, policy, *, publish):
    """Hold both existing roots stable while verifying lineage and the frozen handoff."""
    _separate_roots(parent_run, run)
    locks = {
        parent_run.resolve(): fcntl.LOCK_SH,
        run.resolve(): fcntl.LOCK_EX if publish else fcntl.LOCK_SH,
    }
    with ExitStack() as stack:
        for root in sorted(locks):
            fd = os.open(root, os.O_RDONLY)
            stack.callback(os.close, fd)
            fcntl.flock(fd, locks[root])
        ledger, packet = _open_inputs(
            parent_run, run, policy, ledger_type=_FrozenContinuation
        )
        if not _cohort_exists(ledger):
            raise ValueError("Missing frozen request cohort")
        raw = _read_locked_audit(run)
        _validate_audit(json.loads(raw), packet)
        _publish_cohort(ledger, packet, raw)
        ledger.verify_progress()
        assembly, identity, files, corpus, summary = _build_assembly(ledger, policy)
        receipt = _verified_node(ledger, f"assemblies/{assembly}", identity, files)
        yield ledger, assembly, receipt, corpus, summary


def _child_receipts(ledger):
    nodes = [
        AUDIT,
        f"requests/{COHORT}",
        *(f"responses/{COHORT}.{code}" for code in TARGETS),
        f"screens/{COHORT}",
        *(f"{stage}/{COHORT}" for stage in REVIEW_STAGE_FILES),
    ]
    return {
        f"{node}/receipt.json": _hash(
            (ledger.root / node / "receipt.json").read_bytes()
        )
        for node in nodes
    }


def _qualification_contents(snapshot, comparison):
    ledger, assembly, receipt, corpus, summary = snapshot
    status, evidence = _comparison(corpus, assembly, comparison)
    decision = "pass" if summary["precomparison_pass"] and status == "clear" else "hold"
    stop = receipt["parent_stop_sha256"]
    binding = {
        "run_id": ledger.config["run_id"],
        "instance_id": ledger.config["instance_id"],
        "parent_pins": ledger.config["continuation"],
        "assembly_inputs": {
            k: v
            for k, v in receipt.items()
            if k not in {"stage", "schema_version", "files"}
        },
        "child_evidence_sha256": _child_receipts(ledger),
        "continuation_sha256": ledger.prepare_sha256,
        "parent_stop_sha256": stop,
        "superseded_parent_stop_sha256": stop if decision == "pass" else None,
        "assembly_sha256": assembly,
        "assembly_receipt_sha256": _hash(_json(receipt)),
        "comparison_sha256": _hash(_json(evidence)),
        "decision": decision,
    }
    deficits = dict.fromkeys(summary["activity_coverage"], 0)
    for row in summary["deficits"]:
        deficits[row["code"]] += row["deficit"]
    report = {
        **summary,
        **binding,
        "comparison_status": status,
        "inventory_status": "partial",
        "per_code_deficits": deficits,
    }
    files = {"report.json": _json(report), "comparison.json": _json(evidence)}
    metadata = {**binding, "report_sha256": _hash(files["report.json"])}
    return f"requalifications/{_hash(_json(metadata))}", metadata, files


def publish_qualification(
    parent_run: Path, run: Path, *, comparison_path: Path | None, policy: dict
) -> Path:
    """Freeze a counts-only comparison, aggregate report and bound decision atomically."""
    comparison = None
    if comparison_path is not None:
        try:
            raw = comparison_path.read_bytes()
        except FileNotFoundError:
            pass
        else:
            comparison = json.loads(raw)
            if comparison is None:
                raise ValueError("Expected a counts-only comparison object")
    with _qualification_snapshot(parent_run, run, policy, publish=True) as snapshot:
        ledger = snapshot[0]
        key, metadata, files = _qualification_contents(snapshot, comparison)
        ledger.publish_final(key, metadata, files)
        return run / key / "receipt.json"


@contextmanager
def verified_opening(
    parent_run: Path,
    run: Path,
    qualification: Path,
    *,
    expected_sha256: str,
    policy: dict,
):
    """Hold a read-only, verified opening snapshot throughout its consumption."""
    collection = run.resolve() / "requalifications"
    path = qualification.resolve()
    if path.parent.parent != collection or path.name != "receipt.json":
        raise ValueError("Qualification does not belong to this continuation")
    with _qualification_snapshot(parent_run, run, policy, publish=False) as snapshot:
        ledger = snapshot[0]
        receipt = json.loads(_verified(path.parent, "receipt.json", expected_sha256))
        comparison_path = _owned_path(
            run, path.parent.relative_to(run.resolve()) / "comparison.json"
        )
        comparison = json.loads(
            _verified(
                comparison_path.parent,
                comparison_path.name,
                receipt["files"]["comparison.json"],
            )
        )
        key, metadata, files = _qualification_contents(snapshot, comparison)
        if path.parent != run.resolve() / key:
            raise ValueError("Qualification differs from the rebuilt decision")
        _verified_node(ledger, key, metadata, files)
        if metadata["decision"] != "pass":
            raise ValueError("Continuation qualification is on hold")
        yield snapshot, json.loads(files["report.json"])


def verify_resume(
    parent_run: Path,
    run: Path,
    qualification: Path,
    *,
    expected_sha256: str,
    policy: dict,
) -> dict:
    """Rebuild the named continuation decision from frozen evidence without publishing."""
    with verified_opening(
        parent_run, run, qualification, expected_sha256=expected_sha256, policy=policy
    ) as (_, report):
        return {
            "continuation_sha256": report["continuation_sha256"],
            "parent_stop_sha256": report["parent_stop_sha256"],
            "next_eligible_wave": 2,
        }
