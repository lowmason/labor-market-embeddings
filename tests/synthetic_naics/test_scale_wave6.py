"""Fictional execution data with source-owned initial requests."""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import polars as pl
import pytest
from test_scale_ledger import CODES, dispatch, ingest, plan, response, run  # noqa: F401
from test_scale_review import complete_tranche

from labor_market_embeddings.synthetic_naics import scale_cli, scale_resume, scale_wave5
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_ledger import ScaleLedger
from labor_market_embeddings.synthetic_naics.scale_release import _current_selection
from labor_market_embeddings.synthetic_naics.scale_review import (
    read_review_history,
)

OLD, NEW = CODES
ANOTHER = "110003"


def args_dispatch(round_no):
    return f"w006-r{round_no}-{'initial' if round_no == 1 else 'repair'}"


def execution_command(path):
    scale_cli.main(["execute-wave6", "--run-dir", str(path)])


@pytest.fixture
def opening(tmp_path, run, request):  # noqa: F811
    batch, requests = dispatch(run)
    ingest(run, batch, response(requests))
    run.screen(1, 1, "initial")
    complete_tranche(run, 1, 1)
    corpus = _current_selection(run)[0].with_columns(
        pl.when(pl.col("slot") == 1)
        .then(pl.lit(_hash(b"original row-specific activity provenance")))
        .otherwise(pl.col("activity_sha256"))
        .alias("activity_sha256")
    )
    screen = run.read_screen(1, 1)[0].with_columns(pl.lit("parent").alias("origin"))
    history = read_review_history(run)
    rates = history.qualifications[-1]["wave_rates"]["1"]
    report = {
        "precomparison_pass": True,
        "historical_wave_rates": {str(w): rates for w in range(1, 6)},
        "quota_deficits": [],
        "activity_coverage": {
            OLD: {"passes": True, "incumbent": corpus["example_id"][:2].to_list()}
        },
        "recurring_pairs": [],
        "activity_sha256": _hash(b"independent activity"),
    }
    history.sequences["w005-requalified"] = 2
    history.qualifications[-1]["wave_rates"] = report["historical_wave_rates"]
    run.opening = SimpleNamespace(
        plans={OLD: plan(OLD, NEW)},
        spent=set(),
        fresh_reviews=set(),
        request_order={},
        source_roots={},
        sequence=0,
        original_request=None,
        check_coverage=lambda *args: None,
    )
    root = tmp_path / scale_wave5.RUN_NAME / "dispatch"
    root.mkdir(parents=True)
    manifest = run.manifest.with_columns(
        pl.when(pl.col("code") == NEW).then(6).otherwise(1).alias("wave")
    )
    source = SimpleNamespace(
        root=root.parent / "cohort",
        references=pl.concat(
            [
                run.references,
                run.references.filter(pl.col("code") == OLD).with_columns(
                    pl.lit(scale_wave5._definition(19)).alias("locator")
                ),
            ]
        ),
        manifest=manifest,
        design={},
        parent=SimpleNamespace(
            root=run.root,
            config=run.config,
            opening=run.opening,
            read_requests=lambda *_: ({},),
            _names=run._names,
            _verify=run._verify,
        ),
        parent_history=history,
        read_full_screen=lambda: screen,
        _names=lambda stage: [],
    )
    proof = _json({"decision": "pass", "stage": "wave5-requalification"})
    binding = {"files": {scale_resume.WAVE5_PROOF: _hash(proof)}}
    design = {NEW: plan(NEW, OLD)}
    if getattr(request, "param", False):
        source.references = pl.concat(
            [
                source.references,
                pl.DataFrame(
                    {
                        "code": [ANOTHER],
                        "text": ["Fictional third taxonomy"],
                        "kind": ["definition"],
                        "locator": [ANOTHER],
                    }
                ),
            ]
        )
        source.manifest = pl.concat(
            [
                source.manifest,
                pl.DataFrame({"code": [ANOTHER], "sector_code": ["11"], "wave": [6]}),
            ],
            how="vertical_relaxed",
        )
        design[ANOTHER] = plan(ANOTHER, OLD)
    original = scale_resume.Wave5Dispatch(root, source, design, binding)
    meta, files = original._initial_request()
    receipt = ScaleLedger._publish_node(
        original, scale_resume.WAVE6_REQUEST, meta, files
    )
    (root / "receipt.json").write_bytes(_json(binding))
    proof_path = root / scale_resume.WAVE5_PROOF
    proof_path.parent.mkdir(parents=True)
    proof_path.write_bytes(proof)
    return (
        tmp_path / "scale-2022-wave6-execution",
        root,
        source,
        design,
        binding,
        proof,
        receipt,
        (corpus, report, history),
    )


