import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics.review import draw_review_sample, packets

FORMATS = ("short_phrase", "compact_description", "owner_style", "close_code")


def inventory():
    return pl.DataFrame(
        [
            {
                "code": str(111111 + c),
                "format": fmt,
                "example_id": f"{c}-{fmt}-{n}",
                "normalized_text": f"{c} {fmt} {n}",
                "description": f"{c} {fmt} {n}",
                "activity_id": n,
                "active": True,
                "mechanically_eligible": True,
            }
            for c in range(24)
            for fmt in FORMATS
            for n in range(4)
        ]
    )


def test_sample_is_seeded_blind_and_stratified():
    rows = inventory()
    key = draw_review_sample(rows, seed=42, prior_reviewed_texts=set())
    assert key.equals(
        draw_review_sample(rows.reverse(), seed=42, prior_reviewed_texts=set())
    )
    joined = key.join(rows, on="example_id")
    for group in joined.partition_by("code"):
        assert group.height == 6 and set(group["format"]) == set(FORMATS)
        assert group["activity_id"].n_unique() == 4
        assert group.filter(pl.col("format") == "close_code")[
            "needs_second_review"
        ].all()
        assert (
            group.filter(
                (pl.col("format") != "close_code") & pl.col("needs_second_review")
            ).height
            == 1
        )
    first, second = packets(key, rows, seed=42)
    assert first.columns == second.columns == ["review_id", "description"]
    assert first.height == 144 and second.height == key["needs_second_review"].sum()
    assert set(first["review_id"]).isdisjoint(second["review_id"])
    assert first["review_id"].to_list() != key["review_id"].to_list()
    assert (
        first.filter(pl.col("description").is_in(second["description"].to_list()))[
            "description"
        ].to_list()
        != second["description"].to_list()
    )
    excluded = joined["normalized_text"][0]
    retry = draw_review_sample(rows, seed=42, prior_reviewed_texts={excluded})
    assert excluded not in retry.join(rows, on="example_id")["normalized_text"]


def test_sample_refuses_missing_format_even_with_six_eligible():
    rows = inventory().with_columns(
        (pl.col("format") != "owner_style").alias("mechanically_eligible")
    )
    with pytest.raises(ValueError, match="111111.*owner_style"):
        draw_review_sample(rows, seed=42, prior_reviewed_texts=set())


