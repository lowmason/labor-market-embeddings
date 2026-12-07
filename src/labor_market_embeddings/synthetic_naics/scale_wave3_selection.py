"""Replay the stopped selection and bind a counts-only comparison to its survivors."""

import io
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, gettempdir

import polars as pl

from . import scale_wave3 as wave3
from .cli import _hash, _json, _verified
from .scale_ledger import _dump
from .scale_release import (
    ROLE_COUNTS,
    SLOT_FORMAT,
    _comparison,
    _digest,
    candidate_bytes,
    comparison_template,
    coverage_report,
    select_corpus,
)
from .scale_requalification import _owned_path, _verified_node, score_cohort
from .scale_review import ReviewHistory, _joined, _pairs, read_review_history


@dataclass
class _Selection:
    ledger: object
    proposed: pl.DataFrame
    reviewed: dict
    history: ReviewHistory
    child: ReviewHistory
    pairs: list
    score: dict
    fresh: pl.DataFrame
    screen_receipt: dict
    screen_digest: str
    wave: int
    targets: tuple[str, ...]


def _prepare_selection(ledger, *, wave=3, targets=wave3.TARGETS, prior_corpus=None):
    full = ledger.read_full_screen()
    parent = ledger.parent_history
    child = read_review_history(ledger, require_latest=True)
    fresh = full.filter(pl.col("origin") == f"wave{wave}_fresh")
    screen, digest = ledger.read_screen_receipt(wave, 1)
    if _hash(_dump(fresh)) != screen["files"]["screened.jsonl"]:
        raise ValueError("Fresh selection differs from the verified cohort screen")
    score = score_cohort(fresh, child.judged, targets=targets)
    offset = max(parent.sequences.values())
    fresh_judged = child.judged.with_columns(
        pl.col("sequence", "generated_sequence", "dispatch_review_sequence") + offset
    )
    judged = pl.concat([parent.judged, fresh_judged], how="diagonal_relaxed")
    activities = pl.concat(
        [
            parent.activities.filter(~pl.col("code").is_in(targets)),
            child.activities,
        ],
        how="diagonal_relaxed",
    )
    opened = set(ledger.manifest.filter(pl.col("wave") <= wave)["code"])
    if set(activities["code"]) != opened or set(full["code"]) != opened:
        raise ValueError("Activity evidence must cover every opened code")
    _, reviewed = _joined(full, judged)
    boundaries = {rid for group in activities["boundary_review_ids"] for rid in group}
    pairs = _pairs(
        reviewed.values(),
        boundaries,
        continuation_review_ids=ledger.parent.opening.fresh_reviews
        | set(child.judged["review_id"]),
    )

    if prior_corpus is None:
        pins = ledger.policy["parent"]
        prior = pl.read_parquet(
            _verified(
                ledger.parent.root / "releases" / pins["release_id"],
                "corpus.parquet",
                pins["corpus_sha256"],
            )
        )
    else:
        prior = prior_corpus
    prior = prior.filter(~pl.col("code").is_in(targets))
    eligible = full.filter(pl.col("active") & pl.col("mechanically_eligible"))
    carried = prior.join(eligible.select("example_id"), on="example_id", how="semi")
    allowed = set(carried["example_id"]) | set(fresh["example_id"])
    pool = full.with_columns(
        (pl.col("active") & pl.col("example_id").is_in(allowed)).alias("active")
    )
    proposed = select_corpus(
        pool, judged, activities, ledger.manifest, recurring_pairs=pairs
    )
    selected_old = proposed.filter(~pl.col("code").is_in(targets))
    if not selected_old.sort("example_id").equals(carried.sort("example_id")):
        raise ValueError("Carried selection differs from its pinned row provenance")
    history = ReviewHistory(
        judged=judged,
        activities=activities,
        qualifications=parent.qualifications,
        evidence=parent.evidence,
        original_eligible=parent.original_eligible | child.original_eligible,
        sequences={**parent.sequences, f"w{wave:03d}-requalified": offset + 1},
    )
    return _Selection(
        ledger,
        proposed,
        reviewed,
        history,
        child,
        pairs,
        score,
        fresh,
        screen,
        digest,
        wave,
        targets,
    )


