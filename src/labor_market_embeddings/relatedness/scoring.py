"""Tie-aware references on an admitted or explicitly authored ITA panel."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import groupby
from math import fsum, isfinite, log2
from typing import Literal

import numpy as np
import polars as pl

from labor_market_embeddings.growth.naics import _ancestors
from labor_market_embeddings.relatedness.panel import Panel

ARMS = ("tree", "text", "centered_text", "popularity", "tree_text")
PINS = {
    "commit": "2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9",
    "config": "105a43d06df12618b9bf3fdf0e888ebee2d358a9",
    "candidates": "02bb551317f969f9ef0f57efa6ef2255103708b6",
    "tree": "1d0ce1484fe03adeb916db46757986d61d61d1b4",
    "arms": "c883b4a06e1d6afcbd10eaa2c90f113ef1456d12",
    "scorer": "627e86b5cdfca17ccee191a7bfdf4d1eab971d54",
    "split": "3dcfa824e813ceb9adcc66fa8d8ccea2a586261b",
    "codebook": "0f9e61343e673540e1e18ecc5581618be099c5d79531b68153496bf982d6e96d",
    "table": "f4fb4f574f880c940ee8cf44c7f86615638e59f113b527d0b86973cd45ba32ff",
    "provenance": "bd21c628d06b96c8a0ffe1318c18f81199cb00ca8862560dbdb8dc57887ea05e",
}


def historical_part(code: str) -> Literal["validation", "sealed"]:
    digest = sha256(b"4bfd5195916df66d0e1c619c6507f2ad\0" + code.encode()).digest()
    return "sealed" if int.from_bytes(digest[:8], "big") % 2 else "validation"


def verified_d9(table: bytes, provenance: bytes) -> pl.DataFrame:
    """Verify both immutable snapshots before decoding the historical parquet."""
    if (
        sha256(table).hexdigest() != PINS["table"]
        or sha256(provenance).hexdigest() != PINS["provenance"]
    ):
        raise ValueError("D9 table and provenance must match the historical pins")
    data = pl.read_parquet(BytesIO(table))
    columns = [name for name in data.columns if name.startswith("t")]
    if len(columns) != 384:
        raise ValueError("D9 must have 384 coordinates")
    return data.select("code", pl.concat_list(columns).alias("vector"))


def _normalized_vectors(vectors, codes):
    keys = vectors["code"].to_list()
    positions = {key: i for i, key in enumerate(keys)}
    if len(keys) != len(positions) or not set(codes) <= positions.keys():
        raise ValueError("missing or duplicate vector keys")
    values = np.asarray(vectors["vector"].to_list(), dtype=np.float64)
    if values.ndim != 2 or not values.shape[1] or not np.isfinite(values).all():
        raise ValueError("invalid vector width or nonfinite coordinate")
    six_digit = [len(code) == 6 and code.isdigit() for code in keys]
    centered = values - values[six_digit].mean(axis=0)
    rows = [positions[code] for code in codes]
    result = []
    for matrix in (values[rows], centered[rows]):
        norms = np.linalg.norm(matrix, axis=1)
        if (norms == 0).any() or not np.isfinite(norms).all():
            raise ValueError("candidate vector has invalid or zero norm")
        result.append(matrix / norms[:, None])
    return result


def reference_orders(
    panel: Panel,
    nodes: pl.DataFrame,
    vectors: pl.DataFrame | tuple[bytes, bytes],
    *,
    development_popularity: Mapping[str, int],
    authored_fixture: bool = False,
) -> pl.DataFrame:
    """Rank each anchor's marginal-covered peers. Operational input is the pair of D9 snapshots."""
    if not authored_fixture:
        if not isinstance(vectors, tuple) or len(vectors) != 2:
            raise ValueError(
                "operational rankings require the pinned D9 byte snapshots"
            )
        vectors = verified_d9(*vectors)
    elif panel.scope.candidate_manifest_digest is not None or not isinstance(
        vectors, pl.DataFrame
    ):
        raise ValueError("authored fixture requires a fixture panel and keyed vectors")
    codes = sorted(panel.marginals["code"].to_list())
    parents = dict(nodes.select("code", "parent_code").iter_rows())
    paths = [(*_ancestors(code, parents), code) for code in codes]
    plain, centered = _normalized_vectors(vectors, codes)
    if development_popularity and any(
        type(development_popularity.get(b)) is not int or development_popularity[b] < 0
        for b in codes
    ):
        raise ValueError("incomplete or invalid frozen development popularity")
    blocks = []
    for i, anchor in enumerate(codes):
        if anchor not in panel.scope.anchor_keys:
            continue
        # Equal-depth leaves have distance twice the number of unmatched path levels.
        tree = [
            -2 * sum(a != b for a, b in zip(paths[i], path, strict=True))
            for path in paths
        ]
        text = (plain * plain[i]).sum(axis=1)
        center = (centered * centered[i]).sum(axis=1)
        keys = [tree, text, center]
        if development_popularity:
            keys.extend(
                [
                    [development_popularity[b] for b in codes],
                    list(zip(tree, text, strict=True)),
                ]
            )
        for arm, scores in zip(ARMS, keys):
            peers = [j for j in range(len(codes)) if j != i]
            groups = {
                key: rank
                for rank, key in enumerate(
                    sorted({scores[j] for j in peers}, reverse=True), 1
                )
            }
            blocks.extend((anchor, codes[j], arm, groups[scores[j]]) for j in peers)
    return pl.DataFrame(
        blocks,
        schema={
            "anchor": pl.String,
            "partner": pl.String,
            "arm": pl.String,
            "tie_group": pl.Int64,
        },
        orient="row",
    )


