"""Check the held Wave 10 evidence gates with synthetic fixtures."""

import hashlib
import json
import shutil
from types import SimpleNamespace

import polars as pl
import pytest


@pytest.fixture
def source():
    from labor_market_embeddings.synthetic_naics import scale_wave10_requalification

    return scale_wave10_requalification


def test_changed_plan15_pass_fails_before_inner_replay(tmp_path, monkeypatch, source):
    path = tmp_path / "scale-2022-wave9-requalification/scoped-pass/receipt.json"
    path.parent.mkdir(parents=True)
    pin = hashlib.sha256(b"approved").hexdigest()
    path.write_bytes(b"substituted")
    monkeypatch.setattr(source, "PINS", {str(path.relative_to(tmp_path)): pin})

    with pytest.raises(ValueError, match="Digest mismatch"):
        source.verify_wave10_stop(tmp_path)

    assert not (tmp_path / source.RUN_NAME).exists()


@pytest.mark.parametrize("omission", ["dispatch", "row"])
def test_missing_repair_attempt_is_rejected(source, omission):
    current = dict(zip(source.HELD_TRANCHES, (2500, 152, 26), strict=True))
    source._check_request_counts(current)
    terminal = source.HELD_TRANCHES[-1]
    if omission == "dispatch":
        current.pop(terminal)
    else:
        current[terminal] -= 1

    with pytest.raises(ValueError, match="request|attempt"):
        source._check_request_counts(current)


@pytest.mark.parametrize(
    ("field", "replacement"), [("decision", "pass"), ("sequence", 34)]
)
def test_terminal_decision_is_bound_to_the_final_screen(source, field, replacement):
    first_round = {
        "eligible": 2498,
        "attempted": 2500,
        "overall": {"exact": 2465, "reviewed": 2498},
        "by_format": {
            "short_phrase": {"exact": 783, "reviewed": 798},
            "compact_description": {"exact": 890, "reviewed": 900},
            "owner_style": {"exact": 492, "reviewed": 500},
            "close_code": {"exact": 300, "reviewed": 300},
        },
    }
    summary = {
        "wave": 10,
        "dispatch": source.HELD_TRANCHES[-1],
        "sequence": 35,
        "decision": "stop",
        "failed_rate_waves": [],
        "exhausted_semantic_codes": ["334418"],
        "recurring_pairs": [{"status": "resolved"}] * 16,
        "quota_deficits": [None] * 284,
        "first_round": first_round,
        "wave_rates": {"10": first_round},
    }
    signed_screen = {"sequence": 35}
    source._check_terminal(summary, signed_screen)

    with pytest.raises(ValueError, match="held qualification"):
        source._check_terminal({**summary, field: replacement}, signed_screen)


def test_replay_rejects_changed_selected_row(tmp_path, monkeypatch, source):
    ledger = SimpleNamespace(root=tmp_path / source.RUN, prepare_sha256="prepare")
    relative = f"assemblies/{source.ASSEMBLY}"
    archived = {
        "candidates.jsonl": b'{"example_id":"synthetic","description":"held"}\n'
    }
    receipt = {
        "schema_version": 1,
        "stage": "assemblies",
        "prepare_sha256": "prepare",
        "files": {name: source._hash(raw) for name, raw in archived.items()},
    }
    directory = ledger.root / relative
    directory.mkdir(parents=True)
    (directory / "receipt.json").write_bytes(source._json(receipt))
    for name, raw in archived.items():
        (directory / name).write_bytes(raw)
    monkeypatch.setattr(
        source,
        "PINS",
        {f"{source.ASSEMBLY_PATH}/receipt.json": source._hash(source._json(receipt))},
    )
    sink = source._ReceiptReplay(ledger)
    assert sink._publish_node(relative, {}, archived) == receipt

    with pytest.raises(ValueError, match="differs"):
        sink._publish_node(
            relative,
            {},
            {
                "candidates.jsonl": b'{"example_id":"synthetic","description":"different"}\n'
            },
        )
    assert (directory / "candidates.jsonl").read_bytes() == archived["candidates.jsonl"]


