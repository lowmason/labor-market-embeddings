import json
from concurrent.futures import ThreadPoolExecutor

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_ledger import (
    Repair,
    ReviewState,
    freeze_requests,
    screen_snapshot,
)

CODES = ["110001", "110002"]


def plan(code, other):
    return {
        "activities": {"a": "work on fictional spheres", "b": "make fictional cones"},
        "activity_locators": {"a": [code], "b": [code]},
        "contrasts": [
            {
                "activity_id": "a",
                "alternative_code": other,
                "distinguishing_fact": f"fictional boundary {i}",
                "source_locators": [code, other],
            }
            for i in range(3)
        ],
    }


@pytest.fixture
def run(tmp_path):
    refs = pl.DataFrame(
        {
            "code": CODES,
            "text": ["fictional taxonomy one", "fictional taxonomy two"],
            "kind": ["definition"] * 2,
            "locator": CODES,
        }
    )
    manifest = pl.DataFrame({"code": CODES, "sector_code": ["11"] * 2, "wave": [1, 2]})
    config = json.loads(scale_cli.SCALE_CONFIG.read_bytes())
    config["pilot_cohort"] = {CODES[0]: plan(*CODES)}
    refs.write_parquet(tmp_path / "references.parquet")
    manifest.write_parquet(tmp_path / "manifest.parquet")
    (tmp_path / "config.json").write_bytes(_json(config))
    files = {p.name: _hash(p.read_bytes()) for p in tmp_path.iterdir()}
    (tmp_path / "receipt.json").write_bytes(
        _json(
            {
                "schema_version": 1,
                "stage": "prepare",
                "files": files,
            }
        )
    )
    return scale_cli.open_ledger(tmp_path)


def response(request, *, errors=(), text=None):
    return pl.DataFrame(
        [
            {
                "example_id": row["example_id"],
                "description": None
                if row["slot"] in errors
                else (
                    text
                    if row["slot"] == 1 and text
                    else f"Output for {row['code']} part {row['slot']}"
                ),
                "response_status": "generation_error"
                if row["slot"] in errors
                else "generated",
                "diagnostic": "runner unavailable" if row["slot"] in errors else None,
            }
            for row in request.to_dicts()
        ]
    )


def reviewed_state(ledger, **kwargs):
    receipt = ledger.root / "fixture-review" / "receipt.json"
    receipt.parent.mkdir(exist_ok=True)
    receipt.write_bytes(b'{"status":"fixture"}')
    return ReviewState(
        evidence=(("fixture-review/receipt.json", _hash(receipt.read_bytes())),),
        **kwargs,
    )


def dispatch(run, wave=1, round=1, tranche="initial"):
    design = {} if wave == 1 else {CODES[1]: plan(*reversed(CODES))}
    receipt = run.requests(wave, round, tranche, design)
    (batch,) = receipt["batches"]
    return batch, run.read_batch(batch)[0]


def ingest(run, batch, rows):
    return run.ingest(
        batch,
        rows.write_ndjson().encode(),
        "fixture-model",
        {"worker_id": "Generator A"},
    )


def test_ingest_is_atomic_and_replay_does_not_inflate_yield(run):
    batch, request = dispatch(run)
    rows = response(request)
    for bad in [
        rows.head(24),
        rows.with_columns(pl.lit("foreign").alias("example_id")),
    ]:
        with pytest.raises(ValueError, match="assigned IDs"):
            ingest(run, batch, bad)
        assert not (run.root / "responses" / batch).exists()
    first = ingest(run, batch, rows)
    updated = rows.with_columns(pl.lit("different").alias("description"))
    with ThreadPoolExecutor(2) as pool:
        same, conflict = [
            pool.submit(ingest, run, batch, frame) for frame in (rows, updated)
        ]
        assert same.result() == first
        with pytest.raises(ValueError, match="Conflicting"):
            conflict.result()
    receipt = run.screen(1, 1, "initial")
    assert (
        receipt["first_round"]["attempted"] == receipt["first_round"]["eligible"] == 25
    )
    before = run.root.stat().st_mtime_ns
    assert ingest(run, batch, rows) == first
    assert run.root.stat().st_mtime_ns == before
    assert run.screen(1, 1, "initial") == receipt


