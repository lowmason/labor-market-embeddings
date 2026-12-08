import json
from pathlib import Path

import polars as pl
import pytest
from test_scale_ledger import CODES, dispatch, ingest, response, run  # noqa: F401
from test_scale_release import checked
from test_scale_review import complete_tranche, review_inputs  # noqa: F401

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics.cli import _hash, _json


def test_scale_cli_replays_offline(run, capsys):  # noqa: F811
    args = ["--run-dir", str(run.root)]

    def entry(command, *extra):
        capsys.readouterr()
        scale_cli.main([command, *args, *extra])
        return Path(capsys.readouterr().out.strip())

    empty = entry("assemble")
    assert (empty / "candidates.jsonl").read_bytes() == b""
    first = entry("report")
    assert (
        json.loads((first / "report.json").read_bytes())["comparison_status"]
        == "pending"
    )
    batch, req = dispatch(run)
    ingest(run, batch, response(req))
    run.screen(1, 1, "initial")
    complete_tranche(run, 1, 1)
    before = entry("assemble")
    batch, req = dispatch(run, wave=2)
    ingest(run, batch, response(req, text=f"Output for {CODES[0]} part 2"))
    run.screen(2, 1, "initial")
    with pytest.raises(ValueError, match="assemble"):
        entry("report")
    pending = entry("assemble")
    assert pending != before
    pending_report = json.loads((entry("report") / "report.json").read_bytes())
    assert (
        pending_report["admitted"] == 24
        and "pending_qualification" in pending_report["blocking_gates"]
    )
    complete_tranche(run, 2, 1)
    for wave in (1, 2):
        batch, req = dispatch(run, wave=wave, round=2)
        assert req.height == 1
        ingest(
            run,
            batch,
            response(req).with_columns(
                pl.lit(f"New fictional output for wave {wave}").alias("description")
            ),
        )
        run.screen(wave, 2, "initial")
        complete_tranche(run, wave, 2)
    assembled = entry("assemble")
    assert assembled == entry("assemble")
    template = json.loads((assembled / "comparison-template.json").read_bytes())
    assert (
        _hash((assembled / "candidates.jsonl").read_bytes())
        == template["augmented"]["candidate_sha256"]
    )
    evidence = run.root / "counts.json"
    evidence.write_bytes(_json(checked(template)))

    def publish():
        return entry("report", "--comparison", str(evidence))

    final = publish()
    saved = {p.name: _hash(p.read_bytes()) for p in final.iterdir()}
    # Replay each immutable dispatch, response, screen and three-stage review.
    for wave, round_no in ((1, 1), (2, 1), (1, 2), (2, 2)):
        batch, req = dispatch(run, wave=wave, round=round_no)
        if round_no == 2:
            rows = response(req).with_columns(
                pl.lit(f"New fictional output for wave {wave}").alias("description")
            )
        else:
            collision = f"Output for {CODES[0]} part 2" if wave == 2 else None
            rows = response(req, text=collision)
        ingest(run, batch, rows)
        run.screen(wave, round_no, "initial")
        complete_tranche(run, wave, round_no)
    assert entry("assemble") == assembled
    assert publish() == final and saved == {
        p.name: _hash(p.read_bytes()) for p in final.iterdir()
    }
    corpus = pl.read_parquet(final / "corpus.parquet")
    report = json.loads((final / "report.json").read_bytes())
    assert corpus.height == report["admitted"] == 50
    assert report["status"] == "partial" and report["comparison_status"] == "clear"
    assert report["counts"]["attempted"] == 52 and report["counts"]["reviewed"] == 51
    assert report["counts"]["retry_attempts"] == 2
    assert report["deficits"] == []
    assert report["fitting_status"] == "out_of_scope"
    assert report["rejection_reasons"][0]["rejection_reasons"] == "cross_code_collision"
    existing = list((run.root / "releases").iterdir())
    artifact = run.root / "screens" / "w001-r1-initial" / "screened.jsonl"
    artifact.write_bytes(artifact.read_bytes() + b" ")
    with pytest.raises(ValueError, match="igest"):
        publish()
    assert list((run.root / "releases").iterdir()) == existing


def test_open_dispatch_and_stopped_wave_report_partial(run):  # noqa: F811
    from labor_market_embeddings.synthetic_naics.scale_release import publish_local

    def snapshot():
        assembly = publish_local(run)
        result = publish_local(run, report=True)
        return assembly, json.loads((result / "report.json").read_bytes())

    batch, req = dispatch(run)
    opening, issued = snapshot()
    assert issued["counts"]["attempted"] == 25 and issued["counts"]["generated"] == 0
    assert "pending_screen" in issued["blocking_gates"]
    ingest(run, batch, response(req, errors=range(1, 26)))
    ingested, returned = snapshot()
    assert opening != ingested and returned["counts"]["screened"] == 0
    old = json.loads((opening / "comparison-template.json").read_bytes())
    current = json.loads((ingested / "comparison-template.json").read_bytes())
    assert (
        old["augmented"]["candidate_sha256"] == current["augmented"]["candidate_sha256"]
    )
    stale = run.root / "stale.json"
    stale.write_bytes(_json(checked(old)))
    with pytest.raises(ValueError, match="assembly"):
        publish_local(run, report=True, comparison_path=stale)
    run.screen(1, 1, "initial")
    complete_tranche(run, 1, 1)
    _, stopped = snapshot()
    assert stopped["admitted"] == 0 and stopped["status"] == "partial"
    assert stopped["wave_qualifications"][-1]["decision"] == "stop"
    assert "wave_qualification" in stopped["blocking_gates"]


def test_unqualified_leaf_cannot_rewrite_a_reviewed_rows_activity(run):  # noqa: F811
    from labor_market_embeddings.synthetic_naics.scale_release import publish_local

    for wave in (1, 2):
        batch, req = dispatch(run, wave=wave)
        ingest(run, batch, response(req))
        run.screen(wave, 1, "initial")
        if wave == 1:
            complete_tranche(run, 1, 1)
    leaf = run.root / "screens" / "w002-r1-initial"
    data = pl.read_ndjson(leaf / "screened.jsonl")
    data.with_columns(
        pl.when((pl.col("wave") == 1) & (pl.col("slot") == 1))
        .then(pl.lit("b"))
        .otherwise(pl.col("activity_id"))
        .alias("activity_id")
    ).write_ndjson(leaf / "screened.jsonl")
    receipt = json.loads((leaf / "receipt.json").read_bytes())
    receipt["files"]["screened.jsonl"] = _hash((leaf / "screened.jsonl").read_bytes())
    (leaf / "receipt.json").write_bytes(_json(receipt))
    with pytest.raises(ValueError, match="batch"):
        publish_local(run)
    assert not (run.root / "assemblies").exists()


def published_report(ledger):
    from labor_market_embeddings.synthetic_naics.scale_release import publish_local

    assembly = publish_local(ledger)
    directory = publish_local(ledger, report=True)
    return assembly, json.loads((directory / "report.json").read_bytes())


