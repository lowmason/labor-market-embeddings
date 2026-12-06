import json
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import cli


@pytest.fixture
def offline_design(tmp_path, monkeypatch):
    config_path = Path("config/synthetic_naics_pilot.json")
    config = json.loads(config_path.read_bytes())
    config["cohort"] = {
        str(i): {
            "activities": {"a": "Fabricate cones", "b": "Fabricate wheels"},
            "rationale": "Fixture",
            "contrasts": [
                {
                    "activity_id": "a",
                    "alternative_code": "999991",
                    "distinguishing_fact": "Cone shaping",
                }
            ]
            * 3,
        }
        for i in range(111111, 111135)
    }
    config_path = tmp_path / "design.json"
    config_path.write_text(json.dumps(config))
    codes = set(config["cohort"]) | {
        c["alternative_code"]
        for plan in config["cohort"].values()
        for c in plan["contrasts"]
    }
    codes.add("999992")
    refs = pl.DataFrame(
        [
            (code, "definition", "Fixture definition " + code, code)
            for code in sorted(codes)
        ],
        schema=["code", "kind", "text", "locator"],
        orient="row",
    )
    monkeypatch.setattr(cli, "load_eligible_inputs", lambda *args: refs)
    return config_path, config


def prepare_report(
    tmp_path,
    offline_design,
    name,
    previous=None,
    incorrect=0,
    assigned="999992",
    replace_codes=None,
    ingest_only=None,
):
    config_path, config = offline_design
    run = tmp_path / name
    revision = (
        [
            "--previous-run",
            str(previous),
            "--replace-codes",
            ",".join(replace_codes or config["cohort"]),
        ]
        if previous
        else []
    )
    cli.main(
        [
            "prepare",
            "--run-dir",
            str(run),
            "--config",
            str(config_path),
            "--descriptions",
            "d",
            "--index",
            "i",
            "--roles",
            "r",
            *revision,
        ]
    )
    requests = pl.read_ndjson(run / "requests.jsonl")
    for batch in requests.partition_by("code"):
        code = batch["code"][0]
        if (run / "batches" / code).exists() or (
            ingest_only is not None and code not in ingest_only
        ):
            continue
        raw = batch.select(
            "example_id",
            pl.col("example_id").alias("description"),
            pl.lit("generated").alias("response_status"),
        )
        raw.write_ndjson(tmp_path / "raw")
        cli.main(
            [
                "ingest",
                "--run-dir",
                str(run),
                "--responses",
                str(tmp_path / "raw"),
                "--generation-config",
                str(config_path),
                "--batch-id",
                batch["code"][0],
                "--model-version",
                "stub",
            ]
        )
    if ingest_only is not None:
        return run, None
    cli.main(["sample", "--run-dir", str(run)])
    key, ledger = cli.verified_review(run)
    joined = key.join(ledger, on="example_id")
    affected = joined.filter(pl.col("code") == "111111")
    # Reserve one exact witness per activity before introducing the test errors.
    witnesses = affected.unique("activity_id")["example_id"].to_list()
    errors = affected.filter(~pl.col("example_id").is_in(witnesses))[
        "example_id"
    ].to_list()[:incorrect]
    for phase, field in (("primary", "review_id"), ("secondary", "second_review_id")):
        joined.filter(pl.col(field).is_not_null()).select(
            pl.col(field).alias("review_id"),
            pl.lit(phase + " reviewer").alias("reviewer_id"),
            pl.lit(phase).alias("review_pass"),
            pl.when(pl.col("example_id").is_in(errors))
            .then(pl.lit(assigned))
            .otherwise(pl.col("code"))
            .alias("assigned_code"),
            pl.lit("fixture judgment").alias("rationale"),
            pl.col("code").alias("reference_locator"),
        ).write_csv(tmp_path / phase)
    (tmp_path / "resolutions").write_text(
        "review_id,assigned_code,rationale,resolver_id\n"
    )
    checks = []
    for batch in joined.partition_by("code"):
        code = batch["code"][0]
        unique = batch.filter(~pl.col("example_id").is_in(errors)).unique("activity_id")
        checks.append(
            (
                code,
                json.dumps(unique["activity_id"].to_list()),
                config["cohort"][code].get("scope_exception", ""),
                "Confirmed in the sample",
                json.dumps(unique["review_id"].to_list()),
            )
        )
    pl.DataFrame(
        checks,
        schema=[
            "code",
            "confirmed_activity_ids",
            "scope_exception",
            "rationale",
            "review_ids",
        ],
        orient="row",
    ).write_csv(tmp_path / "activity-checks")
    args = ["report", "--run-dir", str(run)]
    for evidence in ("primary", "secondary", "resolutions", "activity-checks"):
        args.extend(["--" + evidence, str(tmp_path / evidence)])
    return run, args


