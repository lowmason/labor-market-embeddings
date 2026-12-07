"""Reopen the two Wave 6 activity decisions in one source-verified child ledger."""

import fcntl
import io
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import get_ident

import polars as pl

from . import scale_wave5, scale_wave6
from .cli import _hash, _json
from .scale_design import _reference_locators, _validate_plan
from .scale_ledger import SLOT_FORMAT, _generator_ids, freeze_requests
from .scale_release import _current_selection
from .scale_requalification import _owned_path
from .scale_resume import _owned_bytes
from .scale_review import _identity, _joined, read_review_history

PARENT_NAME = scale_wave6.RUN_NAME
RUN_NAME = "scale-2022-wave6-requalification"
STAGE = "wave6-cohort"
COHORT = "w006-r1-initial"
AUDIT = f"design-audits/{COHORT}"
ACTIVITY = f"requalification-activities/{COHORT}"
STOP = (6, 3, "repair")
STOP_NAME = "w006-r3-repair"
PLAN_FILE = "specs/plans/11-synthetic-naics-2022-wave-6-requalification.md"
PLAN_SHA = "8f062218bb7b9ab640d4c10e694e3d1bc0bd682963a5c4fcb2d74fe6276ddc8d"
PREFLIGHT_SHA = "236957c7bd4d05061f9c4973a916f2eb4038cafa3e86f77b2992c686db37de7e"
STOP_SHA = "2950df9096d8152b306e7347286aecc056e733152a46476c655998d93964f8a1"
SCREEN_SHA = "5ae99909e9ff6ee92b24875acc5194ff55eb2144d5af15260349cba2ad6d6577"
CHECKPOINT_SHA = "48d17332250ef6942cf784e83f8df3d4730634d27debbe2a0e23991b08b3d499"
RELEASE = "releases/664248e22c90b69ac5ae9e6b8e84a357576711a97dc6e8b4a328356beb3200d2"
CORPUS_SHA = "600e964bdeef283252558062a7b9a7e113ffd1b7f915ed6046251e776c1e37f5"
COLD_SHA = "94e5f932c90a289e1e8cfc32f7e9d83b0e4e8ffb88653c762e494b17774394ea"
REFERENCES_SHA = scale_wave5.REFERENCES_SHA
OPERATOR = Path(scale_wave5.RUN_NAME) / "operator/wave6/round-3"
HOGS, HOMES = "112210", "623990"
TARGETS = (HOGS, HOMES)
REPLACEMENTS = (16, 22, 25)
BOUNDARIES = {
    (HOGS, 23): "424520",
    (HOGS, 24): "112112",
    (HOGS, 25): "311611",
    (HOMES, 23): "624110",
    (HOMES, 24): "624221",
}
REVISION = "scale-wave6-plan11-v1"
_CURRENT = ContextVar("verified_wave6_cohort", default=None)


def approved_slots():
    return [
        {
            "code": HOMES,
            "slot": slot,
            "format": SLOT_FORMAT[slot],
            "activity_id": "B",
            "attempt": 1,
            "contrast_index": 2 if slot == 25 else None,
        }
        for slot in REPLACEMENTS
    ]


def validate_slots(slots):
    if slots != approved_slots():
        raise ValueError("Expected exactly the three approved Wave 6 replacement slots")


def approved_design(references):
    definition, index = scale_wave5._definition, scale_wave5._index
    design = scale_wave5._source_plan(
        {
            "A": (
                "Operate a supervised group residence providing personal care, including foster and halfway homes.",
                [definition(1841), *(index(n) for n in (18473, 18477, 18480, 18483))],
            ),
            "B": (
                "Operate a noncorrectional residential disciplinary camp for youth. Show both staffed overnight residence and the establishment delivering a structured disciplinary program, such as staff-led group instruction. House rules, population and program name alone are insufficient. Avoid unsupported treatment, legal authority, custody mechanics and specific curricula.",
                [definition(1841), index(18472)],
            ),
        },
        [
            (
                "A",
                "624110",
                1845,
                "The operator houses and cares for residents. A placement agency arranges care elsewhere.",
            ),
            (
                "A",
                "624221",
                1854,
                "The group home provides continuing residence and personal care. The alternative provides short-term emergency shelter.",
            ),
            (
                "B",
                "561210",
                1654,
                "The establishment operates a noncorrectional youth residence and delivers its disciplinary program. The alternative operates a correctional institution under contract.",
            ),
        ],
    )
    return {HOMES: _validate_plan(HOMES, design, *_reference_locators(references))}


