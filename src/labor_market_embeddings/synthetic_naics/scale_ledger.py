"""Frozen scale dispatch, response lineage and global mechanical eligibility."""

import fcntl
import json
import os
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _publish, _verified
from .generate import FORMATS, build_requests, import_responses
from .scale_design import _reference_locators, _validate_plan, validate_design
from .screen import screen_candidates

SLOT_FORMAT = {
    i: fmt
    for i, fmt in enumerate((fmt for fmt, count, _ in FORMATS for _ in range(count)), 1)
}
PRIORITY = {"confusion": 0, "diversity": 1, "quota": 2}
_TRANCHE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_DISPATCH = re.compile(r"w[0-9]+-r[1-3]-[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_BATCH = re.compile(
    r"(?P<dispatch>w[0-9]+-r[1-3]-[A-Za-z0-9][A-Za-z0-9_-]{0,63})\.(?P<code>[0-9]{6})"
)


def _generator_ids(settings):
    """Identify the actual generator and other named contributors to the batch."""
    keys = ("worker_id", "generator_id", "agent_id")
    identities = {
        settings[key].strip().casefold()
        for key in keys
        if isinstance(settings, dict)
        and isinstance(settings.get(key), str)
        and settings[key].strip()
    }
    if not identities:
        raise ValueError(
            "Scale generation settings require an actual generator identity"
        )
    designer = settings.get("designer_id")
    if isinstance(designer, str) and designer.strip():
        identities.add(designer.strip().casefold())
    return identities


def _dispatch(wave, round_no, tranche):
    if (
        type(wave) is not int
        or wave < 1
        or type(round_no) is not int
        or not 1 <= round_no <= 3
    ):
        raise ValueError("Invalid wave or round")
    if not _TRANCHE.fullmatch(tranche):
        raise ValueError("Invalid tranche ID")
    return f"w{wave:03d}-r{round_no}-{tranche}"


def _round_one_parent(wave, design_hash, verified):
    key = f"requests/{_dispatch(wave, 1, 'initial')}"
    if key not in verified or verified[key][0]["files"]["design.json"] != design_hash:
        raise ValueError("Replacement requires the original verified round-one design")
    return key, verified[key][1]


def _ndjson(raw):
    return pl.read_ndjson(raw, infer_schema_length=None)


def _dump(frame):
    return frame.write_ndjson().encode()


def _assignment(row, plan, evidence):
    activity, index, override = (
        row.get(key) for key in ("activity_id", "contrast_index", "contrast")
    )
    if activity is not None and activity not in plan["activities"]:
        raise ValueError("Unknown assigned activity")
    if row["format"] != "close_code":
        if index is not None or override is not None:
            raise ValueError("Contrasts require a close-code quota slot")
        return {"activity_id": activity}
    planned_index = row["slot"] - 23 if index is None else index
    if type(planned_index) is not int or not 0 <= planned_index < len(
        plan["contrasts"]
    ):
        raise ValueError("Invalid assigned contrast")
    contrast = plan["contrasts"][planned_index]
    if override is not None:
        if row["attempt"] == 1 or index is not None:
            raise ValueError(
                "A fresh contrast requires a replacement slot and no contrast index"
            )
        updated = list(plan["contrasts"])
        updated[planned_index] = override
        checked = _validate_plan(row["code"], {**plan, "contrasts": updated}, *evidence)
        contrast = checked["contrasts"][planned_index]
    if activity is not None and activity != contrast["activity_id"]:
        raise ValueError("Incompatible assigned activity and contrast")
    return {
        "contrast_index": planned_index if override is None else None,
        "contrast": contrast,
    }


