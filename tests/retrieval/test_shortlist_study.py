from dataclasses import replace
from datetime import datetime, timezone

import polars as pl
import pytest

from labor_market_embeddings.retrieval import shortlist_study as study
from labor_market_embeddings.retrieval.admission import metadata_digest
from labor_market_embeddings.retrieval.decision import ArmCalibration, Calibration, freeze_comparison
from labor_market_embeddings.retrieval.scorecard import PanelScores
from labor_market_embeddings.retrieval.shortlist_study import validate_study_groups


def test_final_group_overlap_rejected_with_distinct_cases():
    groups = pl.DataFrame({
        "case_id": ["a", "b", "c"], "cluster_id": ["1", "2", "2"],
        "split": ["calibration", "estimation", "final"],
    })
    with pytest.raises(ValueError, match="overlap"):
        validate_study_groups(groups)



PIN = "a" * 64
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def panel(groups, rates):
    rows = [{"case_id": case, "track": "adjudicated", "input_depth": 20, "display_depth": 5,
             "inclusion_probability": .5, "arm": arm, "end_to_end_display_hit": 1., "accepted_error": 0., "referrals_per_100": 0.}
            for case in groups["case_id"] for arm in rates]
    cells = [{"group": "all", "weighting": "population", "arm": arm, "track": "adjudicated",
              "metric": metric, "denominator": 10., "estimate": val}
             for arm, values in rates.items() for metric, val in zip(
                 ("end_to_end_display_hit", "accepted_error", "referrals_per_100"), values, strict=True)]
    return PanelScores(pl.DataFrame(rows), pl.DataFrame(cells))


@pytest.fixture
def inputs():
    groups = pl.DataFrame([{"split": s, "case_id": s + str(i), "cluster_id": s + str(i),
                            "design_method": "cluster", "inclusion_probability": .5} for s in ("calibration", "estimation", "final")
                           for i in range(3)])
    cal = groups.filter(pl.col("split") == "calibration")
    est = groups.filter(pl.col("split") == "estimation")
    precision = dict.fromkeys(("review_digest", "calculation_digest", "weight_assumptions_digest",
                               "cluster_assumptions_digest", "authority_scope_digest", "output_scope_digest",
                               "workload_assessment_digest"), PIN)
    precision.update(reviewed_at=NOW.isoformat(), group_pins_digest=metadata_digest(validate_study_groups(groups)), kind="fixture", review="approved", method="paired_design_simulation",
                     design_method="cluster", workload_attainable=True, target_probability=.8,
                     minimum_gain_pp=3., true_gain_pp=6.,
                     baseline=dict(favorable=.16, unfavorable=.10, effective_clusters=3, clear_probability=.85),
                     reduced_support=dict(favorable=.26, unfavorable=.20, effective_clusters=2,
                                          clear_probability=.65))
    def calibration(names):
        return Calibration(study._TARGET, tuple(ArmCalibration(name, .5, 30., 0.) for name in names),
                           "population", study._split_pin(cal)["split_digest"], study._split_pin(cal)["calibration_weight_digest"],
                           frozenset(cal["case_id"]), frozenset(cal["cluster_id"]))
    refs = ("bm25", "fusion", "frozen_dense", "char_trigram")
    rule = freeze_comparison(panel(est, dict.fromkeys(refs, (.6, .1, 30.))),
                             operating_point=study._TARGET, supported_precision=True, reference_digest=PIN,
                             calibration=calibration(refs), estimate_groups=est, primary_weighting="population",
                             precision_basis_digest=metadata_digest(precision), pin_reference_replay=True)
    names = ["original", "A", "B", "late"]
    arms = {name: dict(kind="fixture", scorer_digest=PIN, config_digest=PIN, model_receipt_digest=PIN,
                       authority_scope_digest=PIN, authority_verified_at=NOW.isoformat(),
                       model_verified_at=NOW.isoformat()) for name in names}
    arms["original"].update(reference_digest=PIN, stage4_arm="bm25")
    arms["late"]["model_verified_at"] = NOW.replace(year=2027).isoformat()
    return dict(rule=rule, development=panel(est, {name: (v, .1, 30.) for name, v in
                                                   zip(names, (.6, .7, .7, .9), strict=True)}),
                calibrations={name: calibration([name]) for name in names}, groups=groups, arms=arms,
                precision=precision, selection_cutoff=NOW, primary_weighting="population")


