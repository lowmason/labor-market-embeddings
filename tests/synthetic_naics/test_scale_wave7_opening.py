"""Tests for the immutable Wave 7 activity projection."""

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics.scale_wave7_opening import (
    _project_activity_audits,
)


def test_activity_projection_preserves_history_and_replaces_only_signed_witnesses():
    original = pl.DataFrame(
        [
            {
                "code": "623990",
                "review_ids": ["retired"],
                "rejected_review_ids": [],
                "confirmed_activity_ids": ["A"],
                "boundary_review_ids": ["retired"],
                "scope_exception": None,
                "diversity_verified": False,
                "activity_sha256": "original",
            }
        ],
        infer_schema_length=None,
    )
    selected = pl.DataFrame(
        {
            "code": ["623990", "623990"],
            "example_id": ["a", "b"],
            "activity_id": ["A", "B"],
        }
    )
    reviewed = {"a": {"review_id": "before"}, "b": {"review_id": "after"}}
    signed = {
        "623990": {
            "passes": True,
            "incumbent": ["a"],
            "fresh": {"25": "b"},
            "boundaries": {"25": "b"},
        },
    }

    result = _project_activity_audits(
        selected,
        original,
        reviewed,
        signed,
        {},
        "opening",
        "independent",
        qualified_activity_sha256="actual-activity",
        witness_adopter="adopter",
        scope_reviewer="scope",
    ).row(0, named=True)

    assert result["review_ids"] == ["after", "before"]
    assert result["boundary_review_ids"] == ["after"]
    assert result["confirmed_activity_ids"] == ["A", "B"]
    assert result["activity_sha256"] == "actual-activity"
    assert result["auditor_id"] == "independent"
    assert result["audit_provenance"]["witness_adopter_id"] == "adopter"
    assert result["audit_provenance"]["source_activity_sha256"] == "original"
    assert original["activity_sha256"].item() == "original"

    signed["623990"]["boundaries"]["25"] = "absent"
    with pytest.raises(ValueError, match="witness"):
        _project_activity_audits(
            selected,
            original,
            reviewed,
            signed,
            {},
            "opening",
            "independent",
            qualified_activity_sha256="actual-activity",
            witness_adopter="adopter",
            scope_reviewer="scope",
        )


def test_scoped_review_counts_bind_review_receipts_to_activity(tmp_path):
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json
    from labor_market_embeddings.synthetic_naics.scale_wave7_opening import (
        _locked_review_counts,
    )

    name = "w006-r1-initial"
    evidence = {}
    for phase, filename, content in (
        ("review-disagreements", "packet.jsonl", b"{}\n"),
        ("review-labels", "resolutions.jsonl", b"{}\n"),
    ):
        node = tmp_path / phase / name
        node.mkdir(parents=True)
        (node / filename).write_bytes(content)
        receipt = _json({"files": {filename: _hash(content)}})
        (node / "receipt.json").write_bytes(receipt)
        evidence[f"{phase}/{name}/receipt.json"] = _hash(receipt)
    assert _locked_review_counts(tmp_path, name, evidence) == {
        "disagreements": 1,
        "adjudications": 1,
    }
    (tmp_path / "review-labels" / name / "resolutions.jsonl").write_bytes(b"")
    with pytest.raises(ValueError, match="Digest"):
        _locked_review_counts(tmp_path, name, evidence)
