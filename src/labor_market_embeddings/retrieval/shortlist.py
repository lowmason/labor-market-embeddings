"""Pin reference shortlist inputs and validate the rankings returned by each arm."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

import polars as pl

from .candidates import CandidateManifest
from .references import RankBatch
from .scorecard import PanelScores, _hierarchy, _labels_and_weights, _rank_hits, _score_rankings, _unique_rows

_INPUT_DEPTH = 20
_DISPLAY_DEPTH = 5
_RANK_FIELDS = ("case_id", "code", "rank", "score")


@dataclass(frozen=True)
class CandidateLists:
    """Original ranked inputs and the provenance of their selection."""

    inputs: pl.DataFrame
    query_status: pl.DataFrame
    arm: str
    candidate_digest: str
    scorer_digest: str
    digest: str


@dataclass(frozen=True)
class BoundedArm:
    """The input to one scorer and its returned rankings."""

    arm: str
    candidates: CandidateLists
    ranked: RankBatch
    receipt: dict


def _select(frame, fields):
    if not set(fields).issubset(frame.columns):
        raise ValueError(f"Missing required shortlist fields: {fields}")
    return frame.select(*fields)


def _statuses(frame):
    status = _select(frame, ("case_id", "status")).sort("case_id")
    indexed = _unique_rows(status, ["case_id"])
    if any(row["status"] not in ("ranked", "unscorable") for row in indexed.values()):
        raise ValueError("Expected ranked or unscorable shortlist status")
    return status, {key for (key,) in indexed}, {
        key for (key,), row in indexed.items() if row["status"] == "ranked"
    }


def _rank_fields(frame, *, arm, select_reference=False):
    ranks = _select(frame, ("arm", *_RANK_FIELDS))
    if ranks.schema["arm"] != pl.String:
        raise ValueError("Expected string arm keys")
    if select_reference:
        ranks = ranks.filter(pl.col("arm") == arm)
    elif ranks.filter((pl.col("arm") != arm).fill_null(True)).height:
        raise ValueError("Output ranking arm differs from the declared arm")
    return ranks.select(*_RANK_FIELDS)


def _validate_lists(ranks, ranked_keys, official_leaves):
    score_type = ranks.schema["score"]
    if (ranks.schema["case_id"] != pl.String or ranks.schema["code"] != pl.String
            or not ranks.schema["rank"].is_integer() or not (score_type.is_integer() or score_type.is_float())):
        raise ValueError("Expected string case and code keys, integer ranks, and numeric scores")
    if ranks.filter(pl.any_horizontal(pl.all().is_null()) | ~pl.col("score").is_finite()
                    | ~pl.col("code").is_in(official_leaves)).height:
        raise ValueError("Expected complete rows with official leaf codes and finite scores")
    ranks = ranks.sort("case_id", "rank")
    by_case = {}
    for (case_id,), subset in ranks.partition_by("case_id", as_dict=True).items():
        codes = set(subset["code"])
        if len(codes) != _INPUT_DEPTH or subset["rank"].to_list() != list(range(1, _INPUT_DEPTH + 1)):
            raise ValueError("Expected 20 unique leaves with contiguous ranks from 1 to 20")
        by_case[case_id] = codes
    if set(by_case) != ranked_keys:
        raise ValueError("Shortlist rows must cover exactly the cases with ranked status")
    return ranks, by_case


def _digest(inputs, status, arm, candidate_digest, scorer_digest):
    content = {
        "rankings": inputs.rows(),
        "status": status.rows(),
        "arm": arm,
        "candidate_digest": candidate_digest,
        "scorer_digest": scorer_digest,
    }
    return sha256(json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _require_identifiers(*values):
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Expected nonblank arm and provenance identifiers")


def take_candidates(
    ranked: RankBatch, manifest: CandidateManifest, *, arm: str, scorer_digest: str,
) -> CandidateLists:
    """Take a reference arm's first 20 codes without changing ranks or scores."""
    _require_identifiers(arm, manifest.digest, scorer_digest)
    status, _, ranked_keys = _statuses(ranked.query_status)
    reference = _rank_fields(ranked.rankings, arm=arm, select_reference=True)
    if (not reference.schema["rank"].is_integer() or reference["rank"].null_count()
            or set(reference["case_id"].unique()) != ranked_keys):
        raise ValueError("Reference rankings must cover exactly the cases with ranked status")
    inputs, _ = _validate_lists(reference.filter(pl.col("rank") <= _INPUT_DEPTH), ranked_keys, manifest.leaf_codes)
    digest = _digest(inputs, status, arm, manifest.digest, scorer_digest)
    return CandidateLists(inputs, status, arm, manifest.digest, scorer_digest, digest)


def _validate_arm(arm, keys, manifest, leaves):
    candidates = arm.candidates
    _require_identifiers(arm.arm, candidates.arm, candidates.candidate_digest, candidates.scorer_digest)
    status, input_keys, input_ranked = _statuses(candidates.query_status)
    _, output_keys, output_ranked = _statuses(arm.ranked.query_status)
    if input_keys != keys or output_keys != keys:
        raise ValueError("Input and output status must cover the exact eligible case universe")
    inputs, input_codes = _validate_lists(_select(candidates.inputs, _RANK_FIELDS), input_ranked, leaves)
    if candidates.candidate_digest != manifest.digest or candidates.digest != _digest(
        inputs, status, candidates.arm, candidates.candidate_digest, candidates.scorer_digest,
    ):
        raise ValueError("Candidate shortlist or provenance differs from its pin")
    outputs, output_codes = _validate_lists(
        _rank_fields(arm.ranked.rankings, arm=arm.arm), output_ranked, leaves,
    )
    if any(input_codes.get(case_id) != codes for case_id, codes in output_codes.items()):
        raise ValueError("Output must be a permutation of each case's pinned shortlist")
    return inputs.with_columns(pl.lit(arm.arm).alias("arm")), outputs.with_columns(pl.lit(arm.arm).alias("arm"))


def score_shortlists(
    arms: Sequence[BoundedArm], cases: pl.DataFrame, manifest: CandidateManifest, *,
    track: Literal["filed", "adjudicated"], actions: pl.DataFrame,
) -> PanelScores:
    """Score bounded output while retaining original input hits and failed cases.

    A scorer failure with an acceptable input records a ranking miss. A filed
    outcome uses shortlist ranks for its diagnostic, independent of the display action.
    """
    if track not in ("filed", "adjudicated"):
        raise ValueError("Invalid scorecard track")
    arm_names = tuple(arm.arm for arm in arms)
    if not arm_names or len(set(arm_names)) != len(arm_names):
        raise ValueError("Expected one or more unique bounded arms")
    levels, paths = _hierarchy(manifest)
    indexed = _labels_and_weights(cases, track, levels)
    keys, leaves = set(indexed), manifest.leaf_codes
    inputs, outputs = zip(*(_validate_arm(arm, keys, manifest, leaves) for arm in arms), strict=True)
    rank_columns = ("case_id", "arm", "code", "rank")
    top, best = _rank_hits(pl.concat([rank.select(*rank_columns) for rank in outputs], how="vertical_relaxed"),
                           indexed)
    _, input_best = _rank_hits(pl.concat([rank.select(*rank_columns) for rank in inputs], how="vertical_relaxed"),
                               indexed)
    return _score_rankings(
        indexed, levels, paths, top, best, actions, arm_names, track, _INPUT_DEPTH, _DISPLAY_DEPTH, input_best,
    )