@pytest.mark.parametrize("change", ["missing", "changed_field"])
def test_predecessor_witness_must_survive_field_for_field(source, change):
    previous = pl.DataFrame({"example_id": ["held"], "judgment_sha256": ["old"]})
    corpus = pl.concat(
        [previous, pl.DataFrame({"example_id": ["added"], "judgment_sha256": ["new"]})]
    )
    assert source._predecessor_ids(corpus, previous) == ["held"]
    if change == "missing":
        corpus = corpus.tail(1)
    else:
        corpus = corpus.with_columns(pl.lit("new").alias("judgment_sha256"))

    with pytest.raises(ValueError, match="predecessor"):
        source._predecessor_ids(corpus, previous)


def test_all_accepted_recurring_pair_witnesses_must_survive(source):
    pairs = [
        {
            "codes": ["111111", "111112"],
            "status": "resolved",
            "affected_codes": ["111111"],
            "resolution_review_ids": {"111111": ["review-a", "review-b"]},
        }
    ]
    judgments = {
        "review-a": {"example_id": "a", "outcome": "exact", "independent_exact": True},
        "review-b": {"example_id": "b", "outcome": "exact", "independent_exact": True},
    }
    selected = {
        eid: {"code": "111111", "alternative_code": "111112", "format": "close_code"}
        for eid in ("a", "b")
    }
    assert source._boundary_groups(pairs, judgments, selected) == [["a", "b"]]
    selected.pop("b")

    with pytest.raises(ValueError, match="recurring-pair witness"):
        source._boundary_groups(pairs, judgments, selected)


