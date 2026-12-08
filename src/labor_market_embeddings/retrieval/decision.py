"""Freeze a common referral workload, development comparator, and advancement rule."""

import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from fractions import Fraction
from itertools import product
from math import isfinite, ulp
from typing import Literal

import numpy as np
import polars as pl

from .admission import metadata_digest
from .references import RankBatch
from .scorecard import PanelScores, _bootstrap_totals, _sampling_design

_PRIMARY_METRIC = "end_to_end_display_hit"
_GUARDRAILS = ("accepted_error", "referrals_per_100")
_WEIGHTINGS = ("pair", "phrase", "record", "population")
_WEIGHT_SOURCE = {"pair": None, "phrase": "phrase_id", "record": "record_weight",
                  "population": "inclusion_probability"}
_GROUP_KEYS = ("case_id", "cluster_id")
_DESIGN_COLUMNS = ("design_method", "design_stratum", "replicate_weights")
_ACTION_SCHEMA = dict.fromkeys(("case_id", "arm", "action", "broader_code"), pl.String)
_DESIGN_METHODS = {"cluster", "stratified_cluster", "bootstrap_replicate_weights"}
_BOOTSTRAP_DRAWS = 10_000
DEFAULT_BOOTSTRAP_SEED = 0
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class OperatingPoint:
    """Owner settings in referrals per 100, percentage points, and error fraction."""

    input_depth: int
    display_depth: int
    referrals_per_100: float
    minimum_gain_pp: float | None
    max_accepted_error: float
    workload_tolerance_per_100: float | None = None


@dataclass(frozen=True)
class ArmCalibration:
    """Display at or above the stored gap threshold. None means refer all."""

    arm: str
    threshold: float | None
    realized_referrals_per_100: float
    calibration_deviation_per_100: float


@dataclass(frozen=True)
class Calibration:
    """Fixed thresholds plus the private split identities required for overlap checks."""

    target: OperatingPoint
    arms: tuple[ArmCalibration, ...]
    weighting: str | None
    split_digest: str
    weight_digest: str
    _case_ids: frozenset[str] = field(repr=False)
    _cluster_ids: frozenset[str] = field(repr=False)


@dataclass(frozen=True)
class ComparisonRule:
    """Immutable comparison rule with an aggregate-only receipt."""

    status: Literal["frozen", "pending"]
    operating_point: OperatingPoint | None
    comparator: str | None
    pending_reasons: tuple[str, ...]
    _receipt_json: str = field(repr=False)

    @property
    def receipt(self) -> dict:
        return json.loads(self._receipt_json)

    @property
    def digest(self) -> str:
        return metadata_digest(self.receipt)


