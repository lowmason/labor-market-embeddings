"""Fold-local preprocessing, matched ridge selection and target-free forecasts."""

from dataclasses import dataclass, field
from functools import cache
from itertools import product

import numpy as np
import polars as pl
from scipy import sparse
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder

from .panel import Panel
from .splits import OuterSplit
from .text import TextProvider

GRID = (1.0, 0.1, 0.01, 0.001, 0.0001)
ECONOMIC = ("lagged_growth", "log_employment", "log_establishments", "log_wages")
ANCESTORS = ("sector_code", "ancestor3", "group_code", "ancestor5")
KEYS = ("code", "feature_year")
IDENTITY = {"regime": pl.String, "origin_year": pl.Int64, "fold": pl.Int64}
EXPECTED = {**IDENTITY, "code": pl.String}
PREDICTIONS = {**EXPECTED, "arm": pl.String, "prediction": pl.Float64}
FAILURES = {**IDENTITY, "arm": pl.String, "reason": pl.String}
type Block = sparse.spmatrix | np.ndarray
type Penalties = tuple[float, ...]


def _design(blocks, penalties):
    return sparse.hstack(
        [
            sparse.csr_matrix(x) / np.sqrt(p)
            for x, p in zip(blocks, penalties, strict=True)
        ],
        format="csr",
    )


@dataclass
class BlockRidge:
    estimator: Ridge
    penalties: Penalties

    def predict(self, blocks: tuple[Block, ...]) -> np.ndarray:
        return self.estimator.predict(_design(blocks, self.penalties))


def fit_block_ridge(
    blocks: tuple[Block, ...], y: np.ndarray, penalties: Penalties
) -> BlockRidge:
    if any(p <= 0 or not np.isfinite(p) for p in penalties):
        raise ValueError("Penalties must be finite and positive")
    estimator = Ridge(alpha=len(y), fit_intercept=True, solver="lsqr", tol=1e-10)
    return BlockRidge(estimator.fit(_design(blocks, penalties), y), penalties)


@dataclass(frozen=True)
class SelectedFit:
    regime: str
    origin_year: int
    fold: int
    family: str
    penalties: dict[str, Penalties]
    inner_year: int
    inner_keys: tuple  # (held-out fold, training keys, validation keys) per rotation


@dataclass(frozen=True)
class ForecastResult:
    predictions: pl.DataFrame
    expected_keys: pl.DataFrame
    selections: tuple[SelectedFit, ...]
    failures: pl.DataFrame

    @property
    def final_known(self):
        return next(
            (
                s
                for s in self.selections
                if s.regime == "known" and s.origin_year == 2024
            ),
            None,
        )


def _scaled(train, score):
    if not np.isfinite(train).all() or not np.isfinite(score).all():
        raise ValueError("nonfinite numerical features")
    mean = train.mean(axis=0)
    deviation = train.std(axis=0)
    active = (train.max(axis=0) != train.min(axis=0)) & (deviation > 0)
    return tuple(
        np.divide(x - mean, deviation, out=np.zeros_like(x, dtype=float), where=active)
        for x in (train, score)
    )


def _indicators(train, score, cols):
    if any(
        frame.select(cols).null_count().to_numpy().any() for frame in (train, score)
    ):
        raise ValueError("missing industry hierarchy")
    enc = OneHotEncoder(handle_unknown="ignore")
    return enc.fit_transform(train.select(cols).to_numpy()), enc.transform(
        score.select(cols).to_numpy()
    )


def reference_blocks(train, score):
    econ = _scaled(*(frame.select(ECONOMIC).to_numpy() for frame in (train, score)))
    hierarchy = _indicators(train, score, ANCESTORS)
    shared = tuple(sparse.hstack(pair, format="csr") for pair in zip(econ, hierarchy))
    return shared, _indicators(train, score, ["code"])


def _vector_matrix(table, codes):
    if table is None or table["code"].n_unique() != table.height:
        raise ValueError("missing or duplicate industry vectors")
    lookup = dict(table.select("code", "vector").iter_rows())
    return np.array([lookup[code] for code in codes], dtype=float)


def fit_code_pca(table, codes):
    values = _vector_matrix(table, sorted(set(codes)))
    if min(values.shape) < 16 or len(values) < 17:
        raise ValueError("fewer than 16 nonzero PCA components")
    pca = PCA(n_components=16, svd_solver="full").fit(values)
    tolerance = pca.singular_values_[0] * max(values.shape) * np.finfo(values.dtype).eps
    if pca.singular_values_[-1] <= tolerance:
        raise ValueError("fewer than 16 nonzero PCA components")
    return pca


