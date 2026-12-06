import json
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import cli


def test_cli_end_to_end_offline(tmp_path, monkeypatch):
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
    refs = pl.DataFrame(
        [
            (code, "definition", "Fixture definition " + code, code)
            for code in sorted(codes)
        ],
        schema=["code", "kind", "text", "locator"],
        orient="row",
    )
    monkeypatch.setattr(cli, "load_eligible_inputs", lambda *args: refs)
    run = tmp_path / "run"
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
        ]
    )
    requests = pl.read_ndjson(run / "requests.jsonl")
    for batch in requests.partition_by("code"):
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
    cli.main(["sample", "--run-dir", str(run)])
    key, ledger = cli.verified_review(run)
    joined = key.join(ledger, on="example_id")
    for phase, field in (("primary", "review_id"), ("secondary", "second_review_id")):
        joined.filter(pl.col(field).is_not_null()).select(
            pl.col(field).alias("review_id"),
            pl.lit(phase + " reviewer").alias("reviewer_id"),
            pl.lit(phase).alias("review_pass"),
            pl.col("code").alias("assigned_code"),
            pl.lit("fixture judgment").alias("rationale"),
            pl.col("code").alias("reference_locator"),
        ).write_csv(tmp_path / phase)
    (tmp_path / "resolutions").write_text(
        "review_id,assigned_code,rationale,resolver_id\n"
    )
    checks = []
    for batch in joined.partition_by("code"):
        code = batch["code"][0]
        unique = batch.unique("activity_id")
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
    for name in ("primary", "secondary", "resolutions", "activity-checks"):
        args.extend(["--" + name, str(tmp_path / name)])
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