def _surviving_rows(proposed, wire):
    if wire is None:
        return proposed
    if not wire:
        return proposed.clear()
    try:
        rows = pl.read_ndjson(
            wire, schema={"example_id": pl.String, "description": pl.String}
        )
    except pl.exceptions.PolarsError as exc:
        raise ValueError("Invalid surviving candidate subset") from exc
    kept = proposed.join(rows.select("example_id"), on="example_id", how="semi")
    if candidate_bytes(kept) != wire:
        raise ValueError(
            "Surviving candidates must be an exact canonical subset of the proposal"
        )
    return kept


def _selected_coverage(selection, rows_by_code):
    coverage, live_audits = {}, []
    for audit in selection.history.activities.iter_rows(named=True):
        code = audit["code"]
        rows = rows_by_code[code]
        ids = {r["review_id"] for r in rows}
        counts = Counter(r["activity_id"] for r in rows)
        scope = audit["scope_exception"]
        coverage[code] = check = {
            "confirmed_activity_ids": sorted(counts),
            "scope_exception": scope,
            "selected_counts": {
                a: counts[a] for a in sorted(audit["confirmed_activity_ids"])
            },
            "passes": bool(
                audit["diversity_verified"] and len(counts) >= (1 if scope else 2)
            ),
        }
        selection.ledger.parent.opening.check_coverage(code, check, rows)
        if code in selection.targets:
            families = set(selection.ledger.design[code]["activities"])
            check["selected_counts"] = {a: counts[a] for a in sorted(families)}
            check["passes"] &= (
                not scope
                and set(counts) == families
                and min(counts.values(), default=0) >= 2
            )
        # Later waves reuse only the live portion of the immutable audit. Judgments
        # and past audit digests stay available for denominators and confusion history.
        live_audits.append(
            {
                **audit,
                "confirmed_activity_ids": sorted(counts),
                "review_ids": sorted(ids),
                "boundary_review_ids": sorted(
                    ids.intersection(audit["boundary_review_ids"])
                ),
                "rejected_review_ids": [],
            }
        )
    return coverage, pl.DataFrame(
        live_audits, schema=selection.history.activities.schema, strict=False
    )