@pytest.fixture
def execution(opening, monkeypatch):
    from labor_market_embeddings.synthetic_naics import scale_wave5_release, scale_wave6

    output, root, source, design, binding, proof, receipt, selection = opening

    @contextmanager
    def sources(path):
        assert path == root
        yield source, design, binding, proof

    monkeypatch.setattr(scale_wave6, "_wave5_sources", sources)
    monkeypatch.setattr(scale_wave6, "PASS_SHA256", _hash(proof))
    monkeypatch.setattr(scale_wave6, "INITIAL_SHA256", _hash(_json(receipt)))
    monkeypatch.setattr(scale_wave6, "PRIOR_SELECTED", selection[0].height)
    monkeypatch.setattr(scale_wave6, "PRIOR_GAPS", 0)
    monkeypatch.setattr(scale_wave6, "INITIAL_CODE_COUNT", len(design))
    monkeypatch.setattr(scale_wave5, "HELD_CODES", {OLD})
    monkeypatch.setattr(scale_wave5, "INCUMBENT_SLOTS", {OLD: (1, 2)})
    monkeypatch.setattr(scale_wave6, "INCUMBENT_EXCEPTION_DEFINITIONS", {OLD: 19})
    monkeypatch.setattr(scale_wave6, "GRAIN_CULTIVATION_CODE", OLD)
    monkeypatch.setattr(scale_wave5, "build_selection", lambda _: selection)
    monkeypatch.setattr(scale_wave6, "verify_release_artifacts", lambda *_: None)
    monkeypatch.setattr(
        scale_wave5_release, "verify_release_artifacts", lambda *_: None
    )
    execution_command(output)
    return output, root, design, receipt, selection


def test_wave6_execution_command_is_registered(tmp_path, capsys):
    with pytest.raises(FileNotFoundError):
        execution_command(tmp_path / "scale-2022-wave6-execution")
    assert "invalid choice" not in capsys.readouterr().err


def test_initial_copy_preserves_request_bytes_and_rechecks_both_roots(execution):
    output, source, design, receipt, _ = execution
    opened = scale_cli.open_ledger(output)
    key = scale_resume.WAVE6_REQUEST
    assert opened.requests(6, 1, "initial", design) == receipt
    assert opened.read_requests(6, 1)[3] == _hash(_json(receipt))
    assert {p.name: p.read_bytes() for p in (output / key).iterdir()} == {
        p.name: p.read_bytes() for p in (source / key).iterdir()
    }
    for directory in (output, source):
        payload = directory / key / f"{NEW}.jsonl"
        raw = payload.read_bytes()
        payload.write_bytes(raw + b" ")
        with pytest.raises(ValueError, match="Digest"):
            opened.requests(6, 1, "initial", design)
        payload.write_bytes(raw)
        rogue = directory / key / "extra"
        rogue.write_bytes(b"unauthorized")
        with pytest.raises(ValueError, match="inventory"):
            opened.read_requests(6, 1)
        rogue.unlink()
    for directory in (output, source):
        proof = directory / scale_resume.WAVE5_PROOF
        raw = proof.read_bytes()
        proof.unlink()
        with pytest.raises(FileNotFoundError):
            opened.read_requests(6, 1)
        proof.write_bytes(raw)


