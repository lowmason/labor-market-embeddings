import json
from copy import deepcopy

import polars as pl
import pytest
from test_inputs import digest, write_roles, write_workbook

from labor_market_embeddings.synthetic_naics import scale_cli
from labor_market_embeddings.synthetic_naics.generate import build_requests
from labor_market_embeddings.synthetic_naics.scale_design import (
    build_manifest,
    validate_design,
)


def test_scale_config_pins_activity_design_guidance():
    config = json.loads(scale_cli.SCALE_CONFIG.read_bytes())
    guidance = config["activity_design_guidance"].lower()

    assert "at least two substantive activities" in guidance
    assert "prefer three" in guidance
    assert "single-activity scope exception" in guidance and "cited reason" in guidance
    assert "activity_locators" in guidance and "scope_exception_locators" in guidance
    assert "alternative" in guidance and "source_locators" in guidance
    assert guidance != config["style_guidance"].lower()


def _references(codes, index_counts=None):
    index_counts = index_counts or {}
    rows = []
    for code in codes:
        rows.extend(
            [
                (code, "definition", "Fictional definition", f"definitions!{code}"),
                (code, "title", "Fictional title", f"titles!{code}"),
            ]
        )
        rows.extend(
            (code, "index", "Fictional eligible phrase", f"index!{code}-{i}")
            for i in range(index_counts.get(code, 0))
        )
    return pl.DataFrame(rows, schema=["code", "kind", "text", "locator"], orient="row")


def _settings(definitions, sectors, pilots, wave_size=100):
    return {
        "code_count": definitions,
        "sector_count": sectors,
        "pilot_code_count": pilots,
        "wave_size": wave_size,
    }


def test_manifest_retains_definition_only_codes_and_range_sectors():
    codes = ["310001", "320001", "330001", "440001", "450001", "480001", "490001"]
    references = _references(codes, {code: 4 for code in codes[1:]})
    manifest = build_manifest(references, set(), _settings(7, 3, 0))

    assert set(manifest["code"]) == set(codes)
    assert (
        manifest.filter(pl.col("code") == "310001")["eligible_index_count"].item() == 0
    )
    assert dict(manifest.select("code", "sector_code").iter_rows()) == dict(
        zip(
            codes,
            (
                "31-33",
                "31-33",
                "31-33",
                "44-45",
                "44-45",
                "48-49",
                "48-49",
            ),
            strict=True,
        )
    )


def test_manifest_covers_exact_code_set_and_balances_opening_wave():
    sectors = (
        11,
        21,
        22,
        23,
        31,
        42,
        44,
        48,
        51,
        52,
        53,
        54,
        55,
        56,
        61,
        62,
        71,
        72,
        81,
        92,
    )
    codes_by_sector = [
        [f"{sector:02d}{i:04d}" for i in range(1, size + 1)]
        for sector, size in zip(sectors, (3, 91, *([51] * 18)), strict=True)
    ]
    codes = [code for group in codes_by_sector for code in group]
    pilot_codes = set(codes_by_sector[1][:24])
    index_counts = {code: 4 for code in codes}
    index_counts["920051"] = 0
    index_counts["920050"] = 2
    references = _references(codes, index_counts)
    settings = _settings(1012, 20, 24)

    manifest = build_manifest(references, pilot_codes, settings)
    opening = manifest.filter(pl.col("wave") == 1)
    assert pilot_codes <= set(opening["code"])
    assert opening["sector_code"].n_unique() == 20
    assert manifest.group_by("wave").len().sort("wave")["len"].to_list() == [
        100
    ] * 10 + [12]
    assert set(manifest["code"]) == set(codes)
    assert {"920051", "920050"} <= set(opening["code"])
    assert "920001" in opening["code"]
    assert manifest.equals(build_manifest(references.reverse(), pilot_codes, settings))


def _plan():
    return {
        "activities": {"a": "Fabricate sample trays", "b": "Repair sample trays"},
        "activity_locators": {"a": ["definitions!110001"], "b": ["index!110001-0"]},
        "contrasts": [
            {
                "activity_id": activity,
                "alternative_code": alternate,
                "distinguishing_fact": fact,
                "source_locators": [target, f"definitions!{alternate}"],
            }
            for activity, target, alternate, fact in [
                ("a", "definitions!110001", "110002", "Fabricates trays from stock"),
                ("b", "index!110001-0", "110002", "Repairs damaged trays in-house"),
                ("a", "definitions!110001", "110003", "Makes trays without assembly"),
            ]
        ],
        "prompt_guidance": "Name the work being performed.",
    }


