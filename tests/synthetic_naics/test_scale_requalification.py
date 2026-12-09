"""Offline continuation contracts using a complete, fictional stopped parent."""

import json
import re
import shutil
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import (
    scale_cli,
)
from labor_market_embeddings.synthetic_naics import (
    scale_requalification as rq,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_release import publish_local
from labor_market_embeddings.synthetic_naics.scale_review import export_review, qualify

WATER, TOURS = "312112", "561520"
TARGETS = (WATER, TOURS)
DEFS = {
    WATER: 351,
    TOURS: 1684,
    "312111": 350,
    "424490": 1023,
    "561510": 1682,
    "561599": 1687,
    "487110": 1283,
}


def definition(code):
    return f"2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!{DEFS[code]}"


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


def finish_parent_round(ledger, number, design, *, unresolved=TARGETS):
    tranche = "initial" if number == 1 else "repair"
    args = (ledger, 1, number, tranche)
    name = f"w001-r{number}-{tranche}"
    receipt = ledger.requests(1, number, tranche, design)
    for batch, code in receipt["batches"].items():
        request = ledger.read_batch(batch)[0]
        responses = [
            {
                "example_id": eid,
                "description": f"Fictional product {code} {eid[:12]}",
                "response_status": "generated",
            }
            for eid in request["example_id"]
        ]
        ledger.ingest(
            batch,
            pl.DataFrame(responses).write_ndjson().encode(),
            "fixture-model",
            {"worker_id": "fixture-generator"},
        )
    ledger.screen(1, number, tranche)
    export_review(*args)
    decisions = []
    for phase in ("primary", "secondary"):
        packet = ledger.root / f"review-{phase}" / name / "packet.jsonl"
        for row in map(json.loads, packet.read_text().splitlines()):
            code = row["description"].split()[2]
            decisions.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": phase,
                    "assigned_code": code,
                    "rationale": "fictional evidence",
                    "reference_locator": definition(code),
                    "description_sha256": _hash(row["description"].encode()),
                    "model_version": "fiction",
                    "review_config": {"seed": 9},
                }
            )
    qualify(*args, judgments=write_lines(ledger.root / "judgments.jsonl", decisions))
    empty = write_lines(ledger.root / "empty.jsonl", [])
    qualify(*args, resolutions=empty)
    cards = json.loads(
        (ledger.root / "review-labels" / name / "audit.json").read_bytes()
    )
    checks = []
    for code, card in cards.items():
        rows = card["rows"]
        checks.append(
            {
                "code": code,
                "auditor_id": "parent-auditor",
                "independent_of_generation": True,
                "review_ids": [r["review_id"] for r in rows],
                "rejected_review_ids": [],
                "confirmed_activity_ids": sorted({r["activity_id"] for r in rows}),
                "scope_exception": None,
                "diversity_verified": code not in unresolved,
                "rationale": "overlapping outputs",
                "boundary_review_ids": [],
                "corrective_contrasts": [],
            }
        )
    return qualify(
        *args,
        resolutions=empty,
        activities=write_lines(ledger.root / "checks.jsonl", checks),
    )


@pytest.fixture(scope="module")
def stopped_parent(tmp_path_factory):
    return build_stopped_parent(tmp_path_factory.mktemp("parent"))


def build_stopped_parent(
    root, *, unresolved=TARGETS, opening_codes=TARGETS, third_wave=(), fourth_wave=()
):
    refs = [(c, "definition", f"Fictional definition {c}", definition(c)) for c in DEFS]
    refs.extend(
        [
            (WATER, "title", "Fictional title", definition(WATER)),
            (
                WATER,
                "index",
                "Uncited fictional eligible index",
                "fixture-uncited-index",
            ),
        ]
    )
    for code, indices in ((WATER, [3234, 3236]), (TOURS, [17520, 17521])):
        refs += [
            (
                code,
                "index",
                f"Fictional index {i}",
                f"2022_NAICS_Index_File.xlsx:2022NAICS!{i}",
            )
            for i in indices
        ]
    pl.DataFrame(
        refs, schema=["code", "kind", "text", "locator"], orient="row"
    ).write_parquet(root / "references.parquet")
    pl.DataFrame(
        [
            {
                "code": c,
                "sector_code": "31-33" if c.startswith("31") else c[:2],
                "wave": 1
                if c in opening_codes
                else 3
                if c in third_wave
                else 4
                if c in fourth_wave
                else 2,
            }
            for c in DEFS
        ]
    ).write_parquet(root / "manifest.parquet")
    design = {
        code: {
            "activities": {"a": "fictional work", "b": "other fictional work"},
            "activity_locators": {"a": [definition(code)], "b": [definition(code)]},
            "contrasts": [
                {
                    "activity_id": "a",
                    "alternative_code": "312111",
                    "distinguishing_fact": f"fixture boundary {i}",
                    "source_locators": [definition(code), definition("312111")],
                }
                for i in range(3)
            ],
        }
        for code in opening_codes
    }
    config = json.loads(scale_cli.SCALE_CONFIG.read_bytes())
    config["pilot_cohort"] = design
    (root / "config.json").write_bytes(_json(config))
    files = {p.name: _hash(p.read_bytes()) for p in root.iterdir()}
    (root / "receipt.json").write_bytes(
        _json({"schema_version": 1, "stage": "prepare", "files": files})
    )
    parent = scale_cli.open_ledger(root)
    for number in (1, 2, 3):
        result = finish_parent_round(parent, number, design, unresolved=unresolved)
    assert result == "stop"
    assembly = publish_local(parent)
    release = publish_local(parent, report=True)
    release_receipt = json.loads((release / "receipt.json").read_bytes())
    policy = json.loads(rq.POLICY.read_bytes())
    policy["parent"] = {
        "prepare_sha256": parent.prepare_sha256,
        "manifest_sha256": files["manifest.parquet"],
        "stop_sha256": _hash(
            (root / "qualifications/w001-r3-repair/receipt.json").read_bytes()
        ),
        "release_id": release.name,
        "snapshot_sha256": _hash((release / "receipt.json").read_bytes()),
        "report_sha256": release_receipt["files"]["report.json"],
        "corpus_sha256": release_receipt["files"]["corpus.parquet"],
        "assembly_sha256": assembly.name,
        "assembly_receipt_sha256": release_receipt["assembly_receipt_sha256"],
        "comparison_sha256": release_receipt["comparison_sha256"],
    }
    return root, policy


def positive_audit(packet):
    return {
        "design_sha256": packet["design_sha256"],
        "references_sha256": packet["references_sha256"],
        "auditor_id": "independent-fixture",
        "decisions": {
            code: {
                "approved": True,
                "activities": list(plan["activities"]),
                "scope_exception": plan.get("scope_exception"),
                "contrast_facts": [c["distinguishing_fact"] for c in plan["contrasts"]],
                "rationale": "Eligible evidence supports the proposed scope.",
            }
            for code, plan in packet["design"].items()
        },
    }


@pytest.mark.parametrize(
    "pin",
    [
        "prepare_sha256",
        "manifest_sha256",
        "stop_sha256",
        "snapshot_sha256",
        "report_sha256",
        "corpus_sha256",
        "assembly_receipt_sha256",
        "comparison_sha256",
    ],
)
def test_prepare_refuses_consistent_but_unpinned_parent(stopped_parent, tmp_path, pin):
    parent, original = stopped_parent
    policy = deepcopy(original)
    policy["parent"][pin] = "0" * 64
    child = tmp_path / "child"
    with pytest.raises(ValueError):
        rq.prepare_continuation(parent, child, policy=policy)
    assert not child.exists()