def test_wave6_inherits_review_and_preserves_original_row_values(execution, capsys):
    from labor_market_embeddings.synthetic_naics.scale_wave6 import verified_execution

    output, _, design, receipt, (prior, report, _) = execution
    with verified_execution(output) as current:
        batch = next(iter(receipt["batches"]))
        rows, _, _ = current.read_batch(batch)
        with pytest.raises(ValueError):
            ingest(current, batch, response(rows).head(24))
        with pytest.raises(ValueError, match="preceding|pending|Replacement"):
            current.requests(6, 2, "repair", design)
        for wrong in (
            (5, 2, "repair"),
            (6, 2, "initial"),
            (6, 4, "repair"),
            (7, 1, "initial"),
        ):
            with pytest.raises(ValueError, match="bounded|Invalid wave or round"):
                current.requests(*wrong, design)
        ingest(current, batch, response(rows))
        current.screen(6, 1, "initial")

    args = ["--run-dir", str(output), "--wave", "6", "--round", "1"]
    scale_cli.main(["review", *args])
    _finish(output, args, auditor="team-primary", reject_auditor=True)
    result = read_review_history(scale_cli.open_ledger(output), require_latest=True)
    assert result.qualifications[-1]["decision"] == "pass"
    assert result.qualifications[-1]["activity_coverage"][OLD]["scope_exception"]
    assert (
        result.qualifications[-1]["activity_coverage"][OLD]["incumbent"]
        == report["activity_coverage"][OLD]["incumbent"]
    )
    coverage = result.qualifications[-1]["activity_coverage"][OLD]
    assert coverage["signed_activity_id"] == "grain_field_cultivation"
    assert coverage["witness_crosswalk"] == [
        {
            "example_id": row["example_id"],
            "historical_activity_id": row["activity_id"],
            "signed_activity_id": "grain_field_cultivation",
        }
        for row in prior.head(2).iter_rows(named=True)
    ]
    assert result.qualifications[-1]["new_primary_reviews"] == 25
    assert result.qualifications[-1]["secondary_reviews"] == 4
    assert result.qualifications[-1]["wave_rates"] == {
        **report["historical_wave_rates"],
        "6": result.qualifications[-1]["first_round"],
    }
    capsys.readouterr()
    scale_cli.main(["assemble", "--run-dir", str(output)])
    capsys.readouterr()
    scale_cli.main(["report", "--run-dir", str(output)])
    path = capsys.readouterr().out.strip()
    actual = pl.read_parquet(f"{path}/corpus.parquet")
    assert actual.filter(pl.col("code") == OLD).equals(prior)
    assert actual.height == 50


def _finish(
    root, args, *, auditor="independent", reject_auditor=False, fail_diversity=False
):
    number = args[args.index("--round") + 1]
    name = f"w006-r{number}-{'initial' if number == '1' else 'repair'}"

    def write(filename, rows):
        file = root / filename
        file.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
        return file

    decisions = []
    for phase in ("primary", "secondary"):
        packet = root / f"review-{phase}" / name / "packet.jsonl"
        for line in packet.read_bytes().splitlines():
            row = json.loads(line)
            decisions.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": f"team-{phase}",
                    "assigned_code": NEW,
                    "rationale": "Fictional labeled work",
                    "reference_locator": NEW,
                    "description_sha256": _hash(row["description"].encode()),
                    "model_version": "fictional",
                    "review_config": {"seed": 9},
                }
            )
    lock = ["qualify", *args, "--judgments", str(write("labels.jsonl", decisions))]
    scale_cli.main(lock)
    lock += ["--resolutions", str(write("empty.jsonl", []))]
    scale_cli.main(lock)
    handoff = json.loads((root / "review-labels" / name / "audit.json").read_bytes())
    checks = [
        {
            "code": code,
            "auditor_id": auditor,
            "independent_of_generation": True,
            "review_ids": [row["review_id"] for row in card["rows"]],
            "rejected_review_ids": [],
            "confirmed_activity_ids": sorted(
                {row["activity_id"] for row in card["rows"]}
            ),
            "scope_exception": card["plan"].get("scope_exception"),
            "diversity_verified": not fail_diversity,
            "rationale": "Fictional activity distinctions",
            "boundary_review_ids": [],
            "corrective_contrasts": [],
        }
        for code, card in handoff.items()
    ]
    if reject_auditor:
        with pytest.raises(ValueError, match="independent"):
            scale_cli.main(lock + ["--activities", str(write("audit.jsonl", checks))])
        for check in checks:
            check["auditor_id"] = "independent"
    scale_cli.main(lock + ["--activities", str(write("audit.jsonl", checks))])


