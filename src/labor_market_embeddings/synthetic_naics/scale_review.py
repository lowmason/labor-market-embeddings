"""Blind review, immutable label evidence and cumulative scale-wave qualification."""

import json
import re
from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field
from functools import cached_property
from itertools import product

import polars as pl

from .cli import _hash, _json, _verified
from .review import (
    FORMATS,
    JUDGMENT_FIELDS,
    RESOLUTION_FIELDS,
    _assignment,
    _rank,
    _rate,
    packets,
    reconcile,
)
from .scale_design import _reference_locators, _validate_plan
from .scale_ledger import _BATCH, Repair, ReviewState, _dispatch, _generator_ids

KEY = {
    "review_id": pl.String,
    "example_id": pl.String,
    "needs_second_review": pl.Boolean,
    "second_review_id": pl.String,
}
JUDGED_SCHEMA = {
    **KEY,
    "assigned_code": pl.String,
    "outcome": pl.String,
    "description_sha256": pl.String,
    "judgment_sha256": pl.String,
    "independent_exact": pl.Boolean,
    "sequence": pl.Int64,
    "generated_sequence": pl.Int64,
    "dispatch_review_sequence": pl.Int64,
}
PASSES = ("primary", "secondary")
JUDGMENT = JUDGMENT_FIELDS | {"description_sha256"}
AUDIT = {
    "code",
    "review_ids",
    "rejected_review_ids",
    "confirmed_activity_ids",
    "scope_exception",
    "rationale",
    "diversity_verified",
    "auditor_id",
    "independent_of_generation",
    "boundary_review_ids",
    "corrective_contrasts",
}


def _frame(rows, schema=None):
    if schema:
        return pl.DataFrame(rows, schema=schema, infer_schema_length=None)
    return pl.DataFrame(rows, infer_schema_length=None)


def _records(rows):
    return "".join(
        json.dumps(r, sort_keys=True, allow_nan=False) + "\n" for r in rows
    ).encode()