@pytest.fixture
def prepared_batches(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    from labor_market_embeddings.synthetic_naics import cli

    config = json.loads(Path("config/synthetic_naics_pilot.json").read_text())
    code = "311811"
    carried = "311812"
    config["cohort"] = {k: config["cohort"][k] for k in (code, carried)}
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    codes = [
        *config["cohort"],
        *(
            r["alternative_code"]
            for plan in config["cohort"].values()
            for r in plan["contrasts"]
        ),
    ]
    refs = pl.DataFrame(
        [(c, "definition", "Test reference " + c, c) for c in sorted(set(codes))],
        schema=["code", "kind", "text", "locator"],
        orient="row",
    )
    monkeypatch.setattr(cli, "load_eligible_inputs", lambda *args: refs)

    def prepare(run, *extra):
        cli.main(
            [
                "prepare",
                "--descriptions",
                "d",
                "--index",
                "i",
                "--roles",
                "r",
                "--config",
                str(config_path),
                "--run-dir",
                str(run),
                *extra,
            ]
        )

    def ingest(run, descriptions, batch=code):
        req = pl.read_ndjson(run / "requests.jsonl").filter(pl.col("code") == batch)
        raw = req.select("example_id").with_columns(
            pl.Series("description", descriptions),
            pl.lit("generated").alias("response_status"),
        )
        raw.write_ndjson(tmp_path / "raw")
        cli.main(
            [
                "ingest",
                "--responses",
                str(tmp_path / "raw"),
                "--run-dir",
                str(run),
                "--generation-config",
                str(config_path),
                "--batch-id",
                batch,
                "--model-version",
                "test",
            ]
        )

    return cli, prepare, ingest, code, carried, codes


def test_sample_publication_verifies_history_and_survives_deficit(
    tmp_path, prepared_batches
):
    import json

    cli, prepare, ingest, code, carried, codes = prepared_batches
    run, retry = tmp_path / "one", tmp_path / "two"
    prepare(run)
    descriptions = [f"Fabricated operation number {n}" for n in range(25)]
    ingest(run, descriptions)
    ingest(run, [f"Different code and slot {n}" for n in range(25)], batch=carried)
    for _ in range(2):
        cli.main(["sample", "--run-dir", str(run)])
    assert pl.read_csv(run / "review/primary.csv").height == 12
    assert set(
        pl.read_csv(run / "review/references.csv", infer_schema=False)["code"]
    ) == set(codes)
    instructions = (run / "review/instructions.txt").read_text()
    for detail in (
        "distinct reviewers",
        "broader/ambiguous",
        "rationale",
        "Census locator",
        "reviewer_id",
    ):
        assert detail in instructions
    pending = json.loads((run / "screening/index_comparison.json").read_text())
    roles = {"validation": 4042, "test": 3013}
    complete = dict(
        pending,
        status="clear",
        role_counts=roles,
        match_counts={k: {"exact": 0, "near_duplicate": 0} for k in roles},
    )
    evidence = tmp_path / "counts.json"
    evidence.write_text(json.dumps(complete))
    cli.main(["sample", "--run-dir", str(run), "--comparison-receipt", str(evidence)])
    assert (
        json.loads((run / "index-comparison/index_comparison.json").read_text())
        == complete
    )
    key, screened = cli.verified_review(run)
    assert key.height == 12 and screened.height == 50
    prepare(retry, "--previous-run", str(run), "--replace-codes", code)
    ingest(retry, ["Duplicate phrase"] * 25)
    with pytest.raises(ValueError, match=code):
        cli.main(["sample", "--run-dir", str(retry)])
    history = pl.read_parquet(retry / "screening/candidates.parquet")
    assert history.height == 75 and history["active"].sum() == 50
    assert (retry / "screening/yield.csv").exists() and not (retry / "review").exists()
    yield_rows = pl.read_csv(retry / "screening/yield.csv", infer_schema=False)
    duplicate = yield_rows.filter(
        (pl.col("rejection_reasons") == "same_code_duplicate")
        & (pl.col("active") == "true")
    )
    assert duplicate["reason_count"].cast(pl.Int64).sum() == 24
    fresh = tmp_path / "fresh"
    prepare(fresh, "--previous-run", str(run), "--replace-codes", code)
    ingest(fresh, descriptions)
    cli.main(["sample", "--run-dir", str(fresh)])
    prior_packet = pl.read_csv(run / "review/primary.csv", infer_schema=False)
    new_packet = pl.read_csv(fresh / "review/primary.csv", infer_schema=False)
    assert set(prior_packet["description"]).isdisjoint(new_packet["description"])
    key_path = fresh / "review/private_key.csv"
    key_path.write_text(key_path.read_text().replace("true", "false"))
    with pytest.raises(ValueError, match="Digest mismatch"):
        cli.verified_review(fresh)
    receipt_path = run / "batches" / code / "receipt.json"
    receipt = json.loads(receipt_path.read_text())
    receipt_path.write_text(json.dumps(receipt | {"origin_attempt": 99}))
    with pytest.raises(ValueError, match="lineage"):
        cli.main(["sample", "--run-dir", str(retry)])


def test_adjudicate_infeasible_screening_without_overwriting_initial_yield(
    tmp_path, prepared_batches
):
    import json

    cli, prepare, ingest, code, carried, _ = prepared_batches
    run = tmp_path / "pilot"
    prepare(run)
    rows = pl.read_ndjson(run / "requests.jsonl").filter(pl.col("code") == code)
    choice = rows.filter(pl.col("format") == "close_code")["example_id"][0]
    ingest(
        run,
        [
            "collision message" if fmt == "close_code" else f"First activity {slot}"
            for fmt, slot in rows.select("format", "slot").iter_rows()
        ],
    )
    ingest(
        run,
        ["collision message", *(f"Second activity {n}" for n in range(24))],
        batch=carried,
    )
    args = ["sample", "--run-dir", str(run)]
    with pytest.raises(ValueError, match=f"{code}.*close_code"):
        cli.main(args)
    initial_yield = (run / "screening/yield.csv").read_bytes()
    initial_receipt = (run / "screening/receipt.json").read_bytes()
    path = tmp_path / "resolutions.csv"
    header = "normalized_text,selected_example_id,rationale\n"
    path.write_text(header + f"collision message,{choice},grounded activity\n")
    cli.main([*args, "--collision-resolutions", str(path)])
    cli.main([*args, "--collision-resolutions", str(path)])
    cli.main(args)
    key, screened = cli.verified_review(run)
    assert choice in key["example_id"]
    assert screened.filter(pl.col("example_id") == choice)[
        "mechanically_eligible"
    ].item()
    assert (run / "screening/yield.csv").read_bytes() == initial_yield
    assert (run / "screening/receipt.json").read_bytes() == initial_receipt
    packet = (run / "review/receipt.json").read_bytes()
    revision = json.loads(packet)["screening_revision"]
    assert (run / "screening-revisions" / revision / "receipt.json").is_file()
    path.write_text(header + "collision message,,exclude all\n")
    with pytest.raises(ValueError, match="frozen"):
        cli.main([*args, "--collision-resolutions", str(path)])
    assert (run / "review/receipt.json").read_bytes() == packet
