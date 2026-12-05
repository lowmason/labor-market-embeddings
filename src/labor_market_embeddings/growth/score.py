"""Paired forecast evaluation on observable outcomes, with equal weight per origin."""

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import fmean

import polars as pl

from .forecast import EXPECTED, FAILURES, ForecastResult
from .panel import Panel, StudyPanels

REFERENCES = ("zero", "persistence", "hierarchy", "hierarchy_leaf", "selected")
ARMS = (*REFERENCES, "frozen", "adapted")
CONTRASTS = (("adapted", "selected"), ("adapted", "frozen"), ("frozen", "selected"))
PAIRED = {
    "population": pl.String,
    **EXPECTED,
    "target_year": pl.Int64,
    "sector_code": pl.String,
    "employment_t": pl.Int64,
    "growth": pl.Float64,
    **dict.fromkeys(ARMS, pl.Float64),
}
LOSS = {
    "population": pl.String,
    "regime": pl.String,
    "origin_year": pl.Int64,
    "scope": pl.String,
    "fold": pl.Int64,
    "arm": pl.String,
    "weighting": pl.String,
    "eligible_count": pl.Int64,
    "scored_count": pl.Int64,
    "mse": pl.Float64,
}
METRICS = {
    "population": pl.String,
    "regime": pl.String,
    "arm": pl.String,
    "reference": pl.String,
    "weighting": pl.String,
    "origins": pl.Int64,
    "rmse": pl.Float64,
    "mse_difference": pl.Float64,
    "relative_improvement": pl.Float64,
    "status": pl.String,
    "reason": pl.String,
}


@dataclass(frozen=True)
class StudyScores:
    paired: pl.DataFrame
    origin_losses: pl.DataFrame
    summary: pl.DataFrame
    sensitivity: pl.DataFrame
    strata: pl.DataFrame
    decision: dict
    failures: pl.DataFrame


def _unique(frame, keys):
    if frame.select(keys).is_duplicated().any():
        raise ValueError(f"duplicate scoring identity for {keys}")


def _panel_index(panel: Panel):
    keys = ["feature_year", "code"]
    for frame in (panel.features, panel.targets):
        _unique(frame, keys)
    indexed = panel.features.join(panel.targets, on=keys, how="left")
    return {(r["feature_year"], r["code"]): r for r in indexed.iter_rows(named=True)}


def _validated_origins(result, population, indexed, failures, losses):
    expected, predictions = result.expected_keys, result.predictions
    _unique(expected, ["regime", "origin_year", "code"])
    _unique(predictions, [*EXPECTED, "arm"])
    required = defaultdict(set)
    values = defaultdict(lambda: defaultdict(dict))
    for regime, year, fold, code in expected.select(*EXPECTED).iter_rows():
        required[regime, year, fold].add(code)
    for regime, year, fold, code, arm, value in predictions.select(
        *EXPECTED, "arm", "prediction"
    ).iter_rows():
        values[regime, year, fold][arm][code] = value
    failures.extend(
        dict(population=population, **r) for r in result.failures.iter_rows(named=True)
    )
    groups = defaultdict(dict)
    for key in sorted(required.keys() | values.keys()):
        regime, year, fold = key
        ident = {
            "population": population,
            "regime": regime,
            "origin_year": year,
            "fold": fold,
        }
        codes, arms = required[key], values[key]
        valid = []
        for arm in ARMS:
            predictions_by_code = arms.get(arm, {})
            if (
                codes
                and codes == predictions_by_code.keys()
                and all(
                    v is not None and isfinite(v) for v in predictions_by_code.values()
                )
            ):
                valid.append(arm)
            else:
                failures.append(dict(**ident, arm=arm, reason="missing_arm_rows"))
        for arm in arms.keys() - set(ARMS):
            failures.append(dict(**ident, arm=arm, reason="unexpected_arm"))
        complete = len(valid) == len(ARMS) and len(arms) == len(ARMS)
        rows = []
        for code in sorted(codes):
            data = indexed[year, code]
            if data["growth"] is not None and isfinite(data["growth"]):
                rows.append(
                    dict(
                        **ident,
                        code=code,
                        **{
                            k: data[k]
                            for k in (
                                "growth",
                                "target_year",
                                "employment_t",
                                "sector_code",
                            )
                        },
                        **{arm: arms[arm][code] for arm in valid},
                    )
                )
        groups[regime, year][fold] = complete, rows, len(codes)
        if not complete:
            losses.extend(
                _loss_rows(
                    ident,
                    "standalone",
                    rows,
                    len(codes),
                    [arm for arm in REFERENCES if arm in valid],
                )
            )
    for (regime, year), folds in groups.items():
        ident = {
            "population": population,
            "regime": regime,
            "origin_year": year,
            "fold": -1,
        }
        complete = all(item[0] for item in folds.values())
        if regime == "transfer" and (set(folds) != set(range(5)) or not complete):
            failures.append(
                dict(**ident, arm="all", reason="incomplete_transfer_origin")
            )
            for fold, (ok, rows, count) in folds.items():
                if ok:
                    losses.extend(
                        _loss_rows(
                            {**ident, "fold": fold}, "partial_fold", rows, count, ARMS
                        )
                    )
            continue
        if complete:
            yield (
                ident,
                [r for _, rows, _ in folds.values() for r in rows],
                set.union(*(required[regime, year, fold] for fold in folds)),
            )


