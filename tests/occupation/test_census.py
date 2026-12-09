import hashlib
import json
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.occupation.census import (
    aggregate_predictions,
    load_census,
    summarize_mapping_weight,
)

_EDITION = "Census OCC 2018"
_CATEGORY_HEADER = "census_occ,title,soc_code,soc_level\n"
_CROSSWALK_HEADER = "census_occ_2018,census_title_2018,soc_2018,soc_title_2018,via\n"


def _pin(root, name, payload, **metadata):
    path = root / name
    path.write_bytes(payload)
    return {
        "path": name,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "taxonomy_edition": _EDITION,
        "release": name,
        **metadata,
    }


@pytest.fixture
def census_inputs(tmp_path):
    category_rows = (
        "0010,Chief executives,11-1011,detailed\n"
        "0060,Public relations and fundraising managers,11-2030,broad\n"
        "1000,Minor group,13-1000,minor\n"
        "1050,Remainder,15-124X,remainder\n"
        "9830,Military rank unspecified,,none\n"
        "9920,Unemployed,,none\n"
    )
    edges = [
        ("0010", "Chief executives", "11-1011", "detailed"),
        ("0060", "Public relations and fundraising managers", "11-2032", "broad"),
        ("0060", "Public relations and fundraising managers", "11-2033", "broad"),
        ("1000", "Minor group", "13-1011", "minor"),
        ("1050", "Remainder", "15-1241", "remainder"),
    ]
    edge_rows = "".join(f"{code},{title},{soc},Example,{via}\n" for code, title, soc, via in edges)
    sources = {
        "census_workbook": _pin(tmp_path, "publisher.xlsx", b"pinned workbook", release="2018"),
        "census_categories": _pin(
            tmp_path, "categories.csv", (_CATEGORY_HEADER + category_rows).encode()
        ),
        "census_soc_crosswalk": _pin(
            tmp_path,
            "edges.csv",
            (_CROSSWALK_HEADER + edge_rows).encode(),
            target_taxonomy_edition="SOC 2018",
        ),
    }
    nodes = pl.DataFrame(
        {
            "soc_code": [edge[2] for edge in edges] + ["11-2030", "11-2031"],
            "level": ["detailed"] * len(edges) + ["broad", "detailed"],
            "soc_vintage": [2018] * (len(edges) + 1) + [2010],
        }
    )
    return tmp_path, {"sources": sources}, nodes


def _predictions(codes, probabilities):
    return pl.DataFrame(
        {"observation_id": ["a"] * len(codes), "soc_code": codes, "probability": probabilities}
    )


def test_census_mapping_and_weight_at_observed_grain(census_inputs):
    mappings = load_census(*census_inputs)
    by_code = {row["native_code"]: row for row in mappings.to_dicts()}
    assert by_code["0010"]["candidate_soc_codes"] == ["11-1011"]
    assert by_code["0060"]["candidate_soc_codes"] == ["11-2032", "11-2033"]
    assert by_code["9830"]["candidate_soc_codes"] == by_code["9920"]["candidate_soc_codes"] == []
    observations = pl.DataFrame(
        {
            "observation_id": ["a", "b", "c"],
            "native_edition": [_EDITION] * 3,
            "native_code": ["0060", "9830", "9999"],
            "weight": [7.0, 2.0, 3.0],
        }
    )
    summary = summarize_mapping_weight(observations, mappings)
    weight_by_status = dict(summary.select("status", "weight").iter_rows())
    assert weight_by_status == {"ambiguous": 7.0, "special": 2.0, "unresolved": 3.0}
    assert summary["observation_count"].to_list() == [1, 1, 1]

    predictions = _predictions(["11-2032", "11-2033", "11-1011"], [0.1, 0.2, 0.7])
    aggregated = aggregate_predictions(predictions, mappings, native_edition=_EDITION)
    probability_by_census = dict(aggregated.select("native_code", "probability").iter_rows())
    assert probability_by_census["0060"] == pytest.approx(0.3)
    assert sum(probability_by_census.values()) == pytest.approx(1.0)


