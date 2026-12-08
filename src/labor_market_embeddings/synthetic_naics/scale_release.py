"""Select a local synthetic corpus and verify counts-only Census comparison evidence."""

import argparse
import ast
import fcntl
import hashlib
import importlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from copy import deepcopy
from ctypes import CDLL
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import polars as pl

from .cli import _hash, _json, _verified
from .generate import FORMATS
from .scale_ledger import _counts
from .scale_review import (
    _choose_slots,
    _joined,
    _pairs,
    _witness_sets,
    read_pending_review,
    read_review_history,
)
from .screen import METHOD, comparison_receipt, normalize

if TYPE_CHECKING:
    from .scale_wave8_requalification import Wave8Stop
    from .scale_wave9_requalification import Wave9Stop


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
    if ledger.opening:
        batches.insert(0, ledger.opening.screen)
    replay = ledger.screen_candidates(batches, confirmed)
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
        if ledger.opening:
            screened = ledger.opening.screen
            counts, reasons = _counts(screened)
            receipt = {"counts": counts, "reasons": reasons}
    latest_summary = summaries[-1] if summaries else {}
    pairs = latest_summary.get("recurring_pairs", [])
    corpus = select_corpus(
        screened,
        history.judged,
        history.activities,
        ledger.manifest,
        recurring_pairs=pairs,
    )
    preserve = getattr(ledger.opening, "preserve_selection", None)
    if preserve:
        corpus = preserve(corpus)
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
    if not getattr(ledger, "allow_local_publication", True):
        raise ValueError(
            "Wave 5 assembly and release require a separate comparison checkpoint"
        )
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
        if ledger.opening:
            result["opening_qualification"] = ledger.opening.report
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
        counts = verify(descriptions, roles, extra_texts=extra_texts)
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
                isinstance(row, dict) and any(row.values()) for row in leaked.values()
            )
        ):
            raise ValueError("Invalid upstream match counts") from None
        counts = {
            role: leaked.get(role, {"exact": 0, "near_duplicate": 0})
            for role in ROLE_COUNTS
        }
    if not isinstance(counts, dict) or counts.keys() != ROLE_COUNTS.keys():
        raise ValueError("Invalid upstream role coverage")
    for role, row in counts.items():
        if (
            not isinstance(row, dict)
            or row.keys() != {"exact", "near_duplicate"}
            or any(
                type(n) is not int or not 0 <= n <= ROLE_COUNTS[role]
                for n in row.values()
            )
        ):
            raise ValueError("Invalid upstream match counts")
    return counts


def _read_handoff(candidates_path, template_path, *, expected_sha256=None):
    raw_template = template_path.read_bytes()
    if expected_sha256 is not None and _hash(raw_template) != expected_sha256:
        raise ValueError("Unexpected comparison handoff")
    template = json.loads(raw_template)
    wire = candidates_path.read_bytes()
    frame = (
        pl.read_ndjson(wire, schema={"example_id": pl.String, "description": pl.String})
        if wire
        else pl.DataFrame(schema={"example_id": pl.String, "description": pl.String})
    )
    if candidate_bytes(frame) != wire or _json(template) != _json(
        comparison_template(frame, template.get("assembly_sha256"))
    ):
        raise ValueError(
            "Candidate or template differs from canonical comparison handoff"
        )
    if (
        frame["example_id"].null_count()
        or frame["description"].null_count()
        or frame["example_id"].n_unique() != frame.height
    ):
        raise ValueError("Invalid canonical comparison candidates")
    return frame, template


@dataclass(frozen=True)
class _ComparisonInputs:
    method: object
    descriptions: pl.DataFrame
    roles: pl.DataFrame
    redirections: list[str]

    def match_counts(self, frame):
        return _match_counts(
            self.method.verify_role_leakage,
            self.descriptions,
            self.roles,
            self.redirections + frame["description"].to_list(),
        )


@contextmanager
def _comparison_inputs(data_dir, roles_csv, upstream_repo):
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
        yield _ComparisonInputs(method, descriptions, roles, extra)


