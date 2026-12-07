import hashlib
import json
from collections import Counter
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import cli
from labor_market_embeddings.synthetic_naics.generate import build_requests

CONFIG = Path("config/synthetic_naics_pilot.json")
CODES = [
    "311811",
    "311812",
    "311813",
    "445291",
    "484110",
    "484121",
    "484122",
    "484220",
    "484230",
    "541320",
    "541330",
    "541360",
    "541370",
    "561730",
    "541511",
    "541512",
    "541513",
    "237310",
    "238210",
    "238310",
    "327320",
    "423320",
    "112130",
    "541120",
]


@pytest.fixture
def design():
    conf = json.loads(CONFIG.read_bytes())
    codes = set(CODES) | {
        entry["alternative_code"]
        for plan in conf["cohort"].values()
        for entry in plan["contrasts"]
    }
    rows = [
        (c, "definition", f"Definition for {c}", f"defs!{c}") for c in sorted(codes)
    ]
    rows.extend(
        [
            (CODES[0], "index", "eligible phrase", "index!1"),
            (CODES[0], "test", "held-out sentinel", "index!2"),
        ]
    )
    return conf, pl.DataFrame(
        rows, schema=["code", "kind", "text", "locator"], orient="row"
    )


def test_prepare_has_frozen_mix_and_sources(design):
    config, refs = design
    requests = build_requests(refs, config, pilot_id="pilot", attempt=1)
    assert len(requests) == requests["example_id"].n_unique() == 600
    assert Counter(requests["code"]) == dict.fromkeys(CODES, 25)
    assert Counter(requests["format"]) == {
        "short_phrase": 192,
        "compact_description": 216,
        "owner_style": 120,
        "close_code": 72,
    }
    for code, group in requests.partition_by("code", as_dict=True).items():
        plan = config["cohort"][code[0]]
        assert plan["rationale"]
        assert group["activity_id"].n_unique() >= 2 or (
            code == ("112130",) and plan["scope_exception"]
        )
        assert sorted(group["slot"]) == list(range(1, 26))
    for row in requests.to_dicts():
        code = row["code"]
        assert f"defs!{code}" in row["source_locators"]
        assert f"Definition for {code}" in row["prompt"]
        assert ("eligible phrase" in row["prompt"]) == (code == CODES[0])
        assert "held-out sentinel" not in row["prompt"]
        if row["format"] == "close_code":
            alternative = row["alternative_code"]
            assert (
                alternative != code and f"defs!{alternative}" in row["source_locators"]
            )
            assert (
                row["distinguishing_fact"]
                and row["distinguishing_fact"] in row["prompt"]
            )


def test_ingest_rejects_incomplete_or_foreign_batch(design, tmp_path, monkeypatch):
    _config, refs = design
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
                str(CONFIG),
                "--run-dir",
                str(run),
                *extra,
            ]
        )

    run = tmp_path / "original"
    prepare(run)
    prepared = json.loads((run / "receipt.json").read_bytes())
    assert prepared["schema_version"] == 1
    assert prepared["source_sha256"] == {
        k: v["sha256"] for k, v in json.loads(CONFIG.read_bytes())["sources"].items()
    }
    assert prepared["attempt"] == 1 and set(prepared["batches"]) == set(CODES)
    assert prepared["input_paths"]["roles"] == str(Path("r").resolve())
    requests = pl.read_ndjson(run / "requests.jsonl")
    batch = requests.filter(pl.col("code") == CODES[0])
    rows = [
        {"example_id": id_, "description": "sample", "response_status": "generated"}
        for id_ in batch["example_id"]
    ]
    rows[-1].update(
        description=None,
        response_status="generation_error",
        diagnostic="model unavailable",
    )
    path = tmp_path / "responses.jsonl"
    settings = tmp_path / "settings.json"
    settings.write_text('{"temperature": 0.7}')

    def ingest(records, destination=run, model="model-1"):
        path.write_text("".join(json.dumps(row) + "\n" for row in records))
        cli.main(
            [
                "ingest",
                "--run-dir",
                str(destination),
                "--batch-id",
                CODES[0],
                "--responses",
                str(path),
                "--model-version",
                model,
                "--generation-config",
                str(settings),
            ]
        )

    for invalid in [
        rows[:-1],
        rows[:-1] + rows[:1],
        rows[:-1] + [dict(rows[-1], example_id="foreign")],
        rows[:-1] + [dict(rows[-1], diagnostic="")],
        rows[:-1] + [dict(rows[-1], response_status="pending")],
    ]:
        with pytest.raises(ValueError):
            ingest(invalid)
    ingest(rows)
    directory = run / "batches" / CODES[0]
    receipt = (directory / "receipt.json").read_bytes()
    published = json.loads(receipt)
    assert published["schema_version"] == published["origin_attempt"] == 1
    assert (
        published["parent_receipt_sha256"]
        == hashlib.sha256((run / "receipt.json").read_bytes()).hexdigest()
    )
    candidates = pl.read_ndjson(directory / "candidates.jsonl")
    assert (
        candidates.height == 25
        and candidates["response_status"].to_list().count("generation_error") == 1
    )
    assert candidates["model_version"].unique().to_list() == ["model-1"]
    assert json.loads(candidates["generation_config"][0]) == {"temperature": 0.7}
    ingest(rows)
    assert (directory / "receipt.json").read_bytes() == receipt
    with pytest.raises(ValueError):
        ingest([dict(rows[0], description="different")] + rows[1:])
    revised = tmp_path / "revised"
    prepare(revised, "--previous-run", str(run), "--replace-codes", CODES[1])
    revised_receipt = json.loads((revised / "receipt.json").read_bytes())
    assert revised_receipt["attempt"] == 2 and revised_receipt["previous_run"] == str(
        run
    )
    updated = pl.read_ndjson(revised / "requests.jsonl")
    assert updated.filter(pl.col("code") != CODES[1]).equals(
        requests.filter(pl.col("code") != CODES[1])
    )
    assert set(updated.filter(pl.col("code") == CODES[1])["example_id"]).isdisjoint(
        requests["example_id"]
    )
    assert (revised / "batches" / CODES[0] / "receipt.json").read_bytes() == receipt
    ingest(rows, revised)
    with pytest.raises(ValueError):
        ingest([dict(rows[0], description="changed")] + rows[1:], revised)
    with pytest.raises(ValueError):
        ingest(rows, revised, model="model-2")
    settings.write_text('{"temperature": 0}')
    with pytest.raises(ValueError):
        ingest(rows, revised)
    assert (revised / "batches" / CODES[0] / "receipt.json").read_bytes() == receipt


