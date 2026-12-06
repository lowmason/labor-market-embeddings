"""Split-local reference forecasts and row-pooled penalty selection."""

from dataclasses import dataclass, field
from itertools import product
from time import perf_counter

import numpy as np
import polars as pl
from scipy.linalg import solve

from ..growth.forecast import GRID, BlockRidge, fit_block_ridge
from .features import FeatureBlocks

ARMS = ("additive", "separate", "state_sector", "exact_pair", "bilinear")
KEYS = ("state", "code", "feature_year")


@dataclass(frozen=True)
class FitRows:
    rows: pl.DataFrame
    blocks: FeatureBlocks
    growth: np.ndarray


@dataclass(frozen=True)
class ValidationRotation:
    fold: int
    train: FitRows
    validation: FitRows


@dataclass
class ReferenceChoice:
    penalties: dict[str, tuple[float, ...]]
    inner_rmse: dict[str, float]
    family: str | None
    trials: pl.DataFrame
    rotations: dict[int, "RotationFit"] = field(default_factory=dict, repr=False)


class IncompleteSelection(ValueError):
    def __init__(self, choice, missing_arms):
        self.choice = choice
        self.missing_arms = tuple(missing_arms)
        super().__init__(f"No complete trials for {', '.join(missing_arms)}")


def simple_forecasts(rows):
    return {
        "zero": np.zeros(rows.height),
        "persistence": rows["lagged_growth"].to_numpy(),
    }


def _linear(blocks, separate=False):
    base = (blocks.shared, blocks.effects)
    if separate:
        return (*base, np.column_stack((blocks.state_vectors, blocks.industry_vectors)))
    return base


@dataclass
class Indicator:
    column: str
    adjustments: pl.DataFrame

    def predict(self, rows):
        return (
            rows.select("state", self.column)
            .join(
                self.adjustments,
                on=["state", self.column],
                how="left",
                maintain_order="left",
            )["adjustment"]
            .fill_null(0)
            .to_numpy()
        )


def _indicator(train, residuals, column, penalty):
    groups = (
        train.rows.select("state", column)
        .with_columns(residual=residuals)
        .group_by("state", column)
        .agg(
            (pl.col("residual").sum() / (pl.len() + len(residuals) * penalty)).alias(
                "adjustment"
            )
        )
    )
    return Indicator(column, groups)


@dataclass
class BilinearStats:
    gram: np.ndarray
    rhs: np.ndarray
    count: int
    shape: tuple[int, int]

    def fit(self, penalty):
        matrix = self.gram.copy()
        matrix.flat[:: len(self.rhs) + 1] += self.count * penalty
        return solve(matrix, self.rhs, assume_a="pos").reshape(self.shape)


def bilinear_stats(train, residuals):
    groups = (
        train.rows.select("state", "code")
        .with_row_index()
        .with_columns(residual=residuals)
        .group_by("state", "code", maintain_order=True)
        .agg(pl.col("index").first(), pl.len().alias("count"), pl.col("residual").sum())
    )
    g, a = train.blocks.state_vectors, train.blocks.industry_vectors
    shape = (g.shape[1], a.shape[1])
    width = shape[0] * shape[1]
    gram, rhs = np.zeros((width, width)), np.zeros(width)
    # Each state's standardized coordinate vector is fixed across industries and years.
    # Factor its outer product out of that state's weighted industry second moment.
    for group in groups.partition_by("state", maintain_order=True):
        idx = group["index"].to_numpy()
        state = np.asarray(g[idx[0]], dtype=np.float64)
        industry = np.asarray(a[idx], dtype=np.float64)
        weights = group["count"].to_numpy()
        industry_gram = industry.T @ (weights[:, None] * industry)
        industry_rhs = industry.T @ group["residual"].to_numpy()
        gram += np.kron(np.outer(state, state), industry_gram)
        rhs += np.outer(state, industry_rhs).ravel()
    return BilinearStats(gram, rhs, len(residuals), shape)


def fit_bilinear(train, residuals, penalty):
    return bilinear_stats(train, residuals).fit(penalty)


def _interaction(blocks, matrix):
    return np.einsum("ni,ni->n", blocks.state_vectors @ matrix, blocks.industry_vectors)


@dataclass
class ReferenceFits:
    additive: BlockRidge
    separate: BlockRidge
    state_sector: Indicator
    exact_pair: Indicator
    bilinear: np.ndarray
    family: str
    stats: BilinearStats

    def parent_prediction(self, rows, blocks):
        return self.separate.predict(_linear(blocks, True)) + self.state_sector.predict(
            rows
        )

    def residuals(self, train):
        return train.growth - self.parent_prediction(train.rows, train.blocks)

    def predict(self, rows, blocks):
        additive = self.additive.predict(_linear(blocks))
        separate = self.separate.predict(_linear(blocks, True))
        parent = separate + self.state_sector.predict(rows)
        forecasts = {
            "additive": additive,
            "separate": separate,
            "state_sector": parent,
            "exact_pair": parent + self.exact_pair.predict(rows),
            "bilinear": parent + _interaction(blocks, self.bilinear),
        }
        for arm in ARMS[1:]:
            forecasts[arm] = np.where(blocks.vector_supported, forecasts[arm], additive)
        forecasts["selected_reference"] = forecasts[self.family].copy()
        return forecasts


