"""Counts-only handoff, survivor qualification, and initial Wave 8 release."""

import fcntl
import io
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from . import scale_release as release
from . import scale_wave7_requalification as source
from .cli import _hash, _json
from .scale_wave7_requalification_qualification import _publish_node, verify_preflight

# Installed only after the independent live reviews are complete.
REPLAY_SHA256 = "4fd567876013e3d6a803e41ac50430d5bc5453ab55befc79bd8f55019f257256"
DESIGN_AUDIT_SHA256 = "b5cc0ea8f5e405d0e60c3627355ee778ee06b85c2f2a4e5e32f00814e329e014"


def survivor_subset(proposed, wire):
    """Recover full proposed rows using the exact canonical isolated output."""
    ids = [json.loads(line)["example_id"] for line in wire.splitlines()]
    survivors = proposed.filter(pl.col("example_id").is_in(ids))
    if release.candidate_bytes(survivors) != wire:
        raise ValueError("Survivors differ from canonical synthetic subset")
    return survivors


def _prior_witnesses(q):
    """Rebuild the latest signed activity decisions for every Wave 7 code."""
    selected = {r["example_id"]: r for r in q.corpus.iter_rows(named=True)}
    accepted, judgments = {}, {}
    for index, tranche in enumerate(source.execution.TRANCHES):
        pin = source._ROUND_PINS["qualifications"][index]
        receipt, files = source._receipt_files(q.root, f"qualifications/{tranche}", pin)
        label_pin = receipt["parents"]["review-labels"]
        _, labels = source._receipt_files(q.root, f"review-labels/{tranche}", label_pin)
        for line in labels["judged.jsonl"].splitlines():
            row = json.loads(line)
            judgments[row["review_id"]] = {**row, "receipt_sha256": label_pin}
        for line in files["activities.jsonl"].splitlines():
            audit = json.loads(line)
            accepted[audit["code"]] = source._audited_incumbents(
                audit, judgments, selected, pin
            )
    groups = defaultdict(set)
    for code, ids in accepted.items():
        for eid in ids:
            groups[code, selected[eid]["activity_id"]].add(eid)
    return groups


def _required_groups(q, proposed, summary):
    groups = list(_prior_witnesses(q).values())
    for record in q.design["records"]:
        groups.append(set(record["witness_ids"]) & q.source.audited[record["code"]])
    fresh = set(q.new["example_id"])
    for eid in proposed["example_id"]:
        if eid in fresh:
            groups.append({eid})
    for pair in summary["recurring_pairs"]:
        for review_ids in pair["resolution_review_ids"].values():
            groups.append({summary["resolution_examples"][rid] for rid in review_ids})
    return groups


def exclusion_handoff(q, proposal, *, existing_only=False):
    """Freeze both synthetic arms and return the isolated comparator's keyword inputs."""
    corpus, summary, _ = proposal
    if summary["decision"] != "pass":
        raise ValueError("Provisional semantic qualification held")
    _, files = source._receipt_files(q.run, "proposal", q.nodes["proposal"])
    if (
        not pl.read_parquet(files["corpus.parquet"]).equals(corpus)
        or _json(summary) != files["summary.json"]
    ):
        raise ValueError("Provisional selection differs from locked proposal")
    handoff = q.run / "exclusion-handoff"
    payload = {}
    result = {}
    replay_path = f"{source._HANDOFF}/cold-replay.json"
    cold = json.loads(
        source._owned_bytes(q.root.parent, replay_path, source._PINS[replay_path])
    )
    held_dir = (
        source._owned_path(q.root, "assemblies") / cold["assembly"].rsplit("/", 1)[-1]
    )
    if str(held_dir) != cold["assembly"]:
        raise ValueError("Invalid held assembly path")
    for name, frame, assembly in (
        ("held", q.corpus, held_dir.name),
        ("proposed", corpus, q.nodes["proposal"]),
    ):
        wire = release.candidate_bytes(frame)
        template = _json(release.comparison_template(frame, assembly))
        if name == "held":
            for filename, expected in (
                ("candidates.jsonl", wire),
                ("comparison-template.json", template),
            ):
                actual = source._owned_bytes(
                    q.root,
                    held_dir.relative_to(q.root) / filename,
                    cold["digests"]["assembly"][filename],
                )
                if actual != expected:
                    raise ValueError(
                        "Historical handoff differs from canonical selection"
                    )
        for suffix, data in (("candidates", wire), ("template", template)):
            key = f"{name}_{suffix}"
            payload[key] = data
            result[key] = handoff / key
        result[f"{name}_template_sha256"] = _hash(template)
    _publish_node(
        q.run,
        handoff.name,
        payload,
        {"proposal": q.nodes["proposal"]},
        existing_only=existing_only,
    )
    predecessor = set(q.ledger.manifest.filter(pl.col("wave") < 7)["code"])
    protected = set(q.corpus.filter(pl.col("code").is_in(predecessor))["example_id"])
    if len(protected) != 14937:
        raise ValueError("Unexpected protected predecessor count")
    return {
        **result,
        "protected_ids": protected,
        "required_witness_groups": _required_groups(q, corpus, summary),
    }