def test_cli_end_to_end_offline(tmp_path, offline_design):
    run, args = prepare_report(tmp_path, offline_design, "run")
    cli.main(args)
    cli.main(args)
    report = json.loads((run / "report.json").read_bytes())
    assert report["decision"] == "scale" and report["overall"]["reviewed"] == 144
    assert report["yield"]["active"]["attempted"] == 600
    assert (run / "judgments" / "primary.csv").read_bytes() == (
        tmp_path / "primary"
    ).read_bytes()

    assert (
        report["yield"]["first_attempt"]["by_attempt_code_format"]
        == report["yield"]["by_attempt_code_format"]
    )
    assert len(report["review_results"]) == 144
    primary = (tmp_path / "primary").read_bytes()
    (tmp_path / "primary").write_bytes(
        primary.replace(b"fixture judgment", b"changed judgment")
    )
    with pytest.raises(ValueError, match="immutable"):
        cli.main(args)
    (tmp_path / "primary").write_bytes(primary)
    evidence = dict(
        report["comparison"],
        status="clear",
        role_counts={"validation": 4042, "test": 3013},
        match_counts={
            k: {"exact": 0, "near_duplicate": 0} for k in ("test", "validation")
        },
    )
    (tmp_path / "comparison").write_text(json.dumps(evidence))
    cli.main([*args, "--comparison", str(tmp_path / "comparison")])
    versions = [
        json.loads(p.read_bytes()) for p in (run / "reports").glob("*/report.json")
    ]
    assert sorted(v["comparison"]["status"] for v in versions) == [
        "clear",
        "unavailable",
    ]
    assert json.loads((run / "report.json").read_bytes()) == report


def test_first_pass_yield_survives_same_run_adjudication(tmp_path):
    from labor_market_embeddings.synthetic_naics.cli import _first_yield

    run = tmp_path / "run"
    original = pl.DataFrame(
        [
            {
                "code": "111111",
                "format": "short_phrase",
                "origin_attempt": 1,
                "active": True,
                "mechanically_eligible": False,
                "response_status": "generated",
                "rejection_reasons": ["cross_code_collision"],
            }
        ]
    )
    current = original.with_columns(
        pl.lit(True).alias("mechanically_eligible"),
        pl.lit([]).alias("rejection_reasons"),
    )
    (run / "screening").mkdir(parents=True)
    original.write_parquet(run / "screening/candidates.parquet")
    digest = cli._hash((run / "screening/candidates.parquet").read_bytes())
    (run / "screening/receipt.json").write_text(
        json.dumps(
            {"parent_receipt_sha256": "parent", "files": {"candidates.parquet": digest}}
        )
    )
    assert _first_yield([(run, None, None, "parent")], current, None)["eligible"] == 0


