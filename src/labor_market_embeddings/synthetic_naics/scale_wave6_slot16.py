"""Freeze Plan 12's one compact request against the original parent and signed adoptions."""

import fcntl
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import get_ident

import polars as pl

from . import scale_wave5
from . import scale_wave6_requalification as prior
from . import scale_wave6_requalification_release as diagnostic
from .cli import _hash, _json
from .scale_ledger import _generator_ids, freeze_requests, screen_snapshot
from .scale_requalification import _owned_path
from .scale_resume import _owned_bytes
from .scale_review import _identity

RUN_NAME = "scale-2022-wave6-slot16-requalification"
PLAN_FILE = "specs/plans/12-synthetic-naics-2022-wave-6-slot-16-requalification.md"
PLAN_SHA = "36c9b3e1784658f67a578436c43bccb52825bc6175f1e5e357149ffb3cd43a2f"
PREFLIGHT_SHA = "88bd675c30df1a286d9b6b4c13266aedec2d7b1e98eda4711f9e699f6c75c203"
HOLD_SHA = "c250175626b5ae40f29165defc1fd9f1b4e8ece2d0f3b668a471e03189c8fe2b"
ASSEMBLY_SHA = "b54f4f5fdf000a27598ad07716bad153cd5065f79a7632ea46f8c645cd57e454"
CORPUS_SHA = "d72630be1b46621b4d1926e5fba20ee2a72e387ba62ff1c32427ee2543977264"
ADOPTIONS = {
    22: "feb45bed7fdcdce791f27dec32bedcddd52b92e4252217b076d901972d7f6e11",
    25: "5fe3b3994d3e6bea82bbc4f3470b6cf5b782947dcf10784a9d527b23547261a9",
}
COHORT = prior.COHORT
AUDIT = prior.AUDIT
REVISION = "scale-wave6-plan12-v1"
_CURRENT = ContextVar("verified_slot16_cohort", default=None)


def approved_slots():
    return [prior.approved_slots()[0]]


def approved_design(references):
    design = prior.approved_design(references)
    design[prior.HOMES]["activities"]["B"] = (
        "Lead with the establishment operating a staffed residential care facility for youth. "
        "Show supervised overnight residence and daily personal care as its primary work. "
        "Then show its own structured, noncorrectional disciplinary program within that care, "
        "such as regular staff-led group sessions. Keep the description compact. Routine rules "
        "alone, incidental lodging and instruction as the primary activity do not establish this work. "
        "Avoid source wording, unsupported curricula, legal authority, treatment claims and custody mechanics."
    )
    return design


def _bindings():
    return {
        "plan_sha256": PLAN_SHA,
        "parent_checkpoint_sha256": prior.CHECKPOINT_SHA,
        "parent_qualification_sha256": prior.STOP_SHA,
        "plan11_plan_sha256": prior.PLAN_SHA,
        "plan11_preflight_sha256": prior.PREFLIGHT_SHA,
        "hold_replay_sha256": HOLD_SHA,
        "diagnostic_assembly_sha256": ASSEMBLY_SHA,
        "diagnostic_corpus_sha256": CORPUS_SHA,
        "references_sha256": prior.REFERENCES_SHA,
    }


def _authorization(evidence):
    _owned_bytes(evidence.parent.parent, PLAN_FILE, PLAN_SHA)
    signed = json.loads(_owned_bytes(evidence, "preflight.json", PREFLIGHT_SHA))
    expected = {
        **_bindings(),
        "schema_version": 1,
        "verdict": "pass",
        "slots": approved_slots(),
        "designer_id": "plan12-design-controller",
    }
    if (
        any(signed.get(key) != value for key, value in expected.items())
        or signed.get("independent_of_design") is not True
        or signed.get("independent_of_generation") is not True
        or _identity(signed.get("reviewer_id")) == _identity(signed["designer_id"])
    ):
        raise ValueError(
            "Signed scope, parent or independent adoption differs from Plan 12"
        )
    return signed