def _counts_only(receipt, held, proposed, survivors, handoff):
    zero = {role: {"exact": 0, "near_duplicate": 0} for role in release.ROLE_COUNTS}
    expected = {
        "validation": {"exact": 1, "near_duplicate": 0},
        "test": {"exact": 3, "near_duplicate": 0},
    }
    envelope = {
        "schema_version": 1,
        "method": release.METHOD,
        "input_sha256": release.INPUT_SHA256,
        "baseline_sha256": _hash(_json(release.INPUT_SHA256)),
        "role_counts": release.ROLE_COUNTS,
        "baseline_match_counts": zero,
    }
    for key, frame in (("held", held), ("proposed", proposed)):
        template = json.loads(handoff[f"{key}_template"].read_bytes())
        pin = handoff[f"{key}_template_sha256"]
        if _hash(_json(template)) != pin:
            raise ValueError("Comparison template changed")
        envelope[f"{key}_template_sha256"] = pin
        arm = receipt[key]
        counts = arm["match_counts"]
        if key == "held" and counts != expected:
            raise ValueError("Historical comparison counts changed")
        if set(counts) != set(zero) or any(
            set(counts[k]) != set(zero[k])
            or type(counts[k]["exact"]) is not int
            or not 0 <= counts[k]["exact"] <= release.ROLE_COUNTS[k]
            or counts[k]["near_duplicate"] != 0
            for k in zero
        ):
            raise ValueError("Invalid exact contributor counts")
        n = arm["survivor_count"]
        if (
            type(n) is not int
            or not 0 <= n <= frame.height
            or not release._digest(arm["survivor_sha256"])
        ):
            raise ValueError("Invalid exclusion totals")
        if key == "proposed" and (
            n != survivors.height
            or _hash(release.candidate_bytes(survivors)) != arm["survivor_sha256"]
        ):
            raise ValueError("Survivor selection changed")
        envelope[key] = {
            "assembly_sha256": template["assembly_sha256"],
            "candidate_sha256": template["augmented"]["candidate_sha256"],
            "candidate_count": frame.height,
            "excluded_synthetic_rows": frame.height - n,
            "survivor_count": n,
            "survivor_sha256": arm["survivor_sha256"],
            "match_counts": counts,
            "contributors_match_counts": counts,
            "survivors_match_counts": zero,
        }
    if _json(envelope) != _json(receipt):
        raise ValueError("Invalid counts-only exclusion receipt")


def _surviving_pairs(q, ids, summary):
    from . import scale_review as review
    from .scale_wave7_requalification_qualification import global_pairs

    history = [{**q.prior[r["example_id"],], **r} for r in q.history]
    keys = {r["example_id"]: r for r in q.key.iter_rows(named=True)}
    for row in q.new.filter(pl.col("mechanically_eligible")).iter_rows(named=True):
        key = keys[row["example_id"]]
        assigned = q.assignments[key["review_id"]]
        history.append(
            {
                **row,
                **key,
                "assigned_code": assigned,
                "outcome": review._outcome(row["code"], assigned),
                "independent_exact": all(
                    q.decisions[key[k]]["assigned_code"] == row["code"]
                    for k in ("review_id", "second_review_id")
                ),
                "sequence": 28,
                "generated_sequence": 28,
                "dispatch_review_sequence": 27,
            }
        )
    for row in history:
        row["active"] = row["example_id"] in ids
    pairs = global_pairs(history, set(summary["resolution_examples"]))
    if (
        len(pairs) != 9
        or any(p["status"] != "resolved" for p in pairs)
        or [p["codes"] for p in pairs]
        != [p["codes"] for p in summary["recurring_pairs"]]
    ):
        raise ValueError("Surviving pair evidence fails qualification")
    return pairs