@dataclass(frozen=True)
class Scorecard:
    per_anchor: pl.DataFrame
    summaries: pl.DataFrame
    coverage: dict


def _metrics(rows, k):
    gains = sorted((value for _, value in rows), reverse=True)
    discounts = [1 / log2(rank + 2) for rank in range(min(k, len(rows)))]
    ideal = fsum(d * g for d, g in zip(discounts, gains))
    positives = sum(g > 0 for g in gains)
    negatives = len(rows) - positives
    seen = wins = dcg = 0.0
    start = 0
    for _, group in groupby(sorted(rows), key=lambda row: row[0]):
        values = [v for _, v in group]
        end = start + len(values)
        dcg += fsum(values) / len(values) * fsum(discounts[start:end])
        pos = sum(v > 0 for v in values)
        neg = len(values) - pos
        wins += neg * (seen + pos / 2)
        seen += pos
        start = end
    return (
        positives,
        ideal,
        dcg / ideal if ideal else None,
        wins / (positives * negatives) if positives and negatives else None,
    )


def score_references(
    panel: Panel,
    orders: pl.DataFrame,
    gains: pl.DataFrame,
    *,
    anchor_codes: Collection[str],
    partner_codes: Collection[str],
    k: int = 10,
) -> Scorecard:
    """Score all requested arms on identical observable, resolved directed cells."""
    anchors, partners = set(anchor_codes), set(partner_codes)
    marginal = set(panel.marginals["code"])
    if (
        not anchors <= panel.scope.anchor_keys & marginal
        or not partners <= marginal
        or type(k) is not int
        or k < 1
    ):
        raise ValueError("invalid anchor, partner or cutoff scope")

    def requested(a, b):
        return a in anchors and b in partners and a != b

    observable = {
        (a, b): s
        for a, b, s in panel.pairs.select(
            "anchor", "partner", "support_state"
        ).iter_rows()
        if requested(a, b) and s in ("observed", "absent")
    }
    possible = len(anchors) * len(partners) - len(anchors & partners)
    cells = {}
    if "gain_state" not in gains.columns:
        gains = gains.with_columns(pl.lit("resolved").alias("gain_state"))
    for a, b, value, state in gains.select(
        "anchor", "partner", "gain", "gain_state"
    ).iter_rows():
        key = (a, b)
        if key not in observable:
            continue
        if key in cells or state not in ("resolved", "unavailable"):
            raise ValueError("duplicate or invalid gain state")
        if state == "resolved" and (value is None or not isfinite(value) or value < 0):
            raise ValueError("resolved gain must be finite and nonnegative")
        if state == "unavailable" and value is not None:
            raise ValueError("unavailable gain must be null")
        if observable[key] == "absent" and value is not None and value > 0:
            raise ValueError("an absent partner requires zero resolved gain")
        cells[key] = value
    if cells.keys() != observable.keys():
        raise ValueError("incomplete observable gain table")
    resolved = {key: value for key, value in cells.items() if value is not None}
    arms = orders["arm"].unique().sort().to_list()
    if not arms or None in arms:
        raise ValueError("must declare at least one named reference arm")
    ranked = {(arm, a): [] for arm in arms for a in anchors}
    seen = set()
    for a, b, arm, group in orders.select(
        "anchor", "partner", "arm", "tie_group"
    ).iter_rows():
        if (a, b) not in resolved:
            continue
        if type(group) is not int or group < 1 or (arm, a, b) in seen:
            raise ValueError("invalid or duplicate tie group for eligible partner")
        ranked[arm, a].append((group, resolved[a, b]))
        seen.add((arm, a, b))
    if len(seen) != len(resolved) * len(arms):
        raise ValueError("incomplete order for eligible partners")
    rows = [
        (arm, a, len(entries), *_metrics(entries, k))
        for (arm, a), entries in sorted(ranked.items())
    ]
    per_anchor = pl.DataFrame(
        rows,
        schema={
            "arm": pl.String,
            "anchor": pl.String,
            "eligible_partners": pl.Int64,
            "positive_partners": pl.Int64,
            "idcg": pl.Float64,
            "ndcg": pl.Float64,
            "auc": pl.Float64,
        },
        orient="row",
    )
    summaries = (
        per_anchor.group_by("arm")
        .agg(
            pl.col("ndcg").mean(),
            pl.col("auc").mean(),
            pl.col("auc").count().alias("auc_anchors"),
        )
        .sort("arm")
    )
    coverage = {
        "anchors": len(anchors),
        "positive_ideal_anchors": per_anchor.filter(pl.col("idcg") > 0)[
            "anchor"
        ].n_unique(),
        "eligible_partners": len(resolved),
        "unavailable_partners": possible - len(resolved),
        "unavailable_support": possible - len(observable),
        "unresolved_gains": len(observable) - len(resolved),
    }
    return Scorecard(per_anchor, summaries, coverage)


