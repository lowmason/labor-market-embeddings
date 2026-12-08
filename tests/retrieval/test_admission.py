"""Fixture-only checks for the two development admissions."""

import hashlib
import json
from pathlib import Path

import pytest

from labor_market_embeddings.retrieval.admission import (
    authorize_read,
    run_admitted_read,
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata_digest(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


@pytest.fixture
def records(tmp_path):
    roots = {
        f"{name}_root": str(tmp_path / name) for name in ("source", "audit", "output")
    }
    for root in roots.values():
        Path(root).mkdir()
    source = Path(roots["source_root"])
    members = {}
    for name, content in (
        ("ita_text_pairs.parquet", b"fixture pairs"),
        ("ita_text_pair_codes.parquet", b"fixture labels"),
    ):
        (source / name).write_bytes(content)
        members[name] = digest(content)
    manifest = json.dumps({"members": members}).encode()
    (source / "outputs.json").write_bytes(manifest)
    admission = dict(
        status="admitted",
        consumer="specs/industry-owner-text-retrieval-benchmark.md",
        eligible_keys_digest="b" * 64,
        revision="fixture/revision",
        receipt="fixture/producer-assignment",
        verified_by="fixture reviewer",
        verified_at="2026-12-08T12:00:00+00:00",
        track="filed",
        role="R-FILED-DEV",
        partition="validation",
        release="fixture-release",
        manifest="outputs.json",
        manifest_digest=digest(manifest),
        members=members,
        projection={
            name: ["case_id", field]
            for name, field in zip(members, ("description", "filed_code"), strict=True)
        },
        grouping="Employer and template groups unavailable. Pair summaries only.",
        scopes=["R-FILED-DEV"],
        allowed_outputs=["scorecard.json"],
        public_outputs=[],
        **roots,
    )
    freeze = {
        "admission_digest": metadata_digest(admission),
        "reference_digest": "a" * 64,
        "eligible_keys_digest": "b" * 64,
        "projection": admission["projection"],
        "purpose": "fixture development diagnostic",
        "candidate_digest": "c" * 64,
        "scoring": "MRR on the native filed set",
        "tie_rule": "ascending leaf",
        "strata": "exact-copy flag",
        "thresholds": "fixed-depth diagnostic only",
        "uncertainty": "point estimate only",
        "output_terms": "internal aggregate only",
        "decision": "descriptive diagnostic",
        "uses": [],
        "public_outputs": [],
    }
    return admission, freeze


def permit_for(records, track="filed"):
    return authorize_read(*records, track=track, reference_digest="a" * 64)


def run(permit, consume, **kwargs):
    return run_admitted_read(
        permit,
        source=kwargs.get("source", permit.source_root),
        audit_dir=kwargs.get("audit_dir", permit.audit_root),
        run_id=kwargs.get("run_id", "fixture-1"),
        operator="fixture operator",
        consume=consume,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "pending"),
        ("consumer", "predecessor.md"),
        ("role", "R-ADJ-DEV"),
        ("partition", "sealed"),
        ("projection", {}),
        ("grouping", ""),
        ("receipt", ""),
        ("verified_by", ""),
        ("verified_at", "never"),
        ("manifest", "../outputs.json"),
        ("members", {"ita_text_pairs.parquet": "a" * 64}),
        ("public_outputs", ["rows.csv"]),
    ],
)
def test_invalid_assignment_denied_before_any_source_open(
    records, field, value, monkeypatch
):
    admission, freeze = records
    admission[field] = value
    freeze["admission_digest"] = metadata_digest(admission)
    for operation in ("os.open", "builtins.open", "io.open"):
        monkeypatch.setattr(
            operation, lambda *args, **kwargs: pytest.fail("unexpected file access")
        )
    with pytest.raises(ValueError):
        permit_for(records)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("admission_digest", "1" * 64),
        ("reference_digest", "2" * 64),
        ("purpose", ""),
        ("eligible_keys_digest", None),
        ("candidate_digest", "missing"),
        ("projection", {"extra": ["id"]}),
        ("uses", ["linked_filed"]),
        ("tie_rule", ""),
        ("uncertainty", ""),
    ],
)
def test_incomplete_or_stale_freeze_denied(records, field, value):
    records[1][field] = value
    with pytest.raises(ValueError):
        permit_for(records)


def test_one_track_cannot_admit_the_other(records):
    with pytest.raises(ValueError):
        permit_for(records, "adjudicated")


def adj(records):
    admission, freeze = records
    source = Path(admission["source_root"])
    name = "judged-cases.parquet"
    content = b"fixture reconciled description packets"
    (source / name).write_bytes(content)
    members = {name: digest(content)}
    manifest_bytes = json.dumps({"members": members}).encode()
    (source / admission["manifest"]).write_bytes(manifest_bytes)
    projection = {name: ["case_id", "description", "judgment", "leaves", "ancestor"]}
    freeze["projection"] = projection
    admission.update(
        members=members,
        manifest_digest=digest(manifest_bytes),
        projection=projection,
        track="adjudicated",
        role="R-ADJ-DEV",
        partition="development",
        scopes=["R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS", "R-ADJ-DEV"],
    )
    freeze.update(
        judgments_digest="e" * 64, admission_digest=metadata_digest(admission)
    )
    return admission, freeze


