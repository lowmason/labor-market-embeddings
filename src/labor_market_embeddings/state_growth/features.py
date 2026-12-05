"""Fit split-local economic, categorical, state, and industry features."""

from dataclasses import dataclass, fields
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
import polars as pl
from scipy.sparse import csr_array, hstack
from sklearn.decomposition import PCA
from sklearn.preprocessing import OneHotEncoder

from .panel import HIERARCHY

_FROZEN_SHA256 = "63cec1faad95be651630abccba75ab75e502a385c5fc9c847903c91621f4336a"
_FROZEN_DIMENSIONS = 384
ECONOMIC_COLUMNS = (
    "lagged_growth",
    "log_employment",
    "log_establishments",
    "log_wages",
)
SHARED_INDICATORS = ("division_code", *HIERARCHY)
EFFECT_INDICATORS = ("state", "code")
# Official 2022 NAICS sectors, including combined ranges used by the codebook.
SECTOR_CODES = (
    "11",
    "21",
    "22",
    "23",
    "31-33",
    "42",
    "44-45",
    "48-49",
    "51",
    "52",
    "53",
    "54",
    "55",
    "56",
    "61",
    "62",
    "71",
    "72",
    "81",
    "92",
)


@dataclass(frozen=True)
class FeatureBlocks:
    shared: csr_array
    effects: csr_array
    state_vectors: np.ndarray
    industry_vectors: np.ndarray
    vector_supported: np.ndarray


@dataclass(frozen=True)
class AdditiveFit:
    economic_mean: np.ndarray
    economic_scale: np.ndarray
    shared_encoder: OneHotEncoder
    effects_encoder: OneHotEncoder

    def linear_blocks(self, rows: pl.DataFrame):
        """Build feature blocks in input row order using the fitted support."""
        economic = _standardize(
            _economic_values(rows), self.economic_mean, self.economic_scale
        )
        shared = hstack(
            (
                csr_array(economic),
                _encode(self.shared_encoder, rows, SHARED_INDICATORS),
            ),
            format="csr",
        )
        effects = _encode(self.effects_encoder, rows, EFFECT_INDICATORS)
        return csr_array(shared), effects

    def transform(self, rows: pl.DataFrame) -> FeatureBlocks:
        empty = np.empty((rows.height, 0))
        return FeatureBlocks(
            *self.linear_blocks(rows), empty, empty, np.zeros(rows.height, dtype=bool)
        )


@dataclass(frozen=True)
class FeatureFit(AdditiveFit):
    sector_codes: tuple[str, ...]
    state_mean: np.ndarray
    state_scale: np.ndarray
    state_codes: tuple[str, ...]
    state_coordinates: np.ndarray
    pca_mean: np.ndarray
    pca_components: np.ndarray
    industry_mean: np.ndarray
    industry_scale: np.ndarray
    industry_codes: tuple[str, ...]
    industry_coordinates: np.ndarray

    def transform(self, rows: pl.DataFrame) -> FeatureBlocks:
        shared, effects = self.linear_blocks(rows)
        states, state_supported = _lookup(
            rows["state"], self.state_codes, self.state_coordinates
        )
        industries, industry_supported = _lookup(
            rows["code"], self.industry_codes, self.industry_coordinates
        )
        return FeatureBlocks(
            csr_array(shared),
            effects,
            states,
            industries,
            state_supported & industry_supported,
        )


def read_frozen_vectors(path: Path) -> pl.DataFrame:
    """Authenticate the original Stage 1 parquet bytes before decoding."""
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != _FROZEN_SHA256:
        raise ValueError(f"SHA-256 verification failed for frozen vectors at {path}")
    frame = pl.read_parquet(BytesIO(contents))
    _validate_frozen_vectors(frame)
    return frame


def _validate_frozen_vectors(frame: pl.DataFrame) -> None:
    if frame.schema != {"code": pl.String, "vector": pl.List(pl.Float64)}:
        raise ValueError(
            "Frozen vectors require code: String and vector: List(Float64)"
        )
    if frame["code"].null_count() or frame["code"].n_unique() != frame.height:
        raise ValueError("Frozen industry codes must be non-null and unique")
    lengths = frame["vector"].list.len()
    if lengths.null_count() or (lengths != _FROZEN_DIMENSIONS).any():
        raise ValueError(
            f"Each frozen vector must have {_FROZEN_DIMENSIONS} dimensions"
        )
    if not frame["vector"].explode().is_finite().fill_null(False).all():
        raise ValueError("Frozen vector coordinates must be finite")


def _economic_values(rows: pl.DataFrame) -> np.ndarray:
    return rows.select(ECONOMIC_COLUMNS).to_numpy().astype(np.float64, copy=False)