def _score_selection(selection, survivors):
    corpus = _surviving_rows(selection.proposed, survivors)
    rows_by_code = defaultdict(list)
    live_reviews = {}
    for eid in corpus["example_id"]:
        row = selection.reviewed[eid]
        live_reviews[row["review_id"]] = eid
        rows_by_code[row["code"]].append(row)
    coverage, activities = _selected_coverage(selection, rows_by_code)
    pairs = []
    for pair in selection.pairs:
        witnesses = {
            code: sorted(live_reviews.keys() & set(ids))
            for code, ids in pair["resolution_review_ids"].items()
        }
        pairs.append(
            {
                **pair,
                "resolution_review_ids": witnesses,
                "status": "resolved" if all(witnesses.values()) else "open",
            }
        )
    pending = {c for c, a in coverage.items() if not a["passes"]}
    for pair in pairs:
        pending.update(c for c, ids in pair["resolution_review_ids"].items() if not ids)
    stop = selection.history.qualifications[-1]
    score = selection.score
    failed_rates = sorted(w for w, r in stop["wave_rates"].items() if not r["passes"])
    passes = (
        score["mechanical_pass"]
        and score["exact_pass"]
        and not pending
        and not failed_rates
    )
    occupied = set(corpus.select("code", "slot").iter_rows())
    gaps = [
        {"code": c, "slot": s}
        for c in sorted(coverage)
        for s in SLOT_FORMAT
        if (c, s) not in occupied
    ]
    witness_ids = {
        rid for p in pairs for ids in p["resolution_review_ids"].values() for rid in ids
    }
    child_result = selection.child.qualifications[-1]
    summary = {
        **child_result,
        "wave": selection.wave,
        "dispatch": f"w{selection.wave:03d}-requalified",
        "sequence": selection.history.sequences[f"w{selection.wave:03d}-requalified"],
        "decision": "pass" if passes else "stop",
        "first_round": stop["first_round"],
        "wave_rates": stop["wave_rates"],
        "failed_rate_waves": failed_rates,
        "pending_semantic_codes": sorted(pending),
        "exhausted_semantic_codes": sorted(pending),
        "quota_deficits": gaps,
        "repairs": [{**gap, "reason": "quota"} for gap in gaps],
        "activity_coverage": coverage,
        "recurring_pairs": pairs,
        "resolution_examples": {rid: live_reviews[rid] for rid in sorted(witness_ids)},
    }
    history = replace(
        selection.history,
        activities=activities,
        qualifications=[*selection.history.qualifications, summary],
    )
    counts = {
        "attempted": selection.fresh.height,
        "generated": selection.fresh.filter(
            pl.col("response_status") == "generated"
        ).height,
        "eligible": sum(c["eligible"] for c in score["by_code"].values()),
        "reviewed": score["overall"]["reviewed"],
        "exact": score["overall"]["exact"],
        "admitted": sum(len(rows_by_code[c]) for c in selection.targets),
    }
    cohort_counts = (
        selection.fresh.with_columns(
            pl.col("example_id").is_in(set(corpus["example_id"])).alias("admitted")
        )
        .group_by("code", "format")
        .agg(
            pl.len().alias("attempted"),
            (pl.col("response_status") == "generated").sum().alias("generated"),
            pl.col("mechanically_eligible").sum().alias("eligible"),
            pl.col("admitted").sum(),
        )
        .sort("code", "format")
        .to_dicts()
    )
    for group in cohort_counts:
        counts_for_format = score["by_code"][group["code"]]["by_format"][
            group["format"]
        ]
        group.update(
            reviewed=counts_for_format["reviewed"], exact=counts_for_format["exact"]
        )
    report = {
        **score,
        "cohort_counts_by_code_format": cohort_counts,
        "counts": counts,
        "assembly_admitted": corpus.height,
        "activity_coverage": coverage,
        "recurring_pairs": pairs,
        "quota_deficits": gaps,
        "activity_pass": all(c["passes"] for c in coverage.values()),
        "confusion_pass": all(p["status"] == "resolved" for p in pairs),
        "precomparison_pass": passes,
        "fitting_status": "out_of_scope",
        "inventory_status": "partial",
        **{
            k: child_result[k]
            for k in ("secondary_reviews", "disagreements", "adjudications")
        },
    }
    return corpus, report, history


def build_selection(ledger, survivors: bytes | None):
    """Reconstruct the proposal and evaluate every gate on its exact surviving subset."""
    return _score_selection(_prepare_selection(ledger), survivors)


def _validate_remediation(evidence, proposed, surviving, historical_digest):
    excluded = proposed.height - surviving.height
    expected = {
        "schema_version": 1,
        "historical_comparison_sha256": historical_digest,
        "proposed_candidate_sha256": _hash(candidate_bytes(proposed)),
        "surviving_candidate_sha256": _hash(candidate_bytes(surviving)),
        "proposed_count": proposed.height,
        "surviving_count": surviving.height,
        "excluded_synthetic_rows": excluded,
        "net_quota_change": -excluded,
    }
    queries = evidence.get("matched_queries") if isinstance(evidence, dict) else None
    if (
        not isinstance(queries, dict)
        or queries.keys() != ROLE_COUNTS.keys()
        or any(
            type(n) is not int or not 0 <= n <= ROLE_COUNTS[role]
            for role, n in queries.items()
        )
        or bool(sum(queries.values())) != bool(excluded)
        or _json(evidence) != _json({**expected, "matched_queries": queries})
    ):
        raise ValueError("Invalid counts-only remediation or candidate binding")