def test_pending_review_stages_bind_counts_and_outcomes(review_inputs):  # noqa: F811
    ledger, args, payload, write, decisions = review_inputs
    stages = []
    for phase in ("secondary", "primary"):
        rows = [r for r in decisions if r["review_pass"] == phase]
        if phase == "secondary":
            rows[0]["assigned_code"] = CODES[1]
        scale_cli.main(
            [
                "lock-pass",
                *args,
                "--pass",
                phase,
                "--judgments",
                write(phase + ".jsonl", rows),
            ]
        )
        assembly, result = published_report(ledger)
        stages.append(assembly)
        assert result["counts"]["secondary_reviews"] == 4
        assert result["counts"]["reviewed"] == (25 if phase == "primary" else 0)
        assert result["counts"]["disagreements"] == (1 if phase == "primary" else 0)
        assert result["pending_review"]["passes"]["secondary"]["outcomes"] == {
            "exact": 3,
            "different_code": 1,
        }
        assert result["counts"]["reconciled"] == 0 and result["counts"]["admitted"] == 0
        assert result["review_outcomes"] == {}
    assert not payload("review-disagreements", "receipt.json").exists()
    scale_cli.main(["qualify", *args])
    assembly, result = published_report(ledger)
    stages.append(assembly)
    assert (
        result["counts"]["disagreements"] == 1
        and result["counts"]["adjudications"] == 0
    )
    dispute = json.loads(payload("review-disagreements", "packet.jsonl").read_bytes())
    resolutions = write(
        "fixed.jsonl",
        [
            {
                "review_id": dispute["review_id"],
                "assigned_code": None,
                "rationale": "fixture ambiguity",
                "resolver_id": "third team",
            }
        ],
    )
    scale_cli.main(["qualify", *args, "--resolutions", resolutions])
    assembly, result = published_report(ledger)
    stages.append(assembly)
    assert (
        result["counts"]["reconciled"] == 25 and result["counts"]["adjudications"] == 1
    )
    assert result["review_outcomes"] == {"exact": 24, "broader_ambiguous": 1}
    assert result["admitted"] == 0 and result["status"] == "partial"
    assert len(set(stages)) == 4
    assert not payload("qualifications", "receipt.json").exists()
    saved = payload("review-labels", "judged.jsonl")
    rows = [json.loads(line) for line in saved.read_bytes().splitlines()]
    rows[0]["assigned_code"] = "999999"
    saved.write_bytes(
        b"".join(json.dumps(r, sort_keys=True).encode() + b"\n" for r in rows)
    )
    receipt_path = payload("review-labels", "receipt.json")
    receipt = json.loads(receipt_path.read_bytes())
    receipt["files"]["judged.jsonl"] = _hash(saved.read_bytes())
    receipt_path.write_bytes(_json(receipt))
    with pytest.raises(ValueError, match="recomputation"):
        published_report(ledger)


def test_latest_screen_cannot_omit_prior_qualification(run):  # noqa: F811
    for wave in (1, 2):
        batch, req = dispatch(run, wave=wave)
        ingest(run, batch, response(req))
        run.screen(wave, 1, "initial")
        if wave == 1:
            complete_tranche(run, 1, 1)
    receipt_path = run.root / "screens" / "w002-r1-initial" / "receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    assert receipt["review_evidence"]
    receipt["review_evidence"] = {}
    receipt_path.write_bytes(_json(receipt))
    with pytest.raises(ValueError, match="evidence"):
        published_report(run)


@pytest.mark.parametrize(
    ("stage", "field"),
    [("requests", "attempted"), ("responses", "attempted"), ("responses", "generated")],
)
def test_pending_receipt_scalars_must_match_payload(stage, field, run):  # noqa: F811
    batch, req = dispatch(run)
    if stage == "responses":
        ingest(run, batch, response(req, errors=[1, 2]))
    node = batch if stage == "responses" else "w001-r1-initial"
    receipt_path = run.root / stage / node / "receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    receipt[field] += 1
    receipt_path.write_bytes(_json(receipt))
    with pytest.raises(ValueError, match="count"):
        published_report(run)
    assert not (run.root / "assemblies").exists()


def test_assembly_and_ingest_publish_one_consistent_pending_view(run, monkeypatch):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from queue import Queue
    from threading import current_thread, main_thread

    from labor_market_embeddings.synthetic_naics import scale_release

    batch, req = dispatch(run)
    original_pending = scale_release._pending_batches
    lock = run._publication_lock
    publish = run._publish_node
    events = Queue()

    @contextmanager
    def notify_lock():
        if current_thread() is not main_thread():
            events.put("lock")
        with lock():
            yield

    def notify_publish(key, *args):
        if key.startswith("responses/"):
            events.put("publish")
        return publish(key, *args)

    monkeypatch.setattr(run, "_publication_lock", notify_lock)
    monkeypatch.setattr(run, "_publish_node", notify_publish)
    with ThreadPoolExecutor(1) as pool:

        def begin_ingest(*args):
            pool.submit(ingest, run, batch, response(req))
            assert events.get(timeout=5) == "lock"
            return original_pending(*args)

        monkeypatch.setattr(scale_release, "_pending_batches", begin_ingest)
        snapshot = scale_release.publish_local(run)
    meta = json.loads((snapshot / "receipt.json").read_bytes())
    assert not any(k.startswith("responses/") for k in meta["pending_batches"])
    monkeypatch.setattr(scale_release, "_pending_batches", original_pending)
    assert published_report(run)[1]["counts"]["generated"] == 25


def test_cli_screen_waits_for_prior_qualification(run):  # noqa: F811
    batch, req = dispatch(run)
    ingest(run, batch, response(req, errors=[1]))
    args = ["--run-dir", str(run.root), "--wave", "1", "--round"]
    scale_cli.main(["screen", *args, "1"])
    batch, req = dispatch(run, round=2)
    ingest(run, batch, response(req, text="fresh output"))
    with pytest.raises(ValueError, match="qualif"):
        scale_cli.main(["screen", *args, "2"])
    scale_cli.main(["screen", *args, "1"])
    complete_tranche(run, 1, 1)
    scale_cli.main(["screen", *args, "2"])


@pytest.mark.parametrize("stopped", [False, True])
def test_cli_replacements_require_current_qualification(run, stopped):  # noqa: F811
    batch, req = dispatch(run)
    errors = range(1, 26) if stopped else [2]
    ingest(run, batch, response(req, errors=errors))
    run.screen(1, 1, "initial")
    design = run.root / "design-input.json"
    design.write_text("{}")
    args = [
        "requests",
        "--run-dir",
        str(run.root),
        "--wave",
        "1",
        "--round",
        "2",
        "--design",
        str(design),
    ]
    receipt = run.root / "requests/w001-r2-initial/receipt.json"
    if not stopped:
        with pytest.raises(ValueError, match="qualif"):
            scale_cli.main(args)
        assert not receipt.exists()
    complete_tranche(run, 1, 1, [f"Output for {CODES[0]} part {s}" for s in (1, 9)])
    if stopped:
        with pytest.raises(ValueError, match="stop"):
            scale_cli.main(args)
        assert not receipt.exists()
    else:
        scale_cli.main(args)
        _, slots, frozen, _ = run.read_requests(1, 2)
        assert {r["repair_reason"] for r in slots} == {"confusion", "quota"}
        assert (
            "qualifications/w001-r1-initial/receipt.json" in frozen["review_evidence"]
        )
        (batch,) = frozen["batches"]
        ingest(run, batch, response(run.read_batch(batch)[0]))
        run.screen(1, 2, "initial")
        third = args.copy()
        third[third.index("--round") + 1] = "3"
        with pytest.raises(ValueError, match="qualif"):
            scale_cli.main(third)
        assert not (run.root / "requests/w001-r3-initial").exists()
        before = receipt.read_bytes()
        scale_cli.main(args)
        assert receipt.read_bytes() == before


