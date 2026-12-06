"""Select a local synthetic corpus and verify counts-only Census comparison evidence."""

import argparse
import ast
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from .cli import _hash, _json, _verified
from .generate import FORMATS
from .scale_ledger import _counts, screen_snapshot
from .scale_review import _joined, _pairs, read_pending_review, read_review_history
from .screen import METHOD, comparison_receipt, normalize

CODE_COUNT = 1012
QUOTAS = {fmt: n for fmt, n, _ in FORMATS}
SLOT_FORMAT = {
    slot: fmt
    for slot, fmt in enumerate((fmt for fmt, n, _ in FORMATS for _ in range(n)), 1)
}
ROLE_COUNTS = {"validation": 4042, "test": 3013}
ROLE_SHA256 = "05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a"
# Byte fingerprints of the incumbent preprocessed files used by the isolated audit.
INPUT_SHA256 = {
    "naics_descriptions.parquet": "fe8c54e36efb7470e46122c0071e16c03c3dba1c909073c84c91ec998a0fdc36",
    "naics_index_roles.parquet": "b5a1221b6a8a3413a9d8126b7e40b5c04cebbd2f900ae2dc62801dda58c993b3",
    "naics_redirections.parquet": "69b455212583f7db5992e4d4cc65c871aa785118b1309a798f4d5d77564b9149",
    "index_roles.csv": ROLE_SHA256,
}
CORPUS_SCHEMA = {
    "example_id": pl.String,
    "code": pl.String,
    "description": pl.String,
    "format": pl.String,
    "slot": pl.Int64,
    "activity_id": pl.String,
    "source_locators": pl.List(pl.String),
    "alternative_code": pl.String,
    "distinguishing_fact": pl.String,
    "prompt_revision": pl.String,
    "model_version": pl.String,
    "generation_config": pl.String,
    "batch_sha256": pl.String,
    "judgment_sha256": pl.String,
    "activity_sha256": pl.String,
    "provenance": pl.String,
}
_DIGEST = re.compile("[a-f0-9]{64}")


def _digest(value):
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def _manifest_codes(manifest):
    codes = manifest["code"].to_list()
    if len(codes) != len(set(codes)) or any(
        not isinstance(c, str) or not re.fullmatch("[0-9]{6}", c) for c in codes
    ):
        raise ValueError("Manifest requires distinct six-digit codes")
    return set(codes)


def _valid_metadata(row):
    text_fields = (
        "example_id",
        "description",
        "activity_id",
        "prompt_revision",
        "model_version",
        "generation_config",
    )
    return (
        all(isinstance(row.get(k), str) and row[k].strip() for k in text_fields)
        and all(
            _digest(row.get(k))
            for k in ("batch_sha256", "judgment_sha256", "activity_sha256")
        )
        and bool(row["source_locators"])
        and all(isinstance(loc, str) and loc.strip() for loc in row["source_locators"])
        and row.get("provenance") == "synthetic"
        and (
            row["format"] != "close_code"
            or (
                isinstance(row["alternative_code"], str)
                and re.fullmatch("[0-9]{6}", row["alternative_code"])
                and row["alternative_code"] != row["code"]
                and bool(row["distinguishing_fact"])
            )
        )
    )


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


def select_corpus(
    screened: pl.DataFrame,
    judged: pl.DataFrame,
    activities: pl.DataFrame,
    manifest: pl.DataFrame,
    *,
    recurring_pairs=None,
) -> pl.DataFrame:
    """Select current exact, activity-confirmed rows using the verified review prefix."""
    codes = _manifest_codes(manifest)
    _, reviewed = _joined(screened, judged)
    audits = {a["code"]: a for a in activities.iter_rows(named=True)}
    if len(audits) != activities.height or not audits.keys() <= codes:
        raise ValueError("Invalid activity audit code coverage")
    confirmed = {c: set(a["review_ids"]) for c, a in audits.items()}
    boundaries = {rid for a in audits.values() for rid in a["boundary_review_ids"]}
    if recurring_pairs is None:
        recurring_pairs = _pairs(reviewed.values(), boundaries)
    groups = defaultdict(list)
    normalized = set()
    for r in screened.iter_rows(named=True):
        if r["active"] and r["mechanically_eligible"]:
            norm = normalize(r["description"])
            if not norm or r["normalized_text"] != norm or norm in normalized:
                raise ValueError("Invalid global normalized eligibility")
            normalized.add(norm)
    for r in reviewed.values():
        c = r["code"]
        if not (
            r["active"]
            and r["mechanically_eligible"]
            and r["outcome"] == "exact"
            and c in audits
            and r["review_id"] in confirmed[c]
        ):
            continue
        a = audits[c]
        if not (
            a["independent_of_generation"] is True
            and r["activity_id"] in a["confirmed_activity_ids"]
        ):
            continue
        row = {**r, "activity_sha256": a["activity_sha256"], "provenance": "synthetic"}
        if SLOT_FORMAT.get(r["slot"]) != r["format"] or not _valid_metadata(row):
            raise ValueError(f"Invalid quota slot or provenance metadata for {c}")
        groups[c].append(row)
    selected = [
        row
        for c, rows in sorted(groups.items())
        for row in _choose_slots(rows, audits[c], _witness_sets(c, recurring_pairs))
    ]
    return pl.DataFrame(selected, schema=CORPUS_SCHEMA)


