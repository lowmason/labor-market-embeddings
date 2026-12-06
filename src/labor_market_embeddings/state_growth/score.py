"""Score frozen forecasts on independently qualified, matched outcome rows."""

from collections import defaultdict
from dataclasses import dataclass
from functools import partial
from math import sqrt

import numpy as np
import polars as pl

from .panel import PAIR, StudyPanel
from .splits import StudySplit

SIMPLE = ("zero", "persistence")
ARMS = (
    *SIMPLE,
    "additive",
    "separate",
    "state_sector",
    "exact_pair",
    "bilinear",
    "selected_reference",
    "joint",
)
IDENTITY = ["scope", "regime", "origin_year", "width"]
PRIMARY_WIDTHS = (16, 32, 64)
STRATA = ["state", "sector_code", "employment_band", "pair_history"]


@dataclass(frozen=True)
class StudyScores:
    coverage: pl.DataFrame
    origin_losses: pl.DataFrame
    summary: pl.DataFrame
    contrasts: pl.DataFrame
    strata: pl.DataFrame
    sensitivities: pl.DataFrame
    overlap: pl.DataFrame
    width_checks: pl.DataFrame
    failures: pl.DataFrame
    decisions: pl.DataFrame


# Explicit schemas also keep entirely unavailable comparisons readable in Parquet.
def _schema(name):
    cols = {
        "coverage": "scope regime origin_year width possible_rows disclosed_jobs private_jobs feature_rows feature_jobs supported_rows supported_jobs scoreable_rows scoreable_jobs complete_rows complete_jobs complete_private_jobs_pct complete",
        "origin_losses": "scope regime origin_year width fold arm population rows jobs mse weighted_mse",
        "summary": "scope regime width arm origins rows jobs rmse weighted_rmse",
        "contrasts": "scope regime origin_year width reference joint_minus_reference_mse reference_rmse joint_rmse absolute_gain gain_pct",
        "strata": "scope regime origin_year width dimension value arm supported_rows supported_jobs scoreable_rows scoreable_jobs complete_rows complete_jobs scoreable_rows_pct scoreable_jobs_pct other_state_pairs_mean other_industry_pairs_mean rows jobs mse weighted_mse",
        "sensitivities": "scope regime width omission origins joint_rmse reference_rmse absolute_gain gain_pct",
        "overlap": "scope regime origin_year width arm rows jobs mse weighted_mse",
        "width_checks": "scope regime origin_year width arm rows jobs mse weighted_mse",
        "failures": "scope regime origin_year width fold arm reason count validation_year fit_years",
        "decisions": "scope regime width origins gain_pct loo_gain_min_pct loo_gain_max_pct enough_origins defined_gain practical_gain stable_sensitivities positive_sensitivities beats_zero beats_persistence beats_state_sector weighted_guard status reasons",
    }[name].split()
    types = {}
    for col in cols:
        if col in {
            "scope",
            "regime",
            "arm",
            "population",
            "reference",
            "dimension",
            "value",
            "omission",
            "reason",
            "status",
            "reasons",
        }:
            types[col] = pl.String
        elif col in {
            "complete",
            "enough_origins",
            "defined_gain",
            "practical_gain",
            "stable_sensitivities",
            "positive_sensitivities",
            "weighted_guard",
        } or col.startswith("beats_"):
            types[col] = pl.Boolean
        elif col.endswith(("mse", "pct", "mean")) or col == "absolute_gain":
            types[col] = pl.Float64
        elif col == "fit_years":
            types[col] = pl.List(pl.Int64)
        else:
            types[col] = pl.Int64
    return types


def _table(records):
    return (
        pl.DataFrame(records, infer_schema_length=None) if records else pl.DataFrame()
    )


def _metrics(rows, arm):
    error = (rows[arm] - rows["growth"]).to_numpy()
    jobs = rows["employment"].to_numpy()
    squared = error * error
    return {
        "rows": len(error),
        "jobs": int(jobs.sum()),
        "mse": float(squared.mean()),
        "weighted_mse": float((squared * jobs).sum() / jobs.sum()),
    }


def _gain(joint, reference):
    return 100 * (1 - joint / reference) if reference else None