@contextmanager
def _suppress_comparison_output():
    """Silence Python, native and subprocess diagnostics in the isolated worker."""
    streams = [
        stream
        for stream in (sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__)
        if stream is not None
    ]
    for stream in streams:
        stream.flush()
    flush_native = CDLL(None).fflush
    flush_native(None)
    with open(os.devnull, "w") as sink, ExitStack() as outputs:
        for descriptor in (1, 2):
            saved = os.dup(descriptor)
            outputs.callback(os.close, saved)
            os.dup2(sink.fileno(), descriptor)
            outputs.callback(os.dup2, saved, descriptor)
        outputs.enter_context(redirect_stdout(sink))
        outputs.enter_context(redirect_stderr(sink))
        # Cached Python streams and C stdio can both buffer writes past the protected call.
        outputs.callback(flush_native, None)
        for stream in streams:
            outputs.callback(stream.flush)
        yield


@_suppress_comparison_output()
def run_comparison(candidates_path, template_path, data_dir, roles_csv, upstream_repo):
    """Isolated process entry point. Return only verified input digests and per-role counts."""
    try:
        frame, template = _read_handoff(candidates_path, template_path)
        with _comparison_inputs(data_dir, roles_csv, upstream_repo) as inputs:
            for key, candidates in (("baseline", frame.clear()), ("augmented", frame)):
                counts = inputs.match_counts(candidates)
                status = (
                    "issue"
                    if any(any(n.values()) for n in counts.values())
                    else "clear"
                )
                template[key].update(
                    role_counts=dict(ROLE_COUNTS), match_counts=counts, status=status
                )
        return _comparison(frame, template["assembly_sha256"], template)[1]
    except pl.exceptions.PanicException:
        # Polars panics can carry protected text and inherit directly from BaseException.
        pass
    raise ValueError("Census comparison failed in Polars. No outputs released")


def _exclude_contributors(
    frame, template, inputs, leakage, queries, zero, expected=None, *, exact_only=False
):
    counts = inputs.match_counts(frame)
    if exact_only and any(role["near_duplicate"] for role in counts.values()):
        raise ValueError("Unexpected near duplicate")
    if expected is not None and counts != expected:
        raise ValueError("Held comparison changed")
    # Each synthetic row is one extra text in verify_role_leakage, including punctuation.
    segments = [[leakage.normalize_text(text)] for text in frame["description"]]
    flags = pl.Series(
        leakage.leaking_texts(
            segments, queries, min_jaccard=leakage.NEAR_DUPLICATE_MIN_JACCARD
        ),
        dtype=pl.Boolean,
    )
    if len(flags) != frame.height or flags.null_count():
        raise ValueError("Incomplete contributor attribution")
    contributors, survivors = frame.filter(flags), frame.filter(~flags)
    contributing_counts = inputs.match_counts(contributors)
    survivor_counts = inputs.match_counts(survivors)
    if contributing_counts != counts or survivor_counts != zero:
        raise ValueError("Contributor attribution failed to reconcile")
    wire = candidate_bytes(survivors)
    return wire, {
        "assembly_sha256": template["assembly_sha256"],
        "candidate_sha256": template["augmented"]["candidate_sha256"],
        "candidate_count": frame.height,
        "excluded_synthetic_rows": contributors.height,
        "survivor_count": survivors.height,
        "survivor_sha256": _hash(wire),
        "match_counts": counts,
        "contributors_match_counts": contributing_counts,
        "survivors_match_counts": survivor_counts,
    }


