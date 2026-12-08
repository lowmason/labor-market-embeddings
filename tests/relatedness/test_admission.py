import pytest

from labor_market_embeddings.relatedness import admission


@pytest.mark.parametrize("role", ["G6", "P-JUDGE-SEALED"])
def test_predecessor_and_sealed_refuse_before_open(monkeypatch, role):
    monkeypatch.setattr(
        admission, "run_admitted_read", lambda *_: pytest.fail("opened")
    )
    with pytest.raises(ValueError, match="purpose or role"):
        admission.authorize_stage6({"role": role}, {}, purpose="historical_validation")


@pytest.fixture
def assigned(tmp_path, monkeypatch):
    import hashlib
    import io
    import json

    import polars as pl

    from labor_market_embeddings.relatedness.cli import load_permit

    purpose = "historical_validation"
    roots = {
        key: tmp_path / key for key in ("source_root", "audit_root", "output_root")
    }
    for root in roots.values():
        root.mkdir()
    names = ["ita_co_ownership.parquet", "co_ownership_marginals.parquet"]
    members = {}
    for name in [*names, "manifest.json"]:
        buf = io.BytesIO()
        pl.DataFrame({"approved_column": [1]}).write_parquet(buf)
        data = buf.getvalue() if name.endswith(".parquet") else b"fixture manifest"
        (roots["source_root"] / name).write_bytes(data)
        members[name] = hashlib.sha256(data).hexdigest()
    h = "a" * 64
    projection = {name: ["approved_column"] for name in names}
    a = dict(
        role="P-JUDGE-DEV",
        purpose=purpose,
        status="admitted",
        consumer=admission.CONSUMER,
        revision="fixture-rev",
        verified_by="fixture-verifier",
        verified_at="2026-12-08T12:00:00Z",
        authority_digest=h,
        receipt="fixture",
        partition="validation",
        release="fixture",
        manifest="manifest.json",
        manifest_digest=members.pop("manifest.json"),
        members=members,
        projection=projection,
        allowed_outputs=["receipt.json"],
        public_outputs=[],
        grouping="distinct_ein",
        eligible_keys_digest=h,
        **{k: str(v) for k, v in roots.items()},
    )
    f = {
        "purpose": purpose,
        "scoring": "fixture",
        "tie_rule": "fixture",
        "strata": "fixture",
        "thresholds": "fixture",
        "uncertainty": "fixture",
        "output_terms": "fixture",
        "decision": "fixture",
        "reference_digest": h,
        "candidate_digest": h,
        "eligible_keys_digest": h,
        "projection": projection,
        "public_outputs": [],
    }
    for field in (
        "count_attestation",
        "group_attestation",
        "co6_digest",
        "receipt_digest",
        "projection_digest",
        "pre_score_digest",
    ):
        a[field] = f[field] = (
            admission.metadata_digest(projection) if field == "projection_digest" else h
        )
    called = []

    def reduce(streams):
        called.append(tuple(streams))
        return {"approved_count": len(streams)}

    def enroll(purpose=purpose):
        a["purpose"] = f["purpose"] = purpose
        a["role"] = admission.ROLES[purpose]
        keys = {name: (("approved_column",), frozenset({(1,)})) for name in names}
        if purpose.startswith("employer"):
            keys = {}
            a["members"] = {"receipt.json": h}
            a["projection"] = f["projection"] = {"receipt.json": ["count"]}
            a["projection_digest"] = f["projection_digest"] = admission.metadata_digest(
                a["projection"]
            )
        else:
            a["eligible_keys_digest"] = f["eligible_keys_digest"] = (
                admission.metadata_digest(
                    {
                        name: {"columns": cols, "rows": sorted(rows)}
                        for name, (cols, rows) in keys.items()
                    }
                )
            )
        f["admission_digest"] = admission.metadata_digest(a)
        ap, fp = tmp_path / "approval.json", tmp_path / "freeze.json"
        ap.write_text(json.dumps(a))
        fp.write_text(json.dumps(f))
        route = admission.VerifiedRoute(
            ap,
            fp,
            f["admission_digest"],
            admission.metadata_digest(f),
            h,
            h,
            "fixture-rev",
            "fixture-verifier",
            reduce,
            {"approved_count": ("count", 1, 8)},
            keys,
            h,
        )
        monkeypatch.setattr(admission, "_ROUTES", {purpose: route})
        return route, load_permit(route, purpose, ap, fp)

    return a, f, enroll, called