def test_later_wave_stop_permits_earlier_collision_repair(run):  # noqa: F811
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    run.screen(1, 1, "initial")
    assert complete_tranche(run, 1, 1).qualifications[-1]["decision"] == "pass"

    batch, request = dispatch(run, wave=2)
    rows = response(request, text=f"Output for {CODES[0]} part 2", errors=range(2, 8))
    ingest(run, batch, rows)
    run.screen(2, 1, "initial")
    stop = complete_tranche(run, 2, 1).qualifications[-1]
    assert stop["decision"] == "stop" and stop["failed_rate_waves"] == ["2"]
    assert {"code": CODES[0], "slot": 2} in stop["quota_deficits"]

    def request_replacement(wave):
        design, _, _, _ = run.read_requests(wave, 1)
        path = run.root / f"design-{wave}.json"
        path.write_bytes(_json(design))
        scale_cli.main(
            [
                "requests",
                "--run-dir",
                str(run.root),
                "--wave",
                str(wave),
                "--round",
                "2",
                "--design",
                str(path),
            ]
        )

    with pytest.raises(ValueError, match="stop"):
        request_replacement(2)
    assert not (run.root / "requests/w002-r2-initial").exists()
    request_replacement(1)
    _, slots, frozen, digest = run.read_requests(1, 2)
    assert [(s["slot"], s["repair_reason"]) for s in slots] == [(2, "quota")]
    assert "qualifications/w002-r1-initial/receipt.json" in frozen["review_evidence"]
    (batch,) = frozen["batches"]
    rows = response(run.read_batch(batch)[0]).with_columns(
        pl.lit("Fresh sphere work").alias("description")
    )
    ingest(run, batch, rows)
    run.screen(1, 2, "initial")
    final = complete_tranche(run, 1, 2).qualifications[-1]
    assert final["decision"] == "stop" and final["failed_rate_waves"] == ["2"]
    assert {"code": CODES[0], "slot": 2} not in final["quota_deficits"]
    request_replacement(1)
    assert run.read_requests(1, 2)[3] == digest
    with pytest.raises(ValueError, match="stop"):
        request_replacement(2)


def test_exhausted_codes_original_wave_controls_replacement_stop(run):  # noqa: F811
    def screened(wave, round_no, errors=(), collision=None):
        batch, req = dispatch(run, wave=wave, round=round_no)
        ingest(run, batch, response(req, errors=errors, text=collision))
        run.screen(wave, round_no, "initial")

    screened(1, 1, [1, 2])
    complete_tranche(run, 1, 1)
    for round_no in (1, 2, 3):
        screened(2, round_no, [2] if round_no < 3 else [])
        assert (
            complete_tranche(run, 2, round_no).qualifications[-1]["decision"] == "pass"
        )
    screened(1, 2, [2], collision=f"Output for {CODES[1]} part 1")
    final = complete_tranche(run, 1, 2, failed_diversity_code=CODES[1]).qualifications[
        -1
    ]
    assert final["decision"] == "stop" and final["failed_rate_waves"] == []
    assert final["exhausted_semantic_codes"] == [CODES[1]]
    frozen = run.requests(1, 3, "repair", {}, require_prior_qualification=True)
    assert list(frozen["batches"].values()) == [CODES[0]]


def test_standard_requests_refuses_unbound_wave3_qualification(tmp_path):
    root = tmp_path / "copied"
    root.mkdir()
    (root / "receipt.json").write_bytes(
        _json({"stage": "wave3-dispatch", "run_dir": "different child"})
    )
    plan = tmp_path / "plan.json"
    plan.write_bytes(b"{}")
    with pytest.raises(ValueError, match="different output"):
        scale_cli.main(
            [
                "requests",
                "--run-dir",
                str(root),
                "--wave",
                "4",
                "--round",
                "1",
                "--design",
                str(plan),
            ]
        )
    assert not (root / "requests").exists()