def test_preserves_reference_and_candidate_mapping_routes(census_inputs):
    mappings = load_census(*census_inputs)
    assert set(mappings["native_edition"]) == {_EDITION}
    assert set(mappings["source_id"]) == {"census_categories"}
    assert set(mappings["mapping_source_id"]) == {"census_soc_crosswalk"}
    assert set(mappings["upstream_source_id"]) == {"census_workbook"}
    assert set(mappings["source_release"]) == {"categories.csv"}
    assert set(mappings["mapping_release"]) == {"edges.csv"}
    assert set(mappings["upstream_release"]) == {"2018"}
    assert mappings.select("native_code", "published_soc_reference", "mapping_path", "status").rows() == [
        ("0010", "11-1011", "detailed", "exact"),
        ("0060", "11-2030", "broad", "ambiguous"),
        ("1000", "13-1000", "minor", "exact"),
        ("1050", "15-124X", "remainder", "exact"),
        ("9830", None, "none", "special"),
        ("9920", None, "none", "special"),
    ]


def test_keeps_undocumented_and_collapsed_editions_unresolved(census_inputs):
    mappings = load_census(*census_inputs)
    observations = pl.DataFrame(
        {
            "observation_id": ["a", "b", "c", "d"],
            "native_edition": [_EDITION, _EDITION, None, "CPS collapse"],
            "native_code": ["0060"] * 4,
            "weight": [7.0, 8.0, 2.0, 3.0],
        }
    )
    summary = summarize_mapping_weight(observations, mappings)
    assert set(summary.rows()) == {
        (_EDITION, "0060", "ambiguous", 2, 15.0),
        (None, "0060", "unresolved", 1, 2.0),
        ("CPS collapse", "0060", "unresolved", 1, 3.0),
    }


def test_nonpartition_cannot_collapse_predictions(census_inputs):
    mappings = load_census(*census_inputs).with_columns(
        pl.when(pl.col("native_code") == "0010")
        .then(pl.lit(["11-1011", "11-2032"]))
        .otherwise(pl.col("candidate_soc_codes"))
        .alias("candidate_soc_codes")
    )
    with pytest.raises(ValueError, match=r"[Oo]verlap.*11-2032"):
        aggregate_predictions(_predictions(["11-2032"], [1.0]), mappings, native_edition=_EDITION)


@pytest.mark.parametrize(
    ("codes", "edition", "message"),
    [
        (["11-1011", "11-1011"], _EDITION, "Duplicate prediction"),
        (["99-9999"], _EDITION, r"[Uu]nmapped.*99-9999"),
        (["11-1011"], "CPS collapse", r"[Uu]nmapped.*11-1011"),
    ],
    ids=["duplicate", "unmapped", "undocumented-edition"],
)
def test_rejects_predictions_outside_a_verified_partition(census_inputs, codes, edition, message):
    with pytest.raises(ValueError, match=message):
        aggregate_predictions(
            _predictions(codes, [0.5] * len(codes)), load_census(*census_inputs), native_edition=edition
        )


@pytest.mark.parametrize("source_id", ["census_workbook", "census_categories", "census_soc_crosswalk"])
def test_refuses_changed_source_bytes(census_inputs, source_id):
    root, config, _ = census_inputs
    path = root / config["sources"][source_id]["path"]
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_census(*census_inputs)


@pytest.mark.parametrize("soc_code", ["11-2030", "11-2031", "99-9999", None])
def test_reconciles_complete_detailed_soc_2018_targets(census_inputs, soc_code):
    root, config, _ = census_inputs
    pin = config["sources"]["census_soc_crosswalk"]
    payload = (root / pin["path"]).read_text()
    line = f"0010,Chief executives,{soc_code or ''},Example,detailed\n"
    if soc_code is None:
        payload = payload.replace("0010,Chief executives,11-1011,Example,detailed\n", "")
    else:
        payload += line
    (root / pin["path"]).write_text(payload)
    pin["sha256"] = hashlib.sha256(payload.encode()).hexdigest()
    with pytest.raises(ValueError, match="SOC 2018 targets"):
        load_census(*census_inputs)