def test_late_cross_code_collision_reopens_an_earlier_slot(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request, text="Make red shapes"))
    first = run.screen(1, 1, "initial")
    with pytest.raises(ValueError, match="wave gate"):
        dispatch(run, wave=2)
    run.review_state = lambda ledger, latest: reviewed_state(ledger, released_wave=2)
    batch2, request2 = dispatch(run, wave=2)
    ingest(run, batch2, response(request2, text="Make RED shapes!"))
    second = run.screen(2, 1, "initial")
    history, _ = run.read_screen(2, 1, "initial")
    collided = history.filter(pl.col("slot") == 1)
    assert collided.height == 2 and not collided["mechanically_eligible"].any()
    assert all(
        "cross_code_collision" in reasons for reasons in collided["rejection_reasons"]
    )
    assert {(d["code"], d["format"], d["deficit"]) for d in second["deficits"]} == {
        (code, "short_phrase", 1) for code in CODES
    }
    assert run.screen(1, 1, "initial") == first
    _, repair = dispatch(run, round=2, tranche="late")
    assert repair["slot"].to_list() == [1]


def test_late_same_code_duplicate_preserves_reviewed_incumbent(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    run.screen(1, 1, "initial")
    incumbent = request.filter(pl.col("slot") == 2)["example_id"].item()
    run.review_state = lambda ledger, latest: reviewed_state(
        ledger,
        confirmed_ids=frozenset({incumbent}),
        repairs=(Repair(CODES[0], 1, "diversity", activity_id="b"),),
    )
    batch, request = dispatch(run, round=2)
    assert request["activity_id"].to_list() == ["b"]
    assert "Assigned activity: make fictional cones" in request["prompt"].item()
    assert "aggregate New York DBE profile" in request["prompt"].item()
    assert request["prompt_revision"].item() == "scale-v1"
    ingest(run, batch, response(request, text=f"Output for {CODES[0]} part 2"))
    run.screen(1, 2, "initial")
    history, _ = run.read_screen(1, 2, "initial")
    assert history.filter(pl.col("example_id") == incumbent)[
        "mechanically_eligible"
    ].item()
    assert history.filter(pl.col("round") == 2)["rejection_reasons"].to_list() == [
        ["same_code_duplicate"]
    ]
    # Even if two prior candidates collide, review priority overrides ordinary ID order.
    pair = history.filter(pl.col("normalized_text") == f"output for {CODES[0]} part 2")
    repeated = screen_snapshot(pair, run.references, confirmed_ids={incumbent})
    assert repeated.select("example_id", "active", "rejection_reasons").equals(
        pair.select("example_id", "active", "rejection_reasons")
    )
    newcomer = request["example_id"].item()
    preferred = screen_snapshot(pair, run.references, confirmed_ids={newcomer})
    assert preferred.filter(pl.col("mechanically_eligible"))[
        "example_id"
    ].to_list() == [newcomer]


def test_replacements_preserve_quota_and_count_generation_errors(run):
    batch, initial = dispatch(run)
    assert initial.height == 25
    assert len(set(initial["slot_id"])) == 25
    ingest(run, batch, response(initial, errors=range(1, 8)))
    original = run.screen(1, 1, "initial")
    assert original["first_round"]["generated"] == 18
    for n in [2, 3]:
        batch, repair = dispatch(run, round=n)
        assert repair["slot"].to_list() == [1, 2, 3, 4, 5]
        assert repair["slot_id"].to_list() == initial["slot_id"].head(5).to_list()
        assert set(repair["example_id"]).isdisjoint(initial["example_id"])
        ingest(run, batch, response(repair, errors=range(1, 8)))
        assert run.screen(1, n, "initial")["deficits"][0]["deficit"] == 7
    with pytest.raises(ValueError):
        dispatch(run, round=4)
    plan1 = run.config["pilot_cohort"]
    for change in [{"code": CODES[1]}, {"format": "owner_style"}]:
        bad = pl.DataFrame(
            [
                {
                    "code": CODES[0],
                    "format": "short_phrase",
                    "slot": 1,
                    "attempt": 2,
                    **change,
                }
            ]
        )
        with pytest.raises(ValueError):
            freeze_requests(run.references, plan1, bad, run_id="fixture")


def test_concurrent_dispatch_can_spend_a_code_round_only_once(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request, errors=[7]))
    run.screen(1, 1, "initial")

    def competing(tranche):
        try:
            return dispatch(run, round=2, tranche=tranche)[0]
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        winners = list(filter(None, pool.map(competing, ["one", "two"])))
    assert len(winners) == 1


