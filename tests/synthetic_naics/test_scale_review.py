import json

import polars as pl
import pytest
from test_scale_ledger import CODES, dispatch, ingest, response, run  # noqa: F401

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.review import FORMATS, packets
from labor_market_embeddings.synthetic_naics.scale_ledger import SLOT_FORMAT
from labor_market_embeddings.synthetic_naics.scale_review import (
    _repairs,
    _wave_evidence,
    build_review_key,
    qualify_wave,
    read_review_history,
)


def rows(n=100, eligible=None, wrong=(), wave=1):
    raw, judgments = [], []
    eligible = n if eligible is None else eligible
    for i in range(n):
        eid = f"{wave}-{i}"
        code = CODES[wave % 2 - 1]
        desc = f"fixture activity {eid}"
        fmt = FORMATS[3] if i < n // 10 else FORMATS[1 + i % 2] if i % 3 else FORMATS[0]
        raw.append(
            {
                "example_id": eid,
                "wave": wave,
                "round": 1,
                "code": code,
                "sector_code": "11",
                "format": fmt,
                "slot": i + 1,
                "activity_id": str(i % 2),
                "description": desc,
                "normalized_text": desc,
                "active": i < eligible,
                "mechanically_eligible": i < eligible,
                "initial_eligible": i < eligible,
                "alternative_code": None,
                "distinguishing_fact": None,
            }
        )
        if i < eligible:
            assigned = None if i in wrong else code
            judgments.append(
                {
                    "example_id": eid,
                    "review_id": "r" + eid,
                    "assigned_code": assigned,
                    "outcome": "exact" if assigned else "broader_ambiguous",
                    "description_sha256": _hash(desc.encode()),
                    "judgment_sha256": "0" * 64,
                    "needs_second_review": fmt == "close_code",
                    "independent_exact": fmt == "close_code",
                    "sequence": wave,
                    "generated_sequence": wave,
                }
            )
    return raw, judgments


def audit(code, js, **overrides):
    ids = [
        j["review_id"]
        for j in js
        if j["assigned_code"] == code and j["outcome"] == "exact"
    ]
    return dict(
        code=code,
        confirmed_activity_ids=["0", "1"],
        review_ids=ids,
        scope_exception=None,
        rationale="two kinds of work",
        diversity_verified=True,
        boundary_review_ids=[],
        **overrides,
    )


def qualify(rs, js, acts):
    return qualify_wave(
        pl.from_dicts(rs, infer_schema_length=None),
        pl.from_dicts(js, infer_schema_length=None),
        pl.from_dicts(acts, infer_schema_length=None),
        wave=rs[-1]["wave"],
    )


def test_packets_cover_all_new_eligible_ids_and_hide_assignments():
    rs, _ = rows(100, 99)
    frame = pl.DataFrame(rs)
    key = build_review_key(frame, {rs[40]["example_id"]}, seed=17)
    assert key.equals(
        build_review_key(frame.reverse(), {rs[40]["example_id"]}, seed=17)
    )
    first, second = packets(key, frame, seed=17)
    assert first.columns == second.columns == ["review_id", "description"]
    assert first.height == 98 and second.height == 11
    assert not set(first["review_id"]) & set(second["review_id"])
    close = set(frame.filter(pl.col("format") == "close_code")["description"])
    assert close <= set(second["description"])


@pytest.mark.parametrize(
    "n,eligible,wrong,expected",
    [
        (2500, 2000, [], "pass"),
        (2500, 1999, [], "stop"),
        (100, 100, range(10, 20), "pass"),
        (100, 100, range(10, 21), "stop"),
        (100, 100, [0, 1], "pass"),
        (100, 100, [0, 1, 2], "stop"),
    ],
)
def test_wave_gates_use_frozen_denominators(n, eligible, wrong, expected):
    rs, js = rows(n, eligible, wrong)
    # A late collision changes the live inventory only.
    rs[30].update(active=False, mechanically_eligible=False)
    a = audit(CODES[0], [j for j in js if j["example_id"] != rs[30]["example_id"]])
    report = qualify(rs, js, [a])
    assert report["decision"] == expected
    assert report["first_round"]["overall"]["reviewed"] == eligible
    assert report["first_round"]["overall"]["exact"] == eligible - len(wrong)
    assert report["first_round"]["attempted"] == n
    assert (
        report["first_round"]["overall"]["rate"] == (eligible - len(wrong)) / eligible
    )