@pytest.mark.parametrize(
    ("use", "scopes"),
    [
        ("linked_filed", ["R-ADJ-LINK", "R-FILED-DEV"]),
        ("linkage", ["R-ADJ-LINK"]),
        ("secondary_context", ["secondary_context"]),
        ("publication", ["R-ADJ-PUBLISH"]),
    ],
)
def test_adjudicated_optional_uses_have_separate_scopes(records, use, scopes):
    admission, freeze = adj(records)
    if use == "publication":
        admission["public_outputs"] = ["scorecard.json"]
        freeze["public_outputs"] = ["scorecard.json"]
    freeze["uses"] = [use]
    freeze["admission_digest"] = metadata_digest(admission)
    with pytest.raises(ValueError):
        permit_for(records, "adjudicated")
    admission["scopes"].extend(scopes)
    freeze["admission_digest"] = metadata_digest(admission)
    assert permit_for(records, "adjudicated").role == "R-ADJ-DEV"


def test_adjudicated_scoring_requires_independent_judgments(records):
    _admission, freeze = adj(records)
    del freeze["judgments_digest"]
    with pytest.raises(ValueError):
        permit_for(records, "adjudicated")


def test_sampling_freezes_instruction_before_keys_exist(records):
    admission, freeze = adj(records)
    admission.update(role="R-ADJ-SAMPLE", scopes=["R-ADJ-SAMPLE"])
    del admission["eligible_keys_digest"]
    admission["sampling_rule_digest"] = "f" * 64
    del freeze["eligible_keys_digest"]
    del freeze["judgments_digest"]
    freeze.update(
        sampling_rule_digest="f" * 64, admission_digest=metadata_digest(admission)
    )
    assert permit_for(records, "adjudicated").role == "R-ADJ-SAMPLE"


@pytest.mark.parametrize(
    "member", ["outputs.json", "ita_text_pairs.parquet", "ita_text_pair_codes.parquet"]
)
def test_changed_bytes_fail_before_consumption(records, member):
    permit = permit_for(records)
    (permit.source_root / member).write_bytes(b"changed")
    with pytest.raises(ValueError):
        run(permit, lambda handles: pytest.fail("consumed unverified data"))
    audit = read_audit(permit)
    assert [row["status"] for row in audit] == ["opening", "failed"]
    assert not list(permit.output_root.iterdir())


def read_audit(permit):
    return [
        json.loads(line)
        for line in (permit.audit_root / "fixture-1.jsonl").read_text().splitlines()
    ]


def test_authenticated_bytes_and_durable_audit(records):
    permit = permit_for(records)
    planned = permit.output_root / "fixture-1" / "scorecard.json"

    def consume(streams):
        assert set(streams) == set(permit.projection)
        for name, stream in streams.items():
            (permit.source_root / name).write_bytes(b"changed after authentication")
            assert stream.tell() == 0
            assert digest(stream.read()) == permit.members[name]
        return (planned,)

    assert run(permit, consume) == (planned,)
    opened, done = read_audit(permit)
    assert opened["eligible_keys_digest"] == "b" * 64
    assert opened["operator"] == "fixture operator"
    for field in (
        "consumer",
        "role",
        "release",
        "partition",
        "verified_by",
        "revision",
        "members",
        "manifest_digest",
        "date",
        "purpose",
        "freeze_digest",
    ):
        assert opened[field]
    assert done["outputs"] == [str(planned)]
    assert done["status"] == "success"
    with pytest.raises(FileExistsError):
        run(permit, lambda streams: pytest.fail("duplicate consumed"))
    assert read_audit(permit) == [opened, done]


@pytest.mark.parametrize("attribute", ["source", "audit_dir", "run_id"])
def test_runner_rejects_root_or_run_escape_before_open(records, tmp_path, attribute):
    permit = permit_for(records)
    value = "../escape" if attribute == "run_id" else tmp_path
    with pytest.raises(ValueError):
        run(
            permit,
            lambda handles: pytest.fail("wrong path consumed"),
            **{attribute: value},
        )
    assert not list(permit.audit_root.iterdir())


def test_member_symlink_escape_rejected(records, tmp_path):
    permit = permit_for(records)
    path = permit.source_root / "ita_text_pairs.parquet"
    alternate = tmp_path / "unadmitted"
    path.rename(alternate)
    path.symlink_to(alternate)
    with pytest.raises((ValueError, OSError)):
        run(permit, lambda streams: pytest.fail("symlink consumed"))
    assert [row["status"] for row in read_audit(permit)] == ["opening", "failed"]