def _check_adoption(signed, selected, label, primary, secondary, activity, alternative):
    slot = selected["slot"]
    digest = _hash(selected["description"].encode())
    if (
        signed != selected
        or ADOPTIONS.get(slot) != selected["example_id"]
        or selected["code"] != prior.HOMES
        or selected["activity_id"] != "B"
        or selected["format"] != prior.SLOT_FORMAT[slot]
        or label.get("example_id") != selected["example_id"]
        or label.get("outcome") != "exact"
        or label.get("assigned_code") != prior.HOMES
        or label.get("description_sha256") != digest
        or label.get("needs_second_review") is not True
        or label.get("independent_exact") is not True
        or any(
            not judgment
            or judgment.get("review_id") != label.get(field)
            or judgment.get("review_pass") != stage
            or judgment.get("assigned_code") != prior.HOMES
            or judgment.get("description_sha256") != digest
            for judgment, field, stage in (
                (primary, "review_id", "primary"),
                (secondary, "second_review_id", "secondary"),
            )
        )
        or _identity(primary.get("reviewer_id"))
        == _identity(secondary.get("reviewer_id"))
        or activity.get("confirmed") is not True
        or activity.get("activity_id") != "B"
        or activity.get("example_id") != selected["example_id"]
        or activity.get("description_sha256") != digest
        or activity.get("review_id") != label["review_id"]
        or alternative != ("561210" if slot == 25 else None)
        or activity.get("boundary_confirmed") is not (slot == 25)
    ):
        raise ValueError("Cannot adopt a changed or unverified Plan 11 witness")


def _locked_judgments(ledger, stage, evidence):
    key = f"locked-{stage}/{COHORT}"
    receipt_path = f"{key}/receipt.json"
    receipt = json.loads(
        _owned_bytes(ledger.root, receipt_path, evidence[receipt_path])
    )
    raw = _owned_bytes(
        ledger.root, f"{key}/judgments.jsonl", receipt["files"]["judgments.jsonl"]
    )
    return {row["review_id"]: row for row in prior._rows(raw)}


def _check_generation_independence(reviewer, screen):
    for settings in screen.filter(pl.col("wave") == 6)["generation_config"].unique():
        if _identity(reviewer) in _generator_ids(json.loads(settings)):
            raise ValueError(
                "Witness adoption must be independent of Wave 6 generation"
            )


def _verified_diagnostic(ledger, review):
    operator = _owned_path(ledger.root.parent, "operator")
    cold = json.loads(_owned_bytes(operator, "hold-replay.json", HOLD_SHA))
    full, fresh, judged, evidence = diagnostic._evidence(ledger)
    _check_generation_independence(review["reviewer_id"], full)
    decisions, digest, _ = diagnostic._read_activity(
        ledger, diagnostic._packet(ledger, fresh, judged, evidence)
    )
    corpus, report, history = diagnostic._selection(
        ledger, full, fresh, judged, decisions, digest
    )
    proposal = diagnostic._proposal_payloads(ledger, corpus, report)
    if (
        cold["decision"] != "HOLD"
        or cold["qualification_pass"] is not False
        or report["decision"] != "hold"
        or _hash(proposal["identity.json"]) != ASSEMBLY_SHA
        or _hash(proposal["corpus.parquet"]) != CORPUS_SHA
        or {key: _hash(value) for key, value in proposal.items()}
        != cold["proposal_files"]
    ):
        raise ValueError(
            "Plan 11 held diagnostic cannot authorize a promoted checkpoint"
        )
    for filename, expected in cold["proposal_files"].items():
        _owned_bytes(operator, Path("held-proposal") / filename, expected)
    if (
        review["source_decisions"] != ledger.preflight["source_decisions"]
        or review["witnesses"] != ledger.witnesses
        or _identity(review["reviewer_id"]) in diagnostic._actors(ledger)
    ):
        raise ValueError(
            "Signed incumbent mappings or independent witness adoption changed"
        )
    if len(review["adopted_rows"]) != len(ADOPTIONS):
        raise ValueError("Expected exactly two signed adopted rows")
    primary = _locked_judgments(ledger, "primary", evidence)
    secondary = _locked_judgments(ledger, "secondary", evidence)
    for signed, (slot, eid) in zip(
        review["adopted_rows"], ADOPTIONS.items(), strict=True
    ):
        selected = corpus.filter(
            pl.col("code") == prior.HOMES, pl.col("slot") == slot
        ).row(0, named=True)
        label = judged.filter(pl.col("example_id") == eid).row(0, named=True)
        alternative = fresh.filter(pl.col("example_id") == eid)[
            "alternative_code"
        ].item()
        _check_adoption(
            signed,
            selected,
            label,
            primary.get(label["review_id"], {}),
            secondary.get(label["second_review_id"], {}),
            decisions[eid],
            alternative,
        )
    ledger.diagnostic_decisions = decisions
    return full, corpus, history


