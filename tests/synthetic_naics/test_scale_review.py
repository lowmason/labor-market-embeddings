import json

import polars as pl
import pytest
from test_scale_ledger import CODES, dispatch, ingest, response, run  # noqa: F401

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.review import FORMATS, packets
from labor_market_embeddings.synthetic_naics.scale_review import (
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


def test_cli_locks_distinct_reviews_then_activity_evidence(run):  # noqa: F811
    batch, req = dispatch(run)
    ingest(run, batch, response(req))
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
        dispatch(run, wave=2)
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
    history = read_review_history(run)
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
        read_review_history(run)
    summary.write_bytes(original_summary)
    receipt.write_bytes(original_receipt)
    dispatch(run, wave=2)
    path = payload("review-secondary", "packet.jsonl")
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest"):
        read_review_history(run)


def test_pure_wave_accepts_original_screen_and_rejects_changed_description():
    rs, js = rows()
    for r in rs:
        del r["initial_eligible"]
    assert qualify(rs, js, [audit(CODES[0], js)])["decision"] == "pass"
    rs[10]["description"] += " changed"
    with pytest.raises(ValueError, match="digest"):
        qualify(rs, js, [audit(CODES[0], js)])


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


def complete_tranche(ledger, wave, round_no, wrong_texts=(), *, unsupported=False):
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
    args += [
        "--judgments",
        write("decisions.jsonl", decisions),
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
                "diversity_verified": True,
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
