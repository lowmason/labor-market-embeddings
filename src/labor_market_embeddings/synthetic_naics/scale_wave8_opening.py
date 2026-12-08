"""Project signed Wave 7 survivor and historical evidence into the Wave 8 ledger."""

import json
from collections import defaultdict

import polars as pl

from . import scale_review as review
from . import scale_wave7_execution as predecessor
from . import scale_wave7_requalification as source
from .cli import _hash, _json
from .review import JUDGMENT_FIELDS, RESOLUTION_FIELDS, reconcile
from .scale_ledger import _dispatch, _generator_ids
from .scale_wave6 import Wave6Opening
from .scale_wave7_requalification_qualification import audit_passes
from .scale_wave8_execution import INITIAL_SHA256, OPENING_NAME

PRIOR_SELECTED = 17_427
PRIOR_GAPS = 73
SCOPED_TRANCHE = "scoped-requalification"
SCOPED_DISPATCH = _dispatch(7, 1, SCOPED_TRANCHE)
SCREEN_FIELDS = (
    "active",
    "mechanically_eligible",
    "normalized_text",
    "rejection_reasons",
    "match_type",
    "match_locator",
)


def _rows(files, name):
    return review._load_lines(files[name])


def _bound_node(run, key, pins):
    return source._receipt_files(run, key, pins[key])[1]


def _ordinary_history(parent):
    """Recover the cumulative attempt snapshot and its pinned review chain."""
    opening = parent.opening
    history = opening.review_history()
    sources = dict(opening.source_roots)
    order = dict(opening.request_order)
    spent = set(opening.spent)
    activities = {r["code"]: r for r in history.activities.to_dicts()}
    judgments = []
    for index, name in enumerate(predecessor.TRANCHES):
        pins = {stage: values[index] for stage, values in source._ROUND_PINS.items()}
        req, _ = source._receipt_files(
            parent.root, f"requests/{name}", pins["requests"]
        )
        rec, files = source._receipt_files(
            parent.root, f"screens/{name}", pins["screens"]
        )
        screen = pl.read_ndjson(files["screened.jsonl"], infer_schema_length=None)
        sequence = rec["sequence"]
        order[pins["requests"]] = (sequence, sequence - 1)
        spent.update((req["round"], code) for code in req["batches"].values())
        for path, digest in rec["parents"].items():
            if path.startswith("responses/"):
                source._receipt_files(parent.root, path, digest)
                sources[digest] = parent.root
        q, files = source._receipt_files(
            parent.root, f"qualifications/{name}", pins["qualifications"]
        )
        label_pin = q["parents"]["review-labels"]
        _, labels = source._receipt_files(
            parent.root, f"review-labels/{name}", label_pin
        )
        judgments.extend(
            {**row, "judgment_sha256": label_pin}
            for row in _rows(labels, "judged.jsonl")
        )
        for row in _rows(files, "activities.jsonl"):
            activities[row["code"]] = {**row, "activity_sha256": pins["qualifications"]}
        history.qualifications.append(json.loads(files["summary.json"]))
        history.sequences[name] = sequence
        if index == 0:
            history.original_eligible.update(
                screen.filter((pl.col("wave") == 7) & pl.col("mechanically_eligible"))[
                    "example_id"
                ]
            )
    history.judged = review._combine(history.judged, judgments)
    return screen, history, activities, order, sources, spent