def test_wave6_repairs_are_bounded_by_predecessor_and_frozen_rates(execution):
    from labor_market_embeddings.synthetic_naics.scale_wave6 import verified_execution

    output, _, design, receipt, _ = execution
    batches = receipt["batches"]
    for round_no in range(1, 4):
        tranche = "initial" if round_no == 1 else "repair"
        with verified_execution(output) as current:
            (batch,) = batches
            rows = current.read_batch(batch)[0]
            errors = range(1, 6) if round_no == 1 else ()
            entries = response(rows, errors=errors).with_columns(
                (pl.col("description") + f" attempt {round_no}").alias("description")
            )
            if round_no == 2:
                with pytest.raises(ValueError, match="independent"):
                    current.ingest(
                        batch,
                        entries.write_ndjson().encode(),
                        "fixture-model",
                        {"worker_id": "TEAM-PRIMARY"},
                    )
                assert not (output / "responses" / batch).exists()
            ingest(current, batch, entries)
            current.screen(6, round_no, tranche)
        args = [
            "--run-dir",
            str(output),
            "--wave",
            "6",
            "--round",
            str(round_no),
            "--tranche",
            tranche,
        ]
        scale_cli.main(["review", *args])
        _finish(output, args, fail_diversity=True)
        opened = scale_cli.open_ledger(output)
        history = read_review_history(opened, require_latest=True)
        decision = history.qualifications[-1]
        assert decision["first_round"]["attempted"] == 25
        assert decision["first_round"]["overall"]["reviewed"] == 20
        if round_no < 3:
            assert decision["decision"] == "needs_repair"
            repair = opened.requests(6, round_no + 1, "repair", design)
            assert 1 <= repair["attempted"] <= 5
            assert opened.requests(6, round_no + 1, "repair", design) == repair
            evidence = (
                output / "qualifications" / args_dispatch(round_no) / "activities.jsonl"
            )
            raw = evidence.read_bytes()
            evidence.unlink()
            with pytest.raises(FileNotFoundError):
                opened.requests(6, round_no + 1, "repair", design)
            evidence.write_bytes(raw)
            batches = repair["batches"]
        else:
            assert decision["decision"] == "stop"
            assert decision["exhausted_semantic_codes"] == [NEW]


def test_wave6_collision_holds_earlier_wave_witness_loss(execution):
    from labor_market_embeddings.synthetic_naics.scale_wave6 import verified_execution

    output, _, design, receipt, (prior, _, _) = execution
    prior_row = prior.row(0, named=True)
    with verified_execution(output) as current:
        batch = next(iter(receipt["batches"]))
        rows = current.read_batch(batch)[0]
        ingest(current, batch, response(rows, text=prior_row["description"]))
        current.screen(6, 1, "initial")
    args = ["--run-dir", str(output), "--wave", "6", "--round", "1"]
    scale_cli.main(["review", *args])
    _finish(output, args)
    card = json.loads(
        (output / "review-labels/w006-r1-initial/audit.json").read_bytes()
    )[OLD]["prior_audit"]
    pass_sha = _hash((output / scale_resume.WAVE5_PROOF).read_bytes())
    assert card["activity_sha256"] == pass_sha
    assert card["audit_provenance"]["authority_sha256"] == pass_sha
    assert (
        card["audit_provenance"]["source_activity_sha256"]
        == prior["activity_sha256"][1]
    )
    assert card["auditor_id"] != "audit team"
    opened = scale_cli.open_ledger(output)
    result = read_review_history(opened, require_latest=True).qualifications[-1]
    assert result["decision"] == "stop"
    assert result["first_round"]["passes"]
    assert result["deferred_semantic_codes"] == [OLD]
    assert result["activity_coverage"][OLD]["missing_prior_example_ids"] == [
        prior_row["example_id"]
    ]
    with pytest.raises(ValueError, match="gate|stopped|needs_repair"):
        opened.requests(6, 2, "repair", design)
    assert not (output / "requests" / "w006-r2-repair").exists()


def test_wave6_rejects_displaced_signed_opening_witness(execution):
    output, _, _, _, (_, report, _) = execution
    report["activity_coverage"][OLD]["incumbent"][0] = "absent-witness"
    with pytest.raises(
        ValueError, match="Missing or displaced signed activity witness"
    ):
        scale_cli.open_ledger(output)


