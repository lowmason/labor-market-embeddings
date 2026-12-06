"""Bind the two-code continuation to the stopped third wave and its independent audit."""

import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_design import validate_design
from .scale_ledger import SLOT_FORMAT, _dump, freeze_requests, screen_snapshot
from .scale_requalification import (
    _ContinuationLedger,
    _owned_path,
    _release_lineage,
    _verified_node,
)
from .scale_resume import _check_output_paths, open_resumed
from .scale_review import _identity, read_review_history

TARGETS = ("481212", "561320")
COHORT = "w003-r1-initial"
WAVE4_DESIGN_SHA256 = "6a86bc495dd789336888127b41523089d669351a98a90e900efc69c5eeffe02d"
COHORT_DIRECTORY = Path("scale-2022-wave3-requalification/cohort")
AUDIT = f"design-audits/{COHORT}"
STOP = "w003-r3-repair"
PINS = {
    "prepare_sha256": "a40c576bc8cf0ee937659e834534abbcf35801478315be083f7de3169a8adb93",
    "manifest_sha256": "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195",
    "stop_sha256": "9d462534f382283e5c31614b753bbe180fc5bc3c0dda703b47dd535d98a7ebb5",
    "release_id": "ac8bde1c1b1f9990ffa59040b71aab3e0fd9525ca212e4e44a8dbbc72bb03483",
    "snapshot_sha256": "23fbfc827a71a0da0c71a19add2f9c4fa500b547a5219edec98f5a8640d086cb",
    "report_sha256": "43e9637fc309e63eb9d99af3f70c9f1368221075fe8d1d0d1b16f35f057d5a9c",
    "corpus_sha256": "9a4fc3509e5f5804e63f82b17fa19faff8df3eff5eb985d76c38103282e0131c",
    "assembly_sha256": "3d4c11f2d505030bae4dfbc5a38c23dd3b2b503d348843f3d4f9c09eb220b3ff",
    "assembly_receipt_sha256": "63269210343722ef36cf080244d9c4f687a7f3d12a424ab1d079b06ff7bb67da",
    "comparison_sha256": "d90770539c857d1eb29975061a8036b108dd40c75736c8e5c309b1c455deaceb",
}
REFERENCES_SHA256 = "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125"
HISTORICAL_SHA256 = "69fad293a3137c9a79c280857e00fbc9714913087dd5f11315d9539e9af8d112"
PREFLIGHT_PINS = {
    "design.json": "0cb7f314a0885a159fad58523241690c44925c92eb8d3c99e90931ec663d3603",
    "scale-design.json": "2a9f34a80efd473c19e1e36adf6a7a4a81f031d51f95e2d90d25f449b3d51f03",
    "design-audit.json": "fb2b4d09c16b8f776ae1e8a4aaa3ab9d31935c3651a6da09ec267b8722f6a14d",
    "parent-binding.json": "13f8d5c1fae83414dc93da950886ad03ee9944c9802034b6e41e01e8125d2d03",
    "source-fingerprints.json": "1d2f983bf5cb1df82c10950e148aa8b0ea1ea3a8e06892707d9560ddf1d4b5a7",
}


def cohort_slots(plans):
    """Read the independently approved slot assignments, keeping family and format totals."""
    if set(plans) != set(TARGETS):
        raise ValueError("Expected the two wave 3 target codes")
    result = []
    for code in TARGETS:
        plan = plans[code]
        families = set(plan["activities"])
        expected = [12, 13] if len(families) == 2 else [8, 8, 9]
        if len(families) not in ({2} if code == TARGETS[0] else {2, 3}):
            raise ValueError("Unsupported family count")
        slots = plan["slots"]
        if [s["slot"] for s in slots] != list(SLOT_FORMAT):
            raise ValueError("Expected each of the 25 slots in order")
        totals = Counter(s["activity_id"] for s in slots)
        if set(totals) != families or sorted(totals.values()) != expected:
            raise ValueError("Unsupported audited family allocation")
        matrix = {
            fmt: dict(Counter(s["activity_id"] for s in slots if s["format"] == fmt))
            for fmt in set(SLOT_FORMAT.values())
        }
        if "allocation" in plan and matrix != plan["allocation"]:
            raise ValueError(
                "Slots differ from the approved format and family allocation"
            )
        for row in slots:
            slot, fmt, family = row["slot"], row["format"], row["activity_id"]
            if SLOT_FORMAT[slot] != fmt:
                raise ValueError("Slot format differs from the frozen quota")
            if fmt == "close_code":
                contrast = plan["contrasts"][slot - 23]
                if (family, row.get("alternative_code")) != (
                    contrast["activity_id"],
                    contrast["alternative_code"],
                ):
                    raise ValueError("Close slot differs from the audited contrast")
            result.append(
                {
                    "code": code,
                    "slot": slot,
                    "format": fmt,
                    "activity_id": family,
                    "attempt": 1,
                }
            )
    return result