def test_activity_claims_and_recurring_confusions_hold_wave():
    rs, js = rows()
    a = audit(CODES[0], js)
    assert (
        qualify(
            rs,
            js,
            [{**a, "diversity_verified": False, "rationale": "Package sizes only"}],
        )["decision"]
        == "needs_repair"
    )
    js[12].update(assigned_code=CODES[1], outcome="different_code")
    rs3, js3 = rows(wave=3)
    js3[12].update(assigned_code=CODES[1], outcome="different_code")
    all_js = js + js3
    report = qualify(rs + rs3, all_js, [audit(CODES[0], all_js)])
    assert report["decision"] == "needs_repair"
    (pair,) = report["recurring_pairs"]
    assert pair["codes"] == CODES and pair["status"] == "open"
    assert pair["affected_codes"] == [CODES[0]]
    assert len(pair["wrong_review_ids"]) == 2


@pytest.fixture
def review_inputs(run, request):  # noqa: F811
    batch, req = dispatch(run)
    run.ingest(
        batch,
        response(req).write_ndjson().encode(),
        "fixture",
        {"worker_id": "Generator A"},
    )
    if hasattr(request, "param"):
        # Replay a historical fixture or a candidate file that disagrees with its receipt.
        candidate_settings, receipt_settings = request.param
        node = run.root / "responses" / batch
        candidates = node / "candidates.jsonl"
        pl.read_ndjson(candidates).with_columns(
            pl.lit(json.dumps(candidate_settings, sort_keys=True)).alias(
                "generation_config"
            )
        ).write_ndjson(candidates)
        receipt = json.loads((node / "receipt.json").read_bytes())
        receipt["generation_config"] = receipt_settings
        receipt["files"]["candidates.jsonl"] = _hash(candidates.read_bytes())
        (node / "receipt.json").write_bytes(_json(receipt))
    run.screen(1, 1, "initial")
    args = ["--wave", "1", "--round", "1", "--run-dir", str(run.root)]
    scale_cli.main(["review", *args])
    name = "w001-r1-initial"

    def payload(stage, filename):
        return run.root / stage / name / filename

    def write(name, records):
        path = run.root / name
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return str(path)

    js = []
    for phase in ["primary", "secondary"]:
        directory = payload("review-" + phase, "packet.jsonl").parent
        assert {p.name for p in directory.iterdir()} == {
            "packet.jsonl",
            "codebook.jsonl",
            "receipt.json",
        }
        for line in (directory / "packet.jsonl").read_text().splitlines():
            row = json.loads(line)
            js.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": phase,
                    "assigned_code": CODES[0],
                    "reference_locator": CODES[0],
                    "rationale": "fiction",
                    "description_sha256": _hash(row["description"].encode()),
                }
            )
    return run, args, payload, write, js