def _check_decisions(decisions):
    hogs, homes = decisions[HOGS], decisions[HOMES]
    if (
        hogs["decision"] != "approve_single_activity"
        or hogs["approved_fresh_slots"] != []
        or hogs["confirmed_close_slots"] != [23, 24, 25]
        or hogs["old_to_reviewed"] != {f"{HOGS}-a{i}": "A" for i in (1, 2, 3)}
        or homes["decision"] != "approve_two_activity_test"
        or homes["approved_fresh_slots"] != list(REPLACEMENTS)
        or homes["confirmed_close_slots"] != [23, 24]
        or homes["fresh_close_alternative"] != "561210"
        or homes["old_to_reviewed"] != {f"{HOMES}-a{i}": "A" for i in (1, 2)}
    ):
        raise ValueError("Signed source decisions differ from the approved scope")


def _authorization(evidence_dir):
    _owned_bytes(evidence_dir.parent.parent, PLAN_FILE, PLAN_SHA)
    raw = _owned_bytes(evidence_dir, "preflight.json", PREFLIGHT_SHA)
    review = json.loads(raw)
    if (
        review["schema_version"] != 1
        or review["verdict"] != "pass"
        or review["independent_of_design"] is not True
        or review["independent_of_generation"] is not True
        or _identity(review["designer_id"]) != "plan11-design"
        or _identity(review["reviewer_id"]) == _identity(review["designer_id"])
        or review["plan_sha256"] != PLAN_SHA
        or set(review["source_decisions"]) != set(TARGETS)
        or not all(review["source_decisions"].values())
    ):
        raise ValueError("Missing approved independent Plan 11 preflight decisions")
    _check_decisions(review["source_decisions"])
    return review


def _check_selection(actual, frozen, manifest):
    if actual.schema != frozen.schema or not actual.equals(frozen):
        raise ValueError("Current selected rows differ from the held Wave 6 corpus")
    occupied = set(frozen.select("code", "slot").iter_rows())
    opened = set(manifest.filter(pl.col("wave") <= 6)["code"])
    all_slots = {(code, slot) for code in opened for slot in SLOT_FORMAT}
    if (
        frozen.height != len(occupied)
        or frozen.height != 14937
        or len(opened) != 600
        or not occupied <= all_slots
        or len(all_slots - occupied) != 63
        or not {(c, s) for c in TARGETS for s in SLOT_FORMAT} <= occupied
    ):
        raise ValueError(
            "Wave 6 selected slot inventories differ from the held checkpoint"
        )


def _check_audits(raw, merged, locked):
    by_code = {r["code"]: r for r in raw}
    if (
        len(raw) != len(by_code)
        or sorted(raw, key=lambda r: r["code"]) != merged
        or merged != locked
    ):
        raise ValueError("Raw, merged and qualified Wave 6 activity decisions disagree")
    return by_code


def _check_witness(witness, row, label, audit):
    key = witness["code"], witness["slot"]
    rid = witness["review_id"]
    if (
        row is None
        or label is None
        or (row["code"], row["slot"]) != key
        or (label["code"], label["slot"]) != key
        or row["example_id"] != witness["example_id"]
        or label["example_id"] != row["example_id"]
        or row["description"] != label["description"]
        or label["description_sha256"] != witness["description_sha256"]
        or row["activity_id"] != label["activity_id"]
        or row["activity_id"] != witness["original_activity_id"]
        or witness["reviewed_activity_id"] != "A"
        or row["judgment_sha256"] != label["judgment_sha256"]
        or row["judgment_sha256"] != witness["label_receipt_sha256"]
        or row["activity_sha256"] != STOP_SHA
        or row["activity_sha256"] != witness["activity_receipt_sha256"]
        or label["review_id"] != rid
        or label["assigned_code"] != key[0]
        or label["outcome"] != "exact"
        or not label["active"]
        or not label["mechanically_eligible"]
        or audit["independent_of_generation"] is not True
        or rid not in audit["review_ids"]
        or rid in audit["rejected_review_ids"]
        or row["activity_id"] not in audit["confirmed_activity_ids"]
        or (
            key in BOUNDARIES
            and (
                BOUNDARIES[key] != label["alternative_code"]
                or witness["alternative_code"] != BOUNDARIES[key]
                or witness["independent_exact"] is not True
                or label["independent_exact"] is not True
                or rid not in audit["boundary_review_ids"]
            )
        )
    ):
        raise ValueError(f"Dislodged or changed signed incumbent witness at {key}")


