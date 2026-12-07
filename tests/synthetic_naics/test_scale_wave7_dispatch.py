"""Plan 12 dispatch refuses to open without external approvals."""

import pytest

from labor_market_embeddings.synthetic_naics import scale_wave7_dispatch as dispatch


def test_initial_only(tmp_path):
    ledger = dispatch.Wave7Dispatch(tmp_path)
    with pytest.raises(ValueError, match="initial"):
        ledger.requests(7, 2, "repair", {})


@pytest.fixture
def release_inputs(tmp_path, monkeypatch):
    import json
    from contextlib import contextmanager
    from types import SimpleNamespace

    import polars as pl
    from test_scale_ledger import plan
    from test_scale_release import checked, example

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    run = tmp_path / dispatch.cohort.RUN_NAME
    operator = run / "operator"
    release = run / dispatch.RELEASE
    proposal = release / "proposal"
    proposal.mkdir(parents=True)
    for dirname in (dispatch.cohort.prior.RUN_NAME, dispatch.cohort.prior.PARENT_NAME):
        (tmp_path / dirname).mkdir()
    child = run / "cohort"
    child.mkdir()
    codes = [f"110{i:03}" for i in reversed(range(100))]
    refs = pl.DataFrame(
        {
            "code": codes,
            "text": [f"Fictional activity for {code}" for code in codes],
            "kind": "definition",
            "locator": codes,
        }
    )
    manifest = pl.DataFrame({"code": codes, "sector_code": "11", "wave": 7})
    design = {c: plan(c, codes[(i + 1) % 100]) for i, c in enumerate(codes)}
    frozen = tmp_path / "scale-2022"
    frozen.mkdir()
    for name, frame in (("manifest", manifest), ("references", refs)):
        path = frozen / f"{name}.parquet"
        frame.write_parquet(path)
        monkeypatch.setattr(
            dispatch.scale_wave5, f"{name.upper()}_SHA", _hash(path.read_bytes())
        )
    prior_root = tmp_path / dispatch.cohort.prior.RUN_NAME
    old = SimpleNamespace(
        root=prior_root / "cohort", cohort=dispatch.cohort.prior.COHORT
    )

    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_json(value))
        return _hash(path.read_bytes())

    locked = {}
    for stage, filename, field, actor in (
        ("locked-primary", "judgments.jsonl", "reviewer_id", "old-primary"),
        ("locked-secondary", "judgments.jsonl", "reviewer_id", "old-secondary"),
        ("review-labels", "resolutions.jsonl", "resolver_id", "old-resolver"),
    ):
        node = old.root / stage / old.cohort
        node.mkdir(parents=True)
        raw = (json.dumps({field: actor}) + "\n").encode()
        (node / filename).write_bytes(raw)
        locked[f"{stage}/{old.cohort}/receipt.json"] = write(
            node / "receipt.json", {"files": {filename: _hash(raw)}}
        )
    activity = old.root / dispatch.cohort.prior.ACTIVITY
    decisions = write(activity / "decisions.json", {"auditor_id": "old-auditor"})
    activity_sha = write(
        activity / "receipt.json",
        {"review_evidence": locked, "files": {"decisions.json": decisions}},
    )
    report_sha = write(
        prior_root / "operator/held-proposal/report.json",
        {"activity_sha256": activity_sha},
    )
    hold_sha = write(
        prior_root / "operator/hold-replay.json",
        {"proposal_files": {"report.json": report_sha}},
    )
    monkeypatch.setattr(dispatch.cohort, "HOLD_SHA", hold_sha)
    current = SimpleNamespace(
        plan11=old,
        root=child,
        parent=SimpleNamespace(config=json.loads(scale_cli.SCALE_CONFIG.read_bytes())),
        references=refs,
        manifest=manifest,
        prepare_sha256=_hash(b"prepare"),
        request_digest=_hash(b"request"),
        source_actors=set(),
    )
    corpus = pl.DataFrame([example("110001", 1)])
    report = {
        "decision": "pending_comparison",
        "precomparison_pass": True,
        "selection_pass": True,
        "historical_wave_rates": {},
        "activity_sha256": _hash(b"activity"),
    }

    @contextmanager
    def source(path):
        assert path == child
        yield current

    monkeypatch.setattr(dispatch.cohort, "verified_cohort", source)
    monkeypatch.setattr(
        dispatch.qualification,
        "_reviewed_selection",
        lambda _: (corpus, report, None, "activity"),
    )
    monkeypatch.setattr(
        dispatch.scale_wave5, "_activity_actors", lambda *a, **kw: {"primary"}
    )
    payloads = dispatch.qualification._proposal_payloads(current, corpus, report)
    for name, raw in payloads.items():
        (proposal / name).write_bytes(raw)
    counts = checked(json.loads(payloads["comparison-template.json"]))
    (release / "comparison.json").write_bytes(_json(counts))
    cold = _json(
        {
            "schema_version": 1,
            "decision": "pass",
            "reviewer_id": "cold",
            "checks": dict.fromkeys(
                dispatch.scale_wave6_requalification_release.COLD_CHECKS, True
            ),
            "proposal_files": {k: _hash(v) for k, v in payloads.items()},
            "assembly_sha256": _hash(payloads["identity.json"]),
            "comparison_sha256": _hash(_json(counts)),
        }
    )
    (release / "cold-review.json").write_bytes(cold)
    monkeypatch.setattr(dispatch, "REPLAY_SHA256", _hash(cold))
    passed = _json(dispatch.verified_pass(current))
    (release / "pass.json").write_bytes(passed)
    (operator / "wave7-design.json").write_bytes(_json(design))
    audit = _json(
        {
            "schema_version": 1,
            "decision": "approved",
            "reviewer_id": "auditor",
            "designers": ["designer"],
            "pass_sha256": _hash(passed),
            "design_sha256": _hash(_json(design)),
            "manifest_sha256": dispatch.scale_wave5.MANIFEST_SHA,
            "references_sha256": dispatch.scale_wave5.REFERENCES_SHA,
            "approved_codes": codes,
        }
    )
    (operator / "wave7-design-audit.json").write_bytes(audit)
    monkeypatch.setattr(dispatch, "DESIGN_AUDIT_SHA256", _hash(audit))
    return scale_cli.open_ledger(run / "dispatch"), design, codes


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "change", ["replay", "design", "manifest", "references", "counts", "hold"]
)
def test_modified_evidence_blocks_initial_requests(release_inputs, cached, change):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _json
    from labor_market_embeddings.synthetic_naics.scale_wave6_slot16_operator import (
        HOLD_FILE,
    )

    ledger, design, codes = release_inputs
    root = ledger.root.parent
    release = root / dispatch.RELEASE
    if cached:
        ledger.requests(*dispatch.INITIAL, design)
    if change == "replay":
        path = release / "cold-review.json"
        path.write_bytes(
            _json(
                {
                    **json.loads(path.read_bytes()),
                    "reviewer_id": "another-independent-reviewer",
                }
            )
        )
    elif change == "design":
        design[codes[0]]["prompt_guidance"] = "Changed fictional guidance."
        (root / "operator/wave7-design.json").write_bytes(_json(design))
    elif change in ("manifest", "references"):
        path = root.parent / f"scale-2022/{change}.parquet"
        path.write_bytes(path.read_bytes() + b"changed")
    elif change == "counts":
        path = release / "comparison.json"
        counts = json.loads(path.read_bytes())
        counts["augmented"]["status"] = "issue"
        counts["augmented"]["match_counts"]["test"]["near_duplicate"] = 1
        path.write_bytes(_json(counts))
    else:
        (root / "operator" / HOLD_FILE).write_bytes(b"{}")
    with pytest.raises(ValueError):
        ledger.requests(*dispatch.INITIAL, design)
    if cached:
        with pytest.raises(ValueError):
            ledger.read_requests(*dispatch.INITIAL)
    assert (ledger.root / dispatch.KEY).exists() == cached


