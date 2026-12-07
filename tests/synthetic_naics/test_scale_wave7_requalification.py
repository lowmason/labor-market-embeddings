import json

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import (
    scale_wave7_requalification as cohort,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json


@pytest.fixture
def signed(tmp_path, monkeypatch):
    rows = {}
    records = []
    references = {}
    for code in sorted(cohort.CODES):
        close = code == "562219"
        citations = sorted(cohort.CLOSE_LOCATORS) if close else [code + "-definition"]
        references[code] = set(citations)
        rows[code] = {1: "witness-" + code}
        records.append(
            {
                "code": code,
                "reviewer_id": "independent",
                "disposition": "close_code" if close else "second_activity",
                "incumbent_activity": "Prior work",
                "witness_ids": ["witness-" + code],
                "activity": "Distinct work",
                "source_locators": citations,
                "distinguishing_fact": "Observed work",
                "adjacent_exclusion": None,
                "slot": 23 if close else 2,
                "format": "close_code" if close else "short_phrase",
                "alternative_code": "325315" if close else None,
                "latest_distinct_miss": 27 if close else None,
            }
        )
    parent = tmp_path / cohort.execution.RUN_NAME
    state = cohort.Source(
        {"terminal": "abc"},
        rows,
        references,
        set(),
        {c: set(v.values()) for c, v in rows.items()},
    )
    monkeypatch.setattr(cohort, "verify_source", lambda path: state)
    return (
        parent,
        tmp_path / cohort.RUN_NAME,
        tmp_path / "design.json",
        {"designer_id": "designer", "generator_id": "worker", "records": records},
    )


def publish(signed, *, trusted=True):
    parent, run, path, design = signed
    path.write_bytes(_json(design))
    digest = _hash(path.read_bytes())
    if trusted:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(cohort, "DESIGN_SHA256", digest)
            patch.setattr(cohort, "_verify_audit", lambda *args: None)
            return cohort.freeze_requests(parent, run, path, digest)
    return cohort.freeze_requests(parent, run, path, digest)


def test_export_reopens_exact_requests(signed):
    data = publish(signed)
    assert len(data.splitlines()) == 25
    assert data == publish(signed)
    record = json.loads(data.splitlines()[-1])
    assert record["alternative_code"] == "325315"
    assert record["latest_distinct_miss"] == 27


@pytest.mark.parametrize(
    "field,value",
    [
        ("code", "999999"),
        ("slot", 26),
        ("format", "owner_style"),
        ("disposition", "hold"),
        ("reviewer_id", "worker"),
        ("source_locators", ["unfrozen"]),
        ("witness_ids", ["unseen"]),
    ],
)
def test_refuses_unsigned_or_out_of_scope_design(signed, field, value):
    signed[-1]["records"][0][field] = value
    with pytest.raises(ValueError):
        publish(signed)
    assert not signed[1].exists()


def test_rejects_modified_export(signed):
    publish(signed)
    (signed[1] / "requests" / "requests.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError):
        publish(signed)


def test_refuses_substituted_parent(tmp_path):
    with pytest.raises(ValueError):
        cohort.verify_source(tmp_path / "other")


def test_historical_receipt_checks_each_payload(tmp_path):
    directory = tmp_path / "responses" / "batch"
    directory.mkdir(parents=True)
    raw = _json({"files": {"attempt.jsonl": _hash(b"original")}})
    (directory / "receipt.json").write_bytes(raw)
    (directory / "attempt.jsonl").write_bytes(b"modified")
    with pytest.raises(ValueError, match="Digest"):
        cohort._receipt_files(tmp_path, "responses/batch", _hash(raw))


def test_rejects_identical_second_activity(signed):
    record = signed[-1]["records"][0]
    record["activity"] = record["incumbent_activity"]
    with pytest.raises(ValueError, match="distinct"):
        publish(signed)


def test_rejects_unreviewed_fields_in_packet(signed):
    signed[-1]["records"][0]["extra_prompt"] = "unauthorized"
    with pytest.raises(ValueError, match="fields"):
        publish(signed)


def test_signed_exception_omits_one_request(signed):
    record = signed[-1]["records"][0]
    record.update(disposition="scope_exception", slot=None, format=None)
    assert len(publish(signed).splitlines()) == 24


def test_changed_design_digest_refused_before_publication(signed):
    parent, run, path, design = signed
    original = _json(design)
    path.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="Digest"):
        cohort.freeze_requests(parent, run, path, _hash(original))
    assert not run.exists()


def test_reserves_a_single_surviving_audited_activity():

    selected = pl.DataFrame(
        {
            "code": ["424120"] * 4,
            "activity_id": ["a1", "a1", "a2", "a2"],
            "example_id": ["first", "second", "only-exact", "unaudited"],
        }
    )
    audited = {"424120": {"first", "second", "only-exact"}}
    assert cohort._last_activity_witnesses(selected, audited) == {"only-exact"}


def test_substituting_same_format_slot_after_signing_is_refused(signed):
    parent, run, path, design = signed
    original = _json(design)
    design["records"][0]["slot"] = 3
    path.write_bytes(_json(design))
    with pytest.raises(ValueError, match="Digest"):
        cohort.freeze_requests(parent, run, path, _hash(original))
    assert not run.exists()


def test_refuses_unendorsed_live_design(signed):
    with pytest.raises(ValueError, match="approved"):
        publish(signed, trusted=False)


def test_signed_adjacent_reference_requires_an_in_code_source(signed):
    record = signed[-1]["records"][0]
    other_locator = signed[-1]["records"][1]["source_locators"][0]
    record["source_locators"].append(other_locator)
    record["adjacent_exclusion"] = "Distinguish the adjacent industry."
    assert len(publish(signed).splitlines()) == 25
    record["source_locators"] = [other_locator]
    with pytest.raises(ValueError, match="source evidence"):
        publish(signed)


def test_review_rejects_a_signature_for_other_record_bytes(tmp_path, monkeypatch):
    record = {
        "code": "311613",
        "reviewer_id": "reviewer",
        "disposition": "scope_exception",
    }
    design = {"designer_id": "designer", "records": [record]}
    audit = {
        "designer_id": "designer",
        "reviewer_id": "reviewer",
        "decision": "approve",
        "draft_sha256": "design-hash",
        "records": [
            {
                "code": "311613",
                "reviewer_id": "reviewer",
                "decision": "approve",
                "disposition": "scope_exception",
                "draft_sha256": "design-hash",
                "source_record_sha256": "other-record",
                "decision_sha256": "other-signature",
            }
        ],
    }
    raw = _json(audit)
    (tmp_path / "source-audit.json").write_bytes(raw)
    monkeypatch.setattr(cohort, "AUDIT_SHA256", _hash(raw), raising=False)
    with pytest.raises(ValueError, match="signature"):
        cohort._verify_audit(tmp_path, design, "design-hash")