@pytest.fixture
def design_inputs():
    references = _references(["110001", "110002", "110003"], {"110001": 1, "110002": 1})
    manifest = pl.DataFrame({"code": ["110001", "110002", "110003"], "wave": [1, 2, 2]})
    return manifest, references, {"110001": _plan()}


def test_design_rejects_unsubstantiated_context(design_inputs):
    manifest, references, design = design_inputs
    mutations = [
        (
            "activity evidence",
            {"activity_locators": {"a": ["held_out!2"], "b": ["index!110001-0"]}},
        ),
        (
            "activity evidence",
            {
                "activity_locators": {
                    "a": ["definitions!110002"],
                    "b": ["index!110001-0"],
                }
            },
        ),
        (
            "activity evidence",
            {"activity_locators": {"a": ["titles!110001"], "b": ["index!110001-0"]}},
        ),
        (
            "cited scope exception",
            {"activities": {"a": "Fabricate trays"}, "scope_exception": "  "},
        ),
    ]
    for error, fields in mutations:
        with pytest.raises(ValueError, match=error):
            validate_design(
                manifest, references, {"110001": {**design["110001"], **fields}}, wave=1
            )

    bad_contrasts = [
        {"alternative_code": "110001"},
        {"distinguishing_fact": ""},
        {"source_locators": ["definitions!110001", "index!110002-0"]},
        {"source_locators": ["definitions!110001", "definitions!110002", "held_out!9"]},
    ]
    for fields in bad_contrasts:
        changed = deepcopy(design)
        changed["110001"]["contrasts"][0].update(fields)
        with pytest.raises(ValueError, match="contrast"):
            validate_design(manifest, references, changed, wave=1)


def test_design_rejects_missing_activity_citations_and_wrong_wave(design_inputs):
    manifest, references, design = design_inputs
    with pytest.raises(ValueError, match="wave"):
        validate_design(manifest, references, {}, wave=1)
    with pytest.raises(ValueError, match="wave"):
        validate_design(manifest, references, design, wave=3)

    plan = design["110001"]
    plan["contrasts"][1]["source_locators"][0] = "definitions!110001"
    with pytest.raises(ValueError, match="contrast"):
        validate_design(manifest, references, design, wave=1)


def test_design_preserves_renderable_activity_metadata(design_inputs):
    manifest, references, design = design_inputs
    plan = design["110001"]
    plan["activities"] = {"a": "Fabricate sample trays"}
    plan["activity_locators"].pop("b")
    plan["contrasts"][1].update(
        activity_id="a",
        source_locators=["definitions!110001", "definitions!110002"],
        distinguishing_fact="Fabricates trays to order",
    )
    plan["scope_exception"] = "The fictional definition covers one kind of fabrication."
    plan["scope_exception_locators"] = ["definitions!110001"]
    validated = validate_design(manifest, references.reverse(), design, wave=1)

    assert validated == design
    assert validate_design(manifest, references, validated, wave=1) == validated


def test_definition_only_design_renders_through_pilot_requests():
    references = _references(["110001", "110002", "110003"], {"110002": 1, "110003": 1})
    manifest = build_manifest(references, set(), _settings(3, 1, 0, wave_size=1))
    definition = "definitions!110001"
    plan = _plan()
    plan["activity_locators"]["b"] = [definition]
    plan["contrasts"][1]["source_locators"] = [definition, "definitions!110002"]

    cohort = validate_design(manifest, references, {"110001": plan}, wave=1)
    requests = build_requests(
        references,
        {"cohort": cohort, "prompt_revision": "scale-fixture-v1"},
        pilot_id="scale-fixture",
        attempt=1,
    )

    assert requests.height == 25
    for locators, prompt in requests.select("source_locators", "prompt").iter_rows():
        assert definition in locators
        assert all(not locator.startswith("index!") for locator in locators)
        assert "110001 definition: Fictional definition" in prompt
        assert "110001 index:" not in prompt


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, sort_keys=True))
    return digest(path)


