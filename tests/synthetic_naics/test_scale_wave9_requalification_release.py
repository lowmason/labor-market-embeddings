"""Scoped release regressions using ordinary synthetic fixtures only."""

from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release as release


@pytest.fixture
def scoped():
    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification_release,
    )

    return scale_wave9_requalification_release


@pytest.fixture
def stop():
    corpus = pl.DataFrame(
        {
            "example_id": list("abcdef"),
            "description": [f"fixture {i}" for i in range(6)],
            "code": ["A", "B", "B", "B", "B", "C"],
            "slot": [1, 1, 2, 3, 4, 1],
        }
    )
    return SimpleNamespace(
        corpus=corpus,
        protection={
            "predecessor_ids": ["a"],
            "opened_codes": list("ABC"),
            "boundary_groups": [["b"]],
            "activities": {"B": {"1": ["b", "d"], "2": ["c"]}},
            "required_activity_counts": {"B": 2},
        },
    )


@pytest.mark.parametrize("fixture_id", list("abcf"))
def test_protected_evidence_required_even_after_clear_counts(scoped, stop, fixture_id):
    frame = stop.corpus.filter(pl.col("example_id") != fixture_id)
    with pytest.raises(ValueError):
        scoped._selection(stop, release.candidate_bytes(frame))


def test_quota_only_loss_preserves_slots_and_increases_total(scoped, stop):
    survivors = stop.corpus.filter(pl.col("example_id") != "d")
    rebuilt = scoped._selection(stop, release.candidate_bytes(survivors))
    assert rebuilt.equals(survivors)
    assert rebuilt.height == stop.corpus.height - 1


def test_wire_is_canonical_and_original(scoped, stop):
    wire = release.candidate_bytes(stop.corpus.filter(pl.col("example_id") != "d"))
    for altered in (
        wire.replace(b"fixture", b"revised"),
        b"\n".join(reversed(wire.splitlines())) + b"\n",
    ):
        with pytest.raises(ValueError):
            scoped._selection(stop, altered)


def test_unexplained_deletion_rejected(scoped, tmp_path):
    with pytest.raises(ValueError):
        scoped._check_exclusion(tmp_path, b'{"example_id":"fixture"}\n', {})


def test_comparison_cannot_be_rebound(scoped, stop):
    from labor_market_embeddings.synthetic_naics.cli import _json

    template = release.comparison_template(stop.corpus, "a" * 64)
    for arm in ("baseline", "augmented"):
        template[arm].update(
            status="clear",
            role_counts=release.ROLE_COUNTS,
            match_counts={
                role: {"exact": 0, "near_duplicate": 0} for role in release.ROLE_COUNTS
            },
        )
    scoped.verify_clear_comparison(stop.corpus, "a" * 64, _json(template))
    with pytest.raises(ValueError):
        scoped.verify_clear_comparison(stop.corpus, "b" * 64, _json(template))


def test_reviewer_must_be_eligible(scoped, tmp_path):
    with pytest.raises(ValueError, match="independent"):
        scoped.replay_packet(tmp_path, "live-operator")