def test_prepare_rejects_nested_or_advanced_parent(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    with pytest.raises(ValueError):
        rq.prepare_continuation(parent, parent / "nested", policy=policy)
    copied = tmp_path / "parent"
    shutil.copytree(parent, copied)
    (copied / "requests/w002-r1-initial").mkdir()
    with pytest.raises(ValueError):
        rq.prepare_continuation(copied, tmp_path / "child", policy=policy)
    assert not (tmp_path / "child").exists()


def test_audit_is_required_and_bound_before_requests(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    packet = json.loads((child / "audit-packet.json").read_bytes())
    assert packet["references_sha256"] == _hash(
        (parent / "references.parquet").read_bytes()
    )
    assert packet["design_sha256"] == _hash(_json(packet["design"]))
    assert {r["kind"] for r in packet["evidence"]} == {"definition", "index"}
    audit = positive_audit(packet)
    path = tmp_path / "audit.json"
    with pytest.raises(FileNotFoundError):
        rq.freeze_cohort(parent, child, path, policy=policy)
    for patch in [
        {"approved": False},
        {"activities": []},
        {"contrast_facts": audit["decisions"][TOURS]["contrast_facts"][:2]},
        {"scope_exception": None},
        {"rationale": " "},
    ]:
        bad = deepcopy(audit)
        bad["decisions"][TOURS].update(patch)
        path.write_bytes(_json(bad))
        with pytest.raises(ValueError):
            rq.freeze_cohort(parent, child, path, policy=policy)
    for patch in [
        {"design_sha256": "stale"},
        {"references_sha256": "stale"},
        {"decisions": {}},
        {"auditor_id": policy["designer_ids"][0].upper()},
        {"auditor_id": policy["generator_ids"][0]},
    ]:
        path.write_bytes(_json({**audit, **patch}))
        with pytest.raises(ValueError):
            rq.freeze_cohort(parent, child, path, policy=policy)
    changed = deepcopy(policy)
    changed["design"][WATER]["contrasts"][0]["source_locators"].append(
        "2022_NAICS_Index_File.xlsx:2022NAICS!3234"
    )
    path.write_bytes(_json(audit))
    with pytest.raises(ValueError):
        rq.freeze_cohort(parent, child, path, policy=changed)
    assert not (child / "requests").exists()


def test_fixed_cohort_replays_without_extra_requests(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    run = tmp_path / "child"
    rq.prepare_continuation(parent, run, policy=policy)
    ledger = rq.open_continuation(parent, run, policy=policy)
    assert ledger.config["pilot_cohort"] == {}
    assert ledger.config["run_id"] != scale_cli.open_ledger(parent).config["run_id"]
    assert (run / "manifest.parquet").read_bytes() == (
        parent / "manifest.parquet"
    ).read_bytes()
    path = tmp_path / "audit.json"
    audit_bytes = _json(
        positive_audit(json.loads((run / "audit-packet.json").read_bytes()))
    )
    path.write_bytes(audit_bytes)
    receipt = rq.freeze_cohort(parent, run, path, policy=policy)
    assert receipt["attempted"] == 50
    assert set(receipt["batches"].values()) == {"312112", "561520"}
    assert receipt["audit_sha256"] == sha256(audit_bytes).hexdigest()
    directory = run / "requests/w001-r1-initial"
    original = (directory / "receipt.json").read_bytes()
    assert rq.freeze_cohort(parent, run, path, policy=policy) == receipt
    assert (directory / "receipt.json").read_bytes() == original
    assert set(receipt["batches"]) == {f"w001-r1-initial.{code}" for code in TARGETS}
    water = pl.read_ndjson(directory / f"{WATER}.jsonl").sort("slot")
    tours = pl.read_ndjson(directory / f"{TOURS}.jsonl").sort("slot")
    still = [1, 2, 3, 4, 9, 10, 11, 12, 13, 18, 19, 24, 25]
    assert water.filter(pl.col("activity_id") == "still")["slot"].to_list() == still
    assert set(water.filter(~pl.col("slot").is_in(still))["activity_id"]) == {
        "naturally_carbonated"
    }
    assert water["alternative_code"][-3:].to_list() == ["312111", "312111", "424490"]
    assert tours["alternative_code"][-3:].to_list() == ["561510", "561599", "487110"]
    assert set(tours["activity_id"]) == {"tour_assembly"}
    for rows in (water, tours):
        assert rows["slot"].to_list() == list(range(1, 26))
        assert (
            rows["format"].to_list()
            == ["short_phrase"] * 8
            + ["compact_description"] * 9
            + ["owner_style"] * 5
            + ["close_code"] * 3
        )
        assert set(rows["prompt_revision"]) == {"scale-w1-requal-v1"}
    with pytest.raises(ValueError):
        scale_cli.open_ledger(run)
    for args in [(1, 2, "repair"), (2, 1, "initial"), (1, 1, "extra")]:
        with pytest.raises(ValueError):
            ledger.requests(*args, {})
    assert sorted(p.name for p in (run / "requests").iterdir()) == ["w001-r1-initial"]


def test_fixed_cohort_replay_requires_original_audit_lock(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    run = tmp_path / "child"
    rq.prepare_continuation(parent, run, policy=policy)
    packet = json.loads((run / "audit-packet.json").read_bytes())
    path = tmp_path / "audit.json"
    path.write_bytes(_json(positive_audit(packet)))
    receipt = rq.freeze_cohort(parent, run, path, policy=policy)
    (locked_receipt,) = receipt["review_evidence"].keys()
    (run / locked_receipt).parent.rename(tmp_path / "missing-audit")
    with pytest.raises(ValueError, match="audit"):
        rq.freeze_cohort(parent, run, path, policy=policy)
    assert not (run / locked_receipt).exists()


def test_audit_rejects_locator_only_change_in_new_freeze(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    first = tmp_path / "first"
    rq.prepare_continuation(parent, first, policy=policy)
    initial = json.loads((first / "audit-packet.json").read_bytes())
    newer = deepcopy(policy)
    newer["design"][WATER]["contrasts"][0]["source_locators"].append(
        "2022_NAICS_Index_File.xlsx:2022NAICS!3234"
    )
    second = tmp_path / "second"
    rq.prepare_continuation(parent, second, policy=newer)
    changed = json.loads((second / "audit-packet.json").read_bytes())
    assert changed["design_sha256"] != initial["design_sha256"]
    assert changed["references_sha256"] == initial["references_sha256"]
    path = tmp_path / "stale.json"
    path.write_bytes(_json(positive_audit(initial)))
    with pytest.raises(ValueError, match="bind"):
        rq.freeze_cohort(parent, second, path, policy=newer)
    assert not (second / "requests").exists()


def test_prepare_uses_published_pins():
    project = scale_cli.SCALE_CONFIG.parent.parent
    findings = (project / "specs/findings/synthetic-naics-2022-scale-findings.md").read_text()
    pins = json.loads(rq.POLICY.read_bytes())["parent"]
    labels = {
        "prepare_sha256": "Prepare receipt",
        "manifest_sha256": "Wave manifest",
        "assembly_sha256": "Candidate assembly",
        "assembly_receipt_sha256": "Assembly receipt",
        "comparison_sha256": "Census comparison",
        "snapshot_sha256": "Snapshot receipt",
        "corpus_sha256": "Corpus Parquet",
        "report_sha256": "Report JSON",
    }
    for key, label in labels.items():
        assert f"| {label} | `{pins[key]}` |" in findings
    assert f"releases/{pins['release_id']}/" in findings
    assert (
        pins["stop_sha256"]
        == "5babc6691f1e9ce2eb98dd8620debb8b6152d214fa785b06f4326f4779731bfc"
    )


def test_prepare_rejects_stop_for_one_diversity_failure(tmp_path):
    parent = tmp_path / "parent"
    parent.mkdir()
    _, policy = build_stopped_parent(parent, unresolved=(WATER,))
    with pytest.raises(ValueError, match="diversity"):
        rq.prepare_continuation(parent, tmp_path / "child", policy=policy)


def test_fixed_cohort_cannot_dispatch_initial_before_audit(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    ledger = rq.open_continuation(parent, child, policy=policy)
    with pytest.raises(ValueError):
        ledger.requests(1, 1, "initial", policy["design"])
    assert not (child / "requests").exists()


def test_prepare_cli_loads_tracked_policy(stopped_parent, tmp_path, monkeypatch):
    from labor_market_embeddings.synthetic_naics import requalification_cli

    parent, policy = stopped_parent
    child = tmp_path / "child"
    args = ["--parent-run-dir", str(parent), "--run-dir", str(child)]
    with pytest.raises(ValueError, match="prepare receipt"):
        requalification_cli.main(["prepare", *args])
    tracked = tmp_path / "fixture-policy.json"
    tracked.write_bytes(_json(policy))
    monkeypatch.setattr(requalification_cli, "POLICY", tracked)
    requalification_cli.main(["prepare", *args])
    audit = tmp_path / "audit.json"
    audit.write_bytes(
        _json(positive_audit(json.loads((child / "audit-packet.json").read_bytes())))
    )
    requalification_cli.main(["requests", *args, "--audit", str(audit)])
    assert (child / "requests/w001-r1-initial/receipt.json").is_file()


def test_prepare_missing_parent_leaves_no_child(stopped_parent, tmp_path):
    _, policy = stopped_parent
    child = tmp_path / "child"
    with pytest.raises(FileNotFoundError):
        rq.prepare_continuation(tmp_path / "absent-parent", child, policy=policy)
    assert not child.exists()


def test_audit_water_rejection_with_approved_tour(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    audit = positive_audit(json.loads((child / "audit-packet.json").read_bytes()))
    audit["decisions"][WATER]["approved"] = False
    path = tmp_path / "audit.json"
    path.write_bytes(_json(audit))
    with pytest.raises(ValueError, match=WATER):
        rq.freeze_cohort(parent, child, path, policy=policy)
    assert not (child / "requests").exists()


def test_audit_packet_has_exact_cited_eligible_rows(stopped_parent, tmp_path):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    packet = json.loads((child / "audit-packet.json").read_bytes())
    expected = [
        (code, "definition", definition(code), f"Fictional definition {code}")
        for code in DEFS
    ]
    for code, indices in [(WATER, [3234, 3236]), (TOURS, [17520, 17521])]:
        expected.extend(
            (
                code,
                "index",
                f"2022_NAICS_Index_File.xlsx:2022NAICS!{i}",
                f"Fictional index {i}",
            )
            for i in indices
        )
    assert sorted(
        (row["code"], row["kind"], row["locator"], row["text"])
        for row in packet["evidence"]
    ) == sorted(expected)


@pytest.mark.parametrize("remove_audit", [False, True])
def test_fixed_cohort_response_blocks_lost_requests(
    stopped_parent, tmp_path, remove_audit
):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    audit = positive_audit(json.loads((child / "audit-packet.json").read_bytes()))
    path = tmp_path / "audit.json"
    path.write_bytes(_json(audit))
    rq.freeze_cohort(parent, child, path, policy=policy)
    ledger = rq.open_continuation(parent, child, policy=policy)
    batch = f"w001-r1-initial.{WATER}"
    responses = [
        {
            "example_id": eid,
            "response_status": "generated",
            "description": f"Fixture sample {eid[:10]}",
        }
        for eid in ledger.read_batch(batch)[0]["example_id"]
    ]
    ledger.ingest(
        batch,
        pl.DataFrame(responses).write_ndjson().encode(),
        "fixture-model",
        {"worker_id": "fixture-generator"},
    )
    (child / "requests" / rq.COHORT).rename(tmp_path / "lost-requests")
    if remove_audit:
        (child / rq.AUDIT).rename(tmp_path / "lost-audit")
        path.write_bytes(_json({**audit, "auditor_id": "second-auditor"}))
    with pytest.raises(ValueError, match="cohort"):
        rq.open_continuation(parent, child, policy=policy)
    with pytest.raises(ValueError, match="cohort"):
        rq.freeze_cohort(parent, child, path, policy=policy)
    assert not (child / "requests" / rq.COHORT).exists()
    assert (child / rq.AUDIT).exists() == (not remove_audit)


def test_fixed_cohort_retries_after_audit_only(stopped_parent, tmp_path, monkeypatch):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    path = tmp_path / "audit.json"
    path.write_bytes(
        _json(positive_audit(json.loads((child / "audit-packet.json").read_bytes())))
    )
    publish = rq.ScaleLedger._publish_node

    def interrupt(ledger, key, metadata, files):
        if key.startswith("requests/"):
            raise OSError("Interrupted before first request publication")
        return publish(ledger, key, metadata, files)

    with monkeypatch.context() as patch:
        patch.setattr(rq.ScaleLedger, "_publish_node", interrupt)
        with pytest.raises(OSError, match="Interrupted"):
            rq.freeze_cohort(parent, child, path, policy=policy)
    assert (child / rq.AUDIT / "receipt.json").is_file()
    assert not (child / "requests" / rq.COHORT).exists()
    assert rq.freeze_cohort(parent, child, path, policy=policy)["attempted"] == 50


def test_history_blocks_same_code_repeat_and_quarantines_cross_code():
    def attempt(eid, code, text, active=True, number=1):
        return {
            "example_id": eid,
            "code": code,
            "description": text,
            "active": active,
            "response_status": "generated",
            "wave": 1,
            "round": number,
            "slot": 1,
        }

    history = pl.DataFrame(
        [
            attempt("old-water", WATER, "Still water packing", False, 3),
            attempt("old-tours", TOURS, "Weekend tours"),
            attempt("other-only", "312111", "Rare fizz"),
            attempt("old-z-exact", "424490", "Wholesale shipment", number=2),
            attempt("old-a", "424490", "Wholesale shipment"),
        ]
    )
    fresh = pl.DataFrame(
        [
            attempt("a-fresh-copy", WATER, "STILL-WATER packing"),
            attempt("b-fresh-collision", TOURS, "rare fizz!"),
            attempt("c-new", WATER, "packaged spring water"),
        ]
    )
    refs = pl.DataFrame(
        [(c, "definition", f"Code {c}", definition(c)) for c in DEFS],
        schema=["code", "kind", "text", "locator"],
        orient="row",
    )
    full = rq.screen_requalification(
        history, fresh, refs, confirmed_ids={"old-z-exact"}
    )
    rows = {r["example_id"]: r for r in full.to_dicts()}
    assert set(rows) == set(history["example_id"]) | set(fresh["example_id"])
    assert not rows["a-fresh-copy"]["mechanically_eligible"]
    assert rows["old-water"]["mechanically_eligible"]
    assert not rows["old-water"]["active"] and not rows["old-tours"]["active"]
    for eid in ("other-only", "b-fresh-collision"):
        assert not rows[eid]["mechanically_eligible"]
        assert "cross_code_collision" in rows[eid]["rejection_reasons"]
    assert rows["old-z-exact"]["active"] and not rows["old-a"]["active"]
    assert rows["c-new"]["active"]
    assert full.equals(
        rq.screen_requalification(
            history.reverse(), fresh.reverse(), refs, confirmed_ids={"old-z-exact"}
        )
    )


@pytest.fixture(scope="module")
def fresh_cohort(stopped_parent, tmp_path_factory):
    parent, policy = stopped_parent
    root = tmp_path_factory.mktemp("fresh")
    child = root / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    audit = root / "audit.json"
    audit.write_bytes(
        _json(positive_audit(json.loads((child / "audit-packet.json").read_bytes())))
    )
    rq.freeze_cohort(parent, child, audit, policy=policy)
    return child


def child_case(stopped_parent, fresh_cohort, tmp_path):
    parent, policy = stopped_parent
    child = tmp_path / "child"
    shutil.copytree(fresh_cohort, child)
    return rq.open_continuation(parent, child, policy=policy)


def fixture_responses(ledger, code):
    batch = f"{rq.COHORT}.{code}"
    return [
        {
            "example_id": eid,
            "response_status": "generated",
            "description": f"Fresh work {code} {eid[:12]}",
        }
        for eid in ledger.read_batch(batch)[0]["example_id"]
    ]


def ingest_rows(ledger, code, rows, actor=None):
    return ledger.ingest(
        f"{rq.COHORT}.{code}",
        pl.DataFrame(rows, infer_schema_length=None).write_ndjson().encode(),
        "fixture-model",
        {"worker_id": actor or f"generator {code}"},
    )


def test_review_only_fresh_with_full_codebook(
    stopped_parent, fresh_cohort, tmp_path, monkeypatch
):
    from labor_market_embeddings.synthetic_naics import requalification_cli
    from labor_market_embeddings.synthetic_naics.review import _rank

    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    parent, policy = stopped_parent
    tracked = tmp_path / "policy.json"
    tracked.write_bytes(_json(policy))
    monkeypatch.setattr(requalification_cli, "POLICY", tracked)
    cli = ["--parent-run-dir", str(parent), "--run-dir", str(ledger.root)]
    history, parent_hash = scale_cli.open_ledger(parent).read_screen(1, 3, "repair")
    copy = history.filter(pl.col("code") == WATER)["description"][0]
    eligible = []
    for code in TARGETS:
        rows = fixture_responses(ledger, code)
        if code == WATER:
            rows[0]["description"] = copy.upper()
            rows[1].update(
                response_status="generation_error",
                description=None,
                diagnostic="timeout",
            )
            eligible.extend(rows[2:])
        else:
            eligible.extend(rows)
        settings = tmp_path / "generation.json"
        settings.write_bytes(_json({"worker_id": f"generator {code}"}))
        requalification_cli.main(
            [
                "ingest",
                *cli,
                "--batch-id",
                f"{rq.COHORT}.{code}",
                "--responses",
                str(write_lines(tmp_path / "responses.jsonl", rows)),
                "--model-version",
                "fixture",
                "--generation-config",
                str(settings),
            ]
        )
    requalification_cli.main(["screen", *cli])
    receipt = ledger.read_screen_receipt(1, 1, "initial")[0]
    assert receipt["parent_screen_sha256"] == parent_hash
    assert receipt["full_screen_sha256"] == _hash(rq._dump(ledger.read_full_screen()))
    assert receipt["first_round"]["eligible"] == 48
    water_counts = [r for r in receipt["counts"] if r["code"] == WATER]
    assert sum(r["attempted"] for r in water_counts) == 25
    assert sum(r["generated"] for r in water_counts) == 24
    assert sum(r["eligible"] for r in water_counts) == 23
    assert {
        r["example_id"] for r in receipt["rejections"] if r["origin"] == "fresh"
    } == {r["example_id"] for r in fixture_responses(ledger, WATER)[:2]}
    requalification_cli.main(["review", *cli])

    def packet(phase, filename):
        return [
            json.loads(line)
            for line in (ledger.root / f"review-{phase}" / rq.COHORT / filename)
            .read_text()
            .splitlines()
        ]

    primary_packet = packet("primary", "packet.jsonl")
    secondary_packet = packet("secondary", "packet.jsonl")
    primary_ids = [r["review_id"] for r in primary_packet]
    secondary_ids = [r["review_id"] for r in secondary_packet]
    seed = 20221205
    eligible_fresh_review_ids = {
        _rank(seed, "primary id", r["example_id"]) for r in eligible
    }
    close_review_ids, seeded_nonclose_review_ids = set(), set()
    for code in TARGETS:
        req = ledger.read_batch(f"{rq.COHORT}.{code}")[0]
        close_review_ids.update(
            _rank(seed, "second id", e)
            for e in req.filter(pl.col("format") == "close_code")["example_id"]
        )
        others = set(req.filter(pl.col("format") != "close_code")["example_id"]) & {
            r["example_id"] for r in eligible
        }
        sampled = min(others, key=lambda e: _rank(seed, "second subset", e))
        seeded_nonclose_review_ids.add(_rank(seed, "second id", sampled))
    assert set(primary_ids) == eligible_fresh_review_ids
    assert set(secondary_ids) == close_review_ids | seeded_nonclose_review_ids
    assert all(set(row) == {"review_id", "description"} for row in primary_packet)
    assert all(set(row) == {"review_id", "description"} for row in secondary_packet)
    assert {r["description"] for r in primary_packet} == {
        r["description"] for r in eligible
    }
    for phase in ("primary", "secondary"):
        assert {
            r["code"]
            for r in packet(phase, "codebook.jsonl")
            if r["kind"] == "definition"
        } == set(DEFS)
    # A consistent rewrite of the topmost receipt must still fail against original inputs.
    screen_path = ledger.root / "screens" / rq.COHORT / "receipt.json"
    screen_path.write_bytes(_json({**receipt, "full_screen_sha256": "0" * 64}))
    with pytest.raises(ValueError):
        ledger.read_screen(1, 1, "initial")


def test_incomplete_or_nonindependent_reviews_are_rejected(
    stopped_parent, fresh_cohort, tmp_path, monkeypatch
):
    from labor_market_embeddings.synthetic_naics import requalification_cli
    from labor_market_embeddings.synthetic_naics.scale_review import (
        lock_pass,
        read_review_history,
    )

    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    args = (ledger, 1, 1, "initial")
    child = ledger.root

    def payload(stage, name):
        return child / stage / rq.COHORT / name

    def write(name, rows):
        return write_lines(tmp_path / name, rows)

    for code in TARGETS:
        rows = fixture_responses(ledger, code)
        for bad in (
            rows[:-1],
            [*rows, rows[0]],
            [*rows[:-1], {**rows[-1], "example_id": "foreign"}],
        ):
            with pytest.raises(ValueError):
                ingest_rows(ledger, code, bad)
        with pytest.raises(ValueError, match="independent"):
            ingest_rows(ledger, code, rows, " INDEPENDENT-FIXTURE ")
        assert not (child / "responses" / f"{rq.COHORT}.{code}").exists()
        ingest_rows(ledger, code, rows)
    ledger.screen(1, 1, "initial")
    export_review(*args)
    passes = {}
    for phase in ("primary", "secondary"):
        rows = []
        for line in payload(f"review-{phase}", "packet.jsonl").read_text().splitlines():
            item = json.loads(line)
            code = item["description"].split()[2]
            rows.append(
                {
                    "review_id": item["review_id"],
                    "review_pass": phase,
                    "reviewer_id": phase,
                    "assigned_code": code,
                    "rationale": "fixture reason",
                    "reference_locator": definition(code),
                    "description_sha256": _hash(item["description"].encode()),
                }
            )
        passes[phase] = rows
    primary, secondary = passes["primary"], passes["secondary"]
    first = primary[0]
    other = next(c for c in TARGETS if c != first["assigned_code"])
    for bad in (
        primary[:-1],
        [{**first, "description_sha256": "wrong"}, *primary[1:]],
        [{**first, "reviewer_id": f" GENERATOR {other} "}, *primary[1:]],
    ):
        with pytest.raises(ValueError):
            lock_pass(*args, "primary", write("primary.jsonl", bad))
        assert not payload("locked-primary", "receipt.json").exists()
    lock_pass(*args, "primary", write("primary.jsonl", primary))
    with pytest.raises((FileNotFoundError, ValueError)):
        qualify(*args)
    with pytest.raises(ValueError):
        lock_pass(
            *args,
            "secondary",
            write("second.jsonl", [{**r, "reviewer_id": "PRIMARY"} for r in secondary]),
        )
    dispute = secondary[0]
    true_code = dispute["assigned_code"]
    dispute["assigned_code"] = next(c for c in TARGETS if c != true_code)
    parent, policy = stopped_parent
    policy_path = tmp_path / "policy.json"
    policy_path.write_bytes(_json(policy))
    monkeypatch.setattr(requalification_cli, "POLICY", policy_path)
    cli = ["--parent-run-dir", str(parent), "--run-dir", str(child)]
    requalification_cli.main(
        [
            "lock-pass",
            *cli,
            "--pass",
            "secondary",
            "--judgments",
            str(write("second.jsonl", secondary)),
        ]
    )
    requalification_cli.main(["qualify", *cli])
    dispute_id = json.loads(
        payload("review-disagreements", "packet.jsonl").read_bytes()
    )["review_id"]
    resolution = {
        "review_id": dispute_id,
        "assigned_code": true_code,
        "rationale": "evidence",
        "resolver_id": "resolver",
    }
    for rows in (
        [],
        [{**resolution, "resolver_id": "primary"}],
        [{**resolution, "resolver_id": f"generator {dispute['assigned_code']}"}],
    ):
        with pytest.raises(ValueError):
            qualify(*args, resolutions=write("res.jsonl", rows))
        assert not payload("review-labels", "receipt.json").exists()
    res = write("res.jsonl", [resolution])
    requalification_cli.main(["qualify", *cli, "--resolutions", str(res)])
    handoff = json.loads(payload("review-labels", "audit.json").read_bytes())
    checks = [
        {
            "code": c,
            "review_ids": [r["review_id"] for r in h["rows"]],
            "rejected_review_ids": [],
            "confirmed_activity_ids": sorted({r["activity_id"] for r in h["rows"]}),
            "scope_exception": h["plan"].get("scope_exception"),
            "diversity_verified": True,
            "rationale": "confirmed",
            "auditor_id": "activity auditor",
            "independent_of_generation": True,
            "boundary_review_ids": [],
            "corrective_contrasts": [],
        }
        for c, h in handoff.items()
    ]
    for actor in ("RESOLVER", "Primary", "SECONDARY", f"generator {checks[1]['code']}"):
        with pytest.raises(ValueError):
            qualify(
                *args,
                resolutions=res,
                activities=write(
                    "activities.jsonl", [{**checks[0], "auditor_id": actor}, checks[1]]
                ),
            )
        assert not payload("qualifications", "receipt.json").exists()
    with pytest.raises(ValueError):
        qualify(
            *args,
            resolutions=res,
            activities=write(
                "activities.jsonl",
                [{**checks[0], "review_ids": checks[0]["review_ids"][1:]}, checks[1]],
            ),
        )
    checks[0]["rejected_review_ids"] = [checks[0]["review_ids"].pop()]
    requalification_cli.main(
        [
            "qualify",
            *cli,
            "--resolutions",
            str(res),
            "--activities",
            str(write("activities.jsonl", checks)),
        ]
    )
    assert read_review_history(ledger, require_latest=True).judged.height == 50
    assert ledger._state(ledger._history()[0]).released_wave == 1
    # The generic scale audit accepts this overlap. Restoration must repeat the child's rule.
    path = payload("qualifications", "activities.jsonl")
    records = [json.loads(line) for line in path.read_text().splitlines()]
    records[0]["auditor_id"] = "PRIMARY"
    raw = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode()
    path.write_bytes(raw)
    receipt_path = payload("qualifications", "receipt.json")
    receipt = json.loads(receipt_path.read_bytes())
    receipt["files"]["activities.jsonl"] = _hash(raw)
    receipt_path.write_bytes(_json(receipt))
    with pytest.raises(ValueError, match="independent"):
        read_review_history(ledger, require_latest=True)


def test_review_only_bound_response_candidates_when_resuming_before_screen(
    stopped_parent, fresh_cohort, tmp_path
):
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    ingest_rows(ledger, WATER, fixture_responses(ledger, WATER))
    with pytest.raises(ValueError, match="Missing complete response"):
        ledger.screen(1, 1, "initial")
    batch = ledger.root / "responses" / f"{rq.COHORT}.{WATER}"
    path = batch / "candidates.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["description"] = "Changed after response import"
    write_lines(path, rows)
    receipt = json.loads((batch / "receipt.json").read_bytes())
    receipt["files"]["candidates.jsonl"] = _hash(path.read_bytes())
    (batch / "receipt.json").write_bytes(_json(receipt))
    parent, policy = stopped_parent
    with pytest.raises(ValueError):
        rq.open_continuation(parent, ledger.root, policy=policy)
    assert not (ledger.root / "screens").exists()


def test_history_blocks_reference_copies_and_retired_cross_label_repeats():
    definition_text = "Purifying filtering mineral supplies for delivery in reusable sealed storage containers"
    refs = pl.DataFrame(
        [
            (WATER, "definition", definition_text, "fixture-locator"),
            (TOURS, "definition", "Other fictional work", "other-locator"),
        ],
        schema=["code", "kind", "text", "locator"],
        orient="row",
    )

    def row(eid, code, text):
        return {
            "example_id": eid,
            "code": code,
            "description": text,
            "response_status": "generated",
            "wave": 1,
            "round": 1,
            "slot": 1,
        }

    historical = pl.DataFrame([row("retired", WATER, "Regional work")]).with_columns(
        pl.lit(False).alias("active")
    )
    fresh = pl.DataFrame(
        [
            row("same", WATER, "Regional Work!"),
            row("cross", TOURS, "regional work"),
            row("near", WATER, definition_text.replace("supplies", "supplyes")),
            row("exact", WATER, definition_text),
        ]
    )
    result = rq.screen_requalification(historical, fresh, refs, confirmed_ids=set())
    for candidate in result.iter_rows(named=True):
        assert not candidate["mechanically_eligible"]
        if candidate["example_id"] in ("near", "exact"):
            assert candidate["match_type"] == candidate["example_id"]
            assert candidate["match_locator"] == "fixture-locator"
        else:
            assert "cross_code_collision" in candidate["rejection_reasons"]


def test_review_only_available_close_rows_without_nonclose_pool(
    stopped_parent, fresh_cohort, tmp_path
):
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    for c in TARGETS:
        rows = fixture_responses(ledger, c)
        for row in rows[:-1] if c == WATER else rows:
            row.update(
                response_status="generation_error",
                description=None,
                diagnostic="fixture failure",
            )
        if c == WATER:
            close_text = rows[-1]["description"]
        ingest_rows(ledger, c, rows)
    ledger.screen(1, 1, "initial")
    export_review(ledger, 1, 1, "initial")
    for phase in ("primary", "secondary"):
        path = ledger.root / f"review-{phase}" / rq.COHORT / "packet.jsonl"
        packet = [json.loads(line) for line in path.read_text().splitlines()]
        assert [r["description"] for r in packet] == [close_text]


def test_fresh_gates_use_fixed_and_reconciled_denominators():
    from test_scale_release import example, frames

    full, judges, _ = frames([example(c, s) for c in TARGETS for s in range(1, 26)])

    def score(removed=(), misses=()):
        removed = set(removed)
        fresh = full.with_columns(
            (~pl.col("example_id").is_in(removed)).alias("mechanically_eligible")
        )
        labels = []
        for row in judges.iter_rows(named=True):
            eid = row["example_id"]
            if eid in removed:
                continue
            if eid in misses:
                assigned = None if eid.startswith(WATER) else "561510"
                row.update(
                    assigned_code=assigned,
                    outcome="different_code" if assigned else "broader_ambiguous",
                )
            labels.append(row)
        return rq.score_cohort(fresh, pl.DataFrame(labels, schema=judges.schema))

    def ids(code, *slots):
        return [f"{code}-{s:02}" for s in slots]

    boundary = score(ids(WATER, 1, 2, 3, 4, 5) + ids(TOURS, 1, 2, 3, 4, 5))
    assert boundary["mechanical_pass"]
    assert boundary["by_code"][WATER]["eligible"] == 20
    assert boundary["by_code"][WATER]["attempted"] == 25
    assert boundary["by_code"][WATER]["mechanical_yield"] == 0.8
    assert not score(ids(WATER, 1, 2, 3, 4, 5, 6))["mechanical_pass"]
    misses = ids(WATER, 1, 9, 18) + ids(TOURS, 1, 9)
    passed = score(misses=misses)
    assert passed["exact_pass"]
    assert passed["overall"] == {"exact": 45, "reviewed": 50, "passes": True}
    assert passed["by_code"][WATER]["by_format"]["short_phrase"]["exact"] == 7
    assert passed["by_code"][TOURS]["by_format"]["compact_description"]["reviewed"] == 9
    assert not score(misses=[*misses, *ids(TOURS, 18)])["exact_pass"]
    close = score(ids(WATER, 25), ids(TOURS, 24))
    assert close["exact_pass"]
    assert close["exact_rates"]["by_format"]["close_code"] == 0.8
    assert close["by_format"]["close_code"] == {
        "exact": 4,
        "reviewed": 5,
        "passes": True,
    }
    assert not score(ids(WATER, 25), ids(TOURS, 23, 24))["exact_pass"]
    assert not score(ids(WATER, 23, 24, 25) + ids(TOURS, 23, 24, 25))["exact_pass"]
    assert not score(full["example_id"])["exact_pass"]
    assert score(full["example_id"])["exact_rates"]["overall"] is None
    for invalid in (
        judges[:-1],
        judges.with_columns(pl.lit("bad").alias("description_sha256")),
    ):
        with pytest.raises(ValueError):
            rq.score_cohort(full, invalid)
    with pytest.raises(ValueError):
        rq.score_cohort(
            full.with_columns(pl.lit(False).alias("mechanically_eligible")), judges
        )
    with pytest.raises(ValueError):
        rq.score_cohort(full[:-1], judges[:-1])


def reviewed_child(ledger, *, keep_carbonated=None, collision_code=None, hold=None):
    """Complete one fictional cohort with locked labels and an independent audit."""
    args = (ledger, 1, 1, "initial")
    mislabels = {}
    for code in TARGETS:
        rows = fixture_responses(ledger, code)
        if code == TOURS:
            for failure in rows[: 6 if hold == "mechanical" else 1]:
                failure.update(
                    response_status="generation_error",
                    description=None,
                    diagnostic="fixture",
                )
            if hold in {"confusion", "exact"}:
                wrong_codes = (
                    ["561510", "561510"]
                    if hold == "confusion"
                    else ["561510", None, None, None, None]
                )
                mislabels = {
                    r["description"]: wrong for r, wrong in zip(rows[8:], wrong_codes)
                }
            if collision_code is not None:
                prior, _ = ledger.parent.read_screen(1, 3, "repair")
                rows[1]["description"] = prior.filter(pl.col("code") == collision_code)[
                    "description"
                ][0]
        ingest_rows(ledger, code, rows)
    ledger.screen(1, 1, "initial")
    export_review(*args)
    decisions = []
    disputed = None
    for phase in ("primary", "secondary"):
        path = ledger.root / f"review-{phase}" / rq.COHORT / "packet.jsonl"
        for row in map(json.loads, path.read_text().splitlines()):
            code = row["description"].split()[2]
            if row["description"] in mislabels:
                code = mislabels[row["description"]]
            elif phase == "secondary" and disputed is None:
                disputed = code
                code = "561510"
            decisions.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": phase,
                    "assigned_code": code,
                    "rationale": "fiction",
                    "reference_locator": definition(code or TOURS),
                    "description_sha256": _hash(row["description"].encode()),
                }
            )
    qualify(*args, judgments=write_lines(ledger.root / "answers.jsonl", decisions))
    disagreement = json.loads(
        (ledger.root / "review-disagreements" / rq.COHORT / "packet.jsonl").read_bytes()
    )
    resolved = write_lines(
        ledger.root / "resolution.jsonl",
        [
            {
                "review_id": disagreement["review_id"],
                "assigned_code": disputed,
                "resolver_id": "resolver",
                "rationale": "Fictional correction",
            }
        ],
    )
    qualify(*args, resolutions=resolved)
    cards = json.loads(
        (ledger.root / "review-labels" / rq.COHORT / "audit.json").read_bytes()
    )
    checks = []
    for code, card in cards.items():
        carbonated = [
            r["review_id"]
            for r in card["rows"]
            if r["activity_id"] == "naturally_carbonated"
        ]
        rejected = (
            set(carbonated[keep_carbonated:]) if keep_carbonated is not None else set()
        )
        retained = [r for r in card["rows"] if r["review_id"] not in rejected]
        checks.append(
            {
                "code": code,
                "auditor_id": "activity auditor",
                "independent_of_generation": True,
                "review_ids": [r["review_id"] for r in retained],
                "rejected_review_ids": sorted(rejected),
                "confirmed_activity_ids": sorted({r["activity_id"] for r in retained}),
                "scope_exception": card["plan"].get("scope_exception"),
                "diversity_verified": True,
                "rationale": "Fictional audit",
                "boundary_review_ids": [],
                "corrective_contrasts": [],
            }
        )
    qualify(
        *args,
        resolutions=resolved,
        activities=write_lines(ledger.root / "checks.jsonl", checks),
    )


def test_selected_evidence_can_fail_despite_passing_rates(
    stopped_parent, fresh_cohort, tmp_path, monkeypatch, capsys
):
    from labor_market_embeddings.synthetic_naics import requalification_cli
    from labor_market_embeddings.synthetic_naics.scale_release import (
        candidate_bytes,
        comparison_template,
    )

    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    with pytest.raises((ValueError, FileNotFoundError)):
        rq.assemble_requalification(parent, ledger.root, policy=policy)
    reviewed_child(ledger, keep_carbonated=1)
    config = tmp_path / "policy.json"
    config.write_bytes(_json(policy))
    monkeypatch.setattr(requalification_cli, "POLICY", config)
    requalification_cli.main(
        ["assemble", "--parent-run-dir", str(parent), "--run-dir", str(ledger.root)]
    )
    path = ledger.root / "assemblies" / capsys.readouterr().out.strip().split("/")[-1]
    corpus = pl.read_parquet(path / "corpus.parquet")
    summary = json.loads((path / "summary.json").read_bytes())
    assert summary["mechanical_pass"] and summary["exact_pass"]
    assert not summary["activity_pass"] and summary["confusion_pass"]
    assert not summary["precomparison_pass"]
    assert summary["activity_coverage"][WATER]["selected_counts"] == {
        "still": 13,
        "naturally_carbonated": 1,
    }
    assert summary["activity_coverage"][TOURS]["passes"]
    assert summary["counts"] == {
        "attempted": 50,
        "generated": 49,
        "screened": 50,
        "eligible": 49,
        "reviewed": 49,
        "exact": 49,
        "broader_ambiguous": 0,
        "different_code": 0,
        "admitted": 38,
    }
    assert summary["secondary_reviews"] == 8 and summary["initial_agreements"] == 7
    assert summary["disagreements"] == summary["adjudications"] == 1
    assert summary["historical_first_round"]["overall"]["exact"] == 50
    assert summary["manifest_slots"] == len(DEFS) * 25
    assert summary["rejection_reasons"]
    assert (
        next(
            r
            for r in summary["deficits"]
            if r["code"] == TOURS and r["format"] == "short_phrase"
        )["deficit"]
        == 1
    )
    assert {"code": TOURS, "slot": 1} in summary["reopened_slots"]
    assert corpus.height == 38 and set(corpus["origin"]) == {"fresh"}
    assert set(corpus["activity_sha256"]) == {
        _hash(
            (ledger.root / "qualifications" / rq.COHORT / "receipt.json").read_bytes()
        )
    }
    assert (path / "candidates.jsonl").read_bytes() == candidate_bytes(corpus)
    assert json.loads(
        (path / "comparison-template.json").read_bytes()
    ) == comparison_template(corpus, path.name)
    receipt = json.loads((path / "receipt.json").read_bytes())
    assert receipt["files"] == {
        n: _hash((path / n).read_bytes())
        for n in (
            "summary.json",
            "corpus.parquet",
            "candidates.jsonl",
            "comparison-template.json",
        )
    }
    assert receipt["parent_stop_sha256"] == policy["parent"]["stop_sha256"]
    assert receipt["design_audit_sha256"] == _hash(
        (ledger.root / rq.AUDIT / "receipt.json").read_bytes()
    )
    assert receipt["screen_sha256"] == _hash(
        (ledger.root / "screens" / rq.COHORT / "receipt.json").read_bytes()
    )
    assert receipt["child_review_sha256"] == {
        f"qualifications/{rq.COHORT}/receipt.json": corpus["activity_sha256"][0]
    }
    assert len(receipt["parent_review_sha256"]) == 3
    assert rq.assemble_requalification(parent, ledger.root, policy=policy) == path
    (path / "summary.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        rq.assemble_requalification(parent, ledger.root, policy=policy)


def test_new_miss_or_lost_witness_reopens_pair():
    from test_scale_release import example, frames, manifest_for

    from labor_market_embeddings.synthetic_naics.scale_review import ReviewHistory

    agent, other = "561510", "561599"

    def history(code, rows, wrong, sequence, *, fresh=False):
        screen, judges, audit = frames(rows)
        screen = screen.with_columns(
            pl.lit("fresh" if fresh else "parent").alias("origin")
        )
        judgments = judges.to_dicts()
        for r in judgments:
            if r["example_id"] in wrong:
                r.update(assigned_code=other, outcome="different_code", sequence=1)
            elif fresh:
                r.update(sequence=1, generated_sequence=1, dispatch_review_sequence=0)
        return screen, ReviewHistory(
            judged=pl.DataFrame(judgments),
            activities=audit,
            sequences={"last": sequence},
        )

    rows = [example(agent, s) for s in (1, 2, 23, 24)]
    rows[2]["alternative_code"] = other
    parent_screen, parent = history(agent, rows, {r["example_id"] for r in rows[:2]}, 3)
    water_rows = [
        example(WATER, s, activity="still" if s < 3 else "naturally_carbonated")
        for s in (1, 2, 3, 4)
    ]
    fresh, child = history(WATER, water_rows, set(), 1, fresh=True)
    manifest = manifest_for([agent, WATER])

    def select(screen, prior=parent, new=child):
        return rq._reconcile_selection(
            screen, prior, new, manifest, tour_scope_exception="approved"
        )

    full = pl.concat([parent_screen, fresh])
    corpus, coverage, pairs = select(full)
    assert pairs[0]["status"] == "resolved"
    assert pairs[0]["resolution_review_ids"][agent] == ["r" + rows[2]["example_id"]]
    assert set(corpus["origin"]) == {"fresh", "parent"}
    assert coverage[WATER]["passes"] and coverage[agent]["passes"]
    # Both carbonated IDs remain in the locked audit after a collision or slot conflict.
    quarantined = full.with_columns(
        (pl.col("example_id") != water_rows[-1]["example_id"]).alias(
            "mechanically_eligible"
        )
    )
    assert not select(quarantined)[1][WATER]["passes"]
    lost = full.with_columns(
        (pl.col("example_id") != rows[2]["example_id"]).alias("mechanically_eligible")
    )
    assert select(lost)[2][0]["status"] == "open"
    # The only alternative activity competes with the boundary for its slot.
    competing = full.with_columns(
        pl.when(pl.col("example_id") == rows[3]["example_id"])
        .then(23)
        .otherwise(pl.col("slot"))
        .alias("slot")
    )
    assert not select(competing)[1][agent]["passes"]
    # A retired target's historical misses need a new, independently exact boundary.
    target_rows = [
        {**r, "code": WATER, "example_id": "old" + r["example_id"]} for r in rows
    ]
    old, retired = history(
        WATER, target_rows, {r["example_id"] for r in target_rows[:2]}, 3
    )
    old = old.with_columns(pl.lit(False).alias("active"))
    witness = example(WATER, 23, activity="still") | {"alternative_code": other}
    fresh, child = history(WATER, [*water_rows, witness], set(), 1, fresh=True)
    fresh = fresh.with_columns(pl.lit(1).alias("round"))
    full = pl.concat([old, fresh], how="vertical_relaxed")

    def current(ch):
        return rq._reconcile_selection(
            full, retired, ch, manifest_for([WATER]), tour_scope_exception="approved"
        )[2][0]

    assert current(child)["status"] == "resolved"
    assert current(child)["resolution_review_ids"][WATER] == [
        "r" + witness["example_id"]
    ]
    misses = child.judged.to_dicts()
    misses[0].update(assigned_code=other, outcome="different_code")
    changed = ReviewHistory(
        judged=pl.DataFrame(misses),
        activities=child.activities,
        sequences=child.sequences,
    )
    assert current(changed)["status"] == "open"
    assert current(changed)["latest_distinct_miss"] == 4


def test_selected_evidence_carries_only_quota_deficits(
    stopped_parent, fresh_cohort, tmp_path
):
    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    reviewed_child(ledger, collision_code=WATER)
    root = rq.assemble_requalification(parent, ledger.root, policy=policy)
    summary = json.loads((root / "summary.json").read_bytes())
    assert summary["precomparison_pass"]
    assert summary["assembly_admitted"] == summary["counts"]["admitted"] == 48
    assert summary["deficits"] == [
        {"code": TOURS, "format": "short_phrase", "deficit": 2}
    ]
    assert summary["manifest_sha256"] == policy["parent"]["manifest_sha256"]
    assert summary["fitting_status"] == "out_of_scope"
    assert {(r["origin"], r["code"]) for r in summary["cross_code_quarantines"]} == {
        ("parent", WATER),
        ("fresh", TOURS),
    }
    receipt = json.loads((root / "receipt.json").read_bytes())
    identity = {
        k: v
        for k, v in receipt.items()
        if k not in {"stage", "schema_version", "files"}
    }
    assert root.name == _hash(_json(identity))
    for name, file in (
        ("corpus", "corpus.parquet"),
        ("candidate", "candidates.jsonl"),
        ("summary", "summary.json"),
    ):
        assert receipt[f"{name}_sha256"] == receipt["files"][file]
    assert receipt["full_screen_sha256"] == _hash(rq._dump(ledger.read_full_screen()))


def test_selected_evidence_requires_the_approved_tour_exception_and_audited_activity():
    from test_scale_release import example, frames

    rows = [example(TOURS, 1, activity="tour_assembly")]
    _, _, audit = frames(rows)
    corpus = pl.DataFrame(rows)

    def passes(evidence, selected=corpus):
        return rq._selected_activities(selected, evidence, "approved")[TOURS]["passes"]

    assert not passes(audit)
    assert not passes(audit.with_columns(pl.lit("draft").alias("scope_exception")))
    approved = audit.with_columns(pl.lit("approved").alias("scope_exception"))
    assert passes(approved)
    assert not passes(approved, corpus.clear())
    assert not passes(approved.with_columns(pl.lit(False).alias("diversity_verified")))


def test_lost_witness_requires_the_selected_and_timely_independent_review():
    from test_scale_release import example, frames, manifest_for

    from labor_market_embeddings.synthetic_naics.scale_review import ReviewHistory

    code, other = "561510", "561599"
    rows = [example(code, s) for s in (1, 2, 23)] + [example(code, 23, suffix="b")]
    for r in rows[2:]:
        r["alternative_code"] = other
    full, labels, audit = frames(rows)
    full = full.with_columns(pl.lit("parent").alias("origin"))
    labels = labels.to_dicts()
    for miss in labels[:2]:
        miss.update(outcome="different_code", assigned_code=other, sequence=1)
    empty = ReviewHistory(judged=pl.DataFrame(labels).clear(), activities=audit.clear())

    def pair(judgments, checks=audit):
        parent = ReviewHistory(
            judged=pl.DataFrame(judgments), activities=checks, sequences={"last": 3}
        )
        return rq._reconcile_selection(
            full, parent, empty, manifest_for([code]), tour_scope_exception=None
        )[2][0]

    first, second = labels[2:]
    assert pair(labels)["resolution_review_ids"][code] == [first["review_id"]]
    for change in (
        {"dispatch_review_sequence": 0},
        {"generated_sequence": 1},
        {"independent_exact": False},
        {"needs_second_review": False},
    ):
        evidence = [*labels[:2], first | change, second | change]
        assert pair(evidence)["status"] == "open"
    assert (
        pair(
            labels,
            audit.with_columns(
                pl.lit([], dtype=pl.List(pl.String)).alias("boundary_review_ids")
            ),
        )["status"]
        == "open"
    )
    with pytest.raises(ValueError, match="activity"):
        pair(labels, audit.clear())


@pytest.mark.parametrize("hold", ["mechanical", "exact", "confusion"])
def test_selected_evidence_each_failing_gate_yields_a_diagnostic_assembly(
    stopped_parent, fresh_cohort, tmp_path, hold
):
    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    reviewed_child(ledger, hold=hold)
    root = rq.assemble_requalification(parent, ledger.root, policy=policy)
    summary = json.loads((root / "summary.json").read_bytes())
    for gate in ("mechanical", "exact", "confusion", "activity"):
        assert summary[f"{gate}_pass"] is (gate != hold)
    assert not summary["precomparison_pass"]
    if hold == "exact":
        assert summary["counts"]["different_code"] == 1
        assert summary["counts"]["broader_ambiguous"] == 4
    if hold == "confusion":
        (pair,) = summary["recurring_pairs"]
        assert pair["codes"] == ["561510", TOURS]
        assert pair["status"] == "open"


def test_selected_evidence_carries_identical_parent_rows_after_a_new_collision(
    tmp_path,
):
    from labor_market_embeddings.synthetic_naics.scale_release import CORPUS_SCHEMA

    agent = "561510"
    parent = tmp_path / "parent"
    parent.mkdir()
    _, policy = build_stopped_parent(parent, opening_codes=(*TARGETS, agent))
    run = tmp_path / "child"
    rq.prepare_continuation(parent, run, policy=policy)
    audit = tmp_path / "design-audit.json"
    audit.write_bytes(
        _json(positive_audit(json.loads((run / "audit-packet.json").read_bytes())))
    )
    rq.freeze_cohort(parent, run, audit, policy=policy)
    ledger = rq.open_continuation(parent, run, policy=policy)
    reviewed_child(ledger, collision_code=agent)
    assembly = rq.assemble_requalification(parent, run, policy=policy)
    summary = json.loads((assembly / "summary.json").read_bytes())
    assert summary["counts"]["admitted"] == 48 and summary["assembly_admitted"] == 72
    assert summary["precomparison_pass"]
    assert summary["activity_coverage"][agent]["passes"]
    (collided,) = [
        r for r in summary["cross_code_quarantines"] if r["origin"] == "parent"
    ]
    assert collided["code"] == agent
    assert {"code": agent, "slot": collided["slot"]} in summary["reopened_slots"]
    incumbent = pl.read_parquet(
        parent / "releases" / policy["parent"]["release_id"] / "corpus.parquet"
    )
    expected = incumbent.filter(
        (pl.col("code") == agent) & (pl.col("example_id") != collided["example_id"])
    )
    carried = pl.read_parquet(assembly / "corpus.parquet").filter(
        pl.col("origin") == "parent"
    )
    assert (
        carried.select(list(CORPUS_SCHEMA)).sort("slot").equals(expected.sort("slot"))
    )


def test_selected_evidence_counts_fresh_activity_audit_rejections(
    stopped_parent, fresh_cohort, tmp_path
):
    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    reviewed_child(ledger, keep_carbonated=1)
    assembly = rq.assemble_requalification(parent, ledger.root, policy=policy)
    summary = json.loads((assembly / "summary.json").read_bytes())
    assert summary["counts"]["exact"] == 49
    assert summary["counts"]["admitted"] == 38
    assert summary["activity_audit_rejections"] == {WATER: 11, TOURS: 0}


def test_fresh_gates_reject_duplicate_slots_with_correct_format_totals():
    from test_scale_release import example, frames

    fresh, judges, _ = frames([example(c, s) for c in TARGETS for s in range(1, 26)])
    misplaced = fresh.with_columns(
        pl.when((pl.col("code") == WATER) & (pl.col("slot") == 2))
        .then(1)
        .otherwise(pl.col("slot"))
        .alias("slot")
    )
    assert misplaced.height == misplaced["example_id"].n_unique() == 50
    assert misplaced.select("code", "format").equals(fresh.select("code", "format"))
    assert (
        misplaced.filter((pl.col("code") == WATER) & (pl.col("slot") == 1)).height == 2
    )
    with pytest.raises(ValueError, match="frozen 25 slots"):
        rq.score_cohort(misplaced, judges)


def fixture_comparison(assembly):
    comparison = json.loads((assembly / "comparison-template.json").read_bytes())
    for arm in ("baseline", "augmented"):
        comparison[arm].update(
            role_counts={"validation": 4042, "test": 3013},
            match_counts={
                role: {"exact": 0, "near_duplicate": 0}
                for role in ("validation", "test")
            },
            status="clear",
        )
    return comparison


@pytest.fixture(scope="module")
def frozen_resume_case(stopped_parent, fresh_cohort, tmp_path_factory):
    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path_factory.mktemp("resume"))
    reviewed_child(ledger)
    assembly = rq.assemble_requalification(parent, ledger.root, policy=policy)
    return ledger.root, assembly.name


def resume_case(stopped_parent, frozen_resume_case, tmp_path):
    parent, policy = stopped_parent
    child, assembly = frozen_resume_case
    run = tmp_path / "run"
    shutil.copytree(child, run)
    return parent, policy, run, run / "assemblies" / assembly


def artifact_hashes(root):
    return {
        str(p.relative_to(root)): _hash(p.read_bytes())
        for p in root.rglob("*")
        if p.is_file()
    }


def test_complete_offline_replay_is_stable_and_parent_stays_stopped(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch, capsys
):
    from labor_market_embeddings.synthetic_naics import requalification_cli as cli

    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    prior = artifact_hashes(parent)
    counts = fixture_comparison(assembly)
    comparison = tmp_path / "counts.json"
    comparison.write_bytes(_json(counts))
    pinned_parent_stop = policy["parent"]["stop_sha256"]
    config = tmp_path / "policy.json"
    config.write_bytes(_json(policy))
    monkeypatch.setattr(cli, "POLICY", config)
    args = ["--parent-run-dir", str(parent), "--run-dir", str(run)]
    passing_receipt = rq.publish_qualification(
        parent, run, comparison_path=comparison, policy=policy
    )
    digest = _hash(passing_receipt.read_bytes())
    receipt = json.loads(passing_receipt.read_bytes())
    report = json.loads((passing_receipt.parent / "report.json").read_bytes())
    assert receipt["decision"] == "pass"
    assert receipt["superseded_parent_stop_sha256"] == pinned_parent_stop
    assert receipt["assembly_sha256"] == assembly.name
    assert receipt["assembly_receipt_sha256"] == _hash(
        (assembly / "receipt.json").read_bytes()
    )
    assert receipt["comparison_sha256"] == _hash(_json(counts))
    assert receipt["report_sha256"] == _hash(_json(report))
    assert report["comparison_status"] == "clear"
    assert report["inventory_status"] == "partial"
    assert report["fitting_status"] == "out_of_scope"
    assert report["counts"]["attempted"] == 50 and report["counts"]["admitted"] == 49
    assert (
        report["historical_first_round"]
        == json.loads((assembly / "summary.json").read_bytes())[
            "historical_first_round"
        ]
    )
    assert report["deficits"] == [
        {"code": TOURS, "format": "short_phrase", "deficit": 1}
    ]
    assert report["activity_audit_rejections"] == {TOURS: 0, WATER: 0}
    assert report["per_code_deficits"][TOURS] == 1
    first_run_hashes = artifact_hashes(run)
    cli.main(["report", *args, "--comparison", str(comparison)])
    assert capsys.readouterr().out.strip() == str(passing_receipt)
    comparison.unlink()
    result = rq.verify_resume(
        parent, run, passing_receipt, expected_sha256=digest, policy=policy
    )
    assert result["next_eligible_wave"] == 2
    assert result["parent_stop_sha256"] == pinned_parent_stop
    assert result["continuation_sha256"] == _hash((run / "receipt.json").read_bytes())
    cli.main(
        [
            "verify-resume",
            *args,
            "--qualification",
            str(passing_receipt),
            "--sha256",
            digest,
        ]
    )
    assert json.loads(capsys.readouterr().out) == result
    replayed_hashes = artifact_hashes(run)
    assert replayed_hashes == first_run_hashes
    parent_ledger = scale_cli.open_ledger(parent)
    wave2_design = {}
    for code in set(DEFS) - set(TARGETS):
        plan = deepcopy(parent_ledger.config["pilot_cohort"][WATER])
        plan["activity_locators"] = {k: [definition(code)] for k in plan["activities"]}
        for contrast in plan["contrasts"]:
            contrast.update(
                alternative_code=WATER,
                source_locators=[definition(code), definition(WATER)],
            )
        wave2_design[code] = plan
    with pytest.raises(ValueError, match="stopped"):
        parent_ledger.requests(2, 1, "initial", wave2_design)
    assert artifact_hashes(parent) == prior


def test_resume_rejects_stale_comparison_and_sibling_receipt(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    comparison = tmp_path / "counts.json"
    counts = fixture_comparison(assembly)
    comparison.write_bytes(_json(counts))
    receipt = rq.publish_qualification(
        parent, run, comparison_path=comparison, policy=policy
    )
    digest = _hash(receipt.read_bytes())

    with pytest.raises(ValueError):
        rq.verify_resume(parent, run, receipt, expected_sha256="0" * 64, policy=policy)
    sibling = tmp_path / "sibling"
    shutil.copytree(run, sibling)
    with pytest.raises(ValueError):
        rq.verify_resume(
            parent, sibling, receipt, expected_sha256=digest, policy=policy
        )
    link = sibling / receipt.relative_to(run)
    link.unlink()
    link.symlink_to(receipt)
    with pytest.raises(ValueError):
        rq.verify_resume(parent, sibling, link, expected_sha256=digest, policy=policy)

    for arm, key, value in [
        (None, "assembly_sha256", policy["parent"]["assembly_sha256"]),
        (None, "baseline_sha256", "0" * 64),
        (None, "input_sha256", {}),
        ("baseline", "candidate_sha256", counts["augmented"]["candidate_sha256"]),
        ("augmented", "candidate_sha256", counts["baseline"]["candidate_sha256"]),
        ("baseline", "role_counts", {"validation": 4041, "test": 3013}),
        ("augmented", "role_counts", {"validation": 4042, "test": 3012}),
        ("augmented", "method_revision", "other-method"),
        ("baseline", "role_table_sha256", "0" * 64),
        ("augmented", "extra_text", "fixture"),
    ]:
        stale = deepcopy(counts)
        (stale[arm] if arm else stale)[key] = value
        comparison.write_bytes(_json(stale))
        with pytest.raises(ValueError):
            rq.publish_qualification(
                parent, run, comparison_path=comparison, policy=policy
            )
    assert len(list((run / "requalifications").iterdir())) == 1


@pytest.mark.parametrize(
    "arm,role,match",
    [
        (None, None, None),
        ("baseline", "validation", "exact"),
        ("augmented", "test", "near_duplicate"),
    ],
)
def test_resume_requires_clear_comparison(
    stopped_parent, frozen_resume_case, tmp_path, arm, role, match
):
    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    comparison = None
    if arm:
        counts = fixture_comparison(assembly)
        counts[arm]["match_counts"][role][match] = 1
        counts[arm]["status"] = "issue"
        comparison = tmp_path / "counts.json"
        comparison.write_bytes(_json(counts))
    receipt = rq.publish_qualification(
        parent, run, comparison_path=comparison, policy=policy
    )
    report = json.loads((receipt.parent / "report.json").read_bytes())
    assert report["comparison_status"] == ("issue" if arm else "pending")
    assert json.loads(receipt.read_bytes())["superseded_parent_stop_sha256"] is None
    assert report["decision"] == "hold"
    with pytest.raises(ValueError, match="hold"):
        rq.verify_resume(
            parent,
            run,
            receipt,
            expected_sha256=_hash(receipt.read_bytes()),
            policy=policy,
        )


@pytest.mark.parametrize("gate", ["activity", "confusion", "exact", "mechanical"])
def test_resume_requires_each_precomparison_gate(
    stopped_parent, fresh_cohort, tmp_path, gate
):
    parent, policy = stopped_parent
    ledger = child_case(stopped_parent, fresh_cohort, tmp_path)
    reviewed_child(ledger, keep_carbonated=1 if gate == "activity" else None, hold=gate)
    assembly = rq.assemble_requalification(parent, ledger.root, policy=policy)
    comparison = tmp_path / "counts.json"
    comparison.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, ledger.root, comparison_path=comparison, policy=policy
    )
    report = json.loads((receipt.parent / "report.json").read_bytes())
    assert report["comparison_status"] == "clear" and report["decision"] == "hold"
    assert not report[f"{gate}_pass"]
    with pytest.raises(ValueError, match="hold"):
        rq.verify_resume(
            parent,
            ledger.root,
            receipt,
            expected_sha256=_hash(receipt.read_bytes()),
            policy=policy,
        )


def test_resume_rechecks_evidence_without_repair(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch
):
    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    comparison = tmp_path / "counts.json"
    comparison.write_bytes(_json(fixture_comparison(assembly)))
    hidden = assembly.rename(tmp_path / "unfrozen")
    with pytest.raises((ValueError, FileNotFoundError)):
        rq.publish_qualification(parent, run, comparison_path=comparison, policy=policy)
    assert not assembly.exists()
    hidden.rename(assembly)
    receipt = rq.publish_qualification(
        parent, run, comparison_path=comparison, policy=policy
    )
    digest = _hash(receipt.read_bytes())
    copy = tmp_path / "local-parent"
    shutil.copytree(parent, copy)

    # Replay must not enter the scale writer, even for byte-identical publications.
    def reject_writes(*args, **kwargs):
        pytest.fail("read-only verifier invoked a writer")

    monkeypatch.setattr(rq.ScaleLedger, "_publish_node", reject_writes)
    monkeypatch.setattr(rq.ScaleLedger, "_publication_lock", reject_writes)
    assert (
        rq.verify_resume(copy, run, receipt, expected_sha256=digest, policy=policy)[
            "next_eligible_wave"
        ]
        == 2
    )
    for file in (
        copy / "qualifications" / rq.STOP / "receipt.json",
        run / rq.AUDIT / "audit.json",
        run / "qualifications" / rq.COHORT / "activities.jsonl",
        assembly / "corpus.parquet",
        receipt.parent / "report.json",
        receipt.parent / "comparison.json",
    ):
        original = file.read_bytes()
        file.write_bytes(original + b" ")
        with pytest.raises((ValueError, FileNotFoundError)):
            rq.verify_resume(copy, run, receipt, expected_sha256=digest, policy=policy)
        file.write_bytes(original)
    hidden = assembly.rename(tmp_path / "missing")
    with pytest.raises((ValueError, FileNotFoundError)):
        rq.verify_resume(copy, run, receipt, expected_sha256=digest, policy=policy)
    assert not assembly.exists()
    hidden.rename(assembly)


def test_resume_receipt_prevents_reopening_lost_cohort(
    stopped_parent, fresh_cohort, tmp_path
):
    parent, policy = stopped_parent
    run = tmp_path / "run"
    shutil.copytree(fresh_cohort, run)
    audit = run / rq.AUDIT / "audit.json"
    shutil.rmtree(run / "requests")
    (run / "requalifications" / ("a" * 64)).mkdir(parents=True)
    with pytest.raises(ValueError, match="Missing request cohort"):
        rq.freeze_cohort(parent, run, audit, policy=policy)
    assert not (run / "requests").exists()


def test_resume_binds_each_source_and_rejects_foreign_publication(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    sibling_dir = tmp_path / "sibling-outputs"
    sibling_dir.mkdir()
    (run / "requalifications").symlink_to(sibling_dir, target_is_directory=True)
    with pytest.raises(ValueError, match="location"):
        rq.publish_qualification(parent, run, comparison_path=None, policy=policy)
    assert not list(sibling_dir.iterdir())
    (run / "requalifications").unlink()
    path = rq.publish_qualification(parent, run, comparison_path=None, policy=policy)
    receipt = json.loads(path.read_bytes())
    assert receipt["parent_pins"] == policy["parent"]
    evidence = receipt["child_evidence_sha256"]
    nodes = [
        rq.AUDIT,
        f"requests/{rq.COHORT}",
        f"screens/{rq.COHORT}",
        *(f"responses/{rq.COHORT}.{code}" for code in TARGETS),
        *(f"{stage}/{rq.COHORT}" for stage in rq.REVIEW_STAGE_FILES),
    ]
    assert evidence == {
        f"{node}/receipt.json": _hash((run / node / "receipt.json").read_bytes())
        for node in nodes
    }
    assembly_receipt = json.loads((assembly / "receipt.json").read_bytes())
    assert receipt["assembly_inputs"] == {
        k: v
        for k, v in assembly_receipt.items()
        if k not in {"stage", "schema_version", "files"}
    }


def test_resume_rejects_self_consistent_forged_pass(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, run, _ = resume_case(stopped_parent, frozen_resume_case, tmp_path)
    receipt = rq.publish_qualification(parent, run, comparison_path=None, policy=policy)
    node = json.loads(receipt.read_bytes())
    report = json.loads((receipt.parent / "report.json").read_bytes())
    claim = {
        "decision": "pass",
        "superseded_parent_stop_sha256": policy["parent"]["stop_sha256"],
    }
    node.update(claim)
    report.update(claim, comparison_status="clear")
    node["report_sha256"] = node["files"]["report.json"] = _hash(_json(report))
    metadata = {
        k: v
        for k, v in node.items()
        if k not in {"schema_version", "stage", "prepare_sha256", "files"}
    }
    forged = receipt.parent.parent / _hash(_json(metadata))
    shutil.copytree(receipt.parent, forged)
    (forged / "report.json").write_bytes(_json(report))
    (forged / "receipt.json").write_bytes(_json(node))
    with pytest.raises(ValueError, match="rebuilt decision"):
        rq.verify_resume(
            parent,
            run,
            forged / "receipt.json",
            expected_sha256=_hash(_json(node)),
            policy=policy,
        )


@pytest.mark.parametrize(
    "relative", ["comparison.json", "audit.json", "audit-receipt.json"]
)
def test_resume_checks_ownership_before_opening_evidence(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch, relative
):
    from pathlib import Path

    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    counts = tmp_path / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, run, comparison_path=counts, policy=policy
    )
    digest = _hash(receipt.read_bytes())
    target = {
        "comparison.json": receipt.parent / "comparison.json",
        "audit.json": run / rq.AUDIT / "audit.json",
        "audit-receipt.json": run / rq.AUDIT / "receipt.json",
    }[relative]
    outside = target.rename(tmp_path / "fictional-foreign-evidence")
    target.symlink_to(outside)
    original_open = Path.open

    def guard(path, *args, **kwargs):
        if path.resolve() == outside.resolve():
            pytest.fail(f"Opened foreign {relative} before verifying ownership")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    with pytest.raises(ValueError, match="location"):
        rq.verify_resume(parent, run, receipt, expected_sha256=digest, policy=policy)


@pytest.mark.parametrize("relative", ["comparison.json", "audit.json"])
def test_resume_checks_digest_before_parsing_evidence(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch, relative
):
    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    counts = tmp_path / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, run, comparison_path=counts, policy=policy
    )
    digest = _hash(receipt.read_bytes())
    directory = receipt.parent if relative == "comparison.json" else run / rq.AUDIT
    different = b'{"fictional": "unverified bytes"}'
    (directory / relative).write_bytes(different)
    original_loads = json.loads

    def guard(raw, *args, **kwargs):
        if raw == different:
            pytest.fail(f"Parsed unverified {relative}")
        return original_loads(raw, *args, **kwargs)

    monkeypatch.setattr(json, "loads", guard)
    with pytest.raises(ValueError, match="Digest mismatch"):
        rq.verify_resume(parent, run, receipt, expected_sha256=digest, policy=policy)


def test_resume_named_missing_comparison_records_pending_hold(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, run, _ = resume_case(stopped_parent, frozen_resume_case, tmp_path)
    comparison = tmp_path / "not-yet-exported.json"
    receipt = rq.publish_qualification(
        parent, run, comparison_path=comparison, policy=policy
    )
    report = json.loads((receipt.parent / "report.json").read_bytes())
    assert report["comparison_status"] == "pending" and report["decision"] == "hold"
    assert not comparison.exists()
    with pytest.raises(ValueError, match="hold"):
        rq.verify_resume(
            parent,
            run,
            receipt,
            expected_sha256=_hash(receipt.read_bytes()),
            policy=policy,
        )
    comparison.write_bytes(b"not JSON")
    with pytest.raises(json.JSONDecodeError):
        rq.publish_qualification(parent, run, comparison_path=comparison, policy=policy)
    comparison.write_bytes(b"null")
    with pytest.raises(ValueError, match="comparison"):
        rq.publish_qualification(parent, run, comparison_path=comparison, policy=policy)
    with pytest.raises(IsADirectoryError):
        rq.publish_qualification(parent, run, comparison_path=tmp_path, policy=policy)


def test_resume_rejects_regular_copy_between_independent_children(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, first, first_assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    second = tmp_path / "second"
    rq.prepare_continuation(parent, second, policy=policy)
    audit_input = tmp_path / "second-audit.json"
    audit_input.write_bytes((first / rq.AUDIT / "audit.json").read_bytes())
    rq.freeze_cohort(parent, second, audit_input, policy=policy)
    reviewed_child(rq.open_continuation(parent, second, policy=policy))
    second_assembly = rq.assemble_requalification(parent, second, policy=policy)
    assert (first_assembly / "candidates.jsonl").read_bytes() == (
        second_assembly / "candidates.jsonl"
    ).read_bytes()
    pub = []
    for run, assembly in ((first, first_assembly), (second, second_assembly)):
        comparison = tmp_path / f"{run.name}-counts.json"
        comparison.write_bytes(_json(fixture_comparison(assembly)))
        receipt = rq.publish_qualification(
            parent, run, comparison_path=comparison, policy=policy
        )
        digest = _hash(receipt.read_bytes())
        assert (
            rq.verify_resume(
                parent, run, receipt, expected_sha256=digest, policy=policy
            )["next_eligible_wave"]
            == 2
        )
        assert (
            json.loads(receipt.read_bytes())["instance_id"]
            == json.loads((run / "receipt.json").read_bytes())["instance_id"]
        )
        pub.append(receipt)
    source = pub[0]
    copied = second / source.relative_to(first)
    shutil.copytree(source.parent, copied.parent, dirs_exist_ok=True)
    assert not copied.is_symlink() and copied.read_bytes() == source.read_bytes()
    with pytest.raises(ValueError):
        rq.verify_resume(
            parent,
            second,
            copied,
            expected_sha256=_hash(source.read_bytes()),
            policy=policy,
        )
    assert first_assembly.name != second_assembly.name
    assert pub[0].parent.name != pub[1].parent.name


def test_resume_preparation_allocates_one_stable_instance_per_child(
    stopped_parent, tmp_path
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import UUID

    parent, policy = stopped_parent
    run = tmp_path / "child"
    start = Barrier(2)

    def prepare():
        start.wait(timeout=10)
        return rq.prepare_continuation(parent, run, policy=policy).read_bytes()

    with ThreadPoolExecutor(2) as pool:
        attempts = [pool.submit(prepare) for _ in range(2)]
    first, retry = (result.result() for result in attempts)
    assert (
        first
        == retry
        == rq.prepare_continuation(parent, run, policy=policy).read_bytes()
    )
    other = rq.prepare_continuation(
        parent, tmp_path / "sibling", policy=policy
    ).read_bytes()
    a, b = json.loads(first), json.loads(other)
    assert UUID(a["instance_id"]).version == UUID(b["instance_id"]).version == 4
    assert a["instance_id"] != b["instance_id"]
    assert str(tmp_path).encode() not in first and str(tmp_path).encode() not in other
    (run / "receipt.json").write_bytes(
        _json({k: v for k, v in a.items() if k != "instance_id"})
    )
    with pytest.raises(ValueError, match="instance"):
        rq.prepare_continuation(parent, run, policy=policy)


@pytest.mark.parametrize("kind", ["directory", "payload"])
def test_resume_checks_owned_child_graph_before_first_open(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch, kind
):
    from pathlib import Path

    parent, policy, run, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    counts = tmp_path / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, run, comparison_path=counts, policy=policy
    )
    digest = _hash(receipt.read_bytes())
    foreign = tmp_path / "sibling"
    shutil.copytree(run, foreign)
    if kind == "directory":
        relatives = [f"qualifications/{rq.COHORT}"]
    else:
        relatives = [
            f"qualifications/{rq.COHORT}/activities.jsonl",
            f"review-primary/{rq.COHORT}/codebook.jsonl",
            f"locked-secondary/{rq.COHORT}/judgments.jsonl",
            f"requests/{rq.COHORT}/slots.json",
            f"responses/{rq.COHORT}.{WATER}/responses.jsonl",
            f"screens/{rq.COHORT}/screened.jsonl",
            "audit-packet.json",
        ]
    original_open = Path.open

    def guard(path, *args, **kwargs):
        if path.resolve().is_relative_to(foreign):
            pytest.fail(f"Opened sibling evidence via {path}")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    for relative in relatives:
        target = run / relative
        saved = target.rename(tmp_path / "saved")
        target.symlink_to(foreign / relative, target_is_directory=saved.is_dir())
        with pytest.raises(ValueError, match="location"):
            rq.verify_resume(
                parent, run, receipt, expected_sha256=digest, policy=policy
            )
        target.unlink()
        saved.rename(target)


def test_resume_open_ledger_rechecks_review_paths_before_restoring(
    stopped_parent, frozen_resume_case, tmp_path, monkeypatch
):
    from pathlib import Path

    parent, policy, run, _ = resume_case(stopped_parent, frozen_resume_case, tmp_path)
    ledger = rq.open_continuation(parent, run, policy=policy)
    payload = run / "review-primary" / rq.COHORT / "packet.jsonl"
    foreign = payload.rename(tmp_path / "foreign-packet.jsonl")
    payload.symlink_to(foreign)
    original_open = Path.open

    def guard(path, *args, **kwargs):
        if path.resolve() == foreign:
            pytest.fail("Opened an external packet during review restoration")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    with pytest.raises(ValueError, match="location"):
        rq.read_review_history(ledger, require_latest=True)


def test_scale_dispatch_resumes_verified_opening(
    stopped_parent, frozen_resume_case, tmp_path
):
    parent, policy, child, assembly = resume_case(
        stopped_parent, frozen_resume_case, tmp_path
    )
    counts = tmp_path / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, child, comparison_path=counts, policy=policy
    )
    hold = rq.publish_qualification(parent, child, comparison_path=None, policy=policy)
    policy_path = tmp_path / "frozen-policy.json"
    policy_path.write_bytes(_json(policy))
    run = tmp_path / "resumed"

    def bind(source, sha, parent_root=parent, child_root=child):
        scale_cli.main(
            [
                "resume",
                "--run-dir",
                str(run),
                "--parent-run-dir",
                str(parent_root),
                "--continuation-run-dir",
                str(child_root),
                "--qualification",
                str(source),
                "--expected-sha256",
                sha,
                "--policy",
                str(policy_path),
            ]
        )

    with pytest.raises(ValueError, match="hold"):
        bind(hold, _hash(hold.read_bytes()))
    with pytest.raises(ValueError, match="Digest mismatch"):
        bind(receipt, "0" * 64)
    sibling = tmp_path / "sibling"
    shutil.copytree(child, sibling)
    with pytest.raises(ValueError):
        bind(receipt, _hash(receipt.read_bytes()), child_root=sibling)
    assert not run.exists()
    original = {p: artifact_hashes(p) for p in (parent, child)}
    bind(receipt, _hash(receipt.read_bytes()))
    bind(receipt, _hash(receipt.read_bytes()))
    ledger = scale_cli.open_ledger(run)
    prior = publish_local(ledger)
    assert (prior / "candidates.jsonl").read_bytes() == (
        assembly / "candidates.jsonl"
    ).read_bytes()
    release = publish_local(ledger, report=True)
    report = json.loads((release / "report.json").read_bytes())
    assert (
        report["opening_qualification"]["parent_stop_sha256"]
        == policy["parent"]["stop_sha256"]
    )
    assert report["counts"]["admitted"] == 49
    assert report["counts"]["attempted"] > 100
    assert (
        report["wave_qualifications"][-1]["first_round"]
        == report["wave_qualifications"][0]["first_round"]
    )
    assert report["wave_qualifications"][-2]["decision"] == "stop"
    assert report["wave_qualifications"][-1]["decision"] == "pass"

    with pytest.raises(ValueError):
        ledger.requests(1, 1, "initial", {})
    with pytest.raises(ValueError):
        ledger.requests(3, 1, "initial", {})
    design = resume_design(ledger, 2)
    saved = receipt.rename(tmp_path / "missing-receipt")
    with pytest.raises((ValueError, FileNotFoundError)):
        ledger.requests(2, 1, "initial", design)
    saved.rename(receipt)
    (run / "requests").symlink_to(parent / "requests", target_is_directory=True)
    with pytest.raises(ValueError, match="location"):
        ledger.requests(2, 1, "initial", design)
    (run / "requests").unlink()
    request = ledger.requests(2, 1, "initial", design)
    opening = pl.read_parquet(assembly / "corpus.parquet")
    carbonated = opening.filter(pl.col("activity_id") == "naturally_carbonated")[
        "description"
    ]
    collide = iter(carbonated.to_list()[1:])
    assert finish_resumed_wave(ledger, tmp_path, request, design, collide) == "stop"
    name = "w002-r1-initial"
    with pytest.raises(ValueError):
        ledger.requests(1, 2, "repair-again", {})
    summary = json.loads((run / "qualifications" / name / "summary.json").read_bytes())
    assert WATER in summary["exhausted_semantic_codes"]
    assert summary["wave_rates"]["1"] == report["wave_qualifications"][0]["first_round"]
    publish_local(ledger)
    result = publish_local(ledger, report=True)
    assert publish_local(ledger, report=True) == result
    admitted = pl.read_parquet(result / "corpus.parquet")
    assert set(admitted.filter(pl.col("code").is_in(TARGETS))["example_id"]) <= set(
        opening["example_id"]
    )
    assert all(artifact_hashes(p) == hashes for p, hashes in original.items())


def resume_design(ledger, wave):
    design = {}
    for code in ledger.manifest.filter(pl.col("wave") == wave)["code"]:
        plan = deepcopy(ledger.config["pilot_cohort"][WATER])
        plan["activity_locators"] = {k: [definition(code)] for k in plan["activities"]}
        for contrast in plan["contrasts"]:
            contrast.update(
                alternative_code=WATER,
                source_locators=[definition(code), definition(WATER)],
            )
        design[code] = plan
    return design


def finish_resumed_wave(ledger, tmp_path, request, design, collide):
    for batch, code in request["batches"].items():
        row_ids = ledger.read_batch(batch)[0]["example_id"]
        responses = [
            {
                "example_id": eid,
                "description": next(collide, f"Fictional resumed {code} {eid[:12]}"),
                "response_status": "generated",
            }
            for eid in row_ids
        ]
        ledger.ingest(
            batch,
            pl.DataFrame(responses).write_ndjson().encode(),
            "fixture-model",
            {"worker_id": "wave2-generator"},
        )
    ledger.screen(2, 1, "initial")
    with pytest.raises(ValueError):
        ledger.requests(2, 2, "repair", design)
    return qualify_resumed_tranche(ledger, tmp_path, 2, 1, "initial")


def qualify_resumed_tranche(
    ledger,
    tmp_path,
    wave,
    round_no,
    tranche,
    expected_codes=None,
    unresolved=(),
    reject_descriptions=(),
):
    args = (ledger, wave, round_no, tranche)
    export_review(*args)
    name = f"w{wave:03d}-r{round_no}-{tranche}"
    run = ledger.root
    decisions = []
    for phase in ("primary", "secondary"):
        packet = run / f"review-{phase}" / name / "packet.jsonl"
        for row in map(json.loads, packet.read_text().splitlines()):
            code = row["description"].split()[2]
            decisions.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": phase,
                    "assigned_code": code,
                    "rationale": "Fictional evidence",
                    "reference_locator": definition(code),
                    "description_sha256": _hash(row["description"].encode()),
                }
            )
    qualify(*args, judgments=write_lines(tmp_path / "answers.jsonl", decisions))
    empty = write_lines(tmp_path / "none.jsonl", [])
    qualify(*args, resolutions=empty)
    cards = json.loads((run / "review-labels" / name / "audit.json").read_bytes())
    if expected_codes is not None:
        assert set(cards) == expected_codes
    checks = []
    for code, card in cards.items():
        rows = [r for r in card["rows"] if r["description"] not in reject_descriptions]
        checks.append(
            {
                "code": code,
                "auditor_id": "independent auditor",
                "independent_of_generation": True,
                "review_ids": [r["review_id"] for r in rows],
                "rejected_review_ids": [
                    r["review_id"]
                    for r in card["rows"]
                    if r["description"] in reject_descriptions
                ],
                "confirmed_activity_ids": sorted({r["activity_id"] for r in rows}),
                "scope_exception": card["plan"].get("scope_exception"),
                "diversity_verified": code not in unresolved,
                "rationale": "Fictional audit",
                "boundary_review_ids": [],
                "corrective_contrasts": [],
            }
        )
    return qualify(
        *args,
        resolutions=empty,
        activities=write_lines(tmp_path / "audits.jsonl", checks),
    )


def test_resume_repairs_an_earlier_slot_once_in_its_original_wave(tmp_path):
    retained_code = "487110"
    parent = tmp_path / "parent"
    parent.mkdir()
    _, policy = build_stopped_parent(
        parent, opening_codes=(*TARGETS, retained_code), third_wave=("561599",)
    )
    child = tmp_path / "child"
    rq.prepare_continuation(parent, child, policy=policy)
    audit = tmp_path / "audit.json"
    audit.write_bytes(
        _json(positive_audit(json.loads((child / "audit-packet.json").read_bytes())))
    )
    rq.freeze_cohort(parent, child, audit, policy=policy)
    reviewed_child(rq.open_continuation(parent, child, policy=policy))
    assembly = rq.assemble_requalification(parent, child, policy=policy)
    counts = tmp_path / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    receipt = rq.publish_qualification(
        parent, child, comparison_path=counts, policy=policy
    )
    run = tmp_path / "resume"
    policy_path = tmp_path / "policy.json"
    policy_path.write_bytes(_json(policy))
    scale_cli.main(
        [
            "resume",
            "--run-dir",
            str(run),
            "--parent-run-dir",
            str(parent),
            "--continuation-run-dir",
            str(child),
            "--qualification",
            str(receipt),
            "--expected-sha256",
            _hash(receipt.read_bytes()),
            "--policy",
            str(policy_path),
        ]
    )
    ledger = scale_cli.open_ledger(run)
    with pytest.raises(ValueError, match="gate"):
        ledger.requests(3, 1, "initial", resume_design(ledger, 3))
    design = resume_design(ledger, 2)
    request = ledger.requests(2, 1, "initial", design)
    opening = pl.read_parquet(assembly / "corpus.parquet")
    prior = opening.filter(pl.col("code") == retained_code).row(0, named=True)
    assert (
        finish_resumed_wave(
            ledger, tmp_path, request, design, iter([prior["description"]])
        )
        == "pass"
    )
    original = scale_cli.open_ledger(parent).read_requests(1, 1)[0]
    repair = ledger.requests(1, 2, "repair", original)
    assert list(repair["batches"].values()) == [retained_code]
    slots = ledger.read_requests(1, 2, "repair")[1]
    assert [(s["slot"], s["format"]) for s in slots] == [
        (prior["slot"], prior["format"])
    ]
    batch = next(iter(repair["batches"]))
    req = ledger.read_batch(batch)[0].row(0, named=True)
    old = scale_cli.open_ledger(parent).read_batch(f"{rq.COHORT}.{retained_code}")[0]
    old_slot = old.filter(pl.col("example_id") == prior["example_id"])["slot_id"].item()
    assert req["slot_id"] == old_slot and req["example_id"] != prior["example_id"]
    with pytest.raises(ValueError, match="pending"):
        ledger.requests(3, 1, "initial", resume_design(ledger, 3))

    replies = [
        {
            "example_id": req["example_id"],
            "response_status": "generated",
            "description": f"Fictional replacement {retained_code} {req['example_id'][:12]}",
        }
    ]
    ledger.ingest(
        batch,
        pl.DataFrame(replies).write_ndjson().encode(),
        "fixture-model",
        {"worker_id": "late-generator"},
    )
    ledger.screen(1, 2, "repair")
    assert (
        qualify_resumed_tranche(ledger, tmp_path, 1, 2, "repair", {retained_code})
        == "pass"
    )
    publish_local(ledger)
    release = publish_local(ledger, report=True)
    repaired = pl.read_parquet(release / "corpus.parquet").filter(
        pl.col("code") == retained_code
    )
    assert repaired.height == 25
    assert (
        req["example_id"] in repaired["example_id"]
        and prior["example_id"] not in repaired["example_id"]
    )


def test_wave3_fixed_slots_validate_the_audited_family_matrix():
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3

    plans = {}
    for code in w3.TARGETS:
        families = ["first", "second"]
        activities = ["first"] * 4 + ["second"] * 4
        activities += ["first"] * 5 + ["second"] * 4
        activities += ["first"] * 2 + ["second"] * 3
        activities += ["first", "first", "second"]
        plans[code] = {
            "activities": dict.fromkeys(families, "fictional activity"),
            "contrasts": [
                {"alternative_code": str(100000 + i), "activity_id": family}
                for i, family in enumerate(activities[-3:])
            ],
            "slots": [
                {
                    "slot": slot,
                    "format": fmt,
                    "activity_id": family,
                    **(
                        {"alternative_code": str(100000 + slot - 23)}
                        if slot >= 23
                        else {}
                    ),
                }
                for (slot, fmt), family in zip(
                    rq.SLOT_FORMAT.items(), activities, strict=True
                )
            ],
        }
    rows = w3.cohort_slots(plans)
    assert len(rows) == 50
    assert {r["attempt"] for r in rows} == {1}
    plans[w3.TARGETS[1]]["slots"][-1]["activity_id"] = "first"
    with pytest.raises(ValueError, match="contrast|family"):
        w3.cohort_slots(plans)


def wave3_fictional_parent(root, monkeypatch):
    """Build the immutable opening pass, wave 2 pass and exact two-code wave 3 stop."""
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3

    for i, code in enumerate(w3.TARGETS):
        monkeypatch.setitem(DEFS, code, 2000 + i)
    first = root / "original"
    first.mkdir()
    _, policy = build_stopped_parent(
        first, third_wave=w3.TARGETS, fourth_wave=("424490", "487110")
    )
    opening = root / "opening"
    rq.prepare_continuation(first, opening, policy=policy)
    audit = root / "original-audit.json"
    audit.write_bytes(
        _json(positive_audit(json.loads((opening / "audit-packet.json").read_bytes())))
    )
    rq.freeze_cohort(first, opening, audit, policy=policy)
    reviewed_child(rq.open_continuation(first, opening, policy=policy))
    assembly = rq.assemble_requalification(first, opening, policy=policy)
    counts = root / "counts.json"
    counts.write_bytes(_json(fixture_comparison(assembly)))
    proof = rq.publish_qualification(
        first, opening, comparison_path=counts, policy=policy
    )
    policy_file = root / "policy.json"
    policy_file.write_bytes(_json(policy))
    run = root / "stopped"
    scale_cli.main(
        [
            "resume",
            "--run-dir",
            str(run),
            "--parent-run-dir",
            str(first),
            "--continuation-run-dir",
            str(opening),
            "--qualification",
            str(proof),
            "--expected-sha256",
            _hash(proof.read_bytes()),
            "--policy",
            str(policy_file),
        ]
    )
    parent = scale_cli.open_ledger(run)
    for wave, rounds in ((2, 1), (3, 3)):
        design = resume_design(parent, wave)
        for n in range(1, rounds + 1):
            tranche = "initial" if n == 1 else "repair"
            request = parent.requests(wave, n, tranche, design)
            fictional_responses(parent, request)
            parent.screen(wave, n, tranche)
            decision = qualify_resumed_tranche(
                parent, root, wave, n, tranche, unresolved=w3.TARGETS
            )
        assert decision == ("pass" if wave == 2 else "stop")
    assembly = publish_local(parent)
    roles = fictional_queries(assembly)
    evidence = independent_fictional_comparison(assembly, roles)
    assert evidence["augmented"]["match_counts"]["validation"] == {
        "exact": 2,
        "near_duplicate": 0,
    }
    counts.write_bytes(_json(evidence))
    release = publish_local(parent, report=True, comparison_path=counts)
    receipt = json.loads((release / "receipt.json").read_bytes())
    pins = {
        **{
            k: receipt[k]
            for k in (
                "assembly_sha256",
                "assembly_receipt_sha256",
                "comparison_sha256",
                "prepare_sha256",
            )
        },
        "release_id": release.name,
        "snapshot_sha256": _hash((release / "receipt.json").read_bytes()),
        "stop_sha256": _hash(
            (run / "qualifications" / w3.STOP / "receipt.json").read_bytes()
        ),
        "manifest_sha256": _hash((first / "manifest.parquet").read_bytes()),
        "report_sha256": receipt["files"]["report.json"],
        "corpus_sha256": receipt["files"]["corpus.parquet"],
    }
    monkeypatch.setattr(w3, "PINS", pins)
    monkeypatch.setattr(
        w3, "REFERENCES_SHA256", _hash((first / "references.parquet").read_bytes())
    )
    with pytest.raises(ValueError, match="gate|stopped"):
        parent.requests(4, 1, "initial", resume_design(parent, 4))
    return parent


def fictional_responses(ledger, request):
    for batch, code in request["batches"].items():
        rows = [
            {
                "example_id": eid,
                "description": f"Fictional activity {code} {eid[:15]}",
                "response_status": "generated",
            }
            for eid in ledger.read_batch(batch)[0]["example_id"]
        ]
        ledger.ingest(
            batch,
            pl.DataFrame(rows).write_ndjson().encode(),
            "fixture-model",
            {"worker_id": "fixture-generator"},
        )


def wave3_fictional_preflight(root, parent, monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3
    from labor_market_embeddings.synthetic_naics.scale_design import validate_design

    operator = root / "operator/preflight"
    operator.mkdir(parents=True)
    design = resume_design(parent, 3)
    for plan in design.values():
        families = list(plan["activities"])
        first, second = families
        slots = (
            [first] * 4
            + [second] * 4
            + [first] * 5
            + [second] * 4
            + [first] * 2
            + [second] * 3
            + [first, first, second]
        )
        for contrast, activity in zip(plan["contrasts"], slots[-3:], strict=True):
            contrast["activity_id"] = activity
        plan["slots"] = [
            {
                "slot": slot,
                "format": fmt,
                "activity_id": family,
                **({"alternative_code": WATER} if slot >= 23 else {}),
            }
            for (slot, fmt), family in zip(rq.SLOT_FORMAT.items(), slots, strict=True)
        ]
    normalized = validate_design(
        parent.manifest.filter(pl.col("code").is_in(w3.TARGETS)),
        parent.references,
        design,
        wave=3,
    )
    envelope = {
        "codes": design,
        "reference_sha256": w3.REFERENCES_SHA256,
        "prompt_revision": "fictional-wave-3",
        "designer_id": "fixture designer",
    }
    (operator / "design.json").write_bytes(_json(envelope))
    (operator / "scale-design.json").write_bytes(_json(normalized))
    audit = positive_audit(
        {
            "design_sha256": _hash(_json(normalized)),
            "references_sha256": w3.REFERENCES_SHA256,
            "design": normalized,
        }
    )
    audit["envelope_sha256"] = _hash(_json(envelope))
    (operator / "design-audit.json").write_bytes(_json(audit))
    sources = {
        str(root.parent / n): _hash((root.parent / n).read_bytes())
        for n in ("counts.json", "policy.json", "original-audit.json")
    }
    sources[str(parent.root / "receipt.json")] = parent.prepare_sha256
    roots = [root.parent / n for n in ("original", "opening", "stopped")]
    empty = root.parent / "held-child"
    empty.mkdir()
    roots.append(empty)
    fingerprint = {
        "schema_version": 1,
        "sources": sources,
        "roots": {str(r): artifact_hashes(r) for r in roots},
    }
    (operator / "source-fingerprints.json").write_bytes(_json(fingerprint))
    (operator / "parent-binding.json").write_bytes(
        _json({"stop_sha256": w3.PINS["stop_sha256"]})
    )
    monkeypatch.setattr(
        w3,
        "PREFLIGHT_PINS",
        {p.name: _hash(p.read_bytes()) for p in operator.iterdir()},
    )
    return operator


def test_wave3_fictional_child_uses_full_history_and_standard_review(
    tmp_path, monkeypatch
):
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3

    parent = wave3_fictional_parent(tmp_path, monkeypatch)
    child = tmp_path / "scale-2022-wave3-requalification" / "cohort"
    wave3_fictional_preflight(child.parent, parent, monkeypatch)
    scale_cli.main(
        ["wave3-cohort", "--parent-run-dir", str(parent.root), "--run-dir", str(child)]
    )
    with pytest.raises(ValueError, match="different stopped parent"):
        scale_cli.main(
            [
                "wave3-cohort",
                "--parent-run-dir",
                str(tmp_path / "other"),
                "--run-dir",
                str(child),
            ]
        )
    alias = child.with_name("cohort-retry")
    with pytest.raises(ValueError, match="canonical"):
        w3.prepare_cohort(parent.root, alias)
    assert not alias.exists()
    shutil.copytree(child, alias)
    binding = json.loads((alias / "receipt.json").read_bytes())
    (alias / "receipt.json").write_bytes(
        _json({**binding, "run_dir": str(alias.resolve())})
    )
    with pytest.raises(ValueError, match="canonical"):
        scale_cli.open_ledger(alias)
    ledger = scale_cli.open_ledger(child)
    req = ledger._verify(f"requests/{w3.COHORT}")[0]
    assert req["attempted"] == 50
    assert set(req["batches"].values()) == set(w3.TARGETS)
    with pytest.raises(ValueError, match="fixed cohort"):
        ledger.requests(3, 2, "repair", ledger.design)
    fictional_responses(ledger, req)
    ledger.screen(3, 1, "initial")
    screened = ledger.read_full_screen()
    assert screened.filter(pl.col("origin") == "wave3_fresh").height == 50
    assert not screened.filter(
        (pl.col("origin") != "wave3_fresh") & pl.col("code").is_in(w3.TARGETS)
    )["active"].any()
    assert qualify_resumed_tranche(ledger, tmp_path, 3, 1, "initial") == "pass"
    w3.verify_fingerprints(ledger)
    assert scale_cli.open_ledger(child).read_full_screen().equals(screened)
    verify_fictional_wave4_gate(ledger, tmp_path, monkeypatch)


def verify_fictional_wave4_gate(ledger, tmp_path, monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3
    from labor_market_embeddings.synthetic_naics import (
        scale_wave3_selection as selection,
    )
    from labor_market_embeddings.synthetic_naics.scale_release import candidate_bytes
    from labor_market_embeddings.synthetic_naics.scale_resume import (
        WAVE3_PROOF,
        verified_wave3_dispatch,
    )

    parent = ledger.parent
    monkeypatch.setattr(
        w3,
        "WAVE4_DESIGN_SHA256",
        _hash(_json(parent._design(4, resume_design(parent, 4)))),
        raising=False,
    )
    pins = w3.PINS
    operator = ledger.root.parent / "operator"
    historical = operator / "historical" / "reproduction.json"
    historical.parent.mkdir(exist_ok=True)
    # This fixture contains only synthetic role/count inputs.
    counts = json.loads((tmp_path / "counts.json").read_bytes())
    historical.write_bytes(
        _json(
            {
                **counts,
                "comparison_receipt_sha256": pins["comparison_sha256"],
                "assembly_receipt_sha256": pins["assembly_receipt_sha256"],
                "synthetic_contributing_rows": 2,
                "corpus_sha256": pins["corpus_sha256"],
            }
        )
    )
    monkeypatch.setattr(w3, "HISTORICAL_SHA256", _hash(historical.read_bytes()))
    proposed = selection.publish_proposed(ledger)
    with selection.staged_proposal(ledger) as transient:
        wire = transient.read_bytes()
    assert not transient.exists()
    assert not (proposed / "candidates.jsonl").exists()
    rows = pl.read_ndjson(wire)
    historical_assembly = parent.root / "assemblies" / pins["assembly_sha256"]
    roles = fictional_queries(historical_assembly)
    contributors, matches = selection.exact_contributors(
        rows["description"], roles, normalize_fixture
    )
    assert matches == {"validation": 2, "test": 0}
    survivors = rows.filter(~pl.Series(contributors))
    removed = {"matched_queries": matches, "excluded_synthetic_rows": sum(contributors)}
    surviving_wire = candidate_bytes(survivors)
    surviving_path = operator / "surviving-candidates.jsonl"
    surviving_path.write_bytes(surviving_wire)
    remediation_path = operator / "remediation.json"
    remediation_path.write_bytes(
        _json(
            {
                "schema_version": 1,
                "historical_comparison_sha256": pins["comparison_sha256"],
                "proposed_candidate_sha256": _hash(wire),
                "surviving_candidate_sha256": _hash(surviving_wire),
                "proposed_count": rows.height,
                "surviving_count": survivors.height,
                "net_quota_change": survivors.height - rows.height,
                **removed,
            }
        )
    )
    assembly = selection.publish_assembly(ledger, surviving_path, remediation_path)
    assert (assembly / "candidates.jsonl").read_bytes() == surviving_wire
    final_counts = operator / "comparison.json"
    independent = independent_fictional_comparison(assembly, roles)
    for arm in ("baseline", "augmented"):
        assert independent[arm]["status"] == "clear"
        assert independent[arm]["match_counts"] == {
            role: {"exact": 0, "near_duplicate": 0} for role in ("validation", "test")
        }
    final_counts.write_bytes(_json(independent))
    hold = selection.publish_qualification(ledger, assembly, None)
    proof = selection.publish_qualification(ledger, assembly, final_counts)
    digest = _hash(proof.read_bytes())
    run = ledger.root.parent / "dispatch"

    def bind(path, sha):
        scale_cli.main(
            [
                "resume-wave3",
                "--run-dir",
                str(run),
                "--parent-run-dir",
                str(parent.root),
                "--continuation-run-dir",
                str(ledger.root),
                "--qualification",
                str(path),
                "--expected-sha256",
                sha,
            ]
        )

    def request(wave=4):
        design_file = operator / "wave-design.json"
        design_file.write_bytes(_json(resume_design(parent, 4)))
        scale_cli.main(
            [
                "requests",
                "--run-dir",
                str(run),
                "--wave",
                str(wave),
                "--round",
                "1",
                "--design",
                str(design_file),
            ]
        )

    with pytest.raises(ValueError):
        bind(hold, _hash(hold.read_bytes()))
    assert not run.exists()
    bind(proof, digest)
    cache = run / "requests/w004-r1-initial"
    with pytest.raises(ValueError):
        request(5)
    assert not cache.exists()
    for replay in (False, True):
        assert cache.is_dir() == replay
        binding_path = run / "receipt.json"
        copy_path = run / WAVE3_PROOF
        original_binding = binding_path.read_bytes()
        original_copy = copy_path.read_bytes()
        try:
            binding = json.loads(original_binding)
            held_digest = _hash(hold.read_bytes())
            copy_path.write_bytes(hold.read_bytes())
            binding_path.write_bytes(
                _json(
                    {
                        **binding,
                        "expected_sha256": held_digest,
                        "qualification": str(hold),
                        "files": {WAVE3_PROOF: held_digest},
                    }
                )
            )
            with pytest.raises(ValueError, match="hold"):
                request()
            copy_path.write_bytes(original_copy)
            binding_path.write_bytes(
                _json({**binding, "qualification": str(copy_path)})
            )
            with pytest.raises(ValueError, match="outside"):
                request()
        finally:
            copy_path.write_bytes(original_copy)
            binding_path.write_bytes(original_binding)
        for path in (
            proof,
            proof.parent / "comparison.json",
            assembly / "candidates.jsonl",
            ledger.root / "locked-primary" / w3.COHORT / "judgments.jsonl",
            ledger.root.parent / "operator/preflight/design-audit.json",
            parent.root / "qualifications" / w3.STOP / "receipt.json",
        ):
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with pytest.raises(ValueError):
                request()
            path.write_bytes(original)
        saved = proof.rename(operator / "held-out-receipt.json")
        with pytest.raises((FileNotFoundError, ValueError)):
            request()
        saved.rename(proof)
        assert cache.is_dir() == replay
        request()
        rec = json.loads((cache / "receipt.json").read_bytes())
        assert rec["review_evidence"] == {WAVE3_PROOF: digest}
        assert (
            rec["manifest_order"]
            == parent.manifest.filter(pl.col("wave") == 4)["code"].to_list()
        )
        assert rec["attempted"] == 25 * len(rec["manifest_order"])
    check_wave4_batch_consumers(run, operator)
    check_rewritten_wave4_cache(run, operator / "wave-design.json")
    dispatch = scale_cli.open_ledger(run)
    assert dispatch.opening.screen.filter(pl.col("active"))[
        "example_id"
    ].sort().to_list() == sorted(survivors["example_id"])
    assert dispatch.opening.history.qualifications[-1][
        "wave_rates"
    ] == parent.opening.history.qualifications[-1]["wave_rates"] | {
        k: v
        for k, v in ledger.parent_history.qualifications[-1]["wave_rates"].items()
        if k != "1"
    }

    with verified_wave3_dispatch(run) as current:
        design = resume_design(parent, 4)
        target = next(iter(design))
        initial = current.requests(4, 1, "initial", design)
        fictional_responses(current, initial)
        current.screen(4, 1, "initial")
        with pytest.raises(ValueError):
            current.requests(4, 2, "repair", design)
        assert (
            qualify_resumed_tranche(
                current, tmp_path, 4, 1, "initial", unresolved={target}
            )
            == "needs_repair"
        )
        with pytest.raises(ValueError):
            current.requests(4, 3, "repair", design)
        assert not (run / "requests/w004-r3-repair").exists()
        with pytest.raises(ValueError):
            current.requests(4, 2, "repair", {})
        second = current.requests(4, 2, "repair", design)
        assert second["manifest_order"] == list(second["batches"].values()) == [target]
        assert (
            second["parents"]["requests/w004-r1-initial"]
            == current.read_requests(4, 1)[3]
        )
        assert current.requests(4, 2, "repair", design) == second
        fictional_responses(current, second)
        current.screen(4, 2, "repair")
        with pytest.raises(ValueError):
            current.requests(4, 3, "repair", design)
        assert (
            qualify_resumed_tranche(
                current, tmp_path, 4, 2, "repair", unresolved={target}
            )
            == "needs_repair"
        )
        third = current.requests(4, 3, "repair", design)
        assert third["manifest_order"] == [target]
        assert (
            third["parents"]["screens/w004-r2-repair"]
            == current.read_screen_receipt(4, 2, "repair")[1]
        )
        fictional_responses(current, third)
        current.screen(4, 3, "repair")
        assert qualify_resumed_tranche(current, tmp_path, 4, 3, "repair") == "pass"

    with verified_wave3_dispatch(run) as current:
        check_rewritten_repair_cache(current, third, second)
        assert current.requests(4, 2, "repair", design) == second
        assert current.requests(4, 3, "repair", design) == third
        check_rewritten_repair_cache(current, third, second)
        with pytest.raises(ValueError):
            current.requests(5, 1, "initial", design)


def check_rewritten_repair_cache(ledger, third, second):
    batch, code = next(iter(second["batches"].items()))
    directory = ledger.root / "requests/w004-r2-repair"
    receipt = directory / "receipt.json"
    payload = directory / f"{code}.jsonl"
    original_receipt = receipt.read_bytes()
    original_payload = payload.read_bytes()
    modified = (
        pl.read_ndjson(original_payload)
        .with_columns(pl.lit("changed repair prompt").alias("prompt"))
        .write_ndjson()
        .encode()
    )
    try:
        payload.write_bytes(modified)
        changed = json.loads(original_receipt)
        changed["files"][payload.name] = _hash(modified)
        receipt.write_bytes(_json(changed))
        with pytest.raises(ValueError):
            ledger.read_batch(batch)
        with pytest.raises(ValueError):
            ledger.read_batch(next(iter(third["batches"])))
    finally:
        payload.write_bytes(original_payload)
        receipt.write_bytes(original_receipt)
    judgments = ledger.root / "locked-primary/w004-r1-initial/judgments.jsonl"
    original = judgments.read_bytes()
    try:
        judgments.write_bytes(original + b" ")
        with pytest.raises(ValueError):
            ledger.read_batch(batch)
    finally:
        judgments.write_bytes(original)


def check_rewritten_wave4_cache(run, design_file):
    """A self-consistent rewrite of a batch and its cached receipt must fail replay."""
    cached = run / "requests/w004-r1-initial"
    proof = cached / "receipt.json"
    original_proof = proof.read_bytes()
    record = json.loads(original_proof)
    batch = cached / f"{record['manifest_order'][0]}.jsonl"
    original_batch = batch.read_bytes()
    try:
        modified = pl.read_ndjson(original_batch).with_columns(
            pl.lit("changed prompt").alias("prompt")
        )
        payload = modified.write_ndjson().encode()
        batch.write_bytes(payload)
        record["files"][batch.name] = _hash(payload)
        proof.write_bytes(_json(record))
        with pytest.raises(
            ValueError, match=r"Digest mismatch for w004-r1-initial/receipt\.json"
        ):
            scale_cli.main(
                [
                    "requests",
                    "--run-dir",
                    str(run),
                    "--wave",
                    "4",
                    "--round",
                    "1",
                    "--design",
                    str(design_file),
                ]
            )
    finally:
        batch.write_bytes(original_batch)
        proof.write_bytes(original_proof)


def normalize_fixture(text):
    return re.sub("[^a-z0-9]+", " ", text.lower()).strip()


def fictional_queries(stopped_assembly):
    rows = pl.read_ndjson((stopped_assembly / "candidates.jsonl").read_bytes())
    # Two partial queries come from durable wave 2 rows. Numbers in the remaining
    # fictional role entries keep the full 4,042/3,013 comparison denominators.
    durable = [
        s.split()[-1]
        for s in rows["description"]
        if s.startswith("Fictional activity 312111 ")
    ]
    return {
        "validation": durable[:2] + [f"zqxval{n:06d}" for n in range(4040)],
        "test": [f"zqxtst{n:06d}" for n in range(3013)],
    }


def independent_fictional_comparison(assembly, roles):
    """Count exact hits and character-trigram Jaccard hits directly on the wire."""
    template = json.loads((assembly / "comparison-template.json").read_bytes())
    rows = pl.read_ndjson((assembly / "candidates.jsonl").read_bytes())
    baseline = ["A fictional incumbent with its own examples"]

    def grams(text):
        return {
            word[i : i + 3]
            for token in text.split()
            for word in [" " + token + " "]
            for i in range(max(1, len(word) - 2))
        }

    for arm, texts in (
        ("baseline", baseline),
        ("augmented", [*baseline, *rows["description"]]),
    ):
        corpus = [(" " + s + " ", grams(s)) for s in map(normalize_fixture, texts)]
        counts = {}
        for role, queries in roles.items():
            exact = near = 0
            for query in map(normalize_fixture, queries):
                pattern = " " + query + " "
                exact += any(pattern in target for target, _ in corpus)
                qgrams = grams(query)
                near += any(
                    10 * min(len(qgrams), len(cgrams))
                    >= 9 * max(len(qgrams), len(cgrams))
                    and 10 * len(qgrams & cgrams) >= 9 * len(qgrams | cgrams)
                    for _, cgrams in corpus
                )
            counts[role] = {"exact": exact, "near_duplicate": near}
        template[arm].update(
            role_counts={role: len(queries) for role, queries in roles.items()},
            match_counts=counts,
            status="issue"
            if any(any(r.values()) for r in counts.values())
            else "clear",
        )
    return template


def test_wave3_screen_wire_is_stable_across_input_column_order():
    from labor_market_embeddings.synthetic_naics import scale_wave3 as w3

    code = w3.TARGETS[0]
    history = pl.DataFrame(
        [
            {
                "example_id": "prior",
                "code": code,
                "description": "Fixture old service",
                "active": True,
                "response_status": "generated",
                "wave": 3,
                "round": 3,
                "slot": 1,
            }
        ]
    )
    fresh = pl.DataFrame(
        [
            {
                "example_id": "new",
                "code": code,
                "description": "Different fictional work",
                "response_status": "generated",
                "wave": 3,
                "round": 1,
                "slot": 1,
            }
        ]
    )
    refs = pl.DataFrame(
        [
            {
                "code": code,
                "kind": "definition",
                "text": "Fictional source",
                "locator": "fixture",
            }
        ]
    )
    screen = w3.Wave3Cohort._screen_histories
    first = screen(None, history, fresh, refs, confirmed_ids=set())
    other = screen(
        None,
        history.select(reversed(history.columns)),
        fresh.select(reversed(fresh.columns)),
        refs,
        confirmed_ids=set(),
    )
    assert first.columns == sorted(first.columns)
    assert first.write_ndjson() == other.write_ndjson()
    assert (
        first.filter(pl.col("origin") == "wave3_fresh").write_ndjson()
        == other.filter(pl.col("origin") == "wave3_fresh").write_ndjson()
    )


def check_wave4_batch_consumers(run, operator):
    """All ordinary consumers reject tampering before handing out a row or saving a response."""
    ledger = scale_cli.open_ledger(run)
    cache = run / "requests/w004-r1-initial"
    receipt = cache / "receipt.json"
    original = receipt.read_bytes()
    code = json.loads(original)["manifest_order"][0]
    batch = f"w004-r1-initial.{code}"
    batch_file = cache / f"{code}.jsonl"
    design_file = cache / "design.json"
    batch_bytes = batch_file.read_bytes()
    design_bytes = design_file.read_bytes()
    requests = ledger.read_batch(batch)[0]
    replies = [
        {
            "example_id": eid,
            "response_status": "generated",
            "description": f"Fictional wave four row {eid}",
        }
        for eid in requests["example_id"]
    ]
    responses = write_lines(operator / "fixture-responses.jsonl", replies)
    settings = operator / "fixture-generator.json"
    settings.write_bytes(_json({"worker_id": "fictional-generator"}))
    for corruption in ("payload", "missing_evidence", "design"):
        record = json.loads(original)
        try:
            if corruption == "payload":
                forged = pl.read_ndjson(batch_bytes).with_columns(
                    pl.lit("Forged prompt").alias("prompt")
                )
                batch_file.write_bytes(forged.write_ndjson().encode())
                record["files"][batch_file.name] = _hash(batch_file.read_bytes())
            elif corruption == "missing_evidence":
                del record["review_evidence"]
            else:
                plan = json.loads(design_bytes)
                plan[code]["prompt_guidance"] = "Fictional replacement design"
                design_file.write_bytes(_json(plan))
                record["files"][design_file.name] = _hash(design_file.read_bytes())
            receipt.write_bytes(_json(record))
            with pytest.raises(ValueError, match="[Dd]igest|design|qualification"):
                ledger.read_batch(batch)
            with pytest.raises(ValueError, match="[Dd]igest|design|qualification"):
                scale_cli.main(
                    [
                        "ingest",
                        "--run-dir",
                        str(run),
                        "--batch-id",
                        batch,
                        "--responses",
                        str(responses),
                        "--generation-config",
                        str(settings),
                        "--model-version",
                        "fixture",
                    ]
                )
            assert not (run / "responses" / batch).exists()
        finally:
            batch_file.write_bytes(batch_bytes)
            design_file.write_bytes(design_bytes)
            receipt.write_bytes(original)
    published_proof = Path(
        json.loads((run / "receipt.json").read_bytes())["qualification"]
    )
    comparison = published_proof.parent / "comparison.json"
    saved = comparison.rename(operator / "temporarily-missing-comparison.json")
    try:
        with pytest.raises((FileNotFoundError, ValueError)):
            ledger.read_batch(batch)
        with pytest.raises((FileNotFoundError, ValueError)):
            ledger.ingest(
                batch,
                responses.read_bytes(),
                "fixture",
                {"worker_id": "fictional-generator"},
            )
        assert not (run / "responses" / batch).exists()
    finally:
        saved.rename(comparison)
    assert ledger.read_batch(batch)[0].equals(requests)


def test_wave4_frozen_cohort_cli_and_activity_witnesses(
    stopped_parent, tmp_path, monkeypatch
):
    """Exercise ordinary commands with fictional sources, responses and a held parent."""
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from contextvars import copy_context
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import scale_wave4 as w4
    from labor_market_embeddings.synthetic_naics.scale_ledger import freeze_requests
    from labor_market_embeddings.synthetic_naics.scale_release import candidate_bytes
    from labor_market_embeddings.synthetic_naics.scale_review import read_review_history

    parent_root = tmp_path / "scale-2022-wave3-requalification"
    dispatch = parent_root / "dispatch"
    dispatch.mkdir(parents=True)
    old_root, old_policy = stopped_parent
    old = scale_cli.open_ledger(old_root)
    old_screen, screen_digest = old.read_screen(1, 3, "repair")
    old_screen = old_screen.with_columns(pl.lit("historical").alias("origin"))
    prior = pl.read_parquet(
        old_root / "releases" / old_policy["parent"]["release_id"] / "corpus.parquet"
    )
    history = read_review_history(old, require_latest=True)
    code = "561450"
    alternatives = ["561611", "561440", "522390"]
    for i, c in enumerate([code, *alternatives]):
        monkeypatch.setitem(DEFS, c, 4000 + i)
    refs = pl.concat(
        [
            old.references,
            pl.DataFrame(
                [
                    {
                        "code": c,
                        "kind": "definition",
                        "text": f"Fictional definition {c}",
                        "locator": definition(c),
                    }
                    for c in [code, *alternatives]
                ]
            ).select(old.references.columns),
        ]
    )
    manifest = old.manifest.with_columns(
        pl.when(pl.col("wave") == 1).then(1).otherwise(5).alias("wave").cast(pl.Int64)
    )
    manifest = pl.concat(
        [
            manifest,
            pl.DataFrame(
                [
                    {"code": c, "wave": 4 if c == code else 5, "sector_code": c[:2]}
                    for c in [code, *alternatives]
                ]
            ).select(manifest.columns),
        ]
    )
    parent = SimpleNamespace(
        root=dispatch,
        manifest=manifest,
        config=old.config,
        references=refs,
        opening=SimpleNamespace(fresh_reviews=set(), check_coverage=lambda *a: None),
        read_screen=lambda *a, **kw: (old_screen, screen_digest),
    )

    @contextmanager
    def fictional_parent(root, binding, fingerprint):
        assert root == parent_root
        yield parent, history, prior

    monkeypatch.setattr(w4, "_verified_parent", fictional_parent)
    run = tmp_path / "scale-2022-wave4-requalification/cohort"
    inputs = run.parent / "operator/preflight"
    inputs.mkdir(parents=True)
    report, rating = "credit_history_reporting", "credit_rating_services"
    plan = {
        "activities": {
            report: "Furnish a credit history",
            rating: "Assign a credit rating",
        },
        "activity_locators": {fam: [definition(code)] for fam in [report, rating]},
        "contrasts": [
            {
                "activity_id": fam,
                "alternative_code": other,
                "distinguishing_fact": f"Fictional distinction from {other}",
                "source_locators": [definition(code), definition(other)],
            }
            for fam, other in zip([report, report, rating], alternatives, strict=True)
        ],
    }
    from labor_market_embeddings.synthetic_naics.scale_design import validate_design

    normalized = validate_design(
        manifest.filter(pl.col("code") == code), refs, {code: plan}, wave=4
    )
    families = (
        [report] * 4
        + [rating] * 4
        + [report] * 5
        + [rating] * 4
        + [report] * 2
        + [rating] * 3
        + [report] * 2
        + [rating]
    )
    slots = [
        {
            "code": code,
            "slot": n,
            "format": fmt,
            "activity_id": fam,
            "attempt": 1,
            **({"alternative_code": alternatives[n - 23]} if n >= 23 else {}),
        }
        for (n, fmt), fam in zip(rq.SLOT_FORMAT.items(), families, strict=True)
    ]
    run_id, rev = "fictional-renewal", "fictional-revision"
    frame = freeze_requests(
        refs, normalized, pl.DataFrame(slots), run_id=run_id, prompt_revision=rev
    ).sort("slot")
    allocation = {
        fmt: {
            fam: sum(s["format"] == fmt and s["activity_id"] == fam for s in slots)
            for fam in [report, rating]
        }
        for fmt in set(rq.SLOT_FORMAT.values())
    }
    plan.update(
        slots=[
            {**s, "request_id": row["slot_id"], "candidate_id": row["example_id"]}
            for s, row in zip(slots, frame.iter_rows(named=True), strict=True)
        ],
        allocation=allocation,
    )
    envelope = {
        "codes": {code: plan},
        "run_id": run_id,
        "prompt_revision": rev,
        "designer_id": "fiction-designer",
        "reference_sha256": "fiction-ref",
        "normalized_design_sha256": _hash(_json(normalized)),
    }
    audit = positive_audit(
        {
            "design": normalized,
            "design_sha256": _hash(_json(normalized)),
            "references_sha256": "fiction-ref",
        }
    )
    audit["envelope_sha256"] = _hash(_json(envelope))
    audit["decisions"][code].update(approved_allocation=allocation)
    binding = {
        "parent_dir": str(parent_root),
        "screen_sha256": screen_digest,
        "references_sha256": "fiction-ref",
        "checkpoint_sha256": "fiction-checkpoint",
        "stop_sha256": "fiction-stop",
    }
    payloads = {
        "design.json": envelope,
        "scale-design.json": normalized,
        "parent-binding.json": binding,
        "source-fingerprints.json": {},
        "design-audit.json": audit,
    }

    def pin_inputs():
        for name, value in payloads.items():
            (inputs / name).write_bytes(_json(value))
        monkeypatch.setattr(
            w4, "PREFLIGHT_PINS", {n: _hash(_json(v)) for n, v in payloads.items()}
        )

    pin_inputs()
    prepare = [
        "wave4-cohort",
        "--parent-run-dir",
        str(parent_root),
        "--run-dir",
        str(run),
    ]
    request = [
        "requests",
        "--run-dir",
        str(run),
        "--wave",
        "4",
        "--round",
        "1",
        "--design",
        str(inputs / "scale-design.json"),
    ]
    audit["decisions"][code]["approved"] = False
    pin_inputs()
    with pytest.raises(ValueError, match="audit"):
        scale_cli.main(prepare)
    assert not run.exists()
    audit["decisions"][code]["approved"] = True
    pin_inputs()
    scale_cli.main(prepare)
    scale_cli.main(request)
    scale_cli.main(request)
    for pos, value in [(4, "5"), (6, "2")]:
        invalid = request.copy()
        invalid[pos] = value
        with pytest.raises(ValueError, match="fixed"):
            scale_cli.main(invalid)
    bad = tmp_path / "changed.json"
    bad.write_bytes(_json({}))
    with pytest.raises(ValueError, match="design"):
        scale_cli.main([*request[:-1], str(bad)])
    ledger = scale_cli.open_ledger(run)
    batch = w4.COHORT + "." + code
    # A caller can retain the ledger after open_ledger releases its source locks.
    audit_path = inputs / "design-audit.json"
    frozen_audit = audit_path.read_bytes()
    with w4.verified_cohort(run) as held, ThreadPoolExecutor(max_workers=1) as executor:
        inherited_context = copy_context()
        audit_path.write_bytes(frozen_audit + b" ")
        try:
            future = executor.submit(inherited_context.run, held.read_batch, batch)
            with pytest.raises(ValueError, match="Digest mismatch"):
                future.result(timeout=10)
        finally:
            audit_path.write_bytes(frozen_audit)
    audit_path.write_bytes(frozen_audit + b" ")
    try:
        with pytest.raises(ValueError, match="Digest mismatch"):
            ledger.read_batch(batch)
        with pytest.raises(ValueError, match="Digest mismatch"):
            ledger.requests(4, 1, "initial", normalized)
        with pytest.raises(ValueError, match="Digest mismatch"):
            ledger.ingest(batch, b"", "fiction", {"worker_id": "fiction-generator"})
        with pytest.raises(ValueError, match="Digest mismatch"):
            inherited_context.run(held.read_batch, batch)
        assert not (run / "responses" / batch).exists()
    finally:
        audit_path.write_bytes(frozen_audit)
    frozen = ledger.read_batch(batch)[0].sort("slot")
    assert frozen["example_id"].to_list() == frame["example_id"].to_list()
    assert frozen["slot_id"].to_list() == frame["slot_id"].to_list()
    assert frozen.height == 25
    rows = [
        {
            "example_id": r["example_id"],
            "description": f"Fictional service {code} {r['slot']} {r['example_id'][:10]}",
            "response_status": "generated",
        }
        for r in frozen.iter_rows(named=True)
    ]
    rows[4]["description"] = (
        f"Fictional report {code} furnishing payment history to a bank"
    )
    ledger.ingest(
        batch,
        pl.DataFrame(rows).write_ndjson().encode(),
        "fiction",
        {"worker_id": "fiction-generator"},
    )
    ledger.screen(4, 1, "initial")
    qualify_resumed_tranche(
        ledger, tmp_path, 4, 1, "initial", reject_descriptions={rows[4]["description"]}
    )
    corpus, report_card, combined = w4.build_selection(ledger)
    assert rows[4]["example_id"] not in corpus["example_id"]
    assert report_card["counts"] == {
        "attempted": 25,
        "generated": 25,
        "eligible": 25,
        "reviewed": 25,
        "exact": 25,
        "admitted": 24,
    }
    assert (
        combined.qualifications[-1]["wave_rates"]
        == history.qualifications[-1]["wave_rates"]
    )
    assert (
        corpus.filter(pl.col("code") != code)
        .sort("example_id")
        .equals(prior.sort("example_id"))
    )
    survivors = corpus.filter(
        (pl.col("activity_id") != rating) | (pl.col("slot") == 25)
    )
    _, held, _ = w4.build_selection(ledger, candidate_bytes(survivors))
    assert (
        not held["activity_coverage"][code]["passes"] and not held["precomparison_pass"]
    )
    stored = run / "requests" / w4.COHORT / (code + ".jsonl")
    stored.write_bytes(stored.read_bytes() + b" ")
    with pytest.raises(ValueError):
        scale_cli.main(request)


def test_wave4_parent_context_holds_dispatch_lock_and_rechecks_inventory(
    tmp_path, monkeypatch
):
    import fcntl
    import os
    from contextlib import contextmanager
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import scale_wave4 as w4

    root = tmp_path / "parent"
    dispatch = root / "dispatch"
    dispatch.mkdir(parents=True)
    corpus = pl.DataFrame({"example_id": ["fictional-survivor"]})
    stop = "fictional-stop"
    prepare = "fictional-prepare"
    screen = "fictional-screen"
    receipt = {"prepare_sha256": prepare, "decision": "hold", "screen_sha256": screen}
    checkpoint = _hash(_json(receipt))
    directory = root / "operator/wave-4/cumulative" / checkpoint
    directory.mkdir(parents=True)
    (directory / "receipt.json").write_bytes(_json(receipt))
    corpus.write_parquet(directory / "corpus.parquet")
    binding = {
        "dispatch_prepare_sha256": prepare,
        "checkpoint_sha256": checkpoint,
        "screen_sha256": screen,
        "stop_sha256": stop,
        "checkpoint_files": {
            "corpus.parquet": _hash((directory / "corpus.parquet").read_bytes())
        },
    }
    inventory = artifact_hashes(root)
    fingerprint = {
        "tree": {"sha256": _hash(_json(inventory)), "file_count": len(inventory)}
    }
    ancestor_locks = []

    @contextmanager
    def verified_dispatch(path):
        assert path == dispatch
        ancestor_locks.append(True)
        try:
            yield SimpleNamespace(prepare_sha256=prepare)
        finally:
            ancestor_locks.pop()

    history = SimpleNamespace(
        evidence=[("qualifications/w004-r3-repair/receipt.json", stop)],
        qualifications=[
            {
                "decision": "stop",
                "exhausted_semantic_codes": ["561450"],
                "failed_rate_waves": [],
                "wave_rates": dict.fromkeys("1234"),
            }
        ],
    )
    monkeypatch.setattr(w4, "verified_wave3_dispatch", verified_dispatch)
    monkeypatch.setattr(w4, "read_review_history", lambda *a, **kw: history)
    fd = os.open(dispatch, os.O_RDONLY)
    try:
        with w4._verified_parent(root, binding, fingerprint) as (_, _, prior):
            assert ancestor_locks and prior.equals(corpus)
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        assert not ancestor_locks
        (dispatch / "unexpected").write_bytes(b"changed")
        with (
            pytest.raises(ValueError, match="inventory"),
            w4._verified_parent(root, binding, fingerprint),
        ):
            pytest.fail("A changed held tree cannot authorize the cohort")
    finally:
        os.close(fd)


def test_wave5_plan9_has_only_the_approved_schedule():
    from labor_market_embeddings.synthetic_naics import scale_wave5

    slots = scale_wave5.approved_slots()
    expected = (
        {
            (code, slot, family)
            for code in ("441222", "441227")
            for family, numbers in (("A", (1, 2, 9, 18)), ("B", (3, 10, 11, 19, 23)))
            for slot in numbers
        }
        | {
            (code, slot, "B")
            for code in ("533110", "622210", "713950")
            for slot in (10, 19, 23)
        }
        | {("459410", slot, "office_retail") for slot in range(14, 23)}
    )
    assert {(r["code"], r["slot"], r["activity_id"]) for r in slots} == expected
    assert len(slots) == 36
    assert {f: sum(r["format"] == f for r in slots) for f in rq.QUOTAS} == {
        "short_phrase": 6,
        "compact_description": 13,
        "owner_style": 12,
        "close_code": 5,
    }
    for changed in [
        [dict(slots[0], code="111199"), *slots[1:]],
        [*slots, dict(slots[0], slot=4)],
        slots[1:],
    ]:
        with pytest.raises(ValueError, match="Plan 9"):
            scale_wave5.validate_slots(changed)


def test_wave5_plan9_refuses_unsigned_authorization(tmp_path):
    from labor_market_embeddings.synthetic_naics import scale_wave5

    with pytest.raises(ValueError, match="stale Plan 9 authorization"):
        scale_wave5.prepare_cohort(
            tmp_path / scale_wave5.PARENT_NAME,
            tmp_path / scale_wave5.RUN_NAME / "cohort",
            tmp_path / "unsigned",
        )


def test_wave5_plan9_request_frame_refuses_reused_id_and_changed_boundary():
    from labor_market_embeddings.synthetic_naics import scale_wave5

    design = {
        code: {"contrasts": [{"alternative_code": alt}]}
        for code, alt in scale_wave5.BOUNDARY.items()
    }
    frame = (
        pl.DataFrame(scale_wave5.approved_slots())
        .with_columns(
            pl.col("code").alias("sector_code"),
            pl.col("code").is_not_null().alias("unused"),
        )
        .with_row_index("example_id")
        .with_columns(
            pl.col("example_id").cast(pl.String),
            (pl.lit("slot-") + pl.col("example_id").cast(pl.String)).alias("slot_id"),
            pl.when(pl.col("slot") == 23)
            .then(pl.col("code").replace_strict(scale_wave5.BOUNDARY, default=None))
            .otherwise(None)
            .alias("alternative_code"),
        )
    )
    prior = pl.DataFrame({"example_id": ["historical"], "slot_id": ["historical"]})
    scale_wave5.validate_requests(frame, design, prior)
    with pytest.raises(ValueError, match="prior request or candidate"):
        scale_wave5.validate_requests(
            frame, design, prior.with_columns(pl.lit("slot-1").alias("slot_id"))
        )
    with pytest.raises(ValueError, match="boundary"):
        scale_wave5.validate_requests(
            frame.with_columns(
                pl.when(pl.col("slot") == 23)
                .then(pl.lit("123456"))
                .otherwise(pl.col("alternative_code"))
                .alias("alternative_code")
            ),
            design,
            prior,
        )


def test_wave5_plan9_rates_require_all_eligible_labels_and_every_format():
    from labor_market_embeddings.synthetic_naics import scale_wave5

    fresh = pl.DataFrame(
        [
            {
                **r,
                "example_id": str(i),
                "description": f"Fictional description {i}",
                "response_status": "generated",
                "mechanically_eligible": r["slot"] != 23,
            }
            for i, r in enumerate(scale_wave5.approved_slots())
        ]
    )
    judged = pl.DataFrame(
        [
            {
                "example_id": r["example_id"],
                "review_id": f"review-{r['example_id']}",
                "assigned_code": r["code"],
                "outcome": "exact",
                "description_sha256": _hash(r["description"].encode()),
                "judgment_sha256": "1" * 64,
            }
            for r in fresh.filter(pl.col("mechanically_eligible")).to_dicts()
        ]
    )
    scores = scale_wave5.score_fresh(fresh, judged)
    assert scores["mechanical_pass"] is True
    assert scores["exact_pass"] is False
    assert scores["by_format"]["close_code"]["reviewed"] == 0
    with pytest.raises(ValueError, match="eligible"):
        scale_wave5.score_fresh(fresh, judged.slice(1))


def _plan9_fixture_parent_rows():
    from labor_market_embeddings.synthetic_naics import scale_wave5
    from labor_market_embeddings.synthetic_naics.scale_review import JUDGED_SCHEMA

    label_sha = _hash(_json({"stage": "review-labels", "fixture": "historical"}))
    source, labels, witnesses = [], [], []
    positions = {
        (code, slot)
        for code, slots in scale_wave5.INCUMBENT_SLOTS.items()
        for slot in slots
    }
    replacements = {
        (row["code"], row["slot"])
        for row in scale_wave5.approved_slots()
        if row["code"] != scale_wave5.OFFICE
    }

    def historical_row(code, slot, *, wrong=False):
        description = (
            "Historic fictional mistaken wholesale distributor 441222"
            if wrong
            else f"Frozen fictional enterprise {code} holding occupied slot {slot}"
        )
        example_id = _hash(f"fixture:{description}".encode())
        return {
            "example_id": example_id,
            "slot_id": _hash(f"historical-slot:{code}:{slot}".encode()),
            "code": code,
            "slot": slot,
            "format": rq.SLOT_FORMAT[slot],
            "activity_id": f"{code}-historic",
            "description": description,
            "source_locators": ["original fixture reference"],
            "alternative_code": None,
            "distinguishing_fact": None,
            "prompt_revision": "fixture-original",
            "model_version": "fiction",
            "generation_config": '{"worker_id": "fixture-historical-writer"}',
            "batch_sha256": _hash(b"fixture historical response"),
            "judgment_sha256": label_sha,
            "activity_sha256": scale_wave5.STOP_SHA,
            "provenance": "synthetic",
            "active": True,
            "mechanically_eligible": True,
            "response_status": "generated",
            "origin": "parent",
            "wave": 5,
            "round": 2,
            "attempt": 2,
            "tranche": "repair",
        }

    def judgment(row, assigned_code):
        return {
            "example_id": row["example_id"],
            "review_id": _hash(f"fixture judgment:{row['example_id']}".encode()),
            "description_sha256": _hash(row["description"].encode()),
            "judgment_sha256": label_sha,
            "assigned_code": assigned_code,
            "outcome": "exact" if row["code"] == assigned_code else "different_code",
            "needs_second_review": False,
            "second_review_id": None,
            "independent_exact": False,
            "sequence": 9,
            "generated_sequence": 9,
            "dispatch_review_sequence": 8,
        }

    for code, slot in sorted(positions | replacements):
        row = historical_row(code, slot)
        label = judgment(row, code)
        source.append(row)
        labels.append(label)
        if (code, slot) in positions:
            witnesses.append(
                {
                    "code": code,
                    "slot": slot,
                    "example_id": row["example_id"],
                    "review_id": label["review_id"],
                    "description_sha256": label["description_sha256"],
                    "label_receipt_sha256": label_sha,
                    "activity_receipt_sha256": scale_wave5.STOP_SHA,
                }
            )

    audits = []
    shards = [{}, {}]
    for i, code in enumerate(sorted(scale_wave5.INCUMBENT_SLOTS)):
        reviewer = i % 2 + 1
        audit = {
            "code": code,
            "auditor_id": f"wave5-r3-activity-{reviewer}",
            "activity_sha256": scale_wave5.STOP_SHA,
            "confirmed_activity_ids": [f"{code}-historic"],
            "review_ids": [
                label["review_id"]
                for row, label in zip(source, labels, strict=True)
                if row["code"] == code
            ],
            "boundary_review_ids": [],
            "rejected_review_ids": [],
            "independent_of_generation": True,
        }
        audits.append(audit)
        shards[reviewer - 1][code] = audit

    prior = pl.DataFrame(source, schema=scale_wave5.CORPUS_SCHEMA)
    wrong = historical_row("441222", 1, wrong=True)
    miss = judgment(wrong, "423910")
    history = scale_wave5.ReviewHistory(
        judged=pl.DataFrame([*labels, miss], schema=JUDGED_SCHEMA),
        activities=pl.DataFrame(audits),
        qualifications=[
            {
                "decision": "stop",
                "wave_rates": {
                    str(wave): {"passes": True, "exact": 100 + wave}
                    for wave in range(1, 6)
                },
                "first_round": {"attempted": 2500, "reviewed": 2440},
            }
        ],
        evidence=[
            (
                f"qualifications/{scale_wave5.STOP_NAME}/receipt.json",
                scale_wave5.STOP_SHA,
            )
        ],
        original_eligible={row["example_id"] for row in source},
        sequences={"fictional-parent": 9},
    )
    return prior, pl.DataFrame([*source, wrong]), history, witnesses, shards, miss


@pytest.mark.parametrize(
    "scenario", ["pass", "unauthorized_collision", "recurring_pair"]
)
def test_wave5_plan9_cli_and_integrated_scoped_selection(
    tmp_path, monkeypatch, scenario
):
    from contextlib import contextmanager
    from types import SimpleNamespace

    from test_scale_ledger import plan
    from test_scale_release import plan9_write_evidence

    from labor_market_embeddings.synthetic_naics import scale_resume, scale_wave5

    parent_root = tmp_path / scale_wave5.PARENT_NAME
    run = tmp_path / scale_wave5.RUN_NAME / "cohort"
    next_codes = [f"110{i:03}" for i in range(100)] if scenario == "pass" else []
    definitions = {
        "441222": 1074,
        "441227": 1075,
        "459410": 1186,
        "533110": 1544,
        "622210": 1822,
        "713950": 1922,
        "811490": 1987,
        "423910": 978,
        "532284": 1528,
        "449110": 1120,
        "449210": 1127,
        "459210": 1180,
        "523910": 1453,
        "523999": 1458,
        "541110": 1549,
        "621420": 1797,
        "623220": 1834,
        "622110": 1819,
        "722513": 1956,
        "713120": 1906,
        "713940": 1920,
    }
    definitions.update(
        {
            code: 20000 + index
            for index, code in enumerate(
                sorted(scale_wave5.HELD_CODES - definitions.keys())
            )
        }
    )
    definitions.update({code: 30000 + i for i, code in enumerate(next_codes)})
    refs = pl.DataFrame(
        [
            {
                "code": code,
                "kind": "definition",
                "text": f"Definition {code}",
                "locator": code if code in next_codes else scale_wave5._definition(row),
            }
            for code, row in definitions.items()
        ]
        + [
            {
                "code": code,
                "kind": "index",
                "text": f"Index {row}",
                "locator": scale_wave5._index(row),
            }
            for code, rows in {
                "459410": (14912, 14913),
                "533110": (16764, 16768, 16769, 16772),
            }.items()
            for row in rows
        ]
    )
    parent = SimpleNamespace(
        references=refs,
        config={
            **json.loads(scale_cli.SCALE_CONFIG.read_bytes()),
            "style_guidance": "Use fictional supporting work.",
            "format_quotas": rq.QUOTAS,
            "review_seed": 20221205,
        },
        manifest=pl.DataFrame(
            [
                {
                    "code": c,
                    "sector_code": c[:2],
                    "wave": (
                        6
                        if c in next_codes
                        else 5
                        if c in scale_wave5.HELD_CODES
                        else 7
                    ),
                }
                for c in sorted(definitions)
            ]
        ),
        opening=SimpleNamespace(fresh_reviews=set()),
    )
    prior, historical, audited_history, witnesses, shards, historical_miss = (
        _plan9_fixture_parent_rows()
    )
    parent.read_screen = lambda *args, **kwargs: (historical, scale_wave5.SCREEN_SHA)
    evidence_dir, approval, _, stale_approval = _plan9_fixture_authorization(
        tmp_path, monkeypatch, witnesses
    )

    @contextmanager
    def fictional_parent(root, approved):
        assert root == parent_root
        scale_wave5._witnesses(approved, prior, historical, audited_history, shards)
        yield parent, audited_history, historical, prior

    monkeypatch.setattr(scale_wave5, "_verified_parent", fictional_parent)
    prep = [
        "wave5-cohort",
        "--parent-run-dir",
        str(parent_root),
        "--run-dir",
        str(run),
        "--evidence-dir",
        str(evidence_dir),
    ]
    scale_cli.main(prep)
    ledger = scale_cli.open_ledger(run)
    design, slots, receipt, digest = ledger.read_requests(5, 1)
    request = [
        "requests",
        "--run-dir",
        str(run),
        "--wave",
        "5",
        "--round",
        "1",
        "--design",
        str(run / "requests" / scale_wave5.COHORT / "design.json"),
    ]
    assert ledger.requests(5, 1, "initial", design) == receipt
    scale_cli.main(request)
    assert scale_cli.open_ledger(run).read_requests(5, 1)[3] == digest
    assert (
        len({r["slot_id"] for r in slots})
        == len({r["example_id"] for r in slots})
        == 36
    )
    changed_design = deepcopy(design)
    changed_design["441227"]["contrasts"][0]["alternative_code"] = "441222"
    with pytest.raises(ValueError, match="fixed Plan 9"):
        ledger.requests(5, 1, "initial", changed_design)
    with pytest.raises(ValueError, match="fixed Plan 9"):
        ledger.requests(6, 1, "initial", design)
    receipt_path = run / "requests" / scale_wave5.COHORT / "receipt.json"
    raw = receipt_path.read_bytes()
    receipt_path.write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        scale_cli.main(request)
    receipt_path.write_bytes(raw)
    with monkeypatch.context() as unauthorized:
        unauthorized.setattr(scale_wave5, "_authorization", lambda _: [])
        with pytest.raises(ValueError, match="incumbent witness"):
            ledger.requests(5, 1, "initial", design)

    if scenario == "pass":
        approval_path = evidence_dir / "owner-approval.json"
        approval_path.write_bytes(stale_approval)
        with pytest.raises(ValueError, match="stale Plan 9 authorization"):
            scale_cli.main(request)
        approval_path.write_bytes(approval)

    authorized = {(r["code"], r["slot"]) for r in slots}
    affected_witness = prior.filter(
        (pl.col("code") == "111130") & (pl.col("slot") == 1)
    ).row(0, named=True)

    with scale_wave5.verified_cohort(run) as current:
        for batch in receipt["batches"]:
            frame, _, _ = current.read_batch(batch)
            responses = [
                {
                    "example_id": r["example_id"],
                    "response_status": "generated",
                    "description": f"Fiction shop {r['code']} presents original fixture {r['slot']}",
                }
                for r in frame.to_dicts()
            ]
            if scenario == "unauthorized_collision" and batch.endswith(".441222"):
                first = next(
                    r["example_id"] for r in frame.to_dicts() if r["slot"] == 1
                )
                next(r for r in responses if r["example_id"] == first)[
                    "description"
                ] = affected_witness["description"]
            current.ingest(
                batch,
                pl.DataFrame(responses).write_ndjson().encode(),
                "fiction",
                {"worker_id": "fiction-generator"},
            )
        current.screen(5, 1, "initial")
        args = (current, 5, 1, "initial")
        export_review(*args)
        judgments = []
        for phase in ("primary", "secondary"):
            packet = run / f"review-{phase}" / scale_wave5.COHORT / "packet.jsonl"
            for row in map(json.loads, packet.read_text().splitlines()):
                code = row["description"].split()[2]
                if (
                    scenario == "recurring_pair"
                    and code == "441222"
                    and row["description"].endswith("fixture 1")
                ):
                    code = "423910"
                judgments.append(
                    {
                        "review_id": row["review_id"],
                        "review_pass": phase,
                        "reviewer_id": phase,
                        "assigned_code": code,
                        "rationale": "Fixture",
                        "reference_locator": scale_wave5._definition(definitions[code]),
                        "description_sha256": _hash(row["description"].encode()),
                    }
                )
        qualify(*args, judgments=write_lines(tmp_path / "answers.jsonl", judgments))
        qualify(*args, resolutions=write_lines(tmp_path / "no-disagreements.jsonl", []))
        packet = scale_wave5.activity_packet(current)
        assert len(packet["rows"]) == (36 if scenario == "pass" else 35)
        assert sum(r["independent_exact"] for r in packet["rows"]) >= 10
        submission = {
            "packet_sha256": _hash(_json(packet)),
            "auditor_id": "activity-reviewer",
            "decisions": [
                {
                    **{
                        k: r[k]
                        for k in (
                            "example_id",
                            "review_id",
                            "description_sha256",
                            "activity_id",
                        )
                    },
                    "confirmed": r["slot"] != 18,
                    "boundary_confirmed": r["slot"] == 23,
                    "rationale": "Fixture decision",
                    "boundary_rationale": "Fixture boundary" if r["slot"] == 23 else "",
                }
                for r in packet["rows"]
            ],
        }
        with pytest.raises(ValueError, match="independent"):
            scale_wave5.publish_activity(
                current, {**submission, "auditor_id": " PRIMARY "}
            )
        with pytest.raises(ValueError, match="Every exact"):
            scale_wave5.publish_activity(
                current, {**submission, "decisions": submission["decisions"][:-1]}
            )
        scale_wave5.publish_activity(current, submission)
        corpus, report, history = scale_wave5.build_selection(current)
        assert corpus.height == prior.height + 8
        assert report["counts"] == {
            "attempted": 36,
            "generated": 36,
            "eligible": 35 if scenario == "unauthorized_collision" else 36,
            "reviewed": 35 if scenario == "unauthorized_collision" else 36,
            "exact": 36 if scenario == "pass" else 35,
            "admitted": 33 if scenario == "pass" else 32,
        }
        assert report["selection_pass"] == (scenario != "unauthorized_collision")
        assert report["confusion_pass"] == (scenario != "recurring_pair")
        assert report["precomparison_pass"] == (scenario == "pass")
        assert report["activity_pass"]
        assert report["mechanical_pass"] and report["exact_pass"]
        before = {(r["code"], r["slot"]): r for r in prior.to_dicts()}
        after = {(r["code"], r["slot"]): r for r in corpus.to_dicts()}
        changed = {key for key in after if after[key] != before.get(key)}
        assert set(before) <= set(after)
        assert changed == (
            authorized
            - {("441222", 18), ("441227", 18), ("459410", 18)}
            - (set() if scenario == "pass" else {("441222", 1)})
        )
        surviving = set(corpus["example_id"])
        assert len(witnesses) == 50
        assert surviving >= {r["example_id"] for r in witnesses}
        assert (
            report["historical_wave_rates"]
            == audited_history.qualifications[-1]["wave_rates"]
        )
        assert report["historical_qualification_sha256"] == dict(
            audited_history.evidence
        )
        if scenario == "unauthorized_collision":
            full = current.read_full_screen()
            collision = full.filter(
                pl.col("example_id") == affected_witness["example_id"]
            ).row(0, named=True)
            assert not collision["mechanically_eligible"]
            assert "cross_code_collision" in collision["rejection_reasons"]
            assert after["111130", 1] == affected_witness
        if scenario == "recurring_pair":
            pair = report["recurring_pairs"][0]
            assert pair["codes"] == ["423910", "441222"]
            assert pair["status"] == "open"
            assert pair["distinct_descriptions"] == 2
            assert pair["resolution_review_ids"] == {"441222": []}
            recent = history.judged.filter(
                (pl.col("outcome") == "different_code") & (pl.col("sequence") == 10)
            )
            assert set(pair["wrong_review_ids"]) == {
                historical_miss["review_id"],
                recent["review_id"].item(),
            }
        else:
            assert report["recurring_pairs"] == []
        assert len(report["activity_coverage"]) == 28
        assert {
            c
            for c in scale_wave5.BOUNDARY
            if report["activity_coverage"][c]["boundary"]
        } == set(scale_wave5.BOUNDARY)
        assert (
            history.judged.height
            == audited_history.judged.height + report["counts"]["reviewed"]
        )
        assert history.judged.head(audited_history.judged.height).equals(
            audited_history.judged
        )
        assert history.activities.equals(audited_history.activities)
        assert history.qualifications == audited_history.qualifications
        assert history.original_eligible == audited_history.original_eligible

    activity_file = run / scale_wave5.ACTIVITY / "decisions.json"
    if scenario == "pass":
        wave6_design = {
            code: plan(code, next_codes[(i + 1) % len(next_codes)])
            for i, code in enumerate(next_codes)
        }
        operator = plan9_write_evidence(
            run.parent, current, corpus, report, history, wave6_design, monkeypatch
        )
        dispatch_root = run.parent / "dispatch"
        scale_resume.prepare_wave5_dispatch(dispatch_root)
        opened = scale_cli.open_ledger(dispatch_root)
        export = [
            "requests",
            "--run-dir",
            str(dispatch_root),
            "--wave",
            "6",
            "--round",
            "1",
            "--design",
            str(operator / "wave6-design.json"),
        ]
        witness = next(r for r in witnesses if r["code"] == "533110")
        incumbent_audit = next(shard["533110"] for shard in shards if "533110" in shard)
        audit_ids = incumbent_audit["review_ids"].copy()
        fresh_activity = activity_file.read_bytes()
        parent_rates = audited_history.qualifications[-1]["wave_rates"]
        initial_request = dispatch_root / scale_resume.WAVE6_REQUEST

        def refuse_changed_custody(operation):
            approval_path.write_bytes(stale_approval)
            with pytest.raises(ValueError, match="stale Plan 9 authorization"):
                operation()
            approval_path.write_bytes(approval)
            incumbent_audit["review_ids"].remove(witness["review_id"])
            with pytest.raises(ValueError, match="witness"):
                operation()
            incumbent_audit["review_ids"] = audit_ids.copy()
            decisions = json.loads(fresh_activity)
            boundary = report["activity_coverage"]["533110"]["boundary"]
            decisions["decisions"] = [
                row for row in decisions["decisions"] if row["example_id"] != boundary
            ]
            activity_file.write_bytes(_json(decisions))
            with pytest.raises(ValueError, match="Digest mismatch"):
                operation()
            activity_file.write_bytes(fresh_activity)
            parent_rates["1"]["exact"] += 1
            with pytest.raises(ValueError, match="independently replayed assembly"):
                operation()
            parent_rates["1"]["exact"] -= 1

        refuse_changed_custody(lambda: scale_cli.main(export))
        assert not initial_request.exists()
        scale_cli.main(export)
        assert opened.read_requests(6, 1)[2]["attempted"] == 2500
        refuse_changed_custody(lambda: scale_cli.main(export))
        refuse_changed_custody(lambda: opened.read_requests(6, 1))

    activity_file.write_bytes(activity_file.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        scale_cli.main(request)


def test_wave5_plan9_each_required_activity_and_boundary_needs_selected_witnesses():
    from labor_market_embeddings.synthetic_naics import scale_wave5

    incumbent = [
        {"code": code, "slot": slot, "example_id": f"incumbent-{code}-{slot}"}
        for code, slots in scale_wave5.INCUMBENT_SLOTS.items()
        for slot in slots
    ]
    admitted = {
        (row["code"], row["slot"]): {
            **row,
            "example_id": f"fresh-{row['code']}-{row['slot']}",
        }
        for row in scale_wave5.approved_slots()
    }
    decisions = {
        row["example_id"]: {"boundary_confirmed": row["slot"] == 23}
        for row in admitted.values()
    }
    corpus = pl.DataFrame(
        {
            "example_id": [
                row["example_id"] for row in incumbent + list(admitted.values())
            ]
        }
    )
    coverage = scale_wave5._activity_coverage(corpus, incumbent, admitted, decisions)
    assert len(coverage) == 28
    assert all(item["passes"] for item in coverage.values())
    assert (
        sum(
            item["boundary"] is not None
            for c, item in coverage.items()
            if c in scale_wave5.TARGETS
        )
        == 5
    )

    for code in scale_wave5.BOUNDARY:
        close = admitted[code, 23]["example_id"]
        decisions[close]["boundary_confirmed"] = False
        assert not scale_wave5._activity_coverage(
            corpus, incumbent, admitted, decisions
        )[code]["passes"]
        decisions[close]["boundary_confirmed"] = True

    reduced = corpus.filter(pl.col("example_id") != "incumbent-533110-6")
    assert not scale_wave5._activity_coverage(reduced, incumbent, admitted, decisions)[
        "533110"
    ]["passes"]


def test_wave5_plan9_verifies_disjoint_terminal_activity_shards(monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave5

    codes = ("111130", "111320")
    monkeypatch.setattr(scale_wave5, "INCUMBENT_SLOTS", dict.fromkeys(codes, (1,)))
    source, labels, merged, witnesses = [], [], [], []
    for i, code in enumerate(codes, 1):
        eid, rid = f"candidate-{code}", f"review-{code}"
        label_sha = "1" * 64
        row = {
            "example_id": eid,
            "code": code,
            "slot": 1,
            "description": f"Fictional farm {i}",
            "activity_id": "cultivation",
            "active": True,
            "mechanically_eligible": True,
        }
        text_sha = _hash(row["description"].encode())
        source.append(row)
        labels.append(
            {
                "example_id": eid,
                "review_id": rid,
                "description_sha256": text_sha,
                "assigned_code": code,
                "outcome": "exact",
                "judgment_sha256": label_sha,
            }
        )
        merged.append(
            {
                "code": code,
                "review_ids": [rid],
                "rejected_review_ids": [],
                "auditor_id": f"wave5-r3-activity-{i}",
                "independent_of_generation": True,
                "confirmed_activity_ids": ["cultivation"],
                "activity_sha256": scale_wave5.STOP_SHA,
            }
        )
        witnesses.append(
            {
                "code": code,
                "slot": 1,
                "example_id": eid,
                "review_id": rid,
                "description_sha256": text_sha,
                "label_receipt_sha256": label_sha,
                "activity_receipt_sha256": scale_wave5.STOP_SHA,
            }
        )
    selected = pl.DataFrame(source).with_columns(
        pl.lit("1" * 64).alias("judgment_sha256"),
        pl.lit(scale_wave5.STOP_SHA).alias("activity_sha256"),
    )
    history = scale_wave5.ReviewHistory(
        judged=pl.DataFrame(labels), activities=pl.DataFrame(merged)
    )
    teams = [{code: merged[i]} for i, code in enumerate(codes)]
    scale_wave5._witnesses(witnesses, selected, pl.DataFrame(source), history, teams)
    with pytest.raises(ValueError, match="coverage"):
        scale_wave5._witnesses(
            witnesses, selected, pl.DataFrame(source), history, [teams[0], {}]
        )
    with pytest.raises(ValueError, match="coverage"):
        scale_wave5._witnesses(
            witnesses,
            selected,
            pl.DataFrame(source),
            history,
            [teams[0], teams[0] | teams[1]],
        )
    mismatched = {codes[1]: {**merged[1], "auditor_id": "different-actor"}}
    with pytest.raises(ValueError, match="role"):
        scale_wave5._witnesses(
            witnesses, selected, pl.DataFrame(source), history, [teams[0], mismatched]
        )
    with pytest.raises(ValueError, match="Lost or changed"):
        scale_wave5._witnesses(
            witnesses, selected.slice(1), pl.DataFrame(source), history, teams
        )


def _plan9_fixture_authorization(tmp_path, monkeypatch, witnesses):
    from labor_market_embeddings.synthetic_naics import scale_wave5

    evidence_dir = tmp_path / ".sdd" / "plan9"
    evidence_dir.mkdir(parents=True)
    plan = tmp_path / scale_wave5.PLAN_FILE
    plan.parent.mkdir(parents=True)
    plan.write_text("Approved fictional Plan 9 revision")
    plan_sha = _hash(plan.read_bytes())
    preflight = b"Independent Plan 9 fixture review"
    preflight_sha = _hash(preflight)
    attestation = _json(
        {
            "approved": True,
            "corpus_sha256": scale_wave5.CORPUS_SHA,
            "plan_sha256": plan_sha,
            "preflight_sha256": preflight_sha,
            "prior_preflight_sha256": scale_wave5.PRIOR_PREFLIGHT_SHA,
            "references_sha256": scale_wave5.REFERENCES_SHA,
            "reviewer": scale_wave5.PREFLIGHT_REVIEWER,
            "schema": 1,
            "stop_sha256": scale_wave5.STOP_SHA,
            "witnesses": witnesses,
        }
    )
    approval = {
        "approved": True,
        "date": "2026-12-06",
        "plan_sha256": plan_sha,
        "preflight_sha256": preflight_sha,
        "production_witnesses_sha256": _hash(attestation),
        "schema": 1,
    }
    authorized = {
        "owner-approval.json": _json(approval),
        "production-witnesses.json": attestation,
        "production-review.md": b"Independent production affirmation",
        "preflight-review.md": preflight,
    }
    pins = {name: _hash(payload) for name, payload in authorized.items()}
    for name, payload in authorized.items():
        (evidence_dir / name).write_bytes(payload)
    monkeypatch.setattr(scale_wave5, "PLAN_SHA", plan_sha)
    monkeypatch.setattr(scale_wave5, "PREFLIGHT_PINS", pins)
    assert scale_wave5._authorization(evidence_dir) == witnesses

    stale = _json(
        {
            **approval,
            "plan_sha256": "6e3462589c8da6a309169da36ce17edc71b23c0a09df671c96cc726891623973",
            "preflight_sha256": scale_wave5.PRIOR_PREFLIGHT_SHA,
        }
    )
    return evidence_dir, authorized["owner-approval.json"], pins, stale


def test_wave5_plan9_rejects_substituted_signed_plan8_approval(tmp_path, monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave5

    _, _, _, witnesses, _, _ = _plan9_fixture_parent_rows()
    evidence_dir, _, pins, stale = _plan9_fixture_authorization(
        tmp_path, monkeypatch, witnesses
    )
    (evidence_dir / "owner-approval.json").write_bytes(stale)
    parent = tmp_path / scale_wave5.PARENT_NAME
    run = tmp_path / scale_wave5.RUN_NAME / "cohort"
    with pytest.raises(ValueError, match="stale Plan 9 authorization"):
        scale_wave5.prepare_cohort(parent, run, evidence_dir)
    assert not run.exists()

    # Even a receipt digest matching this file cannot authorize a different plan.
    pins["owner-approval.json"] = _hash(stale)
    with pytest.raises(ValueError, match="stale Plan 9 authorization"):
        scale_wave5.prepare_cohort(parent, run, evidence_dir)
    assert not run.exists()