def _aggregate(losses):
    result = {}
    for arm, records in losses.items():
        n = len(records)
        result[arm] = {
            "origins": n,
            "rows": sum(r["rows"] for r in records),
            "jobs": sum(r["jobs"] for r in records),
            "rmse": sqrt(sum(r["mse"] for r in records) / n),
            "weighted_rmse": sqrt(sum(r["weighted_mse"] for r in records) / n),
        }
    return result


def _decision(identity, losses, metrics, sensitivities):
    records = losses.get("joint", [])
    years = [r["origin_year"] for r in records]
    joint = metrics.get("joint", {})
    ref = metrics.get("selected_reference", {})
    gain = _gain(joint["rmse"], ref["rmse"]) if joint else None
    omissions = [(str(y), {y}) for y in years]
    if {2019, 2020} <= set(years):
        omissions.append(("targets_2020_2021", {2019, 2020}))
    stable = True
    positive = True
    for label, omitted in omissions:
        keep = [i for i, y in enumerate(years) if y not in omitted]
        if not keep:
            continue
        j, r = [
            sqrt(sum(losses[a][i]["mse"] for i in keep) / len(keep))
            for a in ("joint", "selected_reference")
        ]
        change = r - j
        sensitivities.append(
            dict(
                **identity,
                omission=label,
                origins=len(keep),
                joint_rmse=j,
                reference_rmse=r,
                absolute_gain=change,
                gain_pct=_gain(j, r),
            )
        )
        main = ref["rmse"] - joint["rmse"]
        stable &= not ((main > 0 and change <= 0) or (main < 0 and change > 0))
        positive &= change > 0
    guards = {
        "enough_origins": len(years) >= 5,
        "defined_gain": gain is not None,
        "practical_gain": gain is not None and joint["rmse"] <= 0.98 * ref["rmse"],
        "stable_sensitivities": stable,
        "positive_sensitivities": positive and len(years) > 1,
    }
    for arm in (*SIMPLE, "state_sector"):
        guards["beats_" + arm] = bool(joint) and joint["rmse"] < metrics[arm]["rmse"]
    guards["weighted_guard"] = (
        bool(joint) and joint["weighted_rmse"] <= 1.02 * ref["weighted_rmse"]
    )
    status = "follow_up" if all(guards.values()) else "retain_reference"
    if not (guards["enough_origins"] and guards["defined_gain"] and stable):
        status = "inconclusive"
    loo = [
        r["gain_pct"]
        for r in sensitivities
        if all(r[k] == v for k, v in identity.items())
        and r["omission"].isdigit()
        and r["gain_pct"] is not None
    ]
    return dict(
        **identity,
        origins=len(years),
        gain_pct=gain,
        loo_gain_min_pct=min(loo, default=None),
        loo_gain_max_pct=max(loo, default=None),
        **guards,
        status=status,
        reasons=",".join(k for k, v in guards.items() if not v),
    )


def _check_arm(pred, expected, arm, report):
    pred = pred.filter(pl.col("arm") == arm).select(
        *PAIR, "prediction", "fallback_reason"
    )
    duplicate = pred.select(PAIR).is_duplicated()
    if duplicate.any():
        report(arm, "duplicate", int(duplicate.sum()))
    unexpected = pred.join(expected, on=PAIR, how="anti")
    if unexpected.height:
        report(arm, "unexpected", unexpected.height)
    missing = expected.join(pred, on=PAIR, how="anti")
    if missing.height:
        report(arm, "missing", missing.height)
    pred = pred.filter(~duplicate).join(expected.select(*PAIR, "scoreable"), on=PAIR)
    finite = pl.col("prediction").is_finite().fill_null(False)
    fallback = pl.col("scoreable") & pl.col("fallback_reason").is_not_null()
    for reason, mask in (("nonfinite", ~finite), ("scored_fallback", fallback)):
        n = pred.select(mask.sum()).item()
        if n:
            report(arm, reason, n)
    return pred.filter(finite).select(
        *PAIR, pl.col("prediction").alias(arm), fallback.alias(arm + "_fallback")
    )


