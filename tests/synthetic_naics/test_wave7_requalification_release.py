import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import (
    scale_wave7_requalification_release as release,
)


def test_survivor_wire_cannot_replace_synthetic_text():
    corpus = pl.DataFrame({"description": ["fictional"], "example_id": ["a"]})
    wire = b'{"example_id":"a","description":"changed"}\n'
    with pytest.raises(ValueError, match="subset"):
        release.survivor_subset(corpus, wire)


def test_survivor_wire_preserves_complete_row():
    corpus = pl.DataFrame(
        {"description": ["fictional"], "example_id": ["a"], "slot": [2]}
    )
    wire = b'{"example_id":"a","description":"fictional"}\n'
    assert release.survivor_subset(corpus, wire).equals(corpus)


@pytest.fixture
def dispatch_inputs(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    from test_scale_ledger import plan

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    operator = tmp_path / release.source.RUN_NAME / "operator"
    operator.mkdir(parents=True)
    frozen = tmp_path / "scale-2022"
    frozen.mkdir()
    codes = [f"110{i:03}" for i in reversed(range(100))]
    manifest = pl.DataFrame({"code": codes, "wave": 8, "sector_code": "11"})
    refs = pl.DataFrame(
        {
            "code": codes,
            "text": [f"Fictional activity of {c}" for c in codes],
            "kind": "definition",
            "locator": codes,
        }
    )
    q = SimpleNamespace(
        request_digest="a" * 64,
        root=tmp_path / release.source.execution.RUN_NAME,
        design_path=tmp_path / "review" / "external" / "source.json",
        run=operator.parent,
        ledger=SimpleNamespace(
            manifest=manifest,
            references=refs,
            config=json.loads(scale_cli.SCALE_CONFIG.read_bytes()),
        ),
    )
    q.root.mkdir()
    q.design_path.parent.mkdir(parents=True)
    from labor_market_embeddings.synthetic_naics import (
        scale_wave7_requalification_qualification as qualification,
    )

    q.design_path.write_bytes(b"fictional design")
    evidence = b"fictional evidence"
    (tmp_path / "evidence.json").write_bytes(evidence)
    preflight = _json({"evidence": {"evidence.json": _hash(evidence)}})
    q.design_path.with_name("preflight.json").write_bytes(preflight)
    monkeypatch.setattr(qualification, "PREFLIGHT_SHA256", _hash(preflight))
    audit = b"fictional audit"
    q.design_path.with_name("source-audit.json").write_bytes(audit)
    monkeypatch.setattr(release.source, "AUDIT_SHA256", _hash(audit))
    design_pin = _hash(q.design_path.read_bytes())
    monkeypatch.setattr(release.source, "DESIGN_SHA256", design_pin)
    (q.run / "requests").mkdir()
    raw = _json({"design_sha256": design_pin})
    (q.run / "requests/receipt.json").write_bytes(raw)
    q.request_digest = _hash(raw)
    design = {c: plan(c, codes[(i + 1) % 100]) for i, c in enumerate(codes)}
    binding = {}
    for name, frame in (("manifest", manifest), ("references", refs)):
        path = frozen / f"{name}.parquet"
        frame.write_parquet(path)
        pin = _hash(path.read_bytes())
        monkeypatch.setitem(release.source._PINS, f"scale-2022/{name}.parquet", pin)
        binding[f"{name}_sha256"] = pin

    def put(name, value):
        raw = _json(value)
        (operator / name).write_bytes(raw)
        return _hash(raw)

    monkeypatch.setattr(release, "_fresh_qualification", lambda q: q)
    packet = {
        "decision": "pass",
        "reviewer_id": "cold",
        "qualification_receipts": {"requests": q.request_digest},
        "assembly_sha256": _hash(b"assembly"),
        "comparison_sha256": _hash(b"fictional-comparison"),
    }
    # The release receipt and pin handling are real; only the expensive historical replay is substituted.
    monkeypatch.setattr(release, "replay_packet", lambda q, reviewer: packet)
    cold = put("cold-review.json", packet)
    monkeypatch.setattr(release, "REPLAY_SHA256", cold)
    binding["pass_sha256"] = put(
        "pass.json", release.verified_pass(q, cold_sha256=cold)
    )
    binding["design_sha256"] = put("wave8-design.json", design)
    audit = put(
        "wave8-design-audit.json",
        {
            **binding,
            "decision": "approved",
            "schema_version": 1,
            "reviewer_id": "auditor",
            "designers": ["designer"],
            "approved_codes": codes,
        },
    )
    monkeypatch.setattr(release, "DESIGN_AUDIT_SHA256", audit)
    return q, {"cold_sha256": cold, "audit_sha256": audit}, codes


def test_initial_export_and_reopen(dispatch_inputs):
    q, pins, codes = dispatch_inputs
    result = release.dispatch_wave8(q, **pins)
    assert result["manifest_order"] == codes
    assert result["attempted"] == 2500
    assert result == release.dispatch_wave8(q, **pins, reopen=True)


@pytest.mark.parametrize("cached", [True, False])
@pytest.mark.parametrize(
    "changed",
    [
        "cold-review.json",
        "pass.json",
        "wave8-design.json",
        "wave8-design-audit.json",
        "manifest.parquet",
        "references.parquet",
        "hold",
        "counts",
        "witness",
        "supplied_pin",
    ],
)
def test_fresh_and_cached_dispatch_fail_closed(
    dispatch_inputs, monkeypatch, cached, changed
):
    q, pins, _ = dispatch_inputs
    if cached:
        release.dispatch_wave8(q, **pins)
    if changed == "hold":
        (q.run / "release-hold").mkdir()
    elif changed in ("counts", "witness"):

        def failed(*args):
            raise ValueError("Qualification failed")

        monkeypatch.setattr(release, "replay_packet", failed)
    elif changed == "supplied_pin":
        pins["cold_sha256"] = "0" * 64
    else:
        directory = (
            q.root.parent / "scale-2022"
            if changed.endswith(".parquet")
            else q.run / "operator"
        )
        (directory / changed).write_bytes(b"{}")
    with pytest.raises(ValueError):
        release.dispatch_wave8(q, **pins, reopen=cached)
    assert (q.run / "wave8-initial").exists() == cached


def test_survivor_requalification_rejects_lost_witness(monkeypatch):
    from types import SimpleNamespace

    q = SimpleNamespace(corpus=None)
    proposed = pl.DataFrame(
        {
            "example_id": ["fiction-a", "fiction-b"],
            "description": ["example one", "example two"],
        }
    )
    wire = release.release.candidate_bytes(proposed.head(1))
    monkeypatch.setattr(
        release,
        "exclusion_handoff",
        lambda *a, **kw: {
            "protected_ids": set(),
            "required_witness_groups": [{"fiction-b"}],
        },
    )
    monkeypatch.setattr(release, "_counts_only", lambda *a: None)
    with pytest.raises(ValueError, match="witness lost"):
        release.survivor_proposal(q, (proposed, {}, {}), wire, {})


def test_replay_rejects_nonzero_final_comparison(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from test_scale_release import checked, example

    from labor_market_embeddings.synthetic_naics.cli import _json

    corpus = pl.DataFrame([example("110001", 1)])
    assembly = "a" * 64
    q = SimpleNamespace(run=tmp_path, replay=lambda: None, excluded=set())
    (tmp_path / "activity").mkdir()
    (tmp_path / "activity/audits.jsonl").write_bytes(
        b'{"auditor_id":"fixture-auditor"}\n'
    )
    operator = tmp_path / "operator"
    operator.mkdir()
    (operator / "survivors.jsonl").write_bytes(release.release.candidate_bytes(corpus))
    (operator / "exclusion.json").write_bytes(_json({}))
    monkeypatch.setattr(
        release, "survivor_proposal", lambda *a, **kw: (corpus, {}, assembly)
    )
    counts = checked(release.release.comparison_template(corpus, assembly))
    counts["augmented"]["match_counts"]["test"]["exact"] = 1
    counts["augmented"]["status"] = "issue"
    (operator / "comparison.json").write_bytes(_json(counts))
    with pytest.raises(ValueError, match="zero"):
        release.replay_packet(q, "fixture-cold")
    with pytest.raises(ValueError, match="independent|Independent"):
        release.replay_packet(q, "fixture-auditor")


def test_dispatch_uses_fresh_config(dispatch_inputs, monkeypatch):
    from copy import deepcopy

    q, pins, codes = dispatch_inputs
    fresh = deepcopy(q)
    q.ledger.config["prompt_revision"] = "stale-local-config"
    monkeypatch.setattr(release, "_fresh_qualification", lambda _: fresh)
    release.dispatch_wave8(q, **pins)
    assert (
        b"stale-local-config"
        not in (q.run / "wave8-initial" / f"{codes[0]}.jsonl").read_bytes()
    )


def test_qualified_first_export_failure_records_hold(dispatch_inputs):
    q, pins, _ = dispatch_inputs
    q.request_digest = "a" * 64
    (q.run / "operator/pass.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        release.dispatch_wave8(q, **pins)
    assert (q.run / "release-hold/hold.json").exists()


def test_cli_opens_one_fresh_snapshot(dispatch_inputs, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics import (
        scale_wave7_requalification_qualification as qualification,
    )

    q, pins, _ = dispatch_inputs
    path = q.design_path
    constructor = Mock(return_value=q)
    monkeypatch.setattr(qualification, "Qualification", constructor)
    monkeypatch.setattr(
        release,
        "_fresh_qualification",
        lambda p: qualification.Qualification(p.root, p.run, p.design_path),
    )
    args = SimpleNamespace(
        parent_run_dir=q.root, run_dir=q.run, source_design=path, **pins, reopen=False
    )
    scale_cli._wave8_initial(args)
    constructor.assert_called_once_with(q.root, q.run, path)


@pytest.mark.parametrize("reopen,bad_pin", [(True, False), (False, True)])
def test_invalid_invocation_or_read_only_failure_does_not_record_hold(
    dispatch_inputs, reopen, bad_pin
):
    q, pins, _ = dispatch_inputs
    if bad_pin:
        pins["audit_sha256"] = "0" * 64
    (q.run / "operator/pass.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        release.dispatch_wave8(q, **pins, reopen=reopen)
    assert not (q.run / "release-hold").exists()


def test_fresh_qualification_failure_is_durable_for_initial_export(
    dispatch_inputs, monkeypatch
):
    q, pins, _ = dispatch_inputs

    def invalid_source(_):
        raise ValueError("Historical attempt provenance changed")

    monkeypatch.setattr(release, "_fresh_qualification", invalid_source)
    with pytest.raises(ValueError, match="provenance"):
        release.dispatch_wave8(q, **pins)
    assert (q.run / "release-hold/hold.json").exists()
    monkeypatch.setattr(release, "_fresh_qualification", lambda _: q)
    with pytest.raises(ValueError, match="held"):
        release.dispatch_wave8(q, **pins)
    assert not (q.run / "wave8-initial").exists()


@pytest.mark.parametrize(
    "error",
    [
        "wrong_parent",
        "wrong_run",
        "missing_design",
        "wrong_design",
        "unrecognized_run",
        "read_only",
    ],
)
def test_unrecognized_or_read_only_open_failure_preserves_run(
    dispatch_inputs, monkeypatch, error, tmp_path
):
    q, pins, _ = dispatch_inputs
    expected_run = q.run
    if error == "wrong_parent":
        q.root = tmp_path / "different"
        q.root.mkdir()
    elif error == "wrong_run":
        q.run = tmp_path / "different"
        q.run.mkdir()
    elif error == "missing_design":
        q.design_path = tmp_path / "misspelling.json"
    elif error == "wrong_design":
        q.design_path = tmp_path / "other.json"
        q.design_path.write_bytes(b"other")
    elif error == "unrecognized_run":
        (q.run / "requests/receipt.json").write_bytes(b"{}")

    def invalid_source(_):
        raise ValueError("Provenance changed")

    monkeypatch.setattr(release, "_fresh_qualification", invalid_source)
    with pytest.raises((ValueError, FileNotFoundError)):
        release.dispatch_wave8(q, **pins, reopen=error == "read_only")
    assert not (q.run / "release-hold").exists()
    assert not (expected_run / "release-hold").exists()


@pytest.mark.parametrize("missing", ["preflight", "audit", "referenced_evidence"])
def test_copied_design_without_complete_context_cannot_hold(
    dispatch_inputs, monkeypatch, tmp_path, missing
):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave7_requalification_qualification as qualification,
    )

    q, pins, _ = dispatch_inputs
    copied = tmp_path / "relocated" / "review" / "design" / "source.json"
    copied.parent.mkdir(parents=True)
    copied.write_bytes(q.design_path.read_bytes())
    for filename, key in (
        ("preflight.json", "preflight"),
        ("source-audit.json", "audit"),
    ):
        if key != missing:
            copied.with_name(filename).write_bytes(
                q.design_path.with_name(filename).read_bytes()
            )
    if missing != "referenced_evidence":
        (copied.parent.parent.parent / "evidence.json").write_bytes(
            b"fictional evidence"
        )
    q.design_path = copied

    def open_design(q):
        qualification.verify_preflight(q.design_path)
        raise ValueError("source context incomplete")

    monkeypatch.setattr(release, "_fresh_qualification", open_design)
    with pytest.raises((ValueError, FileNotFoundError)):
        release.dispatch_wave8(q, **pins)
    assert not (q.run / "release-hold").exists()


def test_relocated_complete_source_context_is_accepted(dispatch_inputs, tmp_path):
    from shutil import copytree

    q, pins, _ = dispatch_inputs
    moved = tmp_path / "relocated"
    copytree(q.design_path.parent.parent, moved / "review")
    (moved / "evidence.json").write_bytes((tmp_path / "evidence.json").read_bytes())
    q.design_path = moved / "review" / "external" / "source.json"
    assert release.dispatch_wave8(q, **pins)["attempted"] == 2500


def test_relative_qualification_opens_pinned_held_assembly(
    dispatch_inputs, monkeypatch
):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave7_requalification_qualification as qualification,
    )
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    paths, _, _ = dispatch_inputs
    monkeypatch.chdir(paths.root.parent)
    corpus = pl.DataFrame({"example_id": ["fictional"]})
    from io import BytesIO

    buffer = BytesIO()
    corpus.write_parquet(buffer)
    corpus_bytes = buffer.getvalue()
    design = {"designer_id": "designer", "generator_id": "generator", "records": []}
    paths.design_path.write_bytes(_json(design))
    monkeypatch.setattr(release.source, "DESIGN_SHA256", _hash(_json(design)))
    ledger = paths.ledger
    ledger.opening = SimpleNamespace(history=SimpleNamespace(judged=corpus))
    monkeypatch.setattr(
        release.source,
        "freeze_request_context",
        lambda *args, **kwargs: (b"", SimpleNamespace(ledger=ledger)),
    )
    monkeypatch.setattr(qualification.review, "_reference_config", lambda ledger: {})
    monkeypatch.setattr(release.source.execution, "TRANCHES", ())
    load_owned = qualification._owned_bytes
    monkeypatch.setattr(
        qualification,
        "_owned_bytes",
        lambda root, name, pin: (
            corpus_bytes
            if str(name).endswith("corpus.parquet")
            else load_owned(root, name, pin)
        ),
    )
    q = qualification.Qualification(paths.root.name, paths.run.name, paths.design_path)
    q.nodes["proposal"] = "fictional"
    summary = {"decision": "pass"}
    monkeypatch.setattr(
        release.source,
        "_receipt_files",
        lambda *args: (
            {},
            {"corpus.parquet": corpus_bytes, "summary.json": _json(summary)},
        ),
    )
    cold = {"assembly": str(paths.root / "assemblies" / "historical")}
    monkeypatch.setattr(release.source, "_owned_bytes", lambda *args: _json(cold))

    class ReachedCandidateSerialization(Exception):
        pass

    def serialize(frame):
        raise ReachedCandidateSerialization

    monkeypatch.setattr(release.release, "candidate_bytes", serialize)
    with pytest.raises(ReachedCandidateSerialization):
        release.exclusion_handoff(q, (corpus, summary, None))
    assert q.run == paths.run
