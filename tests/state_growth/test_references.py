import numpy as np
import polars as pl
import pytest
from scipy.sparse import csr_array

from labor_market_embeddings.state_growth import references as ref
from labor_market_embeddings.state_growth.features import FeatureBlocks


def fit_rows(states=(0, 0, 1, 0), codes=(0, 1, 1, 0), targets=(2.0, -1.0, 4.0, 3.0)):
    s, i = np.asarray(states), np.asarray(codes)
    n = len(s)
    rows = pl.DataFrame(
        {
            "state": s,
            "code": i,
            "sector_code": np.zeros(n),
            "feature_year": np.arange(n),
        }
    )
    blocks = FeatureBlocks(
        csr_array((n, 1)),
        csr_array((n, 1)),
        np.column_stack((s + 1, 2 - s)),
        np.column_stack((i + 2, i - 1)),
        np.ones(n, dtype=bool),
    )
    return ref.FitRows(rows, blocks, np.array(targets))


def test_unknown_exact_pair_contributes_zero():
    train = fit_rows()
    choice = ref.select_references((ref.ValidationRotation(0, train, train),))
    fitted = ref.fit_references(train, choice)
    score = fit_rows((1, 0), (0, 0), (0.0, 0.0))
    predictions = fitted.predict(score.rows, score.blocks)
    assert predictions["exact_pair"][0] == predictions["state_sector"][0]
    assert predictions["exact_pair"][1] != predictions["state_sector"][1]


def test_bilinear_matches_direct_weighted_ridge():
    train = fit_rows()
    x = np.einsum(
        "ni,nj->nij", train.blocks.state_vectors, train.blocks.industry_vectors
    ).reshape(4, -1)
    target = np.linalg.solve(x.T @ x + 0.8 * np.eye(4), x.T @ train.growth)
    np.testing.assert_allclose(
        ref.fit_bilinear(train, train.growth, 0.2).ravel(), target
    )


def test_failed_rotation_invalidates_a_grid_point(monkeypatch):
    train = fit_rows(targets=(0.0,) * 4)
    one = fit_rows((1,), (1,), (0.0,))
    many = fit_rows(targets=(1.0,) * 4)
    original = ref.fit_block_ridge

    def fit(blocks, y, penalties):
        if penalties == (1.0, 1.0) and len(y) == 1:
            raise ValueError("fixture failure")
        return original(blocks, y, penalties)

    monkeypatch.setattr(ref, "fit_block_ridge", fit)
    rotations = (
        ref.ValidationRotation(1, one, one),
        ref.ValidationRotation(2, train, many),
    )
    choice = ref.select_references(rotations)
    assert choice.penalties["additive"] == (1.0, 0.1)
    assert choice.inner_rmse["additive"] == pytest.approx((4 / 5) ** 0.5)
    assert choice.family == "additive"
    assert (
        ref.select_references(
            (ref.ValidationRotation(3, fit_rows(), fit_rows()),)
        ).family
        != choice.family
    )
    bad = fit_rows(targets=(float("nan"),) * 4)
    with pytest.raises(ref.IncompleteSelection) as error:
        ref.select_references((ref.ValidationRotation(0, train, bad),))
    assert error.value.choice.family is None
    assert error.value.choice.trials.height >= 25


@pytest.mark.parametrize(
    ("fold", "state", "reason"),
    [(1, 9, "duplicate validation fold"), (2, 0, "duplicate validation keys")],
)
def test_invalid_rotation_identity_rejects_pooled_selection(fold, state, reason):
    train = fit_rows()
    val = fit_rows((state,), (0,), (1.0,))
    rotations = (
        ref.ValidationRotation(1, train, train),
        ref.ValidationRotation(fold, train, val),
    )
    with pytest.raises(ref.IncompleteSelection) as error:
        ref.select_references(rotations)
    assert error.value.missing_arms == ref.ARMS
    assert error.value.choice.trials["reason"].unique().to_list() == [reason]
    assert error.value.choice.trials.height == 50