def test_cli_locks_distinct_reviews_then_activity_evidence(review_inputs):
    ledger, args, payload, write, js = review_inputs
    # Each malformed import is tried before either lock is committed.
    for adjusted in [
        js[1:],
        js[:-1],
        [{**r, "reviewer_id": "same"} for r in js],
        [
            {**r, "description_sha256": "wrong"} if i == 0 else r
            for i, r in enumerate(js)
        ],
    ]:
        with pytest.raises(ValueError):
            scale_cli.main(
                ["qualify", *args, "--judgments", write("bad.jsonl", adjusted)]
            )
    js[-1]["assigned_code"] = CODES[1]

    def submit(phase, rows):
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

    primary = [r for r in js if r["review_pass"] == "primary"]
    secondary = [r for r in js if r["review_pass"] == "secondary"]
    submit("primary", primary)
    with pytest.raises(ValueError, match="independent"):
        submit("secondary", [{**r, "reviewer_id": "PRIMARY"} for r in secondary])
    assert not payload("locked-secondary", "receipt.json").exists()
    submit("secondary", secondary)
    scale_cli.main(["qualify", *args])
    opts = ["--judgments", write("j.jsonl", js)]
    scale_cli.main(["qualify", *args, *opts])
    diff = json.loads(payload("review-disagreements", "packet.jsonl").read_text())
    empty = write("empty.jsonl", [])
    with pytest.raises(ValueError):
        scale_cli.main(["qualify", *args, *opts, "--resolutions", empty])
    resolution = {
        "review_id": diff["review_id"],
        "assigned_code": CODES[0],
        "rationale": "confirmed work",
        "resolver_id": "primary",
    }
    with pytest.raises(ValueError):
        scale_cli.main(
            ["qualify", *args, *opts, "--resolutions", write("r.jsonl", [resolution])]
        )
    resolution["resolver_id"] = "judge three"
    opts += ["--resolutions", write("r.jsonl", [resolution])]
    scale_cli.main(["qualify", *args, *opts])
    handoff = json.loads(payload("review-labels", "audit.json").read_text())
    (code,) = handoff
    assert len(handoff[code]["rows"]) == 25
    with pytest.raises(ValueError, match="gate"):
        dispatch(ledger, wave=2)
    checks = {
        "code": code,
        "confirmed_activity_ids": ["a", "b"],
        "review_ids": [r["review_id"] for r in handoff[code]["rows"]],
        "rejected_review_ids": [],
        "scope_exception": None,
        "rationale": "Two distinct outputs",
        "diversity_verified": True,
        "auditor_id": "independent auditor",
        "independent_of_generation": True,
        "boundary_review_ids": [],
        "corrective_contrasts": [],
    }
    opts += ["--activities", write("activities.jsonl", [checks])]
    scale_cli.main(["qualify", *args, *opts])
    scale_cli.main(["qualify", *args, *opts])
    history = read_review_history(ledger)
    assert history.judged.height == 25 and history.activities.height == 1
    assert history.qualifications[-1]["decision"] == "pass"
    # The newest receipt is unanchored until the next dispatch. Recompute its metrics.
    summary = payload("qualifications", "summary.json")
    receipt = payload("qualifications", "receipt.json")
    original_summary, original_receipt = summary.read_bytes(), receipt.read_bytes()
    rewritten = json.loads(original_summary)
    rewritten["new_primary_reviews"] = 0
    summary.write_bytes(_json(rewritten))
    meta = json.loads(original_receipt)
    meta["files"]["summary.json"] = _hash(summary.read_bytes())
    receipt.write_bytes(_json(meta))
    with pytest.raises(ValueError, match="Qualification"):
        read_review_history(ledger)
    summary.write_bytes(original_summary)
    receipt.write_bytes(original_receipt)
    dispatch(ledger, wave=2)
    path = payload("review-secondary", "packet.jsonl")
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest"):
        read_review_history(ledger)


def test_pure_wave_accepts_original_screen_and_rejects_changed_description():
    rs, js = rows()
    for r in rs:
        del r["initial_eligible"]
    assert qualify(rs, js, [audit(CODES[0], js)])["decision"] == "pass"
    rs[10]["description"] += " changed"
    with pytest.raises(ValueError, match="digest"):
        qualify(rs, js, [audit(CODES[0], js)])


@pytest.mark.parametrize(
    "earlier_wave", [True, False], ids=["prior-code", "skipped-round"]
)
def test_bounded_wave5_stops_when_pending_code_cannot_be_dispatched(earlier_wave):
    from types import SimpleNamespace

    before, before_reviews = rows(wave=4)
    current, current_reviews = rows(wave=5)
    old_code = before[0]["code"]
    current_code = current[0]["code"]
    target = old_code if earlier_wave else current_code
    screened = before + current
    judged = before_reviews + current_reviews
    codes = [old_code, current_code]
    if not earlier_wave:
        repair_code = "110003"
        codes.append(repair_code)
        for row, review in zip(current[:2], current_reviews[:2], strict=True):
            identifier = "replacement-" + row["example_id"]
            description = "Replacement " + row["description"]
            screened.append(
                {
                    **row,
                    "code": repair_code,
                    "round": 3,
                    "example_id": identifier,
                    "description": description,
                    "normalized_text": description,
                    "initial_eligible": False,
                }
            )
            judged.append(
                {
                    **review,
                    "example_id": identifier,
                    "review_id": "review-" + identifier,
                    "assigned_code": repair_code,
                    "description_sha256": _hash(description.encode()),
                }
            )
    audits = [
        {**audit(code, judged), "diversity_verified": code != target} for code in codes
    ]
    opening = SimpleNamespace(
        bounded_wave=5,
        historical_wave_rates={"4": {"passes": True}},
        fresh_reviews=set(),
        check_coverage=lambda code, coverage, selected: None,
    )
    summary, _ = _wave_evidence(
        pl.DataFrame(screened),
        pl.DataFrame(judged),
        pl.DataFrame(audits),
        wave=5,
        opening=opening,
    )
    assert summary["decision"] == "stop"
    assert summary["pending_semantic_codes"] == [target]
    assert summary["exhausted_semantic_codes"] == []
    assert summary["deferred_semantic_codes"] == ([target] if earlier_wave else [])
    assert summary["unrepairable_semantic_codes"] == ([] if earlier_wave else [target])