def _isolated_exclusion(
    held_candidates,
    held_template,
    proposed_candidates,
    proposed_template,
    data_dir,
    roles_csv,
    upstream_repo,
):
    held, held_handoff = _read_handoff(held_candidates, held_template)
    proposal, proposed_handoff = _read_handoff(proposed_candidates, proposed_template)
    shared = held.join(proposal, on="example_id", suffix="_proposed")
    if not shared["description"].equals(shared["description_proposed"]):
        raise ValueError("A historical candidate has changed")
    zero = {role: {"exact": 0, "near_duplicate": 0} for role in ROLE_COUNTS}
    expected_held = {**zero, "validation": {"exact": 0, "near_duplicate": 1}}
    with _comparison_inputs(data_dir, roles_csv, upstream_repo) as inputs:
        baseline = inputs.match_counts(held.clear())
        if baseline != zero:
            raise ValueError("Incumbent comparison changed")
        leakage = importlib.import_module(f"{inputs.method.__package__}.leakage")
        queries = inputs.roles.filter(pl.col("role").is_in(list(ROLE_COUNTS)))[
            "text"
        ].to_list()
        _, held_evidence = _exclude_contributors(
            held, held_handoff, inputs, leakage, queries, zero, expected_held
        )
        wire, proposed_evidence = _exclude_contributors(
            proposal, proposed_handoff, inputs, leakage, queries, zero
        )
    return wire, {
        "schema_version": 1,
        "method": METHOD,
        "input_sha256": dict(INPUT_SHA256),
        "baseline_sha256": held_handoff["baseline_sha256"],
        "role_counts": dict(ROLE_COUNTS),
        "baseline_match_counts": baseline,
        "held": held_evidence,
        "proposed": proposed_evidence,
    }


def run_contributor_exclusion(
    held_candidates,
    held_template,
    proposed_candidates,
    proposed_template,
    data_dir,
    roles_csv,
    upstream_repo,
):
    """Verify the held wave 4 issue and return ordinary proposed survivors and aggregate evidence."""
    try:
        with _suppress_comparison_output():
            return _isolated_exclusion(
                held_candidates,
                held_template,
                proposed_candidates,
                proposed_template,
                data_dir,
                roles_csv,
                upstream_repo,
            )
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001, S110
        # Discard third-party diagnostics, including the original exception and its traceback.
        pass
    raise ValueError("Census contributor exclusion failed; no outputs released")


def verify_wave7_survivor_selection(candidates_bytes, receipt):
    """Verify canonical candidate bytes against the isolated survivor artifact digest."""
    if _hash(candidates_bytes) != receipt["proposed"]["survivor_sha256"]:
        raise ValueError("Wave 7 survivor selection changed")


def run_wave7_contributor_exclusion(
    held_candidates,
    held_template,
    proposed_candidates,
    proposed_template,
    data_dir,
    roles_csv,
    upstream_repo,
    *,
    held_template_sha256,
    proposed_template_sha256,
    protected_ids,
    required_witness_groups=(),
):
    """Fresh-process entry point. Supply trusted template file hashes and predecessor IDs.

    Each required witness group contains interchangeable IDs for one semantic gate.
    Return canonical survivor NDJSON and aggregate evidence. The caller independently
    audits every survivor in a separate process before accepting the resulting assembly.
    """
    try:
        with _suppress_comparison_output():
            if not all(
                _digest(pin) for pin in (held_template_sha256, proposed_template_sha256)
            ):
                raise ValueError("Missing template binding")
            held, held_handoff = _read_handoff(
                held_candidates, held_template, expected_sha256=held_template_sha256
            )
            proposal, proposal_handoff = _read_handoff(
                proposed_candidates,
                proposed_template,
                expected_sha256=proposed_template_sha256,
            )
            shared = held.join(proposal, on="example_id", suffix="_proposed")
            protected = set(protected_ids)
            if not shared["description"].equals(
                shared["description_proposed"]
            ) or not protected.issubset(shared["example_id"]):
                raise ValueError("Historical selection changed")
            zero = {role: {"exact": 0, "near_duplicate": 0} for role in ROLE_COUNTS}
            expected = {
                "validation": {"exact": 1, "near_duplicate": 0},
                "test": {"exact": 3, "near_duplicate": 0},
            }
            with _comparison_inputs(data_dir, roles_csv, upstream_repo) as inputs:
                if inputs.match_counts(held.clear()) != zero:
                    raise ValueError("Incumbent comparison changed")
                leakage = importlib.import_module(
                    f"{inputs.method.__package__}.leakage"
                )
                queries = inputs.roles.filter(pl.col("role").is_in(list(ROLE_COUNTS)))[
                    "text"
                ].to_list()
                _, held_receipt = _exclude_contributors(
                    held,
                    held_handoff,
                    inputs,
                    leakage,
                    queries,
                    zero,
                    expected,
                    exact_only=True,
                )
                wire, proposal_receipt = _exclude_contributors(
                    proposal,
                    proposal_handoff,
                    inputs,
                    leakage,
                    queries,
                    zero,
                    exact_only=True,
                )
            survivors = {json.loads(line)["example_id"] for line in wire.splitlines()}
            if not protected.issubset(survivors) or any(
                survivors.isdisjoint(group) for group in required_witness_groups
            ):
                raise ValueError("Required selection lost")
            return wire, {
                "schema_version": 1,
                "method": METHOD,
                "input_sha256": dict(INPUT_SHA256),
                "baseline_sha256": held_handoff["baseline_sha256"],
                "role_counts": dict(ROLE_COUNTS),
                "baseline_match_counts": zero,
                "held_template_sha256": held_template_sha256,
                "proposed_template_sha256": proposed_template_sha256,
                "held": held_receipt,
                "proposed": proposal_receipt,
            }
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001, S110
        pass
    raise ValueError("Wave 7 Census contributor exclusion failed; no outputs released")