def exact_contributors(descriptions, role_queries, normalize_text, *, chunk_size=1024):
    """Mark all contributing rows in memory and count each matching held-out query once."""
    if chunk_size < 1:
        raise ValueError("Positive chunk size required")
    texts = pl.Series(
        [f" {normalize_text(text)} " for text in descriptions], dtype=pl.String
    )
    contributors = [False] * len(texts)
    counts = {}
    for role, queries in role_queries.items():
        patterns = Counter(f" {normalize_text(query)} " for query in queries)
        if "  " in patterns:
            raise ValueError("Unexpected empty normalized query")
        found = set()
        for start in range(0, len(texts), chunk_size):
            matches = texts.slice(start, chunk_size).str.extract_many(
                list(patterns), overlapping=True
            )
            for index, hits in enumerate(matches.to_list(), start=start):
                if hits:
                    contributors[index] = True
                    found.update(hits)
        counts[role] = sum(patterns[query] for query in found)
    return contributors, counts


def _historical_check(ledger):
    pins = ledger.policy["parent"]
    path = _owned_path(
        ledger.root.parent, Path("operator/historical/reproduction.json")
    )
    raw = _verified(path.parent, path.name, wave3.HISTORICAL_SHA256)
    reproduction = json.loads(raw)
    comparison = {
        k: reproduction[k]
        for k in (
            "schema_version",
            "assembly_sha256",
            "baseline_sha256",
            "input_sha256",
            "baseline",
            "augmented",
        )
    }
    expected = {
        **comparison,
        "assembly_receipt_sha256": pins["assembly_receipt_sha256"],
        "comparison_receipt_sha256": pins["comparison_sha256"],
        "corpus_sha256": pins["corpus_sha256"],
        "synthetic_contributing_rows": reproduction.get("synthetic_contributing_rows"),
    }
    count = expected["synthetic_contributing_rows"]
    if (
        reproduction != expected
        or _hash(_json(comparison)) != pins["comparison_sha256"]
        or comparison["assembly_sha256"] != pins["assembly_sha256"]
        or type(count) is not int
        or not 0 < count <= comparison["augmented"]["candidate_count"]
    ):
        raise ValueError(
            "Historical reproduction differs from stopped assembly or comparison"
        )
    return _hash(raw)


def _node(ledger, stage, metadata, files, *, publish):
    key = f"{stage}/{_hash(_json(metadata))}"
    node = _owned_path(ledger.root, key)
    if node.exists():
        if {p.name for p in node.iterdir()} != {"receipt.json", *files}:
            raise ValueError("Incomplete or unexpected assembly or qualification files")
        receipt = _verified_node(ledger, key, metadata, files)
    elif publish:
        receipt = ledger._publish_node(key, metadata, files)
    else:
        raise ValueError(f"Missing frozen {stage} evidence")
    return node, _hash(_json(receipt))


def _proposal(selection, *, publish):
    ledger = selection.ledger
    screen, digest = selection.screen_receipt, selection.screen_digest
    wire = candidate_bytes(selection.proposed)
    identity = {
        "cohort_sha256": ledger.prepare_sha256,
        "parent_pins": ledger.policy["parent"],
        "preflight_sha256": ledger.policy["preflight_sha256"],
        "screen_sha256": digest,
        "full_screen_sha256": screen["full_screen_sha256"],
        "request_and_response_sha256": screen["parents"],
        "design_audit_sha256": screen["review_evidence"],
        "historical_reproduction_sha256": _historical_check(ledger),
        "parent_qualifications_sha256": dict(ledger.parent_history.evidence),
        "fresh_qualification_sha256": dict(selection.child.evidence),
        "candidate_sha256": _hash(wire),
    }
    return _node(ledger, "proposals", identity, {}, publish=publish)


def publish_proposed(ledger) -> Path:
    """Freeze the proposal digest for the isolated exclusion pass."""
    with ledger._publication_lock():
        selection = _prepare_selection(ledger)
        return _proposal(selection, publish=True)[0]


@contextmanager
def staged_proposal(ledger):
    """Yield the verified proposal in a private temporary directory for one isolation run."""
    with ledger._publication_lock():
        selection = _prepare_selection(ledger)
        _proposal(selection, publish=False)
        wire = candidate_bytes(selection.proposed)
    base = Path(gettempdir()).resolve()
    if base.is_relative_to(ledger.root.parent.resolve()) or base.is_relative_to(
        ledger.parent.root.resolve()
    ):
        raise ValueError("Proposal staging must be outside the managed run directories")
    with (
        TemporaryDirectory(dir=base) as directory,
        NamedTemporaryFile(dir=directory, suffix=".jsonl") as staged,
    ):
        staged.write(wire)
        staged.flush()
        yield Path(staged.name)