def test_late_arm_cannot_change_challenger(inputs):
    result = study.freeze_shortlist_study(**inputs)
    assert result["challenger"] == "A"
    assert result["reference"] == "bm25"


@pytest.mark.parametrize("field,value", [("estimation_design_method", None), ("primary_zero_weight_replicates", 1)])
def test_unsupported_precision_is_pending(inputs, field, value):
    import json
    from dataclasses import replace
    rule = inputs["rule"]
    receipt = rule.receipt
    receipt[field] = value
    if field == "estimation_design_method":
        receipt["interval"]["sampling_design"] = None
    inputs["rule"] = replace(rule, _receipt_json=json.dumps(receipt))
    result = study.freeze_shortlist_study(**inputs)
    assert result["status"] == "pending"
    assert result["pending_reasons"] == ["unsupported_precision"]


def final_result(inputs, monkeypatch, lower, upper, error, workload):
    frozen = study.freeze_shortlist_study(**inputs)
    groups = inputs["groups"].filter(pl.col("split") == "final")
    scores = panel(groups, {"original": (.5, .11, 31.), "A": (.6, error, workload)})
    row = dict(group="all", weighting="population", metric="end_to_end_display_hit", reason=None,
               paired_count=3, arm_count=3, comparator_count=3, arm_denominator=6., comparator_denominator=6.,
               lower=lower / 100, upper=upper / 100, estimate=(lower + upper) / 200,
               favorable_count=1, unfavorable_count=0, favorable_weight=2., unfavorable_weight=0., cluster_count=3)
    monkeypatch.setattr(study, "paired_intervals", lambda *args, **kwargs: pl.DataFrame([row]))
    return study.decide_shortlist(frozen, scores, groups=groups, seed=0)


@pytest.mark.parametrize("lo,hi,error,rate,decision", [
    (3.01, 7., .10, 30., "advance"), (3., 7., .10, 30., "inconclusive"),
    (0., 2.99, .10, 30., "retain_reference"), (4., 7., .10, 30.01, "retain_reference"),
    (4., 7., .1001, 30., "retain_reference"),
])
def test_exact_target_and_margin_boundaries(inputs, monkeypatch, lo, hi, error, rate, decision):
    result = final_result(inputs, monkeypatch, lo, hi, error, rate)
    assert result["decision"] == decision
    assert (result["lower_pp"], result["upper_pp"]) == pytest.approx((lo, hi))


def test_reference_deviation_reported(inputs, monkeypatch):
    result = final_result(inputs, monkeypatch, 4., 7., .1, 30.)
    assert result["decision"] == "advance"
    assert result["guardrails"]["original"]["referrals_per_100"] == 31.
    assert result["guardrails"]["A"]["referrals_per_100"] == 30.


def test_reference_case_replay_mismatch(inputs):
    scores = inputs["development"]
    altered = scores.case_metrics.with_columns(
        pl.when((pl.col("arm") == "original") & (pl.col("case_id") == "estimation0"))
        .then(0.).otherwise(pl.col("end_to_end_display_hit")).alias("end_to_end_display_hit"))
    inputs["development"] = PanelScores(altered, scores.aggregates)
    assert study.freeze_shortlist_study(**inputs)["status"] == "pending"


def test_final_weights_must_match_prespecified_allocation(inputs):
    frozen = study.freeze_shortlist_study(**inputs)
    groups = inputs["groups"].filter(pl.col("split") == "final")
    scores = panel(groups, {"original": (.5, .1, 30.), "A": (.6, .1, 30.)})
    scores = PanelScores(scores.case_metrics.with_columns(pl.lit(.25).alias("inclusion_probability")),
                         scores.aggregates)
    result = study.decide_shortlist(frozen, scores, groups=groups, seed=0)
    assert "final_weight_mismatch" in result["pending_reasons"]