def test_revised_guidance_and_format_instructions(design):
    config, refs = design
    plan = config["cohort"][CODES[0]]
    plan.update(
        prompt_revision="new-version", prompt_guidance="Focus on the production site."
    )
    requests = build_requests(refs, config, pilot_id="fixture", attempt=2)
    formats = {
        "close_code": "distinction",
        "short_phrase": "concise activity phrase",
        "compact_description": "compact directory entry",
        "owner_style": "from an owner",
    }
    for row in requests.iter_rows(named=True):
        identity = ["fixture", 2, row["code"], row["format"], row["slot"]]
        expected = hashlib.sha256(
            json.dumps(identity, separators=(",", ":")).encode()
        ).hexdigest()
        assert row["example_id"] == expected
        assert formats[row["format"]] in row["prompt"]
        assert (
            "only its description" in row["prompt"]
            and "original wording" in row["prompt"]
        )
        assert (
            config["cohort"][row["code"]]["activities"][row["activity_id"]]
            in row["prompt"]
        )
        revised = row["code"] == CODES[0]
        assert (row["prompt_revision"] == "new-version") == revised
        assert ("Focus on the production site." in row["prompt"]) == revised


def test_receipt_tracks_origin_of_replaced_and_carried_batches(
    design, tmp_path, monkeypatch
):
    _, refs = design
    monkeypatch.setattr(cli, "load_eligible_inputs", lambda *args: refs)
    base = [
        "prepare",
        "--descriptions",
        "d",
        "--index",
        "i",
        "--roles",
        "r",
        "--config",
        str(CONFIG),
    ]
    first = tmp_path / "first"
    second = tmp_path / "second"
    cli.main([*base, "--run-dir", str(first)])
    cli.main(
        [
            *base,
            "--run-dir",
            str(second),
            "--previous-run",
            str(first),
            "--replace-codes",
            CODES[0],
        ]
    )
    batches = json.loads((second / "receipt.json").read_bytes())["batches"]
    assert {code: b["origin_attempt"] for code, b in batches.items()} == {
        code: (2 if code == CODES[0] else 1) for code in CODES
    }


def test_exact_format_quota_per_code(design):
    config, refs = design
    requests = build_requests(refs, config, pilot_id="fixture", attempt=1)
    for batch in requests.partition_by("code"):
        assert Counter(batch["format"]) == {
            "short_phrase": 8,
            "compact_description": 9,
            "owner_style": 5,
            "close_code": 3,
        }


def test_revision_rejects_carried_design_and_quota_drift(design, tmp_path, monkeypatch):
    import copy

    from labor_market_embeddings.synthetic_naics import generate

    original, refs = design
    monkeypatch.setattr(cli, "load_eligible_inputs", lambda *args: refs)
    cfg = tmp_path / "config"
    base = [
        "prepare",
        "--descriptions",
        "d",
        "--index",
        "i",
        "--roles",
        "r",
        "--config",
        str(cfg),
    ]
    first = tmp_path / "first"
    revised = tmp_path / "revised"
    cfg.write_text(json.dumps(original))
    cli.main([*base, "--run-dir", str(first)])
    command = [
        *base,
        "--run-dir",
        str(revised),
        "--previous-run",
        str(first),
        "--replace-codes",
        CODES[0],
    ]
    for change in ("activity", "rationale", "revision", "pins"):
        changed = copy.deepcopy(original)
        if change == "activity":
            activities = changed["cohort"][CODES[1]]["activities"]
            activities[next(iter(activities))] += " Changed."
        elif change == "rationale":
            changed["cohort"][CODES[1]]["rationale"] = "changed rationale"
        elif change == "revision":
            changed["prompt_revision"] = "global-v2"
        else:
            changed["sources"]["index_roles"]["sha256"] = "0" * 64
        cfg.write_text(json.dumps(changed))
        with pytest.raises(ValueError):
            cli.main(command)
        assert not revised.exists()
    changed = copy.deepcopy(original)
    changed["cohort"][CODES[0]].update(
        prompt_revision="v2", prompt_guidance="Use the sales channel."
    )
    cfg.write_text(json.dumps(changed))
    with monkeypatch.context() as m:
        m.setattr(
            generate,
            "FORMATS",
            tuple(
                (
                    name,
                    count + {"short_phrase": 1, "compact_description": -1}.get(name, 0),
                    instruction,
                )
                for name, count, instruction in generate.FORMATS
            ),
        )
        with pytest.raises(ValueError):
            cli.main([*command[:-1], ",".join(CODES)])
    cli.main(command)
    assert (
        json.loads((revised / "receipt.json").read_bytes())["batches"][CODES[0]][
            "prompt_revision"
        ]
        == "v2"
    )