def _assembly(selection, wire, remediation_raw, *, publish):
    ledger = selection.ledger
    proposal, proposal_digest = _proposal(selection, publish=False)
    corpus, report, history = _score_selection(selection, wire)
    remediation = json.loads(remediation_raw)
    _validate_remediation(
        remediation,
        selection.proposed,
        corpus,
        ledger.policy["parent"]["comparison_sha256"],
    )
    if _json(remediation) != remediation_raw:
        raise ValueError("Expected canonical counts-only remediation")
    buf = io.BytesIO()
    corpus.rechunk().write_parquet(buf)
    files = {
        "candidates.jsonl": wire,
        "corpus.parquet": buf.getvalue(),
        "remediation.json": remediation_raw,
        "summary.json": _json(report),
    }
    identity = {
        "cohort_sha256": ledger.prepare_sha256,
        "proposal_sha256": proposal.name,
        "proposal_receipt_sha256": proposal_digest,
        "candidate_sha256": _hash(wire),
        "corpus_sha256": _hash(files["corpus.parquet"]),
        "remediation_sha256": _hash(remediation_raw),
        "summary_sha256": _hash(files["summary.json"]),
    }
    assembly_digest = _hash(_json(identity))
    files["comparison-template.json"] = _json(
        comparison_template(corpus, assembly_digest)
    )
    path, digest = _node(ledger, "assemblies", identity, files, publish=publish)
    return path, digest, corpus, report, history, remediation


def publish_assembly(ledger, survivors_path: Path, remediation_path: Path) -> Path:
    """Freeze and score only the canonical subset attested by the isolated operator."""
    with ledger._publication_lock():
        selection = _prepare_selection(ledger)
        return _assembly(
            selection,
            survivors_path.read_bytes(),
            remediation_path.read_bytes(),
            publish=True,
        )[0]


def _bound_directory(root, collection, path):
    directory = Path(path).absolute()
    if not _digest(directory.name) or directory.parent != root.absolute() / collection:
        raise ValueError(f"Expected a bound {collection} directory")
    return _owned_path(root, Path(collection) / directory.name)


def _read_file(directory, filename, digest):
    path = _owned_path(directory, filename)
    return _verified(directory, path.name, digest)


def _replay_assembly(ledger, path, receipt_digest):
    directory = _bound_directory(ledger.root, "assemblies", path)
    if receipt_digest is None:
        receipt_digest = _hash(_owned_path(directory, "receipt.json").read_bytes())
    receipt = json.loads(_read_file(directory, "receipt.json", receipt_digest))
    wire = _read_file(
        directory, "candidates.jsonl", receipt["files"]["candidates.jsonl"]
    )
    remediation = _read_file(
        directory, "remediation.json", receipt["files"]["remediation.json"]
    )
    assembly = _assembly(_prepare_selection(ledger), wire, remediation, publish=False)
    if (directory, receipt_digest) != assembly[:2]:
        raise ValueError("Stale or swapped final assembly")
    return assembly


def _invalid_comparison_reason(evidence, assembly_id):
    if not isinstance(evidence, dict):
        return "comparison_invalid"
    if "assembly_sha256" in evidence and evidence["assembly_sha256"] != assembly_id:
        return "comparison_stale"
    for arm in ("baseline", "augmented"):
        receipt = evidence.get(arm)
        if isinstance(receipt, dict) and receipt.get("role_counts") != ROLE_COUNTS:
            return "comparison_role_coverage"
    return "comparison_invalid"