def _embedding(table, train, score):
    codes = sorted(set(train) | set(score))
    pca = fit_code_pca(table, train)
    coordinates = pca.transform(_vector_matrix(table, codes))
    index = dict(zip(codes, range(len(codes))))
    return _scaled(*(coordinates[[index[c] for c in rows]] for rows in (train, score)))


def _rows(frame, keys):
    return keys.join(frame, on=KEYS, how="left", validate="1:1", maintain_order="left")


@dataclass
class Rotation:
    shared: tuple
    leaf: tuple
    embeddings: dict
    labels: np.ndarray
    validation: np.ndarray | None
    issues: dict

    def blocks(self, family, arm):
        pairs = [self.shared]
        if family == "hierarchy_leaf":
            pairs.append(self.leaf)
        if arm in ("frozen", "adapted"):
            pairs.append(self.embeddings[arm])
        return tuple(zip(*pairs))


def _prepare(panel, train_keys, score_keys, load_vectors, excluded, *, inner):
    train, score = (_rows(panel.features, k) for k in (train_keys, score_keys))
    shared, leaf = reference_blocks(train, score)
    embeddings, issues = {}, {}
    try:
        vectors = load_vectors(excluded)
    except (ValueError, RuntimeError, OSError) as exc:
        issues.update(frozen=str(exc), adapted=str(exc))
    else:
        for arm in ("frozen", "adapted"):
            try:
                table = getattr(vectors, arm)
                if table is None:
                    raise ValueError(
                        f"{vectors.record.get('status')}: {vectors.record.get('error')}"
                    )
                embeddings[arm] = _embedding(table, train["code"], score["code"])
            except (ValueError, KeyError, np.linalg.LinAlgError) as exc:
                issues[arm] = str(exc)
    labels = _rows(panel.targets, train_keys)["growth"].to_numpy()
    validation = (
        _rows(panel.targets, score_keys)["growth"].to_numpy() if inner else None
    )
    if not np.isfinite(labels).all() or (inner and not np.isfinite(validation).all()):
        raise ValueError("missing or nonfinite authorized outcome")
    return Rotation(shared, leaf, embeddings, labels, validation, issues)


def _tune(rotations, family, arm):
    matrices = [r.blocks(family, arm) for r in rotations]
    best = None
    for penalty in product(sorted(GRID, reverse=True), repeat=len(matrices[0][0])):
        total = 0.0
        for (train, score), rotation in zip(matrices, rotations):
            est = fit_block_ridge(train, rotation.labels, penalty)
            residual = est.predict(score) - rotation.validation
            total += residual @ residual
        if best is None or total < best[0]:
            best = total, penalty
    return best


@dataclass
class _Output:
    predictions: list = field(default_factory=list)
    expected: list = field(default_factory=list)
    selections: list = field(default_factory=list)
    failures: list = field(default_factory=list)

    def result(self):
        return ForecastResult(
            pl.DataFrame(self.predictions, schema=PREDICTIONS, orient="row"),
            pl.DataFrame(self.expected, schema=EXPECTED, orient="row"),
            tuple(self.selections),
            pl.DataFrame(self.failures, schema=FAILURES, orient="row"),
        )


def _select(panel, split, load_vectors, identity, out):
    fallback = None
    for candidate in split.inner_candidates:
        try:
            rotations = [
                _prepare(
                    panel,
                    s.train_keys,
                    s.validation_keys,
                    load_vectors,
                    s.excluded_groups,
                    inner=True,
                )
                for s in candidate
            ]
        except ValueError as exc:
            out.failures.append(
                (*identity, "inner", f"{candidate[0].validation_year}: {exc}")
            )
            continue
        issues = {arm for r in rotations for arm in r.issues}
        for s, r in zip(candidate, rotations):
            for arm, msg in r.issues.items():
                out.failures.append(
                    (
                        *identity,
                        arm,
                        f"inner {s.validation_year} fold {s.heldout_fold}: {msg}",
                    )
                )
        if not issues:
            break
        if fallback is None:
            fallback = candidate, rotations, issues
    else:
        if fallback is None:
            return None
        candidate, rotations, issues = fallback

    tuned = {
        family: _tune(rotations, family, family)
        for family in ("hierarchy", "hierarchy_leaf")
    }
    family = min(tuned, key=lambda name: tuned[name][0])
    penalties = {name: pair[1] for name, pair in tuned.items()}
    penalties["selected"] = penalties[family]
    for arm in ("frozen", "adapted"):
        if arm not in issues:
            penalties[arm] = _tune(rotations, family, arm)[1]
    keys = tuple(
        (s.heldout_fold, tuple(s.train_keys.rows()), tuple(s.validation_keys.rows()))
        for s in candidate
    )
    return SelectedFit(*identity, family, penalties, candidate[0].validation_year, keys)