@pytest.fixture
def qualified_stop(scoped, stop, tmp_path, monkeypatch):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    monkeypatch.setattr(scoped, "_check_source", lambda stop: None)
    monkeypatch.setattr(scoped, "_history_binding", lambda stop: {"attempt_count": 6})
    stop.artifact_root = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    (run / "exclusion").mkdir(parents=True)
    wire = release.candidate_bytes(stop.corpus.filter(pl.col("example_id") != "d"))
    receipt = {"fixture": True}
    (run / "exclusion/survivors.jsonl").write_bytes(wire)
    (run / "exclusion/counts.json").write_bytes(_json(receipt))
    monkeypatch.setattr(scoped, "COUNTS_SHA256", _hash(_json(receipt)))
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", _hash(wire))
    monkeypatch.setattr(scoped, "_aggregate_report", lambda *args: {"decision": "pass"})

    def compare(directory, output):
        evidence = json.loads((directory / "comparison-template.json").read_bytes())
        for arm in ("baseline", "augmented"):
            evidence[arm].update(
                status="clear",
                role_counts=release.ROLE_COUNTS,
                match_counts={
                    role: {"exact": 0, "near_duplicate": 0}
                    for role in release.ROLE_COUNTS
                },
            )
        output.write_bytes(_json(evidence))

    monkeypatch.setattr(scoped.source, "_repeat_comparison", compare)
    path = scoped.qualify_survivors(stop, wire, receipt, run)
    assert (
        scoped.qualify_survivors(stop, wire, receipt, run, existing_only=True) == path
    )
    approval = _json(scoped.replay_packet(run, scoped.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    return stop, run, approval


def test_scoped_pass_requires_intact_replayed_files(
    scoped, qualified_stop, monkeypatch
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash

    stop, run, approval = qualified_stop
    monkeypatch.setattr(scoped.source, "verify_wave9_stop", lambda root: stop)
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval, existing_only=True)
    monkeypatch.setattr(scoped, "REPLAY_SHA256", _hash(approval))
    path = scoped.scoped_pass(stop, run, approval)
    assert path.is_file()
    assert scoped.scoped_pass(stop, run, approval, existing_only=True) == path
    (run / "assembly/corpus.parquet").write_bytes(b"rewritten provenance")
    with pytest.raises(ValueError, match="held"):
        scoped.scoped_pass(stop, run, approval)
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }


def test_independent_replay_records_fixed_hold_and_blocks_reopen(
    scoped, stop, tmp_path, monkeypatch
):
    import json

    stop.artifact_root = tmp_path
    stop.assembly = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    run.mkdir()
    calls = []

    def failed(*args, **kwargs):
        calls.append(True)
        raise ValueError("private fixture diagnostic")

    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(scoped.source, "verify_wave9_stop", lambda root: stop)
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", failed)
    for _ in range(2):
        with pytest.raises(ValueError, match="^Wave 9 requalification held$"):
            scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    assert calls == [True]
    assert json.loads((run / "hold/status.json").read_bytes()) == {
        "stage": "independent_replay",
        "decision": "hold",
    }


def test_continuation_requires_exact_approved_opening(scoped, stop, monkeypatch):
    survivors = stop.corpus.filter(pl.col("example_id") != "d")
    wire = release.candidate_bytes(survivors)
    monkeypatch.setattr(scoped, "_check_source", lambda _: None)
    with pytest.raises(ValueError):
        scoped.verify_opening_selection(stop, wire, survivors)
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", scoped._hash(wire))
    assert scoped.verify_opening_selection(stop, wire, survivors).equals(survivors)
    with pytest.raises(ValueError):
        scoped.verify_opening_selection(stop, wire, stop.corpus)


def test_missing_historical_attempt_is_rejected(scoped, stop):
    raw = stop.corpus.write_ndjson().encode()
    scoped._verify_attempts(stop.corpus, raw, expected_count=6)
    with pytest.raises(ValueError):
        scoped._verify_attempts(stop.corpus.head(5), raw, expected_count=6)


def test_gap_accounting_preserves_unopened_inventory(
    scoped,
):
    assert scoped._quota_totals(22230, 2) == (270, 2800, 3070)
    with pytest.raises(ValueError):
        scoped._quota_totals(22230, 1)


def test_independent_replay_reproduces_all_bound_evidence(
    scoped, qualified_stop, monkeypatch
):
    import json
    from copy import copy

    stop, run, approval = qualified_stop
    verified = copy(stop)
    verified.assembly = run / "held"
    stop.assembly = run / "stale"
    stop.corpus = stop.corpus.clear()
    monkeypatch.setattr(scoped.source, "verify_wave9_stop", lambda root: verified)
    calls = []
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    counts = json.loads((run / "exclusion/counts.json").read_bytes())

    def exclude(candidates, template, data, roles, upstream, *, stop):
        calls.append((candidates, template, data, roles, upstream, stop))
        return wire, counts

    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(run / "upstream"))
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", exclude)
    packet = scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    assert calls == [
        (
            verified.assembly / "candidates.jsonl",
            verified.assembly / "comparison-template.json",
            run / "upstream/data",
            run / "upstream/conf/data/index_roles.csv",
            run / "upstream",
            verified,
        )
    ]
    assert scoped._json(packet) == approval
    assert packet["files"]["assembly/continuation.json"] == scoped._hash(
        (run / "assembly/continuation.json").read_bytes()
    )