def freeze_requests(
    references: pl.DataFrame,
    cohort: dict,
    slots: pl.DataFrame,
    *,
    run_id: str,
    prompt_revision: str = "scale-v1",
    style_guidance: str | None = None,
) -> pl.DataFrame:
    """Render the designated stable quota slots, including every cited source."""
    if style_guidance is None:
        settings = (
            Path(__file__).resolve().parents[3] / "config/synthetic_naics_scale.json"
        )
        style_guidance = json.loads(settings.read_bytes())["style_guidance"]
    if not run_id.strip() or not slots.height:
        raise ValueError("A run identity and nonempty slots are required")
    evidence = _reference_locators(references) if "contrast" in slots.columns else None
    assignments = defaultdict(dict)
    seen = set()
    for row in slots.iter_rows(named=True):
        code, slot, attempt = row["code"], row["slot"], row["attempt"]
        if (
            code not in cohort
            or type(slot) is not int
            or SLOT_FORMAT.get(slot) != row["format"]
            or type(attempt) is not int
            or not 1 <= attempt <= 3
            or (code, slot, attempt) in seen
        ):
            raise ValueError("Unexpected code, format, slot or attempt")
        seen.add((code, slot, attempt))
        assignments[attempt][code, slot] = _assignment(row, cohort[code], evidence)

    frames = []
    plans = {
        code: {
            **plan,
            "prompt_guidance": "\n".join(
                filter(None, (plan.get("prompt_guidance"), style_guidance))
            ),
        }
        for code, plan in cohort.items()
    }
    for attempt, selected in sorted(assignments.items()):
        codes = sorted({code for code, slot in selected})
        frame = build_requests(
            references,
            {
                "cohort": {c: plans[c] for c in codes},
                "prompt_revision": prompt_revision,
            },
            pilot_id=run_id,
            attempt=attempt,
            slot_assignments=selected,
        )
        details = []
        for row in frame.iter_rows(named=True):
            code, fmt, slot = row["code"], row["format"], row["slot"]
            assignment = selected[code, slot]
            details.append(
                {
                    "slot_id": _hash(_json([run_id, code, fmt, slot])),
                    "activity_locators": plans[code]["activity_locators"][
                        row["activity_id"]
                    ],
                    "contrast_index": assignment.get("contrast_index"),
                    "contrast_locators": assignment.get("contrast", {}).get(
                        "source_locators", []
                    ),
                }
            )
        frames.append(
            frame.hstack(pl.DataFrame(details, infer_schema_length=None)).with_columns(
                pl.lit(attempt).alias("attempt")
            )
        )
    return pl.concat(frames, how="diagonal_relaxed")


def _validate_error_rows(candidates):
    for description in candidates.filter(
        pl.col("response_status") == "generation_error"
    )["description"]:
        if description is not None and (
            not isinstance(description, str) or description.strip()
        ):
            raise ValueError("Generation errors require an empty description")


def screen_snapshot(
    candidates: pl.DataFrame,
    references: pl.DataFrame,
    *,
    confirmed_ids: set[str],
    incumbent_ids: set[str] | None = None,
) -> pl.DataFrame:
    """Screen every attempt. Resolve same-label ties by review, wave, round and ID."""
    candidates = candidates.drop(
        "active",
        "mechanically_eligible",
        "normalized_text",
        "rejection_reasons",
        "match_type",
        "match_locator",
        strict=False,
    )
    _validate_error_rows(candidates)
    ids = candidates["example_id"].to_list()
    if len(ids) != len(set(ids)) or not confirmed_ids <= set(ids):
        raise ValueError("Invalid or missing candidate identities")
    # Pilot screening uses lexical ID order as its last step. A temporary ordered
    # key preserves the pilot rule and lets scale supply its incumbent preference.
    ordered = (
        candidates.with_columns(
            pl.col("example_id").is_in(list(confirmed_ids)).alias("_confirmed"),
            pl.col("example_id").is_in(list(incumbent_ids or ())).alias("_incumbent"),
        )
        .sort(
            ["_incumbent", "_confirmed", "wave", "round", "example_id"],
            descending=[True, True, False, False, False],
        )
        .rename({"example_id": "_original"})
        .with_row_index("_rank")
        .with_columns(
            pl.col("_rank").cast(pl.String).str.pad_start(12, "0").alias("example_id")
        )
    )
    result = screen_candidates(ordered, references)
    return (
        result.drop("example_id", "_rank", "_confirmed", "_incumbent")
        .rename({"_original": "example_id"})
        .with_columns(pl.col("mechanically_eligible").alias("active"))
        .sort("wave", "round", "code", "slot", "example_id")
    )


