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


def test_consumer_roles_are_scoped(tmp_path):
    config = production()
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
    config = production()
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
        authorities=[], upstream_ids=[], lineage_complete=True, roles=["sealed_judge"]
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

    def save_decision(name, document):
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
    dev["consumer"] = s["consumer"]
    dev["role"] = "development"
    dev["receipt"] = save_decision("development.json", dev)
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
        "alias_development",
        "dev_partition",
        "dev_release",
        "dev_pin",
    }:
        del receipt[missing]
    s["admissions"] = {"sealed_judge": save_decision("admission.json", receipt)}
    if missing == "receipt_hash":
        s["admissions"]["sealed_judge"]["sha256"] = "1" * 64
    row = inventory(tmp_path, config)[0]
    assert (row["disposition"] == "eligible") == (missing is None)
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
    rows = inventory(tmp_path, production())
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