def test_history_binding_authenticates_complete_signed_file(
    scoped, stop, tmp_path, monkeypatch
):

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    history = tmp_path / scoped.source.RUN / "screens/w009-r2-repair"
    history.mkdir(parents=True)
    frame = pl.DataFrame({"example_id": list(range(24379))})
    raw = frame.write_ndjson().encode()
    (history / "screened.jsonl").write_bytes(raw)
    screen = _json({"files": {"screened.jsonl": _hash(raw)}})
    (history / "receipt.json").write_bytes(screen)
    root_key = scoped.source.ASSEMBLY_PATH
    assembly = tmp_path / root_key
    assembly.mkdir(parents=True)
    receipt = _json({"screen_sha256": _hash(screen)})
    (assembly / "receipt.json").write_bytes(receipt)
    monkeypatch.setitem(scoped.source.PINS, f"{root_key}/receipt.json", _hash(receipt))
    stop.artifact_root = tmp_path
    stop.attempts = frame
    assert scoped._history_binding(stop) == {
        "attempt_count": 24379,
        "screen_receipt_sha256": _hash(screen),
        "attempt_history_path": f"{scoped.source.RUN}/screens/w009-r2-repair/screened.jsonl",
        "attempt_history_sha256": _hash(raw),
    }
    (history / "screened.jsonl").write_bytes(raw.splitlines(keepends=True)[0])
    with pytest.raises(ValueError):
        scoped._history_binding(stop)


def test_qualifier_rejects_stale_fresh_comparison(scoped, qualified_stop, monkeypatch):
    import json

    stop, run, _ = qualified_stop
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    receipt = json.loads((run / "exclusion/counts.json").read_bytes())

    (run / "qualification").rename(run / "prior-qualification")

    def compare(_, out):
        evidence = json.loads(
            (run / "prior-qualification/comparison.json").read_bytes()
        )
        evidence["assembly_sha256"] = "a" * 64
        out.write_bytes(scoped._json(evidence))

    monkeypatch.setattr(scoped.source, "_repeat_comparison", compare)
    with pytest.raises(ValueError, match="held"):
        scoped.qualify_survivors(stop, wire, receipt, run)
    assert (run / "hold/status.json").read_bytes() == scoped._json(
        {"stage": "qualification", "decision": "hold"}
    )


@pytest.mark.parametrize("changed", ["selection", "receipt", "inventory"])
def test_exclusion_requires_both_pins_and_published_bytes(
    scoped, qualified_stop, changed
):
    import json

    _, run, _ = qualified_stop
    wire = (run / "exclusion/survivors.jsonl").read_bytes()
    receipt = json.loads((run / "exclusion/counts.json").read_bytes())
    if changed == "selection":
        wire = b"".join(wire.splitlines(keepends=True)[1:])
        (run / "exclusion/survivors.jsonl").write_bytes(wire)
    elif changed == "receipt":
        receipt = {"fixture": False}
        (run / "exclusion/counts.json").write_bytes(scoped._json(receipt))
    else:
        (run / "exclusion/unexpected").touch()
    with pytest.raises(ValueError):
        scoped._check_exclusion(run, wire, receipt)


def test_ineligible_replay_publishes_hold_before_comparison(
    scoped, stop, tmp_path, monkeypatch
):
    stop.artifact_root = tmp_path
    stop.assembly = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    run.mkdir()
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(
        release,
        "run_wave9_contributor_exclusion",
        lambda *a, **kw: pytest.fail("exclusion reached"),
    )
    for reviewer in ("live-operator", scoped.REPLAY_REVIEWER):
        with pytest.raises(ValueError, match="^Wave 9 requalification held$"):
            scoped.independent_replay(stop, run, reviewer)
        assert (run / "hold/status.json").read_bytes() == scoped._json(
            {"stage": "independent_replay", "decision": "hold"}
        )


def test_post_export_replay_cannot_create_hold(scoped, stop, tmp_path):
    stop.artifact_root = tmp_path
    run = tmp_path / scoped.source.RUN_NAME
    (run / "wave10-initial").mkdir(parents=True)
    with pytest.raises(ValueError, match="already exists"):
        scoped.independent_replay(stop, run, "live-operator")
    assert not (run / "hold").exists()


def test_wave10_rejects_untrusted_invocation(scoped, tmp_path):
    with pytest.raises(ValueError, match="pinned"):
        scoped.dispatch_wave10(tmp_path, replay_sha256="0" * 64, audit_sha256="1" * 64)
    assert not (tmp_path / "hold").exists()


