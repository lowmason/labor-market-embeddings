"""Requalify the two credit-bureau activities from the frozen wave 4 checkpoint."""

import fcntl
import json
import os
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .scale_design import validate_design
from .scale_ledger import SLOT_FORMAT, _dump, freeze_requests, screen_snapshot
from .scale_requalification import _ContinuationLedger, _owned_path, _verified_node
from .scale_resume import _check_output_paths, verified_wave3_dispatch
from .scale_review import _identity, read_review_history
from .scale_wave3_selection import _prepare_selection, _score_selection

TARGET = "561450"
COHORT = "w004-r1-initial"
AUDIT = f"design-audits/{COHORT}"
_VERIFIED_COHORT = ContextVar("verified_wave4_cohort", default=None)
COHORT_PATH = Path("scale-2022-wave4-requalification/cohort")
REPORTING, RATING = "credit_history_reporting", "credit_rating_services"
ALTERNATIVES = ("561611", "561440", "522390")
ALLOCATION = {
    fmt: {REPORTING: reporting, RATING: rating}
    for fmt, reporting, rating in (
        ("short_phrase", 4, 4),
        ("compact_description", 5, 4),
        ("owner_style", 2, 3),
        ("close_code", 2, 1),
    )
}
PREFLIGHT_PINS = {
    "design.json": "75575923f498004329b5ce49c43b699679a4e41848e44dc1f5319c695bf027c9",
    "scale-design.json": "ad6ceb538ce32e913804f230b5181aa82555881f6e4945f3135c4334a362e239",
    "design-audit.json": "f2c4aa23dade2c459a09c8781fd9f1e08af8b0ad470c87bc4e2e5765a317394c",
    "source-fingerprints.json": "a822859012a55d53174f9a84f573dd2a1b8fae559e3f5cdd55585f10c2d275fe",
    "parent-binding.json": "5bd140eb75e5079db6248a84e21d475a00686f13fc6cf3e63b01736f88f50e86",
}


def _check_inventory(root, fingerprint):
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Unexpected link in the frozen wave 4 parent")
        if path.is_file():
            with path.open("rb") as stream:
                files[str(path.relative_to(root))] = file_digest(
                    stream, "sha256"
                ).hexdigest()
    if {"file_count": len(files), "sha256": _hash(_json(files))} != fingerprint["tree"]:
        raise ValueError("Frozen wave 4 parent inventory changed")


@contextmanager
def _verified_parent(root, binding, fingerprint):
    dispatch = root / "dispatch"
    with verified_wave3_dispatch(dispatch) as parent:
        fd = os.open(dispatch, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            _check_inventory(root, fingerprint)
            if parent.prepare_sha256 != binding["dispatch_prepare_sha256"]:
                raise ValueError("Wrong held wave 4 dispatch")
            checkpoint = (
                root / "operator/wave-4/cumulative" / binding["checkpoint_sha256"]
            )
            receipt = json.loads(
                _verified(checkpoint, "receipt.json", binding["checkpoint_sha256"])
            )
            if (
                receipt["decision"] != "hold"
                or receipt["screen_sha256"] != binding["screen_sha256"]
                or receipt["prepare_sha256"] != parent.prepare_sha256
            ):
                raise ValueError("Wrong held wave 4 checkpoint")
            history = read_review_history(parent, require_latest=True)
            stop = history.qualifications[-1]
            if (
                history.evidence[-1]
                != (
                    "qualifications/w004-r3-repair/receipt.json",
                    binding["stop_sha256"],
                )
                or stop["decision"] != "stop"
                or stop["exhausted_semantic_codes"] != [TARGET]
                or stop["failed_rate_waves"]
                or set(stop["wave_rates"]) != {"1", "2", "3", "4"}
            ):
                raise ValueError("Incorrect stopped wave 4 qualification chain")
            prior = pl.read_parquet(
                _verified(
                    checkpoint,
                    "corpus.parquet",
                    binding["checkpoint_files"]["corpus.parquet"],
                )
            )
            yield parent, history, prior
        finally:
            os.close(fd)


class Wave4Cohort(_ContinuationLedger):
    wave = 4
    cohort = COHORT
    targets = (TARGET,)
    audit = AUDIT
    parent_stop = (4, 3, "repair")

    @contextmanager
    def _current_cohort(self):
        current = _VERIFIED_COHORT.get()
        if (
            current is not None
            and current._source_lock_owner == get_ident()
            and current.root == self.root
            and current.prepare_sha256 == self.prepare_sha256
        ):
            yield current
            return
        with verified_cohort(self.root) as current:
            if current.prepare_sha256 != self.prepare_sha256:
                raise ValueError("Wave 4 cohort binding differs from the opened ledger")
            yield current

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=False
    ):
        with self._current_cohort() as current:
            if (wave, round_no, tranche) != (4, 1, "initial"):
                raise ValueError("Only the fixed wave 4 cohort may be exported")
            if design != current.design:
                raise ValueError("The requested design differs from the audited design")
            return current._verify(f"requests/{COHORT}")[0]

    def read_batch(self, batch_id):
        with self._current_cohort() as current:
            return super(Wave4Cohort, current).read_batch(batch_id)

    def ingest(self, batch_id, raw, model_version, settings):
        with self._current_cohort() as current:
            return super(Wave4Cohort, current).ingest(
                batch_id, raw, model_version, settings
            )

    def _verify(self, key, expected=None, *, seen=None):
        if key.startswith("requests/"):
            if key != f"requests/{COHORT}" or expected not in (
                None,
                self.request_digest,
            ):
                raise ValueError("Request differs from the fixed wave 4 cohort")
            expected = self.request_digest
            _verified_node(self, AUDIT, *self.audit_contents)
        return super()._verify(key, expected, seen=seen)

    def _screen_histories(self, historical, fresh, references, *, confirmed_ids):
        incumbent = set(historical["example_id"])
        allowed = set(
            self.prior_corpus.filter(pl.col("code") != TARGET)["example_id"]
        ) | set(fresh["example_id"])
        combined = pl.concat(
            [historical, fresh.with_columns(pl.lit("wave4_fresh").alias("origin"))],
            how="diagonal_relaxed",
        )
        full = screen_snapshot(
            combined, references, confirmed_ids=confirmed_ids, incumbent_ids=incumbent
        )
        return full.with_columns(
            (pl.col("active") & pl.col("example_id").is_in(allowed)).alias("active")
        ).select(sorted(full.columns))

    @contextmanager
    def _publication_lock(self):
        with self._current_cohort(), super()._publication_lock():
            _check_output_paths(self.root)
            yield