def _loss_rows(ident, scope, rows, count, arms):
    for arm in arms:
        errors = [(r[arm] - r["growth"]) ** 2 for r in rows]
        jobs = [r["employment_t"] for r in rows]
        for weighting, mse in (
            ("equal", fmean(errors) if errors else None),
            ("employment", fmean(errors, weights=jobs) if errors else None),
        ):
            yield dict(
                **ident,
                scope=scope,
                arm=arm,
                weighting=weighting,
                eligible_count=count,
                scored_count=len(rows),
                mse=mse,
            )


def _strata(ident, rows, codes, indexed):
    scored = {row["code"]: row for row in rows}
    groups = defaultdict(list)
    year = ident["origin_year"]
    ordered = sorted(
        codes, key=lambda code: (indexed[year, code]["employment_t"], code)
    )
    for rank, code in enumerate(ordered):
        groups["employment_tercile", str(1 + 3 * rank // len(ordered))].append(code)
        groups["sector", indexed[year, code]["sector_code"]].append(code)
    for (dimension, level), members in groups.items():
        visible = [scored[code] for code in members if code in scored]
        for loss in _loss_rows(ident, "stratum", visible, len(members), ARMS):
            if loss["weighting"] == "equal":
                yield dict(**loss, dimension=dimension, level=level)


def _metric(identity, years, arm, reference):
    sample = [values for values in years.values() if values[arm] is not None]
    mse = fmean(v[arm] for v in sample) if sample else None
    rmse = sqrt(mse) if sample else None
    difference = improvement = None
    reason = None if sample else "empty_score_population"
    if sample and reference:
        baseline = fmean(v[reference] for v in sample)
        difference = mse - baseline
        if baseline:
            improvement = 1 - rmse / sqrt(baseline)
        else:
            reason = "zero_reference_rmse"
    return dict(
        **identity,
        arm=arm,
        reference=reference,
        origins=len(sample),
        rmse=rmse,
        mse_difference=difference,
        relative_improvement=improvement,
        status="undefined" if reason else "defined",
        reason=reason,
    )


def _aggregate(losses):
    series = defaultdict(lambda: defaultdict(dict))
    for r in losses:
        if r["scope"] == "paired":
            series[r["population"], r["regime"], r["weighting"]][r["origin_year"]][
                r["arm"]
            ] = r["mse"]
    summary, sensitivity, origin_contrasts = [], [], []
    for (population, regime, weighting), years in series.items():
        ident = {"population": population, "regime": regime, "weighting": weighting}
        summary.extend(_metric(ident, years, arm, None) for arm in ARMS)
        scored = {
            year: values
            for year, values in years.items()
            if values["selected"] is not None
        }
        omissions = [("leave_one_origin", (year,)) for year in sorted(scored)]
        if {2019, 2020} <= scored.keys():
            omissions.append(("pandemic_outcomes", (2019, 2020)))
        for arm, ref in CONTRASTS:
            aggregate = _metric(ident, years, arm, ref)
            for year in years:
                metric = _metric(ident, {year: years[year]}, arm, ref)
                origin_contrasts.append(
                    dict(
                        **metric,
                        origin_year=year,
                        scope="contrast",
                        fold=-1,
                        mse=years[year][arm],
                    )
                )
            loo = []
            for kind, excluded in omissions:
                keep = {y: v for y, v in scored.items() if y not in excluded}
                metric = _metric(ident, keep, arm, ref)
                if (
                    kind == "leave_one_origin"
                    and metric["relative_improvement"] is not None
                ):
                    loo.append(metric["relative_improvement"])
                sensitivity.append(
                    dict(**metric, omission=kind, omitted_origins=list(excluded))
                )
            summary.append(
                dict(
                    **aggregate,
                    loo_min=min(loo, default=None),
                    loo_max=max(loo, default=None),
                )
            )
    return summary, sensitivity, origin_contrasts


def _decision(summary, sensitivity):
    def primary(row):
        return row["population"] == "primary" and row["regime"] == "known"

    metrics = {
        (r["arm"], r["reference"], r["weighting"]): r for r in summary if primary(r)
    }

    def metric(arm, ref=None, weight="equal", field="rmse"):
        return metrics.get((arm, ref, weight), {}).get(field)

    def gains(ref):
        return [
            r["relative_improvement"]
            for r in sensitivity
            if primary(r)
            and (r["arm"], r["reference"], r["weighting"]) == ("adapted", ref, "equal")
        ]

    gain = metric("adapted", "selected", field="relative_improvement")
    weighted = metric("adapted", "selected", "employment", "relative_improvement")
    origins = metric("adapted", field="origins") or 0
    enough = origins >= 5
    checks = gains("selected")
    stable = (
        bool(checks)
        and gain is not None
        and all(
            v is not None and (v > 0) == (gain > 0) and (v < 0) == (gain < 0)
            for v in checks
        )
    )
    benchmarks = metric("adapted") is not None and all(
        metric("adapted") < metric(b) for b in ("zero", "persistence")
    )
    threshold = gain is not None and gain >= 0.02 - 1e-12
    guard = weighted is not None and weighted >= -0.02 - 1e-12
    status = "inconclusive"
    if enough and stable and weighted is not None:
        status = (
            "follow_up" if threshold and guard and benchmarks else "retain_reference"
        )
    increment = metric("adapted", "frozen", field="relative_improvement")
    adaptation = (
        enough
        and increment is not None
        and increment > 0
        and all(v is not None and v > 0 for v in gains("frozen"))
    )
    return {
        "primary_status": status,
        "scored_origins": origins,
        "relative_improvement": gain,
        "weighted_relative_improvement": weighted,
        "sensitivity_stable": stable,
        "meets_threshold": threshold,
        "meets_weighted_guard": guard,
        "beats_simple_benchmarks": benchmarks,
        "adapted_vs_frozen_improvement": increment,
        "adaptation_gain_supported": adaptation,
    }


def score_study(
    primary: ForecastResult,
    recent: ForecastResult,
    panels: StudyPanels,
    stable_codes: frozenset[str],
) -> StudyScores:
    paired, losses, failures, strata = [], [], [], []
    for population, result, panel in (
        ("primary", primary, panels.primary),
        ("recent", recent, panels.recent),
    ):
        indexed = _panel_index(panel)
        for ident, rows, codes in _validated_origins(
            result, population, indexed, failures, losses
        ):
            populations = [(population, rows, codes)]
            if population == "recent":
                populations.append(
                    (
                        "recent_stable",
                        [r for r in rows if r["code"] in stable_codes],
                        codes & stable_codes,
                    )
                )
            for name, members, eligible in populations:
                group = {**ident, "population": name}
                paired.extend({**row, "population": name} for row in members)
                losses.extend(_loss_rows(group, "paired", members, len(eligible), ARMS))
                strata.extend(_strata(group, members, eligible, indexed))
    summary, sensitivity, contrasts = _aggregate(losses)
    return StudyScores(
        pl.DataFrame(paired, schema=PAIRED),
        pl.DataFrame(losses + contrasts, schema={**METRICS, **LOSS}),
        pl.DataFrame(
            summary, schema={**METRICS, "loo_min": pl.Float64, "loo_max": pl.Float64}
        ),
        pl.DataFrame(
            sensitivity,
            schema={
                **METRICS,
                "omission": pl.String,
                "omitted_origins": pl.List(pl.Int64),
            },
        ),
        pl.DataFrame(
            strata, schema={**LOSS, "dimension": pl.String, "level": pl.String}
        ),
        _decision(summary, sensitivity),
        pl.DataFrame(failures, schema={"population": pl.String, **FAILURES}),
    )
