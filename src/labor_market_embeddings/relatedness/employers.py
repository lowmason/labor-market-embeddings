"""Custodian-local distinct-EIN arithmetic for the native 2022 employer judge."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from itertools import combinations
from math import ceil, isfinite
from typing import Any

import numpy as np
import polars as pl

from labor_market_embeddings.relatedness.panel import (
    _MARGINAL_SCHEMA,
    _PAIR_SCHEMA,
    Panel,
    PanelScope,
)
from labor_market_embeddings.relatedness.scoring import (
    matched_anchor_sensitivity,
    score_references,
)
from labor_market_embeddings.retrieval.candidates import _canonical_json


@dataclass(frozen=True)
class NullBudget:
    chains: int = 4
    burn: int = 20
    states: int = 32
    spacing: int = 5
    stage: int = 2
    group: int = 0
    draw: int = 0

    def __post_init__(self):
        if any(
            type(v) is not int or v < 1
            for v in (self.chains, self.burn, self.states, self.spacing)
        ):
            raise ValueError("null budget requires positive integer effort")
        if self.stage not in (1, 2, 3, 4) or min(self.group, self.draw) < 0:
            raise ValueError("invalid seed coordinates")


@dataclass(frozen=True)
class NullEstimate:
    cells: pl.DataFrame
    receipt: dict
    panel_digest: str


def _mask_edges(rows, scope):
    if scope.window != (2023, 2025) or scope.count_basis != "distinct_ein":
        raise ValueError("expected 2023–2025 distinct EIN basis")
    masks = defaultdict(int)
    leaves = set(scope.leaf_codes)
    for employer, year, code in rows.select("cluster_id", "year", "code").iter_rows():
        if (
            not isinstance(employer, str)
            or not employer
            or type(year) is not int
            or year not in range(2023, 2026)
            or code not in leaves
        ):
            raise ValueError("invalid employer history or code outside admitted leaves")
        masks[employer, code] |= 1 << (year - 2023)
    edges = defaultdict(list)
    for edge, mask in sorted(masks.items()):
        edges[mask].append(edge)
    return dict(sorted(edges.items()))


def _histories(edges):
    histories = defaultdict(dict)
    for mask, group in edges.items():
        for employer, code in group:
            histories[employer][code] = mask
    return histories


def _links(history):
    return {
        (a, b) for a, b in combinations(sorted(history), 2) if history[a] & history[b]
    }


def _panel(edges, scope, weights):
    n, m, j = Counter(), Counter(), Counter()
    histories = _histories(edges)
    if weights is not None and (
        weights.keys() - histories.keys()
        or any(type(v) is not int or v < 0 for v in weights.values())
    ):
        raise ValueError("invalid whole-employer multiplicities")
    portfolio_counts = Counter()
    for employer, history in histories.items():
        weight = 1 if weights is None else weights.get(employer, 0)
        if weight == 0:
            continue
        portfolio_counts[tuple(sorted(history.items()))] += weight
        links = _links(history)
        n.update({code: weight for code in history})
        m.update({code: weight for pair in links for code in pair})
        j.update({pair: weight for pair in links})
    total = len(histories) if weights is None else sum(weights.values())
    pairs = []
    zero_keys = set()
    for a, b in sorted(scope.eligible_support_keys):
        if a == b or a not in scope.anchor_keys or b not in scope.leaf_codes:
            raise ValueError("invalid directed eligible key")
        count = j[tuple(sorted((a, b)))]
        if count == 0:
            zero_keys.add((a, b))
        pairs.append((a, b, count, "observed" if count else "absent"))
    keys = scope.eligible_support_keys
    scope = replace(
        scope,
        n_total=total,
        observable_zero_keys=frozenset(zero_keys),
        hidden_mirror_keys=frozenset((b, a) for a, b in keys if (b, a) not in keys),
    )
    margins = [(code, n[code], m[code]) for code in sorted(scope.leaf_codes)]
    digest = sha256(
        _canonical_json(
            {
                "scope": scope.content(),
                "pairs": pairs,
                "marginals": margins,
                "portfolio_masks": sorted(portfolio_counts.items()),
            }
        )
    ).hexdigest()
    return Panel(
        pl.DataFrame(pairs, schema=_PAIR_SCHEMA, orient="row"),
        pl.DataFrame(margins, schema=_MARGINAL_SCHEMA, orient="row"),
        scope,
        digest,
    )


def rebuild_counts(
    rows: pl.DataFrame,
    scope: PanelScope,
    *,
    multiplicity: Mapping[str, int] | None = None,
) -> Panel:
    """Rebuild n, m and same-year J over complete, eligible employer histories."""
    edges = _mask_edges(rows, scope)
    if len(_histories(edges)) != scope.n_total:
        raise ValueError("eligible employer universe disagrees with scope total")
    return _panel(edges, scope, multiplicity)


def _switch_context(edges):
    histories = _histories(edges)
    multi = {}
    for employer, hist in histories.items():
        multi_years = sum(
            bit
            for bit in (1, 2, 4)
            if sum(bool(mask & bit) for mask in hist.values()) > 1
        )
        for mask in set(hist.values()):
            multi[employer, mask] = bool(mask & multi_years)
    return {edge for group in edges.values() for edge in group}, multi


def _switch_sweep(edges, rng, rate, context=None):
    occupied, multi = _switch_context(edges) if context is None else context
    accepted = attempted = 0
    for mask, group in edges.items():
        size = len(group)
        if size < 2:
            continue
        attempted += size * rate
        for i, other in rng.integers([size, size - 1], size=(size * rate, 2)):
            k = other + int(other >= i)
            e, a = group[i]
            f, b = group[k]
            if (
                (e, b) in occupied
                or (f, a) in occupied
                or multi[e, mask] != multi[f, mask]
            ):
                continue
            occupied.remove((e, a))
            occupied.remove((f, b))
            group[i], group[k] = (e, b), (f, a)
            occupied.update((group[i], group[k]))
            accepted += 1
    return accepted, attempted


def _rng(seed, budget, chain, budget_id):
    return np.random.Generator(
        np.random.PCG64(
            np.random.SeedSequence(
                [seed, budget.stage, budget.group, chain, budget_id, budget.draw]
            )
        )
    )


def _run_chains(initial, budget, seed, scale):
    counts = Counter()
    diagnostics = []
    for chain in range(1, budget.chains + 1):
        rng = _rng(seed, budget, chain, scale)
        edges = {mask: group.copy() for mask, group in initial.items()}
        context = _switch_context(edges)
        accepted, attempted = _switch_sweep(edges, rng, budget.burn * scale, context)
        for _ in range(budget.states):
            good, total = _switch_sweep(edges, rng, budget.spacing * scale, context)
            accepted += good
            attempted += total
            for history in _histories(edges).values():
                counts.update(_links(history))
        diagnostics.append({"accepted": accepted, "proposals": attempted})
    retained = budget.chains * budget.states
    return {key: value / retained for key, value in counts.items()}, {
        "chains": diagnostics,
        "retained_states": retained,
    }


def estimate_expected(
    rows: pl.DataFrame, scope: PanelScope, *, seed: int, budget: NullBudget
) -> NullEstimate:
    """Run primary and doubled switch chains before projecting to the frozen keys."""
    initial = _mask_edges(rows, scope)
    if len(_histories(initial)) != scope.n_total:
        raise ValueError("eligible employer universe disagrees with scope total")
    observed = Counter(
        pair for hist in _histories(initial).values() for pair in _links(hist)
    )
    primary, pdiag = _run_chains(initial, budget, seed, 1)
    doubled, ddiag = _run_chains(initial, budget, seed, 2)
    keys = {tuple(sorted(pair)) for pair in scope.eligible_support_keys}
    positive = {key for key in keys if observed[key]}
    stable = {
        key
        for key in keys
        if abs(primary.get(key, 0) - doubled.get(key, 0))
        <= max(0.5, 0.1 * doubled.get(key, 0))
    }
    fraction = len(stable & positive) / len(positive) if positive else 1.0
    acceptance_ok = all(
        not chain["proposals"] or chain["accepted"] / chain["proposals"] >= 0.01
        for diag in (pdiag, ddiag)
        for chain in diag["chains"]
    )
    # A zero acceptance rate is exact only when no legal first switch exists.
    fixed = False
    if all(
        chain["accepted"] == 0 for diag in (pdiag, ddiag) for chain in diag["chains"]
    ):
        occupied, multi = _switch_context(initial)
        fixed = not any(
            (e, b) not in occupied
            and (f, a) not in occupied
            and multi[e, mask] == multi[f, mask]
            for mask, group in initial.items()
            for (e, a), (f, b) in combinations(group, 2)
        )
    acceptance_ok = acceptance_ok or fixed
    result = []
    for a, b in sorted(scope.eligible_support_keys):
        key = tuple(sorted((a, b)))
        ok = acceptance_ok and fraction >= 0.95 and key in stable
        result.append(
            (
                a,
                b,
                primary.get(key, 0.0) if ok else None,
                "stable" if ok else "unavailable",
            )
        )
    panel_digest = _panel(initial, scope, None).digest
    return NullEstimate(
        pl.DataFrame(
            result,
            schema={
                "anchor": pl.String,
                "partner": pl.String,
                "expected": pl.Float64,
                "null_status": pl.String,
            },
            orient="row",
        ),
        {
            "primary": pdiag,
            "doubled": ddiag,
            "structurally_fixed": fixed,
            "acceptance_ok": acceptance_ok,
            "stable_positive_fraction": fraction,
            "budget": asdict(budget),
            "seed": seed,
            "panel_digest": panel_digest,
        },
        panel_digest,
    )


def successor_gains(
    panel: Panel, expected: NullEstimate, *, min_j: int, shrink: float
) -> pl.DataFrame:
    """Produce nonnegative excess gains and explicitly unresolved cells."""
    if expected.panel_digest != panel.digest:
        raise ValueError("expected counts belong to a different panel digest")
    if type(min_j) is not int or min_j < 1 or not isfinite(shrink) or shrink < 0:
        raise ValueError("invalid gain rule")
    expect = {
        (a, b): (v, s)
        for a, b, v, s in expected.cells.select(
            "anchor", "partner", "expected", "null_status"
        ).iter_rows()
    }
    if len(expect) != expected.cells.height:
        raise ValueError("duplicate expected cell")
    result = []
    for a, b, j, state in panel.pairs.iter_rows():
        e, status = expect.get((a, b), (None, "unavailable"))
        gain = None
        if (
            state in ("observed", "absent")
            and status == "stable"
            and e is not None
            and isfinite(e)
            and e >= 0
        ):
            if not j:
                gain = 0.0
            elif e > 0:
                gain = max(0.0, (j + shrink) / (e + shrink) - 1) if j >= min_j else 0.0
        result.append((a, b, gain, "resolved" if gain is not None else "unavailable"))
    return pl.DataFrame(
        result,
        schema={
            "anchor": pl.String,
            "partner": pl.String,
            "gain": pl.Float64,
            "gain_state": pl.String,
        },
        orient="row",
    )


def _budget(rule):
    budget = rule.get("budget", NullBudget())
    return budget if isinstance(budget, NullBudget) else NullBudget(**budget)


def _resolved_keys(gains):
    return frozenset(
        (a, b) for a, b, _, state in gains.iter_rows() if state == "resolved"
    )


def _freeze_peers(gains, keys):
    rows = [
        (a, b, g, state) if (a, b) in keys else (a, b, None, "unavailable")
        for a, b, g, state in gains.iter_rows()
    ]
    return pl.DataFrame(rows, schema=gains.schema, orient="row")


def _score(rows, scope, orders, rule, seed, budget, *, frozen=None, anchors=None):
    panel = rebuild_counts(rows, scope)
    expected = estimate_expected(rows, scope, seed=seed, budget=budget)
    gains = successor_gains(panel, expected, min_j=rule["min_j"], shrink=rule["shrink"])
    anchors = set(scope.anchor_keys if anchors is None else anchors)
    if frozen is not None:
        unresolved = {
            a
            for a, b, _, s in gains.iter_rows()
            if (a, b) in frozen and s != "resolved"
        }
        anchors -= unresolved
        gains = _freeze_peers(gains, frozen)
    card = score_references(
        panel, orders, gains, anchor_codes=anchors, partner_codes=scope.leaf_codes
    )
    return panel, gains, card


def _breadths(histories):
    return {
        employer: max(
            sum(bool(mask & bit) for mask in history.values()) for bit in (1, 2, 4)
        )
        for employer, history in histories.items()
    }


def selection_breadth_cut(rows, scope):
    """Nearest-rank p99 of maximum annual breadth over the pooled selection EINs."""
    breadths = sorted(_breadths(_histories(_mask_edges(rows, scope))).values())
    if not breadths:
        raise ValueError("empty selection universe")
    return breadths[ceil(0.99 * len(breadths)) - 1]


def support_sensitivities(rows, scope, orders, *, rule, seed, breadth_cut):
    """Score singleton removal and a frozen selection breadth cut on matched anchors."""
    budget = _budget(rule)
    base, base_gains, card = _score(rows, scope, orders, rule, seed, budget)
    breadths = _breadths(_histories(_mask_edges(rows, scope)))
    keep = {e for e, b in breadths.items() if b <= breadth_cut}
    trimmed = rows.filter(pl.col("cluster_id").is_in(sorted(keep)))
    output = {"full": card.summaries.to_dicts(), "breadth_cut": breadth_cut}
    for name, data, threshold, total in (
        ("singleton", rows, 2, scope.n_total),
        ("high_breadth", trimmed, rule["min_j"], len(keep)),
    ):
        p, changed_gains, other = _score(
            data,
            replace(scope, n_total=total),
            orders,
            dict(rule, min_j=threshold),
            seed,
            budget,
        )

        def mass(panel, min_j):
            counts = {
                tuple(sorted((a, b))): j for a, b, j, _ in panel.pairs.iter_rows()
            }
            return sum(j for j in counts.values() if j >= min_j)

        common = _resolved_keys(base_gains) & _resolved_keys(changed_gains)
        shared_cards = [
            score_references(
                panel,
                orders,
                _freeze_peers(gains, common),
                anchor_codes=scope.anchor_keys,
                partner_codes=scope.leaf_codes,
            )
            for panel, gains in ((base, base_gains), (p, changed_gains))
        ]
        baseline_threshold = 1 if name == "singleton" else threshold
        output[name] = {
            "matched_peer_cells": len(common),
            "min_j": threshold,
            "removed_clusters": scope.n_total - total,
            "removed_pair_mass": mass(base, baseline_threshold) - mass(p, threshold),
            "coverage": other.coverage,
            "full": other.summaries.to_dicts(),
            "matched": matched_anchor_sensitivity(*shared_cards).to_dicts(),
        }
    return output


def _sample_rows(histories, sample):
    result = []
    for copy, index in enumerate(sample):
        for code, mask in histories[index].items():
            result.extend(
                (str(copy), 2023 + bit, code) for bit in range(3) if mask & (1 << bit)
            )
    return pl.DataFrame(
        result,
        schema={"cluster_id": pl.String, "year": pl.Int64, "code": pl.String},
        orient="row",
    )


def paired_cluster_intervals(
    rows: pl.DataFrame,
    scope: PanelScope,
    orders: pl.DataFrame,
    *,
    rule: Mapping[str, Any],
    seed: int,
) -> dict:
    """Return disclosure-reviewable aggregates from paired, whole-EIN draws."""
    budget = _budget(rule)
    draws = rule.get("draws", 1999)
    if type(draws) is not int or draws < 1 or scope.n_total < 1:
        raise ValueError("paired intervals require positive draws and employers")
    fraction = rule.get("sample_fraction", 1.0)
    if fraction not in (1.0, 0.75) or (fraction == 0.75 and budget.stage != 4):
        raise ValueError("reduced 75% precision draws require stage 4")
    # The precision sensitivity changes the draws around the frozen confirmation point.
    baseline_budget = replace(budget, stage=3, draw=0) if fraction == 0.75 else budget
    _, gains, card = _score(rows, scope, orders, rule, seed, baseline_budget)
    frozen = _resolved_keys(gains)
    anchors = set(card.per_anchor.filter(pl.col("idcg") > 0)["anchor"])
    hist = _histories(_mask_edges(rows, scope))
    histories = [hist[e] for e in sorted(hist)]
    positive = {
        tuple(sorted((a, b))) for a, b, g, _ in gains.iter_rows() if g and g > 0
    }
    weights = [len(_links(h) & positive) for h in histories]
    support = sum(weights)
    arms = orders["arm"].unique(maintain_order=True).to_list()
    contrasts = {pair: [] for pair in combinations(arms, 2)}
    sample_size = int(fraction * len(histories))
    if not sample_size:
        raise ValueError("precision sensitivity requires at least one sampled employer")
    coverage = []
    draw_effective_support = []
    valid = 0
    for draw in range(1, draws + 1):
        coordinates = replace(budget, draw=draw)
        rng = _rng(seed, coordinates, 0, 0)
        sample = rng.integers(len(histories), size=sample_size)
        data = _sample_rows(histories, sample)
        _, sample_gains, scored = _score(
            data,
            replace(scope, n_total=sample_size),
            orders,
            rule,
            seed,
            coordinates,
            frozen=frozen,
            anchors=anchors,
        )
        sample_positive = {
            tuple(sorted((a, b)))
            for a, b, g, _ in sample_gains.iter_rows()
            if g and g > 0
        }
        # Copies of the same source EIN share their original history.
        influence = [
            n * len(_links(histories[i]) & sample_positive)
            for i, n in Counter(sample).items()
        ]
        squares = sum(w * w for w in influence)
        draw_effective_support.append(sum(influence) ** 2 / squares if squares else 0.0)
        retained = scored.coverage["positive_ideal_anchors"]
        coverage.append(retained)
        if not retained or retained < 0.8 * len(anchors):
            continue
        valid += 1
        means = dict(scored.summaries.select("arm", "ndcg").iter_rows())
        for (a, b), values in contrasts.items():
            values.append(means[a] - means[b])
    full_means = dict(card.summaries.select("arm", "ndcg").iter_rows())
    points = {
        (a, b): full_means[a] - full_means[b]
        for a, b in contrasts
        if full_means[a] is not None and full_means[b] is not None
    }
    intervals = []
    for (a, b), values in contrasts.items():
        lower, upper = (
            np.quantile(values, [0.025, 0.975]).tolist() if values else (None, None)
        )
        point = points.get((a, b))
        intervals.append(
            {
                "left": a,
                "right": b,
                "lower": lower,
                "upper": upper,
                "width": upper - lower if values else None,
                "point": point,
                "half_width": (upper - lower) / 2 if values else None,
                "maximum_deviation": max(point - lower, upper - point)
                if values and point is not None
                else None,
            }
        )
    return {
        "contrasts": intervals,
        "usable_draws": valid,
        "invalid_draws": draws - valid,
        "invalid_frequency": (draws - valid) / draws,
        "full_positive_anchors": len(anchors),
        "clusters_per_draw": sample_size,
        "draw_effective_support": draw_effective_support,
        "retained_anchor_counts": coverage,
        "total_clusters": len(histories),
        "contributing_clusters": sum(w > 0 for w in weights),
        "effective_supporting_clusters": support**2 / sum(w * w for w in weights)
        if support
        else 0.0,
        "maximum_support_share": max(weights) / support if support else 0.0,
        "breadth_counts": dict(sorted(Counter(_breadths(hist).values()).items())),
        "attributable_pair_mass": support,
        "unattributed_pair_mass": None,
        "linkage_status": "normalized eligible histories only; producer linkage receipt required",
    }