@pytest.mark.parametrize("forgery", ["response", "screen"])
def test_wave4_pass_continues_from_frozen_wave5_initial(
    run,  # noqa: F811
    monkeypatch,
    capsys,
    forgery,
):
    """Build a fictional checkpoint and consume it at the ordinary dispatch boundary."""
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    from contextvars import copy_context
    from io import BytesIO
    from types import SimpleNamespace

    from test_scale_ledger import plan
    from test_scale_release import example, wave_summary

    from labor_market_embeddings.synthetic_naics import scale_ledger
    from labor_market_embeddings.synthetic_naics import scale_release as release
    from labor_market_embeddings.synthetic_naics import scale_resume as resume
    from labor_market_embeddings.synthetic_naics import scale_wave4 as w4
    from labor_market_embeddings.synthetic_naics.scale_review import (
        JUDGED_SCHEMA,
        read_review_history,
    )

    artifact = run.root / "scale-2022-wave4-requalification"
    child = artifact / "cohort"
    output = artifact / "dispatch"
    attempt = "requests/w005-r1-initial"

    def save(name, data):
        path = artifact / name
        path.parent.mkdir(exist_ok=True, parents=True)
        raw = data if isinstance(data, bytes) else _json(data)
        path.write_bytes(raw)
        return _hash(raw)

    old = "440000"
    manifest = pl.DataFrame(
        {"code": [old, *reversed(CODES)], "wave": [4, 5, 5], "sector_code": ["11"] * 3}
    )
    run.manifest = manifest
    run.references = run.references.vstack(
        pl.DataFrame(
            {
                "code": [old],
                "text": ["Old definition"],
                "kind": ["definition"],
                "locator": [old],
            }
        )
    )
    design = run._design(5, {CODES[0]: plan(*CODES), CODES[1]: plan(*reversed(CODES))})
    design_digest = save("operator/wave5-design.json", design)
    audit_digest = save(
        "operator/wave5-design-audit.json",
        {"decision": "approved", "audited_design": {"sha256": design_digest}},
    )
    monkeypatch.setattr(resume, "WAVE5_DESIGN_SHA256", design_digest, raising=False)
    monkeypatch.setattr(resume, "WAVE5_AUDIT_SHA256", audit_digest, raising=False)
    corpus = pl.DataFrame([example(old, 1), example(old, 2)])
    summary = wave_summary([old])
    summary.update(
        dispatch="w004-requalified",
        wave=4,
        sequence=4,
        wave_rates={str(wave): {"passes": True} for wave in range(1, 5)},
        repairs=[],
        exhausted_semantic_codes=[],
    )
    old_batch = f"w004-r1-initial.{old}"
    historical_config = {"worker_id": "historical generator"}
    old_response = save(
        f"cohort/responses/{old_batch}/receipt.json",
        {"batch_id": old_batch, "generation_config": historical_config},
    )
    old_request = "e" * 64
    selected = [example(old, 1), example(old, 2)]
    retired = {**example(old, 3), "description": f"Output for {CODES[0]} part 1"}
    historical = pl.DataFrame([*selected, retired]).with_columns(
        pl.lit(4).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
        pl.lit("11").alias("sector_code"),
        pl.lit("parent").alias("origin"),
        pl.lit(True).alias("active"),
        pl.lit("generated").alias("response_status"),
        pl.lit(old_request).alias("request_sha256"),
        pl.lit(old_batch).alias("batch_id"),
        pl.lit(old_response).alias("batch_sha256"),
        pl.lit(json.dumps(historical_config)).alias("generation_config"),
    )
    old_judged = pl.DataFrame(
        [
            {
                "example_id": row["example_id"],
                "review_id": "review-" + row["example_id"],
                "assigned_code": old,
                "outcome": "exact",
                "description_sha256": _hash(row["description"].encode()),
                "judgment_sha256": "f" * 64,
                "needs_second_review": False,
                "sequence": 4,
            }
            for row in selected
        ],
        schema=JUDGED_SCHEMA,
    )
    old_check = {
        "code": old,
        "auditor_id": "historical auditor",
        "independent_of_generation": True,
        "confirmed_activity_ids": ["a", "b"],
        "review_ids": old_judged["review_id"].to_list(),
        "rejected_review_ids": [],
        "boundary_review_ids": [],
        "scope_exception": None,
        "rationale": "historical coverage",
        "diversity_verified": True,
        "corrective_contrasts": [],
    }
    history = resume.ReviewHistory(
        judged=old_judged,
        activities=pl.DataFrame([old_check]),
        qualifications=[summary],
        sequences={"w004-requalified": 4},
        original_eligible=set(old_judged["example_id"]),
    )
    run.opening = SimpleNamespace(
        plans={},
        original_request=None,
        sequence=3,
        spent=set(),
        fresh_reviews=set(),
        request_order={old_request: (4, 3)},
        source_roots={},
        check_coverage=lambda code, coverage, selected: None,
    )
    monkeypatch.setattr(
        run,
        "read_requests",
        lambda wave, round_no: ({old: plan(old, CODES[0])}, None),
    )
    score = {"precomparison_pass": True, "activity_pass": True, "confusion_pass": True}
    selection_gate = score.copy()
    wire = release.candidate_bytes(corpus)
    stream = BytesIO()
    corpus.write_parquet(stream)
    raw_corpus = stream.getvalue()
    qual = save(
        "cohort/qualifications/" + w4.COHORT + "/receipt.json", {"stage": "fiction"}
    )
    proposal = {
        "candidate_sha256": _hash(wire),
        "corpus_sha256": _hash(raw_corpus),
        "cohort_qualification_sha256": qual,
        "prepare_sha256": run.prepare_sha256,
        "parent_checkpoint_sha256": "fixture-held",
        "schema_version": 1,
    }
    proposed = save("operator/census/proposed-receipt.json", proposal)
    held = save("operator/census/held-replay.json", {"fixture": "held"})
    exclusion = {"proposed": {"survivor_count": 2}}
    exclusion_bytes = _json(exclusion)
    for stage in ("isolated-first", "isolated-replay"):
        save(f"operator/census/{stage}/exclusion.json", exclusion_bytes)
        save(f"operator/census/{stage}/surviving-candidates.jsonl", wire)
    save("operator/proposed-candidates.jsonl", wire)
    save("operator/census/proposed-corpus.parquet", raw_corpus)
    custody = artifact / "operator/preflight/parent-binding.json"
    custody_digest = save(custody, {"fiction": True})
    source = SimpleNamespace(
        root=child,
        parent=run,
        verify_progress=lambda: None,
        read_full_screen=lambda: historical,
        _names=lambda stage: [old_batch] if stage == "responses" else [],
        design={},
        parent_history=resume.ReviewHistory(),
        policy={
            "parent": {
                "stop_sha256": "fixture-stop",
                "checkpoint_sha256": "fixture-held",
                "checkpoint_files": {"comparison.json": held},
            }
        },
        manifest=manifest,
        references=run.references,
        prepare_sha256=run.prepare_sha256,
    )

    @contextmanager
    def verified_cohort(directory):
        assert directory == child
        if _hash(custody.read_bytes()) != custody_digest:
            raise ValueError("Changed fixture custody")
        yield source

    def selection(ledger, survivors=None):
        assert ledger is source and survivors in (None, wire)
        return corpus, selection_gate, history

    monkeypatch.setattr(w4, "verified_cohort", verified_cohort)
    monkeypatch.setattr(w4, "build_selection", selection)
    identity = {
        "schema_version": 1,
        "prepare_sha256": run.prepare_sha256,
        "parent_stop_sha256": "fixture-stop",
        "parent_checkpoint_sha256": "fixture-held",
        "cohort_qualification_sha256": qual,
        "historical_comparison_sha256": held,
        "proposal_assembly_sha256": proposed,
        "proposal_candidate_sha256": _hash(wire),
        "candidate_sha256": _hash(wire),
        "corpus_sha256": _hash(raw_corpus),
        "exclusion_sha256": _hash(exclusion_bytes),
    }
    assembly = _hash(_json(identity))
    comparison = checked(release.comparison_template(corpus, assembly))
    report = release.coverage_report(
        corpus, manifest, history.qualifications, comparison, assembly_sha256=assembly
    )
    report.update(
        requalification=score,
        census_exclusion=exclusion,
        opened_codes=1,
        opened_quota_gaps=23,
        decision="pass",
    )
    receipt = {
        **identity,
        "assembly_sha256": assembly,
        "decision": "pass",
        "comparison_sha256": _hash(_json(comparison)),
        "report_sha256": _hash(_json(report)),
    }
    checkpoint = _hash(_json(receipt))
    directory = artifact / "qualifications" / checkpoint
    files = {
        "receipt.json": receipt,
        "corpus.parquet": raw_corpus,
        "report.json": report,
        "exclusion.json": exclusion,
        "comparison.json": comparison,
        "surviving-candidates.jsonl": wire,
    }
    digests = {name: save(directory / name, data) for name, data in files.items()}
    replay = save(
        "operator/final-replay.json",
        {
            "schema_version": 1,
            "checkpoint_sha256": checkpoint,
            "decision": "pass",
            "files": digests,
        },
    )
    monkeypatch.setattr(resume, "WAVE4_CHECKPOINT_SHA256", checkpoint, raising=False)
    monkeypatch.setattr(resume, "WAVE4_REPLAY_SHA256", replay, raising=False)
    args = ["--run-dir", str(output)]
    prepare = ["resume-wave4", *args]
    request = [
        "requests",
        *args,
        "--wave",
        "5",
        "--round",
        "1",
        "--design",
        str(artifact / "operator/wave5-design.json"),
    ]
    scale_cli.main(prepare)
    scale_cli.main(prepare)
    ledger = scale_cli.open_ledger(output)
    batch = "w005-r1-initial." + CODES[0]
    for wave, round_no, tranche in [
        (4, 1, "initial"),
        (6, 1, "initial"),
        (5, 2, "repair"),
        (5, 1, "repair"),
    ]:
        with pytest.raises(ValueError):
            ledger.requests(
                wave, round_no, tranche, design, require_prior_qualification=False
            )
    evidence = [
        custody,
        child / "qualifications" / w4.COHORT / "receipt.json",
        artifact / "operator/final-replay.json",
        artifact / "operator/wave5-design-audit.json",
        artifact / "operator/wave5-design.json",
        artifact / "operator/census/held-replay.json",
        artifact / "operator/census/proposed-receipt.json",
        artifact / "operator/census/isolated-replay/exclusion.json",
        *(directory / name for name in files),
        output / "opening/w004-requalified/receipt.json",
    ]
    publication_lock = scale_ledger.ScaleLedger._publication_lock

    @contextmanager
    def publication_lock_with_alias(ledger):
        with publication_lock(ledger):
            alias = output / "responses"
            alias.symlink_to(child, target_is_directory=True)
            try:
                yield
            finally:
                alias.unlink()

    @contextmanager
    def publication_lock_with_root_alias(ledger):
        with publication_lock(ledger):
            moved = output.with_name("dispatch-original")
            output.rename(moved)
            output.symlink_to(moved, target_is_directory=True)
            try:
                yield
            finally:
                output.unlink()
                moved.rename(output)

    for cached in (False, True):
        for path in evidence:
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            try:
                with pytest.raises(ValueError):
                    scale_cli.main(request)
                if cached:
                    with pytest.raises(ValueError):
                        ledger.read_batch(batch)
            finally:
                path.write_bytes(original)
        for gate in score:
            selection_gate[gate] = False
            try:
                with pytest.raises(ValueError):
                    scale_cli.main(request)
            finally:
                selection_gate[gate] = True
        if not cached:
            assert not (output / attempt).exists()
            for lock_with_alias, error in (
                (publication_lock_with_alias, "outside its expected location"),
                (publication_lock_with_root_alias, "own dispatch directory"),
            ):
                with monkeypatch.context() as patch:
                    patch.setattr(
                        scale_ledger.ScaleLedger, "_publication_lock", lock_with_alias
                    )
                    with pytest.raises(ValueError, match=error):
                        scale_cli.main(request)
                assert not (output / attempt).exists()
        scale_cli.main(request)
        assert list(json.loads(capsys.readouterr().out).values()) == list(
            reversed(CODES)
        )
        record = json.loads((output / attempt / "receipt.json").read_bytes())
        assert record["attempted"] == 50
        assert record["review_evidence"] == {
            "opening/w004-requalified/receipt.json": checkpoint
        }

    with (
        resume.verified_wave4_dispatch(output) as opened,
        ThreadPoolExecutor(1) as pool,
    ):
        inherited = copy_context()
        original = custody.read_bytes()
        custody.write_bytes(b"stale")
        try:
            with pytest.raises(ValueError):
                pool.submit(inherited.run, opened.read_batch, batch).result(timeout=5)
        finally:
            custody.write_bytes(original)
    from threading import get_ident

    decode = scale_ledger._ndjson

    def decode_under_source_locks(raw):
        active = resume._WAVE4_DISPATCH.get()
        assert active is not None and active._source_lock_owner == get_ident()
        return decode(raw)

    with monkeypatch.context() as patch:
        patch.setattr(scale_ledger, "_ndjson", decode_under_source_locks)
        assert ledger.read_batch(batch)[0].height == 25

    with pytest.raises(ValueError):
        ledger.read_batch(batch.replace("w005", "w006"))
    frozen = (output / attempt / "receipt.json").read_bytes()
    for code in CODES:
        name = f"w005-r1-initial.{code}"
        rows, _, digest = ledger.read_batch(name)
        committed = ledger.ingest(
            name, response(rows).write_ndjson().encode(), "fiction", {"worker_id": "g"}
        )
        assert committed["parents"] == {attempt: digest}
    assert (output / attempt / "receipt.json").read_bytes() == frozen
    if forgery == "response":
        node = output / "responses" / batch
        filename = "candidates.jsonl"
    else:
        ledger.screen(5, 1, "initial")
        node = output / "screens" / "w005-r1-initial"
        filename = "screened.jsonl"
    original_payload = (node / filename).read_bytes()
    original_receipt = (node / "receipt.json").read_bytes()
    rows = [json.loads(line) for line in original_payload.splitlines()]
    changed = next(row for row in rows if row["code"] == CODES[0] and row["slot"] == 2)
    changed["description"] = (
        "A fabricated description absent from the original response"
    )
    raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
    forged_receipt = json.loads(original_receipt)
    forged_receipt["files"][filename] = _hash(raw)
    (node / filename).write_bytes(raw)
    (node / "receipt.json").write_bytes(_json(forged_receipt))
    try:
        with pytest.raises(ValueError, match="differs from verified"):
            ledger.screen(5, 1, "initial")
    finally:
        (node / filename).write_bytes(original_payload)
        (node / "receipt.json").write_bytes(original_receipt)

    with resume.verified_wave4_dispatch(output) as current:
        for report in (False, True):
            with pytest.raises(ValueError, match="separate comparison checkpoint"):
                release.publish_local(current, report=report)
    assert not (output / "assemblies").exists()
    assert not (output / "releases").exists()

    def review_tranche(round_no, tranche, *, repair_required):
        stage_args = [
            *args,
            "--wave",
            "5",
            "--round",
            str(round_no),
            "--tranche",
            tranche,
        ]
        name = f"w005-r{round_no}-{tranche}"
        scale_cli.main(["screen", *stage_args])
        scale_cli.main(["review", *stage_args])
        for phase in ("primary", "secondary"):
            packet = output / f"review-{phase}" / name / "packet.jsonl"
            decisions = []
            for line in packet.read_text().splitlines():
                row = json.loads(line)
                description = row["description"]
                code = next(code for code in CODES if code in description)
                decisions.append(
                    {
                        "review_id": row["review_id"],
                        "review_pass": phase,
                        "reviewer_id": "team-" + phase,
                        "assigned_code": code,
                        "rationale": "fictional judgment",
                        "reference_locator": code,
                        "description_sha256": _hash(description.encode()),
                    }
                )
            judgments = output / f"judgments-{phase}.jsonl"
            judgments.write_text("".join(json.dumps(d) + "\n" for d in decisions))
            scale_cli.main(
                [
                    "lock-pass",
                    *stage_args,
                    "--pass",
                    phase,
                    "--judgments",
                    str(judgments),
                ]
            )
        scale_cli.main(["qualify", *stage_args])
        resolutions = output / "resolutions.jsonl"
        resolutions.write_bytes(b"")
        qualify = ["qualify", *stage_args, "--resolutions", str(resolutions)]
        scale_cli.main(qualify)
        cards = json.loads(
            (output / "review-labels" / name / "audit.json").read_bytes()
        )
        checks = [
            {
                **old_check,
                "code": code,
                "auditor_id": "fixture activity auditor",
                "confirmed_activity_ids": sorted(
                    {row["activity_id"] for row in card["rows"]}
                ),
                "review_ids": sorted(row["review_id"] for row in card["rows"]),
                "diversity_verified": not (repair_required and code == CODES[0]),
            }
            for code, card in cards.items()
        ]
        activities = output / "activities.jsonl"
        activities.write_text("".join(json.dumps(c) + "\n" for c in checks))
        scale_cli.main([*qualify, "--activities", str(activities)])
        with resume.verified_wave4_dispatch(output) as current:
            return read_review_history(current, require_latest=True).qualifications[-1]

    with pytest.raises(ValueError):
        ledger.requests(5, 2, "repair", design)
    first = review_tranche(1, "initial", repair_required=True)
    opening_history = resume.Wave4Opening.review_history

    def read_opening_under_custody(opening):
        current = resume._WAVE4_DISPATCH.get()
        assert current and current._holds_source_locks()
        assert opening is current.opening
        return opening_history(opening)

    with monkeypatch.context() as patch:
        patch.setattr(resume.Wave4Opening, "review_history", read_opening_under_custody)
        assert (
            read_review_history(ledger, require_latest=True).qualifications[-1] == first
        )
        with resume.verified_wave4_dispatch(output) as current:
            assert read_review_history(current).qualifications[-1] == first

    screened, _ = ledger.read_screen(5, 1)
    collision = screened.filter(pl.col("description") == retired["description"])
    assert collision.height == 2
    assert set(collision["active"]) == {False}
    assert all(
        "cross_code_collision" in reasons for reasons in collision["rejection_reasons"]
    )
    assert screened.filter(pl.col("wave") == 4).height == 3
    assert first["decision"] == "needs_repair"
    assert first["first_round"]["attempted"] == 50
    assert first["first_round"]["eligible"] == 49
    assert {
        wave: first["wave_rates"][wave] for wave in summary["wave_rates"]
    } == summary["wave_rates"]

    review_path = output / "qualifications" / "w005-r1-initial" / "summary.json"
    with resume.verified_wave4_dispatch(output) as current:
        current.requests(5, 2, "repair", design)
        current.read_requests(5, 2, "repair")
        moved = review_path.with_suffix(".original")
        review_path.rename(moved)
        review_path.symlink_to(moved)
        try:
            with pytest.raises(ValueError, match="outside its expected location"):
                current.requests(5, 2, "repair", design)
            with pytest.raises(ValueError, match="outside its expected location"):
                current.read_requests(5, 2, "repair")
        finally:
            review_path.unlink()
            moved.rename(review_path)

    for round_no in (2, 3):
        repair = ledger.requests(5, round_no, "repair", design)
        previous = "w005-r1-initial" if round_no == 2 else "w005-r2-repair"
        assert set(repair["parents"]) == {attempt, f"screens/{previous}"}
        assert repair["review_evidence"][f"qualifications/{previous}/receipt.json"]
        assert ledger.requests(5, round_no, "repair", design) == repair
        for repair_batch, code in repair["batches"].items():
            rows, _, _ = ledger.read_batch(repair_batch)
            raw = response(rows).with_columns(
                pl.concat_str(
                    pl.lit(f"New replacement {code} round {round_no} slot "),
                    pl.col("description"),
                ).alias("description")
            )
            ledger.ingest(
                repair_batch, raw.write_ndjson().encode(), "fiction", {"worker_id": "g"}
            )
        result = review_tranche(round_no, "repair", repair_required=(round_no == 2))
        assert result["decision"] == ("needs_repair" if round_no == 2 else "pass")
        assert result["wave_rates"] == first["wave_rates"]
    with pytest.raises(ValueError):
        ledger.requests(6, 1, "initial", design)
    assert (output / attempt / "receipt.json").read_bytes() == frozen

    previous = output / "screens" / "w005-r1-initial" / "screened.jsonl"
    previous_bytes = previous.read_bytes()
    repair_screen = output / "screens" / "w005-r2-repair" / "receipt.json"
    repair_digest = _hash(repair_screen.read_bytes())

    def decode_with_reordered_columns(raw):
        frame = decode(raw)
        return (
            frame.select(list(reversed(frame.columns)))
            if raw == previous_bytes
            else frame
        )

    with monkeypatch.context() as patch:
        patch.setattr(scale_ledger, "_ndjson", decode_with_reordered_columns)
        assert ledger.read_screen_receipt(5, 2, "repair")[1] == repair_digest

    from shutil import copyfile

    binding = output / "receipt.json"
    original = binding.read_bytes()
    try:
        for name in (
            "config.json",
            "references.parquet",
            "manifest.parquet",
            "receipt.json",
        ):
            copyfile(run.root / name, output / name)
        with pytest.raises(ValueError):
            scale_cli.open_ledger(output)
        with pytest.raises(ValueError):
            scale_cli.main(request)
    finally:
        binding.write_bytes(original)
    current = directory / "report.json"
    current.rename(current.with_suffix(".missing"))
    with pytest.raises((ValueError, FileNotFoundError)):
        inherited.run(opened.read_batch, batch)
    current.with_suffix(".missing").rename(current)
    stored = output / attempt / (CODES[0] + ".jsonl")
    stored.write_bytes(stored.read_bytes() + b" ")
    record["files"][stored.name] = _hash(stored.read_bytes())
    (output / attempt / "receipt.json").write_bytes(_json(record))
    with pytest.raises(ValueError):
        scale_cli.main(request)
    with pytest.raises(ValueError):
        ledger.read_batch(batch)