def _approved_request(ledger, envelope, audit, design, binding):
    codebook = ledger.manifest.filter(pl.col("code") == TARGET)
    normalized = validate_design(codebook, ledger.references, envelope["codes"], wave=4)
    plan = envelope["codes"][TARGET]
    approved = audit["decisions"].get(TARGET, {})
    if (
        normalized != design
        or envelope["normalized_design_sha256"] != PREFLIGHT_PINS["scale-design.json"]
        or audit["design_sha256"] != PREFLIGHT_PINS["scale-design.json"]
        or audit["envelope_sha256"] != PREFLIGHT_PINS["design.json"]
        or envelope["reference_sha256"] != binding["references_sha256"]
        or audit["references_sha256"] != binding["references_sha256"]
        or _identity(envelope["designer_id"]) == _identity(audit["auditor_id"])
        or set(audit["decisions"]) != {TARGET}
        or approved.get("approved") is not True
        or not approved.get("rationale", "").strip()
        or approved.get("scope_exception") is not None
        or plan.get("scope_exception") is not None
        or set(approved.get("activities", [])) != set(plan["activities"])
        or set(plan["activities"]) != {REPORTING, RATING}
        or approved.get("contrast_facts")
        != [c["distinguishing_fact"] for c in plan["contrasts"]]
        or approved.get("approved_allocation") != ALLOCATION
        or plan["allocation"] != ALLOCATION
    ):
        raise ValueError(
            "Design or independent audit does not support the frozen credit-bureau cohort"
        )
    slots = plan["slots"]
    if (
        [s["slot"] for s in slots] != list(SLOT_FORMAT)
        or any(
            s["code"] != TARGET
            or s["attempt"] != 1
            or s["format"] != SLOT_FORMAT[s["slot"]]
            for s in slots
        )
        or any(
            Counter(s["activity_id"] for s in slots if s["format"] == fmt) != allocation
            for fmt, allocation in ALLOCATION.items()
        )
        or [s.get("alternative_code") for s in slots[-3:]] != list(ALTERNATIVES)
        or [c["alternative_code"] for c in plan["contrasts"]] != list(ALTERNATIVES)
    ):
        raise ValueError("Expected exactly the fixed 25 audited slots and contrasts")
    frame = freeze_requests(
        ledger.references,
        design,
        pl.DataFrame(slots, infer_schema_length=None),
        run_id=ledger.config["run_id"],
        prompt_revision=ledger.config["prompt_revision"],
        style_guidance=ledger.config["style_guidance"],
    ).sort("slot")
    if frame["slot_id"].to_list() != [s["request_id"] for s in slots] or frame[
        "example_id"
    ].to_list() != [s["candidate_id"] for s in slots]:
        raise ValueError("Request or candidate IDs differ from the frozen slots")
    frame = frame.join(
        codebook.select("code", "sector_code"), on="code", maintain_order="left"
    ).with_columns(
        pl.lit(4).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )
    return slots, frame