@pytest.fixture
def scope_inputs(tmp_path, monkeypatch, source):
    refs = {
        "2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!762": "same_operation",
        **{
            f"2022_NAICS_Index_File.xlsx:2022NAICS!{row}": relation
            for row, relation in {
                10259: "direct_operation",
                10260: "board_application",
                10262: "indexed_product_only",
                10263: "board_application",
                10265: "direct_operation",
            }.items()
        },
    }
    boundaries = {
        code: {
            "locator": f"2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!{row}",
            "rationale": "The adjacent primary operation differs from loading boards.",
        }
        for code, row in {"334412": 758, "334413": 759, "334111": 743}.items()
    }
    references = pl.DataFrame(
        [
            {
                "code": "334418",
                "locator": key,
                "kind": "definition" if i == 0 else "index",
                "text": f"Reference number {i}",
            }
            for i, key in enumerate(refs)
        ]
        + [
            {
                "code": "334418",
                "locator": next(iter(refs)),
                "kind": "title",
                "text": "Printed Circuit Assembly Manufacturing",
            }
        ]
        + [
            {
                "code": code,
                "locator": value["locator"],
                "kind": "definition",
                "text": f"Adjacent industry {code}",
            }
            for code, value in boundaries.items()
        ]
    )
    witnesses = {1, 4, 23, 24, 25}
    corpus, audited, judged = [], [], []
    qualification = source.PINS[f"{source.QUALIFICATION}/receipt.json"]
    corpus_pin = source.PINS[f"{source.RELEASE_PATH}/corpus.parquet"]
    for slot in range(1, 26):
        eid = source._hash(f"example-{slot}".encode())
        rid = source._hash(f"review-{slot}".encode())
        second = source._hash(f"second-{slot}".encode()) if slot in witnesses else None
        description = f"Mount electronic parts to circuit cards at bench {slot}."
        digest = source._hash(description.encode())
        activity = "activity_2" if slot % 2 == 0 else "activity_1"
        receipt = source._hash(f"receipt-{slot}".encode())
        corpus.append(
            {
                "code": "334418",
                "slot": slot,
                "example_id": eid,
                "description": description,
                "activity_id": activity,
                "format": source.scale_release.SLOT_FORMAT[slot],
                "activity_sha256": qualification,
                "judgment_sha256": receipt,
                "generation_config": '{"worker_id":"ordinary-generator"}',
            }
        )
        judged.append(
            {
                "example_id": eid,
                "review_id": rid,
                "second_review_id": second,
                "independent_exact": bool(second),
                "description_sha256": digest,
                "judgment_sha256": receipt,
                "outcome": "exact",
                "assigned_code": "334418",
            }
        )
        audited.append(
            {
                "slot": slot,
                "example_id": eid,
                "description_sha256": digest,
                "historical_activity_id": activity,
                "review_id": rid,
                "second_review_id": second,
                "operation_id": "component_loading",
                "coverage_confirmed": True,
                "cue": "Mount electronic parts to circuit cards",
                "direct_component_loading": slot in witnesses - {4},
            }
        )
    historical = {
        "code": "334418",
        "activity_sha256": qualification,
        "independent_of_generation": True,
        "confirmed_activity_ids": ["activity_1", "activity_2"],
        "review_ids": [r["review_id"] for r in judged],
        "rejected_review_ids": [],
    }
    history = SimpleNamespace(
        judged=pl.DataFrame(judged), activities=pl.DataFrame([historical])
    )
    attempts = pl.DataFrame(
        [
            {
                **r,
                "response_status": "generated",
                "wave": 10,
                "round": 1,
                "mechanically_eligible": True,
            }
            for r in corpus
        ]
        + [
            {
                **corpus[9],
                "example_id": "rejected-example",
                "description": "Resurface and apply a new finish to an electronic plate.",
                "response_status": "generated",
                "wave": 9,
                "round": 2,
                "mechanically_eligible": False,
            }
        ]
    )
    stop = SimpleNamespace(
        ledger=SimpleNamespace(
            config={"review_seed": 20221205},
            _passed={"ordinary-designer"},
            manifest=pl.DataFrame({"code": sorted({"334418", *boundaries})}),
            references=references,
        ),
        corpus=pl.DataFrame(corpus),
        review_history=history,
        references=references,
        attempts=attempts,
        protected_ids=frozenset(),
        assembly_sha256="held-assembly",
    )
    record = {
        "schema_version": 1,
        "code": "334418",
        "reviewer_id": "source-reviewer",
        "independent": True,
        "disposition": "scope_exception",
        "references_sha256": source.PINS["scale-2022/references.parquet"],
        "held_corpus_sha256": corpus_pin,
        "qualification_sha256": qualification,
        "operation": {
            "id": "component_loading",
            "description": "Populate circuit boards with components.",
            "observable_cues": ["Mounting chips on prepared cards."],
        },
        "eligible_sources": {
            key: {"relation": value, "rationale": f"Assessed {value}."}
            for key, value in refs.items()
        },
        "boundaries": boundaries,
        "rationale": "The eligible sources describe component loading or its output.",
        "second_activity": None,
        "witness_ids": [r["example_id"] for r in audited if r["slot"] in witnesses],
    }
    audit = {
        "schema_version": 1,
        "code": "334418",
        "auditor_id": "activity-auditor",
        "independent": True,
        "source_sha256": "",
        "held_corpus_sha256": corpus_pin,
        "qualification_sha256": qualification,
        "rows": audited,
    }
    stop.artifact_root = tmp_path
    run = stop.artifact_root / source.RUN_NAME
    (run / "scope-inputs").mkdir(parents=True)

    def approve():
        source_raw = source._json(record)
        audit["source_sha256"] = source._hash(source_raw)
        audit_raw = source._json(audit)
        (run / "scope-inputs" / "source.json").write_bytes(source_raw)
        (run / "scope-inputs" / "activity-audit.json").write_bytes(audit_raw)
        monkeypatch.setattr(
            source, "SCOPE_SOURCE_SHA256", source._hash(source_raw), raising=False
        )
        monkeypatch.setattr(
            source, "SCOPE_ACTIVITY_SHA256", source._hash(audit_raw), raising=False
        )

    return stop, run, record, audit, approve


def test_scope_exception_qualifies_without_requests_and_replays(scope_inputs, source):
    stop, run, _, _, approve = scope_inputs
    approve()
    before = stop.corpus.to_dicts()
    decision = source.verify_scope_decision(stop, run)
    evidence = source.qualify_target(stop, run, decision)
    sealed = {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}

    assert decision.disposition == "scope_exception"
    assert evidence.status == "pass"
    assert evidence.request_count == 0
    assert evidence.attempt is None
    assert len(evidence.crosswalk) == 25
    assert stop.corpus.to_dicts() == before
    assert not (run / "target-requests").exists()
    assert source.qualify_target(stop, run, decision) == evidence
    assert {
        p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()
    } == sealed