def candidate_bytes(corpus):
    """Exact wire bytes of the isolated handoff, also used by the pilot receipt."""
    return (
        corpus.select("example_id", "description")
        .sort("example_id")
        .write_ndjson()
        .encode("utf-8")
    )


def _pilot_frame(corpus):
    return corpus.select("example_id", "description").with_columns(
        pl.lit(True).alias("active"), pl.lit(True).alias("mechanically_eligible")
    )


def comparison_template(corpus, assembly_sha256):
    """The baseline carries zero synthetic queries. Both arms bind the same incumbent."""
    if not _digest(assembly_sha256):
        raise ValueError("Invalid assembly digest")
    rows = _pilot_frame(corpus)
    return {
        "schema_version": 1,
        "assembly_sha256": assembly_sha256,
        "input_sha256": dict(INPUT_SHA256),
        "baseline_sha256": _hash(_json(INPUT_SHA256)),
        "baseline": comparison_receipt(
            rows.clear(), ROLE_COUNTS, role_table_sha256=ROLE_SHA256
        ),
        "augmented": comparison_receipt(
            rows, ROLE_COUNTS, role_table_sha256=ROLE_SHA256
        ),
    }


def _comparison(corpus, assembly_sha256, evidence):
    expected = comparison_template(corpus, assembly_sha256)
    if evidence is None:
        return "pending", expected
    if (
        not isinstance(evidence, dict)
        or evidence.keys() != expected.keys()
        or type(evidence["schema_version"]) is not int
        or any(
            evidence[k] != expected[k]
            for k in (
                "schema_version",
                "assembly_sha256",
                "input_sha256",
                "baseline_sha256",
            )
        )
    ):
        raise ValueError("Inapplicable comparison inputs, baseline or assembly")
    rows = _pilot_frame(corpus)
    for key, frame in (("baseline", rows.clear()), ("augmented", rows)):
        receipt = evidence[key]
        if (
            not isinstance(receipt, dict)
            or type(receipt.get("candidate_count")) is not int
            or type(receipt.get("schema_version")) is not int
        ):
            raise ValueError("Invalid comparison receipt")
        comparison_receipt(frame, ROLE_COUNTS, receipt, role_table_sha256=ROLE_SHA256)
    statuses = {evidence[k]["status"] for k in ("baseline", "augmented")}
    return (
        "issue"
        if "issue" in statuses
        else "pending"
        if "unavailable" in statuses
        else "clear"
    ), evidence


