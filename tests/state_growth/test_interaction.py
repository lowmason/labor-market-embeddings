import numpy as np

from labor_market_embeddings.state_growth.interaction import fit_joint


def test_rank_eight_vector_and_objective():
    rng = np.random.default_rng(121)
    g, a = rng.normal(size=(2, 35, 9))
    annual = rng.normal(size=(35, 3))
    means = annual.mean(axis=1)
    fit = fit_joint(
        g,
        a,
        means,
        np.full(35, 3),
        ((annual - means[:, None]) ** 2).sum(),
        rng.normal(size=(9, 9)),
        0.01,
    )
    z = fit.embed(g, a)
    assert z.shape == (35, 8)
    pred = np.einsum("ij,jk,ik->i", g, fit.u @ fit.v.T, a)
    np.testing.assert_allclose(z.sum(axis=1), pred)
    np.testing.assert_allclose(
        fit.objectives[-1],
        ((annual - pred[:, None]) ** 2).mean()
        + 0.01 * ((fit.u**2).sum() + (fit.v**2).sum()),
    )
    assert len(fit.objectives) <= 31
    assert (np.diff(fit.objectives) <= 1e-12 * np.maximum(1, fit.objectives[:-1])).all()
