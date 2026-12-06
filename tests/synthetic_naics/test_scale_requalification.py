"""Offline continuation contracts using a complete, fictional stopped parent."""

import json
import shutil
from copy import deepcopy
from hashlib import sha256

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


def build_stopped_parent(root, *, unresolved=TARGETS):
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
                "wave": 1 if c in TARGETS else 2,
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
        for code in TARGETS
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
    findings = (project / "specs/synthetic-naics-2022-scale-findings.md").read_text()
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