def coverage_report(
    corpus: pl.DataFrame,
    manifest: pl.DataFrame,
    wave_receipts: list[dict],
    comparison: dict | None,
    *,
    assembly_sha256=None,
) -> dict:
    """Report quota holes and current gates from a verified selection and its chronological qualifications."""
    codes = _manifest_codes(manifest)
    if assembly_sha256 is None:
        assembly_sha256 = _hash(
            _json(
                [
                    _hash(corpus.write_ndjson().encode()),
                    _hash(manifest.write_ndjson().encode()),
                    wave_receipts,
                ]
            )
        )
    status, evidence = _comparison(corpus, assembly_sha256, comparison)
    latest = wave_receipts[-1] if wave_receipts else {}
    counts, formats, slots = Counter(), Counter(), Counter()
    activities, occupied, boundaries = (
        defaultdict(set),
        defaultdict(set),
        defaultdict(set),
    )
    ids, norms, invalid_metadata = set(), set(), False
    slot_error = False
    for r in corpus.iter_rows(named=True):
        code, fmt, slot = r["code"], r["format"], r["slot"]
        if code in codes and SLOT_FORMAT.get(slot) == fmt:
            occupied[code, fmt].add(slot)
            if fmt == "close_code":
                boundaries[code, r["alternative_code"]].add(r["example_id"])
        else:
            slot_error = True
        counts[code, fmt] += 1
        formats[fmt] += 1
        slots[code, slot] += 1
        activities[code].add(r["activity_id"])
        ids.add(r["example_id"])
        norms.add(normalize(r["description"]))
        invalid_metadata |= not _valid_metadata(r)
    gates, deficits, by_code = [], [], []
    missing_activity, missing_confusion = [], []
    by_wave = latest.get("wave_rates", {})
    for code in sorted(codes):
        distribution = {fmt: counts[code, fmt] for fmt in QUOTAS}
        by_code.append(
            {
                "code": code,
                "admitted": sum(distribution.values()),
                "formats": distribution,
            }
        )
        for fmt, quota in QUOTAS.items():
            missing = quota - len(occupied[code, fmt])
            if missing:
                deficits.append({"code": code, "format": fmt, "deficit": missing})
        check = latest.get("activity_coverage", {}).get(code, {})
        acts = activities[code]
        if (
            not check.get("passes")
            or not acts <= set(check.get("confirmed_activity_ids", []))
            or len(acts) < (1 if check.get("scope_exception") else 2)
        ):
            missing_activity.append(code)
        for other, review_ids in _witness_sets(code, latest.get("recurring_pairs", [])):
            if not any(
                latest.get("resolution_examples", {}).get(rid)
                in boundaries[code, other]
                for rid in review_ids
            ):
                missing_confusion.append(code)
                break
    if len(codes) != CODE_COUNT or corpus.height != CODE_COUNT * len(SLOT_FORMAT):
        gates.append("full_inventory")
    if deficits or slot_error or any(n != 1 for n in slots.values()):
        gates.append("quota_slots")
    if len(norms) != corpus.height or "" in norms or len(ids) != corpus.height:
        gates.append("unique_queries")
    if invalid_metadata:
        gates.append("row_evidence")
    if missing_activity:
        gates.append("activity_coverage")
    if missing_confusion:
        gates.append("confusion_resolution")
    if (
        latest.get("decision") != "pass"
        or latest.get("failed_rate_waves")
        or any(
            not by_wave.get(str(w), {}).get("passes") for w in manifest["wave"].unique()
        )
    ):
        gates.append("wave_qualification")
    if status != "clear":
        gates.append("comparison_" + status)
    return {
        "schema_version": 1,
        "status": "partial" if gates else "complete",
        "blocking_gates": gates,
        "fitting_status": "out_of_scope",
        "admitted": corpus.height,
        "intended_codes": len(codes),
        "format_counts": {fmt: formats[fmt] for fmt in QUOTAS},
        "by_code": by_code,
        "deficits": deficits,
        "failed_activity_codes": missing_activity,
        "unresolved_confusion_codes": missing_confusion,
        "wave_qualifications": wave_receipts,
        "comparison_status": status,
        "comparison": evidence,
        "query_column": "description",
        "review_basis": "Model-assisted blind labels and independent activity audits.",
    }


def _pending_batches(ledger, screened_names, seen):
    """Bind all open dispatches, including partially ingested tranches."""
    evidence, counts = {}, Counter()
    for name in sorted(set(ledger._names("requests")) - screened_names):
        key = f"requests/{name}"
        request, evidence[key] = ledger._verify(key, seen=seen)
        attempted = 0
        for batch, code in request["batches"].items():
            filename = f"{code}.jsonl"
            raw = _verified(ledger.root / key, filename, request["files"][filename])
            dispatched = pl.read_ndjson(raw, infer_schema_length=None)["example_id"]
            attempted += len(dispatched)
            response_key = f"responses/{batch}"
            if (ledger.root / response_key).is_dir():
                response, evidence[response_key] = ledger._verify(
                    response_key, seen=seen
                )
                raw = _verified(
                    ledger.root / response_key,
                    "candidates.jsonl",
                    response["files"]["candidates.jsonl"],
                )
                candidates = pl.read_ndjson(raw, infer_schema_length=None)
                generated = candidates.filter(
                    pl.col("response_status") == "generated"
                ).height
                if (
                    not candidates["example_id"].equals(dispatched)
                    or type(response["attempted"]) is not int
                    or response["attempted"] != len(dispatched)
                    or type(response["generated"]) is not int
                    or response["generated"] != generated
                ):
                    raise ValueError(
                        f"Pending response counts or IDs differ from verified payloads for {batch}"
                    )
                counts["generated"] += generated
        if type(request["attempted"]) is not int or request["attempted"] != attempted:
            raise ValueError(
                f"Pending request count differs from rendered batches for {name}"
            )
        counts["attempted"] += attempted
        if request["round"] > 1:
            counts["retry_attempts"] += attempted
    return evidence, counts