def test_plan9_dispatch_directory_cannot_fall_back_to_generic_ledger(tmp_path, run):  # noqa: F811
    from labor_market_embeddings.synthetic_naics import scale_wave5

    dispatch_root = tmp_path / scale_wave5.RUN_NAME / "dispatch"
    dispatch_root.mkdir(parents=True)
    for path in run.root.glob("*.*"):
        (dispatch_root / path.name).write_bytes(path.read_bytes())

    with pytest.raises(FileNotFoundError, match="cohort"):
        scale_cli.open_ledger(dispatch_root)
    with (
        pytest.raises(FileNotFoundError, match="cohort"),
        scale_cli._batch_ledger(dispatch_root),
    ):
        pytest.fail("The canonical dispatch root fell back to an ordinary ledger")


@pytest.fixture
def plan9_dispatch_inputs(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    from test_scale_ledger import plan
    from test_scale_release import example, plan9_write_evidence

    from labor_market_embeddings.synthetic_naics import scale_wave5

    artifact = tmp_path / scale_wave5.RUN_NAME
    cohort = artifact / "cohort"
    cohort.mkdir(parents=True)
    dispatch_root = artifact / "dispatch"
    codes = [f"110{i:03}" for i in reversed(range(100))]
    refs = pl.DataFrame(
        {
            "code": codes,
            "text": [f"Fictional eligible definition for {code}" for code in codes],
            "kind": ["definition"] * len(codes),
            "locator": codes,
        }
    )
    manifest = pl.DataFrame({"code": codes, "sector_code": "11", "wave": 6})
    design = {
        code: plan(code, codes[(i + 1) % len(codes)]) for i, code in enumerate(codes)
    }
    history = SimpleNamespace(
        qualifications=[{"wave_rates": {"5": {"passes": True}}}],
        evidence=[("fixture", _hash(b"historic judgment"))],
    )
    rows = pl.DataFrame([example("110001", 1)])
    report = {
        "activity_sha256": _hash(b"fictional independent activities"),
        "precomparison_pass": True,
        "activity_coverage": {
            code: {"passes": True, "boundary": f"{code}-close"}
            for code in scale_wave5.HELD_CODES
        },
        "recurring_pairs": [],
        "historical_wave_rates": history.qualifications[-1]["wave_rates"],
    }
    source = SimpleNamespace(
        references=refs,
        manifest=manifest,
        parent=SimpleNamespace(config=json.loads(scale_cli.SCALE_CONFIG.read_bytes())),
        prepare_sha256=_hash(b"fictional preparation"),
        request_digest=_hash(b"fictional cohort request"),
        prior_corpus=rows,
        parent_history=history,
    )

    @contextmanager
    def fictional_cohort(path):
        assert path == cohort
        yield source

    monkeypatch.setattr(scale_wave5, "verified_cohort", fictional_cohort)
    monkeypatch.setattr(
        scale_wave5, "build_selection", lambda ledger: (rows, report, history)
    )
    operator = plan9_write_evidence(
        artifact, source, rows, report, history, design, monkeypatch
    )
    return dispatch_root, design, codes, operator


def test_plan9_verified_initial_request_is_canonical_on_every_entry(
    plan9_dispatch_inputs, monkeypatch, capsys
):
    from labor_market_embeddings.synthetic_naics import (
        scale_resume,
        scale_wave5_release,
    )

    dispatch_root, design, codes, operator = plan9_dispatch_inputs
    scale_resume.prepare_wave5_dispatch(dispatch_root)
    opened = scale_cli.open_ledger(dispatch_root)
    args = [
        "requests",
        "--run-dir",
        str(dispatch_root),
        "--wave",
        "6",
        "--round",
        "1",
        "--tranche",
        "initial",
        "--design",
        str(operator / "wave6-design.json"),
    ]

    damaged = (
        operator / "proposal/report.json",
        operator / "proposal/candidates.jsonl",
        operator / "proposal/comparison.json",
        operator / "parent-comparison.json",
        operator / "cold-review.json",
        operator / "wave6-design.json",
        operator / "wave6-design-audit.json",
        dispatch_root / scale_resume.WAVE5_PROOF,
    )

    def reject_artifacts(attempt):
        for path in damaged:
            original = path.read_bytes()
            try:
                path.unlink()
                with pytest.raises(FileNotFoundError):
                    attempt()
                path.write_bytes(original + b" ")
                with pytest.raises(ValueError, match="Digest mismatch"):
                    attempt()
            finally:
                path.write_bytes(original)

    def reject_comparisons(attempt):
        proposal = operator / "proposal/comparison.json"
        original = proposal.read_bytes()
        parent = (operator / "parent-comparison.json").read_bytes()
        try:
            proposal.write_bytes(parent)
            with pytest.raises(ValueError, match="Digest mismatch"):
                attempt()
            incomplete = json.loads(original)
            incomplete["augmented"]["role_counts"]["test"] -= 1
            positive = json.loads(original)
            positive["baseline"]["status"] = "issue"
            positive["baseline"]["match_counts"]["validation"]["exact"] = 1
            for counts in (incomplete, positive):
                raw = _json(counts)
                proposal.write_bytes(raw)
                with monkeypatch.context() as pins:
                    pins.setattr(scale_wave5_release, "COMPARISON_SHA256", _hash(raw))
                    with pytest.raises(
                        ValueError, match="role coverage|complete, and zero"
                    ):
                        attempt()
        finally:
            proposal.write_bytes(original)

    reject_artifacts(lambda: scale_cli.main(args))
    reject_comparisons(lambda: scale_cli.main(args))
    assert not (dispatch_root / scale_resume.WAVE6_REQUEST).exists()
    for wrong in ((5, 1, "initial"), (6, 2, "repair"), (7, 1, "initial")):
        with pytest.raises(ValueError, match="only initial"):
            opened.requests(*wrong, design)
        with pytest.raises(ValueError, match="only initial"):
            opened.read_requests(*wrong)

    (
        dispatch_root / "requests"
    ).mkdir()  # Recovery after a writer stops before publishing.
    scale_cli.main(args)
    batches = json.loads(capsys.readouterr().out)
    assert list(batches.values()) == codes
    frozen, slots, receipt, digest = opened.read_requests(6, 1)
    assert frozen == design
    assert receipt["manifest_order"] == codes
    assert receipt["batches"] == batches and len(batches) == 100
    assert receipt["attempted"] == len(slots) == 2500
    assert [(slot["code"], slot["slot"]) for slot in slots] == [
        (code, slot) for code in codes for slot in range(1, 26)
    ]
    batch = next(iter(batches))
    frame, _, batch_digest = opened.read_batch(batch)
    assert frame.height == 25 and batch_digest == digest
    scale_cli.main(args)
    assert json.loads(capsys.readouterr().out) == batches

    reject_artifacts(lambda: scale_cli.main(args))
    reject_comparisons(lambda: scale_cli.main(args))
    reject_artifacts(lambda: opened.read_requests(6, 1))
    reject_artifacts(lambda: opened.read_batch(batch))

    request = dispatch_root / scale_resume.WAVE6_REQUEST
    payload = request / f"{codes[0]}.jsonl"
    original_receipt = (request / "receipt.json").read_bytes()
    payload.write_bytes(payload.read_bytes() + b" ")
    altered_receipt = json.loads(original_receipt)
    altered_receipt["files"][payload.name] = _hash(payload.read_bytes())
    (request / "receipt.json").write_bytes(_json(altered_receipt))
    with pytest.raises(ValueError, match="Digest mismatch"):
        opened.read_batch(batch)
    with pytest.raises(ValueError, match="Digest mismatch"):
        scale_cli.main(args)
    (request / "other.jsonl").write_text("fixture extra")
    with pytest.raises(ValueError, match="inventory"):
        opened.read_requests(6, 1)

    with pytest.raises(ValueError, match="only initial"):
        opened.screen(6, 1, "initial")
    with pytest.raises(ValueError, match="only initial"):
        opened._publish_node("review-primary/w006-r1-initial", {}, {})
    with pytest.raises(ValueError, match="only initial"):
        opened.ingest(batch, b"", "fixture", {})


def test_plan9_active_dispatch_uses_the_frozen_render(plan9_dispatch_inputs):
    from labor_market_embeddings.synthetic_naics import scale_resume

    dispatch_root, design, codes, _ = plan9_dispatch_inputs
    scale_resume.prepare_wave5_dispatch(dispatch_root)
    with scale_resume.verified_wave5_dispatch(dispatch_root) as ledger:
        rendered = ledger._initial_request()
        ledger.design[codes[0]]["activities"]["a"] = "Unapproved fictional work"
        with pytest.raises(ValueError, match="audited design"):
            ledger.requests(6, 1, "initial", ledger.design)
        assert not (dispatch_root / scale_resume.WAVE6_REQUEST).exists()

        ledger.design = dict(reversed(tuple(ledger.design.items())))
        ledger.manifest = ledger.manifest.reverse()
        ledger.references = ledger.references.with_columns(
            pl.lit("Unapproved fictional reference text").alias("text")
        )
        ledger.config = {**ledger.config, "run_id": "unapproved run"}
        assert ledger._initial_request() == rendered
        receipt = ledger.requests(6, 1, "initial", design)

    assert receipt["manifest_order"] == codes
    assert list(receipt["batches"].values()) == codes
    assert scale_cli.open_ledger(dispatch_root).read_requests(6, 1)[2] == receipt


@pytest.mark.parametrize(
    "operation", ["fresh_export", "cached_export", "read_requests", "read_batch"]
)
def test_plan9_copied_context_expires_with_source_locks(
    plan9_dispatch_inputs, operation
):
    from contextvars import copy_context

    from labor_market_embeddings.synthetic_naics import scale_resume

    dispatch_root, design, codes, _ = plan9_dispatch_inputs
    scale_resume.prepare_wave5_dispatch(dispatch_root)
    with scale_resume.verified_wave5_dispatch(dispatch_root) as ledger:
        inherited = copy_context()
        if operation != "fresh_export":
            ledger.requests(6, 1, "initial", design)

    (dispatch_root / scale_resume.WAVE5_PROOF).unlink()
    with pytest.raises(FileNotFoundError):
        if operation in {"fresh_export", "cached_export"}:
            inherited.run(ledger.requests, 6, 1, "initial", design)
        elif operation == "read_requests":
            inherited.run(ledger.read_requests, 6, 1)
        else:
            inherited.run(ledger.read_batch, f"w006-r1-initial.{codes[0]}")


def test_plan9_preparation_and_export_share_a_verified_context(plan9_dispatch_inputs):
    from labor_market_embeddings.synthetic_naics import scale_resume

    dispatch_root, design, codes, operator = plan9_dispatch_inputs
    cold = operator / "cold-review.json"
    cold_review = cold.read_bytes()
    cold.unlink()
    with (
        pytest.raises(FileNotFoundError),
        scale_resume.verified_wave5_dispatch(dispatch_root, prepare=True),
    ):
        pytest.fail("Preparation accepted a missing cold review")
    assert not dispatch_root.exists()

    cold.write_bytes(cold_review)
    with scale_resume.verified_wave5_dispatch(dispatch_root, prepare=True) as ledger:
        assert (dispatch_root / scale_resume.WAVE5_PROOF).is_file()
        assert not (dispatch_root / scale_resume.WAVE6_REQUEST).exists()
        receipt = ledger.requests(6, 1, "initial", design)
    assert receipt["manifest_order"] == codes
    assert list(receipt["batches"].values()) == codes
    assert scale_cli.open_ledger(dispatch_root).read_requests(6, 1)[2] == receipt


@pytest.mark.parametrize(
    "operation", ["fresh_export", "cached_export", "read_requests", "read_batch"]
)
@pytest.mark.parametrize(
    "evidence",
    [
        "receipt.json",
        "opening/w005-requalified/receipt.json",
        "proposal/identity.json",
        "proposal/comparison.json",
        "parent-comparison.json",
        "cold-review.json",
        "wave6-design.json",
        "wave6-design-audit.json",
    ],
)
def test_plan9_active_context_rechecks_current_evidence(
    plan9_dispatch_inputs, operation, evidence
):
    from labor_market_embeddings.synthetic_naics import scale_resume

    dispatch_root, design, codes, operator = plan9_dispatch_inputs
    path = (
        dispatch_root
        if evidence in {"receipt.json", scale_resume.WAVE5_PROOF}
        else operator
    ) / evidence

    with scale_resume.verified_wave5_dispatch(dispatch_root, prepare=True) as ledger:
        if operation != "fresh_export":
            ledger.requests(6, 1, "initial", design)

        def attempt():
            if operation == "read_requests":
                return ledger.read_requests(6, 1)
            if operation == "read_batch":
                return ledger.read_batch(f"w006-r1-initial.{codes[0]}")
            return ledger.requests(6, 1, "initial", design)

        original = path.read_bytes()
        path.unlink()
        with pytest.raises(FileNotFoundError, match=path.name):
            attempt()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="Digest mismatch"):
            attempt()

        if operation == "fresh_export":
            assert not (dispatch_root / scale_resume.WAVE6_REQUEST).exists()