def survivor_proposal(q, proposal, wire, exclusion, *, existing_only=False):
    """Requalify exactly the isolated synthetic subset and bind its final handoff."""
    proposed, summary, _ = proposal
    handoff = exclusion_handoff(q, proposal, existing_only=existing_only)
    survivors = survivor_subset(proposed, wire)
    _counts_only(exclusion, q.corpus, proposed, survivors, handoff)
    ids = set(survivors["example_id"])
    if not handoff["protected_ids"] <= ids or any(
        ids.isdisjoint(g) for g in handoff["required_witness_groups"]
    ):
        raise ValueError("Required protected row or semantic witness lost")
    protected = pl.col("example_id").is_in(list(handoff["protected_ids"]))
    if not survivors.filter(protected).equals(
        q.corpus.filter(protected).sort("code", "slot")
    ):
        raise ValueError("Protected predecessor fields changed")
    manifest = q.ledger.manifest.filter(pl.col("wave") <= 7)
    occupied = set(survivors.select("code", "slot").iter_rows())
    if len(occupied) != survivors.height or any(
        source.SLOT_FORMAT.get(slot) != fmt
        for slot, fmt in survivors.select("slot", "format").iter_rows()
    ):
        raise ValueError("Invalid survivor slots")
    summary = {
        **summary,
        "recurring_pairs": _surviving_pairs(q, ids, summary),
        "quota_deficits": [
            {"code": code, "slot": slot}
            for code in sorted(manifest["code"])
            for slot in sorted(source.SLOT_FORMAT)
            if (code, slot) not in occupied
        ],
    }
    report = release.coverage_report(survivors, manifest, [summary], None)
    if set(report["blocking_gates"]) - {
        "full_inventory",
        "quota_slots",
        "comparison_pending",
    }:
        raise ValueError("Surviving selection fails qualification")
    buffer = io.BytesIO()
    survivors.write_parquet(buffer)
    parents = {"proposal": q.nodes["proposal"], "exclusion": _hash(_json(exclusion))}
    assembly = _hash(
        _json(
            {
                **parents,
                "corpus_sha256": _hash(buffer.getvalue()),
                "summary_sha256": _hash(_json(summary)),
            }
        )
    )
    files = {
        "corpus.parquet": buffer.getvalue(),
        "summary.json": _json(summary),
        "coverage.json": _json(report),
        "candidates.jsonl": wire,
        "comparison-template.json": _json(
            release.comparison_template(survivors, assembly)
        ),
    }
    _publish_node(
        q.run, "survivor-proposal", files, parents, existing_only=existing_only
    )
    return survivors, summary, assembly


def _operator(q, name):
    return source._owned_path(q.run, f"operator/{name}").read_bytes()