def _submitted_comparison(assembly, comparison_path):
    if comparison_path is None:
        return None, {}
    try:
        raw = comparison_path.read_bytes()
    except FileNotFoundError:
        return None, {
            "comparison_failure": "comparison_missing",
            "submitted_comparison_sha256": None,
        }
    path, _, corpus, *_ = assembly
    evidence = None
    try:
        evidence = json.loads(raw)
        if not isinstance(evidence, dict):
            raise TypeError("Expected a counts-only comparison")
        _comparison(corpus, path.name, evidence)
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        return None, {
            "comparison_failure": _invalid_comparison_reason(evidence, path.name),
            "submitted_comparison_sha256": _hash(raw),
        }
    return evidence, {}


def _qualification(ledger, assembly, comparison, *, publish, failure=None):
    path, digest, corpus, score, history, remediation = assembly
    status, evidence = _comparison(corpus, path.name, comparison)
    failure = failure or {}
    if failure:
        status = (
            "invalid"
            if failure["submitted_comparison_sha256"] is not None
            else "missing"
        )
    decision = "pass" if score["precomparison_pass"] and status == "clear" else "hold"
    coverage = coverage_report(
        corpus,
        ledger.manifest,
        history.qualifications,
        evidence,
        assembly_sha256=path.name,
    )
    blocking = set(coverage["blocking_gates"]) & {"unique_queries", "row_evidence"}
    if blocking:
        decision = "hold"
    bindings = {
        "cohort_sha256": ledger.prepare_sha256,
        "parent_stop_sha256": ledger.policy["parent"]["stop_sha256"],
        "assembly_sha256": path.name,
        "assembly_receipt_sha256": digest,
        "comparison_sha256": _hash(_json(evidence)),
        **failure,
        "decision": decision,
    }
    report = {
        **score,
        **coverage,
        **bindings,
        "cohort_by_code": score["by_code"],
        "status": "partial",
        "comparison_status": status,
        "remediation": remediation,
        "outstanding_reasons": [
            *(
                name
                for name in (
                    "activity_pass",
                    "confusion_pass",
                    "mechanical_pass",
                    "exact_pass",
                )
                if not score[name]
            ),
            *(
                ["historical_wave_rates"]
                if history.qualifications[-1]["failed_rate_waves"]
                else []
            ),
            *(
                [failure.get("comparison_failure", "comparison_" + status)]
                if status != "clear"
                else []
            ),
            *sorted(blocking),
        ],
    }
    files = {"report.json": _json(report), "comparison.json": _json(evidence)}
    node, _ = _node(
        ledger,
        "requalifications",
        {**bindings, "report_sha256": _hash(files["report.json"])},
        files,
        publish=publish,
    )
    return node / "receipt.json", corpus, report, history


def publish_qualification(
    ledger, assembly_path: Path, comparison_path: Path | None
) -> Path:
    """Replay the frozen assembly before publishing its clear or held decision."""
    with ledger._publication_lock():
        wave3.verify_fingerprints(ledger)
        assembly = _replay_assembly(ledger, assembly_path, None)
        comparison, failure = _submitted_comparison(assembly, comparison_path)
        return _qualification(
            ledger, assembly, comparison, publish=True, failure=failure
        )[0]


def verified_qualification(ledger, qualification_path: Path, expected_sha256: str):
    """Verify the named immutable receipt and rebuild both selections before dispatch."""
    path = Path(qualification_path)
    if path.name != "receipt.json":
        raise ValueError("Expected a wave 3 qualification receipt")
    directory = _bound_directory(ledger.root, "requalifications", path.parent)
    receipt = json.loads(_read_file(directory, "receipt.json", expected_sha256))
    if receipt.get("decision") != "pass":
        raise ValueError("Wave 3 continuation qualification is on hold")
    comparison = json.loads(
        _read_file(directory, "comparison.json", receipt["files"]["comparison.json"])
    )
    assembly = _replay_assembly(
        ledger,
        ledger.root / "assemblies" / receipt["assembly_sha256"],
        receipt["assembly_receipt_sha256"],
    )
    rebuilt, corpus, report, history = _qualification(
        ledger, assembly, comparison, publish=False
    )
    if rebuilt != directory / "receipt.json":
        raise ValueError("Qualification differs from the rebuilt decision")
    if report["decision"] != "pass":
        raise ValueError("Wave 3 continuation qualification is on hold")
    return corpus, report, history