@contextmanager
def _cohort(root, run, *, prepare):
    if (
        root.resolve() != root.absolute()
        or run.absolute() != root.resolve().parent / COHORT_PATH
        or run.resolve() != run.absolute()
    ):
        raise ValueError("Expected the canonical wave 4 parent and cohort directories")
    folder = run.parent / "operator/preflight"
    raw = {
        name: _verified(_owned_path(folder, name).parent, name, digest)
        for name, digest in PREFLIGHT_PINS.items()
    }
    inputs = {name: json.loads(value) for name, value in raw.items()}
    binding = inputs["parent-binding.json"]
    if binding["parent_dir"] != str(root.resolve()):
        raise ValueError("Wrong stopped wave 4 parent")
    envelope, design = inputs["design.json"], inputs["scale-design.json"]
    receipt = {
        "schema_version": 1,
        "stage": "wave4-cohort",
        "run_dir": str(run.resolve()),
        "parent_dir": str(root.resolve()),
        "parent_stop_sha256": binding["stop_sha256"],
        "parent_checkpoint_sha256": binding["checkpoint_sha256"],
        "preflight_sha256": PREFLIGHT_PINS,
        "files": {},
    }
    with _verified_parent(root, binding, inputs["source-fingerprints.json"]) as (
        parent,
        history,
        prior,
    ):
        config = {
            **parent.config,
            "run_id": envelope["run_id"],
            "prompt_revision": envelope["prompt_revision"],
            "pilot_cohort": {},
        }
        ledger = Wave4Cohort(
            run,
            (config, parent.references, parent.manifest, _hash(_json(receipt))),
            parent,
            history,
            binding["screen_sha256"],
            {"generator_ids": []},
        )
        ledger.design, ledger.prior_corpus = design, prior
        ledger.policy = {**receipt, "parent": binding}
        ledger.slots, frame = _approved_request(
            ledger, envelope, inputs["design-audit.json"], design, binding
        )
        ledger.audit_contents = (
            {
                "references_sha256": binding["references_sha256"],
                "design_sha256": PREFLIGHT_PINS["scale-design.json"],
            },
            {"audit.json": raw["design-audit.json"]},
        )

        def nodes(verify):
            node = (
                (lambda k, m, f: _verified_node(ledger, k, m, f))
                if verify
                else ledger._publish_node
            )
            audit = node(AUDIT, *ledger.audit_contents)
            request = node(
                f"requests/{COHORT}",
                {
                    "wave": 4,
                    "round": 1,
                    "tranche": "initial",
                    "parents": {},
                    "attempted": 25,
                    "batches": {f"{COHORT}.{TARGET}": TARGET},
                    "review_evidence": {f"{AUDIT}/receipt.json": _hash(_json(audit))},
                },
                {
                    "design.json": _json(design),
                    "slots.json": _json(ledger.slots),
                    f"{TARGET}.jsonl": _dump(frame),
                },
            )
            ledger.request_digest = _hash(_json(request))

        if prepare and not run.exists():
            with TemporaryDirectory(dir=run.parent) as temporary:
                stage = Path(temporary) / "cohort"
                stage.mkdir()
                ledger.root = stage
                (stage / "receipt.json").write_bytes(_json(receipt))
                nodes(False)
                _publish(stage, run)
                ledger.root = run
        _check_output_paths(run)
        _verified(run, "receipt.json", ledger.prepare_sha256)
        nodes(True)
        if ledger._names("requests") != [COHORT] or ledger._names("design-audits") != [
            COHORT
        ]:
            raise ValueError("Unexpected request or audit outside the fixed cohort")
        ledger._source_lock_owner = get_ident()
        token = _VERIFIED_COHORT.set(ledger)
        try:
            ledger.verify_progress()
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _VERIFIED_COHORT.reset(token)


def prepare_cohort(parent_root: Path, run: Path):
    """Freeze or replay the 25 audited requests for the held parent continuation."""
    with _cohort(parent_root, run, prepare=True) as ledger:
        return ledger


@contextmanager
def verified_cohort(run: Path):
    """Keep the verified ancestor read locks while consuming the fixed cohort."""
    with _cohort(
        run.parent.parent / "scale-2022-wave3-requalification", run, prepare=False
    ) as ledger:
        yield ledger


def open_cohort(run: Path):
    with verified_cohort(run) as ledger:
        return ledger


def build_selection(ledger, survivors: bytes | None = None):
    """Score the held selection plus the audited fresh rows, optionally after exclusions."""
    selection = _prepare_selection(
        ledger,
        wave=ledger.wave,
        targets=ledger.targets,
        prior_corpus=ledger.prior_corpus,
    )
    return _score_selection(selection, survivors)