def _bands(rows):
    def bins(name, edges, labels):
        result = pl.when(pl.col(name).is_null()).then(pl.lit("unknown"))
        for edge, label in zip(edges, labels):
            result = result.when(pl.col(name) < edge).then(pl.lit(label))
        return result.otherwise(pl.lit(labels[-1]))

    return rows.with_columns(
        employment_band=bins("employment", [100, 1000], ["<100", "100–999", "≥1,000"]),
        pair_history=bins("pair_outcomes", [1, 3, 6], ["0", "1–2", "3–5", "6+"]),
    )


def _strata(identity, rows, arms, complete):
    result = []
    for dim in STRATA:
        for (value,), sub in rows.group_by(dim, maintain_order=True):
            scored = sub.filter("scoreable")
            base = dict(
                **identity,
                dimension=dim,
                value=value,
                supported_rows=sub.height,
                supported_jobs=sub["employment"].sum(),
                scoreable_rows=scored.height,
                scoreable_jobs=scored["employment"].sum(),
                other_state_pairs_mean=sub["other_state_pairs"].mean(),
                other_industry_pairs_mean=sub["other_industry_pairs"].mean(),
            )
            # Reduce all arms together on this stratum's lexically ordered rows.
            errors = (
                scored.select(arms).to_numpy() - scored["growth"].to_numpy()[:, None]
            )
            valid = np.isfinite(errors)
            weights = scored["employment"].to_numpy()[:, None]
            squared = np.where(valid, errors * errors, 0.0)
            counts = valid.sum(axis=0)
            jobs = (valid * weights).sum(axis=0)
            sse = squared.sum(axis=0)
            weighted_sse = (squared * weights).sum(axis=0)
            for i, arm in enumerate(arms):
                result.append(
                    dict(
                        **base,
                        arm=arm,
                        rows=int(counts[i]),
                        jobs=int(jobs[i]),
                        mse=float(sse[i] / counts[i]) if counts[i] else None,
                        weighted_mse=float(weighted_sse[i] / jobs[i])
                        if jobs[i]
                        else None,
                        complete_rows=scored.height if complete else 0,
                        complete_jobs=base["scoreable_jobs"] if complete else 0,
                        scoreable_rows_pct=100 * scored.height / sub.height,
                        scoreable_jobs_pct=100
                        * base["scoreable_jobs"]
                        / base["supported_jobs"],
                    )
                )
    return result


def _year_rows(panel, year):
    features = panel.features.filter(feature_year=year).select(
        *PAIR, "sector_code", "employment"
    )
    targets = panel.targets.filter(feature_year=year).select(*PAIR, "growth")
    return features, targets