def _verify_current_screen(ledger, screened, receipt, seen, history):
    """Rebuild the global screen from the bound response bytes and exact judgments available then."""
    batches = []
    for key, (batch, digest) in sorted(seen.items()):
        if not key.startswith("responses/"):
            continue
        raw = _verified(
            ledger.root / key, "candidates.jsonl", batch["files"]["candidates.jsonl"]
        )
        (request_sha,) = batch["parents"].values()
        batches.append(
            pl.read_ndjson(raw, infer_schema_length=None).with_columns(
                pl.lit(digest).alias("batch_sha256"),
                pl.lit(request_sha).alias("request_sha256"),
                pl.lit(batch["batch_id"]).alias("batch_id"),
            )
        )
    expected = {
        path: digest
        for path, digest in history.evidence
        if history.sequences[Path(path).parent.name] < receipt["sequence"]
    }
    if receipt["review_evidence"] != expected:
        raise ValueError(
            "Screen judgment evidence differs from its verified prior qualification prefix"
        )
    confirmed = history.judged.filter(
        (pl.col("outcome") == "exact") & (pl.col("sequence") < receipt["sequence"])
    )["example_id"]
    replay = screen_snapshot(
        pl.concat(batches, how="diagonal_relaxed"),
        ledger.references,
        confirmed_ids=set(confirmed),
    )
    if set(replay.columns) != set(screened.columns) or not replay.select(
        screened.columns
    ).equals(screened):
        raise ValueError("Screen differs from verified batch and judgment evidence")
    if _counts(replay) != (receipt["counts"], receipt["reasons"]):
        raise ValueError("Screen counts differ from verified batch evidence")


def _current_selection(ledger):
    latest, seen = ledger._history()
    history = read_review_history(ledger)
    summaries = history.qualifications
    if latest:
        _, name, receipt, screen_sha = latest
        raw = _verified(
            ledger.root / "screens" / name,
            "screened.jsonl",
            receipt["files"]["screened.jsonl"],
        )
        screened = pl.read_ndjson(raw, infer_schema_length=None)
        _verify_current_screen(ledger, screened, receipt, seen, history)
    else:
        name, screen_sha, receipt, screened = None, None, {}, pl.DataFrame()
    latest_summary = summaries[-1] if summaries else {}
    pairs = latest_summary.get("recurring_pairs", [])
    corpus = select_corpus(
        screened,
        history.judged,
        history.activities,
        ledger.manifest,
        recurring_pairs=pairs,
    )
    if pairs:
        needed = {
            rid
            for pair in pairs
            for ids in pair["resolution_review_ids"].values()
            for rid in ids
        }
        latest_summary["resolution_examples"] = {
            rid: eid
            for rid, eid in history.judged.select("review_id", "example_id").iter_rows()
            if rid in needed
        }
    screened_names = {
        key.split("/", 1)[1] for key in seen if key.startswith("screens/")
    }
    progress, review_evidence = {}, {}
    unqualified = screened_names - history.sequences.keys()
    if unqualified:
        first = min(
            unqualified, key=lambda name: seen[f"screens/{name}"][0]["sequence"]
        )
        pending_receipt, pending_digest = seen[f"screens/{first}"]
        progress, review_evidence = read_pending_review(
            ledger, first, pending_receipt, pending_digest, history
        )
    passes = progress.get("passes", {})
    outcomes = Counter(history.judged["outcome"])
    outcomes.update(progress.get("reconciled_outcomes", {}))
    pending, open_counts = _pending_batches(ledger, screened_names, seen)
    mechanical = receipt.get("counts", [])
    counts = {
        "attempted": sum(r["attempted"] for r in mechanical) + open_counts["attempted"],
        "generated": sum(r["generated"] for r in mechanical) + open_counts["generated"],
        "screened": screened.height,
        "mechanically_eligible": sum(r["eligible"] for r in mechanical),
        "reviewed": history.judged.height
        + passes.get("primary", {}).get("reviewed", 0),
        "reconciled": sum(outcomes.values()),
        "secondary_reviews": sum(q["secondary_reviews"] for q in summaries)
        + passes.get("secondary", {}).get("reviewed", 0),
        "disagreements": sum(q["disagreements"] for q in summaries)
        + progress.get("disagreements", 0),
        "adjudications": sum(q["adjudications"] for q in summaries)
        + progress.get("adjudications", 0),
        "retry_attempts": (
            screened.filter(pl.col("round") > 1).height if screened.height else 0
        )
        + open_counts["retry_attempts"],
        "admitted": corpus.height,
    }
    blockers = []
    if name and name not in history.sequences:
        blockers.append("pending_qualification")
    if pending:
        blockers.append("pending_screen")
    metadata = {
        "screen_sha256": screen_sha,
        "qualification_sha256": dict(history.evidence),
        "pending_batches": pending,
        "pending_review_sha256": review_evidence,
    }
    diagnostics = {
        "counts": counts,
        "screen_counts": mechanical,
        "rejection_reasons": receipt.get("reasons", []),
        "review_outcomes": dict(sorted(outcomes.items())),
        "pending_review": progress,
    }
    return corpus, summaries, metadata, diagnostics, blockers