@pytest.fixture
def wave10_inputs(scoped, qualified_stop, monkeypatch):
    from test_scale_ledger import plan

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    stop, run, approval = qualified_stop
    monkeypatch.setattr(scoped, "REPLAY_SHA256", _hash(approval))
    monkeypatch.setattr(scoped.source, "verify_wave9_stop", lambda root: stop)
    passed = scoped.scoped_pass(stop, run, approval)
    monkeypatch.setattr(scoped, "PASS_SHA256", _hash(passed.read_bytes()))
    operator = run / "operator"
    operator.mkdir()
    frozen = run.parent / "scale-2022"
    frozen.mkdir()
    codes = [f"110{i:03}" for i in reversed(range(100))]
    design = {c: plan(c, codes[(i + 1) % 100]) for i, c in enumerate(codes)}
    manifest = pl.DataFrame({"code": codes, "sector_code": "11", "wave": 10})
    references = pl.DataFrame(
        {
            "code": codes,
            "kind": "definition",
            "locator": codes,
            "text": [f"Fictional activity {c}" for c in codes],
        }
    )
    config = scale_cli.SCALE_CONFIG.read_bytes()
    (frozen / "config.json").write_bytes(config)
    monkeypatch.setitem(scoped.source.PINS, "scale-2022/config.json", _hash(config))
    raw = _json(design)
    (operator / "wave10-design.json").write_bytes(raw)
    audit = {
        "schema_version": 1,
        "decision": "approved",
        "pass_sha256": _hash(passed.read_bytes()),
        "design_sha256": _hash(raw),
        "approved_codes": codes,
        "designers": ["plan15-wave10-design-a", "plan15-wave10-design-b"],
        "reviewer_id": "plan15-wave10-source-auditor",
    }
    for name, frame in (("manifest", manifest), ("references", references)):
        path = frozen / f"{name}.parquet"
        frame.write_parquet(path)
        pin = _hash(path.read_bytes())
        monkeypatch.setitem(scoped.source.PINS, f"scale-2022/{name}.parquet", pin)
        audit[f"{name}_sha256"] = pin
    raw = _json(audit)
    (operator / "wave10-design-audit.json").write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    return run, {"replay_sha256": _hash(approval), "audit_sha256": _hash(raw)}, codes


def test_wave10_initial_export_and_verified_reopen(scoped, wave10_inputs):
    import json

    run, pins, codes = wave10_inputs
    with pytest.raises(ValueError):
        scoped.dispatch_wave10(run, **pins, reopen=True)
    assert not (run / "wave10-initial").exists()
    receipt = scoped.dispatch_wave10(run, **pins)
    data = json.loads((receipt.parent / "dispatch.json").read_bytes())
    assert data["manifest_order"] == codes
    packet = json.loads((run / "replay-approval.json").read_bytes())
    parents = json.loads(receipt.read_bytes())["parents"]
    continuation = json.loads((run / "assembly/continuation.json").read_bytes())
    assert data["wave"] == 10 and data["round"] == 1
    assert (
        parents["continuation_sha256"] == packet["files"]["assembly/continuation.json"]
    )
    assert parents["opening_corpus_sha256"] == continuation["opening_corpus_sha256"]
    assert (
        parents["opening_selection_sha256"] == continuation["opening_selection_sha256"]
    )
    assert data["attempted"] == 2500
    assert data["run"] == str(run)
    assert data["plan_sha256"] == scoped.PLAN_SHA256
    assert scoped.dispatch_wave10(run, **pins, reopen=True) == receipt
    (receipt.parent / f"{codes[-1]}.jsonl").write_bytes(b"wrong batch")
    for reopen in (True, False):
        with pytest.raises(ValueError):
            scoped.dispatch_wave10(run, **pins, reopen=reopen)
    assert not (run / "hold").exists()


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "target",
    [
        "hold",
        "comparison",
        "assembly/continuation.json",
        "qualification/report.json",
        "scoped-pass/status.json",
        "replay-approval.json",
        "operator/wave10-design.json",
        "operator/wave10-design-audit.json",
        "manifest.parquet",
        "references.parquet",
        "config.json",
        "replay_substitute",
        "substitute",
    ],
)
def test_wave10_drift_blocks_export_and_reopen(scoped, wave10_inputs, cached, target):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, codes = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)
    if target == "hold":
        (run / "hold").mkdir()
    elif target == "comparison":
        path = run / "qualification/comparison.json"
        comparison = json.loads(path.read_bytes())
        comparison["augmented"]["match_counts"]["test"]["exact"] = 1
        path.write_bytes(_json(comparison))
    elif target == "replay_substitute":
        path = run / "replay-approval.json"
        path.write_bytes(b"{}")
        pins["replay_sha256"] = _hash(path.read_bytes())
    elif target == "substitute":
        path = run / "operator/wave10-design.json"
        design = json.loads(path.read_bytes())
        design[codes[0]]["activities"]["a"] = "fabricate fictional spheres"
        path.write_bytes(_json(design))
        audit_path = run / "operator/wave10-design-audit.json"
        audit = json.loads(audit_path.read_bytes())
        audit["design_sha256"] = _hash(path.read_bytes())
        audit_path.write_bytes(_json(audit))
        pins["audit_sha256"] = _hash(audit_path.read_bytes())
    elif target.endswith(".parquet") or target == "config.json":
        (run.parent / "scale-2022" / target).write_bytes(b"replaced")
    else:
        (run / target).write_bytes(b"{}")
    with pytest.raises(ValueError):
        scoped.dispatch_wave10(run, **pins, reopen=cached)
    assert (run / "wave10-initial").exists() == cached
    assert (run / "hold").exists() == (
        target == "hold"
        or (not cached and target not in ("substitute", "replay_substitute"))
    )


