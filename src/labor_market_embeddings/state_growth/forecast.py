"""Fit and freeze predictions from split-local training and prediction packets."""

from dataclasses import dataclass, fields
from time import perf_counter

import numpy as np
import polars as pl

from . import references as ref
from .features import (
    EFFECT_INDICATORS,
    SHARED_INDICATORS,
    fit_additive_features,
    fit_features,
)
from .interaction import JointStats


@dataclass(frozen=True)
class InnerPacket:
    fold: int
    validation_year: int
    fit: pl.DataFrame
    validation: pl.DataFrame


@dataclass(frozen=True)
class OuterPacket:
    scope: str
    regime: str
    origin_year: int
    fold: int
    fit: pl.DataFrame
    predict: pl.DataFrame
    inner: tuple[InnerPacket, ...]
    reason: str | None


@dataclass
class SplitForecast:
    predictions: pl.DataFrame
    choices: pl.DataFrame
    trials: pl.DataFrame
    pair_vectors: pl.DataFrame
    support: pl.DataFrame
    failures: pl.DataFrame
    model_arrays: dict[str, np.ndarray]


def _rows(rows, transform):
    return ref.FitRows(rows, transform.transform(rows), rows["growth"].to_numpy())


def _joint_stats(train, residual):
    groups = (
        train.rows.select("state", "code")
        .with_row_index()
        .with_columns(residual=residual)
        .group_by("state", "code", maintain_order=True)
        .agg(
            pl.col("index").first(),
            pl.len().alias("n"),
            pl.col("residual").mean(),
            pl.col("residual").var(ddof=0).alias("variance"),
        )
    )
    idx = groups["index"].to_numpy()
    return JointStats.from_pairs(
        train.blocks.state_vectors[idx],
        train.blocks.industry_vectors[idx],
        groups["residual"],
        groups["n"],
        (groups["variance"] * groups["n"]).sum(),
    )


ERRORS = (ValueError, ArithmeticError, np.linalg.LinAlgError)


def _select_joint(choice):
    records = []
    best = np.inf
    winner = None
    summaries = {}
    for p in ref.GRID:
        total, n = 0.0, 0
        complete = True
        for fold, rotation in choice.rotations.items():
            start = perf_counter()
            val = rotation.rotation.validation
            reason = sse = None
            model = None
            try:
                if fold not in summaries:
                    train = rotation.rotation.train
                    summaries[fold] = _joint_stats(
                        train, train.growth - rotation.train_prediction
                    )
                if rotation.stats is None:
                    train = rotation.rotation.train
                    rotation.stats = ref.bilinear_stats(
                        train, train.growth - rotation.train_prediction
                    )
                model = summaries[fold].fit(rotation.stats.fit(p), p)
                error = (
                    rotation.validation_prediction
                    + model.embed(
                        val.blocks.state_vectors, val.blocks.industry_vectors
                    ).sum(axis=1)
                    - val.growth
                )
                sse = float(error @ error)
                if not np.isfinite(sse):
                    raise ValueError("nonfinite joint validation error")
                total += sse
                n += len(error)
            except ERRORS as exc:
                reason = str(exc)
                complete = False
            records.append(
                {
                    "arm": "joint",
                    "penalties": [p],
                    "fold": fold,
                    "n": val.rows.height,
                    "sse": sse,
                    "reason": reason,
                    "elapsed_seconds": perf_counter() - start,
                    "objectives": model.objectives if model is not None else None,
                    "sweeps": len(model.objectives) - 1 if model is not None else None,
                    "stop_reason": model.stop_reason if model is not None else None,
                }
            )
        if complete and n and np.sqrt(total / n) < best:
            best = np.sqrt(total / n)
            winner = p
    return winner, best, records


def _support(packet):
    pairs = packet.fit.group_by("state", "code").len(name="pair_outcomes")
    keys = packet.predict.select("state", "code")
    counts = keys.join(pairs, on=["state", "code"], how="left", maintain_order="left")
    for col, name in [("state", "other_state_pairs"), ("code", "other_industry_pairs")]:
        counts = counts.join(
            pairs.group_by(col).len(name=name),
            on=col,
            how="left",
            maintain_order="left",
        )
        counts = counts.with_columns(
            (
                pl.col(name).fill_null(0)
                - pl.col("pair_outcomes").is_not_null().cast(pl.UInt32)
            ).alias(name)
        )
    return counts.fill_null(0)