def publish_local(ledger, *, report=False, comparison_path: Path | None = None) -> Path:
    """Rebuild from verified inputs under the publication lock, then freeze or report."""
    with ledger._publication_lock():
        corpus, summaries, metadata, diagnostics, blockers = _current_selection(ledger)
        query = candidate_bytes(corpus)
        buffer = io.BytesIO()
        corpus.write_parquet(buffer)
        data = buffer.getvalue()
        identity = {
            "prepare_sha256": ledger.prepare_sha256,
            **metadata,
            "corpus_sha256": _hash(data),
            "candidate_sha256": _hash(query),
        }
        assembly = _hash(_json(identity))
        key = f"assemblies/{assembly}"
        if report and not (ledger.root / key).is_dir():
            raise ValueError(
                "Run assemble for the current verified history before report"
            )
        template = comparison_template(corpus, assembly)
        receipt = ledger._publish_node(
            key,
            identity,
            {"candidates.jsonl": query, "comparison-template.json": _json(template)},
        )
        if not report:
            return ledger.root / key
        evidence = (
            json.loads(comparison_path.read_bytes())
            if comparison_path is not None
            else None
        )
        result = coverage_report(
            corpus, ledger.manifest, summaries, evidence, assembly_sha256=assembly
        )
        result.update(diagnostics)
        if blockers:
            result["blocking_gates"].extend(blockers)
            result["status"] = "partial"
        binding = {
            "assembly_sha256": assembly,
            "assembly_receipt_sha256": _hash(_json(receipt)),
            "comparison_sha256": _hash(_json(result["comparison"])),
        }
        result.update(binding)
        key = "releases/" + _hash(_json(binding))
        ledger._publish_node(
            key, binding, {"corpus.parquet": data, "report.json": _json(result)}
        )
        return ledger.root / key


@contextmanager
def _pinned_method(upstream_repo):
    """Load the upstream package exclusively from the pinned Git object in a fresh process."""
    if any(k.split(".")[0] == "naics_embedder" for k in sys.modules):
        raise ValueError("The isolated comparison requires a fresh Python process")
    revision = METHOD.rsplit("@", 1)[1]
    archive = subprocess.check_output(
        [
            "git",
            "-C",
            str(upstream_repo),
            "archive",
            "--format=tar",
            revision,
            "src/naics_embedder",
        ]
    )
    with TemporaryDirectory() as directory:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as package:
            package.extractall(directory, filter="data")
        source = Path(directory) / "src"
        sys.path.insert(0, str(source))
        try:
            method = importlib.import_module("naics_embedder.panels.index_roles")
            if (
                Path(method.__file__).resolve()
                != source.resolve() / "naics_embedder/panels/index_roles.py"
            ):
                raise ValueError("Invalid upstream comparison implementation")
            yield method
        finally:
            sys.path.remove(str(source))


