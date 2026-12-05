from datetime import date
from math import log

import polars as pl
import pytest

from labor_market_embeddings.growth.naics import BridgeResult, NaicsData
from labor_market_embeddings.growth.panel import build_panels
from labor_market_embeddings.growth.sources import VerifiedInputs


LEAVES = ("111111", "111112", "111113", "111114", "111115", "238110", "238120", "238123", "238140")


def _row(code, employment, *, level=18, ownership=5, size=0, disclosure=""):
    return {
        "area_fips": "US000",
        "own_code": ownership,
        "industry_code": code,
        "agglvl_code": level,
        "size_code": size,
        "qtr": "A",
        "disclosure_code": disclosure,
        "annual_avg_emplvl": employment,
        "annual_avg_estabs": 1,
        "total_annual_wages": 10 * employment,
    }


@pytest.fixture
def panel_fixture(tmp_path):
    files = {}
    dates = {}
    for year in (2022, 2023, 2024):
        employment = 100 if year == 2022 else 110
        rows = [
            _row("111111", 900, ownership=1),
            _row("111111", 900, size=1),
            _row("111112", 0, disclosure="N"),
            _row("111113", 0),
            _row("111114", 30),
            _row("23811", 50, level=17),
            _row("238111", 20),
            _row("238112", 30),
            _row("23812", 80, level=17),
            _row("238121", 40),
            _row("238122", 40),
            _row("23814", 15, level=17),
            _row("238140", 0, disclosure="N") if year == 2023 else _row("238140", 15),
        ]
        if year != 2024:
            rows.append(_row("111111", employment))
        rows.append(_row("10", (employment if year != 2024 else 0) + 175, level=11))
        path = tmp_path / f"{year}.csv"
        pl.DataFrame(rows).with_columns(pl.lit(year).alias("year")).write_csv(path)
        files[f"qcew_{year}"] = path
        dates[year] = date(year + 1, 6, 30)
    nodes = pl.DataFrame([
        {
            "vintage": 2022,
            "code": code,
            "level": 6,
            "parent_code": code[:5],
            "sector_code": code[:2],
            "ancestor3": code[:3],
            "group_code": code[:4],
            "ancestor5": code[:5],
        }
        for code in LEAVES
    ])
    naics = NaicsData(nodes, pl.DataFrame(), pl.DataFrame(), pl.DataFrame())
    bridge = BridgeResult(
        pl.DataFrame({
            "vintage": 2022,
            "source_code": [code for code in LEAVES if code != "111114"],
            "canonical_code": [code for code in LEAVES if code != "111114"],
        }),
        pl.DataFrame({"vintage": [2022], "source_code": ["111114"], "reason": ["split"]}),
    )
    return VerifiedInputs(files, dates, (2025,), ()), naics, bridge


def test_zero_and_suppression_get_distinct_eligibility_reasons(panel_fixture):
    panels = build_panels(*panel_fixture)
    assert {"suppressed", "observed_zero", "missing", "excluded"} <= set(panels.coverage["reason"])
    codes = set(panels.primary.features["code"])
    assert codes.isdisjoint({"111112", "111113", "111114", "111115"})
    assert "111114" in panels.recent.features["code"]


def test_exact_year_joins_keep_missing_targets_out_of_feature_eligibility(panel_fixture):
    panels = build_panels(*panel_fixture)
    features = panels.primary.features.filter(pl.col("code") == "111111")
    assert features.select("feature_year", "origin_date").rows() == [(2023, date(2024, 6, 30))]
    assert features["lagged_growth"].item() == pytest.approx(100 * log(110 / 100))
    assert "111111" not in panels.primary.targets["code"]


def test_only_verified_sole_child_parent_can_supply_a_leaf(panel_fixture):
    panels = build_panels(*panel_fixture)
    features = panels.recent.features.filter(pl.col("code").str.starts_with("238"))
    assert features.select("code", "source_level").rows() == [("238110", 17), ("238110", 17)]
    assert panels.recent.targets.filter(pl.col("code") == "238110").select(
        "target_year", "target_available_date", "growth"
    ).rows() == [(2024, date(2025, 6, 30), 0.0)]