@pytest.mark.parametrize("failure", ["callback", "output", "filename"])
def test_failed_processing_logs_without_publishing_or_leaking_exception(
    records, tmp_path, failure
):
    permit = permit_for(records)

    def consume(streams):
        if failure == "callback":
            raise RuntimeError("sensitive fixture words")
        if failure == "output":
            return (tmp_path / "escape.json",)
        return (permit.output_root / "fixture-1" / "rows.json",)

    with pytest.raises((RuntimeError, ValueError)):
        run(permit, consume)
    audit = read_audit(permit)
    assert audit[-1]["status"] == "failed"
    assert "sensitive fixture words" not in str(audit)
    assert not list(permit.output_root.iterdir())


def test_producer_can_assign_nested_private_audit_and_output_locations(records):
    admission, freeze = records
    admission["output_root"] = str(
        Path(admission["audit_root"]) / "approved-aggregates"
    )
    freeze["admission_digest"] = metadata_digest(admission)
    assert permit_for(records).output_root == Path(admission["output_root"])


def test_private_adjudication_scoring_uses_only_custodian_projection(records):
    adj(records)
    permit = permit_for(records, "adjudicated")
    assert (
        run(
            permit,
            lambda handles: (
                ()
                if set(handles) == {"judged-cases.parquet"}
                else pytest.fail("unexpected member")
            ),
        )
        == ()
    )


@pytest.mark.parametrize("sampling", [True, False])
@pytest.mark.parametrize("assigned", [None, "d" * 64])
def test_case_universe_must_match_verified_assignment(records, sampling, assigned):
    admission, freeze = records
    field = "eligible_keys_digest"
    track = "filed"
    if sampling:
        admission, freeze = adj(records)
        track, field = "adjudicated", "sampling_rule_digest"
        admission.update(role="R-ADJ-SAMPLE", scopes=["R-ADJ-SAMPLE"])
        freeze[field] = "f" * 64
    if assigned:
        admission[field] = assigned
    else:
        admission.pop(field, None)
    freeze["admission_digest"] = metadata_digest(admission)
    with pytest.raises(ValueError):
        permit_for(records, track)


@pytest.mark.parametrize("published", [[], ["aggregate.json"]])
def test_freeze_can_narrow_the_admitted_public_output_policy(records, published):
    admission, freeze = adj(records)
    admission["allowed_outputs"] = admission["public_outputs"] = [
        "aggregate.json",
        "receipt.json",
    ]
    if published:
        admission["scopes"].append("R-ADJ-PUBLISH")
        freeze["uses"] = ["publication"]
    freeze.update(public_outputs=published, admission_digest=metadata_digest(admission))
    assert permit_for(records, "adjudicated").public_outputs == tuple(published)


def test_freeze_cannot_publish_an_internal_only_artifact(records):
    records[1].update(public_outputs=["scorecard.json"], uses=["publication"])
    with pytest.raises(ValueError):
        permit_for(records)


def test_opening_and_audit_directory_are_synced_before_source_access(
    records, monkeypatch
):
    import os
    import stat

    permit = permit_for(records)
    events = []
    open_file, sync = os.open, os.fsync

    def observe_open(path, *args, **kwargs):
        if path == permit.source_root:
            events.append("source")
        return open_file(path, *args, **kwargs)

    def observe_sync(fd):
        mode = os.fstat(fd).st_mode
        if stat.S_ISDIR(mode):
            assert os.path.samestat(os.fstat(fd), os.stat(permit.audit_root))
            events.append("sync audit directory")
        else:
            events.append("sync audit file")
        return sync(fd)

    monkeypatch.setattr(os, "open", observe_open)
    monkeypatch.setattr(os, "fsync", observe_sync)
    run(permit, lambda handles: ())
    assert events[:3] == ["sync audit file", "sync audit directory", "source"]


@pytest.mark.parametrize(
    "requested",
    [
        ["case_id", "description", "unassigned_field"],
        ["case_id", "unassigned_field"],
        ["description", "case_id"],
    ],
    ids=["broader", "different", "reordered"],
)
def test_same_member_requires_the_exact_assigned_field_list(records, requested):
    admission, freeze = records
    member = "ita_text_pairs.parquet"
    freeze["projection"] = {**admission["projection"], member: requested}
    assert set(freeze["projection"]) == set(admission["projection"])
    with pytest.raises(ValueError, match="frozen projection"):
        permit_for(records)


@pytest.mark.parametrize("missing", ["R-ADJ-LINK", "R-FILED-DEV"])
def test_paired_filed_link_requires_each_prerequisite(records, missing):
    admission, freeze = adj(records)
    admission["scopes"].extend(["R-ADJ-LINK", "R-FILED-DEV"])
    admission["scopes"].remove(missing)
    freeze.update(uses=["linked_filed"], admission_digest=metadata_digest(admission))
    with pytest.raises(ValueError, match="missing role-specific authority"):
        permit_for(records, "adjudicated")
