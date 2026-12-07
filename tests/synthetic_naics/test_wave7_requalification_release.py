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

    operator = tmp_path / "child/operator"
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
        root=tmp_path / "parent",
        run=operator.parent,
        ledger=SimpleNamespace(
            manifest=manifest,
            references=refs,
            config=json.loads(scale_cli.SCALE_CONFIG.read_bytes()),
        ),
    )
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
    path = tmp_path / "external" / "source.json"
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