def test_wave10_rejects_path_alias_without_holding_run(scoped, wave10_inputs):
    run, pins, _ = wave10_inputs
    alias = run.parent / "alias"
    alias.symlink_to(run.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="location"):
        scoped.dispatch_wave10(alias / run.name, **pins)
    assert not (run / "hold").exists()


def test_wave10_requires_independent_source_audit_even_with_pin(
    scoped, wave10_inputs, monkeypatch
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, _ = wave10_inputs
    path = run / "operator/wave10-design-audit.json"
    audit = json.loads(path.read_bytes())
    audit["designers"] = [" PLAN15-WAVE10-SOURCE-AUDITOR "]
    raw = _json(audit)
    path.write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    pins["audit_sha256"] = _hash(raw)
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave10(run, **pins)
    assert not (run / "wave10-initial").exists()


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "auditor", ["alternate-auditor", " PLAN15-INDEPENDENT-REPLAY-REVIEWER "]
)
def test_wave10_reserved_auditor(scoped, wave10_inputs, monkeypatch, cached, auditor):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run, pins, _ = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)
    path = run / "operator/wave10-design-audit.json"
    audit = json.loads(path.read_bytes())
    audit["reviewer_id"] = auditor
    raw = _json(audit)
    path.write_bytes(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", _hash(raw))
    pins["audit_sha256"] = _hash(raw)
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave10(run, **pins, reopen=cached)
    assert (run / "wave10-initial").exists() == cached


def test_failed_qualification_rerun_preserves_sealed_export(
    scoped, wave10_inputs, qualified_stop
):
    run, pins, _ = wave10_inputs
    stop, _, approval = qualified_stop
    receipt = scoped.dispatch_wave10(run, **pins)
    original = receipt.read_bytes()
    with pytest.raises(ValueError):
        scoped.qualify_survivors(stop, b"stale selection", {}, run)
    assert not (run / "hold").exists()
    scoped.scoped_pass(stop, run, approval, existing_only=True)
    assert scoped.dispatch_wave10(run, **pins, reopen=True).read_bytes() == original


@pytest.mark.parametrize("arm", ["baseline", "augmented"])
@pytest.mark.parametrize("role", ["validation", "test"])
@pytest.mark.parametrize("kind", ["exact", "near_duplicate"])
@pytest.mark.parametrize("cached", [False, True])
def test_wave10_comparison_counts(scoped, wave10_inputs, arm, role, kind, cached):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _json

    run, pins, _ = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)
    path = run / "qualification/comparison.json"
    evidence = json.loads(path.read_bytes())
    evidence[arm]["match_counts"][role][kind] = 1
    path.write_bytes(_json(evidence))
    with pytest.raises(ValueError):
        scoped.dispatch_wave10(run, **pins, reopen=cached)


def test_wave10_missing_payload_and_ordinary_execution(scoped, wave10_inputs):
    run, pins, codes = wave10_inputs
    ordinary = run.parent / scoped.source.RUN
    ordinary.mkdir()
    with pytest.raises(ValueError, match="location"):
        scoped.dispatch_wave10(ordinary, **pins)
    receipt = scoped.dispatch_wave10(run, **pins)
    (receipt.parent / f"{codes[0]}.jsonl").unlink()
    with pytest.raises(ValueError):
        scoped.dispatch_wave10(run, **pins, reopen=True)
    assert not (run / "hold").exists()