def test_confusion_repair_requires_both_directions_and_reopens_on_later_distinct_miss():
    rs, js = rows(wave=1)
    rs2, js2 = rows(wave=2)
    js[12].update(assigned_code=CODES[1], outcome="different_code")
    js2[12].update(assigned_code=CODES[0], outcome="different_code")
    rs, js = rs + rs2, js + js2
    boundaries = {c: [] for c in CODES}
    for i, c in enumerate(CODES):
        eid = "repair-" + str(i)
        desc = "repair description " + str(i)
        rs.append(
            {
                **rs[i * 100],
                "round": 2,
                "example_id": eid,
                "description": desc,
                "normalized_text": desc,
                "alternative_code": CODES[1 - i],
                "distinguishing_fact": "audited boundary",
            }
        )
        js.append(
            {
                **js[i * 100],
                "example_id": eid,
                "review_id": "r" + eid,
                "description_sha256": _hash(desc.encode()),
                "generated_sequence": 3 + i,
                "dispatch_review_sequence": 2 + i,
                "sequence": 3 + i,
                "independent_exact": True,
            }
        )
        boundaries[c].append("r" + eid)
        checks = [
            {**audit(code, js), "boundary_review_ids": boundaries[code]}
            for code in CODES
        ]
        summary = qualify(rs, js, checks)
        assert summary["decision"] == ("pass" if i else "needs_repair")
    js[-1]["dispatch_review_sequence"] = 0
    assert qualify(rs, js, checks)["decision"] == "needs_repair"
    js[-1]["dispatch_review_sequence"] = 3
    js[-1]["independent_exact"] = False
    assert qualify(rs, js, checks)["decision"] == "needs_repair"
    js[-1]["independent_exact"] = True
    js2row = {
        **js[12],
        "example_id": "late",
        "review_id": "late",
        "sequence": 5,
        "generated_sequence": 5,
        "description_sha256": _hash(b"later distinct miss"),
    }
    rs.append(
        {
            **rs[12],
            "example_id": "late",
            "round": 3,
            "description": "later distinct miss",
            "normalized_text": "later distinct miss",
        }
    )
    reopened = qualify(rs, js + [js2row], checks)
    assert reopened["decision"] == "stop" and reopened["exhausted_semantic_codes"] == [
        CODES[0]
    ]