# Canonical JSON of the signed ordinary protection inventory and held ID-to-code map.
_WAVE8_PROTECTION_PIN = (
    "0226c3f1887a4d0b7dc78a78ea86c0ca628664014cb0d22f4ee2b406a80eda9c"
)
_WAVE8_CODES_PIN = "1d53becf15845d0727af33f563824a3f7b271c13b94905670e18369e3c09b59a"
_WAVE8_SIZE = 19837
_WAVE8_MATRIX = {
    "validation": {"exact": 1, "near_duplicate": 0},
    "test": {"exact": 3, "near_duplicate": 1},
}
_WAVE8_HOLD = "Wave 8 Census contributor exclusion failed; no outputs released"


_WAVE9_SIZE = 22232
_WAVE9_MATRIX = {
    "validation": {"exact": 1, "near_duplicate": 0},
    "test": {"exact": 0, "near_duplicate": 1},
}
_WAVE9_PROTECTION_PIN = (
    "bd14d8f91faa9823ee8432f38b2617740af9490cd9aed6072a8d6abff21cd818"
)
_WAVE9_CODES_PIN = "bd29d5dcfd1b20b6ea55d99d4f1c9ddeb3ba95b861286e31af44b80f7c1ebbe3"
_WAVE9_HOLD = "Wave 9 Census contributor exclusion failed; no outputs released"


def _bound_receipt(binding, baseline_digest, wire, excluded, size, matrix):
    zero = {role: {"exact": 0, "near_duplicate": 0} for role in ROLE_COUNTS}
    count = len(wire.splitlines())
    if (
        type(excluded) is not int
        or not 0 < excluded <= size
        or count + excluded != size
    ):
        raise ValueError("Invalid bound selection")
    return {
        "schema_version": 1,
        "method": METHOD,
        "input_sha256": dict(INPUT_SHA256),
        "role_counts": dict(ROLE_COUNTS),
        "baseline_sha256": baseline_digest,
        "baseline_match_counts": zero,
        **binding,
        "selection": {
            "assembly_sha256": binding["assembly_sha256"],
            "candidate_sha256": binding["candidate_sha256"],
            "candidate_count": size,
            "excluded_synthetic_rows": excluded,
            "survivor_count": count,
            "survivor_sha256": _hash(wire),
            "match_counts": deepcopy(matrix),
            "contributors_match_counts": deepcopy(matrix),
            "survivors_match_counts": deepcopy(zero),
        },
    }