def _key(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _bounded(value: object, upper: float) -> bool:
    return type(value) in (int, float) and 0 <= value <= upper


def _operating_point_issues(target: OperatingPoint | None) -> list[str]:
    if target is None:
        return ["missing_operating_point"]
    issues = []
    if (type(target.display_depth) is not int or type(target.input_depth) is not int
            or not 1 <= target.display_depth <= target.input_depth):
        issues.append("invalid_workload_depths")
    if not _bounded(target.referrals_per_100, 100):
        issues.append("invalid_referral_workload")
    if target.minimum_gain_pp is None:
        issues.append("missing_minimum_gain")
    elif not _bounded(target.minimum_gain_pp, 100):
        issues.append("invalid_minimum_gain")
    if not _bounded(target.max_accepted_error, 1):
        issues.append("invalid_accepted_error_limit")
    tolerance = target.workload_tolerance_per_100
    if tolerance is not None and not _bounded(tolerance, 100):
        issues.append("invalid_workload_tolerance")
    return issues


def _group_rows(frame: pl.DataFrame) -> list[tuple[str, str]]:
    if not set(_GROUP_KEYS) <= set(frame.columns):
        raise ValueError("Expected case_id and cluster_id in the split")
    rows = frame.select(_GROUP_KEYS).sort("case_id").rows()
    if (not rows or any(not _key(case) or not _key(cluster) for case, cluster in rows)
            or len({case for case, _ in rows}) != len(rows)):
        raise ValueError("Expected a nonempty split with unique case keys and known dependence groups")
    return rows


def _rank_margins(ranked: RankBatch) -> tuple[set[str], dict[tuple[str, str], float], tuple[str, ...]]:
    statuses = ranked.query_status.select("case_id", "status").rows()
    cases = {case for case, _ in statuses}
    if len(cases) != len(statuses) or any(
        not _key(case) or status not in ("ranked", "unscorable") for case, status in statuses
    ):
        raise ValueError("Expected one ranking status per case")
    scorable = {case for case, status in statuses if status == "ranked"}
    by_case_arm = defaultdict(dict)
    top = ranked.rankings.filter(pl.col("rank") <= 2).select("case_id", "arm", "rank", "score")
    for case, arm, rank, score in top.iter_rows():
        pair = by_case_arm[case, arm]
        if not _key(arm) or rank in pair or score is None or not isfinite(score):
            raise ValueError("Expected finite, unique top-two scores per case and arm")
        pair[rank] = score
    arms = tuple(sorted({arm for _, arm in by_case_arm}))
    if (scorable and not arms) or set(by_case_arm) != set(product(scorable, arms)):
        raise ValueError("Rankings must cover every scorable case and arm")
    margins = {}
    for key, pair in by_case_arm.items():
        if pair.keys() != {1, 2} or pair[1] < pair[2]:
            raise ValueError("Expected two descending top scores per case and arm")
        margin = pair[1] - pair[2]
        if not isfinite(margin):
            raise ValueError("Expected a finite top-two score gap")
        margins[key] = margin
    return cases, margins, arms


def _calibrate_arm(arm, margins, weights, forced_weight, total_weight, target):
    by_gap = defaultdict(Fraction)
    for case, weight in weights.items():
        if (case, arm) in margins:
            by_gap[margins[case, arm]] += weight
    gaps = sorted(by_gap)
    # Zero displays all scorable cases. None is the all-referral endpoint.
    referred = forced_weight
    options = [(0. if gaps else None, referred)]
    for index, gap in enumerate(gaps):
        referred += by_gap[gap]
        threshold = gaps[index + 1] if index + 1 < len(gaps) else None
        options.append((threshold, referred))
    target_count = Fraction(str(target)) * total_weight / 100
    threshold, referred = min(options, key=lambda option: (abs(option[1] - target_count), -option[1]))
    achieved = float(100 * referred / total_weight)
    return ArmCalibration(arm, threshold, achieved, achieved - target)


def calibrate_actions(ranked: RankBatch, calibration: pl.DataFrame, target: OperatingPoint, *,
                      weighting: str | None = None, arm: str | None = None,
                      expected_arms: tuple[str, ...] | None = None) -> Calibration:
    """Fit the nearest achievable weighted workload on authorized calibration groups.

    Calibration keeps tied score gaps together and prefers more referrals on equal
    distances from the target. Weights must be the caller's frozen analysis weights.
    Explicitly named arms receive all-referral thresholds if no case is scorable.
    """
    if issues := _operating_point_issues(target):
        raise ValueError(f"Invalid operating point: {', '.join(issues)}")
    if weighting is not None and weighting not in _WEIGHTINGS:
        raise ValueError("Unknown calibration weighting")
    groups = _group_rows(calibration)
    cases, margins, arms = _rank_margins(ranked)
    if {case for case, _ in groups} != cases or "weight" not in calibration:
        raise ValueError("Calibration rows and weights must cover exactly the ranked batch")
    if arm is not None:
        if not _key(arm) or (arms and arms != (arm,)):
            raise ValueError("Explicit calibration arm must match a single ranked arm")
        arms = (arm,)
    if expected_arms is not None:
        if (arm is not None or not expected_arms or any(not _key(name) for name in expected_arms)
                or len(set(expected_arms)) != len(expected_arms)
                or (arms and set(arms) != set(expected_arms))):
            raise ValueError("Expected calibration arms must match the ranked arms")
        arms = tuple(sorted(expected_arms))
    if not arms:
        raise ValueError("Calibration needs scorable cases to identify the reference arms")
    weights = {}
    for case, weight in calibration.select("case_id", "weight").iter_rows():
        if type(weight) not in (int, float, Decimal) or not isfinite(weight) or weight <= 0:
            raise ValueError("Calibration weights must be positive and finite")
        weights[case] = Fraction(str(weight))
    if weighting == "pair" and len(set(weights.values())) > 1:
        raise ValueError("Pair calibration weights must be uniform across cases")
    total_weight = sum(weights.values())
    forced_weight = sum(weight for case, weight in weights.items() if (case, arms[0]) not in margins)
    thresholds = tuple(_calibrate_arm(arm, margins, weights, forced_weight, total_weight,
                                     target.referrals_per_100) for arm in arms)
    return Calibration(
        target, thresholds, weighting, metadata_digest({"groups": groups}),
        metadata_digest({"weights": [(case, str(weights[case])) for case in sorted(weights)]}),
        frozenset(cases), frozenset(cluster for _, cluster in groups),
    )


def apply_calibration(ranked: RankBatch, calibrated: Calibration) -> pl.DataFrame:
    """Replay fixed thresholds. The comparison freeze verifies group disjointness."""
    cases, margins, arms = _rank_margins(ranked)
    fitted_arms = tuple(settings.arm for settings in calibrated.arms)
    if cases & calibrated._case_ids:
        raise ValueError("Estimation cases overlap the calibration split")
    if arms and arms != fitted_arms:
        raise ValueError("Estimation and calibration arms must match")
    rows = []
    for case, settings in product(sorted(cases), calibrated.arms):
        margin = margins.get((case, settings.arm))
        display = margin is not None and settings.threshold is not None and margin >= settings.threshold
        rows.append((case, settings.arm, "display" if display else "refer", None))
    return pl.DataFrame(rows, orient="row", schema=_ACTION_SCHEMA)


def _workload_met(rate: float, target: OperatingPoint) -> bool:
    tolerance = target.workload_tolerance_per_100 or 0.
    roundoff = 4 * ulp(max(1., rate, target.referrals_per_100))
    return abs(rate - target.referrals_per_100) <= tolerance + roundoff


def _split_evidence(scores, estimate_groups, calibration, target, weighting, bootstrap_seed):
    private = scores.case_metrics
    required = {"track", "case_id", "arm", "input_depth", "display_depth", _PRIMARY_METRIC}
    if not required <= set(private.columns):
        return {}, ["missing_adjudicated_panel"]
    private = private.filter(pl.col("track") == "adjudicated")
    if not private.height:
        return {}, ["missing_adjudicated_panel"]
    try:
        groups = _group_rows(estimate_groups)
    except ValueError:
        return {}, ["estimation_dependence_unverifiable"]
    cases = {case for case, _ in groups}
    panel_keys = private.select("case_id", "arm")
    arms = set(panel_keys["arm"])
    if (panel_keys.height != len(cases) * len(arms)
            or set(panel_keys.iter_rows()) != set(product(cases, arms))):
        return {}, ["estimation_case_coverage"]

    design_columns = [column for column in _DESIGN_COLUMNS if column in estimate_groups]
    design_rows = estimate_groups.select(*_GROUP_KEYS, *design_columns).sort("case_id")
    contributing = set(private.filter(pl.col(_PRIMARY_METRIC).is_not_null())["case_id"])
    evidence = {
        "estimation_split_digest": metadata_digest({"groups": groups}),
        "primary_contributing_clusters": len({cluster for case, cluster in groups if case in contributing}),
    }
    try:
        evidence["estimation_design_digest"] = metadata_digest({
            "columns": design_rows.columns, "rows": design_rows.rows(),
        })
    except (TypeError, ValueError):
        return evidence, ["estimation_dependence_unverifiable"]

    issues = []
    if target and private.select("input_depth", "display_depth").unique().rows() != [
        (target.input_depth, target.display_depth),
    ]:
        issues.append("estimation_depth_mismatch")
    if calibration:
        if arms != {settings.arm for settings in calibration.arms}:
            issues.append("calibration_estimation_arm_mismatch")
        if cases & calibration._case_ids or {cluster for _, cluster in groups} & calibration._cluster_ids:
            issues.append("calibration_estimation_overlap")
    weight_source = _WEIGHT_SOURCE.get(weighting)
    weight_columns = ["case_id"] if weight_source is None else ["case_id", weight_source]
    if set(weight_columns) <= set(private.columns):
        weight_rows = private.select(weight_columns).unique().sort("case_id")
        if weight_rows.height == len(cases) and not any(weight_rows.null_count().row(0)):
            try:
                evidence["estimation_weight_digest"] = metadata_digest({
                    "scheme": weighting, "columns": weight_columns, "rows": weight_rows.rows(),
                })
            except (TypeError, ValueError):
                issues.append("invalid_estimation_weights")
    if "estimation_weight_digest" not in evidence:
        issues.append("unsupported_primary_weighting")

    methods = set(estimate_groups["design_method"]) if "design_method" in estimate_groups else set()
    replicates = _BOOTSTRAP_DRAWS
    if methods == {"bootstrap_replicate_weights"}:
        # An admitted producer replicate design supplies the actual ordered draws.
        if estimate_groups.schema.get("replicate_weights", pl.Null).base_type() not in (pl.List, pl.Array):
            evidence["estimation_design_method"] = "bootstrap_replicate_weights"
            return evidence, [*issues, "invalid_replicate_weights"]
        supplied = estimate_groups["replicate_weights"].drop_nulls()
        replicates = len(supplied[0]) if len(supplied) else 0
        if replicates < 2:
            evidence["estimation_design_method"] = "bootstrap_replicate_weights"
            return evidence, [*issues, "invalid_replicate_weights"]
    probabilities = None
    if weighting == "population" and "estimation_weight_digest" in evidence:
        probabilities = weight_rows[weight_source].to_numpy()
    design = _sampling_design(estimate_groups, cases, probabilities, replicates)
    evidence["estimation_design_method"] = design.method if design.method in _DESIGN_METHODS else "unsupported"
    if design.reason:
        issues.append(design.reason)
    elif design.method == "bootstrap_replicate_weights" and weighting != "population":
        issues.append("unsupported_replicate_design")
    elif weighting == "population" and not design.explicit:
        issues.append("population_sampling_design_unspecified")
    if design.method in _DESIGN_METHODS and not design.reason:
        evidence["estimation_design_replicates"] = replicates
    if design.replicate_weights is not None:
        contributors = np.array([case in contributing for case in design.cases], dtype=bool)
        replicate_support = np.any(design.replicate_weights, axis=0, where=contributors[:, None])
        evidence["primary_zero_weight_replicates"] = int((~replicate_support).sum())
    elif design.method in {"cluster", "stratified_cluster"} and not design.reason:
        # Every admitted analysis weight is positive. One indicator per case suffices
        # to check whether the scorecard's primary denominator vanishes in each draw.
        empty_draws = 0
        if contributing != cases:
            support = np.array([case in contributing for case in design.cases], dtype=float)
            draws = _bootstrap_totals(design, support[:, None], np.arange(len(support)), replicates, bootstrap_seed)
            empty_draws = int(np.count_nonzero(draws[:, 0] == 0))
        evidence["primary_zero_weight_replicates"] = empty_draws
    return evidence, issues


def _eligible_arms(aggregates, weighting, target, calibrated):
    columns = {"track", "arm", "group", "weighting", "metric", "estimate", "denominator"}
    if not columns <= set(aggregates.columns):
        return {}, []
    rows = aggregates.filter(
        (pl.col("track") == "adjudicated") & (pl.col("group") == "all")
        & (pl.col("weighting") == weighting) & pl.col("metric").is_in((_PRIMARY_METRIC, *_GUARDRAILS))
    )
    arm_rows = dict(rows.partition_by("arm", as_dict=True))
    if not arm_rows:
        return {}, []
    eligible, evaluations = [], {}
    for settings in calibrated.arms:
        cells = defaultdict(list)
        arm_data = arm_rows.get((settings.arm,))
        if arm_data is not None:
            for metric, value, denominator in arm_data.select("metric", "estimate", "denominator").iter_rows():
                if denominator is not None and isfinite(denominator) and denominator > 0:
                    cells[metric].append(value)
        estimates = {
            metric: cells[metric][0] if len(cells[metric]) == 1 and _bounded(cells[metric][0], upper) else None
            for metric, upper in ((_PRIMARY_METRIC, 1), ("accepted_error", 1), ("referrals_per_100", 100))
        }
        error, rate = (estimates[metric] for metric in _GUARDRAILS)
        reasons = [f"undefined_{metric}" for metric, value in estimates.items() if value is None]
        if error is not None and error > target.max_accepted_error:
            reasons.append("accepted_error_guardrail")
        if rate is not None and not _workload_met(rate, target):
            reasons.append("workload_guardrail")
        evaluations[settings.arm] = {
            **estimates,
            "threshold": settings.threshold,
            "calibration_referrals_per_100": settings.realized_referrals_per_100,
            "calibration_deviation_per_100": settings.calibration_deviation_per_100,
            "estimation_deviation_per_100": None if rate is None else rate - target.referrals_per_100,
            "ineligible_reasons": reasons,
        }
        if not reasons:
            eligible.append(settings.arm)
    return evaluations, eligible


def _receipt_digest(value: str | None) -> str | None:
    return value if isinstance(value, str) and _SHA256.fullmatch(value) else None


def reference_replay_digest(scores: PanelScores, arm: str) -> str:
    """Pin the selected arm's adjudicated primary outcomes and actions case by case."""
    columns = ["case_id", _PRIMARY_METRIC, *_GUARDRAILS]
    frame = scores.case_metrics.filter(
        (pl.col("track") == "adjudicated") & (pl.col("arm") == arm)
    ).select(columns).sort("case_id")
    return metadata_digest({"columns": columns, "rows": frame.rows()})


def freeze_comparison(scores: PanelScores, *, operating_point: OperatingPoint | None,
                      supported_precision: bool, reference_digest: str, calibration: Calibration | None,
                      estimate_groups: pl.DataFrame, primary_weighting: str,
                      precision_basis_digest: str | None = None,
                      candidate_selection_digest: str | None = None,
                      bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED,
                      pin_reference_replay: bool = False) -> ComparisonRule:
    """Freeze the selected comparator and guardrails, or record the exact gaps.

    The reference pin binds the caller's scorer receipt, which includes its candidate
    digest. Freezing requires the caller's prospective precision decision and the
    digest of its supporting assessment. Split identities remain private.
    """
    if type(bootstrap_seed) is not int or bootstrap_seed < 0:
        raise ValueError("Bootstrap seed must be a nonnegative integer")
    settings_issues = _operating_point_issues(operating_point)
    reasons = list(settings_issues)
    if supported_precision is not True:
        reasons.append("unsupported_precision")
    if _receipt_digest(reference_digest) is None:
        reasons.append("missing_reference_receipt" if not reference_digest else "invalid_reference_receipt")
    if _receipt_digest(precision_basis_digest) is None:
        reasons.append("missing_precision_basis_receipt" if precision_basis_digest is None
                       else "invalid_precision_basis_receipt")
    if candidate_selection_digest is not None and _receipt_digest(candidate_selection_digest) is None:
        reasons.append("invalid_candidate_selection_receipt")
    if calibration is None:
        reasons.append("missing_calibration")
    elif calibration.target != operating_point:
        reasons.append("calibration_operating_point_mismatch")
    elif calibration.weighting is None:
        reasons.append("missing_calibration_weighting")
    elif calibration.weighting != primary_weighting:
        reasons.append("calibration_weighting_mismatch")

    split, split_issues = _split_evidence(
        scores, estimate_groups, calibration, operating_point, primary_weighting, bootstrap_seed,
    )
    reasons.extend(split_issues)
    arm_scores, eligible = {}, []
    if primary_weighting not in _WEIGHTINGS:
        if "unsupported_primary_weighting" not in reasons:
            reasons.append("unsupported_primary_weighting")
    elif calibration and not settings_issues and not split_issues and calibration.target == operating_point:
        arm_scores, eligible = _eligible_arms(scores.aggregates, primary_weighting, operating_point, calibration)
        if not arm_scores:
            reasons.append("unsupported_primary_weighting")
        elif not eligible:
            reasons.append("no_eligible_comparator")

    primary_clusters = split.get("primary_contributing_clusters")
    if primary_clusters is not None and primary_clusters < 2:
        reasons.append("insufficient_primary_clusters")
    if split.get("primary_zero_weight_replicates", 0):
        reasons.append("undefined_primary_replicate_denominator")
    comparator = None if reasons else min(eligible, key=lambda arm: (-arm_scores[arm][_PRIMARY_METRIC], arm))
    status = "pending" if reasons else "frozen"
    receipt = {
        "status": status, "comparator": comparator, "pending_reasons": reasons,
        "operating_point": (
            asdict(operating_point) if operating_point and set(settings_issues) <= {"missing_minimum_gain"} else None
        ),
        "reference_digest": _receipt_digest(reference_digest),
        "precision": {"supported": supported_precision is True,
                      "basis_digest": _receipt_digest(precision_basis_digest)},
        "track": "adjudicated", "group": "all", "primary_metric": _PRIMARY_METRIC,
        "primary_weighting": primary_weighting if primary_weighting in _WEIGHTINGS else None,
        "estimation_weight_source": _WEIGHT_SOURCE.get(primary_weighting),
        "gain_units": "percentage_points",
        "guardrail_units": {"accepted_error": "fraction", "referrals_per_100": "per_100"},
        "interval": {"confidence": .95, "seed": bootstrap_seed, "method": "paired_percentile_by_dependence_group_and_sampling_design",
                     "sampling_design": split.get("estimation_design_method"),
                     "bootstrap_draws": split.get("estimation_design_replicates")},
        "comparator_selection": "highest_eligible_end_to_end_display_hit_then_ascending_arm_id",
        "candidate_selection_digest": _receipt_digest(candidate_selection_digest),
        "calibration": None if calibration is None else {
            "split_digest": calibration.split_digest,
            "weight_digest": calibration.weight_digest,
            "weighting": calibration.weighting,
            "action_rule": "display_at_or_above_threshold_else_refer",
            "threshold_selection": "nearest_weighted_workload_then_higher_referral_rate",
            "arms": {arm.arm: asdict(arm) for arm in calibration.arms},
        },
        **split, "arms": arm_scores,
    }
    if pin_reference_replay and comparator:
        receipt["reference_replay_digest"] = reference_replay_digest(scores, comparator)
    return ComparisonRule(status, operating_point, comparator, tuple(reasons),
                          json.dumps(receipt, sort_keys=True, allow_nan=False))


def classify_comparison(rule: ComparisonRule, *, gain_interval_pp: tuple[float, float] | None,
                        accepted_error: float | None, realized_referrals_per_100: float | None) -> str:
    """Classify one Stage 5 paired interval and guardrail result under the frozen rule."""
    target = rule.operating_point
    if (rule.status != "frozen" or target is None or target.minimum_gain_pp is None
            or gain_interval_pp is None or not _bounded(accepted_error, 1)
            or not _bounded(realized_referrals_per_100, 100)):
        return "pending"
    lower, upper = gain_interval_pp
    if not -100 <= lower <= upper <= 100:
        return "pending"
    if (accepted_error > target.max_accepted_error or not _workload_met(realized_referrals_per_100, target)
            or upper < target.minimum_gain_pp):
        return "retain_reference"
    if lower > target.minimum_gain_pp:
        return "advance"
    return "inconclusive"