def matched_anchor_sensitivity(left: Scorecard, right: Scorecard) -> pl.DataFrame:
    """Report equal-weight means on anchors with defined scores in both frames."""
    matched = (
        left.per_anchor.select("arm", "anchor", "ndcg")
        .join(
            right.per_anchor.select("arm", "anchor", "ndcg"),
            on=["arm", "anchor"],
            suffix="_right",
        )
        .drop_nulls()
        .group_by("arm")
        .agg(
            pl.len().alias("matched_anchors"),
            pl.col("ndcg").mean(),
            pl.col("ndcg_right").mean(),
        )
    )
    common_arms = left.summaries.select("arm").join(
        right.summaries.select("arm"), on="arm"
    )
    return (
        common_arms.join(matched, on="arm", how="left")
        .with_columns(pl.col("matched_anchors").fill_null(0))
        .sort("arm")
    )


def historical_report(panel: Panel, orders: pl.DataFrame, *, seed: int) -> dict:
    codes = set(panel.marginals["code"])
    anchors = {code for code in codes if historical_part(code) == "validation"}
    orders = orders.filter(pl.col("arm").is_in(ARMS[:3]))
    if set(orders["arm"]) != set(ARMS[:3]) or not anchors <= panel.scope.anchor_keys:
        raise ValueError(
            "historical replay requires all validation anchors and historical arms"
        )
    marginals = dict(panel.marginals.select("code", "m").iter_rows())
    gains = [
        (a, b, j / marginals[b] if j else 0.0)
        for a, b, j, state in panel.pairs.iter_rows()
        if a in anchors and b in codes and state in ("absent", "observed")
    ]
    if len(gains) != len(anchors) * (len(codes) - 1):
        raise ValueError("historical replay requires complete validation projection")
    gain_table = pl.DataFrame(
        gains,
        schema={"anchor": pl.String, "partner": pl.String, "gain": pl.Float64},
        orient="row",
    )
    cards = [
        score_references(
            panel, orders, gain_table, anchor_codes=anchors, partner_codes=codes, k=k
        )
        for k in (10, 20)
    ]
    card = cards[0]
    means = dict(card.summaries.select("arm", "ndcg").iter_rows())
    reference = (
        max(ARMS[:3], key=means.get)
        if card.coverage["positive_ideal_anchors"]
        else None
    )
    headline = means[reference] if reference else None
    arrays = [
        card.per_anchor.filter((pl.col("arm") == arm) & pl.col("ndcg").is_not_null())
        .sort("anchor")["ndcg"]
        .to_numpy()
        for arm in ARMS[:3]
    ]
    intervals = {}
    if reference:
        n = len(arrays[0])
        differences = np.asarray(arrays) - arrays[ARMS.index(reference)]
        draws = np.empty((1999, 3))
        for i in range(1999):
            rng = np.random.default_rng(
                np.random.SeedSequence([seed, 1, 0, 0, 0, i + 1])
            )
            draws[i] = differences[:, rng.integers(n, size=n)].mean(axis=1)
        intervals = dict(
            zip(
                ARMS[:3],
                np.quantile(draws, [0.025, 0.975], axis=0).T.tolist(),
                strict=True,
            )
        )
    sectors = dict(panel.scope.leaf_sectors)
    by_sector = (
        card.per_anchor.with_columns(
            pl.col("anchor")
            .replace_strict(sectors, default=None, return_dtype=pl.String)
            .alias("sector")
        )
        .group_by("arm", "sector")
        .agg(
            pl.len().alias("anchors"),
            pl.col("ndcg").count().alias("positive_ideal_anchors"),
            pl.col("ndcg").mean(),
        )
        .sort("arm", "sector")
    )
    return {
        "reference": reference,
        "headline": headline,
        "margin": 0.05 * headline if reference else None,
        "coverage": card.coverage,
        "ndcg_at_10": card.summaries.to_dicts(),
        "ndcg_at_20": cards[1].summaries.to_dicts(),
        "sectors": by_sector.to_dicts(),
        "pins": dict(PINS),
        "conditional_anchor_diagnostic": {
            "draws": 1999 if reference else 0,
            "seed": seed,
            "contrast": "arm minus selected reference, conditional on observed judge",
            "intervals": intervals,
        },
    }
