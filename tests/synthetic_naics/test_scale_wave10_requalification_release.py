"""Exercise scoped Wave 10 release and replay failures with fictional evidence."""

import importlib
import json
import shutil
from dataclasses import replace
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release, scale_review
from labor_market_embeddings.synthetic_naics import (
    scale_wave10_requalification as source,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json


@pytest.fixture
def release():
    try:
        return importlib.import_module(
            "labor_market_embeddings.synthetic_naics.scale_wave10_requalification_release"
        )
    except ModuleNotFoundError as error:
        pytest.fail(f"Wave 10 release interface unavailable: {error}")


@pytest.fixture
def scope(tmp_path, monkeypatch, release):
    code = source.TARGET_CODE
    digest = "a" * 64
    rows = [
        {
            "example_id": eid,
            "code": code,
            "description": text,
            "format": scale_release.SLOT_FORMAT[slot],
            "slot": slot,
            "activity_id": f"activity_{slot}",
            "source_locators": ["fictional"],
            "alternative_code": None,
            "distinguishing_fact": None,
            "prompt_revision": "fixture",
            "model_version": "fixture",
            "generation_config": '{"generator_id":"fixture-generator"}',
            "batch_sha256": digest,
            "judgment_sha256": digest,
            "activity_sha256": digest,
            "provenance": "synthetic",
        }
        for eid, slot, text in (
            ("incumbent", 1, "Loads parts onto circuit boards."),
            ("displaceable", 10, "Populates digital control boards."),
        )
    ]
    corpus = pl.DataFrame(rows, schema=scale_release.CORPUS_SCHEMA)
    attempts = corpus.with_columns(
        pl.lit(True).alias("active"),
        pl.lit(True).alias("mechanically_eligible"),
        pl.col("description")
        .map_elements(source.normalize, return_dtype=pl.String)
        .alias("normalized_text"),
    )
    held_coverage = {
        "confirmed_activity_ids": ["activity_1", "activity_10"],
        "passes": False,
        "scope_exception": None,
    }
    gaps = [
        {"code": code, "slot": slot}
        for slot in scale_release.SLOT_FORMAT
        if slot not in (1, 10)
    ]
    summary = {
        "wave": 10,
        "decision": "stop",
        "sequence": source.TERMINAL_SEQUENCE,
        "activity_coverage": {code: held_coverage},
        "pending_semantic_codes": [code],
        "exhausted_semantic_codes": [code],
        "deferred_semantic_codes": [],
        "unrepairable_semantic_codes": [],
        "recurring_pairs": [],
        "failed_rate_waves": [],
        "first_round": {"passes": True},
        "wave_rates": {"10": {"passes": True}},
        "quota_deficits": gaps,
        "repairs": [],
    }
    manifest = pl.DataFrame({"code": [code], "wave": [10]})
    old_report = scale_release.coverage_report(corpus, manifest, [summary], None)
    old_report.update(
        counts={
            "attempted": 2,
            "generated": 2,
            "screened": 2,
            "mechanically_eligible": 2,
            "reviewed": 2,
            "reconciled": 2,
            "secondary_reviews": 1,
            "retry_attempts": 0,
            "admitted": 2,
        },
        review_outcomes={"exact": 2},
    )
    protection = {
        "protected_ids": ["incumbent"],
        "predecessor_ids": ["incumbent"],
        "opened_codes": [code],
        "boundary_groups": [],
        "required_activity_counts": {},
    }
    stop = SimpleNamespace(
        artifact_root=tmp_path,
        ledger=SimpleNamespace(
            opening=SimpleNamespace(fresh_reviews=set()), _passed=set()
        ),
        attempts=attempts,
        corpus=corpus,
        manifest=manifest,
        report=old_report,
        summary=summary,
        review_history=scale_review.ReviewHistory(),
        protection=protection,
        protected_ids=frozenset(protection["protected_ids"]),
    )
    run = tmp_path / source.RUN_NAME
    run.mkdir()
    crosswalk = tuple(
        {
            "example_id": row["example_id"],
            "operation_id": source.COMPONENT_LOADING,
            "canonical_row_sha256": _hash(_json(row)),
        }
        for row in rows
    )
    decision = source.ScopeDecision(
        "scope_exception",
        digest,
        digest,
        {"reviewer_id": "fixture-source", "witness_ids": ["incumbent"]},
        {"auditor_id": "fixture-auditor"},
        crosswalk,
        None,
        None,
    )
    evidence = source.TargetEvidence(
        decision,
        "pass",
        0,
        crosswalk,
        run / source.TARGET_QUALIFICATION / "receipt.json",
        digest,
    )
    monkeypatch.setattr(release, "_authenticate_stop", lambda _: None)
    monkeypatch.setattr(source, "verify_wave10_stop", lambda _: stop)
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: decision)
    monkeypatch.setattr(source, "_qualify_target", lambda *_, **__: evidence)
    monkeypatch.setattr(source, "ATTEMPT_COUNT", 2)
    monkeypatch.setattr(source, "OPENED_COUNT", 1)
    monkeypatch.setattr(source, "OPENED_GAPS", len(gaps))
    monkeypatch.setattr(source, "UNOPENED_SLOTS", 0)
    monkeypatch.setattr(source, "ADMITTED_COUNT", 2)
    monkeypatch.setattr(source, "RECURRING_PAIR_COUNT", 0)
    monkeypatch.setattr(release, "_ordinary_review_roles", lambda _: set())

    def isolated_comparison(directory, output):
        raw = json.loads((directory / "comparison-template.json").read_bytes())
        for arm in ("baseline", "augmented"):
            raw[arm].update(
                status="clear",
                role_counts=scale_release.ROLE_COUNTS,
                match_counts={
                    role: {"exact": 0, "near_duplicate": 0}
                    for role in scale_release.ROLE_COUNTS
                },
            )
        output.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", isolated_comparison)
    return stop, run, evidence