class _ScopedEvidence:
    """Bind the scoped Plan 13 response, two blind reviews and verified audit."""

    def __init__(self, run, pins, parent, corpus, sequence):
        self.batch = pins["responses"]
        self.request = pins["requests"]
        self.raw = _rows(_bound_node(run, "screen", pins), "screened.jsonl")
        self.requests = _rows(_bound_node(run, "requests", pins), "requests.jsonl")
        rows_by_id = {r["example_id"]: r for r in self.raw}
        responses = _bound_node(run, "responses", pins)
        response = _rows(responses, "responses.jsonl")
        version = json.loads(responses["generation.json"])["model_version"]
        if (
            len(response) != len(self.raw)
            or len(self.requests) != len(self.raw)
            or len(rows_by_id) != len(self.raw)
        ):
            raise ValueError("Scoped Wave 7 attempt inventory changed")
        generators = {r["generator_id"] for r in response}
        if len(generators) != 1:
            raise ValueError("Scoped Wave 7 generator identity changed")
        self.settings = {"generator_id": next(iter(generators))}
        self.identities = _generator_ids(self.settings)
        self.batch_ids = {}
        selected = {r["example_id"]: r for r in corpus.iter_rows(named=True)}
        sectors = dict(parent.manifest.select("code", "sector_code").iter_rows())
        self.projected = []
        for request, answer, row in zip(self.requests, response, self.raw, strict=True):
            code, slot = request["code"], request["slot"]
            eid = _hash(_json([self.request, code, slot]))
            if (
                (code, slot) != (answer["code"], answer["slot"])
                or (code, slot) != (row["code"], row["slot"])
                or row["example_id"] != eid
                or row["batch_sha256"] != self.batch
                or row["model_version"] != version
                or json.loads(row["generation_config"]) != self.settings
                or row["description"] != (answer["description"] or "")
                or row["response_status"]
                != ("generated" if answer["description"] else "generation_error")
            ):
                raise ValueError(
                    "Scoped Wave 7 attempt differs from its signed response"
                )
            batch_id = f"{SCOPED_DISPATCH}.{code}"
            self.batch_ids[batch_id] = code
            row = {
                **row,
                "activity_id": selected.get(eid, row)["activity_id"],
                "activity_locators": row["source_locators"],
                "contrast_locators": row["source_locators"]
                if row["alternative_code"]
                else [],
                "sector_code": sectors[code],
                "origin": OPENING_NAME,
                "attempt": 1,
                "tranche": SCOPED_TRANCHE,
                "batch_id": batch_id,
                "request_sha256": self.request,
            }
            self.projected.append(row)
        self.audits = {
            r["code"]: r
            for r in _rows(_bound_node(run, "activity", pins), "audits.jsonl")
        }
        self.judged = self._judgments(run, pins, sequence, parent)
        self.activity_sha256 = pins["activity"]

    def _judgments(self, run, pins, sequence, parent):
        keys = _rows(_bound_node(run, "review-keys", pins), "key.jsonl")
        key = review._frame(keys, review.KEY)
        labels = [
            row
            for phase in review.PASSES
            for row in _rows(
                _bound_node(run, f"locked-{phase}", pins), "judgments.jsonl"
            )
        ]
        resolutions = _rows(_bound_node(run, "labels", pins), "resolutions.jsonl")
        assignments = reconcile(
            key,
            review._frame(labels, dict.fromkeys(sorted(JUDGMENT_FIELDS), pl.String)),
            review._frame(
                resolutions, dict.fromkeys(sorted(RESOLUTION_FIELDS), pl.String)
            ),
            review._reference_config(parent),
        )
        decisions = {r["review_id"]: r for r in labels}
        screened = {r["example_id"]: r for r in self.projected}
        judged = []
        for item in keys:
            rid, eid = item["review_id"], item["example_id"]
            row = screened[eid]
            assigned = assignments[rid]
            judged.append(
                {
                    **item,
                    "assigned_code": assigned,
                    "outcome": review._outcome(row["code"], assigned),
                    "description_sha256": decisions[rid]["description_sha256"],
                    "judgment_sha256": pins["labels"],
                    "independent_exact": all(
                        decisions[item[k]]["assigned_code"] == row["code"]
                        for k in ("review_id", "second_review_id")
                    ),
                    "sequence": sequence,
                    "generated_sequence": sequence,
                    "dispatch_review_sequence": sequence - 1,
                }
            )
        return judged

    def generators_for(self, wave, round_no, tranche, code, batch, digest, raw):
        if digest != self.batch:
            return None
        if (
            (wave, round_no, tranche) != (7, 1, SCOPED_TRANCHE)
            or self.batch_ids.get(batch) != code
            or json.loads(raw) != self.settings
        ):
            raise ValueError("Invalid historical scoped response identity")
        return self.identities