@pytest.mark.parametrize("identifiers", [["a", "a"], [None, "a"]], ids=["duplicate", "missing"])
def test_rejects_duplicate_or_missing_observation_ids(census_inputs, identifiers):
    observations = pl.DataFrame(
        {
            "observation_id": identifiers,
            "native_edition": [_EDITION] * 2,
            "native_code": ["0060", "9830"],
            "weight": [7.0, 2.0],
        }
    )
    with pytest.raises(ValueError, match="unique nonnull observation_id"):
        summarize_mapping_weight(observations, load_census(*census_inputs))


def test_keeps_observation_with_no_code_or_edition(census_inputs):
    observations = pl.DataFrame(
        {"observation_id": ["a"], "native_edition": [None], "native_code": [None], "weight": [7.0]}
    )
    assert summarize_mapping_weight(observations, load_census(*census_inputs)).rows() == [
        (None, None, "unresolved", 1, 7.0)
    ]


def test_requires_observation_ids_for_predictions_in_a_shared_category(census_inputs):
    mappings = load_census(*census_inputs)
    predictions = _predictions(["11-2032", "11-2033"], [0.4, 0.8]).with_columns(
        pl.Series("observation_id", ["a", "b"])
    )
    assert aggregate_predictions(predictions, mappings, native_edition=_EDITION).rows() == [
        ("a", _EDITION, "0060", 0.4),
        ("b", _EDITION, "0060", 0.8),
    ]
    missing = predictions.with_columns(pl.lit(None, dtype=pl.String).alias("observation_id"))
    with pytest.raises(ValueError, match="nonnull observation_id"):
        aggregate_predictions(missing, mappings, native_edition=_EDITION)


def test_aggregates_same_soc_independently_for_each_observation_and_edition(census_inputs):
    mappings = load_census(*census_inputs)
    alternative = mappings.filter(pl.col("native_code") == "0060").with_columns(
        pl.lit("Alternative").alias("native_edition"), pl.lit("0999").alias("native_code")
    )
    predictions = pl.DataFrame(
        {
            "observation_id": ["a", "b"],
            "soc_code": ["11-2032", "11-2032"],
            "probability": [0.4, 0.8],
        }
    )
    assert aggregate_predictions(
        predictions, pl.concat([mappings, alternative]), native_edition=_EDITION
    ).rows() == [("a", _EDITION, "0060", 0.4), ("b", _EDITION, "0060", 0.8)]


@pytest.mark.parametrize(
    ("source_id", "key", "message"),
    [
        ("census_workbook", "taxonomy_edition", "Census OCC 2018"),
        ("census_categories", "taxonomy_edition", "Census OCC 2018"),
        ("census_soc_crosswalk", "taxonomy_edition", "Census OCC 2018"),
        ("census_soc_crosswalk", "target_taxonomy_edition", "SOC 2018 target edition"),
    ],
)
def test_refuses_unknown_source_editions(census_inputs, source_id, key, message):
    _, config, _ = census_inputs
    config["sources"][source_id][key] = None
    with pytest.raises(ValueError, match=message):
        load_census(*census_inputs)


@pytest.mark.parametrize(
    ("source_id", "old", "new", "message"),
    [
        ("census_categories", "0060,", "0010,", "unique four-digit"),
        ("census_categories", "0060,", "060,", "unique four-digit"),
        ("census_categories", "9920,Unemployed,,none", "9920,Unemployed,,detailed", "special codes"),
        ("census_soc_crosswalk", "11-2033,", "11-2032,", "SOC 2018 targets"),
        ("census_soc_crosswalk", "0010,Chief executives,11-1011,Example,detailed\n",
         "0010,Chief executives,11-1011,Example,detailed\n" * 2, "duplicate candidate"),
        ("census_soc_crosswalk", "0060,Public", "9830,Public", "conflicts"),
        ("census_soc_crosswalk", ",Example,broad", ",Example,minor", "conflicts"),
        ("census_categories", "9920,Unemployed,,none", "9920,Unemployed,,none\n9999,Other,99-9999,detailed",
         "cover each nonspecial"),
    ],
    ids=["duplicate-category", "short-code", "special", "missing-target", "duplicate-edge",
         "special-edge", "route-mismatch", "missing-category"],
)
def test_refuses_invalid_mapping_structure(census_inputs, source_id, old, new, message):
    root, config, _ = census_inputs
    pin = config["sources"][source_id]
    path = root / pin["path"]
    payload = path.read_text().replace(old, new).encode()
    path.write_bytes(payload)
    pin["sha256"] = hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError, match=message):
        load_census(*census_inputs)