def _save_transform(fit, arrays):
    for f in fields(fit):
        if not f.name.endswith("encoder"):
            arrays[f.name] = np.asarray(getattr(fit, f.name))
    for encoder, cols in [
        (fit.shared_encoder, SHARED_INDICATORS),
        (fit.effects_encoder, EFFECT_INDICATORS),
    ]:
        for name, levels in zip(cols, encoder.categories_, strict=True):
            arrays["levels_" + name] = np.asarray(levels, dtype=str)


def forecast_split(
    packet: OuterPacket, frozen: pl.DataFrame, width: int, *, include_joint: bool
) -> SplitForecast:
    identity = {
        "scope": packet.scope,
        "regime": packet.regime,
        "origin_year": packet.origin_year,
        "fold": packet.fold,
        "width": width,
    }

    def tagged(frame):
        return frame.with_columns(
            **{
                k: pl.lit(v).cast(pl.Int64 if isinstance(v, int) else pl.String)
                for k, v in identity.items()
            }
        )

    years = sorted(packet.fit["feature_year"].unique().to_list())
    year = packet.inner[0].validation_year if packet.inner else None
    choices = []
    trials = []
    failures = []
    arrays = {}
    rows = packet.predict
    keys = rows.select("state", "code")
    vectors = keys.head(0).with_columns(
        pl.Series("vector", [], dtype=pl.List(pl.Float64))
    )
    preds = []

    def predict(arm, values, unsupported=None):
        keep = np.ones(len(values), dtype=bool)
        if unsupported is not None and unsupported.any():
            if additive_prediction is None:
                keep = ~unsupported
                fail(arm, "unsupported rows lack additive fallback")
            else:
                values = np.where(unsupported, additive_prediction, values)
        reason = (
            [None] * len(values)
            if unsupported is None
            else [None if ok else "unsupported component" for ok in ~unsupported]
        )
        preds.append(
            keys.with_columns(
                arm=pl.lit(arm),
                prediction=pl.Series(values, dtype=pl.Float64),
                fallback_reason=pl.Series(reason, dtype=pl.String),
            ).filter(keep)
        )

    def fail(arm, message):
        failures.append(
            {
                "arm": arm,
                "reason": str(message),
                "validation_year": year,
                "fit_years": years,
            }
        )

    def record(arm, p, rmse, family, count, elapsed):
        choices.append(
            {
                "arm": arm,
                "penalties": list(p),
                "inner_rmse": rmse,
                "selected_family": family,
                "parameter_count": count,
                "elapsed_seconds": elapsed,
                "fit_years": years,
                "validation_year": year,
            }
        )

    def transform_for(frame):
        try:
            return fit_features(frame, frozen, width)
        except ERRORS as exc:
            fail("vector", exc)
            return fit_additive_features(frame)

    additive_prediction = None
    for arm, values in ref.simple_forecasts(rows).items():
        predict(arm, values)
        record(arm, (), None, None, 0, 0.0)
    if packet.scope == "primary" and packet.reason:
        fail("split", packet.reason)
    elif packet.scope == "primary":
        failure_arm = "split"
        try:
            rotations = []
            for inner in packet.inner:
                transform = transform_for(inner.fit)
                rotations.append(
                    ref.ValidationRotation(
                        inner.fold,
                        _rows(inner.fit, transform),
                        _rows(inner.validation, transform),
                    )
                )
            try:
                choice = ref.select_references(rotations)
            except ref.IncompleteSelection as exc:
                choice = exc.choice
                for arm in exc.missing_arms:
                    fail(arm, exc)
            trials.extend(choice.trials.to_dicts())
            penalty = None
            if include_joint and choice.rotations:
                penalty, score, records = _select_joint(choice)
                trials.extend(records)
            transform = transform_for(packet.fit)
            _save_transform(transform, arrays)
            train = _rows(packet.fit, transform)
            blocks = transform.transform(rows) if rows.height else None
            p = choice.penalties
            builder = ref.ReferenceBuilder(train, choice)
            values = {}
            for arm in ref.ARMS:
                if arm not in p:
                    continue
                start = perf_counter()
                try:
                    if arm != "additive" and not train.blocks.vector_supported.all():
                        raise ValueError("outer vector transform unavailable")
                    model = builder.fit(arm)
                    if blocks:
                        values[arm] = builder.predict_arm(arm, rows, blocks, values)
                    if arm in ("additive", "separate"):
                        arrays[arm + "_coef"] = model.estimator.coef_
                        arrays[arm + "_intercept"] = np.asarray(
                            model.estimator.intercept_
                        )
                        count = model.estimator.coef_.size + 1
                    elif arm in ("state_sector", "exact_pair"):
                        col = model.column
                        model.adjustments = model.adjustments.sort("state", col)
                        for key in ("state", col, "adjustment"):
                            arr = model.adjustments[key].to_numpy()
                            arrays[arm + "_" + key] = (
                                arr.astype(str) if key != "adjustment" else arr
                            )
                        count = model.adjustments.height
                    else:
                        arrays["bilinear"] = model
                        count = model.size
                    elapsed = perf_counter() - start
                    record(
                        arm,
                        p[arm],
                        choice.inner_rmse[arm],
                        choice.family,
                        count,
                        elapsed,
                    )
                    if blocks:
                        missing = (
                            ~blocks.vector_supported if arm != "additive" else None
                        )
                        if arm == "additive":
                            additive_prediction = values[arm]
                        predict(arm, values[arm], missing)
                except ERRORS as exc:
                    fail(arm, exc)
            if choice.family in values:
                predict(
                    "selected_reference",
                    values[choice.family],
                    ~blocks.vector_supported if choice.family != "additive" else None,
                )
            if include_joint:
                failure_arm = "joint"
                if (
                    not choice.rotations
                    or "state_sector" not in builder.models
                    or (blocks and "state_sector" not in values)
                ):
                    raise ValueError("joint initialization unavailable")
                if penalty is None:
                    raise ValueError("no complete joint trial")
                start = perf_counter()
                joint = _joint_stats(train, builder.residuals).fit(
                    builder.bilinear_stats().fit(penalty), penalty
                )
                arrays.update(
                    joint_u=joint.u,
                    joint_v=joint.v,
                    joint_objectives=np.asarray(joint.objectives),
                    joint_stop_reason=np.asarray(joint.stop_reason),
                    joint_penalty=np.asarray(penalty),
                )
                record(
                    "joint",
                    (penalty,),
                    score,
                    choice.family,
                    joint.u.size + joint.v.size,
                    perf_counter() - start,
                )
                if blocks:
                    z = joint.embed(blocks.state_vectors, blocks.industry_vectors)
                    vectors = keys.with_columns(
                        vector=pl.Series(z.tolist(), dtype=pl.List(pl.Float64))
                    ).filter(blocks.vector_supported)
                    predict(
                        "joint",
                        values["state_sector"] + z.sum(axis=1),
                        ~blocks.vector_supported,
                    )
        except ERRORS as exc:
            fail(failure_arm, exc)
    choice_schema = {
        "arm": pl.String,
        "penalties": pl.List(pl.Float64),
        "inner_rmse": pl.Float64,
        "selected_family": pl.String,
        "parameter_count": pl.Int64,
        "elapsed_seconds": pl.Float64,
        "fit_years": pl.List(pl.Int64),
        "validation_year": pl.Int64,
    }
    trial_schema = {
        "objectives": pl.List(pl.Float64),
        "sweeps": pl.Int64,
        "stop_reason": pl.String,
        "arm": pl.String,
        "penalties": pl.List(pl.Float64),
        "fold": pl.Int64,
        "n": pl.Int64,
        "sse": pl.Float64,
        "reason": pl.String,
        "elapsed_seconds": pl.Float64,
    }
    trial_frame = (
        pl.DataFrame(trials, schema=trial_schema)
        .rename({"fold": "inner_fold"})
        .with_columns(validation_year=pl.lit(year, dtype=pl.Int64))
    )
    failure_schema = {
        "arm": pl.String,
        "reason": pl.String,
        "validation_year": pl.Int64,
        "fit_years": pl.List(pl.Int64),
    }
    return SplitForecast(
        tagged(pl.concat(preds)),
        tagged(pl.DataFrame(choices, schema=choice_schema)),
        tagged(trial_frame),
        tagged(vectors),
        tagged(_support(packet)),
        tagged(pl.DataFrame(failures, schema=failure_schema)),
        arrays,
    )