def test_reconciliation_keeps_excluded_employment_visible(panel_fixture):
    panels = build_panels(*panel_fixture)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["excluded_employment"] == 110
    assert set(row["excluded_codes"].split("|")) == {"111114", "238121", "238122"}
    assert row["raw_disclosed_employment"] == 275
    assert row["primary_disclosed_employment"] == 165
    assert row["missing_employment"] == 0
    assert row["unexplained_wages"] == 0
    assert not row["reconciliation_failed"]


def test_duplicate_detail_refuses_qualification(panel_fixture):
    inputs, *_ = panel_fixture
    path = inputs.file("qcew_2023")
    rows = pl.read_csv(path)
    pl.concat([rows, rows.filter((pl.col("industry_code") == 111111) & (pl.col("size_code") == 0)
                               & (pl.col("own_code") == 5))]).write_csv(path)
    with pytest.raises(ValueError, match="Duplicate.*2023.*111111"):
        build_panels(*panel_fixture)


def test_exhaustive_reconciliation_tolerates_employment_rounding_only(panel_fixture):
    inputs, naics, bridge = panel_fixture
    path = inputs.file("qcew_2022")
    source = pl.DataFrame([
        _row("10", 111, level=11) | {"total_annual_wages": 1099},
        _row("111111", 110),
    ]).with_columns(pl.lit(2022).alias("year"))
    source.write_csv(path)
    naics = NaicsData(naics.nodes.filter(pl.col("code") == "111111"), naics.links,
                     naics.code_text, naics.phrases)
    bridge = BridgeResult(bridge.accepted.filter(pl.col("source_code") == "111111"), bridge.excluded)
    panels = build_panels(inputs, naics, bridge)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["employment_rounding_allowance"] == 1.0
    assert row["unexplained_employment"] == 0
    assert row["unexplained_wages"] == -1
    assert panels.scoring_blocked


def test_five_digit_scope_requires_the_released_bls_split_identity(panel_fixture):
    inputs, *_ = panel_fixture
    for year in (2022, 2023, 2024):
        path = inputs.file(f"qcew_{year}")
        pl.read_csv(path).filter(~pl.col("industry_code").is_in([238111, 238112])).write_csv(path)
    panels = build_panels(*panel_fixture)
    assert "238110" not in panels.recent.features["code"]


def _replace_year(inputs, year, rows):
    pl.DataFrame(rows).with_columns(pl.lit(year).alias("year")).write_csv(inputs.file(f"qcew_{year}"))


def test_disclosed_sector_contradiction_blocks_partial_national_comparison(panel_fixture):
    inputs, naics, bridge = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 200, level=11),
        _row("11", 100, level=14),
        _row("23", 100, level=14),
        _row("111111", 110),
        _row("238121", 80),
        _row("238123", 0, disclosure="N"),
    ])
    naics = NaicsData(naics.nodes.filter(pl.col("code").is_in(["111111", "238121", "238123"])),
                     naics.links, naics.code_text, naics.phrases)
    bridge = BridgeResult(bridge.accepted.filter(pl.col("source_code").is_in(["111111", "238123"])),
                          bridge.excluded)
    panels = build_panels(inputs, naics, bridge)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["reconciliation_failed"]
    assert row["contradictory_sectors"] == "11"


def test_complete_trade_direct_replaces_incomplete_split_in_raw_reconciliation(panel_fixture):
    inputs, *_ = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 50, level=11),
        _row("238110", 50),
        _row("238111", 20),
        _row("238112", 0, disclosure="N"),
    ])
    panels = build_panels(*panel_fixture)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["raw_disclosed_employment"] == 50
    assert row["raw_codes"] == "238110"


def test_fully_disclosed_trade_partitions_must_agree(panel_fixture):
    inputs, *_ = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 50, level=11),
        _row("238110", 50),
        _row("238111", 20),
        _row("238112", 30) | {"total_annual_wages": 301},
    ])
    panels = build_panels(*panel_fixture)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["reconciliation_failed"]
    assert row["contradictory_trade_codes"] == "238110"