def _score_origin(identity, group, pred, sup, failed, panel, output):
    scope, regime, year, _width = [identity[k] for k in IDENTITY]
    arms = SIMPLE if scope == "recent" else ARMS
    features, targets = _year_rows(panel, year)
    folds = {-1} if regime == "known_pair" else set(range(5))
    invalid = bool(failed.height)

    def issue(fold, arm, reason, count):
        nonlocal invalid
        invalid = True
        output["failures"].append(
            dict(**identity, fold=fold, arm=arm, reason=reason, count=count)
        )

    if pred.is_empty() and sup.is_empty() and failed.is_empty():
        issue(-1, "split", "missing_width", 1)
    for fold in sorted(folds - {s.fold for s in group}):
        issue(fold, "split", "missing_fold", 1)
    for fold in sorted({s.fold for s in group} - folds):
        issue(fold, "split", "unexpected_fold", 1)
    chunks = []
    for split in group:
        fold = split.fold

        report = partial(issue, fold)

        if split.reason:
            report("split", split.reason, 1)
        score = split.score_keys.select(PAIR).with_columns(scoreable=pl.lit(True))
        expected = (
            split.prediction_keys.select(PAIR)
            .join(score, on=PAIR, how="left", validate="1:1")
            .with_columns(pl.col("scoreable").fill_null(False))
        )
        if expected["scoreable"].sum() != score.height:
            raise ValueError("Score keys outside prediction manifest")
        p = pred.filter(fold=fold)
        rows = expected
        for arm in arms:
            rows = rows.join(
                _check_arm(p, expected, arm, report),
                on=PAIR,
                how="left",
                validate="1:1",
            )
        rows = rows.join(features, on=PAIR, how="left", validate="1:1").join(
            targets, on=PAIR, how="left", validate="1:1"
        )
        if (
            rows["employment"].null_count()
            or rows.filter(
                pl.col("scoreable") & ~pl.col("growth").is_finite().fill_null(False)
            ).height
        ):
            raise ValueError("Qualified row missing features or independent target")
        rows = rows.join(
            sup.filter(fold=fold).select(
                *PAIR, "pair_outcomes", "other_state_pairs", "other_industry_pairs"
            ),
            on=PAIR,
            how="left",
            validate="1:1",
        )
        missing_support = rows["pair_outcomes"].null_count()
        if missing_support:
            report("support", "missing_support", missing_support)
        chunks.append(rows.with_columns(fold=pl.lit(fold)))
    rows = pl.concat(chunks).sort(PAIR)
    pairs = rows.select(PAIR)
    ambiguous = pairs.filter(pairs.is_duplicated()).unique()
    if ambiguous.height:
        issue(-1, "split", "duplicate_across_folds", ambiguous.height)
    scored = rows.filter("scoreable")
    if scored.is_empty():
        issue(-1, "split", "no_score_keys", 0)
    complete = not invalid
    matched = scored.drop_nulls(arms).filter(
        ~pl.any_horizontal([pl.col(a + "_fallback").fill_null(False) for a in arms])
    )
    for population, collection in (
        [("complete", matched)]
        if complete
        else [("partial_raw", scored), ("partial_matched", matched)]
    ):
        pooled = collection
        if population == "partial_matched" and ambiguous.height:
            pooled = pooled.join(ambiguous, on=PAIR, how="anti", maintain_order="left")
        populations = [(None, pooled)]
        if not complete:
            populations.extend(
                (fold, sub)
                for (fold,), sub in collection.group_by("fold", maintain_order=True)
            )
        for fold, part in populations:
            for arm in arms:
                subset = part.drop_nulls(arm)
                if subset.height:
                    output["origin_losses"].append(
                        dict(
                            **identity,
                            arm=arm,
                            fold=fold,
                            population=population,
                            **_metrics(subset, arm),
                        )
                    )
    total = panel.coverage.filter(
        (pl.col("year") == year) & pl.col("state").is_null()
    ).row(0, named=True)
    complete_jobs = scored["employment"].sum() if complete else 0
    output["coverage"].append(
        dict(
            **identity,
            possible_rows=total["possible_pairs"],
            disclosed_jobs=total["disclosed_jobs"],
            private_jobs=total["private_jobs"],
            feature_rows=features.height,
            feature_jobs=features["employment"].sum(),
            supported_rows=rows.height,
            supported_jobs=rows["employment"].sum(),
            scoreable_rows=scored.height,
            scoreable_jobs=scored["employment"].sum(),
            complete_rows=scored.height if complete else 0,
            complete_jobs=complete_jobs,
            complete_private_jobs_pct=100 * complete_jobs / total["private_jobs"]
            if total["private_jobs"]
            else None,
            complete=complete,
        )
    )
    output["strata"].extend(_strata(identity, _bands(rows), arms, complete))
    if complete:
        return matched.select(*PAIR, "employment", "growth", *arms)


def _common(frames, identities, arms, output):
    if any(key not in frames for key in identities):
        return
    keys = frames[identities[0]].select(PAIR)
    for key in identities[1:]:
        keys = keys.join(frames[key], on=PAIR, how="semi")
    if keys.is_empty():
        return
    for key in identities:
        rows = frames[key].join(keys, on=PAIR, how="semi").sort(PAIR)
        for arm in arms:
            output.append(
                dict(
                    scope="primary",
                    regime=key[0],
                    width=key[1],
                    arm=arm,
                    **_metrics(rows, arm),
                )
            )


