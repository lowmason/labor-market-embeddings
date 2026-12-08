"""Authored fixtures for the shared-employer panel contracts."""

import json
from dataclasses import replace
from pathlib import Path

import polars as pl
import pytest

from labor_market_embeddings.relatedness.panel import (
    Panel,
    PanelScope,
    pair_coverage,
    published_reconciliation,
    validate_panel,
)

A, B, C, D = "311111", "311119", "311211", "311212"
PIN = "a" * 64
KEYS = frozenset({(A, B), (B, A), (A, C), (C, A), (A, D), (D, A)})


@pytest.fixture
def scope():
    return PanelScope(
        release="fixture", count_basis="distinct_ein", population="fixture", n_total=10,
        window=(2023, 2025), leaf_codes=(A, B, C, D),
        anchor_keys=frozenset({A, B, C, D}), eligible_support_keys=KEYS,
        projection_digest=PIN, receipt_digest=PIN,
        leaf_sectors=((A, "31-33"), (B, "31-33"), (C, "31-33"), (D, "31-33")),
    )


def pairs(*rows):
    return pl.DataFrame(
        rows,
        schema={"anchor": pl.String, "partner": pl.String, "j": pl.Int64,
                "support_state": pl.String},
        orient="row",
    )


def marginals(*multi_counts):
    return pl.DataFrame({"code": [A, B, C, D], "n": [5, 4, 3, 0],
                         "m": list(multi_counts or (3, 2, 2, 0))})


def test_published_counts():
    config = json.loads(Path("config/shared_employer_2022.json").read_text())
    result = published_reconciliation(config)

    assert result["counts"]["directed_cells"] == 39152 == 2 * 19576
    assert result["counts"]["unordered_positive_pairs"] == 19576
    assert result["fractions"]["historical_crossing"] == 9842 / 19576
    assert result["fractions"]["historical_both_sealed"] == 5159 / 19576
    assert result["fractions"]["positive_gain_anchors"] == 909 / 991
    assert result["fractions"]["marginal_coverage"] == 991 / 1012
    assert {"sector_counts", "eligible_partner_coverage"} <= set(result["pending"])


def test_pair_scope_cannot_invent_zeros(scope):
    frame = pairs((A, B, 2, "observed"), (A, D, None, "suppressed"))
    certification = replace(
        scope, observable_zero_keys=frozenset({(A, C), (C, A)}),
        hidden_mirror_keys=frozenset({(B, A)}),
    )
    panel = validate_panel(frame, marginals(), certification)
    states = {(a, b): (j, state) for a, b, j, state in panel.pairs.iter_rows()}

    assert states[A, C] == states[C, A] == (0, "absent")
    assert states[A, D] == (None, "suppressed")
    assert (D, A) not in states
    assert (B, A) not in states
    with pytest.raises(ValueError, match="mirror"):
        validate_panel(frame, marginals(), replace(certification, hidden_mirror_keys=frozenset()))
    with pytest.raises(ValueError, match="mirror"):
        validate_panel(frame, marginals(), replace(
            certification, hidden_mirror_keys=frozenset({(D, A)}),
        ))


@pytest.mark.parametrize(
    ("rows", "multi_counts", "error"),
    [
        ([(A, "31111", 1, "observed")], (), "leaf"),
        ([(A, A, 1, "observed")], (), "self"),
        ([(A, B, 1, "observed")] * 2, (), "duplicate"),
        ([(A, B, 1, "observed"), (B, A, 1, "observed")], (3, 0, 2, 0), "bound"),
        ([(A, B, 1, "observed"), (B, A, 2, "observed")], (), "mirror"),
        ([(A, B, 3, "observed"), (B, A, 3, "observed")], (), "bound"),
        ([(A, B, 3, "observed"), (B, A, 3, "observed")], (2, 3, 2, 0), "bound"),
        ([(A, C, 0, "absent")], (), "certif"),
    ],
)
def test_incompatible_counts_refused(scope, rows, multi_counts, error):
    with pytest.raises(ValueError, match=error):
        validate_panel(pairs(*rows), marginals(*multi_counts), scope)


def test_incompatible_year_basis_refused(scope):
    frame = pairs((A, B, 1, "observed"), (B, A, 1, "observed"))
    with pytest.raises(ValueError, match="count basis"):
        validate_panel(frame, marginals().with_columns(count_basis=pl.lit("employer_year")), scope)