def _verified_parent(root):
    _verified(root, "receipt.json", PINS["prepare_sha256"])
    parent = open_resumed(root)
    _verified(
        Path(parent.binding["parent_dir"]), "manifest.parquet", PINS["manifest_sha256"]
    )
    _verified(
        Path(parent.binding["parent_dir"]), "references.parquet", REFERENCES_SHA256
    )
    assembly = _release_lineage(parent, PINS)
    latest, seen = parent._history()
    if not latest or latest[1] != STOP or latest[3] != assembly["screen_sha256"]:
        raise ValueError("Current screen differs from the stopped assembly")
    names = set(parent._names("screens"))
    batches = {
        batch for name in names for batch in seen[f"requests/{name}"][0]["batches"]
    }
    if (
        set(parent._names("requests")) != names
        or set(parent._names("responses")) != batches
    ):
        raise ValueError("Parent advanced beyond the wave 3 stop")
    history = read_review_history(parent, require_latest=True)
    last = history.qualifications[-1]
    if (
        assembly["qualification_sha256"] != dict(history.evidence)
        or history.evidence[-1]
        != (f"qualifications/{STOP}/receipt.json", PINS["stop_sha256"])
        or last["decision"] != "stop"
        or set(last["exhausted_semantic_codes"]) != set(TARGETS)
        or last["failed_rate_waves"]
        or set(last["wave_rates"]) != {"1", "2", "3"}
    ):
        raise ValueError("Wrong wave 3 stop or historical qualification chain")
    return parent, history, latest[3]


class Wave3Cohort(_ContinuationLedger):
    wave = 3
    cohort = COHORT
    targets = TARGETS
    audit = AUDIT
    parent_stop = (3, 3, "repair")

    def _screen_histories(self, historical, fresh, references, *, confirmed_ids):
        history_ids = set(historical["example_id"])
        # All old texts take part in screening, including rows previously superseded.
        retired = set(
            historical.filter(~pl.col("active") | pl.col("code").is_in(TARGETS))[
                "example_id"
            ]
        )
        fresh = fresh.with_columns(pl.lit("wave3_fresh").alias("origin"))
        combined = pl.concat([historical, fresh], how="diagonal_relaxed")
        full = screen_snapshot(
            combined, references, confirmed_ids=confirmed_ids, incumbent_ids=history_ids
        )
        return full.with_columns(
            (pl.col("active") & ~pl.col("example_id").is_in(retired)).alias("active")
        ).select(sorted(full.columns))

    @contextmanager
    def _publication_lock(self):
        with super()._publication_lock():
            _check_output_paths(self.root)
            yield


def _read_preflight(run, pins=None):
    preflight = run.parent / "operator/preflight"
    files = {}
    if pins is not None and pins != PREFLIGHT_PINS:
        raise ValueError("Child preflight differs from the approved stop and design")
    for name, digest in PREFLIGHT_PINS.items():
        file = _owned_path(preflight, name)
        files[name] = _verified(file.parent, name, digest)
    return files


def _audited_inputs(parent, inputs):
    envelope = json.loads(inputs["design.json"])
    design = json.loads(inputs["scale-design.json"])
    audit = json.loads(inputs["design-audit.json"])
    verified_design = validate_design(
        parent.manifest.filter(pl.col("code").is_in(TARGETS)),
        parent.references,
        envelope["codes"],
        wave=3,
    )
    if design != verified_design or envelope["reference_sha256"] != REFERENCES_SHA256:
        raise ValueError(
            "Design differs from the eligible reference and approved slot envelope"
        )
    if (
        audit["design_sha256"] != _hash(inputs["scale-design.json"])
        or audit["envelope_sha256"] != _hash(inputs["design.json"])
        or audit["references_sha256"] != REFERENCES_SHA256
        or _identity(audit["auditor_id"]) == _identity(envelope["designer_id"])
        or set(audit["decisions"]) != set(TARGETS)
    ):
        raise ValueError("Independent design audit does not bind the redesign")
    for code, plan in design.items():
        decision = audit["decisions"][code]
        if (
            decision["approved"] is not True
            or set(decision["activities"]) != set(plan["activities"])
            or decision.get("scope_exception") is not None
            or plan.get("scope_exception") is not None
            or decision.get("approved_allocation")
            != envelope["codes"][code].get("allocation")
            or decision["contrast_facts"]
            != [c["distinguishing_fact"] for c in plan["contrasts"]]
            or not decision["rationale"].strip()
        ):
            raise ValueError("Incomplete or held design audit")
    revision = envelope["prompt_revision"]
    if not revision or revision == parent.config["prompt_revision"]:
        raise ValueError("A fresh prompt revision is required")
    return design, cohort_slots(envelope["codes"]), revision


def _new_ledger(run, binding, parent_data, inputs):
    parent, history, screen_digest = parent_data
    design, slots, revision = _audited_inputs(parent, inputs)
    config = {
        **parent.config,
        "run_id": "synthetic-naics-2022-wave3-requalification",
        "prompt_revision": revision,
        "pilot_cohort": {},
    }
    prepared = config, parent.references, parent.manifest, _hash(_json(binding))
    ledger = Wave3Cohort(
        run, prepared, parent, history, screen_digest, {"generator_ids": []}
    )
    ledger.design, ledger.slots = design, slots
    ledger.policy = {**binding, "parent": PINS, "design": design}
    return ledger


