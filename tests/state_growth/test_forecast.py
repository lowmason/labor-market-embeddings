from dataclasses import replace

import numpy as np
import polars as pl

from labor_market_embeddings.state_growth import forecast
from labor_market_embeddings.state_growth.features import ECONOMIC_COLUMNS

from .test_splits import enumerate_splits, panel


def packet(changed=False):
    p = panel()
    rows = p.features.with_columns(
        employment=pl.col("code").cast(int) + 3,
        sector_code=pl.when(pl.col("code").cast(int) % 2 == 0)
        .then(pl.lit("11"))
        .otherwise(pl.lit("21")),
        division_code=pl.lit("1"),
        ancestor3=pl.lit("111"),
        group_code=pl.lit("1111"),
        ancestor5=pl.lit("11111"),
        **{c: pl.col("feature_year") * 0.01 for c in ECONOMIC_COLUMNS},
    )
    labels = p.targets.with_columns(
        growth=pl.col("code").cast(float) * pl.col("state").cast(float) * 0.01
    )
    if changed:
        excluded = (pl.col("state").cast(int) - 1 + pl.col("code").cast(int)) % 5 == 0
        rows = rows.with_columns(
            pl.when(excluded & (pl.col("feature_year") < 2018))
            .then(999999)
            .otherwise(pl.col("employment"))
            .alias("employment")
        )
        labels = labels.filter(
            ~((pl.col("feature_year") == 2018) & (pl.col("state") == "01"))
        ).with_columns(
            pl.when(excluded).then(999).otherwise(pl.col("growth")).alias("growth")
        )
    split = enumerate_splits(replace(p, features=rows, targets=labels), "primary")[1]
    keys = ["state", "code", "feature_year"]

    def train(k):
        return (
            k.join(rows, on=keys)
            .join(labels.select(*keys, "growth"), on=keys)
            .sort(keys)
        )

    predict = split.prediction_keys.join(rows, on=keys).sort(keys)
    return forecast.OuterPacket(
        split.scope,
        split.regime,
        2018,
        split.fold,
        train(split.fit_keys),
        predict,
        tuple(
            forecast.InnerPacket(
                i.fold, i.validation_year, train(i.fit_keys), train(i.validation_keys)
            )
            for i in split.inner
        ),
        None,
    )


def frozen():
    return pl.DataFrame(
        {
            "code": list(map(str, range(10))),
            "vector": [[float(i)] + [0.0] * 383 for i in range(10)],
        }
    )


def test_excluded_history_and_outer_labels_leave_model_invariant():
    first, second = [
        forecast.forecast_split(packet(flag), frozen(), 1, include_joint=True)
        for flag in (False, True)
    ]
    assert first.failures.is_empty()
    assert first.predictions.equals(second.predictions)
    assert first.choices["penalties"].equals(second.choices["penalties"])
    for key, array in first.model_arrays.items():
        np.testing.assert_array_equal(array, second.model_arrays[key])


def test_joint_scores_new_supported_pair():
    p = packet()
    p = replace(
        p,
        predict=pl.concat(
            [p.predict, p.predict.head(1).with_columns(code=pl.lit("missing"))]
        ),
    )
    result = forecast.forecast_split(p, frozen(), 1, include_joint=True)
    joint = result.predictions.filter(pl.col("arm") == "joint")
    assert np.isfinite(joint["prediction"].to_numpy()).all()
    assert np.isfinite(np.array(result.pair_vectors["vector"].to_list())).all()
    assert joint["fallback_reason"][-1]
    assert (
        joint["prediction"][-1]
        == result.predictions.filter(pl.col("arm") == "additive")["prediction"][-1]
    )


def test_failed_inner_retains_year():
    p = packet()
    result = forecast.forecast_split(
        replace(
            p,
            inner=tuple(
                replace(
                    i, validation=i.validation.with_columns(growth=pl.lit(float("nan")))
                )
                for i in p.inner
            ),
        ),
        frozen(),
        1,
        include_joint=True,
    )
    assert result.failures["validation_year"].unique().to_list() == [2017]


def test_failed_joint_keeps_fitted_predictions(monkeypatch):
    def fail(*args):
        raise ValueError("forced joint failure")

    monkeypatch.setattr(forecast.JointStats, "fit", fail)
    result = forecast.forecast_split(packet(), frozen(), 1, include_joint=True)
    assert set(result.predictions["arm"]) == {
        "zero",
        "persistence",
        "selected_reference",
        *forecast.ref.ARMS,
    }
    assert result.failures.select("arm", "validation_year").rows() == [("joint", 2017)]
    trials = result.trials.filter(pl.col("arm") == "joint")
    assert trials.height == 20
    assert trials.select(
        pl.all_horizontal(pl.col("objectives", "sweeps", "stop_reason").is_null()).all()
    ).item()