@pytest.fixture
def prepare_args(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.xlsx"
    index = tmp_path / "index.xlsx"
    roles = tmp_path / "roles.csv"
    write_workbook(
        descriptions,
        "Descriptions",
        [
            ("Code", "Title", "Description"),
            ("110001", "Fictional title 1", "Fictional definition 1."),
            ("110002", "Fictional title 2", "Fictional definition 2."),
            ("110003", "Fictional title 3", "Fictional definition 3."),
        ],
    )
    write_workbook(
        index,
        "Index",
        [
            ("NAICS22", "INDEX ITEM DESCRIPTION"),
            ("110001", "Fictional eligible phrase"),
            ("110001", "Fictional held-out sentinel"),
        ],
    )
    write_roles(roles, [(0, "110001", "examples"), (1, "110001", "test")])
    plan = _plan()
    plan.pop("activity_locators")
    for contrast in plan["contrasts"]:
        contrast.pop("source_locators")
    source_config = {
        "pilot_id": "fixture",
        "cohort": {"110001": plan},
        "sources": {
            "descriptions_2022": {
                "sha256": digest(descriptions),
                "sheet": "Descriptions",
                "code_count": 3,
            },
            "index_2022": {
                "sha256": digest(index),
                "sheet": "Index",
                "entry_count": 2,
                "code_count": 1,
            },
            "index_roles": {
                "sha256": digest(roles),
                "counts": {"examples": 1, "test": 1},
            },
        },
    }
    pilot = tmp_path / "pilot"
    source_path = tmp_path / "source_config.json"
    source_hash = _write_json(source_path, source_config)
    config_hash = _write_json(pilot / "config.json", source_config)
    source_hashes = {
        key: record["sha256"] for key, record in source_config["sources"].items()
    }
    prepare_hash = _write_json(
        pilot / "receipt.json",
        {
            "schema_version": 1,
            "attempt": 2,
            "pilot_id": "fixture",
            "config_sha256": config_hash,
            "source_sha256": source_hashes,
        },
    )
    screen_hash = _write_json(
        pilot / "screening/receipt.json",
        {
            "schema_version": 1,
            "parent_receipt_sha256": prepare_hash,
        },
    )
    review_hash = _write_json(
        pilot / "review/receipt.json",
        {
            "schema_version": 1,
            "parent_receipt_sha256": screen_hash,
            "screening_revision": None,
        },
    )
    judgments_hash = _write_json(
        pilot / "judgments/receipt.json",
        {
            "schema_version": 1,
            "parent_receipt_sha256": review_hash,
        },
    )
    report_dir = pilot / "reports" / "fixture"
    report_hash = _write_json(report_dir / "report.json", {"decision": "scale"})
    report_receipt_hash = _write_json(
        report_dir / "receipt.json",
        {
            "schema_version": 1,
            "parent_receipt_sha256": judgments_hash,
            "files": {"report.json": report_hash},
        },
    )
    (pilot / "report.json").symlink_to("reports/fixture/report.json")
    settings_path = tmp_path / "scale_config.json"
    _write_json(
        settings_path,
        {
            **_settings(3, 1, 1),
            "run_id": "scale-fixture",
            "eligible_index_count": 1,
            "prompt_revision": "scale-v1",
            "pilot": {
                "attempt": 2,
                "source_config_sha256": source_hash,
                "report_sha256": report_hash,
                "report_receipt_sha256": report_receipt_hash,
            },
        },
    )
    monkeypatch.setattr(scale_cli, "PILOT_CONFIG", source_path)
    monkeypatch.setattr(scale_cli, "SCALE_CONFIG", settings_path)
    run = tmp_path / "scale"
    argv = [
        "prepare",
        "--descriptions",
        str(descriptions),
        "--index",
        str(index),
        "--roles",
        str(roles),
        "--pilot-run-dir",
        str(pilot),
        "--run-dir",
        str(run),
    ]
    return argv, pilot, run


def test_prepare_freezes_only_eligible_references_and_replays(prepare_args):
    argv, _, run = prepare_args
    scale_cli.main(argv)
    config, references, manifest, receipt_hash = scale_cli.load_prepared(run)
    assert config["prompt_revision"] == "scale-v1"
    assert set(config["pilot_cohort"]) == {"110001"}
    assert config["pilot_cohort"]["110001"]["activity_locators"]["a"] == [
        "descriptions.xlsx:Descriptions!2"
    ]
    assert references.filter(pl.col("kind") == "index")["text"].to_list() == [
        "Fictional eligible phrase"
    ]
    assert manifest["eligible_index_count"].to_list() == [1, 0, 0]
    before = {path.name: digest(path) for path in run.iterdir()}
    scale_cli.main(argv)
    assert {path.name: digest(path) for path in run.iterdir()} == before
    assert digest(run / "receipt.json") == receipt_hash

    (run / "manifest.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Digest mismatch"):
        scale_cli.load_prepared(run)
    with pytest.raises(ValueError, match="Conflicting immutable publication"):
        scale_cli.main(argv)
    assert (run / "manifest.parquet").read_bytes() == b"changed"


@pytest.mark.parametrize(
    ("artifact", "reason"),
    [
        ("report.json", "Digest mismatch"),
        ("review/receipt.json", "lineage"),
        ("config.json", "Digest mismatch"),
    ],
)
def test_prepare_rejects_tampered_pilot_lineage(prepare_args, artifact, reason):
    argv, pilot, run = prepare_args
    with (pilot / artifact).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match=reason):
        scale_cli.main(argv)
    assert not run.exists()