def _bound_selection(
    candidates,
    template,
    data,
    roles,
    upstream,
    binding,
    protection,
    codes,
    *,
    size,
    matrix,
):
    from .scale_wave8_requalification import check_protection

    frame, handoff = _read_handoff(
        candidates, template, expected_sha256=binding["template_sha256"]
    )
    if (
        handoff["assembly_sha256"] != binding["assembly_sha256"]
        or handoff["augmented"]["candidate_sha256"] != binding["candidate_sha256"]
        or frame.height != size
        or set(frame["example_id"]) != set(codes)
        or _hash(_json(protection)) != binding["protection_sha256"]
    ):
        raise ValueError("Invalid bound selection")
    zero = {role: {"exact": 0, "near_duplicate": 0} for role in ROLE_COUNTS}
    with _comparison_inputs(data, roles, upstream) as inputs:
        if inputs.match_counts(frame.clear()) != zero:
            raise ValueError("Invalid bound selection")
        leakage = importlib.import_module(f"{inputs.method.__package__}.leakage")
        queries = inputs.roles.filter(pl.col("role").is_in(list(ROLE_COUNTS)))[
            "text"
        ].to_list()
        wire, evidence = _exclude_contributors(
            frame, handoff, inputs, leakage, queries, zero, matrix
        )
    selected = pl.read_ndjson(
        wire, schema={"example_id": pl.String, "description": pl.String}
    )
    selected = selected.with_columns(
        pl.col("example_id").replace_strict(codes).alias("code")
    )
    check_protection(protection, selected)
    receipt = _bound_receipt(
        binding,
        handoff["baseline_sha256"],
        wire,
        evidence["excluded_synthetic_rows"],
        size,
        matrix,
    )
    if _json(receipt["selection"]) != _json(evidence):
        raise ValueError("Invalid bound selection")
    return wire, receipt


def _wave8_receipt(binding, baseline_digest, wire, excluded):
    return _bound_receipt(
        binding, baseline_digest, wire, excluded, _WAVE8_SIZE, _WAVE8_MATRIX
    )


def _wave8_selection(*args, **request):
    return _bound_selection(*args, **request, size=_WAVE8_SIZE, matrix=_WAVE8_MATRIX)


def _wave9_binding():
    from .scale_wave9_requalification import ASSEMBLY, ASSEMBLY_PATH, PINS

    return {
        "assembly_sha256": ASSEMBLY,
        "candidate_sha256": PINS[f"{ASSEMBLY_PATH}/candidates.jsonl"],
        "template_sha256": PINS[f"{ASSEMBLY_PATH}/comparison-template.json"],
        "protection_sha256": _WAVE9_PROTECTION_PIN,
    }


def _wave9_selection(*args, **request):
    return _bound_selection(*args, **request, size=_WAVE9_SIZE, matrix=_WAVE9_MATRIX)


def _wave9_receipt(binding, baseline_digest, wire, excluded):
    return _bound_receipt(
        binding, baseline_digest, wire, excluded, _WAVE9_SIZE, _WAVE9_MATRIX
    )


def _wave8_binding():
    from .scale_wave8_requalification import ASSEMBLY, ASSEMBLY_PATH, PINS

    return {
        "assembly_sha256": ASSEMBLY,
        "candidate_sha256": PINS[f"{ASSEMBLY_PATH}/candidates.jsonl"],
        "template_sha256": PINS[f"{ASSEMBLY_PATH}/comparison-template.json"],
        "protection_sha256": _WAVE8_PROTECTION_PIN,
    }


def _bound_child(args, binding, codes_pin, select):
    directory, *paths = map(Path, args)
    try:
        with _suppress_comparison_output():
            request = json.loads((directory / "request.json").read_bytes())
            if (
                set(request) != {"binding", "protection", "codes"}
                or request["binding"] != binding
                or _hash(_json(request["protection"])) != binding["protection_sha256"]
                or _hash(_json(request["codes"])) != codes_pin
            ):
                raise ValueError("Invalid comparison request")
            wire, receipt = select(*paths, **request)
            (directory / "survivors.jsonl").write_bytes(wire)
            (directory / "counts.json").write_bytes(_json(receipt))
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - fixed isolated failure
        return 1
    return 0


def _wave8_child(args):
    return _bound_child(args, _wave8_binding(), _WAVE8_CODES_PIN, _wave8_selection)


def _wave9_child(args):
    return _bound_child(args, _wave9_binding(), _WAVE9_CODES_PIN, _wave9_selection)