def _cohort_contents(ledger, audit_sha):
    frame = freeze_requests(
        ledger.references,
        ledger.design,
        pl.DataFrame(ledger.slots),
        run_id=ledger.config["run_id"],
        prompt_revision=ledger.config["prompt_revision"],
        style_guidance=ledger.config["style_guidance"],
    )
    sectors = ledger.manifest.select("code", "sector_code")
    frame = frame.join(sectors, on="code", maintain_order="left").with_columns(
        pl.lit(3).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )
    files = {"design.json": _json(ledger.design), "slots.json": _json(ledger.slots)}
    for code in TARGETS:
        files[f"{code}.jsonl"] = _dump(frame.filter(pl.col("code") == code))
    return {
        "wave": 3,
        "round": 1,
        "tranche": "initial",
        "parents": {},
        "attempted": 50,
        "batches": {f"{COHORT}.{code}": code for code in TARGETS},
        "review_evidence": {f"{AUDIT}/receipt.json": audit_sha},
    }, files


def _cohort_nodes(ledger, inputs, *, verify):
    def node(key, metadata, files):
        if verify:
            return _verified_node(ledger, key, metadata, files)
        return ledger._publish_node(key, metadata, files)

    audit = node(
        AUDIT,
        {
            "references_sha256": REFERENCES_SHA256,
            "design_sha256": _hash(inputs["scale-design.json"]),
        },
        {"audit.json": inputs["design-audit.json"]},
    )
    return node(f"requests/{COHORT}", *_cohort_contents(ledger, _hash(_json(audit))))


def _require_cohort_root(parent_root, run):
    expected = parent_root.resolve().parent / COHORT_DIRECTORY
    if (
        run.resolve() != expected
        or run.name != COHORT_DIRECTORY.name
        or run.is_symlink()
        or run.parent.is_symlink()
    ):
        raise ValueError(
            "Wave 3 requalification requires its canonical cohort directory"
        )


def prepare_cohort(parent_root: Path, run: Path):
    """Create the immutable child root and export precisely one audited two-code cohort."""
    _require_cohort_root(parent_root, run)
    if run.exists():
        binding = json.loads(_owned_path(run, "receipt.json").read_bytes())
        if binding.get("parent_dir") != str(parent_root.resolve()):
            raise ValueError("Wave 3 cohort belongs to a different stopped parent")
        return open_cohort(run)
    parent_data = _verified_parent(parent_root)
    inputs = _read_preflight(run)
    binding = {
        "schema_version": 1,
        "stage": "wave3-cohort",
        "parent_dir": str(parent_root.resolve()),
        "run_dir": str(run.resolve()),
        "parent_stop_sha256": PINS["stop_sha256"],
        "preflight_sha256": {k: _hash(v) for k, v in inputs.items()},
        "files": {},
    }
    ledger = _new_ledger(run, binding, parent_data, inputs)
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / "cohort"
        stage.mkdir()
        ledger.root = stage
        (stage / "receipt.json").write_bytes(_json(binding))
        _cohort_nodes(ledger, inputs, verify=False)
        _publish(stage, run)
    ledger.root = run
    return ledger


def open_cohort(run: Path):
    _check_output_paths(run)
    binding = json.loads((run / "receipt.json").read_bytes())
    if (
        binding.get("run_dir") != str(run.resolve())
        or binding.get("stage") != "wave3-cohort"
        or binding.get("parent_stop_sha256") != PINS["stop_sha256"]
        or binding.get("files") != {}
    ):
        raise ValueError("Invalid or swapped wave 3 cohort binding")
    parent_root = Path(binding["parent_dir"])
    _require_cohort_root(parent_root, run)
    inputs = _read_preflight(run, binding["preflight_sha256"])
    ledger = _new_ledger(run, binding, _verified_parent(parent_root), inputs)
    _cohort_nodes(ledger, inputs, verify=True)
    if ledger._names("requests") != [COHORT]:
        raise ValueError("Unexpected request outside fixed wave 3 cohort")
    ledger.verify_progress()
    return ledger


def verify_fingerprints(ledger):
    """Recheck the approved source and historical artifact inventories before promotion."""
    from hashlib import file_digest

    inputs = _read_preflight(ledger.root, ledger.policy["preflight_sha256"])
    pins = json.loads(inputs["source-fingerprints.json"])

    def verify_file(path, digest):
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Original source fingerprint differs")

    if len(pins["roots"]) != 4 or len(pins["sources"]) != 4:
        raise ValueError("Incomplete source fingerprints")
    for name, digest in pins["sources"].items():
        verify_file(Path(name), digest)
    for directory, files in pins["roots"].items():
        root = Path(directory)
        names = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
        if names != set(files):
            raise ValueError("Historical source inventory changed")
        for name, digest in files.items():
            verify_file(_owned_path(root, name), digest)