def complete_tranche(
    ledger,
    wave,
    round_no,
    wrong_texts=(),
    *,
    unsupported=False,
    failed_diversity_code=None,
):
    args = [
        "--wave",
        str(wave),
        "--round",
        str(round_no),
        "--run-dir",
        str(ledger.root),
    ]
    name = f"w{wave:03}-r{round_no}-initial"
    scale_cli.main(["review", *args])

    def write(filename, records):
        path = ledger.root / filename
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return str(path)

    decisions = []
    for phase in ("primary", "secondary"):
        raw = (ledger.root / ("review-" + phase) / name / "packet.jsonl").read_text()
        for line in raw.splitlines():
            r = json.loads(line)
            c = CODES[wave - 1]
            decisions.append(
                {
                    "review_id": r["review_id"],
                    "review_pass": phase,
                    "reviewer_id": "team-" + phase,
                    "assigned_code": CODES[1] if r["description"] in wrong_texts else c,
                    "rationale": "fictional label",
                    "reference_locator": c,
                    "description_sha256": _hash(r["description"].encode()),
                    "model_version": "fictional model",
                    "review_config": {"seed": 9},
                }
            )
    args += ["--judgments", write("decisions.jsonl", decisions)]
    scale_cli.main(["qualify", *args])
    args += [
        "--resolutions",
        write("decisions-empty.jsonl", []),
    ]
    scale_cli.main(["qualify", *args])
    cards = json.loads(
        (ledger.root / "review-labels" / name / "audit.json").read_bytes()
    )
    checks = []
    for c, card in cards.items():
        live = card["rows"]
        checks.append(
            {
                "code": c,
                "auditor_id": "audit team",
                "independent_of_generation": True,
                "review_ids": [r["review_id"] for r in live],
                "rejected_review_ids": [],
                "confirmed_activity_ids": sorted({r["activity_id"] for r in live}),
                "scope_exception": None,
                "diversity_verified": c != failed_diversity_code,
                "rationale": "different fictional outputs",
                "boundary_review_ids": [
                    r["review_id"]
                    for r in live
                    if r["description"].startswith("New replacement")
                    and r["format"] == "close_code"
                ],
                "corrective_contrasts": [],
            }
        )
    if unsupported:
        for a in checks:
            a["unsupported_alternatives"] = [CODES[1]]
            a["rationale"] = "The design provides no verified discriminator."
    scale_cli.main(["qualify", *args, "--activities", write("checks.jsonl", checks)])
    return read_review_history(ledger, require_latest=True)


def test_repair_release_late_collision_and_unqualified_latest(run):  # noqa: F811
    batch, req = dispatch(run)
    raw = response(req)
    ingest(run, batch, raw)
    run.screen(1, 1, "initial")
    wrong = [f"Output for {CODES[0]} part {slot}" for slot in (1, 9)]
    history = complete_tranche(run, 1, 1, wrong)
    assert history.qualifications[-1]["decision"] == "needs_repair"
    with pytest.raises(ValueError, match="gate"):
        dispatch(run, wave=2)
    batch, retry = dispatch(run, round=2)
    assert sorted(retry["slot"]) == [1, 9, 23]
    replaced = response(retry).with_columns(
        pl.concat_str(pl.lit("New replacement "), pl.col("description")).alias(
            "description"
        )
    )
    ingest(run, batch, replaced)
    run.screen(1, 2, "initial")
    state = run.review_state(run, run.latest_screen())
    assert state.released_wave == 1 and len(state.confirmed_ids) == 23
    with pytest.raises(ValueError, match="Pending"):
        read_review_history(run, require_latest=True)
    history = complete_tranche(run, 1, 2)
    report = history.qualifications[-1]
    assert (
        report["decision"] == "pass" and report["first_round"]["overall"]["exact"] == 23
    )
    assert report["recurring_pairs"][0]["status"] == "resolved"
    batch, req = dispatch(run, wave=2)
    ingest(run, batch, response(req, text=f"Output for {CODES[0]} part 2"))
    run.screen(2, 1, "initial")
    history = complete_tranche(run, 2, 1)
    report = history.qualifications[-1]
    assert report["wave_rates"]["1"]["overall"]["reviewed"] == 25
    assert report["wave_rates"]["2"]["overall"]["reviewed"] == 24
    assert report["decision"] == "pass"
    assert report["quota_deficits"] == [
        {"code": CODES[0], "slot": 2},
        {"code": CODES[1], "slot": 1},
    ]


def test_zero_eligible_screen_can_publish_a_stop(run):  # noqa: F811
    batch, req = dispatch(run)
    ingest(run, batch, response(req, errors=range(1, 26)))
    run.screen(1, 1, "initial")
    assert "example_id" in read_review_history(run).judged.columns
    history = complete_tranche(run, 1, 1)
    assert history.qualifications[-1]["decision"] == "stop"
    assert history.judged.is_empty() and "example_id" in history.judged.columns