def test_read_only_scope_replay_requires_sealed_qualification(scope_inputs, source):
    stop, run, _, _, approve = scope_inputs
    approve()
    decision = source.verify_scope_decision(stop, run)

    with source._target_lock(run), pytest.raises(FileNotFoundError):
        source._qualify_target(stop, run, decision, existing_only=True)

    assert not (run / "target-qualification").exists()


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("missing citation", "citation"),
        ("changed citation", "citation"),
        ("unsupported exception", "exception"),
        ("missing witness", "witness"),
        ("missing audit", "coverage"),
        ("changed historical activity", "coverage"),
        ("changed description digest", "coverage"),
        ("overlapping signers", "Independent"),
    ],
)
def test_scope_gate_rejects_invalid_signed_evidence(
    scope_inputs, source, defect, message
):
    stop, run, record, audit, approve = scope_inputs
    citations = record["eligible_sources"]
    if defect == "missing citation":
        citations.pop(next(iter(citations)))
    elif defect == "changed citation":
        citations["wrong-source"] = citations.pop(next(iter(citations)))
    elif defect == "unsupported exception":
        citations[next(iter(citations))]["relation"] = "separate_operation"
    elif defect == "missing witness":
        record["witness_ids"].pop()
    elif defect == "missing audit":
        audit["rows"].pop()
    elif defect == "changed historical activity":
        audit["rows"][0]["historical_activity_id"] = "different_activity"
    elif defect == "changed description digest":
        audit["rows"][0]["description_sha256"] = "0" * 64
    else:
        audit["auditor_id"] = record["reviewer_id"].upper()

    approve()
    with pytest.raises(ValueError, match=message):
        source.verify_scope_decision(stop, run)


def test_scope_signer_cannot_have_generated_only_a_rejected_attempt(
    scope_inputs, source
):
    stop, run, record, _, approve = scope_inputs
    stop.attempts = stop.attempts.with_columns(
        pl.when(pl.col("example_id") == "rejected-example")
        .then(pl.lit('{"worker_id":"Historical Rejected Generator"}'))
        .otherwise(pl.col("generation_config"))
        .alias("generation_config")
    )
    record["reviewer_id"] = " historical rejected generator "
    approve()
    with pytest.raises(ValueError, match="Independent source and activity signers"):
        source.verify_scope_decision(stop, run)


def _second_activity(record):
    return {
        "id": "expanded_operation",
        "production_action": "Engineer an independent circuit operation for a synthetic test.",
        "inputs": "An existing electronic assembly and specialist material.",
        "output": "A physically transformed assembly with a separate function.",
        "observable_cue": "Write the separate physical transformation and resulting assembly.",
        "primary_boundary": "State that manufacturing the assembly is the primary activity.",
        "basis": "distinct_production_operation",
        "source_locator": next(iter(record["eligible_sources"])),
    }


def test_different_board_product_cannot_authorize_generation(scope_inputs, source):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = {
        **_second_activity(record),
        "basis": "board_application",
    }
    approve()

    with pytest.raises(ValueError, match="distinct production"):
        source.verify_scope_decision(stop, run)


def test_second_activity_uses_lowest_unreserved_slot(scope_inputs, source):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = _second_activity(record)
    record["eligible_sources"][record["second_activity"]["source_locator"]][
        "relation"
    ] = "separate_operation"
    stop.protected_ids = {stop.corpus.row(9, named=True)["example_id"]}
    approve()

    decision = source.verify_scope_decision(stop, run)

    assert decision.slot == 12
    assert decision.incumbent_id == stop.corpus.row(11, named=True)["example_id"]
    stop.protected_ids.update(
        stop.corpus.row(slot - 1, named=True)["example_id"] for slot in (12, 14, 16)
    )
    assert source.verify_scope_decision(stop, run).slot is None