def _rows(raw):
    return [json.loads(line) for line in raw.splitlines()]


def _check_incumbents(parent_root, review, corpus, historical, history):
    pins = review["evidence"]

    def activity_bytes(filename):
        path = OPERATOR / filename
        return _owned_bytes(parent_root.parent, path, pins[str(path)])

    raw = [
        r
        for i in range(1, 4)
        for r in _rows(activity_bytes(f"activity/decisions-{i}.jsonl"))
    ]
    terminal = parent_root / "qualifications" / STOP_NAME
    stop = json.loads(_owned_bytes(terminal, "receipt.json", STOP_SHA))
    locked = _rows(
        _owned_bytes(terminal, "activities.jsonl", stop["files"]["activities.jsonl"])
    )
    audits = _check_audits(raw, _rows(activity_bytes("activities.jsonl")), locked)
    selected = {
        (r["code"], r["slot"]): r
        for r in corpus.filter(pl.col("code").is_in(TARGETS)).to_dicts()
    }
    _, labels = _joined(historical, history.judged)
    reviewer = _identity(review["reviewer_id"])
    for settings in historical.filter(pl.col("wave") == 6)[
        "generation_config"
    ].unique():
        if reviewer in _generator_ids(json.loads(settings)):
            raise ValueError("Source reviewer must be independent of Wave 6 generation")
    witnesses = review["witnesses"]
    replacing = {(HOMES, s) for s in REPLACEMENTS}
    if (
        len(witnesses) != 47
        or {(w["code"], w["slot"]) for w in witnesses} != selected.keys() - replacing
    ):
        raise ValueError("Incomplete retained incumbent witness inventory")
    replacements = review["occupied_replacements"]
    if (
        len(replacements) != len(replacing)
        or {(w["code"], w["slot"]) for w in replacements} != replacing
    ):
        raise ValueError(
            "Signed occupied replacement slots differ from the approved schedule"
        )
    for original in replacements:
        key = original["code"], original["slot"]
        if (
            original["proposed_activity_id"] != "B"
            or original["format"] != SLOT_FORMAT[key[1]]
            or selected[key]["example_id"] != original["example_id"]
            or original["description_sha256"]
            != labels[original["example_id"]]["description_sha256"]
        ):
            raise ValueError(f"Signed replacement predecessor differs at {key}")
    for witness in witnesses:
        key = witness["code"], witness["slot"]
        _check_witness(
            witness, selected[key], labels.get(witness["example_id"]), audits[key[0]]
        )


def _check_preflight_files(artifacts, review):
    # The independent review fixes every evidence path and digest.
    for path, digest in review["evidence"].items():
        _owned_bytes(artifacts, path, digest)