def test_later_audit_can_authorize_a_previously_unsupported_repair(run):  # noqa: F811
    batch, req = dispatch(run)
    ingest(run, batch, response(req))
    run.screen(1, 1, "initial")
    wrong = [f"Output for {CODES[0]} part {slot}" for slot in (1, 9)]
    history = complete_tranche(run, 1, 1, wrong, unsupported=True)
    summary = history.qualifications[-1]
    assert summary["decision"] == "needs_repair"
    assert summary["recurring_pairs"][0]["unverified_boundaries"] == {
        CODES[0]: "The design provides no verified discriminator."
    }
    _, request = dispatch(run, round=2)
    assert set(request["slot"]) == {1, 9}
    ingest(
        run,
        f"w001-r2-initial.{CODES[0]}",
        response(request).with_columns(
            pl.concat_str(pl.lit("new "), pl.col("description")).alias("description")
        ),
    )
    run.screen(1, 2, "initial")
    history = complete_tranche(run, 1, 2)
    assert any(
        r["reason"] == "confusion" for r in history.qualifications[-1]["repairs"]
    )
    _, request = dispatch(run, round=3)
    assert set(request["slot"]) == {23}


@pytest.mark.parametrize("past_disputes", [False, True])
def test_handoff_must_precede_its_response_without_writing(
    past_disputes, review_inputs
):
    _, args, payload, write, js = review_inputs
    opts = ["--judgments", write("all.jsonl", js)]
    if past_disputes:
        scale_cli.main(["qualify", *args, *opts])
    opts += ["--resolutions", write("empty.jsonl", [])]
    if past_disputes:
        opts += ["--activities", write("premature.jsonl", [])]
    with pytest.raises(ValueError, match="handoff"):
        scale_cli.main(["qualify", *args, *opts])
    assert not payload("review-labels", "receipt.json").exists()
    if not past_disputes:
        assert not payload("locked-primary", "receipt.json").exists()


@pytest.mark.parametrize("bad", [False, 0, "", [], {}])
def test_invalid_raw_assignment_cannot_lock_a_pass(bad, review_inputs):
    _, args, payload, write, js = review_inputs
    primary = [r for r in js if r["review_pass"] == "primary"]
    primary[0]["assigned_code"] = bad
    with pytest.raises(ValueError, match="assigned code"):
        scale_cli.main(
            [
                "lock-pass",
                *args,
                "--pass",
                "primary",
                "--judgments",
                write("invalid.jsonl", primary),
            ]
        )
    assert not payload("locked-primary", "receipt.json").exists()


def test_conflicting_combined_submission_preserves_independent_locks(review_inputs):
    _, args, payload, write, js = review_inputs
    secondary = [r for r in js if r["review_pass"] == "secondary"]
    scale_cli.main(
        [
            "lock-pass",
            *args,
            "--pass",
            "secondary",
            "--judgments",
            write("secondary.jsonl", secondary),
        ]
    )
    saved = payload("locked-secondary", "receipt.json").read_bytes()
    conflicting = [
        {**r, "reviewer_id": "unexpected secondary"}
        if r["review_pass"] == "secondary"
        else r
        for r in js
    ]
    with pytest.raises(ValueError, match="Conflicting"):
        scale_cli.main(
            ["qualify", *args, "--judgments", write("conflict.jsonl", conflicting)]
        )
    assert not payload("locked-primary", "receipt.json").exists()
    assert saved == payload("locked-secondary", "receipt.json").read_bytes()
    scale_cli.main(["qualify", *args, "--judgments", write("correct.jsonl", js)])


def test_generators_cannot_blind_review_their_rows(review_inputs):
    _, args, payload, write, js = review_inputs
    js[0]["reviewer_id"] = "  GENERATOR A"
    with pytest.raises(ValueError, match="independent"):
        scale_cli.main(["qualify", *args, "--judgments", write("self.jsonl", js)])
    assert not payload("locked-primary", "receipt.json").exists()


@pytest.mark.parametrize(
    ("resolver", "assignment", "error"),
    [
        ("  generator a ", CODES[0], "independent"),
        ("someone else", False, "assigned code"),
        ("someone else", 0, "assigned code"),
        ("someone else", "", "assigned code"),
    ],
)
def test_adjudication_rejects_generator_and_invalid_raw_codes(
    resolver, assignment, error, review_inputs
):
    _, args, payload, write, js = review_inputs
    js[-1]["assigned_code"] = CODES[1]
    scale_cli.main(["qualify", *args, "--judgments", write("all.jsonl", js)])
    dispute = json.loads(payload("review-disagreements", "packet.jsonl").read_bytes())
    decision = {
        "review_id": dispute["review_id"],
        "resolver_id": resolver,
        "assigned_code": assignment,
        "rationale": "fixture",
    }
    with pytest.raises(ValueError, match=error):
        scale_cli.main(
            ["qualify", *args, "--resolutions", write("resolution.jsonl", [decision])]
        )
    assert not payload("review-labels", "receipt.json").exists()