def test_actual_paired_interval_uses_frozen_population_design(inputs):
    from labor_market_embeddings.retrieval.scorecard import _metrics
    groups = inputs["groups"].filter(pl.col("split") == "final")
    scores = panel(groups, {"original": (.5, .1, 30.), "A": (.6, .1, 30.)})
    metrics = scores.case_metrics.with_columns(
        pl.col("case_id").alias("phrase_id"),
        *[pl.lit(0.).alias(name) for name in _metrics("adjudicated", bounded=True) if name not in scores.case_metrics],
        ((pl.col("arm") == "A") & (pl.col("case_id") == "final0")).cast(pl.Float64).alias("end_to_end_display_hit"),
    )
    frozen = study.freeze_shortlist_study(**inputs)
    result = study.decide_shortlist(frozen, PanelScores(metrics, scores.aggregates), groups=groups, seed=0)
    assert result["decision"] == "inconclusive"
    assert result["gain_pp"] == pytest.approx(100 / 3)
    assert (result["favorable_count"], result["unfavorable_count"]) == (1, 0)
    assert (result["favorable_weight"], result["unfavorable_weight"]) == (2., 0.)


def test_arm_with_scores_missing_from_private_panel_is_ineligible(inputs):
    scores = inputs["development"]
    inputs["development"] = PanelScores(scores.case_metrics.filter(pl.col("arm") != "A"), scores.aggregates)
    assert study.freeze_shortlist_study(**inputs)["challenger"] == "B"


def test_calibration_population_weights_match_allocation(inputs):
    from dataclasses import replace
    import json
    inputs["calibrations"] = {key: replace(value, weight_digest=PIN)
                              for key, value in inputs["calibrations"].items()}
    receipt = inputs["rule"].receipt
    receipt["calibration"]["weight_digest"] = PIN
    inputs["rule"] = replace(inputs["rule"], _receipt_json=json.dumps(receipt))
    assert study.freeze_shortlist_study(**inputs)["status"] == "pending"


def test_unknown_arm_receipt_fields_do_not_enter_freeze(inputs):
    inputs["arms"]["A"]["private_case_text"] = "sensitive input"
    frozen = study.freeze_shortlist_study(**inputs)
    assert "private_case_text" not in str(frozen)


def test_unsupported_true_gain_scenario_or_workload_is_pending(inputs):
    inputs["precision"]["baseline"]["favorable"] = .4
    assert not study._precision_supported(inputs["precision"], inputs["rule"].receipt)
    inputs["precision"]["baseline"]["favorable"] = .16
    inputs["precision"]["workload_attainable"] = False
    assert not study._precision_supported(inputs["precision"], inputs["rule"].receipt)


def test_final_design_must_be_supported_before_freeze(inputs):
    import json
    from dataclasses import replace
    inputs["groups"] = inputs["groups"].with_columns(
        pl.when(pl.col("split") == "final").then(pl.lit("unsupported")).otherwise(pl.col("design_method"))
        .alias("design_method"))
    inputs["precision"]["group_pins_digest"] = metadata_digest(validate_study_groups(inputs["groups"]))
    receipt = inputs["rule"].receipt
    receipt["precision"]["basis_digest"] = metadata_digest(inputs["precision"])
    inputs["rule"] = replace(inputs["rule"], _receipt_json=json.dumps(receipt))
    assert study.freeze_shortlist_study(**inputs)["pending_reasons"] == ["unsupported_final_design"]


@pytest.mark.parametrize("arm,expected", [("late", "A"), ("B", None)])
def test_incomplete_case_scope_depends_on_cutoff(inputs, arm, expected):
    scores = inputs["development"]
    missing = (pl.col("arm") == arm) & (pl.col("case_id") == "estimation1")
    inputs["development"] = PanelScores(scores.case_metrics.filter(~missing), scores.aggregates)
    result = study.freeze_shortlist_study(**inputs)
    assert result["challenger"] == expected
    if expected is None:
        assert "estimation_case_coverage" in result["pending_reasons"]


def test_higher_coverage_beats_lexicographic_order(inputs):
    scores = inputs["development"]
    increase = (pl.col("arm") == "B") & (pl.col("metric") == "end_to_end_display_hit")
    aggregates = scores.aggregates.with_columns(
        pl.when(increase).then(.8).otherwise(pl.col("estimate")).alias("estimate"))
    inputs["development"] = PanelScores(scores.case_metrics, aggregates)
    assert study.freeze_shortlist_study(**inputs)["challenger"] == "B"