def test_crossing_deduplicates(scope):
    frame = pairs((A, B, 1, "observed"), (B, A, 1, "observed"),
                  (A, C, 1, "observed"), (C, A, 1, "observed"))
    panel = validate_panel(frame, marginals(), scope)
    coverage = pair_coverage(panel, {A: "sealed", B: "selection", C: "sealed", D: "selection"})

    assert coverage["overall"]["relevant_unordered_pairs"] == 2
    assert coverage["overall"]["crossing_pairs"] == 1
    assert coverage["overall"]["both_sealed_pairs"] == 1
    assert coverage["overall"]["eligible_support_keys"] == 6
    assert coverage["sectors"]["31-33"]["crossing_pairs"] == 1


def test_published_schema_and_content_digest(scope):
    frame = pl.DataFrame({
        "unit_a": [f"naics:2022:national_industry:{code}" for code in (A, B)],
        "unit_b": [f"naics:2022:national_industry:{code}" for code in (B, A)],
        "n_unweighted": [2, 2], "value": [0.4, 0.5],
    }).with_columns(
        family=pl.lit("co_ownership"), measure=pl.lit("employer_share"),
        unit_a_type=pl.lit("naics_national_industry"),
        unit_b_type=pl.lit("naics_national_industry"),
    )
    margins = marginals().with_columns(
        node_id=pl.concat_str(pl.lit("naics:2022:national_industry:"), pl.col("code")),
    ).drop("code").rename({"n": "n_employers", "m": "n_multi_industry_employers"})
    panel = validate_panel(frame, margins, scope)

    assert panel.pairs.rows() == [(A, B, 2, "observed"), (B, A, 2, "observed")]
    assert panel.digest == validate_panel(frame.reverse(), margins.reverse(), scope).digest
    with pytest.raises(ValueError, match="share"):
        validate_panel(frame.with_columns(value=pl.lit(0.4)), margins, scope)
    with pytest.raises(ValueError, match="node"):
        validate_panel(frame.with_columns(unit_a=pl.lit(A)), margins, scope)
    with pytest.raises(ValueError, match="family"):
        validate_panel(frame.with_columns(family=pl.lit("other")), margins, scope)


def test_scope_from_manifest_uses_official_hierarchy(scope):
    from labor_market_embeddings.retrieval.candidates import CandidateManifest

    codes = [A, B, C, D, *(str(code) for code in range(311220, 312228))]
    nodes = pl.DataFrame([
        ("31-33", 2, None), ("311", 3, "31-33"), ("3111", 4, "311"),
        ("3112", 4, "311"), ("31111", 5, "3111"), ("31121", 5, "3112"),
        *((code, 6, "31111" if code in (A, B) else "31121") for code in codes),
    ], schema=["code", "level", "parent_code"], orient="row")
    manifest = CandidateManifest(nodes, pl.DataFrame(), pl.DataFrame(), "")
    manifest = replace(manifest, digest=manifest.content_digest())
    scope_fields = {
        "release": scope.release, "count_basis": scope.count_basis,
        "population": scope.population, "n_total": scope.n_total, "window": scope.window,
        "anchor_keys": scope.anchor_keys, "eligible_support_keys": scope.eligible_support_keys,
        "projection_digest": scope.projection_digest, "receipt_digest": scope.receipt_digest,
    }
    bound = PanelScope.from_manifest(manifest, **scope_fields)

    assert len(bound.leaf_codes) == 1012
    assert bound.leaf_codes == manifest.leaf_codes
    assert dict(bound.leaf_sectors)[A] == dict(bound.leaf_sectors)[D] == "31-33"
    assert bound.candidate_manifest_digest == manifest.digest

    stale = replace(manifest, nodes=nodes.reverse())
    with pytest.raises(ValueError, match="pinned"):
        PanelScope.from_manifest(stale, **scope_fields)


def test_out_of_scope_is_reported_separately_from_unavailable(scope):
    scoped = replace(scope, anchor_keys=frozenset({A}),
                     eligible_support_keys=frozenset({(A, B), (A, C)}))
    frame = pairs((A, B, None, "suppressed"), (B, A, None, "out_of_scope"))
    coverage = pair_coverage(validate_panel(frame, marginals(), scoped), {})

    assert coverage["overall"]["support_counts"] == {
        "observed": 0, "absent": 0, "suppressed": 1, "out_of_scope": 1,
    }
    assert coverage["overall"]["undeclared_eligible_keys"] == 1