@pytest.mark.parametrize(
    ("witness_slots", "expected"), [([[23]], 24), ([[23, 24], [23]], 25)]
)
def test_confusion_repairs_reserve_compatible_existing_slots(witness_slots, expected):
    c = CODES[0]
    alternatives = ["110003", "110004", "110005"]
    plan = {
        "activities": {"a": "one", "b": "two"},
        "contrasts": [{"alternative_code": alt} for alt in alternatives],
    }
    # The open pair sorts before the resolved alternatives and has a current quota deficit in slot 23.
    summary = {
        "quota_deficits": [{"code": c, "slot": 23}],
        "activity_coverage": {c: {"passes": True}},
        "recurring_pairs": [],
    }
    review_slots = {}
    for i, slots in enumerate([[], *witness_slots]):
        ids = [f"r-{i}-{s}" for s in slots]
        review_slots.update(zip(ids, slots, strict=True))
        summary["recurring_pairs"].append(
            {
                "codes": [c, alternatives[i]],
                "affected_codes": [c],
                "resolution_review_ids": {c: ids},
            }
        )
    repairs = _repairs(
        summary,
        {c: {"corrective_contrasts": []}},
        {c: plan},
        review_slots,
    )
    assert [r["slot"] for r in repairs if r["reason"] == "confusion"] == [expected]


def test_incomplete_secondary_lock_cannot_leave_a_new_primary(review_inputs):
    _, args, payload, write, js = review_inputs
    payload("locked-secondary", "receipt.json").parent.mkdir(parents=True)
    with pytest.raises(ValueError, match="Incomplete"):
        scale_cli.main(["qualify", *args, "--judgments", write("both.jsonl", js)])
    assert not payload("locked-primary", "receipt.json").exists()


@pytest.mark.parametrize(
    "final_round,alternate,decision",
    [
        (2, False, "needs_repair"),
        (3, False, "stop"),
        (2, True, "pass"),
    ],
)
def test_qualification_jointly_selects_boundary_and_diversity(
    final_round, alternate, decision
):
    rs, js = rows(25)
    for r, j in zip(rs, js, strict=True):
        r["activity_id"] = "1"
        r["format"] = SLOT_FORMAT[r["slot"]]
        j["independent_exact"] = j["needs_second_review"] = r["format"] == "close_code"
    # The only original second activity occupies the boundary replacement's slot.
    rs[22]["activity_id"] = "0"
    for j in (js[0], js[8]):
        j.update(assigned_code=CODES[1], outcome="different_code")
    witnesses = []
    for i in range(22, 24 if alternate else 23):
        desc = f"independent boundary {i}"
        rs.append(
            {
                **rs[i],
                "activity_id": "1",
                "round": final_round,
                "example_id": desc,
                "description": desc,
                "normalized_text": desc,
                "alternative_code": CODES[1],
                "distinguishing_fact": "fictional discriminator",
            }
        )
        js.append(
            {
                **js[i],
                "example_id": desc,
                "review_id": desc,
                "description_sha256": _hash(desc.encode()),
                "sequence": final_round,
                "generated_sequence": final_round,
                "dispatch_review_sequence": 1,
            }
        )
        witnesses.append(desc)
    check = {**audit(CODES[0], js), "boundary_review_ids": witnesses}
    summary = qualify(rs, js, [check])
    assert summary["decision"] == decision
    assert summary["activity_coverage"][CODES[0]]["passes"] == alternate
    assert summary["pending_semantic_codes"] == ([] if alternate else [CODES[0]])
    if not alternate:
        plans = {
            CODES[0]: {
                "activities": {"0": "first", "1": "second"},
                "contrasts": [{"alternative_code": CODES[1]}],
            }
        }
        check["corrective_contrasts"] = []
        summary, repair_audits = _wave_evidence(
            pl.from_dicts(rs, infer_schema_length=None),
            pl.from_dicts(js, infer_schema_length=None),
            pl.DataFrame([check]),
            wave=1,
        )
        slots = {j["review_id"]: r["slot"] for j, r in zip(js, rs, strict=True)}
        repairs = _repairs(summary, repair_audits, plans, slots)
        assert [
            (r["activity_id"], r["slot"]) for r in repairs if r["reason"] == "diversity"
        ] == [("0", 1)]