@pytest.mark.parametrize(("disclosure", "reason"), [("", "observed_zero"), ("N", "suppressed")])
def test_unusable_verified_parent_retains_its_observation_reason(panel_fixture, disclosure, reason):
    inputs, *_ = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 0, level=11),
        _row("23811", 0, level=17, disclosure=disclosure),
        _row("238111", 0, disclosure=disclosure),
        _row("238112", 0, disclosure=disclosure),
    ])
    panels = build_panels(*panel_fixture)
    observations = panels.observations.filter(
        (pl.col("panel") == "recent") & (pl.col("year") == 2022)
        & (pl.col("native_code") == "238110")
    )
    assert observations.select("source_code", "source_level", "reason", "feature_eligible").rows() == [
        ("23811", 17, reason, False)
    ]


@pytest.mark.parametrize(("parent_employment", "parent_wages", "contradiction"), [
    (60, 500, True),
    (50, 501, True),
    (51, 500, False),
])
def test_verified_trade_parent_must_agree_with_disclosed_split(
    panel_fixture, parent_employment, parent_wages, contradiction,
):
    inputs, *_ = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 50, level=11),
        _row("23", 50, level=14),
        _row("23811", parent_employment, level=17) | {"total_annual_wages": parent_wages},
        _row("238111", 20),
        _row("238112", 30),
    ])
    panels = build_panels(*panel_fixture)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["raw_disclosed_employment"] == 50
    assert row["contradictory_trade_codes"] == ("238110" if contradiction else "")
    assert row["reconciliation_failed"] == contradiction
    assert panels.scoring_blocked == contradiction


def test_official_qcew_establishment_count_header(panel_fixture):
    inputs, *_ = panel_fixture
    for year in (2022, 2023, 2024):
        path = inputs.file(f"qcew_{year}")
        pl.read_csv(path, schema_overrides={"industry_code": pl.String}).rename(
            {"annual_avg_estabs": "annual_avg_estabs_count"}
        ).with_columns(pl.lit(7).alias("annual_avg_estabs_count")).write_csv(path)
    panels = build_panels(*panel_fixture)
    feature = panels.primary.features.filter(
        (pl.col("code") == "111111") & (pl.col("feature_year") == 2023)
    )
    assert feature["log_establishments"].item() == pytest.approx(log(7))


def test_rounded_detail_can_exceed_aggregate_with_missing_codes(panel_fixture):
    inputs, naics, bridge = panel_fixture
    _replace_year(inputs, 2022, [
        _row("10", 100, level=11) | {"total_annual_wages": 1010},
        _row("11", 100, level=14) | {"total_annual_wages": 1010},
        _row("111111", 101),
        _row("111112", 0, disclosure="N"),
    ])
    naics = NaicsData(naics.nodes.filter(pl.col("code").is_in(["111111", "111112"])),
                     naics.links, naics.code_text, naics.phrases)
    bridge = BridgeResult(bridge.accepted.filter(pl.col("source_code").is_in(["111111", "111112"])),
                          bridge.excluded)
    panels = build_panels(inputs, naics, bridge)
    row = panels.reconciliation.filter(pl.col("year") == 2022).row(0, named=True)
    assert row["status"] == "partial"
    assert row["missing_codes"] == "111112"
    assert row["employment_rounding"] == -1
    assert row["unexplained_employment"] == 0
    assert row["contradictory_sectors"] == ""


@pytest.mark.parametrize(("prior_release", "eligible"), [
    (None, False),
    (date(2024, 7, 1), False),
    (date(2024, 6, 30), True),
])
def test_prior_employment_must_be_released_by_forecast_origin(panel_fixture, prior_release, eligible):
    inputs, naics, bridge = panel_fixture
    dates = {year: inputs.release_date(year) for year in (2022, 2023, 2024)}
    dates[2022] = prior_release
    files = {f"qcew_{year}": inputs.file(f"qcew_{year}") for year in dates}
    delayed = VerifiedInputs(files, dates, inputs.missing_years, inputs.scope_rulings)
    panels = build_panels(delayed, naics, bridge)
    for panel in (panels.primary, panels.recent):
        feature_keys = panel.features.select("code", "feature_year").rows()
        assert (("111111", 2023) in feature_keys) == eligible
        assert ("238110", 2024) in feature_keys
        assert ("238110", 2024) not in panel.targets.select("code", "feature_year").rows()