@contextmanager
def _release_lock(run):
    fd = os.open(run, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def record_hold(q, stage):
    """Serialize a pre-export stop with initial publication."""
    with _release_lock(q.run):
        if source._owned_path(q.run, "wave8-initial").exists():
            raise ValueError("Initial Wave 8 export already exists")
        return _record_hold(q.run, q.request_digest, stage)


def _record_hold(run, request_digest, stage):
    """Record a counts-only stop after a failed operator gate."""
    if stage not in {
        "provisional",
        "exclusion",
        "survivor",
        "comparison",
        "replay",
        "design",
        "dispatch",
    }:
        raise ValueError("Unknown release hold stage")
    receipt = {
        "schema_version": 1,
        "stage": stage,
        "decision": "hold",
        "initial_wave8_exports": 0,
        "fitting_status": "out_of_scope",
    }
    return _publish_node(
        run,
        "release-hold",
        {"hold.json": _json(receipt)},
        {"requests": request_digest},
    )


def _require_no_hold(q):
    if source._owned_path(q.run, "release-hold").exists():
        raise ValueError("Release is held")


def final_report(q, corpus, summary, assembly, *, existing_only=False):
    """Freeze the full manifest report after the isolated final comparison."""
    from .scale_wave5_release import verify_clear_comparison

    raw = _operator(q, "comparison.json")
    verify_clear_comparison(corpus, assembly, raw)
    report = release.coverage_report(
        corpus, q.ledger.manifest, [summary], json.loads(raw), assembly_sha256=assembly
    )
    _publish_node(
        q.run,
        "final-report",
        {"coverage.json": _json(report)},
        {"assembly": assembly, "comparison": _hash(raw)},
        existing_only=existing_only,
    )
    return report, raw


def replay_packet(q, reviewer_id):
    """Rebuild locked stages; an independent reviewer additionally reruns isolation."""
    from .scale_review import _identity

    _require_no_hold(q)
    proposal = q.replay()
    audits = source._owned_path(q.run, "activity/audits.jsonl").read_bytes()
    actors = q.excluded | {
        _identity(json.loads(line)["auditor_id"]) for line in audits.splitlines()
    }
    if _identity(reviewer_id) in actors:
        raise ValueError("Independent replay reviewer required")
    wire = _operator(q, "survivors.jsonl")
    exclusion_raw = _operator(q, "exclusion.json")
    exclusion = json.loads(exclusion_raw)
    if exclusion_raw != _json(exclusion):
        raise ValueError("Noncanonical exclusion receipt")
    corpus, summary, assembly = survivor_proposal(
        q, proposal, wire, exclusion, existing_only=True
    )
    report, raw = final_report(q, corpus, summary, assembly, existing_only=True)
    evidence = {
        "assembly_sha256": assembly,
        "report_sha256": _hash(_json(report)),
        "exclusion_sha256": _hash(exclusion_raw),
        "comparison_sha256": _hash(raw),
        "survivor_wire_sha256": _hash(wire),
        "survivor_receipt_sha256": _hash(
            source._owned_path(q.run, "survivor-proposal/receipt.json").read_bytes()
        ),
        "qualification_receipts": dict(q.nodes),
    }
    return {
        "schema_version": 1,
        "decision": "pass",
        "reviewer_id": reviewer_id,
        **evidence,
        "checks": dict.fromkeys(
            (
                "provenance",
                "screening",
                "reviews",
                "survivor_assembly",
                "isolated_exclusion_reproduced",
                "zero_comparison_reproduced",
                "report_and_receipts_reproduced",
            ),
            True,
        ),
    }


@dataclass(frozen=True)
class QualificationPaths:
    root: Path
    run: Path
    design_path: Path


def _fresh_qualification(q):
    """Reopen the selected parent, run and source design exactly once."""
    from .scale_wave7_requalification_qualification import Qualification

    return Qualification(q.root, q.run, q.design_path)


def verified_pass(q, *, cold_sha256):
    """Verify the pinned approval against a newly reconstructed qualification."""
    return _pass_from_qualification(_fresh_qualification(q), cold_sha256)


def _pass_from_qualification(q, cold_sha256):
    from .scale_wave5_release import _approved_bytes

    if not release._digest(REPLAY_SHA256) or cold_sha256 != REPLAY_SHA256:
        raise ValueError("Missing or different independently pinned replay")
    _require_no_hold(q)
    raw = _approved_bytes(q.run, "operator/cold-review.json", cold_sha256)
    packet = replay_packet(q, json.loads(raw)["reviewer_id"])
    if raw != _json(packet):
        raise ValueError("Independent replay does not match rebuilt assembly")
    return {
        **packet,
        "stage": "wave7-requalification-pass",
        "cold_review_sha256": cold_sha256,
        "fitting_status": "out_of_scope",
        "status": "partial",
    }


def _authenticate_dispatch_paths(q, cold_sha256):
    """Recognize the approved local run before a failed parent check may write a hold."""
    if (
        q.root.absolute() != q.root.resolve()
        or q.run.absolute() != q.run.resolve()
        or q.root.name != source.execution.RUN_NAME
        or not q.root.is_dir()
        or q.run.absolute() != q.root.absolute().parent / source.RUN_NAME
    ):
        raise ValueError("Unexpected Wave 8 dispatch paths")
    # A mistyped source-design argument must never stop a legitimate release.
    source._owned_bytes(q.design_path.parent, q.design_path.name, source.DESIGN_SHA256)
    verify_preflight(q.design_path)
    source._owned_bytes(q.design_path.parent, "source-audit.json", source.AUDIT_SHA256)
    cold = json.loads(
        source._owned_bytes(q.run, "operator/cold-review.json", cold_sha256)
    )
    request_digest = cold["qualification_receipts"]["requests"]
    request = json.loads(
        source._owned_bytes(q.run, "requests/receipt.json", request_digest)
    )
    if request["design_sha256"] != source.DESIGN_SHA256:
        raise ValueError("Unexpected source design in frozen requests")
    return request_digest


def dispatch_wave8(q, *, cold_sha256, audit_sha256, reopen=False):
    """Export or verify the one initial tranche using externally pinned approvals."""
    if not release._digest(REPLAY_SHA256) or cold_sha256 != REPLAY_SHA256:
        raise ValueError("Missing or different independently pinned replay")
    if not release._digest(DESIGN_AUDIT_SHA256) or audit_sha256 != DESIGN_AUDIT_SHA256:
        raise ValueError("Missing or different independently pinned design audit")
    request_digest = _authenticate_dispatch_paths(q, cold_sha256)
    with _release_lock(q.run):
        _require_no_hold(q)
        published = source._owned_path(q.run, "wave8-initial").exists()
        try:
            fresh = _fresh_qualification(q)
            return _dispatch_verified(fresh, cold_sha256, audit_sha256, reopen)
        except (ValueError, KeyError, TypeError, OSError, pl.exceptions.PolarsError):
            if not reopen and not published:
                _record_hold(q.run, request_digest, "dispatch")
            raise


def _dispatch_verified(q, cold_sha256, audit_sha256, reopen):
    from .scale_design import validate_design
    from .scale_ledger import ReviewState, ScaleLedger, _dispatch
    from .scale_review import _identity
    from .scale_wave5_release import _approved_bytes

    passed = _pass_from_qualification(q, cold_sha256)
    pass_sha = _hash(_json(passed))
    _approved_bytes(q.run, "operator/pass.json", pass_sha)
    raw = _operator(q, "wave8-design.json")
    frames = {
        name: pl.read_parquet(
            source._owned_bytes(
                q.root.parent,
                f"scale-2022/{name}.parquet",
                source._PINS[f"scale-2022/{name}.parquet"],
            )
        )
        for name in ("manifest", "references")
    }
    manifest, refs = frames["manifest"], frames["references"]
    design = validate_design(manifest, refs, json.loads(raw), wave=8)
    codes = manifest.filter(pl.col("wave") == 8)["code"].to_list()
    if len(set(codes)) != 100 or len(codes) != 100 or raw != _json(design):
        raise ValueError("Invalid canonical Wave 8 design")
    signed = json.loads(
        _approved_bytes(q.run, "operator/wave8-design-audit.json", audit_sha256)
    )
    designers = signed["designers"]
    reviewer = signed["reviewer_id"]
    if (
        not isinstance(designers, list)
        or not designers
        or len({_identity(x) for x in [*designers, reviewer]}) != len(designers) + 1
    ):
        raise ValueError("Wave 8 design requires independent audit")
    binding = {
        "pass_sha256": pass_sha,
        "design_sha256": _hash(raw),
        **{
            f"{name}_sha256": source._PINS[f"scale-2022/{name}.parquet"]
            for name in ("manifest", "references")
        },
    }
    if _json(signed) != _json(
        {
            **binding,
            "decision": "approved",
            "schema_version": 1,
            "approved_codes": codes,
            "designers": designers,
            "reviewer_id": reviewer,
        }
    ):
        raise ValueError("Design audit differs from Wave 8 assembly or manifest")
    binding.update(
        cold_review_sha256=cold_sha256,
        design_audit_sha256=audit_sha256,
        assembly_sha256=passed["assembly_sha256"],
        comparison_sha256=passed["comparison_sha256"],
    )
    ledger = ScaleLedger(
        q.run, (q.ledger.config, refs, manifest, _hash(_json(binding)))
    )
    cohort = {code: design[code] for code in codes}
    name = _dispatch(8, 1, "initial")
    metadata, files = ledger._request_contents(
        name,
        8,
        1,
        "initial",
        cohort,
        ledger._initial_slots(cohort),
        {},
        ReviewState(evidence=(), released_wave=8),
    )
    if metadata["attempted"] != 2500 or set(metadata["batches"].values()) != set(codes):
        raise ValueError("Invalid Wave 8 request allocation")
    for code in codes:
        rows = [json.loads(line) for line in files[f"{code}.jsonl"].splitlines()]
        if sorted((r["slot"], r["format"]) for r in rows) != sorted(
            source.SLOT_FORMAT.items()
        ):
            raise ValueError("Invalid Wave 8 slot formats")
    files["dispatch.json"] = _json({**metadata, **binding, "manifest_order": codes})
    receipt = _publish_node(
        q.run, "wave8-initial", files, binding, existing_only=reopen
    )
    return {
        "request_receipt_sha256": receipt,
        "initial_batches": 100,
        "attempted": 2500,
        "manifest_order": codes,
    }
