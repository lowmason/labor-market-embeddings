"""Count-weighted alternating ridge fits for the rank-eight pair vector."""

from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve


@dataclass(frozen=True)
class JointFit:
    u: np.ndarray
    v: np.ndarray
    objectives: tuple[float, ...]
    stop_reason: str

    def embed(self, state, industry):
        return (state @ self.u) * (industry @ self.v)


@dataclass
class JointStats:
    states: np.ndarray
    grams: np.ndarray
    rhs: np.ndarray
    sum_squares: float
    count: float

    @classmethod
    def from_pairs(cls, state, industry, residuals, counts, within_pair_sse):
        g, a, y, w = [
            np.asarray(x, dtype=np.float64)
            for x in (state, industry, residuals, counts)
        ]
        if (
            g.ndim != 2
            or a.ndim != 2
            or len(g) != len(a)
            or y.shape != (len(g),)
            or w.shape != y.shape
            or not len(y)
            or not all(np.isfinite(x).all() for x in (g, a, y, w, within_pair_sse))
            or (w <= 0).any()
            or within_pair_sse < 0
        ):
            raise ValueError("invalid joint fitting pairs")
        states, index = np.unique(g, axis=0, return_inverse=True)
        grams, rhs = [], []
        for i in range(len(states)):
            mask = index == i
            ai, wi = a[mask], w[mask]
            grams.append(ai.T @ (wi[:, None] * ai))
            rhs.append(ai.T @ (wi * y[mask]))
        return cls(
            states,
            np.stack(grams),
            np.stack(rhs),
            float(w @ (y * y) + within_pair_sse),
            float(w.sum()),
        )

    def fit(self, bilinear, penalty):
        if not np.isfinite(penalty) or penalty <= 0 or not np.isfinite(bilinear).all():
            raise ValueError("invalid joint initialization")
        left, s, right = np.linalg.svd(
            np.asarray(bilinear, dtype=np.float64), full_matrices=False
        )
        k = min(8, len(s))
        u = np.zeros((self.states.shape[1], 8))
        v = np.zeros((self.rhs.shape[1], 8))
        u[:, :k] = left[:, :k] * np.sqrt(s[:k])
        v[:, :k] = right[:k].T * np.sqrt(s[:k])

        def objective():
            beta = (self.states @ u) @ v.T
            quadratic = np.einsum("si,sij,sj->", beta, self.grams, beta)
            loss = (
                self.sum_squares + quadratic - 2 * np.sum(beta * self.rhs)
            ) / self.count
            return float(loss + penalty * (np.sum(u * u) + np.sum(v * v)))

        def update(gram, rhs):
            gram = gram.reshape(rhs.size, rhs.size)
            gram.flat[:: rhs.size + 1] += self.count * penalty
            return solve(gram, rhs.ravel(), assume_a="pos").reshape(rhs.shape)

        objectives = [objective()]
        reason = "budget_limit"
        for _ in range(30):
            projected = v.T @ self.grams @ v
            state_outer = self.states[:, :, None] * self.states[:, None, :]
            gram = np.einsum("sij,skl->ikjl", state_outer, projected, optimize=True)
            u = update(gram, self.states.T @ (self.rhs @ v))
            projected = self.states @ u
            latent_outer = projected[:, :, None] * projected[:, None, :]
            gram = np.einsum("sij,skl->ikjl", self.grams, latent_outer, optimize=True)
            v = update(gram, self.rhs.T @ projected)
            value = objective()
            previous = objectives[-1]
            if not np.isfinite(
                [previous, value]
            ).all() or value - previous > 1e-12 * max(1, abs(previous)):
                raise ValueError("nonfinite or increasing joint objective")
            objectives.append(value)
            if previous - value <= 1e-6 * max(abs(previous), 1e-12):
                reason = "converged"
                break
        return JointFit(u, v, tuple(objectives), reason)


def fit_joint(state, industry, residuals, counts, within_pair_sse, bilinear, penalty):
    return JointStats.from_pairs(
        state, industry, residuals, counts, within_pair_sse
    ).fit(bilinear, penalty)