def _approve_replacement(
    run, source, monkeypatch, decision, *, distinct=True, slot=None, incumbent=None
):
    design = {
        "schema_version": 1,
        "code": "334418",
        "source_sha256": decision.source_sha256,
        "activity_audit_sha256": decision.audit_sha256,
        "slot": decision.slot if slot is None else slot,
        "incumbent_id": decision.incumbent_id if incumbent is None else incumbent,
        "format": "compact_description",
        "designer_id": "designer",
        "generator_id": "generator",
    }
    design_raw = source._json(design)
    (run / "scope-inputs" / "design.json").write_bytes(design_raw)
    monkeypatch.setattr(source, "SCOPE_DESIGN_SHA256", source._hash(design_raw))
    design_audit = {
        "schema_version": 1,
        "code": "334418",
        "design_sha256": source._hash(design_raw),
        "source_sha256": decision.source_sha256,
        "activity_audit_sha256": decision.audit_sha256,
        "slot": design["slot"],
        "incumbent_id": design["incumbent_id"],
        "operation_id": "expanded_operation",
        "auditor_id": "design-auditor",
        "primary_reviewer_id": "primary-reviewer",
        "secondary_reviewer_id": "secondary-reviewer",
        "candidate_activity_auditor_id": "new-activity-auditor",
        "production_action_distinct": distinct,
        "observable_discriminator_confirmed": distinct,
        "primary_boundary_confirmed": True,
        "rationale": "The action identifies a transformation separate from forming the populated assembly."
        if distinct
        else "Both designs populate circuit boards. Only the board product changes.",
    }
    audit_raw = source._json(design_audit)
    (run / "scope-inputs" / "design-audit.json").write_bytes(audit_raw)
    monkeypatch.setattr(
        source, "SCOPE_DESIGN_AUDIT_SHA256", source._hash(audit_raw), raising=False
    )


def test_independent_design_audit_vetoes_product_swap(
    scope_inputs, source, monkeypatch
):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = {
        **_second_activity(record),
        "production_action": "Mount logic and motor-drive chips on plotter controller boards.",
        "inputs": "Prepared circuit boards and logic components.",
        "output": "Populated plotter controller boards.",
        "observable_cue": "The finished populated board controls a plotter.",
    }
    record["eligible_sources"][record["second_activity"]["source_locator"]][
        "relation"
    ] = "separate_operation"
    approve()
    decision = source.verify_scope_decision(stop, run)
    _approve_replacement(run, source, monkeypatch, decision, distinct=False)

    with pytest.raises(ValueError, match="distinct production"):
        source.prepare_target_request(stop, run, decision)

    assert not (run / "target-requests").exists()


def test_design_cannot_reassign_a_protected_incumbent(
    scope_inputs, source, monkeypatch
):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = _second_activity(record)
    record["eligible_sources"][record["second_activity"]["source_locator"]][
        "relation"
    ] = "separate_operation"
    incumbent = stop.corpus.row(9, named=True)["example_id"]
    stop.protected_ids = {incumbent}
    approve()
    decision = source.verify_scope_decision(stop, run)
    _approve_replacement(
        run, source, monkeypatch, decision, slot=10, incumbent=incumbent
    )

    with pytest.raises(ValueError, match="authorized slot"):
        source.prepare_target_request(stop, run, decision)

    assert not (run / "target-requests").exists()


@pytest.mark.parametrize("alias", ["copied run", "symlink"])
def test_scoped_budget_cannot_reopen_through_another_run(
    scope_inputs, source, monkeypatch, alias
):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = _second_activity(record)
    record["eligible_sources"][record["second_activity"]["source_locator"]][
        "relation"
    ] = "separate_operation"
    approve()
    decision = source.verify_scope_decision(stop, run)
    _approve_replacement(run, source, monkeypatch, decision)
    request = source.prepare_target_request(stop, run, decision)
    other = run.with_name("second-run")
    if alias == "copied run":
        shutil.copytree(run, other)
    else:
        other.symlink_to(run, target_is_directory=True)
    with pytest.raises(ValueError, match="sole canonical"):
        source.prepare_target_request(stop, other, decision)
    assert source.prepare_target_request(stop, run, decision) == request