class Wave8Opening(Wave6Opening):
    """Protect the 17,427 signed survivors and carry all prior synthetic attempts."""

    wave = 7
    bounded_wave = 8

    def __init__(self, parent_root, source_root, passed, *, opening_proof):
        with predecessor.verified_execution(parent_root) as parent:
            self._load(parent, source_root, passed, opening_proof)

    def _load(self, parent, source_root, passed, opening_proof):
        _, survivor = source._receipt_files(
            source_root, "survivor-proposal", passed["survivor_receipt_sha256"]
        )
        self.corpus = pl.read_parquet(survivor["corpus.parquet"])
        self.report = json.loads(survivor["summary.json"])
        self.sequence = self.report["sequence"]
        self.historical_wave_rates = self.report["wave_rates"]
        if (
            self.report["decision"] != "pass"
            or self.corpus.height != PRIOR_SELECTED
            or len(self.report["quota_deficits"]) != PRIOR_GAPS
            or set(self.historical_wave_rates) != set(map(str, range(1, 8)))
            or not all(rate["passes"] for rate in self.historical_wave_rates.values())
        ):
            raise ValueError("Plan 13 opening differs from its signed pass inventory")
        self.prior_opening = parent.opening
        self.original_request = self.prior_opening.original_request
        (
            ordinary,
            self.history,
            audits,
            self.request_order,
            self.source_roots,
            self.spent,
        ) = _ordinary_history(parent)
        self.scoped = _ScopedEvidence(
            source_root,
            passed["qualification_receipts"],
            parent,
            self.corpus,
            self.sequence,
        )
        self.request_order[self.scoped.request] = (self.sequence, self.sequence - 1)
        self.request_order[INITIAL_SHA256] = (self.sequence + 1, self.sequence)
        scoped_frame = review._frame(self.scoped.projected)
        self.screen = pl.concat(
            [
                ordinary,
                scoped_frame.select(c for c in ordinary.columns if c in scoped_frame),
            ],
            how="diagonal_relaxed",
        )
        if (
            self.screen.height
            != self.report["historical_attempts"] + scoped_frame.height
            or not set(self.screen["request_sha256"]) <= self.request_order.keys()
            or not set(ordinary["batch_sha256"]) <= self.source_roots.keys()
        ):
            raise ValueError("Historical synthetic attempt inventory changed")
        self.incumbents = set(self.corpus["example_id"])
        self.retired = set(self.screen["example_id"]) - self.incumbents
        self.screen = self.screen.with_columns(
            pl.col("example_id").is_in(self.incumbents).alias("active")
        )
        self.history.judged = review._combine(self.history.judged, self.scoped.judged)
        _, reviewed = review._joined(self.screen, self.history.judged)
        self.selected_ids = defaultdict(set)
        self._verify_selection(reviewed)
        self.plans = {**self.prior_opening.plans, **parent.read_requests(7, 1)[0]}
        self._project_activities(audits, reviewed, parent.references, opening_proof[1])
        self.history.evidence = [opening_proof]
        self.history.sequences[OPENING_NAME] = self.sequence
        self.history.qualifications.append({**self.report, "dispatch": OPENING_NAME})

    def _verify_selection(self, reviewed):
        binding = (
            "code",
            "slot",
            "format",
            "description",
            "activity_id",
            "source_locators",
            "alternative_code",
            "distinguishing_fact",
            "model_version",
            "prompt_revision",
            "generation_config",
            "batch_sha256",
            "judgment_sha256",
        )
        for row in self.corpus.iter_rows(named=True):
            eid = row["example_id"]
            evidence = reviewed.get(eid, {})
            if (
                not evidence.get("mechanically_eligible")
                or evidence.get("outcome") != "exact"
                or any(evidence.get(field) != row[field] for field in binding)
            ):
                raise ValueError(
                    f"Missing signed evidence for a Wave 7 survivor in {row['code']}"
                )
            self.selected_ids[row["code"]].add(eid)

    def _project_activities(self, ordinary, reviewed, references, pass_sha):
        signed = self.report["activity_coverage"]
        if set(ordinary) != set(signed) or set(signed) != set(self.selected_ids):
            raise ValueError("Signed Wave 7 activity audit inventory changed")
        bounds = {
            rid
            for pair in self.report["recurring_pairs"]
            for ids in pair["resolution_review_ids"].values()
            for rid in ids
        }
        self.fresh_reviews = self.prior_opening.fresh_reviews | bounds
        definitions = defaultdict(list)
        for code, locator in (
            references.filter(pl.col("kind") == "definition")
            .select("code", "locator")
            .iter_rows()
        ):
            definitions[code].append(locator)
        scoped_rows = {r["example_id"]: r for r in self.scoped.projected}
        projected = []
        for code, old in ordinary.items():
            coverage = signed[code]
            evidence = [reviewed[eid] for eid in self.selected_ids[code]]
            review_ids = {row["review_id"] for row in evidence}
            activities = {row["activity_id"] for row in evidence}
            scope = coverage["scope_exception"]
            if (
                coverage["passes"] is not True
                or not activities <= set(coverage["confirmed_activity_ids"])
                or len(activities) < (1 if scope else 2)
                or (scope and not definitions[code])
            ):
                raise ValueError(f"Missing signed Wave 7 activity coverage for {code}")
            audit = {**old}
            if code in source.CODES:
                plan = self.plans[code]
                self.plans[code] = {
                    **plan,
                    "activities": dict(plan["activities"]),
                    "activity_locators": dict(plan["activity_locators"]),
                }
                if scope:
                    self.plans[code].update(
                        scope_exception=scope,
                        scope_exception_locators=definitions[code],
                    )
                for row in evidence:
                    if row["request_sha256"] != self.scoped.request:
                        continue
                    scoped_audit = self.scoped.audits[code]
                    if not audit_passes(row, scoped_audit):
                        raise ValueError(
                            f"Missing signed scoped activity decision for {code}"
                        )
                    scoped_row = scoped_rows[row["example_id"]]
                    activity = scoped_row["activity_id"]
                    self.plans[code]["activities"].setdefault(
                        activity, scoped_row["activity"]
                    )
                    self.plans[code]["activity_locators"].setdefault(
                        activity, scoped_row["activity_locators"]
                    )
                    audit["auditor_id"] = scoped_audit["auditor_id"]
                    audit["activity_sha256"] = self.scoped.activity_sha256
                audit["rationale"] = (
                    "Verified in the signed Wave 7 survivor qualification."
                )
                audit["audit_provenance"] = {
                    "basis": "signed Plan 13 survivor qualification",
                    "authority_sha256": pass_sha,
                    "source_activity_sha256": old["activity_sha256"],
                }
            audit.update(
                diversity_verified=True,
                scope_exception=scope,
                review_ids=sorted(review_ids),
                rejected_review_ids=[],
                confirmed_activity_ids=sorted(activities),
                boundary_review_ids=sorted(
                    review_ids & (bounds | set(old["boundary_review_ids"]))
                ),
            )
            projected.append(audit)
        self.history.activities = review._frame(projected)
        pairs = review._pairs(
            reviewed.values(), bounds, continuation_review_ids=self.fresh_reviews
        )
        if pairs != self.report["recurring_pairs"] or any(
            p["status"] != "resolved" for p in pairs
        ):
            raise ValueError("Plan 13 recurring-pair evidence changed")

    def screen_candidates(self, candidates, references, confirmed_ids):
        screened = super().screen_candidates(candidates, references, confirmed_ids)
        # Keep the signed historical dispositions except where a new wave
        # introduces a cross-code collision and invalidates the earlier slot.
        wave_collisions = screened.filter(
            (pl.col("wave") == self.bounded_wave)
            & pl.col("rejection_reasons").list.contains("cross_code_collision")
        )["normalized_text"].unique()
        previous = self.screen.select("example_id", *SCREEN_FIELDS)
        result = screened.join(
            previous,
            on="example_id",
            how="left",
            suffix="_historical",
            maintain_order="left",
        )
        historical = pl.col("active_historical").is_not_null() & ~pl.col(
            "normalized_text"
        ).is_in(wave_collisions.implode())
        return result.with_columns(
            pl.when(historical)
            .then(pl.col(f"{key}_historical"))
            .otherwise(pl.col(key))
            .alias(key)
            for key in SCREEN_FIELDS
        ).select(screened.columns)

    def check_coverage(self, code, coverage, selected):
        if code not in self.selected_ids:
            return
        self.prior_opening.check_coverage(code, coverage, selected)
        coverage["passes"] &= (
            coverage["scope_exception"]
            == self.report["activity_coverage"][code]["scope_exception"]
        )

    def scoped_generators_for(self, *identity):
        return self.scoped.generators_for(*identity)