def operate(route, permit, *, run_id="trial", source=None):
    callback = admission.approved_consumer(route, permit, run_id)
    return admission.run_admitted_stage6(
        permit,
        source=source or permit.source_root,
        audit_dir=permit.audit_root,
        run_id=run_id,
        operator="fixture",
        consume=callback,
    )


def test_authenticates_both_members_before_scoring(assigned):
    import json

    _, _, enroll, calls = assigned
    route, permit = enroll()
    (permit.source_root / "co_ownership_marginals.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="authentication"):
        operate(route, permit)
    assert not calls
    log = (permit.audit_root / "trial.jsonl").read_text().splitlines()
    assert [json.loads(line)["status"] for line in log] == ["opening", "failed"]


def test_ungranted_projection_or_output_refused(assigned):
    import json
    from dataclasses import replace

    _a, _f, enroll, calls = assigned
    route, permit = enroll()
    wrong = replace(permit, eligible_keys_digest="c" * 64)
    with pytest.raises(ValueError):
        operate(route, wrong)
    with pytest.raises(ValueError):
        operate(route, replace(permit, projection={}))
    with pytest.raises(ValueError):
        operate(route, replace(permit, allowed_outputs=("keys.json",)))
    link = permit.source_root.parent / "alias"
    link.symlink_to(permit.source_root)
    with pytest.raises(ValueError):
        operate(route, permit, source=link)
    (permit.output_root / "alias").symlink_to(permit.audit_root)
    with pytest.raises(ValueError):
        operate(route, permit, run_id="alias")
    assert not calls
    (receipt,) = operate(route, permit)
    assert json.loads(receipt.read_text()) == {"approved_count": 2}
    with pytest.raises(ValueError):
        operate(route, permit)
    assert len(calls) == 1


def test_confirmation_requires_frozen_selection_and_disjointness(assigned):
    a, f, enroll, _ = assigned
    with pytest.raises(ValueError):
        enroll("employer_confirmation")
    for field in ("selection_digest", "disjointness_digest"):
        a[field] = f[field] = "b" * 64
    _, permit = enroll("employer_confirmation")
    assert permit.purpose == "employer_confirmation"
    f["reference_digest"] = "d" * 64
    with pytest.raises(ValueError):
        admission.authorize_stage6(a, f, purpose=permit.purpose)


@pytest.mark.parametrize("value", [True, 0, 9, 1.5, {"key": "private"}])
def test_disclosure_rejects_unapproved_values(value):
    with pytest.raises(ValueError):
        admission.validate_aggregate(
            {"approved_count": value}, {"approved_count": ("count", 1, 8)}
        )


def test_projected_bytes_enforce_exact_keys_and_fields():
    import io

    import polars as pl

    fields = ("anchor", "count")
    keys = frozenset({("111110",)})
    for frame in [
        pl.DataFrame({"anchor": ["111120"], "count": [2]}),
        pl.DataFrame({"anchor": ["111110"], "count": [2], "extra": ["private"]}),
    ]:
        data = io.BytesIO()
        frame.write_parquet(data)
        data.seek(0)
        with pytest.raises(ValueError):
            admission.project_table(data, fields, ("anchor",), keys)


def test_receipt_parser_checks_recorded_verifier():
    import io

    with pytest.raises(ValueError):
        admission.project_receipt(
            io.BytesIO(b'{"count": 1}'),
            ("count",),
            "employer_selection",
            "a" * 64,
            "b" * 64,
        )
