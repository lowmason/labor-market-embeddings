from hashlib import sha256
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.state_growth import features


def _training_rows():
    return pl.DataFrame(
        {
            "state": ["01", "01"],
            "code": ["111110", "211120"],
            "feature_year": [2020, 2021],
            "employment": [1000, 10],
            "division_code": ["6", "6"],
            "sector_code": ["11", "21"],
            "ancestor3": ["111", "211"],
            "group_code": ["1111", "2111"],
            "ancestor5": ["11111", "21112"],
            **{column: [3.0, 3.0] for column in features.ECONOMIC_COLUMNS},
        }
    )


def _frozen():
    vectors = np.zeros((3, 384))
    vectors[:, 0] = [1, 3, 7]
    return pl.DataFrame(
        {"code": ["111110", "211120", "311111"], "vector": vectors.tolist()}
    )


def test_state_profile_averages_years_before_scaling():
    train = _training_rows()
    fit = features.fit_features(train, _frozen(), width=1)
    sector_index = fit.sector_codes.index("11")
    assert fit.state_mean[sector_index] == pytest.approx(np.sqrt(0.5))
    assert fit.state_scale[sector_index] == 0
    np.testing.assert_array_equal(fit.transform(train).state_vectors, 0)


def test_industry_pca_ignores_row_multiplicity_and_unused_codes():
    train = _training_rows()
    baseline = features.fit_features(train, _frozen(), width=1)
    changed = _frozen().with_columns(
        pl.when(pl.col("code") == "311111")
        .then(pl.lit([99.0] * 384))
        .otherwise(pl.col("vector"))
        .alias("vector")
    )
    repeated = pl.concat([train, train.head(1)])
    fit = features.fit_features(repeated, changed, width=1)
    np.testing.assert_array_equal(fit.pca_mean, baseline.pca_mean)
    np.testing.assert_array_equal(fit.pca_components, baseline.pca_components)
    np.testing.assert_array_equal(fit.industry_coordinates, baseline.industry_coordinates)


def test_unknown_indicator_level_and_vector_support():
    train = _training_rows()
    fit = features.fit_features(train, _frozen(), width=1)
    unknown = train.head(1).with_columns(
        pl.lit("999").alias("ancestor3"), pl.lit("311111").alias("code")
    )
    expected = fit.transform(train.head(1))
    actual = fit.transform(unknown)
    assert actual.shared.nnz == expected.shared.nnz - 1
    assert actual.effects.nnz == expected.effects.nnz - 1
    assert not actual.vector_supported.item()
    np.testing.assert_array_equal(actual.industry_vectors, 0)
    np.testing.assert_array_equal(actual.shared[:, :4].toarray(), 0)


def _trust_fixture(path: Path, monkeypatch):
    monkeypatch.setattr(features, "_FROZEN_SHA256", sha256(path.read_bytes()).hexdigest())


def test_frozen_hash_and_dimensions(tmp_path, monkeypatch):
    path = tmp_path / "frozen.parquet"
    frame = _frozen()
    frame.write_parquet(path)
    _trust_fixture(path, monkeypatch)
    assert features.read_frozen_vectors(path).equals(frame)
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        features.read_frozen_vectors(path)


@pytest.mark.parametrize(
    ("codes", "vectors", "message"),
    [
        (["111110", "111110"], [[0.0] * 384] * 2, "unique"),
        (["111110", "211120"], [[0.0] * 384, [0.0] * 383], "384"),
        (["111110"], [[float("inf")] + [0.0] * 383], "finite"),
    ],
)
def test_reject_authenticated_malformed_frozen_vectors(
    tmp_path, monkeypatch, codes, vectors, message
):
    path = tmp_path / "frozen.parquet"
    pl.DataFrame({"code": codes, "vector": vectors}).write_parquet(path)
    _trust_fixture(path, monkeypatch)
    with pytest.raises(ValueError, match=message):
        features.read_frozen_vectors(path)


@pytest.mark.parametrize("width", [0, 2])
def test_fit_requires_positive_width_and_enough_industries(width):
    with pytest.raises(ValueError, match="width"):
        features.fit_features(_training_rows(), _frozen(), width)



def test_fit_rejects_rank_deficient_pca():
    train = _training_rows()
    third = train.head(1).with_columns(pl.lit("311111").alias("code"))
    with pytest.raises(ValueError, match="nonzero components"):
        features.fit_features(pl.concat([train, third]), _frozen(), width=2)


def test_state_profiles_are_bitwise_stable_across_row_orders():
    keys = [
        (state, year, sector)
        for state in ("01", "02", "04", "05")
        for year in range(2012, 2026)
        for sector in features.SECTOR_CODES
    ]
    profile_rows = pl.DataFrame(
        keys, schema=("state", "feature_year", "sector_code"), orient="row"
    ).with_columns(
        pl.Series(
            "employment", np.random.default_rng(14).integers(1, 1_000_000, len(keys))
        )
    )
    expected_codes, expected_profiles = features._state_profiles(profile_rows)
    for seed in range(5):
        shuffled = profile_rows.sample(fraction=1, shuffle=True, seed=seed)
        state_codes, profiles = features._state_profiles(shuffled)
        assert state_codes == expected_codes
        np.testing.assert_array_equal(profiles, expected_profiles)