def test_hidden_partner_marginal_requires_exact_receipt(scope):
    frame = pairs((A, B, 1, "observed"))
    scoped = replace(scope, hidden_mirror_keys=frozenset({(B, A)}))
    margins = marginals().filter(pl.col("code") != B)
    with pytest.raises(ValueError, match="certified marginals"):
        validate_panel(frame, margins, scoped)

    panel = validate_panel(
        frame, margins, replace(scoped, hidden_marginal_keys=frozenset({(A, B)})),
    )
    assert panel.pairs.rows() == [(A, B, 1, "observed")]


@pytest.mark.parametrize("mirror_rows", [[], [(B, A, None, "suppressed")]])
def test_certified_zero_requires_exact_hidden_mirror_certification(scope, mirror_rows):
    frame = pairs(*mirror_rows)
    scope = replace(scope, observable_zero_keys=frozenset({(A, B)}))

    for hidden_keys in (frozenset(), frozenset({(C, A)})):
        with pytest.raises(ValueError, match="mirror"):
            validate_panel(frame, marginals(), replace(scope, hidden_mirror_keys=hidden_keys))

    certified = replace(scope, hidden_mirror_keys=frozenset({(B, A)}))
    panel = validate_panel(frame, marginals(), certified)
    assert panel.pairs.rows() == [(A, B, 0, "absent"), *mirror_rows]


def test_panel_owns_the_frames_bound_to_its_digest(scope):
    frame = pairs((A, B, 1, "observed"), (B, A, 1, "observed"))
    margins = marginals()
    validated = validate_panel(frame, margins, scope)
    panel = Panel(pairs=frame, marginals=margins, scope=scope, digest=validated.digest)
    expected_pairs = frame.rows()
    expected_marginals = margins.rows()

    frame[0, "j"] = 2
    margins[0, "m"] = 4
    pair_view = panel.pairs
    marginal_view = panel.marginals
    pair_view[1, "j"] = 2
    marginal_view[1, "m"] = 3

    assert panel.pairs.rows() == expected_pairs
    assert panel.marginals.rows() == expected_marginals
    assert validate_panel(panel.pairs, panel.marginals, scope).digest == panel.digest


def test_explicit_zero_requires_its_own_attestation(scope):
    scoped = replace(scope, hidden_mirror_keys=frozenset({(B, A)}))
    with pytest.raises(ValueError, match="certified observable zero"):
        validate_panel(pairs((A, B, 0, "absent")), marginals(), scoped)


@pytest.mark.parametrize("multi_counts", [(3, 1, 2, 0), (1, 2, 2, 0)])
def test_one_direction_checks_both_visible_marginal_bounds(scope, multi_counts):
    scoped = replace(scope, hidden_mirror_keys=frozenset({(B, A)}))
    with pytest.raises(ValueError, match="bound of a visible marginal"):
        validate_panel(pairs((A, B, 2, "observed")), marginals(*multi_counts), scoped)


def test_observed_counts_must_be_positive(scope):
    frame = pairs((A, B, 0, "observed"), (B, A, 0, "observed"))
    with pytest.raises(ValueError, match="positive integer J"):
        validate_panel(frame, marginals(), scope)


def test_marginal_cannot_exceed_admitted_population(scope):
    over_total = pl.when(pl.col("code") == A).then(scope.n_total + 1).otherwise(pl.col("n"))
    margins = marginals().with_columns(n=over_total)
    with pytest.raises(ValueError, match="marginal count bounds"):
        validate_panel(pairs(), margins, scope)


def test_suppressed_cells_cannot_carry_counts(scope):
    with pytest.raises(ValueError, match="unavailable support cannot carry J"):
        validate_panel(pairs((A, B, 1, "suppressed")), marginals(), scope)


def test_published_counts_require_consistent_orientation_totals():
    config = json.loads(Path("config/shared_employer_2022.json").read_text())
    config["counts"]["directed_cells"] -= 1
    with pytest.raises(ValueError, match="public counts do not reconcile"):
        published_reconciliation(config)


def test_duplicate_marginal_codes_are_refused(scope):
    margins = marginals()
    duplicated = pl.concat([margins, margins.head(1)])
    with pytest.raises(ValueError, match="duplicate marginal code"):
        validate_panel(pairs(), duplicated, scope)