def test_plan9_active_direct_reads_reject_unexpected_tranche(plan9_dispatch_inputs):
    from labor_market_embeddings.synthetic_naics import scale_resume

    dispatch_root, design, codes, _ = plan9_dispatch_inputs
    with scale_resume.verified_wave5_dispatch(dispatch_root, prepare=True) as ledger:
        ledger.requests(6, 1, "initial", design)
        (dispatch_root / "requests/w006-r2-repair").mkdir()
        with pytest.raises(ValueError, match="outside the initial"):
            ledger.read_requests(6, 1)
        with pytest.raises(ValueError, match="outside the initial"):
            ledger.read_batch(f"w006-r1-initial.{codes[0]}")


def test_wave8_execution_uses_dedicated_ledger_route(tmp_path):
    run_dir = tmp_path / "scale-2022-wave8-execution"
    assert scale_cli._ledger_stage(run_dir) == "wave8-execution"


def test_wave10_initial_cli(tmp_path, monkeypatch):
    from unittest.mock import Mock

    from labor_market_embeddings.synthetic_naics import (
        scale_cli,
        scale_wave9_requalification_release,
    )

    dispatch = Mock(return_value=tmp_path / "receipt.json")
    monkeypatch.setattr(
        scale_wave9_requalification_release, "dispatch_wave10", dispatch
    )
    scale_cli.main(
        [
            "wave10-initial",
            "--run-dir",
            str(tmp_path),
            "--replay-sha256",
            "replay",
            "--audit-sha256",
            "audit",
            "--reopen",
        ]
    )
    dispatch.assert_called_once_with(
        tmp_path, replay_sha256="replay", audit_sha256="audit", reopen=True
    )


