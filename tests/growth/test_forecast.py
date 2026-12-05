from dataclasses import replace

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.growth import forecast as f
from labor_market_embeddings.growth.panel import Panel
from labor_market_embeddings.growth.splits import assign_group_folds, enumerate_splits
from labor_market_embeddings.growth.text import TextVectors


class Provider:
    def __init__(self, codes):
        values = np.random.default_rng(197).normal(size=(len(codes), 20))
        self.table = pl.DataFrame({"code": codes, "vector": values.tolist()})
        self.adapted = self.table

    def vectors(self, excluded_groups):
        return TextVectors(
            self.table,
            self.adapted,
            {"status": "failed", "error": "fixture"} if self.adapted is None else {},
        )


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.setattr(f, "GRID", (1.0, 0.1))
    codes = [f"111{group}{leaf:02}" for group in range(5) for leaf in range(7)]
    keys = [(code, year) for code in codes for year in range(2018, 2025)]
    features = pl.DataFrame(
        keys, schema=["code", "feature_year"], orient="row"
    ).with_columns(
        *(
            pl.col("code").str.slice(0, n).alias(name)
            for n, name in zip(range(2, 6), f.ANCESTORS)
        ),
        pl.date("feature_year", 6, 1).alias("origin_date"),
        *(pl.lit(2.0).alias(name) for name in f.ECONOMIC),
    )
    targets = features.select(
        "code",
        "feature_year",
        pl.date(pl.col("feature_year") + 1, 6, 1).alias("target_available_date"),
        pl.lit(3.0).alias("growth"),
    )
    panel = Panel(features, targets)
    splits = enumerate_splits(panel, assign_group_folds(features))
    return (
        panel,
        {s.heldout_fold: s for s in splits if s.origin_year == 2024},
        Provider(codes),
    )


def test_block_ridge_uses_mean_loss_scaling():
    x = np.array([[-1.0], [1.0]])
    model = f.fit_block_ridge((x,), np.array([-2.0, 2.0]), (1.0,))
    np.testing.assert_allclose(model.predict((x,)), [-1.0, 1.0])


@pytest.mark.parametrize("fold", [None, 0])
def test_forbidden_labels_and_excluded_history_leave_forecasts_unchanged(pilot, fold):
    panel, splits, text = pilot
    split = splits[fold]
    panel = replace(
        panel,
        features=panel.features.with_columns(
            (pl.col("code").cast(pl.Int64) % 101).alias("log_wages")
        ),
        targets=panel.targets.with_columns(
            (pl.col("code").cast(pl.Int64) % 101 + pl.col("feature_year") % 3).alias(
                "growth"
            )
        ),
    )
    initial = f.predict_primary(panel, (split,), text)
    held = pl.col("code").str.slice(0, 4).is_in(list(split.excluded_groups))
    past = pl.col("feature_year") < 2024
    changed = Panel(
        panel.features.with_columns(
            pl.when(held & past)
            .then(-100.0)
            .otherwise(pl.col("log_wages"))
            .alias("log_wages")
        ),
        panel.targets.with_columns(
            pl.when(held | ~past)
            .then(999.0)
            .otherwise(pl.col("growth"))
            .alias("growth")
        ),
    )
    altered = f.predict_primary(changed, (split,), text)
    assert initial.predictions.equals(altered.predictions)
    assert initial.selections == altered.selections
    assert initial.predictions.height == initial.expected_keys.height * 7
    assert (
        initial.predictions.filter(pl.col("arm") == "selected")["prediction"].n_unique()
        > 1
    )


def test_reference_family_and_penalty_ties(pilot):
    panel, splits, text = pilot
    initial = f.predict_primary(panel, (splits[None],), text)
    (selection,) = initial.selections
    assert selection.family == "hierarchy"
    assert all(all(p == 1.0 for p in grid) for grid in selection.penalties.values())
    assert initial.predictions.height == initial.expected_keys.height * 7