def score_study(
    predictions: pl.DataFrame,
    splits: tuple[StudySplit, ...],
    panels: dict[str, StudyPanel],
    support: pl.DataFrame,
    failures: pl.DataFrame,
    *,
    _primary_widths: tuple[int, ...] = PRIMARY_WIDTHS,
) -> StudyScores:
    """Use the split manifest for completeness before pooling any outer outcomes."""
    output = defaultdict(list)
    groups = defaultdict(list)
    for split in splits:
        groups[split.scope, split.origin_year, split.regime].append(split)
    if failures.height:
        output["failures"].extend(failures.to_dicts())
    widths = _primary_widths
    if not widths or min(widths) < 1 or len(set(widths)) != len(widths):
        raise ValueError("Primary widths must be distinct positive integers")
    main_width = widths[0]
    valid_ids = {
        (s.scope, s.regime, s.origin_year, s.fold, w)
        for s in splits
        for w in (widths if s.scope == "primary" else [0])
    }
    idcols = ["scope", "regime", "origin_year", "fold", "width"]
    for packet, arm in [(support, "support"), (failures, "failure")]:
        if packet.height:
            for row in packet.select(idcols).unique().iter_rows():
                if row not in valid_ids:
                    output["failures"].append(
                        dict(
                            zip(idcols, row),
                            arm=arm,
                            reason="unexpected_identity",
                            count=1,
                        )
                    )
    for row in predictions.select(*idcols, "arm").unique().iter_rows():
        if tuple(row[:-1]) not in valid_ids or row[-1] not in (
            SIMPLE if row[0] == "recent" else ARMS
        ):
            output["failures"].append(
                dict(zip([*idcols, "arm"], row), reason="unexpected_identity", count=1)
            )
    all_failures = _table(output["failures"])
    for scope, year in sorted({(s.scope, s.origin_year) for s in splits}):
        p = predictions.filter(scope=scope, origin_year=year)
        sup = support.filter(scope=scope, origin_year=year)
        complete = {}
        for regime in sorted(k[2] for k in groups if k[:2] == (scope, year)):
            for width in widths if scope == "primary" else [0]:
                ident = {
                    "scope": scope,
                    "regime": regime,
                    "origin_year": year,
                    "width": width,
                }
                failed = (
                    all_failures.filter(**ident)
                    if all_failures.height
                    else all_failures
                )
                frame = _score_origin(
                    ident,
                    groups[scope, year, regime],
                    p.filter(regime=regime, width=width),
                    sup.filter(regime=regime, width=width),
                    failed,
                    panels[scope],
                    output,
                )
                if frame is not None:
                    complete[regime, width] = frame
        if scope == "primary":
            overlap = []
            _common(
                complete,
                [("known_pair", main_width), ("heldout_pair", main_width)],
                ARMS,
                overlap,
            )
            output["overlap"].extend(dict(origin_year=year, **r) for r in overlap)
            for regime in ("known_pair", "heldout_pair"):
                if len(widths) > 1:
                    common = []
                    _common(complete, [(regime, w) for w in widths], ARMS, common)
                    output["width_checks"].extend(
                        dict(origin_year=year, **r) for r in common
                    )
    for scope, regime, width in sorted(
        {(r["scope"], r["regime"], r["width"]) for r in output["coverage"]}
    ):
        ident = {"scope": scope, "regime": regime, "width": width}
        losses = defaultdict(list)
        for row in output["origin_losses"]:
            if row["population"] == "complete" and all(
                row[k] == v for k, v in ident.items()
            ):
                losses[row["arm"]].append(row)
        metrics = _aggregate(losses)
        for arm, metric in metrics.items():
            output["summary"].append(dict(**ident, arm=arm, **metric))
            if scope == "primary" and arm != "joint":
                joint = metrics["joint"]["rmse"]
                for r, j in zip(losses[arm], losses["joint"], strict=True):
                    output["contrasts"].append(
                        dict(
                            **ident,
                            reference=arm,
                            origin_year=r["origin_year"],
                            joint_minus_reference_mse=j["mse"] - r["mse"],
                            reference_rmse=metric["rmse"],
                            joint_rmse=joint,
                            absolute_gain=metric["rmse"] - joint,
                            gain_pct=_gain(joint, metric["rmse"]),
                        )
                    )
        if scope == "primary" and width == main_width:
            output["decisions"].append(
                _decision(ident, losses, metrics, output["sensitivities"])
            )
    tables = {}
    for name in StudyScores.__dataclass_fields__:
        table = pl.DataFrame(output[name], schema=_schema(name))
        order = [
            k
            for k in (
                *IDENTITY,
                "fold",
                "arm",
                "population",
                "reference",
                "dimension",
                "value",
                "omission",
                "reason",
            )
            if k in table.columns
        ]
        tables[name] = table.sort(order) if order else table
    return StudyScores(**tables)