def test_screen_verifies_response_and_frozen_design_before_replay(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    run.screen(1, 1, "initial")
    raw = run.root / "responses" / batch / "responses.jsonl"
    raw.write_bytes(raw.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        run.read_screen(1, 1, "initial")
    with pytest.raises(ValueError, match="carried"):
        run.requests(1, 1, "initial", {CODES[0]: plan(*reversed(CODES))})


def test_cli_publishes_bound_handoffs_and_refuses_incomplete_tranche(run, tmp_path):
    design = tmp_path / "input_design.json"
    design.write_text("{}")
    args = ["--wave", "1", "--round", "1", "--run-dir", str(run.root)]
    scale_cli.main(["requests", *args, "--design", str(design)])
    locked, slots, request_receipt, request_digest = run.read_requests(1, 1)
    assert locked == run.config["pilot_cohort"] and len(slots) == 25
    (batch,) = request_receipt["batches"]
    request, _, digest = run.read_batch(batch)
    assert digest == request_digest
    with pytest.raises(ValueError, match="Missing complete response"):
        scale_cli.main(["screen", *args])
    assert run.latest_screen() is None
    responses = tmp_path / "input.jsonl"
    responses.write_text(response(request).write_ndjson())
    settings = tmp_path / "generation.json"
    settings.write_text(json.dumps({"worker_id": "fixture-generator"}))
    scale_cli.main(
        [
            "ingest",
            "--batch-id",
            batch,
            "--responses",
            str(responses),
            "--model-version",
            "fixture",
            "--generation-config",
            str(settings),
            "--run-dir",
            str(run.root),
        ]
    )
    scale_cli.main(["screen", *args])
    name, receipt, digest = run.latest_screen()
    assert name == "w001-r1-initial" and receipt["first_round"]["eligible"] == 25
    _, pinned = run.read_screen(1, 1, expected_sha256=digest)
    assert pinned == digest


def test_review_repairs_override_mechanical_quota_priority(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request, errors=range(1, 7)))
    run.screen(1, 1, "initial")
    run.review_state = lambda ledger, latest: reviewed_state(
        ledger,
        repairs=(
            Repair(CODES[0], 23, "confusion", contrast_index=2),
            Repair(CODES[0], 22, "diversity", activity_id="b"),
        ),
    )
    _, repair = dispatch(run, round=2)
    assert sorted(repair["slot"]) == [1, 2, 3, 22, 23]
    close = repair.filter(pl.col("slot") == 23).row(0, named=True)
    assert close["distinguishing_fact"] == "fictional boundary 2"
    assert close["contrast_locators"] == CODES


def test_downstream_reader_rechecks_the_prepared_root_and_parent_relationships(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    path = run.root / "responses" / batch / "receipt.json"
    receipt = json.loads(path.read_bytes())
    path.write_bytes(_json({**receipt, "parents": {}}))
    with pytest.raises(ValueError, match="parent|lineage"):
        run.screen(1, 1, "initial")
    path.write_bytes(_json(receipt))
    run.screen(1, 1, "initial")
    config = run.root / "config.json"
    config.write_bytes(config.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        run.read_screen(1, 1)


def test_generation_error_text_cannot_quarantine_another_code(run):
    batch, request = dispatch(run)
    rows = response(request, errors=[1]).with_columns(
        pl.lit("another company's generated description").alias("description")
    )
    with pytest.raises(ValueError, match="Generation error.*description"):
        ingest(run, batch, rows)
    assert not (run.root / "responses" / batch).exists()


def test_repair_designates_fresh_cited_contrast_without_changing_carried_plan(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    run.screen(1, 1, "initial")
    contrast = {
        "alternative_code": CODES[1],
        "activity_id": "b",
        "distinguishing_fact": "Fresh fictional distinction",
        "source_locators": CODES,
    }
    for cites in [["foreign"], CODES]:
        run.review_state = lambda ledger, latest, cites=cites: reviewed_state(
            ledger,
            repairs=(
                Repair(
                    CODES[0],
                    23,
                    "confusion",
                    contrast={**contrast, "source_locators": cites},
                ),
            ),
        )
        if cites != CODES:
            with pytest.raises(ValueError, match="evidence"):
                dispatch(run, round=2)
        else:
            _, repair = dispatch(run, round=2)
    assert repair["slot"].item() == 23
    assert "Fresh fictional distinction" in repair["prompt"].item()
    assert repair["activity_id"].item() == "b"
    assert repair["contrast_locators"].to_list() == [CODES]
    frozen, slots, _, _ = run.read_requests(1, 2)
    assert frozen == run.config["pilot_cohort"]
    assert slots[0]["contrast"] == contrast
    _, replay = dispatch(run, round=2)
    assert replay.equals(repair)


def test_gate_and_repair_preferences_require_a_locked_review_receipt(run):
    batch, request = dispatch(run)
    ingest(run, batch, response(request))
    run.screen(1, 1, "initial")
    run.review_state = lambda ledger, latest: ReviewState(released_wave=2)
    with pytest.raises(ValueError, match="review evidence"):
        dispatch(run, wave=2)


def test_first_publication_rechecks_prepare_digest(run):
    root = run.root / "receipt.json"
    root.write_bytes(root.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        run.requests(1, 1, "initial", {})
    assert not (run.root / "requests").exists()


def test_nonpilot_repair_preserves_the_original_wave_design(run):
    first_batch, first_request = dispatch(run)
    ingest(run, first_batch, response(first_request))
    run.screen(1, 1, "initial")
    run.review_state = lambda ledger, latest: reviewed_state(ledger, released_wave=2)
    second_batch, second_request = dispatch(run, wave=2)
    ingest(run, second_batch, response(second_request, errors=[3]))
    run.screen(2, 1, "initial")
    original, _, _, original_digest = run.read_requests(2, 1)
    changed = plan(*reversed(CODES))
    changed["activities"]["a"] = "different work under the same identifier"
    with pytest.raises(ValueError, match="round-one design"):
        run.requests(2, 2, "repair", {CODES[1]: changed})
    assert not (run.root / "requests/w002-r2-repair").exists()
    repair = run.requests(2, 2, "repair", original)
    assert repair["parents"]["requests/w002-r1-initial"] == original_digest
    assert run.requests(2, 2, "repair", original) == repair

    # Earlier receipts reached the opening design transitively through their screen.
    directory = run.root / "requests/w002-r2-repair"
    del repair["parents"]["requests/w002-r1-initial"]
    (directory / "receipt.json").write_bytes(_json(repair))
    assert run.read_requests(2, 2, "repair")[0] == original
    changed_raw = _json({CODES[1]: changed})
    (directory / "design.json").write_bytes(changed_raw)
    repair["files"]["design.json"] = _hash(changed_raw)
    (directory / "receipt.json").write_bytes(_json(repair))
    with pytest.raises(ValueError, match="round-one design"):
        run.read_requests(2, 2, "repair")


@pytest.mark.parametrize(
    "settings", [{}, {"designer_id": "designer"}, {"agent_id": " "}]
)
def test_ingest_requires_actual_generator_identity(run, settings):
    batch, req = dispatch(run)
    with pytest.raises(ValueError, match="generator identity"):
        run.ingest(batch, response(req).write_ndjson().encode(), "fixture", settings)
    assert not (run.root / "responses" / batch).exists()


@pytest.mark.parametrize("key", ["worker_id", "generator_id", "agent_id"])
def test_ingest_preserves_recognized_generator_identity(run, key):
    batch, req = dispatch(run)
    settings = {key: " Runner A ", "designer_id": "different person"}
    receipt = run.ingest(
        batch, response(req).write_ndjson().encode(), "fixture", settings
    )
    assert receipt["generation_config"] == settings