def _committed_config():
    root = Path(__file__).resolve().parents[2]
    config = json.loads((root / "config/occupation_stage9.json").read_text())
    return root, config


def test_committed_census_pins_and_observation_access():
    _, config = _committed_config()
    census = config["census"]
    sources = census["sources"]
    assert {source_id: pin["sha256"] for source_id, pin in sources.items()} == {
        "census_workbook": "fca2818d691c32777a4cd733a9ab77c8c5bd47adcacd7ac3aa149bebd45b5f7f",
        "census_categories": "a5a2c9b7958db114920068ef21aed205d5793c7cef99f012183c191eb813c2f7",
        "census_soc_crosswalk": "a2355a4d470dfae408571d2a7c650558004c4193e9a73118ba54c57a164a3267",
    }
    coverage = census["observation_coverage"]
    assert coverage["status"] == "unavailable"
    assert coverage["observation_count"] is None
    assert coverage["weight"] is None
    assert coverage["reason"]


def test_staged_census_files_cover_all_published_categories_and_soc_targets():
    root, config = _committed_config()
    references = root / "artifacts/occupation/reference-inputs"
    structure = config["catalog"]["sources"]["soc_structure"]
    paths = [references / pin["path"] for pin in [structure, *config["census"]["sources"].values()]]
    if not all(path.is_file() for path in paths):
        pytest.skip("Pinned public SOC and Census occupation files have not been staged")
    structure_bytes = paths[0].read_bytes()
    assert hashlib.sha256(structure_bytes).hexdigest() == structure["sha256"]
    nodes = pl.read_csv(structure_bytes, infer_schema=False).select(
        pl.col("code").alias("soc_code"), "level", pl.lit(2018).alias("soc_vintage")
    )
    mappings = load_census(references, config["census"], nodes)
    assert mappings.height == mappings["native_code"].n_unique() == 570
    assert set(mappings.filter(pl.col("status") == "special")["native_code"]) == {"9830", "9920"}
    edges = mappings.explode("candidate_soc_codes").drop_nulls("candidate_soc_codes")
    targets = edges["candidate_soc_codes"]
    assert edges.height == targets.n_unique() == 867
    assert set(targets) == set(nodes.filter(pl.col("level") == "detailed")["soc_code"])
    assert dict(edges.group_by("mapping_path").len().iter_rows()) == {
        "detailed": 430, "broad": 273, "minor": 50, "remainder": 114,
    }


@pytest.mark.parametrize(
    ("weights", "expected"),
    [([None, None], None), ([7.0, None], None), ([0.0, 0.0], 0.0)],
    ids=["all-null", "partial-null", "zero"],
)
def test_summary_preserves_unavailable_total_weight(census_inputs, weights, expected):
    observations = pl.DataFrame(
        {
            "observation_id": ["a", "b"],
            "native_edition": [_EDITION] * 2,
            "native_code": ["0060"] * 2,
            "weight": pl.Series(weights, dtype=pl.Float64),
        }
    )
    assert summarize_mapping_weight(observations, load_census(*census_inputs)).rows() == [
        (_EDITION, "0060", "ambiguous", 2, expected)
    ]


@pytest.mark.parametrize(
    "unavailable",
    [None, float("nan"), float("inf"), float("-inf")],
    ids=["null", "nan", "positive-inf", "negative-inf"],
)
def test_aggregation_rejects_unavailable_probability(census_inputs, unavailable):
    predictions = _predictions(["11-2032", "11-2033"], [0.1, unavailable])
    with pytest.raises(ValueError, match="probabilities must be nonnull and finite"):
        aggregate_predictions(predictions, load_census(*census_inputs), native_edition=_EDITION)