def _load_lines(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def _text_digest(description):
    return _hash(description.encode("utf-8"))


def build_review_key(
    screened: pl.DataFrame, prior_ids: set[str], *, seed: int
) -> pl.DataFrame:
    """Select every newly eligible primary and a reproducible independent subset."""
    pools = defaultdict(list)
    for row in screened.iter_rows(named=True):
        if (
            row["mechanically_eligible"]
            and row["active"]
            and row["example_id"] not in prior_ids
        ):
            pools[row["code"]].append(row)
    key = []
    for group in pools.values():
        nonclose = [r["example_id"] for r in group if r["format"] != "close_code"]
        extra = min(
            nonclose, key=lambda e: _rank(seed, "second subset", e), default=None
        )
        for row in group:
            eid = row["example_id"]
            secondary = row["format"] == "close_code" or eid == extra
            key.append(
                {
                    "example_id": eid,
                    "review_id": _rank(seed, "primary id", eid),
                    "needs_second_review": secondary,
                    "second_review_id": _rank(seed, "second id", eid)
                    if secondary
                    else None,
                }
            )
    return _frame(key, KEY).sort("review_id")


def _outcome(code, assignment):
    if assignment == code:
        return "exact"
    return "different_code" if assignment else "broader_ambiguous"


def _joined(screened, judged):
    indexed = {r["example_id"]: r for r in screened.iter_rows(named=True)}
    if len(indexed) != screened.height:
        raise ValueError("Duplicate screened candidate")
    result = {}
    for j in judged.iter_rows(named=True):
        eid, rid = j["example_id"], j["review_id"]
        row = indexed.get(eid)
        if (
            row is None
            or eid in result
            or not rid
            or not isinstance(row["description"], str)
            or j["description_sha256"] != _text_digest(row["description"])
            or not re.fullmatch(r"[0-9a-f]{64}", j["judgment_sha256"])
            or j["outcome"] != _outcome(row["code"], j["assigned_code"])
        ):
            raise ValueError(
                "Invalid reviewed candidate, description digest or outcome"
            )
        result[eid] = {**row, **{k: j[k] for k in JUDGED_SCHEMA if k in j}}
    if len({r["review_id"] for r in result.values()}) != len(result):
        raise ValueError("Duplicate review ID")
    return indexed, result


def _original_rates(rows, judged):
    first = [r for r in rows if r["round"] == 1]
    eligible = [r for r in first if r["initial_eligible"]]
    if any(r["example_id"] not in judged for r in eligible):
        raise ValueError("Missing originally eligible first-round judgment")
    scores = [judged[r["example_id"]] for r in eligible]

    def rate(group, floor=None):
        counts = _rate(group, floor or 0)
        counts["rate"] = (
            counts["exact"] / counts["reviewed"] if counts["reviewed"] else None
        )
        if floor is None:
            del counts["passes"]
        return counts

    def grouped(column, names, floor=None):
        groups = defaultdict(list)
        for r in scores:
            groups[r[column]].append(r)
        return {k: rate(groups[k], floor) for k in sorted(names)}

    mechanical = bool(first) and len(eligible) * 100 >= 80 * len(first)
    overall = rate(scores, 90)
    formats = grouped("format", FORMATS, 80)
    return {
        "attempted": len(first),
        "eligible": len(eligible),
        "mechanical_pass": mechanical,
        "mechanical_yield": len(eligible) / len(first) if first else None,
        "overall": overall,
        "by_format": formats,
        "by_code": grouped("code", {r["code"] for r in first}),
        "by_sector": grouped("sector_code", {r["sector_code"] for r in first}),
        "passes": mechanical
        and overall["passes"]
        and all(v["passes"] for v in formats.values()),
    }


def _pairs(reviewed, confirmed_boundaries, *, continuation_review_ids=frozenset()):
    wrongs, boundaries = defaultdict(list), defaultdict(list)
    for r in reviewed:
        if r["outcome"] == "different_code":
            wrongs[tuple(sorted((r["code"], r["assigned_code"])))].append(r)
        if (
            r["review_id"] in confirmed_boundaries
            and r["outcome"] == "exact"
            and r["format"] == "close_code"
            and r["alternative_code"]
            and r["distinguishing_fact"]
            and r["active"]
            and r["mechanically_eligible"]
            and r["independent_exact"]
            and r["needs_second_review"]
            and (r["round"] > 1 or r["review_id"] in continuation_review_ids)
        ):
            boundaries[(r["code"], r["alternative_code"])].append(r)
    result = []
    for pair, misses in sorted(wrongs.items()):
        first_seen = {}
        for r in sorted(misses, key=lambda r: r["sequence"]):
            first_seen.setdefault(r["normalized_text"], r["sequence"])
        if len(first_seen) < 2:
            continue
        latest = max(first_seen.values())
        affected = sorted({r["code"] for r in misses})
        evidence = {}
        for code in affected:
            other = next(c for c in pair if c != code)
            evidence[code] = sorted(
                r["review_id"]
                for r in boundaries[code, other]
                if r["generated_sequence"] > latest
                and r["dispatch_review_sequence"] >= latest
                and r["normalized_text"] not in first_seen
            )
        result.append(
            {
                "codes": list(pair),
                "affected_codes": affected,
                "wrong_review_ids": sorted(r["review_id"] for r in misses),
                "latest_distinct_miss": latest,
                "distinct_descriptions": len(first_seen),
                "resolution_review_ids": evidence,
                "status": "resolved" if all(evidence.values()) else "open",
            }
        )
    return result


def _witness_sets(code, pairs):
    return [
        (
            next(c for c in pair["codes"] if c != code),
            set(pair["resolution_review_ids"].get(code, [])),
        )
        for pair in pairs
        if code in pair["affected_codes"]
    ]


def _choose_slots(rows, audit, witnesses):
    """Enumerate only constrained close slots. Unconstrained slots need at most one diversity swap."""
    slots = defaultdict(list)
    witness_by_id = {}
    for other, ids in witnesses:
        witness_by_id.update((rid, other) for rid in ids)
    boundary_ids = set(audit["boundary_review_ids"])
    choices = {}
    for r in sorted(rows, key=lambda r: r["example_id"]):
        slots[r["slot"]].append(r)
        rid = r["review_id"]
        if (
            rid in boundary_ids
            and rid in witness_by_id
            and r["format"] == "close_code"
            and r["alternative_code"] == witness_by_id[rid]
            and r["independent_exact"]
            and r["needs_second_review"]
        ):
            choices[rid] = witness_by_id[rid]
    constrained = sorted(
        {s for s, pool in slots.items() if any(r["review_id"] in choices for r in pool)}
    )
    free = [s for s in sorted(slots) if s not in constrained]
    defaults = {s: pool[0] for s, pool in slots.items()}
    diversity_target = 1 if audit.get("scope_exception") else 2
    best, best_score = {}, (-1, -1)
    for assignment in product(*(slots[s] for s in constrained)):
        selected = defaults | dict(zip(constrained, assignment, strict=True))
        covered = {
            choices[r["review_id"]] for r in assignment if r["review_id"] in choices
        }
        acts = {r["activity_id"] for r in selected.values()}
        if len(acts) == 1 and diversity_target == 2 and len(slots) >= 2:
            substitutes = (
                r for s in free for r in slots[s] if r["activity_id"] not in acts
            )
            replacement = min(substitutes, key=lambda r: r["example_id"], default=None)
            if replacement:
                selected[replacement["slot"]] = replacement
                acts.add(replacement["activity_id"])
        score = (len(covered), int(len(acts) >= diversity_target))
        if score > best_score:
            best, best_score = selected, score
        if score == (len(witnesses), 1):
            break
    return [best[s] for s in sorted(best)]


def qualify_wave(
    screened: pl.DataFrame, judged: pl.DataFrame, activities: pl.DataFrame, *, wave: int
) -> dict:
    """Evaluate current evidence. initial_eligible freezes the first screen of each wave."""
    summary, _ = _wave_evidence(screened, judged, activities, wave=wave)
    return summary


def _wave_evidence(screened, judged, activities, *, wave, opening=None):
    """Return the public summary and code-level audit copies for repair planning."""
    if "initial_eligible" not in screened.columns:
        if screened["wave"].n_unique() != 1 or set(screened["round"]) != {1}:
            raise ValueError(
                "Cumulative snapshots require immutable initial_eligible evidence"
            )
        screened = screened.with_columns(
            pl.col("mechanically_eligible").alias("initial_eligible")
        )
    indexed, reviewed = _joined(screened, judged)
    if any(
        r["mechanically_eligible"] and r["active"] and eid not in reviewed
        for eid, r in indexed.items()
    ):
        raise ValueError("Missing eligible primary judgment")
    historical_rates = getattr(opening, "historical_wave_rates", {})
    rows_by_wave = defaultdict(list)
    codes = set()
    rounds = defaultdict(int)
    exact = defaultdict(dict)
    for eid, r in indexed.items():
        if str(r["wave"]) not in historical_rates and (
            opening is None or r.get("origin") not in {"fresh", "wave3_fresh"}
        ):
            rows_by_wave[r["wave"]].append(r)
        codes.add(r["code"])
        rounds[r["code"]] = max(rounds[r["code"]], r["round"])
        if (
            eid in reviewed
            and r["active"]
            and r["mechanically_eligible"]
            and reviewed[eid]["outcome"] == "exact"
        ):
            exact[r["code"]][reviewed[eid]["review_id"]] = reviewed[eid]
    if wave not in rows_by_wave:
        raise ValueError("Wave absent from screen")
    rates = {
        **historical_rates,
        **{
            str(w): _original_rates(rs, reviewed)
            for w, rs in sorted(rows_by_wave.items())
        },
    }
    checks = {a["code"]: a for a in activities.iter_rows(named=True)}
    if set(checks) != codes or len(checks) != activities.height:
        raise ValueError("Activity audit must cover every screened code")
    boundary_ids = {rid for a in checks.values() for rid in a["boundary_review_ids"]}
    recurring = _pairs(
        reviewed.values(),
        boundary_ids,
        continuation_review_ids=opening.fresh_reviews if opening else (),
    )
    occupied, coverage = set(), {}
    for code, a in checks.items():
        live = exact[code]
        ids = set(a["review_ids"])
        if not ids <= live.keys() or {live[i]["activity_id"] for i in ids} != set(
            a["confirmed_activity_ids"]
        ):
            raise ValueError(f"Unsubstantiated exact activity evidence for {code}")
        if not set(a["boundary_review_ids"]) <= ids:
            raise ValueError("Boundary evidence requires a confirmed exact review")
        selected = _choose_slots(
            (live[i] for i in ids), a, _witness_sets(code, recurring)
        )
        occupied.update((code, r["slot"]) for r in selected)
        selected_ids = {r["review_id"] for r in selected}
        selected_activities = {r["activity_id"] for r in selected}
        coverage[code] = {
            "confirmed_activity_ids": sorted(a["confirmed_activity_ids"]),
            "scope_exception": a["scope_exception"],
            "passes": bool(
                a["diversity_verified"]
                and len(selected_activities) >= (1 if a["scope_exception"] else 2)
            ),
        }
        if opening:
            opening.check_coverage(code, coverage[code], selected)
        # When a boundary occupies the only second-activity witness's slot,
        # schedule the activity absent from the jointly feasible selection.
        if (
            a["diversity_verified"]
            and not coverage[code]["passes"]
            and len(a["confirmed_activity_ids"]) >= 2
            and len(selected) >= 2
        ):
            a["confirmed_activity_ids"] = sorted(selected_activities)
        for pair in recurring:
            evidence = pair["resolution_review_ids"]
            if (
                code in evidence
                and evidence[code]
                and selected_ids.isdisjoint(evidence[code])
            ):
                witness = live[evidence[code][0]]
                # A prior audit may omit the override once its witness was confirmed.
                # Keep that witness's cited contrast available for the new repair.
                if witness.get("contrast_locators"):
                    a.setdefault("displaced_contrasts", []).append(
                        {
                            "activity_id": witness["activity_id"],
                            "alternative_code": witness["alternative_code"],
                            "distinguishing_fact": witness["distinguishing_fact"],
                            "source_locators": witness["contrast_locators"],
                        }
                    )
                evidence[code] = []
                pair["status"] = "open"
    pending = {code for code, check in coverage.items() if not check["passes"]}
    for pair in recurring:
        pending.update(
            c for c in pair["affected_codes"] if not pair["resolution_review_ids"][c]
        )
    exhausted = sorted(c for c in pending if rounds[c] >= 3)
    required = {(r["code"], r["slot"]) for r in indexed.values() if r["round"] == 1}
    failed = [w for w, r in rates.items() if not r["passes"]]
    blocked = {}
    if wave == getattr(opening, "bounded_wave", None):
        current_codes = {row["code"] for row in rows_by_wave[wave]}
        current_round = max(rounds[code] for code in current_codes)
        # A replacement can only target a code screened in the preceding tranche.
        blocked = {
            "deferred_semantic_codes": sorted(pending - current_codes - set(exhausted)),
            "unrepairable_semantic_codes": sorted(
                code for code in pending & current_codes if rounds[code] < current_round
            ),
        }
    stop = failed or exhausted or any(blocked.values())
    decision = "stop" if stop else "needs_repair" if pending else "pass"
    return {
        **blocked,
        "wave": wave,
        "decision": decision,
        "first_round": rates[str(wave)],
        "wave_rates": rates,
        "failed_rate_waves": failed,
        "pending_semantic_codes": sorted(pending),
        "exhausted_semantic_codes": exhausted,
        "recurring_pairs": recurring,
        "activity_coverage": coverage,
        "quota_deficits": [
            {"code": c, "slot": s} for c, s in sorted(required - occupied)
        ],
    }, checks


@dataclass
class ReviewHistory:
    """Verified completed reviews. Activity records are the latest decision per code."""

    judged: pl.DataFrame = field(
        default_factory=lambda: pl.DataFrame(schema=JUDGED_SCHEMA)
    )
    activities: pl.DataFrame = field(
        default_factory=lambda: pl.DataFrame(
            schema={
                "code": pl.String,
                "review_ids": pl.List(pl.String),
                "activity_sha256": pl.String,
            }
        )
    )
    qualifications: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    original_eligible: set = field(default_factory=set)
    sequences: dict = field(default_factory=dict)


_FILES = {
    "review-primary": {"packet.jsonl", "codebook.jsonl"},
    "review-secondary": {"packet.jsonl", "codebook.jsonl"},
    "review-keys": {"key.jsonl"},
    "locked-primary": {"judgments.jsonl"},
    "locked-secondary": {"judgments.jsonl"},
    "review-disagreements": {"packet.jsonl"},
    "review-labels": {"judged.jsonl", "resolutions.jsonl", "audit.json"},
    "qualifications": {"activities.jsonl", "summary.json"},
}


class _Stage:
    """A single screen, with independently verifiable parent bindings for each node."""

    def __init__(self, ledger, name, receipt, digest, prior, *, verify_only=False):
        self.verify_only = verify_only
        self.ledger, self.name, self.screen_receipt, self.prior = (
            ledger,
            name,
            receipt,
            prior,
        )
        self.digests = {"screen": digest}
        self.context = {
            "dispatch": name,
            "screen_sha256": digest,
            "prior_qualification": prior.evidence[-1][1] if prior.evidence else None,
        }

    def validate_role(self, role, identities):
        validate = getattr(self.ledger, "validate_review_role", None)
        if validate:
            validate(self, role, identities)

    def exists(self, node):
        directory = self.ledger.root / node / self.name
        if not directory.exists():
            return False
        if not (directory / "receipt.json").is_file():
            raise ValueError(f"Incomplete review handoff at {directory}")
        return True

    @cached_property
    def generators_by_batch(self):
        generators = {}
        columns = [
            "wave",
            "round",
            "tranche",
            "code",
            "batch_id",
            "batch_sha256",
            "generation_config",
        ]
        opening = self.ledger.opening
        scoped_generators = getattr(opening, "scoped_generators_for", None)
        for identity in self.screened().select(columns).unique().iter_rows():
            wave, round_no, tranche, code, batch, digest, raw = identity
            if (
                scoped_generators
                and (scoped := scoped_generators(*identity)) is not None
            ):
                generators[digest] = scoped
                continue
            if (
                not _BATCH.fullmatch(batch)
                or batch != f"{_dispatch(wave, round_no, tranche)}.{code}"
            ):
                raise ValueError("Invalid generation batch identity in screened rows")
            root = (
                self.ledger.opening.source_roots.get(digest, self.ledger.root)
                if self.ledger.opening
                else self.ledger.root
            )
            directory = root / "responses" / batch
            receipt = json.loads(_verified(directory, "receipt.json", digest))
            settings = receipt.get("generation_config")
            if receipt["batch_id"] != batch or json.loads(raw) != settings:
                raise ValueError(
                    "Screened generation settings differ from the bound response receipt"
                )
            generators[digest] = _generator_ids(settings)
        return generators

    @cached_property
    def generators_by_digest(self):
        eligible = self.screened().filter(
            pl.col("active") & pl.col("mechanically_eligible")
        )
        generators = self.generators_by_batch
        return {
            _text_digest(description): generators[batch]
            for description, batch in eligible.select(
                "description", "batch_sha256"
            ).iter_rows()
        }

    def parents(self, stage):
        if stage.startswith("review-") and stage.split("-")[-1] in PASSES:
            return {}
        if stage.startswith("locked-"):
            names = ["review-" + stage.removeprefix("locked-")]
        elif stage == "review-keys":
            names = ["review-primary", "review-secondary"]
        elif stage == "review-disagreements":
            names = ["review-keys", "locked-primary", "locked-secondary"]
        elif stage == "review-labels":
            names = ["review-disagreements"]
        else:
            names = ["review-labels"]
        return {n: self.digests[n] for n in names}

    def publish(self, stage, files):
        if self.verify_only:
            if self.read(stage) != files:
                raise ValueError(
                    f"Qualification evidence differs from recomputation at {stage}/{self.name}"
                )
            return
        receipt = self.ledger._publish_node(
            f"{stage}/{self.name}",
            {**self.context, "parents": self.parents(stage)},
            files,
        )
        self.digests[stage] = _hash(_json(receipt))

    def read(self, stage):
        directory = self.ledger.root / stage / self.name
        raw = (directory / "receipt.json").read_bytes()
        receipt = json.loads(raw)
        metadata = {k: v for k, v in receipt.items() if k != "files"}
        expected = dict(
            schema_version=1,
            stage=stage,
            prepare_sha256=self.ledger.prepare_sha256,
            **self.context,
            parents=self.parents(stage),
        )
        if metadata != expected or set(receipt["files"]) != _FILES[stage]:
            raise ValueError(
                f"Invalid review lineage or payload inventory at {directory}"
            )
        self.digests[stage] = _hash(raw)
        return {f: _verified(directory, f, d) for f, d in receipt["files"].items()}

    def screened(self):
        raw = _verified(
            self.ledger.root / "screens" / self.name,
            "screened.jsonl",
            self.screen_receipt["files"]["screened.jsonl"],
        )
        return pl.read_ndjson(raw, infer_schema_length=None)


def _labeled_screen(stage):
    frame = stage.screened()
    original = set(stage.prior.original_eligible)
    rec = stage.screen_receipt
    if rec["round"] == 1:
        original.update(
            frame.filter(
                (pl.col("wave") == rec["wave"])
                & (pl.col("round") == 1)
                & pl.col("mechanically_eligible")
            )["example_id"]
        )
    return frame.with_columns(
        pl.col("example_id").is_in(original).alias("initial_eligible")
    )


def _combine(prior, new):
    return _frame([*prior.to_dicts(), *new], JUDGED_SCHEMA)


def _gather(ledger, latest, *, until=None, strict=False):
    history = ledger.opening.review_history() if ledger.opening else ReviewHistory()
    if not latest:
        return history
    name, rec, digest = latest
    chain = []
    while name:
        chain.append((name, rec, digest))
        name = rec["previous_screen"]
        if name:
            digest = rec["parents"][f"screens/{name}"]
            rec = json.loads(
                _verified(ledger.root / "screens" / name, "receipt.json", digest)
            )
    for name, rec, digest in reversed(chain):
        if name == until:
            return history
        if not (ledger.root / "qualifications" / name).is_dir():
            if strict or until:
                raise ValueError(f"Pending qualification for screen {name}")
            break
        stage = _Stage(ledger, name, rec, digest, history, verify_only=True)
        _restore(stage)
    if until:
        raise ValueError("Requested review screen is absent from the verified history")
    return history


def _restore(stage):
    prior = stage.prior
    screen = _labeled_screen(stage)
    _export_packets(stage, screen)
    key, decisions, teams, diff = _lock_both(stage, None)
    locked = stage.read("review-labels")
    resolutions = _load_lines(locked["resolutions.jsonl"])
    plans = _designs(stage, screen)
    judged, handoff = _lock_labels(
        stage, key, decisions, teams, resolutions, screen, plans
    )
    qualified = stage.read("qualifications")
    checks = _load_lines(qualified["activities.jsonl"])
    summary, audited = _finish(
        stage, screen, plans, judged, handoff, checks, key, len(diff)
    )
    prior.judged = judged
    changed = {r["code"] for r in checks}
    prior.activities = _frame(
        [
            {**r, "activity_sha256": stage.digests["qualifications"]}
            if r["code"] in changed
            else r
            for r in audited.iter_rows(named=True)
        ]
    )
    prior.qualifications.append(summary)
    prior.original_eligible.update(
        screen.filter(pl.col("initial_eligible"))["example_id"]
    )
    prior.sequences[stage.name] = stage.screen_receipt["sequence"]
    prior.evidence.append(
        (f"qualifications/{stage.name}/receipt.json", stage.digests["qualifications"])
    )


def read_review_history(ledger, *, require_latest=False):
    """Return verified completed tranches in screen order, including partial-run history."""
    custody = getattr(ledger, "_review_history_context", None)
    with custody() if custody else nullcontext(ledger) as current:
        return _gather(current, current.latest_screen(), strict=require_latest)


def read_pending_review(ledger, name, receipt, digest, prior):
    """Verify the phases completed after the qualified prefix, without advancing admission."""
    stage = _Stage(ledger, name, receipt, digest, prior, verify_only=True)
    present = {node for node in _FILES if stage.exists(node)}
    if not present:
        return {}, {}
    screen = _labeled_screen(stage)
    key = _export_packets(stage, screen, existing_only=True)
    passes = [p for p in PASSES if "locked-" + p in present]
    disputes = "review-disagreements" in present
    labels = "review-labels" in present
    if (disputes and len(passes) != len(PASSES)) or (labels and not disputes):
        raise ValueError("Incomplete pending review phase lineage")

    decisions, diff, resolutions = {}, [], []
    final_outcomes = Counter()
    if len(passes) == len(PASSES):
        key, decisions, teams, diff = _lock_both(
            stage, None, publish_disagreements=disputes
        )
        if labels:
            locked = stage.read("review-labels")
            resolutions = _load_lines(locked["resolutions.jsonl"])
            judged, _ = _lock_labels(
                stage,
                key,
                decisions,
                teams,
                resolutions,
                screen,
                _designs(stage, screen),
            )
            final_outcomes.update(
                judged.filter(pl.col("sequence") == receipt["sequence"])["outcome"]
            )
    elif passes:
        phase = passes[0]
        packet = _load_lines(stage.read("review-" + phase)["packet.jsonl"])
        rows = _load_lines(stage.read("locked-" + phase)["judgments.jsonl"])
        _validate_pass(
            rows, packet, phase, _reference_config(ledger), stage.generators_by_digest
        )
        stage.validate_role("blind review", {_identity(r["reviewer_id"]) for r in rows})
        decisions = {r["review_id"]: r for r in rows}

    codes = dict(screen.select("example_id", "code").iter_rows())
    by_pass = {}
    for phase in passes:
        column = "review_id" if phase == "primary" else "second_review_id"
        outcomes = Counter(
            _outcome(codes[eid], decisions[rid]["assigned_code"])
            for eid, rid in key.select("example_id", column).iter_rows()
            if rid is not None
        )
        by_pass[phase] = {
            "reviewed": sum(outcomes.values()),
            "outcomes": dict(outcomes),
        }
    progress = {
        "dispatch": name,
        "passes": by_pass,
        "disagreements": len(diff),
        "adjudications": len(resolutions),
        "reconciled_outcomes": dict(final_outcomes),
    }
    evidence = {
        f"{node}/{name}/receipt.json": stage.digests[node] for node in sorted(present)
    }
    return progress, evidence


def review_state(ledger, latest):
    history = _gather(ledger, latest)
    if not history.qualifications:
        return ReviewState()
    last = history.qualifications[-1]
    current = latest is None or latest[0] in history.sequences
    code_waves = dict(ledger.manifest.select("code", "wave").iter_rows())
    stopped_waves = set()
    start = ledger.opening.sequence if ledger.opening else 0
    for qualification in history.qualifications:
        if qualification["sequence"] <= start:
            continue
        stopped_waves.update(int(w) for w in qualification["failed_rate_waves"])
        for category in (
            "exhausted_semantic_codes",
            "deferred_semantic_codes",
            "unrepairable_semantic_codes",
        ):
            stopped_waves.update(code_waves[c] for c in qualification.get(category, ()))
    first_stopped_wave = min(stopped_waves, default=None)
    released = 1
    repairs = ()
    if current:
        if last["decision"] == "pass" and first_stopped_wave is None:
            released = max(int(w) for w in last["wave_rates"]) + 1
        repairs = tuple(Repair(**r) for r in last["repairs"])
    exact = (
        history.judged.filter(pl.col("outcome") == "exact")["example_id"]
        if history.judged.height
        else []
    )
    return ReviewState(
        released,
        frozenset(exact),
        repairs,
        tuple(history.evidence),
        first_stopped_wave=first_stopped_wave,
    )


def _stage(ledger, wave, round_no, tranche):
    name = _dispatch(wave, round_no, tranche)
    latest = ledger.latest_screen()
    prior = _gather(ledger, latest, until=name)
    rec, digest = ledger.read_screen_receipt(wave, round_no, tranche)
    return _Stage(ledger, name, rec, digest, prior)


def export_review(ledger, wave, round_no, tranche):
    with ledger._publication_lock():
        stage = _stage(ledger, wave, round_no, tranche)
        _export_packets(stage, stage.screened())


def _export_packets(stage, screen, *, existing_only=False):
    ledger = stage.ledger
    prior = stage.prior.judged
    _joined(screen, prior)
    seed = ledger.config["review_seed"]
    key = build_review_key(
        screen, set(prior["example_id"]) if prior.height else set(), seed=seed
    )
    refs = ledger.references.select("code", "kind", "locator", "text").sort(
        "code", "kind", "locator"
    )
    if set(refs.filter(pl.col("kind") == "definition")["code"]) != set(
        ledger.manifest["code"]
    ):
        raise ValueError("Incomplete reviewer codebook")
    for phase, packet in zip(PASSES, packets(key, screen, seed=seed), strict=True):
        if existing_only and not stage.exists("review-" + phase):
            continue
        stage.publish(
            "review-" + phase,
            {
                "packet.jsonl": _records(packet.to_dicts()),
                "codebook.jsonl": refs.write_ndjson().encode(),
            },
        )
    if not existing_only or stage.exists("review-keys"):
        stage.publish("review-keys", {"key.jsonl": _records(key.to_dicts())})
    return key


def _reference_config(ledger):
    return {
        "reference_codes": set(ledger.manifest["code"]),
        "reference_locators": set(ledger.references["locator"]),
    }


def _identity(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing reviewer identity")
    return value.strip().casefold()


def _valid_fields(row, required):
    optional = {"model_version", "review_config"}
    return (
        required <= row.keys() <= required | optional
        and (
            "model_version" not in row
            or isinstance(row["model_version"], str)
            and row["model_version"].strip()
        )
        and ("review_config" not in row or isinstance(row["review_config"], dict))
    )


def _validate_assignment(row, config):
    code = row["assigned_code"]
    if code is not None and (
        not isinstance(code, str)
        or not re.fullmatch(r"[0-9]{6}", code)
        or code not in config["reference_codes"]
    ):
        raise ValueError(f"Invalid assigned code for {row['review_id']}")
    _assignment(row, config)


def _validate_pass(rows, packet, phase, config, generators):
    expected = {r["review_id"]: _text_digest(r["description"]) for r in packet}
    if (
        len(rows) != len(expected)
        or {r.get("review_id") for r in rows} != expected.keys()
    ):
        raise ValueError(f"Incomplete or foreign {phase} judgments")
    for r in rows:
        if (
            not _valid_fields(r, JUDGMENT)
            or r["review_pass"] != phase
            or r["description_sha256"] != expected[r["review_id"]]
            or r["reference_locator"] not in config["reference_locators"]
        ):
            raise ValueError("Invalid blind pass, reference or description digest")
        if _identity(r["reviewer_id"]) in generators[r["description_sha256"]]:
            raise ValueError("Blind reviewers must be independent of generation")
        _validate_assignment(r, config)


def lock_pass(ledger, wave, round_no, tranche, phase, path):
    with ledger._publication_lock():
        stage = _stage(ledger, wave, round_no, tranche)
        packet = _load_lines(stage.read("review-" + phase)["packet.jsonl"])
        rows = _load_lines(path.read_bytes())
        _validate_pass(
            rows, packet, phase, _reference_config(ledger), stage.generators_by_digest
        )
        stage.validate_role("blind review", {_identity(r["reviewer_id"]) for r in rows})
        other = next(p for p in PASSES if p != phase)
        if stage.exists("locked-" + other):
            stage.read("review-" + other)
            locked = _load_lines(stage.read("locked-" + other)["judgments.jsonl"])
            if {_identity(r["reviewer_id"]) for r in rows} & {
                _identity(r["reviewer_id"]) for r in locked
            }:
                raise ValueError("Passes require independent reviewer identities")
        stage.publish(
            "locked-" + phase,
            {"judgments.jsonl": _records(sorted(rows, key=lambda r: r["review_id"]))},
        )


def _lock_both(stage, path, *, publish_disagreements=True):
    packet = {}
    by_phase = {}
    payloads = {}
    config = _reference_config(stage.ledger)
    external = _load_lines(path.read_bytes()) if path is not None else None
    for phase in PASSES:
        packet[phase] = _load_lines(stage.read("review-" + phase)["packet.jsonl"])
        if external is None:
            by_phase[phase] = _load_lines(
                stage.read("locked-" + phase)["judgments.jsonl"]
            )
        else:
            by_phase[phase] = [r for r in external if r.get("review_pass") == phase]
        _validate_pass(
            by_phase[phase], packet[phase], phase, config, stage.generators_by_digest
        )
        if external is not None:
            locked = "locked-" + phase
            payloads[phase] = {
                "judgments.jsonl": _records(
                    sorted(by_phase[phase], key=lambda r: r["review_id"])
                )
            }
            if stage.exists(locked) and stage.read(locked) != payloads[phase]:
                raise ValueError(
                    f"Conflicting immutable publication at {locked}/{stage.name}"
                )
    if external is not None and len(external) != sum(
        len(rows) for rows in by_phase.values()
    ):
        raise ValueError("Unexpected review pass")
    teams = [{_identity(r["reviewer_id"]) for r in rows} for rows in by_phase.values()]
    stage.validate_role("blind review", teams[0] | teams[1])
    if teams[0] & teams[1]:
        raise ValueError("Passes require independent reviewer identities")
    if external is not None:
        for phase in PASSES:
            stage.publish("locked-" + phase, payloads[phase])
    key = _frame(_load_lines(stage.read("review-keys")["key.jsonl"]), KEY)
    decisions = {r["review_id"]: r for rows in by_phase.values() for r in rows}
    text = {r["review_id"]: r["description"] for r in packet["primary"]}
    diff = []
    for item in key.filter(pl.col("needs_second_review")).iter_rows(named=True):
        a, b = (decisions[item[k]] for k in ("review_id", "second_review_id"))
        if (a["assigned_code"] or None) != (b["assigned_code"] or None):
            fields = ("assigned_code", "rationale", "reference_locator")
            diff.append(
                {
                    "review_id": a["review_id"],
                    "description": text[a["review_id"]],
                    "primary": {f: a[f] for f in fields},
                    "secondary": {f: b[f] for f in fields},
                }
            )
    if publish_disagreements:
        stage.publish("review-disagreements", {"packet.jsonl": _records(diff)})
    return key, decisions, teams[0] | teams[1], diff


def _designs(stage, screen):
    opening = stage.ledger.opening
    plans = dict(opening.plans) if opening else {}
    for wave in sorted(
        set(screen["wave"]) - (set(range(1, opening.wave + 1)) if opening else set())
    ):
        name = _dispatch(wave, 1, "initial")
        directory = stage.ledger.root / "requests" / name
        # The verified screen chain includes the original request for each wave.
        receipt = json.loads((directory / "receipt.json").read_bytes())
        plans.update(
            json.loads(
                _verified(directory, "design.json", receipt["files"]["design.json"])
            )
        )
    return plans


def _audit_handoff(stage, screen, judged, plans, new_ids):
    indexed, reviewed = _joined(screen, judged)
    old = {r["code"]: r for r in stage.prior.activities.to_dicts()}
    eligible = defaultdict(list)
    codes = set()
    fields = (
        "example_id",
        "review_id",
        "description",
        "description_sha256",
        "activity_id",
        "activity_locators",
        "format",
        "slot",
        "alternative_code",
        "distinguishing_fact",
        "contrast_locators",
        "independent_exact",
    )
    request_digest = stage.screen_receipt["parents"][f"requests/{stage.name}"]
    for eid, r in indexed.items():
        if r["request_sha256"] == request_digest or eid in new_ids:
            codes.add(r["code"])
        if (
            eid in reviewed
            and r["active"]
            and r["mechanically_eligible"]
            and reviewed[eid]["outcome"] == "exact"
        ):
            eligible[r["code"]].append({k: reviewed[eid][k] for k in fields})
    for c, check in old.items():
        if {r["review_id"] for r in eligible[c]} != set(
            check["review_ids"] + check["rejected_review_ids"]
        ):
            codes.add(c)
    prior_boundaries = {rid for a in old.values() for rid in a["boundary_review_ids"]}
    opening = stage.ledger.opening
    pairs = _pairs(
        reviewed.values(),
        prior_boundaries,
        continuation_review_ids=opening.fresh_reviews if opening else (),
    )
    fresh_misses = {
        reviewed[e]["review_id"]
        for e in new_ids
        if reviewed[e]["outcome"] == "different_code"
    }
    for pair in pairs:
        if fresh_misses.intersection(pair["wrong_review_ids"]):
            codes.update(pair["affected_codes"])
    return {
        c: {
            "plan": plans[c],
            "rows": sorted(eligible[c], key=lambda r: r["review_id"]),
            "recurring_pairs": [
                p for p in pairs if c in p["affected_codes"] and p["status"] == "open"
            ],
            "prior_audit": old.get(c),
        }
        for c in sorted(codes)
    }


def _lock_labels(stage, key, decisions, teams, resolutions, screen, plans):
    config = _reference_config(stage.ledger)
    for row in resolutions:
        if (
            not _valid_fields(row, RESOLUTION_FIELDS)
            or row["review_id"] not in decisions
        ):
            raise ValueError("Invalid adjudication fields or review ID")
        resolver = _identity(row["resolver_id"])
        digest = decisions[row["review_id"]]["description_sha256"]
        if resolver in teams or resolver in stage.generators_by_digest[digest]:
            raise ValueError(
                "Adjudicators require identities independent of review and generation"
            )
        _validate_assignment(row, config)
    stage.validate_role(
        "adjudication", {_identity(row["resolver_id"]) for row in resolutions}
    )
    assignments = reconcile(
        key,
        _frame(
            [{k: r[k] for k in JUDGMENT_FIELDS} for r in decisions.values()],
            dict.fromkeys(sorted(JUDGMENT_FIELDS), pl.String),
        ),
        _frame(resolutions, dict.fromkeys(sorted(RESOLUTION_FIELDS), pl.String)),
        config,
    )
    source = {r["example_id"]: r for r in screen.iter_rows(named=True)}
    sequence = stage.screen_receipt["sequence"]
    generation = {**stage.prior.sequences, stage.name: sequence}
    evidence_order = {
        path: (stage.prior.sequences[path.split("/")[1]], digest)
        for path, digest in stage.prior.evidence
    }
    dispatched = {}
    for w, n, tranche, sha in (
        screen.select("wave", "round", "tranche", "request_sha256").unique().iter_rows()
    ):
        name = _dispatch(w, n, tranche)
        opening = stage.ledger.opening
        if opening and sha in opening.request_order:
            continue
        request = json.loads(
            _verified(stage.ledger.root / "requests" / name, "receipt.json", sha)
        )
        dispatched[name] = max(
            (
                evidence_order[path][0]
                for path, digest in request["review_evidence"].items()
                if path in evidence_order and evidence_order[path][1] == digest
            ),
            default=0,
        )
    judges = []
    for item in key.iter_rows(named=True):
        rid, sid = item["review_id"], item["second_review_id"]
        row = source[item["example_id"]]
        code = assignments[rid]
        dispatch_name = _dispatch(row["wave"], row["round"], row["tranche"])
        order = (generation.get(dispatch_name), dispatched.get(dispatch_name))
        if stage.ledger.opening:
            order = stage.ledger.opening.request_order.get(row["request_sha256"], order)
        judges.append(
            {
                **item,
                "assigned_code": code,
                "outcome": _outcome(row["code"], code),
                "description_sha256": decisions[rid]["description_sha256"],
                "independent_exact": bool(
                    sid
                    and decisions[rid]["assigned_code"]
                    == decisions[sid]["assigned_code"]
                    == row["code"]
                ),
                "sequence": sequence,
                "generated_sequence": order[0],
                "dispatch_review_sequence": order[1],
            }
        )
    # The receipt for these very rows will supply judgment_sha256 when read downstream.
    working = _combine(
        stage.prior.judged,
        [
            {**r, "judgment_sha256": stage.digests["review-disagreements"]}
            for r in judges
        ],
    )
    handoff = _audit_handoff(
        stage, screen, working, plans, {r["example_id"] for r in judges}
    )
    stage.publish(
        "review-labels",
        {
            "judged.jsonl": _records(judges),
            "resolutions.jsonl": _records(
                sorted(resolutions, key=lambda r: r["review_id"])
            ),
            "audit.json": _json(handoff),
        },
    )
    return _combine(
        stage.prior.judged,
        [{**r, "judgment_sha256": stage.digests["review-labels"]} for r in judges],
    ), handoff


def _id_list(a, key):
    values = a[key]
    if (
        not isinstance(values, list)
        or any(not isinstance(v, str) or not v.strip() for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError(f"Invalid {key} in activity audit")
    return set(values)


def _validate_checks(stage, checks, handoff, screen):
    if len(checks) != len(handoff) or {a.get("code") for a in checks} != handoff.keys():
        raise ValueError(
            "Activity audits must cover exactly the post-label handoff codes"
        )
    refs = _reference_locators(stage.ledger.references)
    generators = defaultdict(set)
    for code, batch in screen.select("code", "batch_sha256").unique().iter_rows():
        generators[code].update(stage.generators_by_batch[batch])
    for a in checks:
        c = a["code"]
        if (
            not _valid_fields(
                {k: v for k, v in a.items() if k != "unsupported_alternatives"}, AUDIT
            )
            or a["independent_of_generation"] is not True
            or _identity(a["auditor_id"]) in generators[c]
        ):
            raise ValueError(
                "Expected independent activity audit and complete evidence fields"
            )
        if (
            not isinstance(a["rationale"], str)
            or not a["rationale"].strip()
            or type(a["diversity_verified"]) is not bool
        ):
            raise ValueError("Missing activity rationale or diversity decision")
        card = handoff[c]
        plan = card["plan"]
        live = {r["review_id"]: r for r in card["rows"]}
        confirmed = _id_list(a, "review_ids")
        rejected = _id_list(a, "rejected_review_ids")
        if confirmed & rejected or confirmed | rejected != live.keys():
            raise ValueError(
                "Every exact row needs a positive or negative activity judgment"
            )
        if _id_list(a, "confirmed_activity_ids") != {
            live[r]["activity_id"] for r in confirmed
        }:
            raise ValueError(
                "Confirmed activities differ from their supporting exact reviews"
            )
        if a["scope_exception"] and (
            a["scope_exception"] != plan.get("scope_exception")
            or not plan.get("scope_exception_locators")
        ):
            raise ValueError("Unverified scope exception")
        boundary = _id_list(a, "boundary_review_ids")
        if not boundary <= confirmed or any(
            not live[r]["independent_exact"] or live[r]["format"] != "close_code"
            for r in boundary
        ):
            raise ValueError(
                "Boundary evidence requires an independently exact close-code review"
            )
        overrides = a["corrective_contrasts"]
        if not isinstance(overrides, list) or len(
            {v["alternative_code"] for v in overrides}
        ) != len(overrides):
            raise ValueError("Expected distinct corrective alternatives")
        for override in overrides:
            if override in plan["contrasts"]:
                continue
            _validate_plan(
                c, {**plan, "contrasts": [override, *plan["contrasts"][1:]]}, *refs
            )
        unsupported = (
            _id_list(a, "unsupported_alternatives")
            if "unsupported_alternatives" in a
            else set()
        )
        alternatives = {
            other for p in card["recurring_pairs"] for other in p["codes"] if other != c
        }
        if (
            not unsupported <= alternatives
            or unsupported & {k["alternative_code"] for k in overrides}
            or any(live[r]["alternative_code"] in unsupported for r in boundary)
        ):
            raise ValueError(
                "Unverified alternatives must name an open pair without confirmed boundary evidence"
            )
        for p in card["recurring_pairs"]:
            other = next(v for v in p["codes"] if v != c)
            if other not in unsupported and not any(
                k["alternative_code"] == other for k in [*overrides, *plan["contrasts"]]
            ):
                raise ValueError(
                    f"{c} needs an eligible cited corrective boundary for {other}"
                )


def _reserved_slots(pairs, free, review_slots):
    """Reserve one compatible witness per resolved code/pair, within three close slots."""
    allocations = defaultdict(lambda: {frozenset()})
    for pair in pairs:
        for code, ids in pair["resolution_review_ids"].items():
            slots = {review_slots[rid] for rid in ids}
            allocations[code].update(
                {
                    used | {slot}
                    for used in allocations[code]
                    for slot in slots
                    if slot not in used
                }
            )
    reserved = defaultdict(set)
    for code, options in allocations.items():
        reserved[code] = set(
            min(options, key=lambda s: (-len(s), len(s & free[code]), sorted(s)))
        )
    return reserved


def _repairs(summary, by_code, plans, review_slots):
    repairs = []
    free = defaultdict(set)
    for d in summary["quota_deficits"]:
        free[d["code"]].add(d["slot"])
        repairs.append(Repair(d["code"], d["slot"], "quota"))
    used = _reserved_slots(summary["recurring_pairs"], free, review_slots)
    for p in summary["recurring_pairs"]:
        boundary = {}
        p["unverified_boundaries"] = {}
        for c in p["affected_codes"]:
            other = next(v for v in p["codes"] if v != c)
            if other in (by_code[c].get("unsupported_alternatives") or []):
                p["unverified_boundaries"][c] = by_code[c]["rationale"]
                continue
            contrasts = [
                *by_code[c]["corrective_contrasts"],
                *plans[c]["contrasts"],
                *by_code[c].get("displaced_contrasts", []),
            ]
            target = next(
                (k for k in contrasts if k["alternative_code"] == other), None
            )
            # An earlier audit can preserve resolved evidence without restating an override.
            if target is None:
                if not p["resolution_review_ids"][c]:
                    raise ValueError(f"Missing corrective boundary for {c}, {other}")
            else:
                boundary[c] = target
            if p["resolution_review_ids"][c]:
                continue
            choices = {23, 24, 25} - used[c]
            if choices:
                slot = min(choices, key=lambda s: (s not in free[c], s))
                used[c].add(slot)
                if target in plans[c]["contrasts"]:
                    repairs.append(
                        Repair(
                            c,
                            slot,
                            "confusion",
                            contrast_index=plans[c]["contrasts"].index(target),
                        )
                    )
                else:
                    repairs.append(Repair(c, slot, "confusion", contrast=target))
        p["boundaries"] = boundary
        p["corrective_action"] = (
            "Exclude mislabels and independently verify a fresh close-code description for each affected intended code."
        )
    for c, a in summary["activity_coverage"].items():
        if a["passes"]:
            continue
        plan = plans[c]
        activities_available = list(plan["activities"])
        represented = by_code[c]["confirmed_activity_ids"]
        activity = next(
            (v for v in activities_available if v not in represented),
            activities_available[-1],
        )
        slot = min(range(1, 23), key=lambda s: (s not in free[c], s))
        repairs.append(Repair(c, slot, "diversity", activity_id=activity))
    return [asdict(r) for r in repairs]


def qualify(
    ledger, wave, round_no, tranche, judgments=None, resolutions=None, activities=None
):
    if activities is not None and resolutions is None:
        raise ValueError("Activity qualification requires locked resolutions")
    with ledger._publication_lock():
        stage = _stage(ledger, wave, round_no, tranche)
        if resolutions is not None and not stage.exists("review-disagreements"):
            raise ValueError(
                "Freeze the disagreement handoff before importing resolutions"
            )
        if activities is not None and not stage.exists("review-labels"):
            raise ValueError(
                "Freeze the post-label activity handoff before importing audits"
            )
        stage.verify_only = resolutions is not None
        key, decisions, teams, diff = _lock_both(stage, judgments)
        if resolutions is None:
            return "review-disagreements"
        screen = _labeled_screen(stage)
        plans = _designs(stage, screen)
        results = _load_lines(resolutions.read_bytes())
        stage.verify_only = activities is not None
        judged, handoff = _lock_labels(
            stage, key, decisions, teams, results, screen, plans
        )
        if activities is None:
            return "review-labels"
        checks = sorted(_load_lines(activities.read_bytes()), key=lambda a: a["code"])
        stage.verify_only = False
        summary, _ = _finish(
            stage, screen, plans, judged, handoff, checks, key, len(diff)
        )
        return summary["decision"]


def _finish(stage, screen, plans, judged, handoff, checks, key, disagreements):
    _validate_checks(stage, checks, handoff, screen)
    stage.validate_role(
        "activity review", {_identity(row["auditor_id"]) for row in checks}
    )
    combined = {r["code"]: r for r in stage.prior.activities.iter_rows(named=True)}
    combined.update({r["code"]: r for r in checks})
    audited = _frame(list(combined.values()))
    summary, repair_audits = _wave_evidence(
        screen,
        judged,
        audited,
        wave=stage.screen_receipt["wave"],
        opening=stage.ledger.opening,
    )
    review_slots = dict(
        judged.select("review_id", "example_id")
        .join(screen.select("example_id", "slot"), on="example_id", validate="1:1")
        .select("review_id", "slot")
        .iter_rows()
    )
    summary["repairs"] = _repairs(summary, repair_audits, plans, review_slots)
    summary.update(
        dispatch=stage.name,
        sequence=stage.screen_receipt["sequence"],
        new_primary_reviews=key.height,
        secondary_reviews=sum(key["needs_second_review"]),
        disagreements=disagreements,
        adjudications=disagreements,
    )
    stage.publish(
        "qualifications",
        {"activities.jsonl": _records(checks), "summary.json": _json(summary)},
    )
    return summary, audited