@dataclass(frozen=True)
class Repair:
    code: str
    slot: int
    reason: str
    activity_id: str | None = None
    contrast_index: int | None = None
    contrast: dict | None = None


@dataclass(frozen=True)
class ReviewState:
    """Task 3 supplies verified current evidence, including any occupied repair slots."""

    released_wave: int = 1
    confirmed_ids: frozenset[str] = frozenset()
    repairs: tuple[Repair, ...] = ()
    # Paths relative to the run directory and SHA-256 of locked review receipts.
    evidence: tuple[tuple[str, str], ...] = ()
    first_stopped_wave: int | None = None


def _mechanical_only(ledger, latest):
    return ReviewState()


class ScaleLedger:
    def __init__(self, root, prepared, review_state: Callable = _mechanical_only):
        self.root = Path(root)
        self.config, self.references, self.manifest, self.prepare_sha256 = prepared
        self.opening = None
        self.review_state = review_state

    @contextmanager
    def _publication_lock(self):
        # Lock the existing directory inode, so a crashed writer leaves no claim.
        fd = os.open(self.root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _publish_node(self, key, metadata, files):
        directory = self.root / key
        directory.parent.mkdir(exist_ok=True)
        receipt = {
            "schema_version": 1,
            "stage": key.split("/")[0],
            "prepare_sha256": self.prepare_sha256,
            **metadata,
            "files": {name: _hash(raw) for name, raw in files.items()},
        }
        if directory.is_dir():
            if (directory / "receipt.json").read_bytes() != _json(receipt):
                raise ValueError(f"Conflicting immutable publication at {directory}")
            for filename, checksum in receipt["files"].items():
                _verified(directory, filename, checksum)
            return receipt
        # Temporary directories are outside the discovery collections.
        with TemporaryDirectory(dir=self.root) as temporary:
            stage = Path(temporary) / "stage"
            stage.mkdir()
            for name, raw in files.items():
                (stage / name).write_bytes(raw)
            (stage / "receipt.json").write_bytes(_json(receipt))
            _publish(stage, directory)
        return receipt

    def _verify_evidence(self, evidence):
        for relative, digest in evidence.items():
            path = Path(relative)
            if (
                path.is_absolute()
                or ".." in path.parts
                or path.name != "receipt.json"
                or not (self.root / path).resolve().is_relative_to(self.root.resolve())
            ):
                raise ValueError("Invalid review evidence receipt path")
            _verified(self.root / path.parent, path.name, digest)

    def _check_prepare(self, seen):
        if "prepare" not in seen:
            root_receipt = json.loads(
                _verified(self.root, "receipt.json", self.prepare_sha256)
            )
            for filename, checksum in root_receipt["files"].items():
                _verified(self.root, filename, checksum)
            seen["prepare"] = root_receipt, self.prepare_sha256

    def _state(self, latest):
        state = self.review_state(self, latest[1:] if latest else None)
        evidence = dict(state.evidence)
        if state != ReviewState() and not evidence:
            raise ValueError(
                "Dispatch and confirmation decisions require locked review evidence"
            )
        self._verify_evidence(evidence)
        return state

    def _verify(self, key, expected=None, *, seen=None):
        """Verify the transitive artifact graph once per operation, even across replay."""
        seen = {} if seen is None else seen
        self._check_prepare(seen)
        if key in seen:
            receipt, digest = seen[key]
            if expected is not None and expected != digest:
                raise ValueError("Parent receipt digest mismatch")
            return receipt, digest
        stage, name = key.split("/", 1)
        pattern = _BATCH if stage == "responses" else _DISPATCH
        if stage not in {"requests", "responses", "screens"} or not pattern.fullmatch(
            name
        ):
            raise ValueError("Invalid ledger node")
        directory = self.root / key
        raw = (directory / "receipt.json").read_bytes()
        digest = _hash(raw)
        receipt = json.loads(raw)
        if expected is not None and expected != digest:
            raise ValueError(f"Digest mismatch for {key}/receipt.json")
        if (
            receipt.get("schema_version") != 1
            or receipt.get("stage") != stage
            or receipt.get("prepare_sha256") != self.prepare_sha256
        ):
            raise ValueError(f"Invalid lineage at {key}")
        parents = set(receipt["parents"])
        if stage == "responses":
            expected_parents = {f"requests/{_BATCH.fullmatch(name)['dispatch']}"}
            if parents != expected_parents or receipt["batch_id"] != name:
                raise ValueError("Invalid response parent lineage")
            filenames = {"responses.jsonl", "candidates.jsonl"}
        else:
            if _dispatch(receipt["wave"], receipt["round"], receipt["tranche"]) != name:
                raise ValueError("Invalid dispatch identity")
            if stage == "requests":
                batches = receipt["batches"]
                screen_parents = {p for p in parents if p.startswith("screens/")}
                allowed_parents = set(screen_parents)
                if receipt["round"] > 1:
                    allowed_parents.add(
                        f"requests/{_dispatch(receipt['wave'], 1, 'initial')}"
                    )
                    if not screen_parents:
                        raise ValueError("Replacement requires a parent screen")
                if (
                    not batches
                    or any(
                        not re.fullmatch(r"[0-9]{6}", code) or batch != f"{name}.{code}"
                        for batch, code in batches.items()
                    )
                    or len(screen_parents) > 1
                    or not parents <= allowed_parents
                ):
                    raise ValueError("Invalid request batches or parent lineage")
                filenames = {
                    "design.json",
                    "slots.json",
                    *(f"{code}.jsonl" for code in batches.values()),
                }
            else:
                if f"requests/{name}" not in parents or (
                    receipt["previous_screen"] is not None
                    and f"screens/{receipt['previous_screen']}" not in parents
                ):
                    raise ValueError("Invalid screen parent lineage")
                filenames = {"screened.jsonl"}
        if set(receipt["files"]) != filenames:
            raise ValueError("Invalid ledger payload inventory")
        for filename, checksum in receipt["files"].items():
            if Path(filename).name != filename:
                raise ValueError("Invalid ledger file name")
            _verified(directory, filename, checksum)
        self._verify_evidence(receipt.get("review_evidence", {}))
        seen[key] = receipt, digest
        for parent, checksum in receipt["parents"].items():
            self._verify(parent, checksum, seen=seen)
        if stage == "requests" and receipt["round"] > 1:
            _round_one_parent(receipt["wave"], receipt["files"]["design.json"], seen)
        if stage == "screens":
            batch_names = seen[f"requests/{name}"][0]["batches"]
            expected_parents = {
                f"requests/{name}",
                *(f"responses/{b}" for b in batch_names),
            }
            if receipt["previous_screen"] is not None:
                expected_parents.add(f"screens/{receipt['previous_screen']}")
            if parents != expected_parents:
                raise ValueError("Incomplete screen parent lineage")
        return receipt, digest

    def _names(self, stage):
        return sorted(p.name for p in (self.root / stage).glob("*") if p.is_dir())

    def _history(self):
        # Screen sequence is assigned under the same lock as publication.
        screens = []
        seen = {}
        self._check_prepare(seen)
        for name in self._names("screens"):
            receipt, digest = self._verify(f"screens/{name}", seen=seen)
            screens.append((receipt["sequence"], name, receipt, digest))
        previous = None
        start = self.opening.sequence if self.opening else 0
        for i, name, receipt, digest in sorted(screens):
            if i != (previous[0] + 1 if previous else start + 1) or receipt[
                "previous_screen"
            ] != (previous[1] if previous else None):
                raise ValueError("Broken global screen sequence")
            previous = i, name, receipt, digest
        return previous, seen

    def latest_screen(self):
        """Return the verified latest (dispatch name, receipt, SHA-256), or None."""
        latest, _ = self._history()
        return latest[1:] if latest else None

    def read_requests(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        """Return verified (cohort, slots, receipt, SHA-256) for a frozen tranche."""
        key = f"requests/{_dispatch(wave, round_no, tranche)}"
        receipt, digest = self._verify(key, expected_sha256)
        directory = self.root / key
        return (
            json.loads(
                _verified(directory, "design.json", receipt["files"]["design.json"])
            ),
            json.loads(
                _verified(directory, "slots.json", receipt["files"]["slots.json"])
            ),
            receipt,
            digest,
        )

    def read_screen_receipt(
        self, wave, round_no, tranche="initial", *, expected_sha256=None
    ):
        """Return the verified receipt and SHA-256, including original denominators."""
        return self._verify(
            f"screens/{_dispatch(wave, round_no, tranche)}", expected_sha256
        )

    def read_batch(self, batch_id):
        match = _BATCH.fullmatch(batch_id)
        if not match:
            raise ValueError("Invalid batch ID")
        key = f"requests/{match['dispatch']}"
        receipt, digest = self._verify(key)
        if batch_id not in receipt["batches"]:
            raise ValueError("Unexpected batch")
        name = f"{match['code']}.jsonl"
        return (
            _ndjson(_verified(self.root / key, name, receipt["files"][name])),
            key,
            digest,
        )

    def read_screen(self, wave, round_no, tranche="initial", *, expected_sha256=None):
        key = f"screens/{_dispatch(wave, round_no, tranche)}"
        receipt, digest = self._verify(key, expected_sha256)
        return _ndjson(
            _verified(
                self.root / key, "screened.jsonl", receipt["files"]["screened.jsonl"]
            )
        ), digest

    def _design(self, wave, supplied):
        carried = self.config["pilot_cohort"] if wave == 1 else {}
        if any(
            code in supplied and supplied[code] != plan
            for code, plan in carried.items()
        ):
            raise ValueError("Changed carried pilot plan")
        return validate_design(
            self.manifest, self.references, {**supplied, **carried}, wave=wave
        )

    @staticmethod
    def _initial_slots(cohort):
        return [
            {"code": c, "slot": i, "format": f, "attempt": 1}
            for c in cohort
            for i, f in SLOT_FORMAT.items()
        ]

    def _schedule(self, wave, round_no, cohort, latest, state, seen, prior_requests):
        spent = set(self.opening.spent) if self.opening and wave == 1 else set()
        for name in prior_requests:
            receipt, _ = self._verify(f"requests/{name}", seen=seen)
            if receipt["wave"] == wave:
                spent.update(
                    (receipt["round"], code) for code in receipt["batches"].values()
                )
        if round_no == 1:
            if wave > state.released_wave or (
                wave > 1
                and not (self.opening and wave == self.opening.wave + 1)
                and not (
                    self.root / "screens" / _dispatch(wave - 1, 1, "initial")
                ).is_dir()
            ):
                raise ValueError("Prior wave gate is pending or stopped")
            if any((1, code) in spent for code in cohort):
                raise ValueError("First-round code already dispatched")
            return self._initial_slots(cohort)
        if not latest:
            raise ValueError("Replacement requires a closed screen")
        key = f"screens/{latest[1]}"
        history = _ndjson(
            _verified(
                self.root / key, "screened.jsonl", latest[2]["files"]["screened.jsonl"]
            )
        )
        occupied = set(
            history.filter(pl.col("mechanically_eligible"))
            .select("code", "slot")
            .iter_rows()
        )
        closed = set(history.select("round", "code").iter_rows())
        priorities = defaultdict(dict)
        valid_codes = set(self.manifest["code"])
        for target in state.repairs:
            if (
                target.reason not in PRIORITY
                or target.slot not in SLOT_FORMAT
                or target.code not in valid_codes
                or target.reason == "confusion"
                and SLOT_FORMAT[target.slot] != "close_code"
            ):
                raise ValueError("Invalid reviewed repair")
            prior = priorities[target.code].get(target.slot)
            if prior is None or PRIORITY[target.reason] < PRIORITY[prior.reason]:
                priorities[target.code][target.slot] = target
        slots = []
        for code in cohort:
            if (round_no, code) in spent or (round_no - 1, code) not in closed:
                continue
            targets = priorities[code].copy()
            for slot in SLOT_FORMAT:
                if (code, slot) not in occupied:
                    targets.setdefault(slot, Repair(code, slot, "quota"))
            for repair in sorted(
                targets.values(), key=lambda t: (PRIORITY[t.reason], t.slot)
            )[: self.config["replacement_attempts_per_code_per_round"]]:
                slots.append(
                    {
                        "code": code,
                        "slot": repair.slot,
                        "format": SLOT_FORMAT[repair.slot],
                        "attempt": round_no,
                        "activity_id": repair.activity_id,
                        "contrast_index": repair.contrast_index,
                        "contrast": repair.contrast,
                        "repair_reason": repair.reason,
                    }
                )
        if not slots:
            raise ValueError("No unresolved slots with an unspent code-round")
        return slots

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=False
    ):
        name = _dispatch(wave, round_no, tranche)
        if round_no > self.config["replacement_rounds"] + 1 or (
            round_no == 1 and tranche != "initial"
        ):
            raise ValueError("Invalid dispatch round or initial tranche")
        expected = {f: n for f, n, _ in FORMATS}
        if (
            self.config["format_quotas"] != expected
            or sum(expected.values()) != self.config["first_round_requests_per_code"]
        ):
            raise ValueError("Unsupported quota configuration")
        if self.opening and wave == 1 and round_no == 1:
            raise ValueError("The verified opening wave is closed")
        cohort = self._design(wave, design)
        key = f"requests/{name}"
        with self._publication_lock():
            if (self.root / key).exists():
                return self._replay_request(key, wave, round_no, tranche, cohort)
            if self.opening and set(self._names("requests")) - set(
                self._names("screens")
            ):
                raise ValueError(
                    "A pending dispatch must be screened and qualified before another export"
                )
            latest, seen = self._history()
            slots, parents, state = self._plan_request(
                wave,
                round_no,
                cohort,
                latest,
                seen,
                self._names("requests"),
                require_prior_qualification=require_prior_qualification,
            )
            metadata, files = self._request_contents(
                name, wave, round_no, tranche, cohort, slots, parents, state
            )
            return self._publish_node(key, metadata, files)

    def _plan_request(
        self,
        wave,
        round_no,
        cohort,
        latest,
        seen,
        prior_requests,
        *,
        require_prior_qualification,
    ):
        parents = {f"screens/{latest[1]}": latest[3]} if latest else {}
        if round_no > 1:
            original, digest = _round_one_parent(wave, _hash(_json(cohort)), seen)
            parents[original] = digest
        state = self._state(latest)
        qualified = latest and f"qualifications/{latest[1]}/receipt.json" in dict(
            state.evidence
        )
        if self.opening and latest and not qualified:
            raise ValueError("Complete the latest qualification before dispatch")
        if round_no > 1 and (require_prior_qualification or self.opening):
            if not qualified:
                raise ValueError(
                    "Complete the latest qualification before dispatching replacements"
                )
            if (
                state.first_stopped_wave is not None
                and wave >= state.first_stopped_wave
            ):
                raise ValueError(
                    f"Replacement dispatch is stopped from wave {state.first_stopped_wave}"
                )
        slots = self._schedule(
            wave, round_no, cohort, latest, state, seen, prior_requests
        )
        return slots, parents, state

    def _replay_request(self, key, wave, round_no, tranche, cohort):
        receipt, _ = self._verify(key)
        if receipt["files"]["design.json"] != _hash(_json(cohort)):
            raise ValueError("Conflicting frozen design")
        return receipt

    def _request_contents(
        self, name, wave, round_no, tranche, cohort, slots, parents, state
    ):
        frame = freeze_requests(
            self.references,
            cohort,
            pl.DataFrame(slots, infer_schema_length=None),
            run_id=self.config["run_id"],
            prompt_revision=self.config["prompt_revision"],
            style_guidance=self.config["style_guidance"],
        )
        sectors = self.manifest.select("code", "sector_code")
        frame = frame.join(sectors, on="code", maintain_order="left").with_columns(
            pl.lit(wave).alias("wave"),
            pl.lit(round_no).alias("round"),
            pl.lit(tranche).alias("tranche"),
        )
        files = {"design.json": _json(cohort), "slots.json": _json(slots)}
        batches = {}
        for (code,), batch in frame.partition_by("code", as_dict=True).items():
            batches[f"{name}.{code}"] = code
            files[f"{code}.jsonl"] = _dump(batch)
        return (
            {
                "wave": wave,
                "round": round_no,
                "tranche": tranche,
                "batches": batches,
                "attempted": frame.height,
                "parents": parents,
                "review_evidence": dict(state.evidence),
            },
            files,
        )

    def ingest(self, batch_id, raw, model_version, settings):
        request, key, digest = self.read_batch(batch_id)
        metadata, files = self._response_contents(
            batch_id, raw, model_version, settings, request, key, digest
        )
        response_key = f"responses/{batch_id}"
        # An existing response is immutable. Replay verifies it without acquiring a writer lock.
        if (self.root / response_key).is_dir():
            return self._publish_node(response_key, metadata, files)
        with self._publication_lock():
            _generator_ids(settings)
            return self._publish_node(response_key, metadata, files)

    @staticmethod
    def _response_contents(
        batch_id, raw, model_version, settings, request, request_key, request_digest
    ):
        candidates = import_responses(
            request,
            _ndjson(raw),
            model_version=model_version,
            generation_config=settings,
        )
        _validate_error_rows(candidates)
        # Retain the larger full prompt only in its immutable request payload.
        files = {
            "responses.jsonl": raw,
            "candidates.jsonl": _dump(candidates.drop("prompt")),
        }
        metadata = {
            "batch_id": batch_id,
            "model_version": model_version,
            "generation_config": settings,
            "attempted": request.height,
            "generated": candidates.filter(
                pl.col("response_status") == "generated"
            ).height,
            "parents": {request_key: request_digest},
        }
        return metadata, files

    def _response_frames(self, request_key, request, req_digest, seen):
        parents, frames = {}, []
        for batch_id in sorted(request["batches"]):
            parent = f"responses/{batch_id}"
            if not (self.root / parent).is_dir():
                raise ValueError(f"Missing complete response for {batch_id}")
            response, digest = self._verify(parent, seen=seen)
            if response["parents"] != {request_key: req_digest}:
                raise ValueError("Response was bound to a different request")
            parents[parent] = digest
            raw = _verified(
                self.root / parent,
                "candidates.jsonl",
                response["files"]["candidates.jsonl"],
            )
            frames.append(
                _ndjson(raw).with_columns(
                    pl.lit(digest).alias("batch_sha256"),
                    pl.lit(req_digest).alias("request_sha256"),
                    pl.lit(batch_id).alias("batch_id"),
                )
            )
        return parents, frames

    def screen_candidates(self, frames, confirmed_ids):
        candidates = pl.concat(frames, how="diagonal_relaxed")
        if self.opening:
            return self.opening.screen_candidates(
                candidates, self.references, confirmed_ids
            )
        return screen_snapshot(
            candidates, self.references, confirmed_ids=set(confirmed_ids)
        )

    def screen(self, wave, round_no, tranche, *, require_prior_qualification=False):
        name = _dispatch(wave, round_no, tranche)
        key = f"screens/{name}"
        with self._publication_lock():
            if (self.root / key).exists():
                return self._verify(key)[0]
            latest, seen = self._history()
            metadata, history = self._screen_contents(
                name,
                wave,
                round_no,
                tranche,
                latest,
                seen,
                require_prior_qualification=require_prior_qualification,
            )
            return self._publish_node(key, metadata, {"screened.jsonl": _dump(history)})

    def _screen_contents(
        self,
        name,
        wave,
        round_no,
        tranche,
        latest,
        seen,
        *,
        require_prior_qualification,
    ):
        request_key = f"requests/{name}"
        request, req_digest = self._verify(request_key, seen=seen)
        state = self._state(latest)
        evidence = dict(state.evidence)
        if (
            latest
            and (require_prior_qualification or self.opening)
            and f"qualifications/{latest[1]}/receipt.json" not in evidence
        ):
            raise ValueError(
                f"Complete qualification for {latest[1]} before screening {name}"
            )
        parents = {request_key: req_digest}
        frames = []
        if latest:
            previous_key = f"screens/{latest[1]}"
            parents[previous_key] = latest[3]
            previous = _ndjson(
                _verified(
                    self.root / previous_key,
                    "screened.jsonl",
                    latest[2]["files"]["screened.jsonl"],
                )
            )
            frames.append(previous)
        response_parents, attempted = self._response_frames(
            request_key, request, req_digest, seen
        )
        parents.update(response_parents)
        frames.extend(attempted)
        if self.opening and not latest:
            frames.insert(0, self.opening.screen)
        history = self.screen_candidates(frames, state.confirmed_ids)

        current = history.filter(
            (pl.col("wave") == wave)
            & (pl.col("round") == round_no)
            & (pl.col("tranche") == tranche)
        )
        counts, reasons = _counts(history)
        return (
            {
                "wave": wave,
                "round": round_no,
                "tranche": tranche,
                "sequence": latest[0] + 1
                if latest
                else (self.opening.sequence + 1 if self.opening else 1),
                "previous_screen": latest[1] if latest else None,
                "parents": parents,
                "review_evidence": evidence,
                "first_round": _first_round(current) if round_no == 1 else None,
                "counts": counts,
                "reasons": reasons,
                "deficits": _deficits(history, self.config["format_quotas"]),
            },
            history,
        )


def _first_round(frame):
    return {
        "attempted": frame.height,
        "generated": frame.filter(pl.col("response_status") == "generated").height,
        "eligible": frame.filter(pl.col("mechanically_eligible")).height,
        "by_format": frame.group_by("format")
        .agg(
            pl.len().alias("attempted"),
            pl.col("mechanically_eligible").sum().alias("eligible"),
        )
        .sort("format")
        .to_dicts(),
    }


def _counts(history):
    keys = ["wave", "code", "sector_code", "format"]
    counts = (
        history.group_by(keys)
        .agg(
            pl.len().alias("attempted"),
            (pl.col("response_status") == "generated").sum().alias("generated"),
            pl.col("mechanically_eligible").sum().alias("eligible"),
        )
        .sort(keys)
    )
    reasons = (
        history.select(*keys, "rejection_reasons")
        .explode("rejection_reasons")
        .drop_nulls()
        .group_by(*keys, "rejection_reasons")
        .len()
        .sort(*keys, "rejection_reasons")
    )
    return counts.to_dicts(), reasons.to_dicts()


def _deficits(history, quotas):
    occupied = Counter(
        (code, fmt)
        for code, fmt, _ in history.filter(pl.col("mechanically_eligible"))
        .select("code", "format", "slot")
        .unique()
        .iter_rows()
    )
    return [
        {
            "wave": wave,
            "code": code,
            "format": fmt,
            "deficit": count - occupied[code, fmt],
        }
        for wave, code in history.select("wave", "code")
        .unique()
        .sort("wave", "code")
        .iter_rows()
        for fmt, count in quotas.items()
        if occupied[code, fmt] < count
    ]