def test_exception_preserves_selection_and_requires_a_pinned_approval(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    qualification = release.qualify_selection(stop, run, evidence)
    assert qualification == run / "qualification/receipt.json"
    assert pl.read_parquet(run / "assembly/corpus.parquet").equals(stop.corpus)
    continuation = json.loads((run / "assembly/continuation.json").read_bytes())
    assert continuation["attempt_count"] == 2
    assert continuation["attempt_history_sha256"] == source.PINS[source.SCREEN_PATH]

    approval = _json(release.independent_replay(stop, run, release.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    with pytest.raises(ValueError, match="untrusted"):
        release.scoped_pass(stop, run, approval)
    monkeypatch.setattr(release, "REPLAY_SHA256", _hash(approval))
    with pytest.raises(ValueError, match="untrusted"):
        release.scoped_pass(stop, run, approval + b" ")
    assert not (run / "scoped-pass").exists()
    assert release.scoped_pass(stop, run, approval).is_file()


@pytest.mark.parametrize("changed", ["corpus", "attempt", "pairs", "witness"])
def test_incomplete_cumulative_evidence_cannot_pass(scope, release, changed):
    stop, run, evidence = scope
    if changed == "corpus":
        stop.corpus = stop.corpus.with_columns(pl.lit("changed").alias("description"))
    elif changed == "attempt":
        stop.attempts = stop.attempts.head(1)
    elif changed == "pairs":
        stop.summary["recurring_pairs"] = [{"status": "open"}]
    else:
        stop.protection["predecessor_ids"] = ["missing"]

    with pytest.raises(ValueError):
        release.qualify_selection(stop, run, evidence)
    assert not (run / "qualification").exists()


def test_pass_requires_authenticated_scope_receipt(scope, release):
    stop, run, evidence = scope
    with pytest.raises(ValueError, match="target evidence"):
        release.qualify_selection(stop, run, replace(evidence, request_count=1))
    assert not (run / "qualification").exists()


@pytest.mark.parametrize("changed", ["stale", "nonzero", "survivor"])
def test_replay_rejects_changed_artifacts_without_publishing(scope, release, changed):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    comparison = run / "qualification/comparison.json"
    if changed == "survivor":
        (run / "assembly/candidates.jsonl").write_bytes(b"foreign wire")
    else:
        raw = json.loads(comparison.read_bytes())
        if changed == "stale":
            raw["assembly_sha256"] = "1" * 64
        else:
            raw["augmented"]["match_counts"]["test"]["exact"] = 1
            raw["augmented"]["status"] = "issue"
        comparison.write_bytes(_json(raw))

    with pytest.raises(ValueError):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)
    assert not (run / "scoped-pass").exists()


def test_fresh_nonzero_comparison_seals_only_aggregate_counts(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    compare = release._repeat_comparison

    def nonzero(directory, path):
        compare(directory, path)
        raw = json.loads(path.read_bytes())
        raw["baseline"]["match_counts"]["validation"]["near_duplicate"] = 1
        raw["baseline"]["status"] = "issue"
        path.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", nonzero)

    with pytest.raises(ValueError, match="Census comparison held"):
        release.qualify_selection(stop, run, evidence)
    counts = json.loads((run / "comparison-hold/counts.json").read_bytes())
    assert counts["baseline"]["validation"]["near_duplicate"] == 1
    assert not (run / "qualification").exists()

    monkeypatch.setattr(release, "_repeat_comparison", compare)
    with pytest.raises(ValueError, match="Census comparison held"):
        release.qualify_selection(stop, run, evidence)


def test_replacement_changes_one_same_slot_and_keeps_displaced_attempt(
    scope, release, monkeypatch
):
    stop, run, existing = scope
    decision = replace(
        existing.decision,
        disposition="second_activity",
        source={
            **existing.decision.source,
            "second_activity": {"id": "fictional_second_operation"},
        },
        slot=10,
        incumbent_id="displaceable",
    )
    before = stop.attempts.row(1, named=True)
    text = "Fictional evidence for the independently confirmed second operation."
    attempt = {
        **before,
        "example_id": "replacement",
        "description": text,
        "normalized_text": source.normalize(text),
        "activity_id": decision.source["second_activity"]["id"],
        "wave": 10,
        "round": 3,
        "tranche": "plan16-requalification",
    }
    seq = source.TERMINAL_SEQUENCE + 1
    judgment = {
        "review_id": "scoped-primary",
        "example_id": attempt["example_id"],
        "needs_second_review": True,
        "second_review_id": "scoped-secondary",
        "assigned_code": source.TARGET_CODE,
        "outcome": "exact",
        "description_sha256": _hash(text.encode()),
        "judgment_sha256": "b" * 64,
        "independent_exact": True,
        "sequence": seq,
        "generated_sequence": seq,
        "dispatch_review_sequence": seq - 1,
    }
    evidence = replace(
        existing,
        decision=decision,
        request_count=1,
        attempt=attempt,
        judgment=judgment,
        displaced_id=decision.incumbent_id,
    )
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: decision)
    monkeypatch.setattr(source, "_qualify_target", lambda *_, **__: evidence)
    release.qualify_selection(stop, run, evidence)

    assembly = run / "assembly"
    selected = pl.read_parquet(assembly / "corpus.parquet")
    assert selected["example_id"].to_list() == ["incumbent", "replacement"]
    assert selected.row(0, named=True) == stop.corpus.row(0, named=True)
    assert selected["slot"].to_list() == [1, 10]
    assert stop.attempts.row(1, named=True) == before
    excluded = json.loads((assembly / "selection-exclusion.json").read_bytes())
    assert excluded["eligible_for_future_selection"] is False
    assert excluded["displaced_row"] == stop.corpus.row(1, named=True)
    continuation = json.loads((assembly / "continuation.json").read_bytes())
    assert continuation["attempt_count"] == 3
    assert continuation["scoped_attempt_sha256"] == _hash(_json(attempt))
    assert continuation["selection_exclusion_sha256"] == _hash(_json(excluded))


def test_replay_requires_independence_from_scope_signers(scope, release, monkeypatch):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    overlapped = replace(
        evidence.decision,
        source={
            **evidence.decision.source,
            "reviewer_id": release.REPLAY_REVIEWER.upper(),
        },
    )
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: overlapped)
    monkeypatch.setattr(
        source,
        "_qualify_target",
        lambda *_, **__: replace(evidence, decision=overlapped),
    )

    with pytest.raises(ValueError, match="overlaps"):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)

    assert not (run / "scoped-pass").exists()