def test_partial_selection_keeps_additive():
    p = packet()
    inner = tuple(
        replace(
            i,
            validation=i.validation.with_columns(
                code=pl.lit("unknown") + pl.col("code")
            ),
        )
        for i in p.inner
    )
    result = forecast.forecast_split(
        replace(p, inner=inner), frozen(), 1, include_joint=True
    )
    assert set(result.predictions["arm"]) == {"zero", "persistence", "additive"}
    assert result.choices.filter(pl.col("arm") == "additive")[
        "fit_years"
    ].to_list() == [[2013, 2014, 2015, 2016, 2017]]


def test_frozen_reference_predictions_match_reference_api():
    p = packet()
    rotations = []
    for inner in p.inner:
        fitted = forecast.fit_features(inner.fit, frozen(), 1)
        rotations.append(
            forecast.ref.ValidationRotation(
                inner.fold,
                forecast._rows(inner.fit, fitted),
                forecast._rows(inner.validation, fitted),
            )
        )
    choice = forecast.ref.select_references(rotations)
    fitted = forecast.fit_features(p.fit, frozen(), 1)
    models = forecast.ref.fit_references(forecast._rows(p.fit, fitted), choice)
    expected = models.predict(p.predict, fitted.transform(p.predict))
    result = forecast.forecast_split(p, frozen(), 1, include_joint=False)
    assert result.failures.is_empty()
    for arm, values in expected.items():
        np.testing.assert_allclose(
            result.predictions.filter(pl.col("arm") == arm)["prediction"],
            values,
            rtol=1e-10,
            atol=1e-10,
        )


def test_failed_exact_pair_selection_preserves_joint(monkeypatch):
    trial = forecast.ref._trial

    def failed_exact(state, arm, penalties, selected):
        if arm == "exact_pair":
            raise ValueError("forced exact-pair failure")
        return trial(state, arm, penalties, selected)

    monkeypatch.setattr(forecast.ref, "_trial", failed_exact)
    result = forecast.forecast_split(packet(), frozen(), 1, include_joint=True)
    assert set(result.failures["arm"]) == {"exact_pair"}
    assert {"joint", "bilinear", "state_sector"} <= set(result.predictions["arm"])
    assert "selected_reference" not in result.predictions["arm"]


def test_unavailable_width_preserves_additive():
    p = packet()
    result = forecast.forecast_split(p, frozen(), 2, include_joint=True)
    baseline = forecast.forecast_split(p, frozen(), 1, include_joint=False)
    assert result.predictions.filter(pl.col("arm") == "additive")["prediction"].equals(
        baseline.predictions.filter(pl.col("arm") == "additive")["prediction"]
    )
    assert result.trials.filter(pl.col("arm") == "additive").height == 100
    assert "vector" in result.failures["arm"]


def fail_outer(monkeypatch, arm):
    fit = forecast.ref.ReferenceBuilder.fit

    def selective(builder, current):
        if current == arm:
            raise ValueError("outer arm unavailable")
        return fit(builder, current)

    monkeypatch.setattr(forecast.ref.ReferenceBuilder, "fit", selective)


def test_outer_additive_failure_keeps_supported_forecasts(monkeypatch):
    fail_outer(monkeypatch, "additive")
    p = packet()
    p = replace(
        p,
        predict=pl.concat(
            [p.predict, p.predict.head(1).with_columns(code=pl.lit("absent"))]
        ),
    )
    result = forecast.forecast_split(p, frozen(), 1, include_joint=True)
    joint = result.predictions.filter(pl.col("arm") == "joint")
    assert joint.height == p.predict.height - 1
    assert "absent" not in joint["code"]
    assert result.failures.filter(pl.col("arm") == "joint").height


def test_outer_parent_failure_preserves_joint_trials(monkeypatch):
    fail_outer(monkeypatch, "state_sector")
    result = forecast.forecast_split(packet(), frozen(), 1, include_joint=True)
    trials = result.trials.filter(pl.col("arm") == "joint")
    assert trials.height == 20
    assert trials["sse"].null_count() == 0
    assert {"zero", "persistence", "additive", "separate"} <= set(
        result.predictions["arm"]
    )


def test_joint_trials_record_actual_solver_diagnostics(monkeypatch):
    fitted = []
    fit = forecast.JointStats.fit

    def capture(*args):
        model = fit(*args)
        fitted.append(model)
        return model

    monkeypatch.setattr(forecast.JointStats, "fit", capture)
    result = forecast.forecast_split(packet(), frozen(), 1, include_joint=True)
    joint = result.trials.filter(pl.col("arm") == "joint")
    assert joint.height == len(fitted) - 1 == 20
    for row, model in zip(joint.to_dicts(), fitted[:-1], strict=True):
        np.testing.assert_array_equal(row["objectives"], model.objectives)
        assert np.isfinite(row["objectives"]).all()
        assert (
            np.diff(row["objectives"])
            <= 1e-12 * np.maximum(1, np.abs(model.objectives[:-1]))
        ).all()
        assert row["sweeps"] == len(model.objectives) - 1
        assert row["stop_reason"] == model.stop_reason
