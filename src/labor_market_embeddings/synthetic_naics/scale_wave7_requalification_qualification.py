"""Lock and replay the one approved post-stop Wave 7 qualification tranche."""

import io
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_review as review
from . import scale_wave7_requalification as source
from .cli import _hash, _json, _publish
from .review import JUDGMENT_FIELDS, RESOLUTION_FIELDS, packets, reconcile
from .scale_release import CORPUS_SCHEMA, coverage_report
from .scale_resume import _owned_bytes
from .screen import normalize, screen_candidates

PREFLIGHT_SHA256 = "314506d3ea0f2c5975ebc62e36d730c3621153eab1397a4afbe84f2674ca1952"


def verify_preflight(design_path):
    directory = Path(design_path).resolve().parent
    preflight = json.loads(_owned_bytes(directory, "preflight.json", PREFLIGHT_SHA256))
    for name, digest in preflight["evidence"].items():
        _owned_bytes(directory.parent.parent, name, digest)
    return preflight


def audit_passes(request, audit):
    return (
        audit["primary_work_confirmed"] is True
        and audit["substantive_contrast"] is True
        and audit["contrast_basis"] == "primary_work"
        and (request["code"] != "562219" or audit["boundary_confirmed"] is True)
    )


def _index(rows, keys):
    result = {tuple(r[k] for k in keys): r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Duplicate evidence identity")
    return result


def _publish_node(run, name, files, parents, *, existing_only=False):
    receipt = _json(
        {
            "stage": name,
            "parents": parents,
            "files": {k: _hash(v) for k, v in files.items()},
        }
    )
    dest = source._owned_path(run, name)
    if existing_only or dest.exists():
        source._receipt_files(run, name, _hash(receipt))
        return _hash(receipt)
    with TemporaryDirectory(dir=run) as temporary:
        path = Path(temporary) / name
        path.mkdir()
        for filename, data in {**files, "receipt.json": receipt}.items():
            (path / filename).write_bytes(data)
        _publish(path, dest)
        source._receipt_files(run, name, _hash(receipt))
    return _hash(receipt)


def _response_rows(requests, responses, generator):
    responses = _index(responses, ["code", "slot"])
    if set(responses) != {(r["code"], r["slot"]) for r in requests}:
        raise ValueError("Exactly one response required per signed request")
    rows = []
    for request in requests:
        row = responses[request["code"], request["slot"]]
        if (
            set(row) != {"code", "slot", "generator_id", "description", "error"}
            or row["generator_id"] != generator
            or type(row["slot"]) is not int
            or sum(v is None for v in (row["description"], row["error"])) != 1
            or not isinstance(
                value := next(
                    v for v in (row["description"], row["error"]) if v is not None
                ),
                str,
            )
            or not value.strip()
        ):
            raise ValueError("Invalid scoped generator response or failure")
        rows.append(row)
    return rows


class Qualification:
    """A run bound to frozen design, historical attempts, and eligible references."""

    _verify_only = False

    def __init__(self, parent, run, design_path):
        self.root = Path(parent).absolute()
        self.run = Path(run).absolute()
        self.design_path = Path(design_path).absolute()
        verify_preflight(self.design_path)
        raw, self.source = source.freeze_request_context(
            parent, run, self.design_path, source.DESIGN_SHA256, existing_only=True
        )
        self.requests = review._load_lines(raw)
        self.design = json.loads(
            _owned_bytes(
                self.design_path.parent, self.design_path.name, source.DESIGN_SHA256
            )
        )
        self.contributors = {
            review._identity(x)
            for x in (
                self.design["designer_id"],
                self.design["generator_id"],
                *(r["reviewer_id"] for r in self.design["records"]),
            )
        }
        self.request_digest = _hash((self.run / "requests/receipt.json").read_bytes())
        self.ledger = self.source.ledger
        self.refs = self.ledger.references.select(
            "code", "kind", "locator", "text"
        ).sort("code", "kind", "locator")
        self.config = review._reference_config(self.ledger)
        self.history = self.ledger.opening.history.judged.to_dicts()
        self.prior = {}
        for idx, tranche in enumerate(source.execution.TRANCHES):
            _, payload = source._receipt_files(
                self.root, f"screens/{tranche}", source._ROUND_PINS["screens"][idx]
            )
            merge_history(self.prior, review._load_lines(payload["screened.jsonl"]))
            receipt, payload = source._receipt_files(
                self.root,
                f"qualifications/{tranche}",
                source._ROUND_PINS["qualifications"][idx],
            )
            self.stop = json.loads(payload["summary.json"])
            _, labels = source._receipt_files(
                self.root,
                f"review-labels/{tranche}",
                receipt["parents"]["review-labels"],
            )
            self.history.extend(review._load_lines(labels["judged.jsonl"]))
        self.corpus = pl.read_parquet(
            _owned_bytes(
                self.root,
                f"releases/{source._RELEASE}/corpus.parquet",
                "c29bf8455a95713ce23ba39927bc32e5a6a482da3c6b5d8c9c10682b53e1eb8c",
            )
        )
        self.nodes = {"requests": self.request_digest}

    def _lock(self, node, files, parents):
        for parent in parents:
            source._receipt_files(self.run, parent, self.nodes[parent])
        digest = _publish_node(
            self.run,
            node,
            files,
            {p: self.nodes[p] for p in parents},
            existing_only=self._verify_only or node in self.nodes,
        )
        self.nodes[node] = digest
        return digest

    def prepare_reviews(self, responses, *, model_version):
        """Lock response rows and return the two separate blinded packet directories."""
        if not isinstance(model_version, str) or not model_version.strip():
            raise ValueError("Missing generator model provenance")
        rows = _response_rows(self.requests, responses, self.design["generator_id"])
        batch = self._lock(
            "responses",
            {
                "responses.jsonl": review._records(rows),
                "generation.json": _json(
                    {
                        "model_version": model_version,
                        "preflight_sha256": PREFLIGHT_SHA256,
                    }
                ),
            },
            ["requests"],
        )
        attempts = []
        for request, response in zip(self.requests, rows, strict=True):
            eid = _hash(_json([self.request_digest, request["code"], request["slot"]]))
            if (eid,) in self.prior:
                raise ValueError("Historical identity collision")
            attempts.append(
                {
                    **request,
                    "description": response["description"] or "",
                    "response_status": "generated"
                    if response["description"]
                    else "generation_error",
                    "round": 1,
                    "active": True,
                    "example_id": eid,
                    "activity_id": f"{request['code']}-plan13",
                    "wave": 7,
                    "batch_sha256": batch,
                    "prompt_revision": "wave7-requalification-plan13",
                    "model_version": model_version,
                    "generation_config": json.dumps(
                        {"generator_id": response["generator_id"]}, sort_keys=True
                    ),
                    "provenance": "synthetic",
                }
            )
        screened = screen_candidates(
            pl.DataFrame(attempts, infer_schema_length=None), self.refs
        )
        used = {
            normalize(r["description"])
            for r in [*self.prior.values(), *self.corpus.to_dicts()]
        }
        self.new = screened.with_columns(
            pl.when(
                pl.col("normalized_text").is_in(used)
                & (pl.col("normalized_text") != "")
            )
            .then(
                pl.col("rejection_reasons").list.concat(
                    pl.lit(["historical_duplicate"])
                )
            )
            .otherwise(pl.col("rejection_reasons"))
            .alias("rejection_reasons")
        ).with_columns(
            (pl.col("rejection_reasons").list.len() == 0).alias("mechanically_eligible")
        )
        self._lock(
            "screen",
            {"screened.jsonl": review._records(self.new.to_dicts())},
            ["responses"],
        )
        seed = self.ledger.config["review_seed"]
        self.key = review.build_review_key(self.new, set(), seed=seed)
        if not all(self.key["needs_second_review"]):
            raise ValueError(
                "Both blind passes required for every eligible description"
            )
        self.packet = {}
        for phase, frame in zip(
            review.PASSES, packets(self.key, self.new, seed=seed), strict=True
        ):
            self.packet[phase] = frame.to_dicts()
            self._lock(
                "review-" + phase,
                {
                    "packet.jsonl": review._records(self.packet[phase]),
                    "codebook.jsonl": self.refs.write_ndjson().encode(),
                },
                ["screen"],
            )
        self._lock(
            "review-keys",
            {"key.jsonl": review._records(self.key.to_dicts())},
            ["screen"],
        )
        return {p: self.run / ("review-" + p) for p in review.PASSES}

    def review_disagreements(self, primary, secondary):
        """Seal both blind decisions and expose only disputed assignments."""
        judgments = []
        self.excluded = self.contributors.copy()
        for phase, rows in zip(review.PASSES, (primary, secondary), strict=True):
            excluded = defaultdict(lambda: self.excluded)
            review._validate_pass(
                rows, self.packet[phase], phase, self.config, excluded
            )
            self.excluded.update(review._identity(r["reviewer_id"]) for r in rows)
            self._lock(
                "locked-" + phase,
                {
                    "judgments.jsonl": review._records(
                        sorted(rows, key=lambda r: r["review_id"])
                    )
                },
                ["review-" + phase],
            )
            judgments.extend(rows)
        self.decisions = {r["review_id"]: r for r in judgments}
        descriptions = {
            r["review_id"]: r["description"] for r in self.packet["primary"]
        }
        disputes = []
        for key in self.key.to_dicts():
            rid = key["review_id"]
            first, second = (
                self.decisions[key[k]] for k in ("review_id", "second_review_id")
            )
            if first["assigned_code"] != second["assigned_code"]:
                disputes.append(
                    {
                        "review_id": rid,
                        "description": descriptions[rid],
                        "primary_assignment": first["assigned_code"],
                        "primary_rationale": first["rationale"],
                        "secondary_assignment": second["assigned_code"],
                        "secondary_rationale": second["rationale"],
                    }
                )
        self._lock(
            "disagreements",
            {"packet.jsonl": review._records(disputes)},
            ["locked-primary", "locked-secondary", "review-keys"],
        )
        return disputes

    def lock_reviews(self, primary, secondary, resolutions=()):
        self.review_disagreements(primary, secondary)
        judgments = list(self.decisions.values())
        for row in resolutions:
            if not review._valid_fields(row, RESOLUTION_FIELDS):
                raise ValueError("Unexpected adjudication fields")
            review._validate_assignment(row, self.config)
            if review._identity(row["resolver_id"]) in self.excluded:
                raise ValueError("Independent adjudicator required")
        self.excluded.update(review._identity(r["resolver_id"]) for r in resolutions)
        labels = pl.DataFrame(
            [{k: r[k] for k in JUDGMENT_FIELDS} for r in judgments],
            schema=dict.fromkeys(sorted(JUDGMENT_FIELDS), pl.String),
        )
        self.adjudications = len(resolutions)
        resolution_frame = pl.DataFrame(
            [{k: r[k] for k in RESOLUTION_FIELDS} for r in resolutions],
            schema=dict.fromkeys(sorted(RESOLUTION_FIELDS), pl.String),
        )
        self.assignments = reconcile(self.key, labels, resolution_frame, self.config)
        self.decisions = {r["review_id"]: r for r in judgments}
        self._lock(
            "labels",
            {
                "resolutions.jsonl": review._records(
                    sorted(resolutions, key=lambda r: r["review_id"])
                )
            },
            ["disagreements"],
        )
        return self.activity_packet()

    def activity_packet(self):
        """Bind the independent activity check to the reviewed synthetic evidence."""
        items = []
        for row in self.new.filter(pl.col("mechanically_eligible")).to_dicts():
            witnesses = self.corpus.filter(
                pl.col("example_id").is_in(row["witness_ids"])
            )
            items.append(
                {
                    k: row[k]
                    for k in (
                        "code",
                        "slot",
                        "description",
                        "source_locators",
                        "distinguishing_fact",
                        "alternative_code",
                    )
                }
                | {
                    "description_sha256": review._text_digest(row["description"]),
                    "incumbent_descriptions": witnesses.select(
                        "example_id", "description"
                    ).to_dicts(),
                }
            )
        self._lock(
            "review-activity",
            {"packet.jsonl": review._records(items)},
            ["labels", "screen", "requests"],
        )
        return self.run / "review-activity"

    def replay(self):
        """Rebuild every stage from its immutable inputs and verify published bytes."""

        self._verify_only = True
        try:
            return self._replay_existing()
        finally:
            self._verify_only = False

    def _replay_existing(self):
        def raw(node, filename):
            return source._owned_path(self.run, f"{node}/{filename}").read_bytes()

        def rows(node, filename):
            return review._load_lines(raw(node, filename))

        self.prepare_reviews(
            rows("responses", "responses.jsonl"),
            model_version=json.loads(raw("responses", "generation.json"))[
                "model_version"
            ],
        )
        self.lock_reviews(
            rows("locked-primary", "judgments.jsonl"),
            rows("locked-secondary", "judgments.jsonl"),
            rows("labels", "resolutions.jsonl"),
        )
        return self.finish(rows("activity", "audits.jsonl"))

    def finish(self, audits):
        """Recompute all pairs and freeze the cumulative provisional selection."""
        by_slot = _index(audits, ["code", "slot"])
        eligible = self.new.filter(pl.col("mechanically_eligible")).to_dicts()
        if set(by_slot) != {(r["code"], r["slot"]) for r in eligible}:
            raise ValueError("Activity audit must cover every eligible row")
        keys = {r["example_id"]: r for r in self.key.to_dicts()}
        for row in eligible:
            audit = by_slot[row["code"], row["slot"]]
            if (
                set(audit)
                != {
                    "code",
                    "slot",
                    "description_sha256",
                    "auditor_id",
                    "primary_work_confirmed",
                    "substantive_contrast",
                    "boundary_confirmed",
                    "contrast_basis",
                    "rationale",
                    "reference_locator",
                }
                or review._identity(audit["auditor_id"]) in self.excluded
                or audit["reference_locator"]
                not in set(row["source_locators"])
                & set(self.refs.filter(pl.col("code") == row["code"])["locator"])
                or not isinstance(audit["rationale"], str)
                or not audit["rationale"].strip()
                or audit["description_sha256"]
                != review._text_digest(row["description"])
                or audit["contrast_basis"]
                not in {"primary_work", "assortment", "channel", "other"}
                or any(
                    type(audit[k]) is not bool
                    for k in (
                        "primary_work_confirmed",
                        "substantive_contrast",
                        "boundary_confirmed",
                    )
                )
            ):
                raise ValueError(
                    "Invalid activity audit identity, citation or packet binding"
                )
        digest = self._lock(
            "activity",
            {"audits.jsonl": review._records(sorted(audits, key=lambda r: r["code"]))},
            ["review-activity"],
        )
        selected = _index(self.corpus.to_dicts(), ["code", "slot"])
        row_history = []
        for label in self.history:
            original = self.prior[label["example_id"],]
            if review._text_digest(original["description"]) != label[
                "description_sha256"
            ] or label["outcome"] != review._outcome(
                original["code"], label["assigned_code"]
            ):
                raise ValueError("Historical identity differs across verified receipts")
            row_history.append({**original, **label})
        _index(row_history, ["example_id"])
        _index(row_history, ["review_id"])
        prior_pairs = self.stop["recurring_pairs"]
        bounds = {
            rid
            for p in prior_pairs
            for group in p["resolution_review_ids"].values()
            for rid in group
        }
        failed = {
            r["code"]
            for r in self.new.filter(~pl.col("mechanically_eligible")).to_dicts()
        }
        admitted = {}
        for row in eligible:
            code, slot = row["code"], row["slot"]
            key = keys[row["example_id"]]
            rid = key["review_id"]
            assigned = self.assignments[rid]
            audit = by_slot[code, slot]
            both = all(
                self.decisions[key[k]]["assigned_code"] == code
                for k in ("review_id", "second_review_id")
            )
            reviewed = {
                **row,
                **key,
                "assigned_code": assigned,
                "outcome": review._outcome(code, assigned),
                "independent_exact": both,
                "sequence": 28,
                "generated_sequence": 28,
                "dispatch_review_sequence": 27,
            }
            row_history.append(reviewed)
            if (
                assigned != code
                or not audit_passes(row, audit)
                or (code == "562219" and not both)
            ):
                failed.add(code)
                continue
            old = selected.get((code, slot))
            if (old["example_id"] if old else None) != row["incumbent_example_id"] or (
                old and old["example_id"] in self.source.protected
            ):
                failed.add(code)
                continue
            if code == "562219":
                bounds.add(rid)
                witness = next(
                    r
                    for r in selected.values()
                    if r["example_id"] in row["witness_ids"]
                )
                row["activity_id"] = witness["activity_id"]
            candidate = {
                **row,
                "activity_sha256": digest,
                "judgment_sha256": self.nodes["labels"],
            }
            selected[code, slot] = {k: candidate[k] for k in CORPUS_SCHEMA}
            admitted[code] = row["activity_id"]
        survivors = {r["example_id"] for r in selected.values()}
        for original in self.corpus.iter_rows(named=True):
            if (
                original["example_id"] in self.source.protected
                and selected.get((original["code"], original["slot"])) != original
            ):
                failed.add(original["code"])
        for r in row_history:
            r["active"] = r["example_id"] in survivors
        pairs = global_pairs(row_history, bounds)
        if {tuple(p["codes"]) for p in pairs} != {
            tuple(p["codes"]) for p in prior_pairs
        }:
            failed.update(
                code
                for pair in [*pairs, *prior_pairs]
                for code in pair["affected_codes"]
            )
        for pair in pairs:
            if pair["status"] != "resolved":
                failed.update(pair["affected_codes"])
        if any(r["outcome"] != "exact" and r["active"] for r in row_history):
            raise ValueError("Historical mislabel selected")
        by_id = {r["example_id"]: r for r in selected.values()}
        activity = {k: dict(v) for k, v in self.stop["activity_coverage"].items()}
        for record in self.design["records"]:
            code = record["code"]
            passed = surviving_design_evidence(record, survivors) and (
                record["disposition"] == "scope_exception" or code in admitted
            )
            audited_witnesses = sorted(
                set(record["witness_ids"]) & by_id.keys() & self.source.audited[code]
            )
            passed &= bool(audited_witnesses)
            if record["disposition"] == "second_activity":
                passed &= any(
                    by_id[eid]["activity_id"] != admitted.get(code)
                    for eid in audited_witnesses
                )
            if not passed:
                failed.add(code)
            check = activity[code]
            check["passes"] = passed
            if record["disposition"] == "scope_exception":
                check["scope_exception"] = record["distinguishing_fact"]
            if code in admitted:
                check["confirmed_activity_ids"] = sorted(
                    set(check["confirmed_activity_ids"]) | {admitted[code]}
                )
        corpus = pl.DataFrame(list(selected.values()), schema=CORPUS_SCHEMA).sort(
            "code", "slot"
        )
        summary = {
            **self.stop,
            "sequence": 28,
            "dispatch": "wave7-scoped-requalification",
            "activity_coverage": activity,
            "recurring_pairs": pairs,
            "decision": "hold" if failed else "pass",
            "pending_semantic_codes": sorted(failed),
            "exhausted_semantic_codes": sorted(failed),
            "resolution_examples": {
                r["review_id"]: r["example_id"]
                for r in row_history
                if r["review_id"] in bounds
            },
            "ordinary_repair_rounds_spent": 2,
            "followup_attempts": 0,
            "original_decision": "stop",
            "new_primary_reviews": self.key.height,
            "secondary_reviews": self.key.height,
            "disagreements": self.adjudications,
            "adjudications": self.adjudications,
            "historical_attempts": len(self.prior),
            "tranche_counts": {
                "attempted": self.new.height,
                "generated": int((self.new["response_status"] == "generated").sum()),
                "eligible": len(eligible),
                "exact": sum(
                    self.assignments[keys[r["example_id"]]["review_id"]] == r["code"]
                    for r in eligible
                ),
                "admitted": len(admitted),
            },
            "repairs": [],
        }
        summary["quota_deficits"] = [
            {"code": code, "slot": slot}
            for code in sorted(set(corpus["code"]))
            for slot in sorted(source.SLOT_FORMAT)
            if (code, slot) not in selected
        ]
        manifest = self.ledger.manifest.filter(
            pl.col("code").is_in(set(corpus["code"]))
        )
        report = coverage_report(corpus, manifest, [summary], None)
        if {
            "row_evidence",
            "unique_queries",
            "activity_coverage",
            "confusion_resolution",
        } & set(report["blocking_gates"]):
            summary["decision"] = "hold"
            report = coverage_report(corpus, manifest, [summary], None)
        report = coverage_report(corpus, self.ledger.manifest, [summary], None)
        buffer = io.BytesIO()
        corpus.write_parquet(buffer)
        self._lock(
            "proposal",
            {
                "corpus.parquet": buffer.getvalue(),
                "summary.json": _json(summary),
                "coverage.json": _json(report),
            },
            ["activity", "labels", "screen", "requests"],
        )
        return corpus, summary, report


def surviving_design_evidence(record, survivors):
    """Signed witnesses and cited eligible scope must survive the proposed exchange."""
    return bool(record["source_locators"] and set(record["witness_ids"]) & survivors)


def global_pairs(rows, bounds):
    return review._pairs(rows, bounds, continuation_review_ids=bounds)


def merge_history(history, rows):
    """Accept a later disposition only for the same immutable synthetic attempt."""
    for key, row in _index(rows, ["example_id"]).items():
        old = history.get(key)
        if old and any(
            old.get(k) != row.get(k)
            for k in (
                "description",
                "slot",
                "format",
                "code",
                "batch_sha256",
                "request_sha256",
                "response_status",
                "activity_id",
            )
        ):
            raise ValueError("Historical attempt identity changed across screens")
        history[key] = row
    return history