def _forecast(panel, train, score, load_vectors, excluded, selection, identity, out):
    rotation = _prepare(panel, train, score, load_vectors, excluded, inner=False)
    predictions = {
        "zero": np.zeros(score.height),
        "persistence": _rows(panel.features, score)["lagged_growth"],
    }
    for arm, reason in rotation.issues.items():
        out.failures.append((*identity, arm, f"outer: {reason}"))
    for arm, penalties in selection.penalties.items():
        if arm == "selected" or arm in rotation.issues:
            continue
        family = arm if arm in ("hierarchy", "hierarchy_leaf") else selection.family
        training, scoring = rotation.blocks(family, arm)
        predictions[arm] = fit_block_ridge(
            training, rotation.labels, penalties
        ).predict(scoring)
    predictions["selected"] = predictions[selection.family]
    for arm, values in predictions.items():
        out.predictions.extend(
            (*identity, code, arm, float(value))
            for code, value in zip(score["code"], values, strict=True)
        )


def predict_primary(
    panel: Panel, splits: tuple[OuterSplit, ...], text: TextProvider
) -> ForecastResult:
    out = _Output()
    load_vectors = cache(text.vectors)
    for split in splits:
        identity = (
            split.regime,
            split.origin_year,
            -1 if split.heldout_fold is None else split.heldout_fold,
        )
        out.expected.extend((*identity, code) for code in split.forecast_keys["code"])
        if split.reason:
            out.failures.append((*identity, "all", split.reason))
            continue
        try:
            selection = _select(panel, split, load_vectors, identity, out)
            if selection is None:
                raise ValueError("no qualified inner year")
            _forecast(
                panel,
                split.train_keys,
                split.forecast_keys,
                load_vectors,
                split.excluded_groups,
                selection,
                identity,
                out,
            )
            out.selections.append(selection)
        except ValueError as exc:
            out.failures.append((*identity, "all", str(exc)))
    return out.result()


def predict_recent(
    panel: Panel, selection: SelectedFit | None, text: TextProvider
) -> ForecastResult:
    identity = ("recent", 2024, -1)
    out = _Output()
    recent = panel.features.filter(
        (pl.col("feature_year") == 2024) & pl.col("origin_date").is_not_null()
    )
    cutoffs = recent["origin_date"].unique().to_list()
    if len(cutoffs) != 1:
        out.failures.append((*identity, "all", "missing or conflicting 2024 cutoff"))
        return out.result()
    earlier = panel.features.filter(
        (pl.col("feature_year") == 2023) & (pl.col("origin_date") <= cutoffs[0])
    )
    train = (
        earlier.select(KEYS)
        .join(panel.targets, on=KEYS)
        .filter(
            (pl.col("target_available_date") <= cutoffs[0])
            & pl.col("growth").is_finite()
        )
        .select(KEYS)
        .sort(KEYS)
    )
    score = (
        recent.join(train.select("code"), on="code", how="semi").select(KEYS).sort(KEYS)
    )
    out.expected.extend((*identity, code) for code in score["code"])
    if (
        selection is None
        or (selection.regime, selection.origin_year) != ("known", 2024)
        or not {"hierarchy", "hierarchy_leaf", "frozen", "adapted"}
        <= selection.penalties.keys()
        or train.is_empty()
        or score.is_empty()
    ):
        out.failures.append(
            (*identity, "all", "missing 2024 selection or usable recent rows")
        )
    else:
        try:
            _forecast(
                panel, train, score, text.vectors, frozenset(), selection, identity, out
            )
            out.selections.append(selection)
        except ValueError as exc:
            out.failures.append((*identity, "all", str(exc)))
    return out.result()
