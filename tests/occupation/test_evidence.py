import hashlib
import json
import subprocess
from pathlib import Path

import pytest


def inventory(root, config):
    from labor_market_embeddings.occupation.evidence import inventory_evidence

    return inventory_evidence(root, config)


def production():
    return json.loads(Path("config/occupation_stage9.json").read_text())["evidence"]


def rows_for(rows, source):
    return {row["role"]: row for row in rows if row["source_id"] == source}


def save_decision(tmp_path, name, document):
    path = Path("specs/receipts") / name
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(document).encode()
    (tmp_path / path).write_bytes(data)

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(tmp_path), *args], text=True
        ).strip()

    git("init", "-q")
    git("add", str(path))
    git(
        "-c",
        "user.email=a@example.org",
        "-c",
        "user.name=A",
        "commit",
        "-qm",
        "decision",
    )
    return {
        "path": str(path),
        "commit": git("rev-parse", "HEAD"),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def published_fixture(tmp_path):
    config = production()
    raw = json.dumps({"table.parquet": {"sha256": "a" * 64}}).encode()
    (tmp_path / "outputs.json").write_bytes(raw)
    proof = save_decision(tmp_path, "public.md", {"document": "public decision"})
    config["authorities"] = {k: proof.copy() for k in config["authorities"]}
    for source in config["sources"].values():
        if source["manifest"]:
            source.update(
                manifest={
                    "path": "outputs.json",
                    "sha256": hashlib.sha256(raw).hexdigest(),
                },
                members={"table.parquet": "a" * 64},
            )
    return config


def test_consumer_roles_are_scoped(tmp_path):
    config = published_fixture(tmp_path)
    rows = inventory(tmp_path, config)
    assert rows_for(rows, "oflc_titles")["training"]["effective_start"] == "2024-10-01"
    assert (
        rows_for(rows, "onet_related")["reference"]["taxonomy_edition"]
        == "O*NET-SOC 2019"
    )
    assert len(
        {
            tuple(
                r[k] for k in ("consumer", "source_id", "release", "partition", "role")
            )
            for r in rows
        }
    ) == len(rows)
    shared_onet_judge = rows_for(rows, "onet_related")["sealed_judge"]
    shared_onet_reference = rows_for(rows, "onet_related")["reference"]
    cps_flows = rows_for(rows, "cps_flows")["descriptive"]
    cps_person_prediction = rows_for(rows, "cps_linked_pairs")["training"]
    retrieval_job_judge = rows_for(rows, "job_duties")["sealed_judge"]
    assert shared_onet_judge["disposition"] == "blocked"
    assert shared_onet_reference["disposition"] == "reference_only"
    assert cps_flows["disposition"] == "descriptive_only"
    assert (
        cps_person_prediction["disposition"]
        == retrieval_job_judge["disposition"]
        == "unresolved"
    )
    assert rows_for(rows, "oflc_titles")["sealed_judge"]["disposition"] == "blocked"
    assert rows_for(rows, "acs_staffing")["sealed_judge"]["disposition"] == "unresolved"
    assert all(r["sealed_read_gate"] == "closed" for r in rows)


def test_transitive_oews_exclusion(tmp_path):
    config = published_fixture(tmp_path)
    for source, parent in [("renamed", "oews_naics3"), ("features", "renamed")]:
        config["sources"][source] = {
            **config["sources"]["job_duties"],
            "upstream_ids": [parent],
        }
    rows = inventory(tmp_path, config)
    renamed_oews_dev = rows_for(rows, "features")["development"]
    renamed_oews_calibration = rows_for(rows, "features")["calibration"]
    oews_four_digit = rows_for(rows, "oews_naics4")["diagnostic"]
    oews_sealed = rows_for(rows, "oews_naics3")["sealed_judge"]
    assert (
        renamed_oews_dev["disposition"]
        == renamed_oews_calibration["disposition"]
        == "blocked"
    )
    assert oews_four_digit["disposition"] == "diagnostic_only"
    assert oews_sealed["disposition"] == "blocked" and oews_sealed["blockers"]
    assert oews_sealed["independent_development_status"] == "unresolved"
    assert "oews_naics3" in renamed_oews_dev["lineage_ids"]
    config["sources"]["renamed"]["upstream_ids"] = ["features"]
    with pytest.raises(ValueError, match="cycle"):
        inventory(tmp_path, config)


@pytest.mark.parametrize(
    "missing",
    [
        None,
        "reference",
        "overlap",
        "independent_development",
        "signed_by",
        "scope",
        "manifest",
        "lineage",
        "exposed",
        "split",
        "exposure",
        "candidate",
        "support_rules",
        "practical_margins",
        "uncertainty_method",
        "member",
        "receipt_hash",
        "shared_development",
        "alias_development",
        "dev_partition",
        "dev_release",
        "dev_pin",
        "shared_survey",
        "dev_ancestry",
        "primary",
        "missing_primary_lineage",
        "nonlist_primary_lineage",
        "undeclared_parent",
        "unknown_dev",
        "incomplete_dev",
        "wrong_dev_release",
        "unknown_survey",
        "wrong_dev_partition",
        "pending_partition",
        "judge_sha256",
        "consumer_commit",
        "assignment",
        "inherited_exposure",
    ],
)
def test_signed_freeze_and_exposure_are_separate_from_manifest(tmp_path, missing):
    config = production()
    s = config["sources"]["oews_naics3"]
    config["sources"] = {"oews_naics3": s}
    s.update(
        authorities=[],
        upstream_partitions=[],
        upstream_ids=[],
        lineage_complete=True,
        roles=["sealed_judge"],
    )
    s["partitions"] = {"sealed_judge": "blind"}
    pin = "a" * 64
    raw = json.dumps({"table.parquet": {"sha256": pin}}).encode()
    (tmp_path / "outputs.json").write_bytes(raw)
    s.update(
        manifest={"path": "outputs.json", "sha256": hashlib.sha256(raw).hexdigest()},
        members={"table.parquet": pin},
    )
    receipt = dict(
        consumer=s["consumer"],
        source_id="oews_naics3",
        release=s["release"],
        partition="blind",
        role="sealed_judge",
        assignment="approved",
        consumer_commit="1" * 40,
        judge_sha256=pin,
        independent_development={
            "source_id": "independent",
            "release": "v2",
            "partition": "dev",
            "lineage_ids": ["survey"],
            "assignment": "approved",
        },
        signed_by="owner",
        exposure="unexposed",
        overlap={"checked": True, "cases": []},
        split=pin,
        freeze={
            k: pin
            for k in [
                "candidate",
                "reference",
                "support_rules",
                "practical_margins",
                "uncertainty_method",
            ]
        },
    )

    dev = receipt["independent_development"]
    if missing == "alias_development":
        config["sources"]["alias"] = dict(
            **{**s, "upstream_ids": ["oews_naics3"], "roles": []}
        )
        dev["source_id"] = "alias"
    if missing == "dev_partition":
        dev["partition"] = "pending:development"
    if missing == "dev_release":
        dev["release"] = "unassigned"
    if missing == "dev_ancestry":
        dev["lineage_ids"] = ["unrecorded"]
    if missing in {"primary", "undeclared_parent"}:
        dev["lineage_ids"] = []
    elif missing == "missing_primary_lineage":
        del dev["lineage_ids"]
    elif missing == "nonlist_primary_lineage":
        dev["lineage_ids"] = ""
    dev["consumer"] = s["consumer"]
    dev["role"] = "development"
    dev.update(
        exposure="unexposed",
        overlap={"checked": True, "cases": []},
        consumer_commit="1" * 40,
        split=pin,
    )
    dev["receipt"] = save_decision(tmp_path, "development.json", dev)
    survey_receipt = dict(
        source_id="survey",
        consumer=s["consumer"],
        release="s1",
        partition="survey-part",
        role="development",
        assignment="approved",
        exposure="unexposed",
        overlap={"checked": True, "cases": []},
        consumer_commit="1" * 40,
        split=pin,
    )
    survey_pin = save_decision(tmp_path, "survey.json", survey_receipt)
    config["sources"]["survey"] = {
        **s,
        "policy": "unassigned",
        "release": "s1",
        "roles": ["development"],
        "partitions": {"development": "survey-part"},
        "admissions": {"development": survey_pin},
    }
    config["sources"]["independent"] = {
        **s,
        "policy": "unassigned",
        "release": "v2",
        "roles": ["development"],
        "partitions": {"development": "dev"},
        "upstream_ids": ["survey"],
        "upstream_partitions": [
            {"source_id": "survey", "release": "s1", "partition": "survey-part"}
        ],
        "admissions": {"development": dev["receipt"]},
    }
    if missing in {"primary", "missing_primary_lineage", "nonlist_primary_lineage"}:
        config["sources"]["independent"].update(upstream_ids=[], upstream_partitions=[])
    if missing == "shared_survey":
        s["upstream_ids"] = ["survey"]
        s["upstream_partitions"] = config["sources"]["independent"][
            "upstream_partitions"
        ]
    if missing == "unknown_dev":
        del config["sources"]["independent"]
    if missing == "unknown_survey":
        del config["sources"]["survey"]
    if missing == "incomplete_dev":
        config["sources"]["survey"]["lineage_complete"] = False
    if missing == "wrong_dev_release":
        config["sources"]["independent"]["release"] = "older"
    if missing == "wrong_dev_partition":
        config["sources"]["independent"]["partitions"] = {"development": "other"}
    if missing == "dev_pin":
        del dev["receipt"]
    if missing in {
        "reference",
        "candidate",
        "support_rules",
        "practical_margins",
        "uncertainty_method",
    }:
        del receipt["freeze"][missing]
    elif missing == "scope":
        receipt["consumer"] = "retrieval"
    elif missing == "manifest":
        s["manifest"]["sha256"] = "0" * 64
    elif missing == "lineage":
        s["upstream_ids"] = ["absent"]
    elif missing == "exposed":
        receipt["overlap"]["cases"] = ["employer:A"]
    elif missing == "member":
        s["members"]["table.parquet"] = "0" * 64
    elif missing == "shared_development":
        receipt["independent_development"]["lineage_ids"] = ["oews_naics3"]
    elif missing == "inherited_exposure":
        s["exposure_status"] = "exposed"
    elif missing == "pending_partition":
        s["partitions"]["sealed_judge"] = receipt["partition"] = "pending:sealed_judge"
    elif missing and missing not in {
        "receipt_hash",
        "shared_survey",
        "dev_ancestry",
        "primary",
        "missing_primary_lineage",
        "nonlist_primary_lineage",
        "undeclared_parent",
        "unknown_dev",
        "incomplete_dev",
        "wrong_dev_release",
        "unknown_survey",
        "wrong_dev_partition",
        "alias_development",
        "dev_partition",
        "dev_release",
        "dev_pin",
    }:
        del receipt[missing]
    s["admissions"] = {
        "sealed_judge": save_decision(tmp_path, "admission.json", receipt)
    }
    if missing == "receipt_hash":
        s["admissions"]["sealed_judge"]["sha256"] = "1" * 64
    row = inventory(tmp_path, config)[0]
    assert (row["disposition"] == "eligible") == (missing in {None, "primary"})
    if missing == "lineage":
        assert "incomplete_lineage" in row["blockers"]
    if missing == "scope" or missing == "pending_partition":
        assert row["admission_status"] == "scope_mismatch"
    if missing == "dev_partition" or missing == "dev_release":
        assert row["independent_development_status"] == "unresolved"
    if missing == "member":
        assert row["manifest_status"] == "member_mismatch"
    if missing == "exposed":
        assert "employer:A" in row["known_overlap"]
    if missing is None:
        assert row["sealed_read_gate"] == "closed" and row["opening_log_required"]
        assert (
            row["exposure_status"] == "unexposed"
            and row["scoring_freeze_status"] == "signed"
        )


@pytest.mark.parametrize("path", ["table.parquet", "../outputs.json", "symlink"])
def test_rejects_non_manifest_reads(tmp_path, path):
    config = production()
    if path == "symlink":
        (tmp_path / "outputs.json").symlink_to(tmp_path / "protected.parquet")
        path = "outputs.json"
    config["sources"]["soc_catalog"]["manifest"]["path"] = path
    with pytest.raises(ValueError, match="manifest|outputs.json"):
        inventory(tmp_path, config)


def test_public_catalog_and_independent_development_scopes(tmp_path):
    rows = inventory(tmp_path, published_fixture(tmp_path))
    public = {
        r["consumer"]
        for r in rows
        if r["source_id"] == "soc_catalog" and r["disposition"] == "reference_only"
    }
    assert public == {"retrieval", "relatedness", "worker_prediction"}
    [development] = [r for r in rows if r.get("comparison_source_id") == "oews_naics3"]
    assert (
        development["consumer"] == "relatedness"
        and development["role"] == "development"
    )
    assert (
        development["disposition"] == "unresolved"
        and development["partition"] == "pending:development"
    )


@pytest.mark.parametrize(
    "fault",
    [
        "missing_manifest",
        "bad_manifest",
        "missing_authority",
        "bad_authority",
        "absent_pin",
        "absent_source_authority",
    ],
)
def test_published_roles_require_verified_evidence(tmp_path, fault):
    config = published_fixture(tmp_path)
    if fault == "missing_manifest":
        (tmp_path / "outputs.json").unlink()
    elif fault == "bad_manifest":
        (tmp_path / "outputs.json").write_text("{}")
    elif fault == "absent_pin":
        config["authorities"].clear()
    elif fault == "absent_source_authority":
        for source in config["sources"].values():
            source["authorities"] = []
    elif fault == "missing_authority":
        for a in config["authorities"].values():
            a["commit"] = "1" * 40
    else:
        for a in config["authorities"].values():
            a["sha256"] = "0" * 64
    rows = inventory(tmp_path, config)
    for source, role in [
        ("soc_catalog", "reference"),
        ("oews_naics4", "diagnostic"),
        ("cps_flows", "descriptive"),
    ]:
        row = rows_for(rows, source)[role]
        assert row["disposition"] == "unresolved" and row["blockers"]


@pytest.mark.parametrize(
    "fault",
    [None, "denied", "exposed", "overlap", "unknown", "release", "partition", "unchecked"],
)
def test_scoped_ancestor_and_consumer_admissions(tmp_path, fault):
    config = published_fixture(tmp_path)
    base = config["sources"]["soc_catalog"]
    sources = config["sources"] = {}
    for name in ["parent", "child"]:
        s = sources[name] = {
            **base,
            "policy": "unassigned",
            "lineage_complete": True,
            "upstream_ids": [],
            "upstream_partitions": [],
            "release": "v1",
            "roles": ["development"],
            "consumers": ["relatedness", "retrieval"],
            "partitions": {},
            "admissions": {},
        }
        for consumer in s["consumers"]:
            partition = consumer + "-dev"
            decision = dict(
                consumer=consumer,
                source_id=name,
                release="v1",
                partition=partition,
                role="development",
                assignment="approved",
                consumer_commit="1" * 40,
                exposure="unexposed",
                overlap={"checked": True, "cases": []},
                split="a" * 64,
            )
            if name == "parent" and consumer == "retrieval":
                if fault == "denied":
                    decision["assignment"] = "denied"
                if fault == "exposed":
                    decision["exposure"] = "exposed"
                if fault == "overlap":
                    decision["overlap"]["cases"] = ["template:x"]
                if fault == "unchecked":
                    del decision["overlap"]
            s["partitions"][consumer] = {"development": partition}
            s["admissions"][consumer] = {
                "development": save_decision(
                    tmp_path, name + consumer + ".json", decision
                )
            }
    child = sources["child"]
    child["upstream_ids"] = ["parent"]
    child["upstream_partitions"] = [
        dict(
            source_id="parent",
            consumer=c,
            release="v0" if c == "retrieval" and fault == "release" else "v1",
            partition="wrong"
            if c == "retrieval" and fault == "partition"
            else c + "-dev",
        )
        for c in child["consumers"]
    ]
    if fault == "unknown":
        del sources["parent"]["admissions"]["retrieval"]
    rows = {
        r["consumer"]: r
        for r in inventory(tmp_path, config)
        if r["source_id"] == "child"
    }
    assert rows["relatedness"]["disposition"] == "eligible"
    child = rows["retrieval"]
    assert (child["disposition"] == "eligible") == (fault is None)
    if fault == "overlap":
        assert "template:x" in child["known_overlap"]
    if fault == "exposed":
        assert child["exposure_status"] == "exposed"


def test_related_occupations_named_release(tmp_path):
    row = rows_for(inventory(tmp_path, production()), "onet_related")["reference"]
    assert (row["release"], row["release_date"]) == ("26.3", "2022-05")
    assert row["locator"].endswith("/26.3/text/related_occupations.html")
    assert row["disposition"] == "reference_only"
    assert row.get("archive_sha256") is None
    assert (
        row["study_payload_sha256"] is None
        and row["study_payload_assignment"] == "unassigned"
    )
    assert "shared_source:onet_program" in row["known_overlap"]
    assert (
        row["reference_member"]["sha256"]
        == "5c64770f6c23b2f7fd6c779f042e2633a1bfabab741a8d7d974f346aafbceb43"
    )