@pytest.mark.parametrize("field", ["authority_verified_at", "model_verified_at"])
def test_invalid_arm_verification_is_isolated(inputs, field):
    inputs["arms"]["A"][field] = "invalid"
    result = study.freeze_shortlist_study(**inputs)
    assert result["challenger"] == "B"
    assert "A" not in result["evaluations"]


def test_invalid_precision_review_is_pending(inputs):
    import json
    from dataclasses import replace
    inputs["precision"]["reviewed_at"] = "invalid"
    receipt = inputs["rule"].receipt
    receipt["precision"]["basis_digest"] = metadata_digest(inputs["precision"])
    inputs["rule"] = replace(inputs["rule"], _receipt_json=json.dumps(receipt))
    assert study.freeze_shortlist_study(**inputs)["pending_reasons"] == ["unsupported_precision"]


def test_invalid_selection_cutoff_is_rejected(inputs):
    inputs["selection_cutoff"] = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="timezone-aware"):
        study.freeze_shortlist_study(**inputs)


@pytest.mark.parametrize("missing", ["track", "arm", "rows", "schema"])
def test_missing_development_cases_are_pending(inputs, missing):
    scores = inputs["development"]
    if missing == "schema":
        cases = pl.DataFrame()
    elif missing == "rows":
        cases = scores.case_metrics.clear()
    else:
        cases = scores.case_metrics.drop(missing)
    inputs["development"] = PanelScores(cases, scores.aggregates)
    result = study.freeze_shortlist_study(**inputs)
    assert result["status"] == "pending"
    assert result["pending_reasons"] == ["missing_adjudicated_panel"]


@pytest.mark.parametrize("missing", ["arm", "rows", "schema"])
def test_missing_development_aggregates_are_pending(inputs, missing):
    scores = inputs["development"]
    if missing == "schema":
        aggregates = pl.DataFrame()
    elif missing == "rows":
        aggregates = scores.aggregates.clear()
    else:
        aggregates = scores.aggregates.drop("arm")
    inputs["development"] = PanelScores(scores.case_metrics, aggregates)
    result = study.freeze_shortlist_study(**inputs)
    assert result["status"] == "pending"
    assert result["pending_reasons"] == ["missing_development_aggregates"]


@pytest.mark.parametrize("challenger_available", [True, False])
def test_frozen_dense_control_is_measured_but_cannot_challenge(inputs, challenger_available):
    control = "frozen_dense_control"
    inputs["arms"][control] = inputs["arms"].pop("late")
    inputs["arms"][control]["model_verified_at"] = NOW.isoformat()
    fit = inputs["calibrations"].pop("late")
    inputs["calibrations"][control] = replace(fit, arms=(replace(fit.arms[0], arm=control),))
    scores = inputs["development"]
    rename = pl.col("arm").replace({"late": control})
    inputs["development"] = PanelScores(scores.case_metrics.with_columns(rename), scores.aggregates.with_columns(rename))
    if not challenger_available:
        for name in ("A", "B"):
            inputs["arms"][name]["model_verified_at"] = NOW.replace(year=2027).isoformat()
    result = study.freeze_shortlist_study(**inputs)
    if challenger_available:
        assert result["challenger"] == "A"
        assert result["evaluations"][control]["ineligible_reasons"] == []
    else:
        assert result["pending_reasons"] == ["no_eligible_challenger"]


def test_adapted_arm_with_late_control_cannot_challenge(inputs):
    adapted = "adapted_synthetic"
    control = "frozen_dense_control"
    rename = {"A": adapted, "late": control}
    for old, new in rename.items():
        inputs["arms"][new] = inputs["arms"].pop(old)
        fit = inputs["calibrations"].pop(old)
        inputs["calibrations"][new] = replace(fit, arms=(replace(fit.arms[0], arm=new),))
    scores = inputs["development"]
    names = pl.col("arm").replace(rename)
    better = (pl.col("arm") == "A") & (pl.col("metric") == "end_to_end_display_hit")
    aggregates = scores.aggregates.with_columns(
        pl.when(better).then(.8).otherwise(pl.col("estimate")).alias("estimate"), names,
    )
    inputs["development"] = PanelScores(scores.case_metrics.with_columns(names), aggregates)
    result = study.freeze_shortlist_study(**inputs)
    assert result["challenger"] == "B"
    assert result["evaluations"][adapted]["ineligible_reasons"] == ["missing_matched_frozen_control"]