@pytest.mark.parametrize("missing", [True, False])
def test_wave10_authenticates_each_sealed_payload(scoped, wave10_inputs, missing):
    run, pins, codes = wave10_inputs
    receipt = scoped.dispatch_wave10(run, **pins)
    files = sorted(receipt.parent.iterdir())
    assert {p.name for p in files} == {
        "receipt.json",
        "design.json",
        "slots.json",
        "dispatch.json",
        *(f"{code}.jsonl" for code in codes),
    }
    for path in files:
        original = path.read_bytes()
        if missing:
            path.unlink()
        else:
            path.write_bytes(b"changed")
        with pytest.raises(ValueError):
            scoped.dispatch_wave10(run, **pins, reopen=True)
        path.write_bytes(original)
    assert scoped.dispatch_wave10(run, **pins, reopen=True) == receipt


@pytest.mark.parametrize("cached", [True, False])
def test_wave10_cold_checks_current_upstream(
    scoped, wave10_inputs, monkeypatch, cached
):
    run, pins, _ = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)

    def reject(root):
        assert root == run.parent
        raise ValueError("Changed receipt")

    monkeypatch.setattr(scoped.source, "verify_wave9_stop", reject)
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave10(run, **pins, reopen=cached)
    assert (run / "hold").exists() == (not cached)


@pytest.mark.parametrize("cached", [False, True])
def test_wave10_requires_approved_plan(scoped, wave10_inputs, monkeypatch, cached):
    run, pins, _ = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)
    wrong = run / "changed-plan.md"
    wrong.write_bytes(b"modified")
    monkeypatch.setattr(scoped, "PLAN", wrong)
    with pytest.raises(ValueError):
        scoped.dispatch_wave10(run, **pins, reopen=cached)
    assert not (run / "hold").exists()


@pytest.mark.parametrize("cached", [True, False])
@pytest.mark.parametrize(
    "field", ["approved_codes", "pass_sha256", "designers", "canonical"]
)
def test_wave10_rejects_inconsistent_pinned_audit(
    scoped, wave10_inputs, monkeypatch, field, cached
):
    import json

    run, pins, _ = wave10_inputs
    if cached:
        scoped.dispatch_wave10(run, **pins)
    path = run / "operator/wave10-design-audit.json"
    audit = json.loads(path.read_bytes())
    if field == "approved_codes":
        audit[field].reverse()
    elif field == "designers":
        audit[field][0] = " PLAN15-INDEPENDENT-REPLAY-REVIEWER "
    elif field == "pass_sha256":
        audit[field] = "0" * 64
    raw = scoped._json(audit)
    if field == "canonical":
        raw += b" "
    path.write_bytes(raw)
    pins["audit_sha256"] = scoped._hash(raw)
    monkeypatch.setattr(scoped, "DESIGN_AUDIT_SHA256", pins["audit_sha256"])
    with pytest.raises(ValueError, match="held"):
        scoped.dispatch_wave10(run, **pins, reopen=cached)


@pytest.mark.parametrize("stage", ["independent_replay", "scoped_pass"])
def test_wave9_stale_pinned_request_never_authorizes_release(
    scoped, qualified_stop, monkeypatch, stage
):
    from unittest.mock import Mock

    stop, run, approval = qualified_stop
    stop.assembly = run / "held"
    request_receipt = f"{scoped.source.RUN}/requests/w009-r2-repair/receipt.json"
    request = run.parent / request_receipt
    request.parent.mkdir(parents=True)
    expected = b"signed fixture"
    monkeypatch.setattr(
        scoped.source,
        "PINS",
        {
            request_receipt: scoped._hash(expected),
            **{k: v for k, v in scoped.source.PINS.items() if k != request_receipt},
        },
    )
    request.write_bytes(b"changed fixture")
    cold = Mock(wraps=scoped.source.verify_wave9_stop)

    monkeypatch.setattr(scoped.source, "verify_wave9_stop", cold)
    monkeypatch.setattr(scoped, "REPLAY_SHA256", scoped._hash(approval))
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(run))
    worker = Mock()
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", worker)
    with pytest.raises(ValueError, match="held"):
        if stage == "scoped_pass":
            scoped.scoped_pass(stop, run, approval)
        else:
            scoped.independent_replay(stop, run, scoped.REPLAY_REVIEWER)
    cold.assert_called_once_with(run.parent)
    worker.assert_not_called()
    assert (run / "hold/status.json").is_file()
    assert not (run / "scoped-pass").exists()