@contextmanager
def _verified_sources(parent_root, review):
    # The Plan 11 context also holds verified_execution on the original Wave 6 parent.
    path = parent_root.parent / prior.RUN_NAME / "cohort"
    with prior.verified_cohort(path) as ledger:
        if ledger.parent.root != parent_root:
            raise ValueError("Original Wave 6 parent path changed")
        fd = os.open(path, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            screen, corpus, history = _verified_diagnostic(ledger, review)
            ledger.qualification_source_actors = {
                _identity(ledger.preflight[k]) for k in ("designer_id", "reviewer_id")
            }
            for settings in screen.filter(pl.col("wave") == 6)[
                "generation_config"
            ].unique():
                ledger.qualification_source_actors.update(
                    _generator_ids(json.loads(settings))
                )
            ledger.diagnostic_corpus = corpus
            ledger.diagnostic_history = history
            yield ledger, screen
        finally:
            os.close(fd)


def _unique_history(original, additions):
    history = pl.concat([original, additions], how="diagonal_relaxed")
    duplicate_rows = history.filter(pl.col("example_id").is_duplicated())
    seen = {}
    for row in duplicate_rows.iter_rows(named=True):
        if seen.setdefault(row["example_id"], row) != row:
            raise ValueError("Conflicting historical records for one attempt ID")
    return history.unique("example_id", keep="first", maintain_order=True)


class Slot16Cohort(scale_wave5._ScopedCohort):
    wave = 6
    cohort = COHORT
    targets = (prior.HOMES,)
    audit = AUDIT
    parent_stop = prior.STOP
    plan_name = "Plan 12"
    active_context = _CURRENT
    fresh_origin = "wave6_slot16"

    def _verified_cohort(self):
        return verified_cohort(self.root)

    def validate_review_role(self, stage, role, identities):
        if identities & self.source_actors:
            raise ValueError(
                f"{role} must be independent of design and witness adoption"
            )

    def screen(self, *args, **kwargs):
        from .scale_wave6_slot16_operator import hold_on_history_conflict

        with hold_on_history_conflict(self.root):
            return super().screen(*args, **kwargs)

    def _screen_histories(self, historical, fresh, references, *, confirmed_ids):
        additions = self.plan11_screen.filter(
            pl.col("origin") == self.plan11.fresh_origin
        )
        historical = _unique_history(historical, additions)
        if set(additions["example_id"]) != set(self.plan11.diagnostic_decisions):
            raise ValueError("Plan 11 screen differs from its verified decisions")
        corpus_ids = set(self.plan11.diagnostic_corpus["example_id"])
        full = pl.concat(
            [historical, fresh.with_columns(pl.lit(self.fresh_origin).alias("origin"))],
            how="diagonal_relaxed",
        )
        screened = screen_snapshot(
            full,
            references,
            confirmed_ids=confirmed_ids | set(ADOPTIONS.values()),
            incumbent_ids=set(historical["example_id"]),
        )
        allowed = corpus_ids | set(fresh["example_id"])
        return screened.with_columns(
            (pl.col("active") & pl.col("example_id").is_in(sorted(allowed))).alias(
                "active"
            )
        ).select(sorted(screened.columns))

    def verify_ready(self):
        self.verify_progress()
        self._verify(f"requests/{COHORT}")

    def _verify(self, key, expected=None, *, seen=None):
        verify_request = key == f"requests/{COHORT}" and (
            seen is None or key not in seen
        )
        result = super()._verify(key, expected, seen=seen)
        if verify_request:
            self._verify_source_files()
        return result

    def _verify_source_files(self):
        diagnostic._check_inventory(self.root)
        signed = _authorization(self.evidence_dir)
        for path, digest in signed["evidence"].items():
            source = (
                self.evidence_dir.parent.parent
                if Path(path).parts[0] in {".sdd", "specs"}
                else self.artifacts
            )
            _owned_bytes(source, path, digest)


def _requests(ledger, historical):
    slots = approved_slots()
    frame = freeze_requests(
        ledger.references,
        ledger.design,
        pl.DataFrame(slots),
        run_id=ledger.config["run_id"],
        prompt_revision=REVISION,
        style_guidance=ledger.config["style_guidance"],
    )
    if (
        frame.select(*slots[0]).to_dicts() != slots
        or frame["alternative_code"].item() is not None
        or any(
            frame[key].item() in historical[key] for key in ("slot_id", "example_id")
        )
    ):
        raise ValueError("Unexpected slot, boundary or reused request identifier")
    return frame.join(
        ledger.manifest.select("code", "sector_code"), on="code"
    ).with_columns(
        pl.lit(6).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )


@contextmanager
def _cohort(parent_root, run, evidence, *, prepare):
    if (
        any(path.resolve() != path.absolute() for path in (run, parent_root, evidence))
        or run != parent_root.parent / RUN_NAME / "cohort"
        or parent_root.name != prior.PARENT_NAME
    ):
        raise ValueError("Expected canonical Plan 12 cohort and original parent paths")
    review = _authorization(evidence)
    with _verified_sources(parent_root, review) as (old, historical):
        parent = old.parent
        design = approved_design(parent.references)
        if _hash(_json(design)) != review["design_sha256"]:
            raise ValueError("Compact design differs from signed adoption")
        receipt = {
            **_bindings(),
            "stage": "wave6-slot16-cohort",
            "schema_version": 1,
            "preflight_sha256": PREFLIGHT_SHA,
            "design_sha256": review["design_sha256"],
            "run_dir": str(run),
            "parent_dir": str(parent_root),
            "evidence_dir": str(evidence),
            "files": {},
        }
        config = {
            **parent.config,
            "run_id": f"{REVISION}-{PLAN_SHA}",
            "prompt_revision": REVISION,
            "pilot_cohort": {},
        }
        ledger = Slot16Cohort(
            run,
            (config, parent.references, parent.manifest, _hash(_json(receipt))),
            parent,
            old.parent_history,
            prior.SCREEN_SHA,
            {"generator_ids": []},
        )
        ledger.prior_corpus = old.prior_corpus
        ledger.plan11 = old
        ledger.plan11_screen = historical
        ledger.preflight = review
        ledger.witnesses = review["witnesses"]
        ledger.source_actors = {
            _identity(review[key]) for key in ("designer_id", "reviewer_id")
        }
        ledger.source_actors.update(old.qualification_source_actors)
        ledger.artifacts = parent_root.parent
        ledger.evidence_dir = evidence
        ledger.design = design
        ledger.audit_contents = (
            {
                "plan_sha256": PLAN_SHA,
                "design_sha256": review["design_sha256"],
                "screen_sha256": prior.SCREEN_SHA,
            },
            {
                "audit.json": _json(
                    {
                        "approved": True,
                        "auditor_id": review["reviewer_id"],
                        "designer_id": review["designer_id"],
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
            _CURRENT.reset(token)
            ledger._source_lock_owner = None


def prepare_cohort(parent_root: Path, run: Path, evidence_dir: Path):
    with _cohort(parent_root, run, evidence_dir, prepare=True) as ledger:
        return ledger


@contextmanager
def verified_cohort(run: Path):
    from .scale_wave6_slot16_operator import hold_on_history_conflict

    binding = json.loads(_owned_path(run, "receipt.json").read_bytes())
    with (
        hold_on_history_conflict(run),
        _cohort(
            run.parent.parent / prior.PARENT_NAME,
            run,
            Path(binding["evidence_dir"]),
            prepare=False,
        ) as ledger,
    ):
        yield ledger
