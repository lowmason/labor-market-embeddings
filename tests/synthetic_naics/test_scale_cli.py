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