def test_wave10_ordinary_requests_stop_at_wave9(tmp_path, monkeypatch):
    from contextlib import nullcontext

    from labor_market_embeddings.synthetic_naics import scale_cli, scale_wave9_execution

    execution_dir = tmp_path / scale_wave9_execution.RUN_NAME
    ledger = object.__new__(scale_wave9_execution.Wave9Execution)
    monkeypatch.setattr(
        scale_wave9_execution, "verified_execution", lambda _: nullcontext(ledger)
    )
    design = tmp_path / "design.json"
    design.write_text("{}")
    with pytest.raises(ValueError, match="bounded"):
        scale_cli.main(
            [
                "requests",
                "--run-dir",
                str(execution_dir),
                "--wave",
                "10",
                "--round",
                "1",
                "--design",
                str(design),
            ]
        )
    assert not (execution_dir / "wave10-initial").exists()


def test_wave11_initial_cli(tmp_path, monkeypatch, capsys):
    from unittest.mock import Mock

    from labor_market_embeddings.synthetic_naics import (
        scale_wave10_requalification_release,
    )

    receipt = tmp_path / "receipt.json"
    dispatch_wave11 = Mock(return_value=receipt)
    monkeypatch.setattr(
        scale_wave10_requalification_release,
        "dispatch_wave11",
        dispatch_wave11,
        raising=False,
    )
    scale_cli.main(
        [
            "wave11-initial",
            "--run-dir",
            str(tmp_path),
            "--replay-sha256",
            "replay",
            "--audit-sha256",
            "audit",
            "--reopen",
        ]
    )
    dispatch_wave11.assert_called_once_with(
        tmp_path, replay_sha256="replay", audit_sha256="audit", reopen=True
    )
    assert capsys.readouterr().out.strip() == str(receipt)


def test_wave11_ordinary_requests_stop_at_wave10(tmp_path, monkeypatch):
    from contextlib import nullcontext

    from labor_market_embeddings.synthetic_naics import scale_wave10_execution

    execution_dir = tmp_path / scale_wave10_execution.RUN_NAME
    ledger = object.__new__(scale_wave10_execution.Wave10Execution)
    monkeypatch.setattr(
        scale_wave10_execution, "verified_execution", lambda _: nullcontext(ledger)
    )
    design = tmp_path / "design.json"
    design.write_text("{}")
    with pytest.raises(ValueError, match="bounded"):
        scale_cli.main(
            [
                "requests",
                "--run-dir",
                str(execution_dir),
                "--wave",
                "11",
                "--round",
                "1",
                "--design",
                str(design),
            ]
        )
    assert not (execution_dir / "wave11-initial").exists()