def _scaler(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    # A mean rounded away from an exactly constant input can give nonzero std.
    constant = values.min(axis=0) == values.max(axis=0)
    return values.mean(axis=0), np.where(constant, 0.0, values.std(axis=0))


def _standardize(values: np.ndarray, mean: np.ndarray, scale: np.ndarray) -> np.ndarray:
    return np.divide(values - mean, scale, out=np.zeros_like(values), where=scale != 0)


def _encode(
    encoder: OneHotEncoder, rows: pl.DataFrame, columns: tuple[str, ...]
) -> csr_array:
    if rows.is_empty():
        return csr_array((0, sum(map(len, encoder.categories_))), dtype=np.float64)
    return csr_array(encoder.transform(rows.select(columns).to_numpy()))


def _lookup(
    keys: pl.Series, fitted_keys: tuple[str, ...], coordinates: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    indices = {key: index for index, key in enumerate(fitted_keys)}
    positions = np.fromiter((indices.get(key, -1) for key in keys), dtype=np.intp)
    supported = positions >= 0
    result = np.zeros((len(keys), coordinates.shape[1]), dtype=np.float64)
    result[supported] = coordinates[positions[supported]]
    return result, supported


def _state_profiles(train: pl.DataFrame) -> tuple[tuple[str, ...], np.ndarray]:
    if not train["sector_code"].is_in(SECTOR_CODES).fill_null(False).all():
        raise ValueError("State composition requires official 2022 NAICS sector codes")
    state_year = ["state", "feature_year"]
    # QCEW employment is an integer count. Sum the counts before dividing,
    # then reduce floating-point shares in fixed sector and year order.
    employment = (
        train.group_by(*state_year, "sector_code")
        .agg(pl.col("employment").sum())
        .pivot(
            on="sector_code",
            on_columns=SECTOR_CODES,
            index=state_year,
            values="employment",
        )
        .sort(state_year)
    )
    state_codes = []
    profiles = []
    for state_rows in employment.partition_by("state", maintain_order=True):
        state_codes.append(state_rows["state"][0])
        counts = state_rows.select(pl.col(SECTOR_CODES).fill_null(0)).to_numpy()
        shares = counts / counts.sum(axis=1, keepdims=True)
        profiles.append(np.sqrt(shares.mean(axis=0)))
    return tuple(state_codes), np.stack(profiles)


def _industry_pca(
    train: pl.DataFrame, frozen: pl.DataFrame, width: int
) -> tuple[tuple[str, ...], PCA, np.ndarray]:
    industries = train.select("code").unique().sort("code")
    vectors = industries.join(frozen, on="code", how="left", maintain_order="left")
    if vectors["vector"].null_count():
        raise ValueError("A fitting industry is missing its frozen vector")
    raw = vectors["vector"].list.to_array(_FROZEN_DIMENSIONS).to_numpy()
    if not 1 <= width <= min(raw.shape[0] - 1, raw.shape[1]):
        raise ValueError("PCA width requires enough training industries and dimensions")
    pca = PCA(n_components=width, svd_solver="full").fit(raw)
    singular_values = pca.singular_values_
    tolerance = singular_values[0] * max(raw.shape) * np.finfo(raw.dtype).eps
    if not (np.isfinite(singular_values) & (singular_values > tolerance)).all():
        raise ValueError(f"Industry PCA requires {width} finite nonzero components")
    return tuple(industries["code"]), pca, pca.transform(raw)


def fit_additive_features(train: pl.DataFrame) -> AdditiveFit:
    economic_mean, economic_scale = _scaler(_economic_values(train))
    shared_encoder = OneHotEncoder(handle_unknown="ignore").fit(
        train.select(SHARED_INDICATORS).to_numpy()
    )
    effects_encoder = OneHotEncoder(handle_unknown="ignore").fit(
        train.select(EFFECT_INDICATORS).to_numpy()
    )
    return AdditiveFit(economic_mean, economic_scale, shared_encoder, effects_encoder)


def fit_features(train: pl.DataFrame, frozen: pl.DataFrame, width: int) -> FeatureFit:
    """Fit every feature transform using only the split's permitted rows."""
    _validate_frozen_vectors(frozen)
    industry_codes, pca, industry_scores = _industry_pca(train, frozen, width)
    industry_mean, industry_scale = _scaler(industry_scores)
    state_codes, profiles = _state_profiles(train)
    state_mean, state_scale = _scaler(profiles)
    additive = fit_additive_features(train)
    return FeatureFit(
        **{f.name: getattr(additive, f.name) for f in fields(additive)},
        sector_codes=SECTOR_CODES,
        state_mean=state_mean,
        state_scale=state_scale,
        state_codes=state_codes,
        state_coordinates=_standardize(profiles, state_mean, state_scale),
        pca_mean=pca.mean_,
        pca_components=pca.components_,
        industry_mean=industry_mean,
        industry_scale=industry_scale,
        industry_codes=industry_codes,
        industry_coordinates=_standardize(
            industry_scores, industry_mean, industry_scale
        ),
    )