@pytest.mark.parametrize(
    "review_inputs",
    [
        ({"designer_id": "Designer"}, {"designer_id": "Designer"}),
        ({"worker_id": "unauthenticated worker"}, {"worker_id": "Generator A"}),
    ],
    indirect=True,
)
@pytest.mark.parametrize("entry", ["lock-pass", "qualify"])
def test_review_requires_bound_generator_provenance(review_inputs, entry):
    _, args, payload, write, js = review_inputs
    if entry == "lock-pass":
        args = [*args, "--pass", "primary"]
        js = [j for j in js if j["review_pass"] == "primary"]
    with pytest.raises(ValueError, match="generator|generation"):
        scale_cli.main([entry, *args, "--judgments", write("input.jsonl", js)])
    assert not payload("locked-primary", "receipt.json").exists()


def test_competing_boundary_witnesses_schedule_the_uncovered_pair():
    rs, js = rows()
    alternatives = [CODES[1], "110003"]
    witnesses = []
    for index, other in enumerate(alternatives):
        for j in js[12 + 2 * index : 14 + 2 * index]:
            j.update(assigned_code=other, outcome="different_code")
        desc = f"boundary for {other}"
        rs.append(
            {
                **rs[0],
                "slot": 23,
                "round": 2,
                "example_id": desc,
                "description": desc,
                "normalized_text": desc,
                "alternative_code": other,
                "distinguishing_fact": "verified boundary",
                "contrast_locators": [CODES[0], other],
            }
        )
        js.append(
            {
                **js[0],
                "example_id": desc,
                "review_id": desc,
                "description_sha256": _hash(desc.encode()),
                "sequence": 2,
                "generated_sequence": 2,
                "dispatch_review_sequence": 1,
            }
        )
        witnesses.append(desc)
    check = {
        **audit(CODES[0], js),
        "boundary_review_ids": witnesses,
        "corrective_contrasts": [],
    }
    summary = qualify(rs, js, [check])
    assert summary["decision"] == "needs_repair"
    assert sorted(p["status"] for p in summary["recurring_pairs"]) == [
        "open",
        "resolved",
    ]
    # The previously witnessed override need not recur in the latest audit.
    plan = {"activities": {"0": "first", "1": "second"}, "contrasts": []}
    summary, repair_audits = _wave_evidence(
        pl.from_dicts(rs, infer_schema_length=None),
        pl.from_dicts(js, infer_schema_length=None),
        pl.DataFrame([check]),
        wave=1,
    )
    slots = {j["review_id"]: r["slot"] for j, r in zip(js, rs, strict=True)}
    repairs = _repairs(summary, repair_audits, {CODES[0]: plan}, slots)
    confusion = [r for r in repairs if r["reason"] == "confusion"]
    assert len(confusion) == 1 and confusion[0]["slot"] in (24, 25)
    repair = confusion[0]["contrast"]
    assert repair["source_locators"] == [CODES[0], repair["alternative_code"]]


def test_review_state_reports_stop_after_sparse_opening_sequence(monkeypatch):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import scale_review

    history = scale_review.ReviewHistory(
        qualifications=[
            {"sequence": 4, "failed_rate_waves": ["4"]},
            {"sequence": 8, "failed_rate_waves": [], "decision": "pass"},
            {
                "sequence": 9,
                "failed_rate_waves": ["7"],
                "decision": "stop",
                "repairs": [],
            },
        ],
        sequences={"w007-r1-initial": 9},
    )
    ledger = SimpleNamespace(
        opening=SimpleNamespace(sequence=8),
        manifest=pl.DataFrame({"code": ["111111"], "wave": [7]}),
    )
    monkeypatch.setattr(scale_review, "_gather", lambda *_: history)

    state = scale_review.review_state(ledger, ("w007-r1-initial",))

    assert state.first_stopped_wave == 7