@pytest.mark.parametrize("failed", [True, False])
def test_failed_text_keeps_other_arms(pilot, failed):
    panel, splits, text = pilot
    text.adapted = (
        None
        if failed
        else text.table.with_columns(
            pl.col("vector").list.slice(0, 15).list.concat(pl.lit([0.0] * 5))
        )
    )
    result = f.predict_primary(panel, (splits[None],), text)
    assert set(result.predictions["arm"]) == {
        "zero",
        "persistence",
        "hierarchy",
        "hierarchy_leaf",
        "selected",
        "frozen",
    }
    assert result.failures.height and result.expected_keys.height == 35


def test_recent_reuses_2024_selection(pilot):
    panel, splits, text = pilot
    selection = f.predict_primary(panel, (splits[None],), text).final_known
    result = f.predict_recent(panel, selection, text)
    assert result.selections == (selection,)
    assert result.predictions.height == 35 * 7
    changed = replace(
        panel,
        targets=panel.targets.with_columns(
            pl.when(pl.col("feature_year") != 2023)
            .then(-500.0)
            .otherwise(pl.col("growth"))
            .alias("growth")
        ),
    )
    assert result.predictions.equals(
        f.predict_recent(changed, selection, text).predictions
    )


def test_unknown_leaf_and_constant_column(pilot):
    panel, _, _ = pilot
    train = panel.features.filter(pl.col("code") == "111000")
    other = panel.features.filter(pl.col("code") == "111001")
    base, leaf = f.reference_blocks(train, other)
    assert leaf[1].nnz == 0
    assert np.all(base[1].toarray()[:, :4] == 0)
    assert np.all(base[1].toarray()[:, 4:].sum(axis=1) == 4)


def test_pca_uses_unique_training_codes(pilot):
    _, _, text = pilot
    codes = text.table["code"].to_list()
    train = codes[:-1] + [codes[0]] * 5
    pca = f.fit_code_pca(text.table, train)
    expected = np.array(text.table["vector"].to_list()[:-1]).mean(axis=0)
    np.testing.assert_allclose(pca.mean_, expected)
    changed = text.table.with_columns(
        pl.when(pl.col("code") == codes[-1])
        .then(pl.lit([700.0] * 20))
        .otherwise(pl.col("vector"))
        .alias("vector")
    )
    np.testing.assert_allclose(f.fit_code_pca(changed, train).mean_, expected)


def test_recent_missing_arm_choice_reports_coverage_only(pilot):
    panel, splits, text = pilot
    text.adapted = None
    selection = f.predict_primary(panel, (splits[None],), text).final_known
    result = f.predict_recent(panel, selection, text)
    assert result.predictions.is_empty()
    assert result.expected_keys.height == 35
    assert result.failures.height == 1


def test_nonfinite_inner_feature_tries_previous_candidate(pilot):
    panel, splits, text = pilot
    split = splits[None]
    invalid = (pl.col("feature_year") == 2023) & (pl.col("code") == "111000")
    split = replace(split, train_keys=split.train_keys.filter(~invalid))
    panel = replace(
        panel,
        features=panel.features.with_columns(
            pl.when(invalid)
            .then(float("nan"))
            .otherwise(pl.col("log_wages"))
            .alias("log_wages")
        ),
    )
    result = f.predict_primary(panel, (split,), text)
    assert result.final_known.inner_year == 2022


def test_checkpoint_failure_is_shared_across_years(pilot):
    panel, splits, text = pilot
    attempts = []

    class FailedAdaptation:
        def vectors(self, excluded_groups):
            attempts.append(excluded_groups)
            return TextVectors(
                text.table, None, {"status": "failed", "error": "fixture"}
            )

    f.predict_primary(panel, (splits[None],), FailedAdaptation())
    assert attempts == [frozenset()]


def test_recent_inherits_selection_after_failed_primary_outer_forecast(pilot):
    panel, splits, text = pilot
    broken_primary = replace(
        panel,
        features=panel.features.with_columns(
            pl.when(pl.col("feature_year") == 2024)
            .then(float("nan"))
            .otherwise(pl.col("log_wages"))
            .alias("log_wages")
        ),
    )
    primary = f.predict_primary(broken_primary, (splits[None],), text)
    assert primary.predictions.is_empty()
    assert "nonfinite numerical features" in primary.failures["reason"].to_list()
    assert primary.expected_keys.height == 35
    recent = f.predict_recent(panel, primary.final_known, text)
    assert recent.predictions.height == 35 * 7
