"""Internal reference scorecards on a common, producer-admitted case universe."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product
from math import isfinite
from typing import Literal

import numpy as np
import polars as pl

from .candidates import CandidateManifest
from .references import RankBatch

_ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")
_ACTIONS = ("display", "broader", "clarify", "refer")
_JUDGMENTS = ("leaf", "ancestor", "insufficient")
# Only authorized categorical summaries belong here. Private grouping IDs never do.
_STRATA = {
    **dict.fromkeys(("exact_copy", "near_copy", "rare_leaf", "unseen_development_leaf"), {"true", "false"}),
    "copy_stratum": {"exact_copy", "near_copy", "other"},
    "employer_exposure": {"seen", "unseen"},
    "template_exposure": {"seen", "unseen"},
    "time_exposure": {"seen", "unseen", "before", "during", "after"},
}
_WEIGHT_SOURCES = {"record": "record_weight", "population": "inclusion_probability"}
_COMMON = ("mrr", "input_hit", "display_hit", "lca_level", "missing_rank")
_WORKLOAD = ("end_to_end_display_hit", "accepted_error", "referrals_per_100", "acceptance_rate",
             "broader_agreement", *(f"action_{name}" for name in _ACTIONS),
             *(f"judgment_{name}" for name in _JUDGMENTS))
_FILED = ("hit_at_1", "hit_at_5", "hit_at_10")
_MISS_STAGES = ("input", "rank", "action", "hit")


@dataclass(frozen=True)
class PanelScores:
    """Private case-by-arm contributions and aggregate rows awaiting disclosure checks."""

    case_metrics: pl.DataFrame
    aggregates: pl.DataFrame


def _unique_rows(frame, columns):
    index = {}
    for row in frame.iter_rows(named=True):
        key = tuple(row[column] for column in columns)
        if any(not isinstance(item, str) or not item.strip() for item in key) or key in index:
            raise ValueError(f"Expected unique nonblank string keys for {columns}")
        index[key] = row
    return index


def _hierarchy(manifest):
    levels = dict(manifest.nodes.select("code", "level").iter_rows())
    parents = dict(manifest.nodes.select("code", "parent_code").iter_rows())
    paths = {}
    for code in levels:
        path = set()
        node = code
        while node is not None:
            if node in path or node not in parents:
                raise ValueError("Invalid official hierarchy")
            path.add(node)
            node = parents[node]
        paths[code] = path
    return levels, paths


def _labels_and_weights(cases, track, levels):
    strata = [name for name in _STRATA if name in cases]
    weight_fields = [name for name in ("record_weight", "inclusion_probability") if name in cases]
    selected = cases.select("case_id", "judgment", "leaves", "ancestor", "phrase_id", *weight_fields, *strata)
    indexed = _unique_rows(selected, ["case_id"])
    valid_judgments = {"filed"} if track == "filed" else set(_JUDGMENTS)
    for row in indexed.values():
        judgment, leaves, ancestor = row["judgment"], row["leaves"], row["ancestor"]
        if judgment not in valid_judgments or not isinstance(leaves, list):
            raise ValueError("Invalid judgment for this track")
        if judgment in {"leaf", "filed"}:
            if not leaves or any(levels.get(leaf) != 6 for leaf in leaves) or ancestor is not None:
                raise ValueError("Expected eligible candidate leaf labels")
        elif leaves or (judgment == "ancestor" and levels.get(ancestor) not in {2, 3, 4, 5}
                        or judgment == "insufficient" and ancestor is not None):
            raise ValueError("Invalid ancestor or insufficient outcome")
        phrase = row["phrase_id"]
        if phrase is not None and (not isinstance(phrase, str) or not phrase.strip()):
            raise ValueError("Invalid phrase key")
        for name in strata:
            label = str(row[name]).strip().casefold()
            row[name] = label if label in _STRATA[name] else "unknown"
        for field in weight_fields:
            weight = row[field]
            if weight is None:
                continue
            if (type(weight) not in (int, float) or not isfinite(weight) or weight <= 0
                    or field == "inclusion_probability" and (weight > 1 or not isfinite(1 / weight))):
                raise ValueError(f"Invalid {field}")
    if not indexed:
        raise ValueError("An eligible case panel is required")
    return {key: row for (key,), row in indexed.items()}


def _rank_summary(batch, cases, leaves):
    statuses = _unique_rows(batch.query_status.select("case_id", "status"), ["case_id"])
    if set(statuses) != {(key,) for key in cases} or any(
        row["status"] not in {"ranked", "unscorable"} for row in statuses.values()
    ):
        raise ValueError("Query status must cover the common case universe")
    scorable = [key for (key,), row in statuses.items() if row["status"] == "ranked"]
    ranks = batch.rankings.select("case_id", "arm", "code", "rank")
    if not ranks.schema["rank"].is_integer() or ranks.filter(
        pl.any_horizontal(pl.all().is_null()) | ~pl.col("code").is_in(leaves)
    ).height:
        raise ValueError("Unsupported ranking key or rank")
    summary = ranks.group_by("case_id", "arm").agg(
        pl.len().alias("length"), pl.col("code").n_unique().alias("codes"),
        pl.col("rank").n_unique().alias("positions"), pl.col("rank").min().alias("first"),
        pl.col("rank").max().alias("last"),
    )
    if (set(summary.select("case_id", "arm").iter_rows()) != set(product(scorable, _ARMS))
            or summary.filter((pl.col("first") != 1) | pl.any_horizontal(
                pl.col("length", "codes", "positions", "last") != len(leaves)
            )).height):
        raise ValueError("Expected a complete candidate permutation for every scorable case and arm")
    return _rank_hits(ranks, cases)


def _rank_hits(ranks, cases):
    targets = pl.DataFrame([(case_id, code) for case_id, row in cases.items() for code in row["leaves"]],
                           orient="row", schema={"case_id": pl.String, "code": pl.String})
    best = ranks.join(targets, on=["case_id", "code"], how="semi").group_by("case_id", "arm").agg(
        pl.col("rank").min(),
    )
    top = ranks.filter(pl.col("rank") == 1).select("case_id", "arm", "code")
    return ({(case, arm): code for case, arm, code in top.iter_rows()},
            {(case, arm): rank for case, arm, rank in best.iter_rows()})


def _contributions(row, choice, top, best, paths, levels, track, input_depth, display_depth):
    judgment, action = row["judgment"], choice["action"]
    broader = choice["broader_code"]
    if action not in _ACTIONS or (action == "broader" and levels.get(broader) not in {2, 3, 4, 5}
                                 or action != "broader" and broader is not None):
        raise ValueError("Invalid operating action or broader code")
    labels = row["leaves"] or ([row["ancestor"]] if judgment == "ancestor" else [])
    lca = None
    if top and labels:
        lca = max((levels[node] for label in labels for node in paths[top] & paths[label]), default=0)
    leaf = judgment in {"filed", "leaf"}
    rank = best if best is not None else float("inf")
    result = {
        "mrr": 1 / rank if leaf else None,
        "input_hit": int(rank <= input_depth) if leaf else None,
        "display_hit": int(rank <= display_depth) if leaf else None,
        "lca_level": lca, "missing_rank": int(top is None),
    }
    if track == "filed":
        result.update({f"hit_at_{k}": int(rank <= k) for k in (1, 5, 10)})
    else:
        displayed = action == "display"
        result.update({
            "end_to_end_display_hit": int(displayed and rank <= display_depth) if leaf else None,
            "accepted_error": int(rank > display_depth) if displayed else None,
            "referrals_per_100": int(not displayed), "acceptance_rate": int(displayed),
            "broader_agreement": int(action == "broader" and broader == row["ancestor"])
            if judgment == "ancestor" else None,
            **{f"action_{name}": int(action == name) for name in _ACTIONS},
            **{f"judgment_{name}": int(judgment == name) for name in _JUDGMENTS},
        })
    return result


def _bounded_contributions(contributions, original_rank, action, track):
    contributions["mrr_at_20"] = contributions.pop("mrr")
    if contributions["input_hit"] is None:
        stage = None
    elif original_rank is None:
        stage = "input"
    elif not contributions["display_hit"]:
        stage = "rank"
    elif track == "adjudicated" and action != "display":
        stage = "action"
    else:
        stage = "hit"
    contributions.update(
        input_hit=int(original_rank is not None) if stage is not None else None,
        miss_stage=stage,
        **{f"miss_stage_{name}": int(stage == name) if stage is not None else None for name in _MISS_STAGES},
    )


def _groups(frame):
    yield "all", frame
    for name in ("judgment", *_STRATA):
        if name in frame:
            for (value,), subset in frame.partition_by(name, as_dict=True).items():
                yield f"{name}={value}", subset


def _weight_coverage(frame):
    coverage = {}
    for name, field in _WEIGHT_SOURCES.items():
        count = frame[field].count() if field in frame else 0
        state = "supported" if count == frame.height else "incomplete"
        coverage[f"{name}_weight_status"] = state if field in frame else "absent"
        coverage[f"{name}_weight_count"] = count
    return coverage


def _weights(frame, coverage):
    yield "pair", np.ones(frame.height)
    phrases = frame["phrase_id"].to_list()
    if None not in phrases:
        counts = Counter(phrases)
        yield "phrase", np.array([1 / counts[phrase] for phrase in phrases])
    if coverage["record_weight_status"] == "supported":
        yield "record", frame["record_weight"].to_numpy()
    if coverage["population_weight_status"] == "supported":
        yield "population", 1 / frame["inclusion_probability"].to_numpy()


def _metrics(track, *, bounded=False):
    common = _COMMON
    if bounded:
        common = ("mrr_at_20", *_COMMON[1:], *(f"miss_stage_{name}" for name in _MISS_STAGES))
    return common + (_FILED if track == "filed" else _WORKLOAD)


def _scale(metric):
    return 100 if metric == "referrals_per_100" else 1


def _totals(values, weight):
    mask = np.isfinite(values)
    return (weight @ np.nan_to_num(values), weight @ mask.astype(float), mask.sum(axis=0))


def score_panel(ranked: RankBatch, cases: pl.DataFrame, manifest: CandidateManifest, *,
                track: Literal["filed", "adjudicated"], input_depth: int, display_depth: int,
                actions: pl.DataFrame) -> PanelScores:
    """Score all four exhaustive arms, retaining blank descriptions as failed retrievals.

    A null metric means that case is outside its denominator. Each phrase has total
    weight one in its reporting group before conditioning on an action or judgment.
    A group with missing phrase keys has no supported phrase-weighted estimate.
    """
    if (track not in ("filed", "adjudicated") or type(input_depth) is not int
            or type(display_depth) is not int or not 1 <= display_depth <= input_depth):
        raise ValueError("Invalid track or workload depths")
    levels, paths = _hierarchy(manifest)
    indexed = _labels_and_weights(cases, track, levels)
    top, best = _rank_summary(ranked, indexed, manifest.leaf_codes)
    return _score_rankings(indexed, levels, paths, top, best, actions, _ARMS, track, input_depth, display_depth)


def _score_rankings(indexed, levels, paths, top, best, actions, arms, track, input_depth, display_depth,
                    input_best=None):
    bounded = input_best is not None
    choices = _unique_rows(actions.select("case_id", "arm", "action", "broader_code"), ["case_id", "arm"])
    if set(choices) != set(product(indexed, arms)):
        raise ValueError("Actions must cover every eligible case and arm")
    depths = {"input_depth": input_depth, "display_depth": display_depth}
    private = []
    for key, choice in sorted(choices.items()):
        case_id, arm = key
        row = indexed[case_id]
        action = choice["action"]
        if bounded and key not in top and action != "refer":
            raise ValueError("Unscorable bounded outputs require referral")
        contributions = _contributions(row, choice, top.get(key), best.get(key), paths, levels, track,
                                       input_depth, display_depth)
        if bounded:
            _bounded_contributions(contributions, input_best.get(key), action, track)
        private.append({
            **{k: v for k, v in row.items() if k not in ("leaves", "ancestor")},
            **depths, "track": track, "arm": arm, "action": choice["action"], "best_rank": best.get(key),
            "status": "ranked" if key in top else "unscorable",
            **contributions,
        })
    metrics = _metrics(track, bounded=bounded)
    schema = dict.fromkeys(metrics, pl.Float64)
    if bounded:
        schema["miss_stage"] = pl.String
    frame = pl.DataFrame(private, schema_overrides=schema, infer_schema_length=None)
    aggregates = []
    for (arm,), arm_cases in frame.partition_by("arm", as_dict=True).items():
        for group, subset in _groups(arm_cases):
            values = subset.select(metrics).to_numpy()
            coverage = _weight_coverage(subset)
            for weighting, weight in _weights(subset, coverage):
                numerator, denominator, counts = _totals(values, weight)
                for i, metric in enumerate(metrics):
                    aggregates.append({
                        **depths, **coverage, "metric": metric, "track": track, "arm": arm, "group": group, "weighting": weighting,
                        "estimate": _scale(metric) * numerator[i] / denominator[i] if denominator[i] else None,
                        "numerator": numerator[i], "denominator": denominator[i], "eligible_count": int(counts[i]),
                        "group_count": subset.height,
                    })
    return PanelScores(frame, pl.DataFrame(aggregates, schema_overrides={"estimate": pl.Float64}))


@dataclass(frozen=True)
class _Design:
    cases: tuple
    clusters: np.ndarray
    strata: tuple
    method: str
    reason: str | None
    replicate_weights: np.ndarray | None
    explicit: bool


def _replicate_design(rows, clusters, stratum_by_cluster, probabilities, replicates):
    try:
        weights = np.asarray([row.get("replicate_weights") for row in rows], dtype=float)
    except (ValueError, TypeError):
        return None, "invalid_replicate_weights"
    if (weights.shape != (len(rows), replicates) or not np.isfinite(weights).all()
            or (weights < 0).any()):
        return None, "invalid_replicate_weights"
    if probabilities is None or not np.isfinite(probabilities).all():
        return None, "missing_population_weights"
    first = {}
    represented = defaultdict(lambda: np.zeros(replicates, dtype=bool))
    for case, cluster in enumerate(clusters):
        if cluster < 0:
            continue
        # Cluster bootstrap cases share their group's multiplicity in every replicate.
        factors = weights[case] * probabilities[case]
        if cluster in first and not np.allclose(first[cluster], factors, rtol=1e-10, atol=0):
            return None, "replicates_split_clusters"
        first[cluster] = factors
        represented[stratum_by_cluster[cluster]] |= weights[case] > 0
    if any(not draws.all() for draws in represented.values()):
        return None, "replicate_omits_stratum"
    return weights, None


def _sampling_design(frame, keys, probabilities, replicates):
    indexed = _unique_rows(frame, ["case_id"])
    if any(key not in keys for (key,) in indexed):
        raise ValueError("Grouping receipt includes unknown cases")
    rows = [indexed.get((key,), {}) for key in sorted(keys)]
    methods = set(frame["design_method"]) if "design_method" in frame else set()
    explicit = "design_method" in frame
    implicit = "stratified_cluster" if "design_stratum" in frame else "cluster"
    method = next(iter(methods)) if len(methods) == 1 else ("unsupported" if explicit else implicit)
    reason = None
    if method not in {"cluster", "stratified_cluster", "bootstrap_replicate_weights"}:
        reason = "unsupported_design"
    if method == "cluster" and "design_stratum" in frame:
        reason = "unsupported_design"
    ids = [row.get("cluster_id") for row in rows]
    if any(value is not None and (not isinstance(value, str) or not value.strip()) for value in ids):
        raise ValueError("Expected nonblank cluster keys or null")
    groups = {key: i for i, key in enumerate(sorted({key for key in ids if key is not None}))}
    clusters = np.array([groups.get(key, -1) for key in ids], dtype=int)
    stratum_by_cluster = {}
    for row, cluster in zip(rows, clusters, strict=True):
        if cluster < 0:
            continue
        stratum = row.get("design_stratum") if "design_stratum" in frame else ""
        if (method == "stratified_cluster" or "design_stratum" in frame) and (stratum is None or stratum == ""):
            reason = reason or "missing_design_stratum"
        if cluster in stratum_by_cluster and stratum_by_cluster[cluster] != stratum:
            reason = reason or "cluster_crosses_strata"
        stratum_by_cluster[cluster] = stratum
    strata = defaultdict(list)
    for cluster in sorted(stratum_by_cluster):
        strata[stratum_by_cluster[cluster]].append(cluster)
    replicate_weights = None
    if method == "bootstrap_replicate_weights":
        replicate_weights, invalid = _replicate_design(rows, clusters, stratum_by_cluster, probabilities, replicates)
        reason = reason or invalid
    elif "replicate_weights" in frame:
        reason = reason or "replicate_design_unspecified"
    elif any(len(group) < 2 for group in strata.values()):
        reason = reason or "insufficient_clusters"
    return _Design(tuple(sorted(keys)), clusters, tuple(strata.values()), method, reason, replicate_weights, explicit)


def _cluster_sums(values, cluster, count):
    sums = np.zeros((count, values.shape[1]))
    linked = cluster >= 0
    np.add.at(sums, cluster[linked], values[linked])
    return sums


def _effective(cluster_sums):
    squared = (cluster_sums ** 2).sum(axis=0)
    return np.divide(cluster_sums.sum(axis=0) ** 2, squared, where=squared > 0,
                     out=np.zeros_like(squared))


def _bootstrap_totals(design, contributions, positions, replicates, seed):
    """Sum each arm's numerator and denominator with identical replicate multiplicities."""
    if design.method == "bootstrap_replicate_weights":
        return design.replicate_weights[positions].T @ contributions
    count = sum(map(len, design.strata))
    cluster_totals = _cluster_sums(contributions, design.clusters[positions], count)
    rng = np.random.default_rng(seed)
    draws = np.zeros((replicates, contributions.shape[1]))
    # Bound working memory even for a producer frame with many independent groups.
    for stratum in design.strata:
        size = len(stratum)
        chunk = max(1, 131072 // size)
        probability = np.full(size, 1 / size)
        for start in range(0, replicates, chunk):
            stop = min(start + chunk, replicates)
            multiplicity = rng.multinomial(size, probability, size=stop - start)
            draws[start:stop] += multiplicity @ cluster_totals[stratum]
    return draws


def _ratio(numerator, denominator):
    return np.divide(numerator, denominator, out=np.full(numerator.shape, np.nan), where=denominator > 0)


def _contrast_rows(left, right, metrics, weights, positions, design, weighting, replicates, seed):
    # Each matrix has one column per metric. Missing outcomes have zero denominator.
    arm_mask, ref_mask = np.isfinite(left), np.isfinite(right)
    paired = arm_mask | ref_mask
    base = np.column_stack([np.nan_to_num(left), arm_mask, np.nan_to_num(right), ref_mask])
    weighted = base * weights[:, None]
    num, den, ref_num, ref_den = np.split(weighted.sum(axis=0), 4)
    points = _ratio(num, den) - _ratio(ref_num, ref_den)
    cluster = design.clusters[positions]
    count = sum(map(len, design.strata))
    scope = np.column_stack([paired, arm_mask, ref_mask]) * weights[:, None]
    sums = _cluster_sums(scope, cluster, count)
    paired_eff, arm_eff, ref_eff = np.split(_effective(sums), 3)
    group_count, arm_groups, ref_groups = np.split((sums > 0).sum(axis=0), 3)
    unlinked = paired[cluster < 0].sum(axis=0)
    design_reason = design.reason
    if design.method == "bootstrap_replicate_weights" and weighting != "population":
        design_reason = design_reason or "unsupported_weighting"
    if weighting == "population" and not design.explicit:
        design_reason = design_reason or "population_sampling_design_unspecified"
    draws = None
    if design_reason is None:
        # Producer replicates carry absolute population weights instead of multiplicities.
        values = base if design.method == "bootstrap_replicate_weights" else weighted
        totals = _bootstrap_totals(design, values, positions, replicates, seed)
        a, b, c, d = np.split(totals, 4, axis=1)
        draws = _ratio(a, b) - _ratio(c, d)
    for i, metric in enumerate(metrics):
        reason = design_reason
        if not np.isfinite(points[i]):
            reason = "undefined_estimate"
        elif unlinked[i]:
            reason = "incomplete_linkage"
        elif group_count[i] < 2:
            reason = reason or "insufficient_clusters"
        lower = upper = None
        valid_replicates = 0 if draws is None else int(np.isfinite(draws[:, i]).sum())
        if reason is None:
            if valid_replicates != replicates:
                reason = "undefined_replicate_denominator"
            else:
                lower, upper = np.quantile(draws[:, i] * _scale(metric), [.025, .975])
        yield {
            "metric": metric, "weighting": weighting, "estimate": points[i] * _scale(metric)
            if np.isfinite(points[i]) else None, "lower": lower, "upper": upper,
            "method": design.method, "reason": reason, "replicates": replicates,
            "defined_replicates": valid_replicates, "paired_count": int(paired[:, i].sum()),
            "group_count": len(left), "arm_denominator": den[i], "comparator_denominator": ref_den[i],
            "arm_count": int(arm_mask[:, i].sum()), "comparator_count": int(ref_mask[:, i].sum()),
            "arm_cluster_count": int(arm_groups[i]), "comparator_cluster_count": int(ref_groups[i]),
            "cluster_count": int(group_count[i]), "effective_clusters": paired_eff[i],
            "arm_effective_clusters": arm_eff[i], "comparator_effective_clusters": ref_eff[i],
            "unlinked_count": int(unlinked[i]), "linked_count": int(paired[:, i].sum() - unlinked[i]),
        }


def _discordance(left, right, weights):
    favorable = (left == 1) & (right == 0)
    unfavorable = (left == 0) & (right == 1)
    return {
        "favorable_count": int(favorable.sum()),
        "unfavorable_count": int(unfavorable.sum()),
        "favorable_weight": float(weights[favorable].sum()),
        "unfavorable_weight": float(weights[unfavorable].sum()),
    }


def paired_intervals(scores: PanelScores, *, comparator: str, cluster_by_case: pl.DataFrame,
                     replicates: int = 10_000, seed: int) -> pl.DataFrame:
    """Paired, percentile 95% bounds on arm minus comparator in each metric's native units.

    For bounded scores, the primary coverage rows also carry the counts and
    weight totals for discordant cases eligible in both arms.

    The approved grouping receipt supplies one row per case with nullable cluster_id
    identifying a connected dependence group. Optional design_stratum specifies strata.
    design_method may declare cluster or stratified_cluster; population intervals need
    an explicit declaration. For bootstrap_replicate_weights the producer supplies an
    ordered list of absolute population weights per case, one per authorized bootstrap
    replicate. Cases in a cluster share a multiplier, and the variance rule must use
    unscaled percentile bounds. Every replicate must retain positive weight in each
    declared sampling stratum. Pass the list length as replicates. Other variance rules and weights lack replicate bounds.
    """
    if type(replicates) is not int or replicates < 2 or type(seed) is not int or seed < 0:
        raise ValueError("Expected at least two replicates and a nonnegative seed")
    if "cluster_id" not in cluster_by_case:
        raise ValueError("Expected nullable cluster_id in the dependence receipt")
    by_arm = scores.case_metrics.sort("case_id").partition_by("arm", as_dict=True)
    if (comparator,) not in by_arm:
        raise ValueError("Unknown comparator")
    reference = by_arm[(comparator,)]
    metadata = reference.select("track", "input_depth", "display_depth").row(0, named=True)
    track = metadata["track"]
    bounded = "mrr_at_20" in reference
    metrics = _metrics(track, bounded=bounded)
    primary = "display_hit" if track == "filed" else "end_to_end_display_hit"
    primary_index = metrics.index(primary)
    keys = reference["case_id"].to_list()
    probabilities = reference["inclusion_probability"].to_numpy() if "inclusion_probability" in reference else None
    design = _sampling_design(cluster_by_case, set(keys), probabilities, replicates)
    positions = {key: i for i, key in enumerate(design.cases)}
    reference_values = reference.select(metrics).to_numpy()
    rows = []
    for (arm,), frame in by_arm.items():
        if frame["case_id"].to_list() != keys:
            raise ValueError("Paired arms must cover identical cases")
        if arm == comparator:
            continue
        for group, subset in _groups(frame):
            index = np.array([positions[key] for key in subset["case_id"]])
            left, right = subset.select(metrics).to_numpy(), reference_values[index]
            coverage = _weight_coverage(subset)
            for weighting, weight in _weights(subset, coverage):
                for row in _contrast_rows(left, right, metrics, weight, index, design, weighting, replicates, seed):
                    if bounded and row["metric"] == primary:
                        row.update(_discordance(left[:, primary_index], right[:, primary_index], weight))
                    rows.append({**metadata, **coverage, "seed": seed, "arm": arm, "comparator": comparator, "group": group, **row})
    return pl.DataFrame(rows, schema_overrides=dict.fromkeys(["estimate", "lower", "upper"], pl.Float64),
                        infer_schema_length=None)