def test_fresh_independent_nonzero_blocks_an_existing_approval(
    scope, release, monkeypatch
):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    approval = _json(release.independent_replay(stop, run, release.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(approval)
    monkeypatch.setattr(release, "REPLAY_SHA256", _hash(approval))
    original = (run / "qualification/comparison.json").read_bytes()
    compare = release._repeat_comparison

    def nonzero(directory, path):
        compare(directory, path)
        raw = json.loads(path.read_bytes())
        raw["augmented"]["match_counts"]["test"]["exact"] = 1
        raw["augmented"]["status"] = "issue"
        path.write_bytes(_json(raw))

    monkeypatch.setattr(release, "_repeat_comparison", nonzero)
    with pytest.raises(ValueError, match="Census comparison held"):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)

    assert (run / "qualification/comparison.json").read_bytes() == original
    counts = json.loads((run / "comparison-hold/counts.json").read_bytes())
    assert counts["augmented"]["test"] == {"exact": 1, "near_duplicate": 0}
    with pytest.raises(ValueError, match="Census comparison held"):
        release.scoped_pass(stop, run, approval)
    assert not (run / "scoped-pass").exists()


@pytest.mark.parametrize("changed_outcome", [False, True])
def test_pair_replay_preserves_signed_repair_annotations(
    scope, release, monkeypatch, changed_outcome
):
    stop, _, evidence = scope
    code = source.TARGET_CODE
    other = "334412"
    incumbent = stop.attempts.row(0, named=True)
    witness = {
        **incumbent,
        "slot": 23,
        "round": 2,
        "format": "close_code",
        "alternative_code": other,
        "distinguishing_fact": "Components are installed on bare boards.",
    }
    misses = [
        {
            **incumbent,
            "example_id": f"miss-{i}",
            "description": text,
            "normalized_text": source.normalize(text),
            "active": False,
            "round": 1,
        }
        for i, text in enumerate(("Fabricates bare boards.", "Etches board traces."), 1)
    ]
    stop.attempts = pl.concat(
        [pl.DataFrame([witness]), stop.attempts.tail(1), pl.DataFrame(misses)],
        how="diagonal_relaxed",
    )
    stop.corpus = stop.attempts.head(2).select(scale_release.CORPUS_SCHEMA.keys())
    stop.review_history.judged = pl.DataFrame(
        [
            {
                "example_id": row["example_id"],
                "review_id": review_id,
                "needs_second_review": exact,
                "second_review_id": "witness-second" if exact else None,
                "assigned_code": code if exact else other,
                "outcome": "exact" if exact else "different_code",
                "description_sha256": _hash(row["description"].encode()),
                "judgment_sha256": "a" * 64,
                "independent_exact": exact,
                "sequence": i,
                "generated_sequence": i,
                "dispatch_review_sequence": i - 1,
            }
            for i, (row, review_id, exact) in enumerate(
                [
                    (misses[0], "wrong-1", False),
                    (misses[1], "wrong-2", False),
                    (witness, "witness-review", True),
                ],
                1,
            )
        ],
        schema=scale_review.JUDGED_SCHEMA,
    )
    stop.review_history.activities = pl.DataFrame(
        {"boundary_review_ids": [["witness-review"]]}
    )
    stop.ledger.opening.fresh_reviews.add("witness-review")
    pair = {
        "codes": [other, code],
        "affected_codes": [code],
        "wrong_review_ids": ["wrong-1", "wrong-2"],
        "latest_distinct_miss": 2,
        "distinct_descriptions": 3 if changed_outcome else 2,
        "resolution_review_ids": {code: ["witness-review"]},
        "status": "resolved",
        "boundaries": {code: {"alternative_code": other}},
        "corrective_action": "Keep the independently reviewed close-code witness.",
        "unverified_boundaries": {},
    }
    stop.summary["recurring_pairs"] = [pair]
    stop.summary["quota_deficits"] = [
        {"code": code, "slot": slot}
        for slot in scale_release.SLOT_FORMAT
        if slot not in (10, 23)
    ]
    monkeypatch.setattr(source, "ATTEMPT_COUNT", 4)
    monkeypatch.setattr(source, "RECURRING_PAIR_COUNT", 1)

    if changed_outcome:
        with pytest.raises(ValueError, match="Global review history changed"):
            release._qualify_history(stop, stop.corpus, evidence)
    else:
        _, summary = release._qualify_history(stop, stop.corpus, evidence)
        assert summary["recurring_pairs"] == [pair]
        assert summary["resolution_examples"] == {"witness-review": "incumbent"}


@pytest.mark.parametrize(
    "participant", ["plan16-task3-implementer", "plan16-live-operator"]
)
def test_replay_rejects_live_operator_or_implementer_even_if_configured(
    scope, release, monkeypatch, participant
):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    monkeypatch.setattr(release, "REPLAY_REVIEWER", participant)

    with pytest.raises(ValueError, match="independent replay reviewer"):
        release.independent_replay(stop, run, participant)


def _seal_ordinary_inputs(root, pins, screened):
    def seal(node, stage, files, parents, **metadata):
        path = root / node
        path.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (path / name).write_bytes(data)
        receipt = _json(
            {
                "stage": stage,
                "files": {name: _hash(data) for name, data in files.items()},
                "parents": parents,
                **metadata,
            }
        )
        (path / "receipt.json").write_bytes(receipt)
        key = f"{node}/receipt.json"
        if key in pins:
            pins[key] = _hash(receipt)
        return _hash(receipt)

    predecessor = str(source.PLAN15_PASS).split("/")[0]
    pass_stage = f"{predecessor}/scoped-pass"
    assembly_pin = seal(
        f"{predecessor}/assembly", "assembly", {"corpus.parquet": b"corpus"}, {}
    )
    qualification_pin = seal(
        f"{predecessor}/qualification",
        "qualification",
        {"report.json": b"report"},
        {"assembly": assembly_pin},
    )
    replay = b"fictional independently approved predecessor"
    (root / predecessor / "replay-approval.json").write_bytes(replay)
    prior_qualification = seal(
        pass_stage,
        "scoped-pass",
        {"status.json": b"pass"},
        {"qualification": qualification_pin, "replay": _hash(replay)},
    )
    opening = root / source.RUN / source.execution.OPENING_PROOF
    opening.parent.mkdir(parents=True)
    opening.write_bytes((root / source.PLAN15_PASS).read_bytes())
    preparation = _json(
        {"files": {source.execution.OPENING_PROOF: prior_qualification}}
    )
    (root / source.RUN / "receipt.json").write_bytes(preparation)
    prepare_pin = _hash(preparation)
    for node, stage in (
        (source.ASSEMBLY_PATH, "assemblies"),
        (source.RELEASE_PATH, "releases"),
    ):
        payloads = {
            name.removeprefix(f"{node}/"): _json({"fictional_anchor": name})
            for name in pins
            if name.startswith(f"{node}/") and not name.endswith("/receipt.json")
        }
        seal(node, stage, payloads, {})
        for name, data in payloads.items():
            pins[f"{node}/{name}"] = _hash(data)

    prior_screens = {}
    review_chain = {
        "review-primary": (),
        "review-secondary": (),
        "review-keys": ("review-primary", "review-secondary"),
        "locked-primary": ("review-primary",),
        "locked-secondary": ("review-secondary",),
        "review-disagreements": ("review-keys", "locked-primary", "locked-secondary"),
        "review-labels": ("review-disagreements",),
        "qualifications": ("review-labels",),
    }
    for index, name in enumerate(source.HELD_TRANCHES):
        request = f"requests/{name}"
        response = f"responses/{name}.334418"
        screen = f"screens/{name}"
        requests_pin = seal(
            f"{source.RUN}/{request}",
            "requests" if index else "wave10-initial",
            {"334418.jsonl": b"fictional request\n"},
            prior_screens,
        )
        if index == 0:
            shutil.copytree(
                root / source.RUN / request,
                root / predecessor / source.execution.SOURCE_INITIAL,
            )
        responses_pin = seal(
            f"{source.RUN}/{response}",
            "responses",
            {"responses.jsonl": b"fictional response\n"},
            {request: requests_pin},
            prepare_sha256=prepare_pin,
        )
        screen_pin = seal(
            f"{source.RUN}/{screen}",
            "screens",
            {"screened.jsonl": screened},
            {**prior_screens, request: requests_pin, response: responses_pin},
            review_evidence={source.execution.OPENING_PROOF: pins[source.PLAN15_PASS]},
            prepare_sha256=prepare_pin,
        )
        prior_screens = {screen: screen_pin}
        stages = {}
        for stage, parents in review_chain.items():
            stages[stage] = seal(
                f"{source.RUN}/{stage}/{name}",
                stage,
                {
                    filename: b"fictional payload\n"
                    for filename in scale_review._FILES[stage]
                },
                {parent: stages[parent] for parent in parents},
                screen_sha256=screen_pin,
                prior_qualification=prior_qualification,
                prepare_sha256=prepare_pin,
            )
        prior_qualification = stages["qualifications"]
    pins[source.SCREEN_PATH] = _hash(screened)


@pytest.fixture
def wave11(scope, release, monkeypatch, tmp_path):
    from test_scale_ledger import plan

    from labor_market_embeddings.synthetic_naics import scale_cli

    stop, run, evidence = scope
    codes = [str(code) for code in range(110012, 110000, -1)]
    fresh = pl.DataFrame({"code": codes, "wave": [11] * 12})
    manifest = pl.concat([stop.manifest, fresh]).with_columns(
        pl.col("code").str.slice(0, 2).alias("sector_code")
    )
    refs = pl.DataFrame(
        {
            "code": manifest["code"],
            "text": [f"Fictional source for {code}." for code in manifest["code"]],
            "kind": ["definition"] * manifest.height,
            "locator": manifest["code"],
        }
    )
    config = scale_cli.SCALE_CONFIG.read_bytes()
    design = _json(
        {code: plan(code, codes[index - 1]) for index, code in enumerate(codes)}
    )
    plan_path = tmp_path / "approved-plan.md"
    plan_path.write_bytes(b"Fictional Plan 16")
    monkeypatch.setattr(release, "PLAN_PATH", plan_path, raising=False)
    monkeypatch.setattr(source, "PLAN_SHA256", _hash(plan_path.read_bytes()))
    pins = dict(source.PINS)
    prepared = tmp_path / "scale-2022"
    prepared.mkdir()
    prepared.joinpath("config.json").write_bytes(config)
    manifest.write_parquet(prepared / "manifest.parquet")
    refs.write_parquet(prepared / "references.parquet")
    for path in prepared.iterdir():
        pins[f"scale-2022/{path.name}"] = _hash(path.read_bytes())
    _seal_ordinary_inputs(tmp_path, pins, stop.attempts.write_ndjson().encode())
    for name in pins:
        path = tmp_path / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(_json({"fictional_anchor": name}))
            pins[name] = _hash(path.read_bytes())
    monkeypatch.setattr(source, "PINS", pins)
    monkeypatch.setattr(source, "UNOPENED_SLOTS", 300)
    stop.manifest = manifest

    inputs = run / source.SCOPE_INPUTS
    inputs.mkdir()
    decision = evidence.decision
    (inputs / "source.json").write_bytes(
        _json({**decision.source, "disposition": decision.disposition})
    )
    (inputs / "activity-audit.json").write_bytes(_json(decision.activity_audit))
    source_pin = _hash((inputs / "source.json").read_bytes())
    activity_pin = _hash((inputs / "activity-audit.json").read_bytes())
    monkeypatch.setattr(source, "SCOPE_SOURCE_SHA256", source_pin)
    monkeypatch.setattr(source, "SCOPE_ACTIVITY_SHA256", activity_pin)
    decision = replace(decision, source_sha256=source_pin, audit_sha256=activity_pin)
    target_sha = release._publish_node(
        run,
        source.TARGET_QUALIFICATION,
        {
            "outcome.json": _json(
                {
                    "schema_version": 1,
                    "code": source.TARGET_CODE,
                    "status": "pass",
                    "disposition": "scope_exception",
                    "reason": "scope_exception",
                    "request_count": 0,
                    "displaced_id": None,
                }
            ),
            "crosswalk.json": _json(evidence.crosswalk),
            "attempt.json": b"null\n",
            "judgment.json": b"null\n",
        },
        source._scope_parents(decision),
    )
    evidence = replace(evidence, decision=decision, receipt_sha256=target_sha)
    monkeypatch.setattr(source, "verify_scope_decision", lambda *_: decision)
    monkeypatch.setattr(source, "_qualify_target", lambda *_, **__: evidence)
    release.qualify_selection(stop, run, evidence)
    replay_bytes = _json(release.independent_replay(stop, run, release.REPLAY_REVIEWER))
    (run / "replay-approval.json").write_bytes(replay_bytes)
    replay_pin = _hash(replay_bytes)
    monkeypatch.setattr(release, "REPLAY_SHA256", replay_pin)
    passed = release.scoped_pass(stop, run, replay_bytes)
    pass_pin = _hash(passed.read_bytes())
    monkeypatch.setattr(release, "PASS_SHA256", pass_pin, raising=False)
    operator = run / "operator"
    operator.mkdir()
    operator.joinpath("wave11-design.json").write_bytes(design)
    audit = _json(
        {
            "schema_version": 1,
            "decision": "approved",
            "designers": ["plan16-wave11-design-a", "plan16-wave11-design-b"],
            "reviewer_id": "plan16-wave11-source-auditor",
            "approved_codes": codes,
            "run_dir": str(run),
            "design_sha256": _hash(design),
            "pass_sha256": pass_pin,
            "plan_sha256": source.PLAN_SHA256,
            "manifest_sha256": pins["scale-2022/manifest.parquet"],
            "references_sha256": pins["scale-2022/references.parquet"],
            "config_sha256": pins["scale-2022/config.json"],
        }
    )
    operator.joinpath("wave11-design-audit.json").write_bytes(audit)
    audit_pin = _hash(audit)
    monkeypatch.setattr(release, "DESIGN_AUDIT_SHA256", audit_pin, raising=False)
    return run, codes, {"replay_sha256": replay_pin, "audit_sha256": audit_pin}


def test_wave11_dispatch_uses_manifest_order_and_reopens_existing_bytes(
    wave11, release
):
    run, codes, approvals = wave11
    dispatch = getattr(release, "dispatch_wave11", None)
    assert callable(dispatch), "Wave 11 dispatch is unavailable"
    with pytest.raises((OSError, ValueError)):
        dispatch(run, **approvals, reopen=True)
    stage = run / "wave11-initial"
    assert not stage.exists()
    receipt = dispatch(run, **approvals)
    assert receipt == stage / "receipt.json"
    initial = {path.name: path.read_bytes() for path in stage.iterdir()}
    metadata = json.loads(initial["dispatch.json"])
    assert metadata["manifest_order"] == codes
    assert metadata["attempted"] == 300
    assert set(metadata["batches"].values()) == set(codes)
    for code in codes:
        rows = [json.loads(line) for line in initial[f"{code}.jsonl"].splitlines()]
        assert [(row["slot"], row["format"]) for row in rows] == list(
            scale_release.SLOT_FORMAT.items()
        )
    assert dispatch(run, **approvals, reopen=True) == receipt
    assert {path.name: path.read_bytes() for path in stage.iterdir()} == initial

    (stage / f"{codes[0]}.jsonl").write_bytes(b"changed request")
    with pytest.raises(ValueError, match="Digest mismatch"):
        dispatch(run, **approvals, reopen=True)


@pytest.mark.parametrize(
    "drift", ["replay-approval.json", "operator/wave11-design-audit.json"]
)
def test_wave11_rejects_changed_approval_even_with_matching_caller_digest(
    wave11, release, drift
):
    run, _, approvals = wave11
    file = run / drift
    changed = file.read_bytes() + b" "
    file.write_bytes(changed)
    approvals[
        "replay_sha256" if drift == "replay-approval.json" else "audit_sha256"
    ] = _hash(changed)
    with pytest.raises(ValueError, match="independently pinned"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


@pytest.mark.parametrize(
    "file", ["config.json", "manifest.parquet", "references.parquet"]
)
def test_wave11_checks_frozen_inputs(wave11, release, file):
    run, _, approvals = wave11
    root = run.parent / "scale-2022"
    path = root / file
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


def test_wave11_requires_scoped_pass(wave11, release):
    run, _, approvals = wave11
    (run / "scoped-pass").rename(run / "unissued")
    with pytest.raises((OSError, ValueError)):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


@pytest.mark.parametrize("arm", ["baseline", "augmented"])
@pytest.mark.parametrize("role", ["validation", "test"])
@pytest.mark.parametrize("match", ["exact", "near_duplicate"])
def test_wave11_rejects_each_nonzero_match_count(
    wave11, release, monkeypatch, arm, role, match
):
    run, _, approvals = wave11
    comparison_path = run / "qualification/comparison.json"
    comparison = json.loads(comparison_path.read_bytes())
    comparison[arm]["status"] = "issue"
    comparison[arm]["match_counts"][role][match] = 1
    changed = _json(comparison)
    comparison_path.write_bytes(changed)

    # Update the fictional trusted digests to exercise the comparison gate
    # independently of seal drift.
    qualification_path = run / "qualification/receipt.json"
    qualification = json.loads(qualification_path.read_bytes())
    qualification["files"]["comparison.json"] = _hash(changed)
    qualification_path.write_bytes(_json(qualification))
    replay_path = run / "replay-approval.json"
    replay = json.loads(replay_path.read_bytes())
    replay["files"]["qualification/comparison.json"] = _hash(changed)
    replay["files"]["qualification/receipt.json"] = _hash(
        qualification_path.read_bytes()
    )
    replay_path.write_bytes(_json(replay))
    approvals["replay_sha256"] = _hash(replay_path.read_bytes())
    monkeypatch.setattr(release, "REPLAY_SHA256", approvals["replay_sha256"])
    pass_path = run / "scoped-pass/receipt.json"
    passed = json.loads(pass_path.read_bytes())
    passed["parents"].update(
        comparison=_hash(changed),
        qualification=_hash(qualification_path.read_bytes()),
        replay=approvals["replay_sha256"],
    )
    pass_path.write_bytes(_json(passed))
    pass_pin = _hash(pass_path.read_bytes())
    monkeypatch.setattr(release, "PASS_SHA256", pass_pin)
    design_audit_path = run / "operator/wave11-design-audit.json"
    design_audit = json.loads(design_audit_path.read_bytes())
    design_audit["pass_sha256"] = pass_pin
    design_audit_path.write_bytes(_json(design_audit))
    approvals["audit_sha256"] = _hash(design_audit_path.read_bytes())
    monkeypatch.setattr(release, "DESIGN_AUDIT_SHA256", approvals["audit_sha256"])

    with pytest.raises(ValueError, match="Census comparison held"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


def test_wave11_rechecks_exact_approved_plan_bytes(wave11, release):
    run, _, approvals = wave11
    release.PLAN_PATH.write_bytes(release.PLAN_PATH.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        release.dispatch_wave11(run, **approvals)


@pytest.mark.parametrize(
    "relative_path",
    [
        "qualification/report.json",
        "assembly/continuation.json",
        "target-qualification/crosswalk.json",
        "scope-inputs/source.json",
        "scope-inputs/activity-audit.json",
        "operator/wave11-design.json",
    ],
)
def test_wave11_reopen_rechecks_sealed_inputs(wave11, release, relative_path):
    run, _, approvals = wave11
    receipt = release.dispatch_wave11(run, **approvals)
    original = receipt.read_bytes()
    path = run / relative_path
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        release.dispatch_wave11(run, **approvals, reopen=True)
    assert receipt.read_bytes() == original


def test_wave11_rejects_auditor_overlap_with_normalized_roles(
    wave11, release, monkeypatch
):
    run, _, approvals = wave11
    path = run / "operator/wave11-design-audit.json"
    record = json.loads(path.read_bytes())
    record["reviewer_id"] = " PLAN16-TASK4-IMPLEMENTER "
    path.write_bytes(_json(record))
    approvals["audit_sha256"] = _hash(path.read_bytes())
    monkeypatch.setattr(release, "DESIGN_AUDIT_SHA256", approvals["audit_sha256"])
    monkeypatch.setattr(release, "DESIGN_AUDITOR", "plan16-task4-implementer")
    with pytest.raises(ValueError, match="Independent Wave 11 design auditor"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


def test_wave11_audit_must_bind_the_manifest_order_even_with_a_trusted_digest(
    wave11, release, monkeypatch
):
    run, codes, approvals = wave11
    path = run / "operator/wave11-design-audit.json"
    record = json.loads(path.read_bytes())
    record["approved_codes"] = sorted(codes)
    path.write_bytes(_json(record))
    approvals["audit_sha256"] = _hash(path.read_bytes())
    monkeypatch.setattr(release, "DESIGN_AUDIT_SHA256", approvals["audit_sha256"])
    with pytest.raises(ValueError, match="differs from the frozen release"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


def test_wave11_rejects_ordinary_wave10_run_even_with_the_right_approvals(
    wave11, release
):
    run, _, approvals = wave11
    ordinary = run.with_name(source.RUN)
    assert ordinary.is_dir()
    with pytest.raises(ValueError, match="canonical Wave 10 requalification run"):
        release.dispatch_wave11(ordinary, **approvals)
    assert not (ordinary / "wave11-initial").exists()


def test_wave11_reopen_rejects_extra_request_payload(wave11, release):
    run, _, approvals = wave11
    receipt = release.dispatch_wave11(run, **approvals)
    receipt.with_name("unexpected.jsonl").write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="Unexpected inventory"):
        release.dispatch_wave11(run, **approvals, reopen=True)


@pytest.mark.parametrize("reopen", [False, True])
def test_wave11_rejects_a_byte_identical_run_copied_to_a_different_root(
    wave11, release, tmp_path_factory, reopen
):
    run, _, approvals = wave11
    if reopen:
        release.dispatch_wave11(run, **approvals)
    copied_root = tmp_path_factory.mktemp("copied-wave11")
    shutil.copytree(run.parent, copied_root, dirs_exist_ok=True)
    copied = copied_root / run.name
    with pytest.raises(ValueError, match="audit names a different run directory"):
        release.dispatch_wave11(copied, **approvals, reopen=reopen)
    if not reopen:
        assert not (copied / "wave11-initial").exists()
        assert release.dispatch_wave11(run, **approvals).is_file()
    assert release.dispatch_wave11(run, **approvals, reopen=True).is_file()


@pytest.mark.parametrize(
    "held_input",
    [
        f"{source.HANDOFF}/comparison.json",
        f"{source.RUN}/requests/{source.HELD_TRANCHES[0]}/receipt.json",
        f"{source.RUN}/qualifications/{source.HELD_TRANCHES[0]}/receipt.json",
    ],
)
def test_wave11_rejects_changed_ordinary_evidence(wave11, release, held_input):
    run, _, approvals = wave11
    path = run.parent / held_input
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        release.dispatch_wave11(run, **approvals)
    assert not (run / "wave11-initial").exists()


def test_wave11_reopen_rejects_missing_pinned_predecessor_pass(wave11, release):
    run, _, approvals = wave11
    receipt = release.dispatch_wave11(run, **approvals)
    before = receipt.read_bytes()
    (run.parent / source.PLAN15_PASS).unlink()
    with pytest.raises(FileNotFoundError, match="receipt.json"):
        release.dispatch_wave11(run, **approvals, reopen=True)
    assert receipt.read_bytes() == before


@pytest.mark.parametrize(
    "payload",
    [
        f"{source.RUN}/requests/{source.HELD_TRANCHES[0]}/334418.jsonl",
        f"{source.RUN}/responses/{source.HELD_TRANCHES[0]}.334418/responses.jsonl",
        f"{source.RUN}/locked-secondary/{source.HELD_TRANCHES[1]}/judgments.jsonl",
        f"{source.RUN}/review-labels/{source.HELD_TRANCHES[2]}/judged.jsonl",
        source.PLAN15_PASS.replace("receipt.json", "status.json"),
    ],
)
def test_wave11_rejects_changed_payload_with_unchanged_ordinary_receipt(
    wave11, release, payload
):
    run, _, approvals = wave11
    path = run.parent / payload
    receipt = path.with_name("receipt.json")
    before = receipt.read_bytes()
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        release.dispatch_wave11(run, **approvals)
    assert receipt.read_bytes() == before
    assert not (run / "wave11-initial").exists()


def test_wave11_reopen_requires_transitive_ordinary_review_payload(wave11, release):
    run, _, approvals = wave11
    receipt = release.dispatch_wave11(run, **approvals)
    before = receipt.read_bytes()
    locked = run.parent / source.RUN / "review-primary" / source.HELD_TRANCHES[1]
    (locked / "packet.jsonl").unlink()
    with pytest.raises(ValueError, match="Unexpected inventory"):
        release.dispatch_wave11(run, **approvals, reopen=True)
    assert receipt.read_bytes() == before


@pytest.mark.parametrize("reopen", [False, True])
def test_wave11_refuses_existing_scope_with_review_custody_hold(
    wave11, release, reopen
):
    run, _, approvals = wave11
    if reopen:
        receipt = release.dispatch_wave11(run, **approvals)
        before = receipt.read_bytes()
    (run / "target-review-hold").mkdir()
    with pytest.raises(ValueError, match="Scoped review custody"):
        release.dispatch_wave11(run, **approvals, reopen=reopen)
    if reopen:
        assert receipt.read_bytes() == before


def test_independent_replay_refuses_review_custody_hold(scope, release, monkeypatch):
    stop, run, evidence = scope
    release.qualify_selection(stop, run, evidence)
    (run / "target-review-hold").mkdir()
    monkeypatch.setattr(
        source, "verify_wave10_stop", lambda _: pytest.fail("Unexpected cold replay")
    )
    with pytest.raises(ValueError, match="Scoped review custody"):
        release.independent_replay(stop, run, release.REPLAY_REVIEWER)