def _match_counts(verify, descriptions, roles, extra_texts):
    try:
        return verify(descriptions, roles, extra_texts=extra_texts)
    except ValueError as error:
        # The pinned method raises with only the nonzero roles and both integer counts.
        prefix = "held-out queries match training text: "
        if not str(error).startswith(prefix):
            raise ValueError(
                "Upstream comparison failed without verified counts"
            ) from None
        try:
            leaked = ast.literal_eval(str(error)[len(prefix) :])
        except (SyntaxError, ValueError):
            raise ValueError("Invalid upstream match counts") from None
        if (
            not isinstance(leaked, dict)
            or not leaked
            or not leaked.keys() <= ROLE_COUNTS.keys()
            or not all(
                isinstance(v, dict)
                and set(v) == {"exact", "near_duplicate"}
                and all(type(n) is int and n >= 0 for n in v.values())
                and any(v.values())
                for v in leaked.values()
            )
        ):
            raise ValueError("Invalid upstream match counts") from None
        return {
            role: leaked.get(role, {"exact": 0, "near_duplicate": 0})
            for role in ROLE_COUNTS
        }


def run_comparison(candidates_path, template_path, data_dir, roles_csv, upstream_repo):
    """Isolated process entry point. Return only verified input digests and per-role counts."""
    template = json.loads(template_path.read_bytes())
    wire = candidates_path.read_bytes()
    frame = (
        pl.read_ndjson(wire, schema={"example_id": pl.String, "description": pl.String})
        if wire
        else pl.DataFrame(schema={"example_id": pl.String, "description": pl.String})
    )
    if candidate_bytes(frame) != wire or template != comparison_template(
        frame, template.get("assembly_sha256")
    ):
        raise ValueError(
            "Candidate or template differs from canonical comparison handoff"
        )
    # Parse exactly the bytes that were hashed, including the protected role projection.
    raw = {
        k: _verified(roles_csv.parent, roles_csv.name, v)
        if k == "index_roles.csv"
        else _verified(data_dir, k, v)
        for k, v in INPUT_SHA256.items()
    }
    with _pinned_method(upstream_repo) as method:
        roles = pl.read_parquet(raw["naics_index_roles.parquet"])
        if method.role_table_fingerprint(roles) != ROLE_SHA256:
            raise ValueError("Role assignments differ from the pinned CSV")
        role_counts = Counter(roles["role"])
        if {k: role_counts[k] for k in ROLE_COUNTS} != ROLE_COUNTS:
            raise ValueError("Incomplete held-out role counts")
        descriptions = pl.read_parquet(raw["naics_descriptions.parquet"])
        extra = (
            pl.read_parquet(raw["naics_redirections.parquet"])["activity"]
            .drop_nulls()
            .to_list()
        )
        for key, texts in (
            ("baseline", extra),
            ("augmented", extra + frame["description"].to_list()),
        ):
            counts = _match_counts(
                method.verify_role_leakage, descriptions, roles, texts
            )
            status = (
                "issue" if any(any(n.values()) for n in counts.values()) else "clear"
            )
            template[key].update(
                role_counts=dict(ROLE_COUNTS), match_counts=counts, status=status
            )
    return _comparison(frame, template["assembly_sha256"], template)[1]


def _publish_counts(destination: Path, evidence: dict) -> None:
    payload = _json(evidence)
    with TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / "counts.json"
        staged.write_bytes(payload)
        try:
            os.link(staged, destination)
        except FileExistsError:
            if destination.read_bytes() != payload:
                raise ValueError("Conflicting counts-only output") from None


def _audit_cli():
    parser = argparse.ArgumentParser(
        description="Run the isolated counts-only Census comparison."
    )
    for flag in (
        "candidates",
        "template",
        "data-dir",
        "roles-csv",
        "upstream-repo",
        "output",
    ):
        parser.add_argument("--" + flag, required=True, type=Path)
    args = parser.parse_args()
    try:
        evidence = run_comparison(
            args.candidates,
            args.template,
            args.data_dir,
            args.roles_csv,
            args.upstream_repo,
        )
    except Exception as error:  # noqa: BLE001
        # No text-valued third-party diagnostic or traceback leaves this process.
        parser.exit(
            1, f"Comparison failed ({type(error).__name__}). No counts exported.\n"
        )
    _publish_counts(args.output, evidence)


if __name__ == "__main__":
    _audit_cli()