@contextmanager
def _verified_parent(root, review):
    _check_preflight_files(root.parent, review)
    with scale_wave6.verified_execution(root) as parent:
        fd = os.open(root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            if set(parent._names("requests")) != set(scale_wave6.TRANCHES):
                raise ValueError("Unexpected Wave 6 request inventory")
            _owned_bytes(root.parent, "scale-2022/references.parquet", REFERENCES_SHA)
            locators = review["source_locators"]
            cited = parent.references.filter(
                pl.col("kind").is_in(["definition", "index"]),
                pl.col("locator").is_in(list(locators)),
            )
            actual = {
                r["locator"]: {
                    "kind": r["kind"],
                    "code": r["code"],
                    "text_sha256": _hash(r["text"].encode()),
                }
                for r in cited.iter_rows(named=True)
            }
            if actual != locators or cited.height != len(locators):
                raise ValueError(
                    "Preflight sources differ from the frozen eligible references"
                )
            cold = json.loads(
                _owned_bytes(root.parent, OPERATOR / "cold-review.json", COLD_SHA)
            )
            checkpoint = _owned_path(root, RELEASE)
            receipt = json.loads(
                _owned_bytes(checkpoint, "receipt.json", CHECKPOINT_SHA)
            )
            if (
                receipt["prepare_sha256"] != parent.prepare_sha256
                or receipt["files"]["corpus.parquet"] != CORPUS_SHA
            ):
                raise ValueError("Held Wave 6 checkpoint lineage changed")
            report = json.loads(
                _owned_bytes(checkpoint, "report.json", receipt["files"]["report.json"])
            )
            assembly = _owned_path(
                root, Path("assemblies") / receipt["assembly_sha256"]
            )
            assembly_receipt = json.loads(
                _owned_bytes(
                    assembly, "receipt.json", receipt["assembly_receipt_sha256"]
                )
            )
            for filename, digest in assembly_receipt["files"].items():
                _owned_bytes(assembly, filename, digest)
            if (
                report["status"] != "partial"
                or _hash(_json(report["comparison"])) != receipt["comparison_sha256"]
                or cold["release_receipt_sha256"] != CHECKPOINT_SHA
                or cold["verification"] != "pass"
                or cold["terminal_qualification_sha256"] != STOP_SHA
                or cold["wave7_request_directories"] != 0
            ):
                raise ValueError("Held Wave 6 release or replay is stale")
            frozen = pl.read_parquet(
                io.BytesIO(_owned_bytes(checkpoint, "corpus.parquet", CORPUS_SHA))
            )
            current, summaries, metadata, _, blockers = _current_selection(parent)
            _check_selection(current, frozen, parent.manifest)
            stop = summaries[-1]
            if (
                blockers
                or stop["decision"] != "stop"
                or set(stop["exhausted_semantic_codes"]) != set(TARGETS)
                or stop["failed_rate_waves"]
                or any(r["status"] != "resolved" for r in stop["recurring_pairs"])
                or metadata["screen_sha256"] != SCREEN_SHA
                or metadata["qualification_sha256"].get(
                    f"qualifications/{STOP_NAME}/receipt.json"
                )
                != STOP_SHA
            ):
                raise ValueError(
                    "Unexpected Wave 6 terminal qualification or pending progress"
                )
            history = read_review_history(parent, require_latest=True)
            historical, _ = parent.read_screen(*STOP, expected_sha256=SCREEN_SHA)
            _check_incumbents(root, review, current, historical, history)
            yield parent, history, historical, current
        finally:
            os.close(fd)


class Wave6Cohort(scale_wave5._ScopedCohort):
    wave = 6
    cohort = COHORT
    targets = (HOMES,)
    audit = AUDIT
    parent_stop = STOP
    plan_name = "Plan 11"
    active_context = _CURRENT
    fresh_origin = "wave6_requalification"

    def validate_review_role(self, stage, role, identities):
        """Exclude the signed design and source reviewers from downstream judgments."""
        signed = _authorization(self.evidence_dir)
        source_actors = {
            _identity(signed[key]) for key in ("designer_id", "reviewer_id")
        }
        if identities & source_actors:
            raise ValueError(
                f"Wave 6 {role} must be independent of design and source review"
            )

    def _verify(self, key, expected=None, *, seen=None):
        verify_request = key == f"requests/{COHORT}" and (
            seen is None or key not in seen
        )
        if verify_request:
            if {p.name for p in _owned_path(self.root, "requests").iterdir()} != {
                COHORT
            }:
                raise ValueError("Wave 6 cohort tranche inventory changed")
            directory = _owned_path(self.root, key)
            if {p.name for p in directory.iterdir()} != {
                "receipt.json",
                "slots.json",
                "design.json",
                f"{HOMES}.jsonl",
            }:
                raise ValueError("Wave 6 cohort request payload inventory changed")
        result = super()._verify(key, expected, seen=seen)
        if verify_request:
            _check_preflight_files(self.artifacts, _authorization(self.evidence_dir))
        return result

    def verify_ready(self):
        self.verify_progress()
        # Check the external proof after all other staged checks, just before rename.
        self._verify(f"requests/{COHORT}")

    def _verified_cohort(self):
        return verified_cohort(self.root)


def _requests(ledger, historical):
    slots = approved_slots()
    frame = freeze_requests(
        ledger.references,
        ledger.design,
        pl.DataFrame(slots),
        run_id=ledger.config["run_id"],
        prompt_revision=REVISION,
        style_guidance=ledger.config["style_guidance"],
    ).sort("slot")
    validate_slots(frame.select(*slots[0]).to_dicts())
    if frame["alternative_code"].to_list() != [None, None, "561210"] or any(
        len(set(frame[key])) != 3 or set(frame[key]).intersection(historical[key])
        for key in ("slot_id", "example_id")
    ):
        raise ValueError("Unexpected Wave 6 cohort boundary or reused request identity")
    return frame.join(
        ledger.manifest.select("code", "sector_code"), on="code", maintain_order="left"
    ).with_columns(
        pl.lit(6).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )


@contextmanager
def _cohort(parent_root, run, evidence_dir, *, prepare):
    if (
        any(
            path.resolve() != path.absolute()
            for path in (run, parent_root, evidence_dir)
        )
        or run.absolute() != parent_root.absolute().parent / RUN_NAME / "cohort"
        or parent_root.name != PARENT_NAME
    ):
        raise ValueError(
            "Expected canonical Wave 6 parent and scoped cohort directories"
        )
    review = _authorization(evidence_dir)
    with _verified_parent(parent_root, review) as (parent, history, historical, corpus):
        design = approved_design(parent.references)
        if _hash(_json(design)) != review["design_sha256"]:
            raise ValueError("Wave 6 cohort design differs from the signed preflight")
        receipt = {
            "schema_version": 1,
            "stage": STAGE,
            "run_dir": str(run.absolute()),
            "parent_dir": str(parent_root.absolute()),
            "evidence_dir": str(evidence_dir.absolute()),
            "plan_sha256": PLAN_SHA,
            "preflight_sha256": PREFLIGHT_SHA,
            "parent_qualification_sha256": STOP_SHA,
            "parent_checkpoint_sha256": CHECKPOINT_SHA,
            "parent_screen_sha256": SCREEN_SHA,
            "parent_corpus_sha256": CORPUS_SHA,
            "references_sha256": REFERENCES_SHA,
            "cold_review_sha256": COLD_SHA,
            "design_sha256": _hash(_json(design)),
            "files": {},
        }
        config = {
            **parent.config,
            "run_id": f"{REVISION}-{PLAN_SHA}",
            "prompt_revision": REVISION,
            "pilot_cohort": {},
        }
        ledger = Wave6Cohort(
            run,
            (config, parent.references, parent.manifest, _hash(_json(receipt))),
            parent,
            history,
            SCREEN_SHA,
            {"generator_ids": []},
        )
        ledger.design = design
        ledger.prior_corpus = corpus
        ledger.witnesses = review["witnesses"]
        ledger.preflight = review
        ledger.artifacts = parent_root.parent
        ledger.evidence_dir = evidence_dir
        ledger.audit_contents = (
            {
                "plan_sha256": PLAN_SHA,
                "design_sha256": receipt["design_sha256"],
                "screen_sha256": SCREEN_SHA,
            },
            {
                "audit.json": _json(
                    {
                        "auditor_id": review["reviewer_id"],
                        "designer_id": review["designer_id"],
                        "approved": True,
                        "preflight_sha256": PREFLIGHT_SHA,
                    }
                )
            },
        )
        frame = _requests(ledger, historical)
        ledger._source_lock_owner = get_ident()
        token = _CURRENT.set(ledger)
        try:
            scale_wave5._freeze_cohort_nodes(
                ledger,
                receipt,
                frame,
                approved_slots()[0],
                prepare=prepare,
                verify_before_publish=ledger.verify_ready,
            )
            ledger.verify_ready()
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _CURRENT.reset(token)


def prepare_cohort(parent_root: Path, run: Path, evidence_dir: Path):
    """Atomically freeze the approved three-request cohort, or verify its cached bytes."""
    with _cohort(parent_root, run, evidence_dir, prepare=True) as ledger:
        return ledger


@contextmanager
def verified_cohort(run: Path):
    """Reconstruct the exact parent, independent preflight, design and requests."""
    binding = json.loads(_owned_path(run, "receipt.json").read_bytes())
    with _cohort(
        run.parent.parent / PARENT_NAME,
        run,
        Path(binding["evidence_dir"]),
        prepare=False,
    ) as ledger:
        yield ledger


def open_cohort(run: Path):
    with verified_cohort(run) as ledger:
        return ledger