@pytest.mark.parametrize(
    "case",
    [
        "rejected history",
        "generator error",
        "missing response",
        "invalid response",
        "reviewer overlap",
        "wrong reviewer",
        "malformed vote",
        "malformed rationale",
        "extra vote fields",
        "disagreement",
        "wrong audit incumbent",
        "lost screen",
        "lost packet",
        "lost response",
        "lost response and descendants",
        "interrupted before review",
        "interrupted after review",
        "lost completed review",
        "pass",
    ],
)
def test_scoped_attempt_is_sealed_with_one_outcome(
    scope_inputs, source, monkeypatch, case
):
    stop, run, record, _, approve = scope_inputs
    record["disposition"] = "second_activity"
    record["second_activity"] = _second_activity(record)
    record["eligible_sources"][record["second_activity"]["source_locator"]][
        "relation"
    ] = "separate_operation"
    approve()
    decision = source.verify_scope_decision(stop, run)
    _approve_replacement(run, source, monkeypatch, decision)
    request = source.prepare_target_request(stop, run, decision)
    generated = "Technicians physically reconfigure electronic assemblies by bonding a new conductive structure."
    if case == "rejected history":
        generated = stop.attempts.row(-1, named=True)["description"]
    response = {
        "example_id": request["example_id"],
        "generator_id": "generator",
        "model_version": "test-model",
        "description": None if case == "generator error" else generated,
        "error": "generation failed" if case == "generator error" else None,
    }
    packets = {}
    if case != "missing response":
        submitted = (
            {"unexpected": "untrusted free text"}
            if case == "invalid response"
            else response
        )
        packets = source.prepare_target_reviews(stop, run, decision, submitted)
    if case in {
        "reviewer overlap",
        "wrong reviewer",
        "malformed vote",
        "malformed rationale",
        "extra vote fields",
        "disagreement",
        "wrong audit incumbent",
        "lost screen",
        "lost packet",
        "lost response",
        "lost response and descendants",
        "interrupted before review",
        "interrupted after review",
        "lost completed review",
        "pass",
    }:
        for phase, packet in packets.items():
            assert set(packet) == {"review_id", "description"}
            review = {
                "review_id": packet["review_id"],
                "description_sha256": source._hash(generated.encode()),
                "review_pass": phase,
                "rationale": "Observed the separately specified assembly operation.",
                "assigned_code": "334412"
                if case == "disagreement" and phase == "secondary"
                else "334418",
                "reference_locator": next(iter(record["eligible_sources"])),
                "reviewer_id": "primary-reviewer"
                if phase == "primary" or case == "reviewer overlap"
                else "secondary-reviewer",
            }
            if phase == "secondary" and case == "wrong reviewer":
                review["reviewer_id"] = "fresh-but-unauthorized-reviewer"
            if phase == "secondary" and case == "malformed vote":
                review = ["untrusted free text"]
            if phase == "secondary" and case == "malformed rationale":
                review["rationale"] = ["invalid review rationale"]
            if phase == "secondary" and case == "extra vote fields":
                review["unexpected"] = "untrusted free text"
            (run / "scope-inputs" / f"{phase}.json").write_bytes(source._json(review))
        if case in {
            "pass",
            "wrong audit incumbent",
            "lost screen",
            "lost packet",
            "lost response",
            "lost response and descendants",
            "interrupted before review",
            "interrupted after review",
            "lost completed review",
        }:
            audit = {
                "auditor_id": "new-activity-auditor",
                "example_id": request["example_id"],
                "description_sha256": source._hash(generated.encode()),
                "operation_id": "expanded_operation",
                "incumbent_id": "other held row"
                if case == "wrong audit incumbent"
                else decision.incumbent_id,
                "reference_locator": record["second_activity"]["source_locator"],
                "operation_confirmed": True,
                "primary_work_confirmed": True,
                "substantive_contrast": True,
                "cue": "Bonds a new conductive structure.",
                "boundary_confirmed": True,
            }
            (run / "scope-inputs" / "candidate-activity.json").write_bytes(
                source._json(audit)
            )
    else:
        assert packets == {}

    lost = {"lost screen": "target-screen", "lost packet": "target-primary"}.get(case)
    if lost:
        shutil.rmtree(run / lost)

    if case.startswith("lost response"):
        archived_response = run.parent / "archived-response"
        shutil.move(run / "target-response", archived_response)
        if case == "lost response and descendants":
            for stage in ("target-screen", "target-primary", "target-secondary"):
                shutil.rmtree(run / stage)
        assert source.prepare_target_reviews(stop, run, decision, response) == {}
        assert not (run / "target-response").exists()

    interrupted = {
        "interrupted before review": source.TARGET_REVIEW,
        "interrupted after review": source.TARGET_QUALIFICATION,
    }.get(case)
    if interrupted:
        publish = source._publish_node

        def interrupted_publish(root, stage, *args, **kwargs):
            if stage == interrupted:
                raise OSError("Simulated interruption")
            return publish(root, stage, *args, **kwargs)

        with monkeypatch.context() as interrupted_run:
            interrupted_run.setattr(source, "_publish_node", interrupted_publish)
            with pytest.raises(OSError, match="Simulated interruption"):
                source.qualify_target(stop, run, decision)
    if interrupted or case == "lost completed review":
        if case == "lost completed review":
            assert source.qualify_target(stop, run, decision).status == "pass"
        public_review = run / source.TARGET_REVIEW
        backup = run.parent / "original-target-reviews"
        terminal = run / source.TARGET_QUALIFICATION / "receipt.json"
        terminal_before = terminal.read_bytes() if terminal.exists() else None
        hold = run / "target-review-hold"
        if public_review.exists():
            public_review.rename(backup)
        with source._target_lock(run), pytest.raises(FileNotFoundError):
            source._qualify_target(stop, run, decision, existing_only=True)
        assert not hold.exists()
        with pytest.raises(ValueError, match="Scoped review custody"):
            source.qualify_target(stop, run, decision)
        assert json.loads((hold / "status.json").read_bytes()) == {
            "status": "hold",
            "reason": "review_evidence_loss",
        }
        hold_before = (hold / "receipt.json").read_bytes()
        parents = json.loads(hold_before)["parents"]
        assert parents == {
            "requests": source._hash(
                (run / source.TARGET_REQUESTS / "receipt.json").read_bytes()
            ),
            "screen": source._hash(
                (run / source.TARGET_SCREEN / "receipt.json").read_bytes()
            ),
        }
        assert not public_review.exists()
        if backup.exists():
            backup.rename(public_review)
        with pytest.raises(ValueError, match="Scoped review custody"):
            source.qualify_target(stop, run, decision)
        with pytest.raises(ValueError, match="Scoped review custody"):
            source.prepare_target_request(stop, run, decision)
        with pytest.raises(ValueError, match="Scoped review custody"):
            source.prepare_target_reviews(stop, run, decision, response)
        assert (hold / "receipt.json").read_bytes() == hold_before
        if terminal_before is not None:
            assert terminal.read_bytes() == terminal_before
        return

    result = source.qualify_target(stop, run, decision)

    if case.startswith("lost response"):
        assert result.status == "hold"
        assert result.request_count == 1
        assert result.attempt is None
        assert result.displaced_id is None
        assert source.qualify_target(stop, run, decision) == result
        assert not (run / "target-response").exists()
        shutil.move(archived_response, run / "target-response")
        assert source.prepare_target_reviews(stop, run, decision, response) == {}
        assert source.qualify_target(stop, run, decision) == result
        with source._target_lock(run):
            assert (
                source._qualify_target(stop, run, decision, existing_only=True)
                == result
            )
        return

    if lost:
        assert not (run / lost).exists()
        assert result.attempt["rejection_reasons"] == ["screen_evidence_loss"]
    assert result.status == ("pass" if case == "pass" else "hold")
    assert result.request_count == 1
    assert result.attempt["example_id"] == request["example_id"]
    assert result.displaced_id == (decision.incumbent_id if case == "pass" else None)
    if case in {
        "malformed vote",
        "malformed rationale",
        "extra vote fields",
        "reviewer overlap",
        "wrong reviewer",
    }:
        reviewed = json.loads((run / "target-reviews" / "reviews.json").read_bytes())
        assert set(reviewed) == {"primary"}
    if case in {"invalid response", "missing response"}:
        assert result.attempt["response_status"] == "generation_error"
        assert (
            "untrusted free text"
            not in (run / "target-response" / "response.json").read_text()
        )
    for name in ("primary", "secondary", "candidate-activity"):
        (run / "scope-inputs" / f"{name}.json").unlink(missing_ok=True)
    assert source.qualify_target(stop, run, decision) == result
    with source._target_lock(run):
        assert source._qualify_target(stop, run, decision, existing_only=True) == result
    if case == "pass":
        shutil.rmtree(run / "target-reviews")
        with source._target_lock(run), pytest.raises(FileNotFoundError):
            source._qualify_target(stop, run, decision, existing_only=True)
        assert not (run / "target-reviews").exists()
    with pytest.raises(ValueError, match="Digest mismatch|Conflicting immutable"):
        source.prepare_target_reviews(
            stop, run, decision, {**response, "model_version": "retry"}
        )