def test_manifest_order_and_identical_cached_requests(release_inputs):
    ledger, design, codes = release_inputs
    receipt = ledger.requests(*dispatch.INITIAL, design)
    assert receipt["manifest_order"] == codes
    assert len(receipt["batches"]) == 100
    assert receipt["attempted"] == 2500
    before = {p.name: p.read_bytes() for p in (ledger.root / dispatch.KEY).iterdir()}
    assert len(before) == 103
    reopened = dispatch.Wave7Dispatch(ledger.root)
    assert reopened.requests(*dispatch.INITIAL, design) == receipt
    assert reopened.read_requests(*dispatch.INITIAL)[2] == receipt
    assert {
        p.name: p.read_bytes() for p in (ledger.root / dispatch.KEY).iterdir()
    } == before


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "actor", ["old-primary", "old-secondary", "old-resolver", "old-auditor"]
)
def test_cold_reviewer_cannot_review_own_plan11_evidence(
    release_inputs, monkeypatch, cached, actor
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash, _json

    ledger, design, _ = release_inputs
    if cached:
        ledger.requests(*dispatch.INITIAL, design)
    path = ledger.root.parent / dispatch.RELEASE / "cold-review.json"
    signed = {**json.loads(path.read_bytes()), "reviewer_id": "  " + actor.upper()}
    raw = _json(signed)
    path.write_bytes(raw)
    monkeypatch.setattr(dispatch, "REPLAY_SHA256", _hash(raw))
    with pytest.raises(ValueError, match="independent reviewer"):
        ledger.requests(*dispatch.INITIAL, design)
    assert (ledger.root / dispatch.KEY).exists() == cached


def test_relative_run_dir_cli_fresh_and_cached(release_inputs, monkeypatch, capsys):
    from labor_market_embeddings.synthetic_naics import scale_cli

    ledger, _, _ = release_inputs
    monkeypatch.chdir(ledger.root.parent.parent)
    relative = ledger.root.relative_to(ledger.root.parent.parent)
    args = [
        "requests",
        "--run-dir",
        str(relative),
        "--wave",
        "7",
        "--round",
        "1",
        "--tranche",
        "initial",
        "--design",
        str(relative.parent / "operator/wave7-design.json"),
    ]
    scale_cli.main(args)
    fresh = capsys.readouterr().out
    scale_cli.main(args)
    assert capsys.readouterr().out == fresh