@dataclass
class ReferenceBuilder:
    """Refit selected blocks once, retaining the common residuals for both challengers."""

    train: FitRows
    choice: ReferenceChoice
    models: dict = field(default_factory=dict)
    residuals: np.ndarray | None = None
    stats: BilinearStats | None = None

    def fit(self, arm):
        train, p = self.train, self.choice.penalties
        if arm in ("additive", "separate"):
            separate = arm == "separate"
            design = _linear(train.blocks, separate)
            model = fit_block_ridge(
                design, train.growth, p["additive"] + (p[arm] if separate else ())
            )
            if separate:
                self.residuals = train.growth - model.predict(design)
        else:
            parent = "separate" if arm == "state_sector" else "state_sector"
            if parent not in self.models:
                raise ValueError("missing fitted parent")
            if arm == "bilinear":
                model = self.bilinear_stats().fit(*p[arm])
            else:
                column = "sector_code" if arm == "state_sector" else "code"
                model = _indicator(train, self.residuals, column, *p[arm])
                if arm == "state_sector":
                    self.residuals = self.residuals - model.predict(train.rows)
        self.models[arm] = model
        return model

    def bilinear_stats(self):
        if self.stats is None:
            self.stats = bilinear_stats(self.train, self.residuals)
        return self.stats

    def predict_arm(self, arm, rows, blocks, predictions):
        model = self.models[arm]
        if arm in ("additive", "separate"):
            return model.predict(_linear(blocks, arm == "separate"))
        parent = "separate" if arm == "state_sector" else "state_sector"
        if parent not in predictions:
            raise ValueError(f"missing {parent} parent predictions")
        if arm == "bilinear":
            return predictions[parent] + _interaction(blocks, model)
        return predictions[parent] + model.predict(rows)


def fit_references(train, choice):
    builder = ReferenceBuilder(train, choice)
    for arm in ARMS:
        builder.fit(arm)
    return ReferenceFits(**builder.models, family=choice.family, stats=builder.stats)


@dataclass
class RotationFit:
    rotation: ValidationRotation
    train_prediction: np.ndarray | None = None
    validation_prediction: np.ndarray | None = None
    stats: BilinearStats | None = None


def _trial(state, arm, penalties, selected):
    train, val = state.rotation.train, state.rotation.validation
    if arm in ("additive", "separate"):
        separate = arm == "separate"
        p = selected["additive"] + penalties if separate else penalties
        model = fit_block_ridge(_linear(train.blocks, separate), train.growth, p)
        return model.predict(_linear(val.blocks, separate)), model
    residuals = train.growth - state.train_prediction
    if arm == "bilinear":
        if state.stats is None:
            state.stats = bilinear_stats(train, residuals)
        matrix = state.stats.fit(*penalties)
        return state.validation_prediction + _interaction(val.blocks, matrix), matrix
    column = "code" if arm == "exact_pair" else "sector_code"
    model = _indicator(train, residuals, column, *penalties)
    return state.validation_prediction + model.predict(val.rows), model


def _rotation_error(rotations):
    if len({r.fold for r in rotations}) != len(rotations):
        return "duplicate validation fold"
    keys = [r.validation.rows.select(KEYS) for r in rotations]
    if not keys or any(frame.is_empty() for frame in keys):
        return "empty validation keys"
    if pl.concat(keys).is_duplicated().any():
        return "duplicate validation keys"
    return None


def select_references(rotations):
    rotation_error = _rotation_error(rotations)
    states = [RotationFit(r) for r in rotations]
    choice = ReferenceChoice({}, {}, None, pl.DataFrame())
    records = []
    for arm in ARMS:
        grid = product(GRID, repeat=2 if arm == "additive" else 1)
        best = np.inf
        winners = []
        for penalties in grid:
            fitted = []
            total = 0.0
            n_rows = 0
            for state in states:
                rotation = state.rotation
                val = rotation.validation
                start = perf_counter()
                reason = None
                sse = None
                try:
                    if rotation_error:
                        raise ValueError(rotation_error)
                    if arm != "additive" and not val.blocks.vector_supported.all():
                        raise ValueError("unsupported validation vectors")
                    pred, model = _trial(state, arm, penalties, choice.penalties)
                    if (
                        pred.shape != (val.rows.height,)
                        or val.growth.shape != pred.shape
                    ):
                        raise ValueError("incomplete validation predictions")
                    error = pred - val.growth
                    sse = float(error @ error)
                    if not np.isfinite(sse):
                        raise ValueError("nonfinite validation error")
                    total += sse
                    n_rows += len(pred)
                    fitted.append((pred, model))
                except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
                    reason = str(exc)
                records.append(
                    {
                        "arm": arm,
                        "penalties": list(penalties),
                        "fold": rotation.fold,
                        "n": val.rows.height,
                        "sse": sse,
                        "reason": reason,
                        "elapsed_seconds": perf_counter() - start,
                    }
                )
            if n_rows and len(fitted) == len(states):
                rmse = np.sqrt(total / n_rows)
                if rmse < best:
                    best, winners = rmse, fitted
                    choice.penalties[arm] = penalties
                    choice.inner_rmse[arm] = rmse
        if not winners:
            if arm == "exact_pair":
                continue
            break
        if arm in ("separate", "state_sector"):
            for state, (pred, model) in zip(states, winners, strict=True):
                train = state.rotation.train
                if arm == "separate":
                    state.train_prediction = model.predict(_linear(train.blocks, True))
                else:
                    state.train_prediction += model.predict(train.rows)
                state.validation_prediction = pred
    choice.trials = pl.DataFrame(
        records,
        schema={
            "arm": pl.String,
            "penalties": pl.List(pl.Float64),
            "fold": pl.Int64,
            "n": pl.Int64,
            "sse": pl.Float64,
            "reason": pl.String,
            "elapsed_seconds": pl.Float64,
        },
    )
    missing = [arm for arm in ARMS if arm not in choice.penalties]
    if "state_sector" in choice.penalties:
        choice.rotations.update((s.rotation.fold, s) for s in states)
    if missing:
        raise IncompleteSelection(choice, missing)
    choice.family = min(ARMS, key=choice.inner_rmse.__getitem__)
    return choice