def test_three_attempts_close_prior_confusion_until_new_recurrence(
    tmp_path, offline_design
):
    first, args = prepare_report(tmp_path, offline_design, "one", incorrect=2)
    cli.main(args)
    original = json.loads((first / "report.json").read_bytes())
    assert original["decision"] == "revise" and original["recurring_confusion"][0][
        "codes"
    ] == ["111111", "999992"]
    second, args = prepare_report(tmp_path, offline_design, "two", previous=first)
    cli.main(args)
    assert (
        json.loads((second / "report.json").read_bytes())["confusion_followup"][0][
            "status"
        ]
        == "resolved"
    )
    third, args = prepare_report(
        tmp_path, offline_design, "three", previous=second, incorrect=1, assigned=None
    )
    cli.main(args)
    report = json.loads((third / "report.json").read_bytes())
    assert report["decision"] == "scale" and report["confusion_followup"] == []
    fourth, args = prepare_report(
        tmp_path, offline_design, "four", previous=third, incorrect=2
    )
    cli.main(args)
    report = json.loads((fourth / "report.json").read_bytes())
    assert (
        report["decision"] == "revise"
        and report["recurring_confusion"][0]["count"] == 2
    )


def test_outside_pair_diagnosis_is_pinned_to_report_version(tmp_path, offline_design):
    run, args = prepare_report(tmp_path, offline_design, "one", incorrect=2)
    cli.main(args)
    original = (run / "report.json").read_bytes()
    note = {
        "code_a": "111111",
        "code_b": "999992",
        "reference_locator": "999992",
        "distinction": "Cone forming is distinguished from component assembly.",
        "observed_problem": "The descriptions omit the forming step.",
        "corrective_action": "Request the forming step in each revised prompt.",
    }
    path = tmp_path / "notes.csv"

    def write(row):
        pl.DataFrame([row]).write_csv(path)

    write(note)
    cli.main([*args, "--confusion-notes", str(path)])
    versions = list((run / "reports").glob("*/confusion_notes.csv"))
    assert len(versions) == 1
    evidence = versions[0]
    assert evidence.read_bytes() == path.read_bytes()
    receipt = json.loads((evidence.parent / "receipt.json").read_bytes())
    assert receipt["files"]["confusion_notes.csv"] == cli._hash(path.read_bytes())
    result = json.loads((evidence.parent / "report.json").read_bytes())
    assert (
        result["decision"] == "revise"
        and result["recurring_confusion"][0]["diagnosis"] == note
    )
    assert (run / "report.json").read_bytes() == original
    for invalid in (
        dict(note, code_b="999991"),
        dict(note, reference_locator="missing"),
        dict(note, corrective_action=" "),
    ):
        write(invalid)
        with pytest.raises(ValueError, match="confusion"):
            cli.main([*args, "--confusion-notes", str(path)])
    pl.DataFrame([note, note]).write_csv(path)
    with pytest.raises(ValueError, match="duplicated confusion"):
        cli.main([*args, "--confusion-notes", str(path)])
    assert len(list((run / "reports").iterdir())) == 2


@pytest.mark.parametrize("replace_all", [False, True])
def test_first_yield_with_missing_original_batches(
    tmp_path, offline_design, replace_all
):
    codes = list(offline_design[1]["cohort"])
    first, _ = prepare_report(
        tmp_path, offline_design, "first", ingest_only=[] if replace_all else codes[:1]
    )
    # The original receipt for code 0 is superseded, code 1 never returned,
    # and the remaining original receipts first arrive during the revision.
    run, args = prepare_report(
        tmp_path,
        offline_design,
        "second",
        previous=first,
        replace_codes=codes if replace_all else codes[:2],
    )
    cli.main(args)
    result = json.loads((run / "report.json").read_bytes())["yield"]["first_attempt"]
    missing = 600 if replace_all else 25
    assert result["attempted"] == 600
    assert result["generated"] == result["eligible"] == 600 - missing
    assert result["rejection_reasons"] == {"missing_response": missing}
    assert sum(row["attempted"] for row in result["by_attempt_code_format"]) == 600