def _run_bound_exclusion(
    candidates_path,
    template_path,
    data_dir,
    roles_csv,
    upstream_repo,
    stop,
    expected_binding,
    child,
    make_receipt,
    hold,
):
    try:
        binding = {
            "assembly_sha256": stop.assembly_sha256,
            "candidate_sha256": stop.candidate_sha256,
            "template_sha256": stop.template_sha256,
            "protection_sha256": _hash(_json(stop.protection)),
        }
        if binding != expected_binding:
            raise ValueError(hold)
        template = template_path.read_bytes()
        if _hash(template) != stop.template_sha256:
            raise ValueError(hold)
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            request = {
                "binding": binding,
                "protection": stop.protection,
                "codes": dict(stop.corpus.select("example_id", "code").iter_rows()),
            }
            (directory / "request.json").write_bytes(_json(request))
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "labor_market_embeddings.synthetic_naics.scale_release",
                    child,
                    directory,
                    candidates_path,
                    template_path,
                    data_dir,
                    roles_csv,
                    upstream_repo,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            wire = (directory / "survivors.jsonl").read_bytes()
            raw = (directory / "counts.json").read_bytes()
            receipt = json.loads(raw)
            expected = make_receipt(
                binding,
                json.loads(template)["baseline_sha256"],
                wire,
                receipt["selection"]["excluded_synthetic_rows"],
            )
            if raw != _json(expected):
                raise ValueError(hold)
            return wire, expected
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001, S110 - discard diagnostics
        pass
    raise ValueError(hold)


def run_wave8_contributor_exclusion(
    candidates_path: Path,
    template_path: Path,
    data_dir: Path,
    roles_csv: Path,
    upstream_repo: Path,
    *,
    stop: "Wave8Stop",
) -> tuple[bytes, dict]:
    """Return protected Wave 8 survivors and aggregate evidence from a fresh process."""
    return _run_bound_exclusion(
        candidates_path,
        template_path,
        data_dir,
        roles_csv,
        upstream_repo,
        stop,
        _wave8_binding(),
        "--wave8-child",
        _wave8_receipt,
        _WAVE8_HOLD,
    )


def run_wave9_contributor_exclusion(
    candidates_path: Path,
    template_path: Path,
    data_dir: Path,
    roles_csv: Path,
    upstream_repo: Path,
    *,
    stop: "Wave9Stop",
) -> tuple[bytes, dict]:
    """Return protected Wave 9 survivors and aggregate evidence from a fresh process."""
    return _run_bound_exclusion(
        candidates_path,
        template_path,
        data_dir,
        roles_csv,
        upstream_repo,
        stop,
        _wave9_binding(),
        "--wave9-child",
        _wave9_receipt,
        _WAVE9_HOLD,
    )


def _same_bound_artifacts(destination, payloads, *, expected_digests=False):
    folder = os.open(destination, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if set(os.listdir(folder)) != set(payloads):
            return False
        if not all(
            stat.S_ISREG(os.stat(name, dir_fd=folder, follow_symlinks=False).st_mode)
            for name in payloads
        ):
            return False
        for name, expected in payloads.items():
            fd = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder
            )
            with os.fdopen(fd, "rb") as source:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    return False
                if expected_digests:
                    actual = hashlib.file_digest(source, "sha256").hexdigest()
                else:
                    actual = source.read(len(expected) + 1)
                if actual != expected:
                    return False
        return True
    finally:
        os.close(folder)


# Frozen Wave 8 release code imports this original name.
_same_wave8_artifacts = _same_bound_artifacts