def test_wave6_failed_first_round_gate_refuses_repair(execution):
    from labor_market_embeddings.synthetic_naics.scale_wave6 import verified_execution

    output, _, design, receipt, _ = execution
    with verified_execution(output) as current:
        batch = next(iter(receipt["batches"]))
        rows = current.read_batch(batch)[0]
        ingest(current, batch, response(rows, errors=range(1, 7)))
        current.screen(6, 1, "initial")
    args = ["--run-dir", str(output), "--wave", "6", "--round", "1"]
    scale_cli.main(["review", *args])
    _finish(output, args)
    opened = scale_cli.open_ledger(output)
    result = read_review_history(opened, require_latest=True).qualifications[-1]
    assert result["decision"] == "stop"
    assert result["failed_rate_waves"] == ["6"]
    assert result["first_round"]["eligible"] == 19
    with pytest.raises(ValueError, match="gate|stopped|needs_repair"):
        opened.requests(6, 2, "repair", design)


@pytest.mark.parametrize("opening", [True], indirect=True)
@pytest.mark.parametrize("command", ["lock-pass", "qualify", "adjudicate"])
def test_wave6_blocks_generator_review_of_another_batch(execution, command):
    from labor_market_embeddings.synthetic_naics.scale_wave6 import verified_execution

    output, _, _, receipt, _ = execution
    with verified_execution(output) as current:
        for batch, code in receipt["batches"].items():
            rows = current.read_batch(batch)[0]
            current.ingest(
                batch,
                response(rows).write_ndjson().encode(),
                "fixture-model",
                {"worker_id": f"generator-{code}"},
            )
        current.screen(6, 1, "initial")

    args = ["--run-dir", str(output), "--wave", "6", "--round", "1"]
    scale_cli.main(["review", *args])
    opinions = []
    for phase in ("primary", "secondary"):
        packet = output / f"review-{phase}" / "w006-r1-initial" / "packet.jsonl"
        for line in packet.read_bytes().splitlines():
            row = json.loads(line)
            code = ANOTHER if ANOTHER in row["description"] else NEW
            wrong = command == "adjudicate" and phase == "secondary" and code == ANOTHER
            reviewer = f"team-{phase}"
            if command != "adjudicate" and phase == "primary" and code == ANOTHER:
                reviewer = f"GENERATOR-{NEW}"
            opinions.append(
                {
                    "review_id": row["review_id"],
                    "review_pass": phase,
                    "reviewer_id": reviewer,
                    "assigned_code": NEW if wrong else code,
                    "reference_locator": code,
                    "rationale": "Fictional judgment",
                    "description_sha256": _hash(row["description"].encode()),
                }
            )

    labels = output / "labels-cross-role.jsonl"
    if command == "lock-pass":
        labels.write_text(
            "".join(
                json.dumps(r) + "\n" for r in opinions if r["review_pass"] == "primary"
            )
        )
        invocation = [
            "lock-pass",
            *args,
            "--pass",
            "primary",
            "--judgments",
            str(labels),
        ]
    else:
        labels.write_text("".join(json.dumps(r) + "\n" for r in opinions))
        invocation = ["qualify", *args, "--judgments", str(labels)]

    if command == "adjudicate":
        scale_cli.main(invocation)
        packet = output / "review-disagreements" / "w006-r1-initial" / "packet.jsonl"
        resolutions = output / "resolution-cross-role.jsonl"
        resolutions.write_text(
            "".join(
                json.dumps(
                    {
                        "review_id": json.loads(line)["review_id"],
                        "assigned_code": ANOTHER,
                        "rationale": "Fictional resolution",
                        "resolver_id": f"generator-{NEW}",
                    }
                )
                + "\n"
                for line in packet.read_text().splitlines()
            )
        )
        invocation += ["--resolutions", str(resolutions)]

    with pytest.raises(ValueError, match="independent"):
        scale_cli.main(invocation)
    forbidden = "review-labels" if command == "adjudicate" else "locked-primary"
    assert not (output / forbidden / "w006-r1-initial").exists()
