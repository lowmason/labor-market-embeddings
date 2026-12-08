"""Documentary reconciliation and validation of admitted ITA projections."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from math import isclose
from typing import Any, Self

import polars as pl

from labor_market_embeddings.growth.naics import _ancestors
from labor_market_embeddings.retrieval.candidates import (
    CandidateManifest,
    _canonical_json,
)

_PAIR_SCHEMA = {
    "anchor": pl.String,
    "partner": pl.String,
    "j": pl.Int64,
    "support_state": pl.String,
}
_MARGINAL_SCHEMA = {"code": pl.String, "n": pl.Int64, "m": pl.Int64}
_SUPPORT_STATES = ("observed", "absent", "suppressed", "out_of_scope")
_NODE_PATTERN = r"\Anaics:2022:national_industry:([0-9]{6})\z"
_OFFICIAL_LEAF_COUNT = 1012
_PUBLISHED_BASIS = "distinct_ein"
_PAIR_METADATA = {
    "family": "co_ownership",
    "measure": "employer_share",
    "unit_a_type": "naics_national_industry",
    "unit_b_type": "naics_national_industry",
}
PairKey = tuple[str, str]


@dataclass(frozen=True)
class PanelScope:
    """Population and key scope certified by the admitted projection receipt.

    Hidden mirror keys attest that the producer verified reciprocity for those
    exact directions. Hidden marginal keys attest to count-bound checks for
    those exact directions where a partner's marginal is outside the projection.
    The admission layer is responsible for authenticating these statements.
    """

    release: str
    count_basis: str
    population: str
    n_total: int
    window: tuple[int, int]
    leaf_codes: tuple[str, ...]
    anchor_keys: frozenset[str]
    eligible_support_keys: frozenset[PairKey]
    projection_digest: str
    receipt_digest: str
    leaf_sectors: tuple[tuple[str, str], ...] = ()
    observable_zero_keys: frozenset[PairKey] = frozenset()
    hidden_mirror_keys: frozenset[PairKey] = frozenset()
    hidden_marginal_keys: frozenset[PairKey] = frozenset()
    candidate_manifest_digest: str | None = None

    @classmethod
    def from_manifest(cls, manifest: CandidateManifest, **scope_fields: Any) -> Self:
        """Bind the admitted key identity to the official NAICS 2022 manifest."""
        leaf_codes = manifest.leaf_codes
        digest = manifest.content_digest()
        if len(leaf_codes) != _OFFICIAL_LEAF_COUNT or manifest.digest != digest:
            raise ValueError("candidate manifest must match its pinned 1,012-leaf content")
        parents = dict(manifest.nodes.select("code", "parent_code").iter_rows())
        leaf_sectors = tuple((code, _ancestors(code, parents)[0]) for code in leaf_codes)
        return cls(
            leaf_codes=leaf_codes, leaf_sectors=leaf_sectors,
            candidate_manifest_digest=digest, **scope_fields,
        )

    def content(self) -> dict:
        """Return JSON-compatible scope content in canonical key order."""
        return {
            "release": self.release, "count_basis": self.count_basis,
            "population": self.population, "n_total": self.n_total, "window": self.window,
            "leaf_codes": sorted(self.leaf_codes), "anchor_keys": sorted(self.anchor_keys),
            "eligible_support_keys": sorted(self.eligible_support_keys),
            "projection_digest": self.projection_digest, "receipt_digest": self.receipt_digest,
            "leaf_sectors": sorted(self.leaf_sectors),
            "observable_zero_keys": sorted(self.observable_zero_keys),
            "hidden_mirror_keys": sorted(self.hidden_mirror_keys),
            "hidden_marginal_keys": sorted(self.hidden_marginal_keys),
            "candidate_manifest_digest": self.candidate_manifest_digest,
        }


@dataclass(frozen=True, init=False)
class Panel:
    """Own the normalized frames whose content is bound to the digest."""

    _pairs: pl.DataFrame
    _marginals: pl.DataFrame
    scope: PanelScope
    digest: str

    def __init__(
        self, pairs: pl.DataFrame, marginals: pl.DataFrame, scope: PanelScope, digest: str,
    ) -> None:
        object.__setattr__(self, "_pairs", pairs.clone())
        object.__setattr__(self, "_marginals", marginals.clone())
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "digest", digest)

    @property
    def pairs(self) -> pl.DataFrame:
        return self._pairs.clone()

    @property
    def marginals(self) -> pl.DataFrame:
        return self._marginals.clone()


def published_reconciliation(config: Mapping[str, Any]) -> dict:
    """Replay public counts and denominators without opening a member table."""
    counts = dict(config["counts"])
    positive_pairs = counts["unordered_positive_pairs"]
    marginal_count = counts["marginal_industries"]
    leaf_count = counts["official_leaves"]
    if (
        counts["directed_cells"] != 2 * positive_pairs
        or leaf_count != _OFFICIAL_LEAF_COUNT
        or not 0 < counts["positive_gain_anchors"] <= marginal_count <= leaf_count
        or not 0 <= counts["historical_crossing"] + counts["historical_both_sealed"] <= positive_pairs
        or min(counts["historical_crossing"], counts["historical_both_sealed"]) < 0
        or config["historical_split"]["denominator"] != "unordered_positive_pairs"
    ):
        raise ValueError("public counts do not reconcile")

    denominators = {
        "marginal_coverage": leaf_count,
        "positive_gain_anchors": marginal_count,
        "positive_gain_anchors_in_codebook": leaf_count,
        "historical_crossing": positive_pairs,
        "historical_both_sealed": positive_pairs,
    }
    numerators = {
        "marginal_coverage": marginal_count,
        "positive_gain_anchors": counts["positive_gain_anchors"],
        "positive_gain_anchors_in_codebook": counts["positive_gain_anchors"],
        "historical_crossing": counts["historical_crossing"],
        "historical_both_sealed": counts["historical_both_sealed"],
    }
    return {
        "release": config["release"],
        "source_pins": dict(config["source_pins"]),
        "contract_revision": config["contract_revision"],
        "count_basis": config["count_basis"],
        "population": config["population"],
        "filing_window": list(config["filing_window"]),
        "universe": config["universe"],
        "definitions": dict(config["definitions"]),
        "historical_split": dict(config["historical_split"]),
        "minimum_published_j": config["minimum_published_j"],
        "counts": counts,
        "numerators": numerators,
        "denominators": denominators,
        "fractions": {
            name: numerator / denominators[name] for name, numerator in numerators.items()
        },
        "pending": list(config["pending"]),
    }


def _validate_scope(scope: PanelScope) -> set[str]:
    if not scope.release or not scope.population or not scope.count_basis:
        raise ValueError("scope must declare a release, population and count basis")
    if type(scope.n_total) is not int or scope.n_total <= 0:
        raise ValueError("scope population total must be a positive integer")
    if len(scope.window) != 2 or any(type(year) is not int for year in scope.window):
        raise ValueError("scope window must declare two filing years")
    if scope.window[0] > scope.window[1]:
        raise ValueError("scope window starts after it ends")
    for digest in (scope.projection_digest, scope.receipt_digest):
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("projection and receipt digests must be lowercase SHA-256")

    leaves = set(scope.leaf_codes)
    if not leaves or len(leaves) != len(scope.leaf_codes) or any(
        not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code) for code in leaves
    ):
        raise ValueError("official leaf keys must be unique six-digit strings")
    sectors = dict(scope.leaf_sectors)
    if scope.leaf_sectors and (
        set(sectors) != leaves or len(sectors) != len(scope.leaf_sectors)
        or not all(sectors.values())
    ):
        raise ValueError("sector declarations must map every official leaf exactly once")
    if not scope.anchor_keys <= leaves:
        raise ValueError("scored anchor keys must be official leaves")
    for anchor, partner in scope.eligible_support_keys:
        if anchor not in scope.anchor_keys or partner not in leaves or anchor == partner:
            raise ValueError("eligible support keys require a scored anchor and another official leaf")
    for keys in (scope.observable_zero_keys, scope.hidden_marginal_keys):
        if not keys <= scope.eligible_support_keys:
            raise ValueError("support certifications must be scoped to exact eligible keys")
    for anchor, partner in scope.hidden_mirror_keys:
        if (partner, anchor) not in scope.eligible_support_keys:
            raise ValueError("hidden mirror certification must identify an exact reverse key")
    return leaves


def _validate_frame_identity(frame: pl.DataFrame, scope: PanelScope) -> None:
    # Normalized projections inherit identity from the admitted receipt. When
    # table identity is also carried on rows, it must agree with that receipt.
    identity = {
        "release": scope.release, "population": scope.population,
        "count_basis": scope.count_basis, "n_total": scope.n_total,
        "first_year": scope.window[0], "last_year": scope.window[1],
    }
    for column, expected in identity.items():
        if (
            column in frame.columns
            and frame.height
            and frame[column].unique().to_list() != [expected]
        ):
            raise ValueError(f"incompatible {column.replace('_', ' ')}")


def _require_columns(frame: pl.DataFrame, names: Iterable[str]) -> None:
    if missing := set(names) - set(frame.columns):
        raise ValueError(f"missing columns: {', '.join(sorted(missing))}")


def _node_code(frame: pl.DataFrame, column: str) -> pl.Expr:
    if frame.schema[column] != pl.String:
        raise ValueError(f"{column} requires string node IDs")
    return pl.col(column).str.extract(_NODE_PATTERN, 1)


def _normalize_pairs(frame: pl.DataFrame, scope: PanelScope) -> pl.DataFrame:
    if "unit_a" not in frame.columns:
        _require_columns(frame, _PAIR_SCHEMA)
        columns = list(_PAIR_SCHEMA)
        if "value" in frame.columns:
            columns.append("value")
        return frame.select(columns)
    _require_columns(frame, (*_PAIR_METADATA, "unit_b", "n_unweighted", "value"))
    if scope.count_basis != _PUBLISHED_BASIS or scope.window != (2023, 2025):
        raise ValueError("published schema requires the distinct EIN count basis and filing window")
    for column, expected in _PAIR_METADATA.items():
        if frame.height and frame[column].unique().to_list() != [expected]:
            raise ValueError(f"incompatible published pair {column}")
    return frame.select(
        anchor=_node_code(frame, "unit_a"), partner=_node_code(frame, "unit_b"),
        j=pl.col("n_unweighted"), support_state=pl.lit("observed"), value=pl.col("value"),
    )


def _normalize_marginals(frame: pl.DataFrame, scope: PanelScope) -> pl.DataFrame:
    if "node_id" not in frame.columns:
        _require_columns(frame, _MARGINAL_SCHEMA)
        return frame.select(*_MARGINAL_SCHEMA)
    _require_columns(frame, ("n_employers", "n_multi_industry_employers"))
    if scope.count_basis != _PUBLISHED_BASIS or scope.window != (2023, 2025):
        raise ValueError("published schema requires the distinct EIN count basis and filing window")
    return frame.select(
        code=_node_code(frame, "node_id"),
        n=pl.col("n_employers"), m=pl.col("n_multi_industry_employers"),
    )


def _marginal_lookup(
    frame: pl.DataFrame, leaves: set[str], n_total: int,
) -> dict[str, tuple[int, int]]:
    lookup = {}
    for code, n, m in frame.iter_rows():
        if code not in leaves:
            raise ValueError(f"marginal node must identify an official leaf: {code!r}")
        if code in lookup:
            raise ValueError(f"duplicate marginal code: {code}")
        if type(n) is not int or type(m) is not int or not 0 <= m <= n <= n_total:
            raise ValueError(f"marginal count bounds violated: {code}")
        lookup[code] = (n, m)
    return lookup


def _validate_observed(
    key: PairKey, j: int | None, share: float | None, shares_supplied: bool,
    margins: dict[str, tuple[int, int]], scope: PanelScope,
) -> None:
    anchor, partner = key
    if type(j) is not int or j < 1:
        raise ValueError(f"observed cell requires a positive integer J: {key}")
    if j > scope.n_total:
        raise ValueError(f"J exceeds the population count bound: {key}")
    for code in key:
        if code in margins and j > min(margins[code]):
            raise ValueError(f"J exceeds the bound of a visible marginal: {key}")
    if anchor not in margins or (
        partner not in margins and key not in scope.hidden_marginal_keys
    ):
        raise ValueError(f"observed cell requires matching or certified marginals: {key}")
    if shares_supplied and (
        type(share) not in (int, float)
        or not isclose(share, j / margins[anchor][0], rel_tol=1e-12, abs_tol=0.0)
    ):
        raise ValueError(f"producer share does not equal J/n(anchor): {key}")


def _validate_pair_rows(
    frame: pl.DataFrame, margins: dict[str, tuple[int, int]],
    scope: PanelScope, leaves: set[str],
) -> dict[PairKey, tuple[int | None, str]]:
    cells = {}
    shares_supplied = "value" in frame.columns
    for anchor, partner, j, state, *values in frame.iter_rows():
        key = (anchor, partner)
        if anchor not in leaves or partner not in leaves:
            raise ValueError(f"pair node must identify an official leaf: {key}")
        if anchor == partner:
            raise ValueError(f"self-pair: {key}")
        if key in cells:
            raise ValueError(f"duplicate directed cell: {key}")
        if state not in _SUPPORT_STATES:
            raise ValueError(f"unknown support state: {state!r}")
        if (state == "out_of_scope") == (key in scope.eligible_support_keys):
            raise ValueError(f"cell state disagrees with eligible support keys: {key}")
        if state == "observed":
            share = values[0] if shares_supplied else None
            _validate_observed(key, j, share, shares_supplied, margins, scope)
        elif state == "absent":
            if type(j) is not int or j != 0 or key not in scope.observable_zero_keys:
                raise ValueError(f"absent cell requires certified observable zero: {key}")
        elif j is not None:
            raise ValueError(f"unavailable support cannot carry J: {key}")
        if key in scope.observable_zero_keys and state != "absent":
            raise ValueError(f"cell contradicts its certified observable zero: {key}")
        cells[key] = (j, state)

    for key in scope.observable_zero_keys:
        cells.setdefault(key, (0, "absent"))
    return cells


def _validate_mirrors(
    cells: Mapping[PairKey, tuple[int | None, str]], scope: PanelScope,
) -> None:
    for (anchor, partner), (j, state) in cells.items():
        if state not in ("observed", "absent"):
            continue
        mirror = (partner, anchor)
        mirror_j, mirror_state = cells.get(mirror, (None, None))
        if mirror_state in ("observed", "absent"):
            if mirror_j != j:
                raise ValueError(f"reciprocal mirror J mismatch: {(anchor, partner)}")
        elif mirror not in scope.hidden_mirror_keys:
            raise ValueError(f"missing or unavailable mirror requires exact certification: {mirror}")


def validate_panel(pairs: pl.DataFrame, marginals: pl.DataFrame, scope: PanelScope) -> Panel:
    """Validate admitted data and add only explicitly certified observable zeros."""
    leaves = _validate_scope(scope)
    for frame in (pairs, marginals):
        _validate_frame_identity(frame, scope)
    normalized_pairs = _normalize_pairs(pairs, scope)
    normalized_marginals = _normalize_marginals(marginals, scope)
    margins = _marginal_lookup(normalized_marginals, leaves, scope.n_total)
    cells = _validate_pair_rows(normalized_pairs, margins, scope, leaves)
    _validate_mirrors(cells, scope)

    pair_rows = [(anchor, partner, *cells[anchor, partner]) for anchor, partner in sorted(cells)]
    marginal_rows = [(code, *margins[code]) for code in sorted(margins)]
    digest = sha256(_canonical_json({
        "scope": scope.content(), "pairs": pair_rows, "marginals": marginal_rows,
    })).hexdigest()
    return Panel(
        pl.DataFrame(pair_rows, schema=_PAIR_SCHEMA, orient="row"),
        pl.DataFrame(marginal_rows, schema=_MARGINAL_SCHEMA, orient="row"),
        scope,
        digest,
    )


def _coverage_counts(
    leaves: set[str], marginal_keys: set[str], anchors: set[str],
    eligible_keys: set[PairKey], states: Mapping[PairKey, str],
    anchor_parts: Mapping[str, str],
) -> dict:
    observed_keys = {key for key, state in states.items() if state == "observed"}
    observed_anchors = {anchor for anchor, _ in observed_keys}
    relevant_pairs = {tuple(sorted(key)) for key in observed_keys}
    crossing = sum(anchor_parts[a] != anchor_parts[b] for a, b in relevant_pairs)
    both_sealed = sum(anchor_parts[a] == anchor_parts[b] == "sealed" for a, b in relevant_pairs)
    support_counts = Counter(states.values())
    return {
        "official_leaves": len(leaves),
        "marginal_industries": len(leaves & marginal_keys),
        "eligible_anchors": len(anchors),
        "positive_gain_anchors": len(observed_anchors),
        "eligible_partners": len({partner for _, partner in eligible_keys}),
        "observed_partners": len({partner for _, partner in observed_keys}),
        "eligible_support_keys": len(eligible_keys),
        "support_counts": {state: support_counts[state] for state in _SUPPORT_STATES},
        "undeclared_eligible_keys": len(eligible_keys - states.keys()),
        "relevant_unordered_pairs": len(relevant_pairs),
        "crossing_pairs": crossing,
        "both_sealed_pairs": both_sealed,
        "crossing_fraction": crossing / len(relevant_pairs) if relevant_pairs else None,
        "both_sealed_fraction": both_sealed / len(relevant_pairs) if relevant_pairs else None,
    }


def pair_coverage(panel: Panel, anchor_parts: Mapping[str, str]) -> dict:
    """Count visible support by anchor sector and deduplicate relevant unordered pairs."""
    scope = panel.scope
    states = {
        (anchor, partner): state
        for anchor, partner, _, state in panel.pairs.iter_rows()
    }
    observed_endpoints = {code for key, state in states.items() if state == "observed" for code in key}
    if any(not anchor_parts.get(code) for code in observed_endpoints):
        raise ValueError("split labels are required for both ends of every observed pair")

    leaves = set(scope.leaf_codes)
    marginal_keys = set(panel.marginals["code"])
    anchors = set(scope.anchor_keys)
    eligible = set(scope.eligible_support_keys)
    sectors: dict[str, set[str]] = {}
    for code, sector in scope.leaf_sectors:
        sectors.setdefault(sector, set()).add(code)
    eligible_by_anchor = Counter(anchor for anchor, _ in eligible)
    visible_by_anchor: dict[str, Counter[str]] = defaultdict(Counter)
    for (anchor, _), state in states.items():
        visible_by_anchor[anchor][state] += 1
    by_anchor = {
        anchor: {
            "eligible_partners": eligible_by_anchor[anchor],
            "observed_partners": visible_by_anchor[anchor]["observed"],
            "observable_partners": (
                visible_by_anchor[anchor]["observed"] + visible_by_anchor[anchor]["absent"]
            ),
        }
        for anchor in sorted(anchors)
    }
    return {
        "overall": _coverage_counts(leaves, marginal_keys, anchors, eligible, states, anchor_parts),
        "sectors": {
            sector: _coverage_counts(
                members, marginal_keys, anchors & members,
                {key for key in eligible if key[0] in members},
                {key: state for key, state in states.items() if key[0] in members},
                anchor_parts,
            )
            for sector, members in sorted(sectors.items())
        },
        "anchors": by_anchor,
    }