def _store_bound_stage(root, payloads, run_name):
    try:
        run = root.absolute() / run_name
        if run != run.resolve():
            return False
        run.mkdir(exist_ok=True)
        destination = run / "exclusion"
        with TemporaryDirectory(dir=run) as temporary:
            stage = Path(temporary) / "exclusion"
            stage.mkdir()
            for name, raw in payloads.items():
                (stage / name).write_bytes(raw)
            fd = os.open(run, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                if os.path.lexists(destination):
                    return _same_bound_artifacts(destination, payloads)
                stage.rename(destination)
            finally:
                os.close(fd)
        return True
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - fixed stage status
        return False


def _publish_bound_exclusion(stop, runner, run_name):
    """Publish a counts-only hold or the approved products from a verified stop."""
    try:
        with _suppress_comparison_output():
            upstream = Path(os.environ["NAICS_EMBEDDER_REPO"])
            wire, receipt = runner(
                stop.assembly / "candidates.jsonl",
                stop.assembly / "comparison-template.json",
                upstream / "data",
                upstream / "conf/data/index_roles.csv",
                upstream,
                stop=stop,
            )
            payloads = {"counts.json": _json(receipt), "survivors.jsonl": wire}
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - fixed stage hold
        _store_bound_stage(
            stop.artifact_root, {"counts.json": _json({"status": "hold"})}, run_name
        )
        return 1
    return 0 if _store_bound_stage(stop.artifact_root, payloads, run_name) else 1


def _store_wave8_stage(root, payloads):
    from .scale_wave8_requalification import RUN_NAME

    return _store_bound_stage(root, payloads, RUN_NAME)


def publish_wave8_exclusion(stop: "Wave8Stop") -> int:
    """Atomically publish the protected selection and its bound aggregate receipt."""
    from .scale_wave8_requalification import RUN_NAME

    return _publish_bound_exclusion(stop, run_wave8_contributor_exclusion, RUN_NAME)


def publish_wave9_exclusion(stop: "Wave9Stop") -> int:
    """Publish once under the Wave 9 release lock or verify the existing products."""
    from . import scale_wave9_requalification_release as scoped

    try:
        run = Path(stop.artifact_root).absolute() / scoped.source.RUN_NAME
        if run != run.resolve():
            return 1
        run.mkdir(exist_ok=True)
        scoped._gate(
            run,
            "exclusion",
            lambda: _wave9_exclusion_stage(stop, run),
            existing_only=False,
        )
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - fixed public status
        return 1
    return 0


def _wave9_exclusion_stage(stop, run):
    """Operate on the immutable exclusion stage while holding the release lock."""
    from . import scale_wave9_requalification_release as scoped
    from .scale_resume import _owned_path

    destination = _owned_path(run, "exclusion")
    pins = {
        "counts.json": scoped.COUNTS_SHA256,
        "survivors.jsonl": scoped.SURVIVOR_SHA256,
    }
    if destination.exists():
        if not _same_bound_artifacts(destination, pins, expected_digests=True):
            raise ValueError(_WAVE9_HOLD)
        return
    if any(
        os.path.lexists(run / stage)
        for stage in ("assembly", "qualification", "scoped-pass")
    ):
        raise ValueError(_WAVE9_HOLD)
    with _suppress_comparison_output():
        upstream = Path(os.environ["NAICS_EMBEDDER_REPO"])
        wire, receipt = run_wave9_contributor_exclusion(
            stop.assembly / "candidates.jsonl",
            stop.assembly / "comparison-template.json",
            upstream / "data",
            upstream / "conf/data/index_roles.csv",
            upstream,
            stop=stop,
        )
    payloads = {"counts.json": _json(receipt), "survivors.jsonl": wire}
    if any(_hash(raw) != pins[name] for name, raw in payloads.items()):
        raise ValueError(_WAVE9_HOLD)
    with TemporaryDirectory(dir=run) as temporary:
        stage = Path(temporary) / "exclusion"
        stage.mkdir()
        for name, raw in payloads.items():
            (stage / name).write_bytes(raw)
        stage.rename(destination)


def _publish_wave8_stage(root):
    from .scale_wave8_requalification import verify_wave8_stop

    try:
        with _suppress_comparison_output():
            stop = verify_wave8_stop(root)
    except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - fixed stage hold
        _store_wave8_stage(root, {"counts.json": _json({"status": "hold"})})
        return 1
    return publish_wave8_exclusion(stop)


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
    if sys.argv[1:2] == ["--wave9-child"]:
        sys.exit(_wave9_child(sys.argv[2:]))
    if sys.argv[1:2] == ["--wave8-child"]:
        sys.exit(_wave8_child(sys.argv[2:]))
    if sys.argv[1:2] == ["--wave8-stage"]:
        try:
            status = (
                _publish_wave8_stage(Path(sys.argv[2])) if len(sys.argv) == 3 else 1
            )
        except (Exception, pl.exceptions.PanicException):  # noqa: BLE001 - sanitized CLI boundary
            status = 1
        if status:
            print(_WAVE8_HOLD, file=sys.stderr)
        sys.exit(status)
    _audit_cli()
