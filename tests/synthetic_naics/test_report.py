import json
from collections import defaultdict

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics.review import FORMATS, score_review

JUDGMENT = [
    "review_id",
    "reviewer_id",
    "review_pass",
    "assigned_code",
    "rationale",
    "reference_locator",
]
RESOLUTION = ["review_id", "assigned_code", "rationale", "resolver_id"]
ACTIVITY = [
    "code",
    "confirmed_activity_ids",
    "scope_exception",
    "rationale",
    "review_ids",
]


def inputs():
    key, candidates, judgments, checks = [], [], [], []
    codes = [str(111111 + i) for i in range(24)]
    formats = [f for f, n in zip(FORMATS, (8, 9, 5, 3), strict=True) for _ in range(n)]
    for code in codes:
        seen = defaultdict(list)
        for i, fmt in enumerate(formats):
            eid = f"{code}-{i}"
            activity = f"a{i % 2}"
            candidates.append(
                {
                    "code": code,
                    "example_id": eid,
                    "format": fmt,
                    "activity_id": activity,
                    "description": eid,
                    "response_status": "generated",
                    "mechanically_eligible": True,
                    "rejection_reasons": [],
                    "active": True,
                    "origin_attempt": 1,
                }
            )
            if i not in (0, 1, 8, 9, 17, 22):
                continue
            rid = "p" + eid
            seen[activity].append(rid)
            second = i in (0, 22)
            key.append(
                {
                    "review_id": rid,
                    "example_id": eid,
                    "needs_second_review": second,
                    "second_review_id": "s" + eid if second else None,
                }
            )
            judgments.append((rid, "Alice", "primary", code, "supports activity", code))
            if second:
                judgments.append(
                    ("s" + eid, "Bob", "secondary", code, "supports activity", code)
                )
        checks.append(
            (
                code,
                json.dumps(list(seen)),
                "",
                "Distinct activities confirmed.",
                json.dumps([v[0] for v in seen.values()]),
            )
        )
    config = {
        "cohort": {c: {"activities": {"a0": "first", "a1": "second"}} for c in codes},
        "reference_codes": set(codes + ["999991"]),
        "reference_locators": set(codes),
        "sources": {
            "index_roles": {"sha256": "abc", "counts": {"test": 2, "validation": 3}}
        },
    }
    return [
        pl.DataFrame(key),
        pl.DataFrame(judgments, schema=JUDGMENT, orient="row"),
        pl.DataFrame(schema=dict.fromkeys(RESOLUTION, pl.String)),
        pl.DataFrame(candidates),
        config,
        pl.DataFrame(checks, schema=ACTIVITY, orient="row"),
    ]


def score(data, comparison=None):
    return score_review(*data[:5], comparison=comparison, activity_checks=data[5])


def assign(data, ids, code):
    data[1] = data[1].with_columns(
        pl.when(pl.col("review_id").str.slice(1).is_in(ids))
        .then(pl.lit(code))
        .otherwise(pl.col("assigned_code"))
        .alias("assigned_code")
    )


def test_decision_keeps_every_reviewed_row_in_denominator():
    data = inputs()
    ids = [
        f"{111111 + i}-{slot}" for i, slot in enumerate([8, 17, 22, 9, 1, 8, 17] * 2)
    ]
    # Preserve two exact linked activities per code by choosing alternative evidence.
    for i, eid in enumerate(ids):
        code, slot = eid.split("-")
        if slot == "1":
            data[5] = data[5].with_columns(
                pl.when(pl.col("code") == code)
                .then(pl.lit(json.dumps(["p" + code + "-0", "p" + code + "-9"])))
                .otherwise(pl.col("review_ids"))
                .alias("review_ids")
            )
    assign(data, ids, None)
    report = score(data)
    assert report["overall"] == {"exact": 130, "reviewed": 144, "passes": True}
    assert report["decision"] == "scale"
    assign(data, ["111131-8"], None)
    assert score(data)["overall"] == {"exact": 129, "reviewed": 144, "passes": False}


def test_report_requires_independent_complete_review():
    data = inputs()
    original = data[1]
    for bad in (
        original.slice(1),
        pl.concat([original, original.head(1)]),
        original.with_columns(pl.lit("Alice").alias("reviewer_id")),
        original.with_columns(pl.lit("foreign").alias("review_id")),
        original.with_columns(pl.lit("primary").alias("review_pass")),
        original.with_columns(pl.lit("888888").alias("assigned_code")),
        original.with_columns(pl.lit("absent").alias("reference_locator")),
    ):
        data[1] = bad
        with pytest.raises(ValueError):
            score(data)
    data[1] = original.with_columns(
        pl.when(pl.col("review_id") == "s111111-0")
        .then(pl.lit("999991"))
        .otherwise(pl.col("assigned_code"))
        .alias("assigned_code")
    )
    with pytest.raises(ValueError, match="p111111-0"):
        score(data)
    data[2] = pl.DataFrame(
        [("p111111-0", "111111", "Reviewed definition", "Chris")],
        schema=RESOLUTION,
        orient="row",
    )
    assert score(data)["overall"]["exact"] == 144


def test_pass_requires_coverage_confusion_resolution_and_yield():
    data = inputs()
    report = score(data)
    assert report["decision"] == "scale" and report["fitting_clearance"] == "pending"
    assert report["estimates"]["111111"]["estimated_candidates_for_25"] == 25
    with pytest.raises(ValueError, match="comparison"):
        score(data, dict(report["comparison"], candidate_sha256="stale"))
    assign(data, ["111111-8"], "111112")
    assign(data, ["111112-8"], "111111")
    assert score(data)["recurring_confusion"][0]["count"] == 2
    assert score(data)["decision"] == "revise"
    data = inputs()
    data[5] = data[5].with_columns(
        pl.lit('["a0"]').alias("confirmed_activity_ids"),
        (pl.lit('["p') + pl.col("code") + pl.lit('-0"]')).alias("review_ids"),
    )
    assert score(data)["decision"] == "revise"
    data = inputs()
    chosen = data[0]["example_id"]
    others = (
        data[3]
        .filter(~pl.col("example_id").is_in(chosen.to_list()))["example_id"]
        .to_list()
    )
    for n, expected in ((120, "scale"), (121, "revise")):
        data[3] = data[3].with_columns(
            (~pl.col("example_id").is_in(others[:n])).alias("mechanically_eligible")
        )
        assert score(data)["decision"] == expected


def test_format_boundary_is_inclusive_independent_of_overall():
    data = inputs()
    # Exchange one of the last code's two compact descriptions for a second close item.
    data[0] = data[0].with_columns(
        pl.when(pl.col("example_id") == "111134-8")
        .then(pl.lit("111134-23"))
        .otherwise(pl.col("example_id"))
        .alias("example_id"),
        pl.when(pl.col("review_id") == "p111134-8")
        .then(pl.lit("s111134-23"))
        .otherwise(pl.col("second_review_id"))
        .alias("second_review_id"),
        (pl.col("needs_second_review") | (pl.col("review_id") == "p111134-8")).alias(
            "needs_second_review"
        ),
    )
    data[1] = pl.concat(
        [
            data[1],
            pl.DataFrame(
                [
                    (
                        "s111134-23",
                        "Bob",
                        "secondary",
                        "111134",
                        "supports activity",
                        "111134",
                    )
                ],
                schema=JUDGMENT,
                orient="row",
            ),
        ]
    )
    assign(data, [f"{c}-22" for c in range(111111, 111116)], None)
    report = score(data)
    assert report["by_format"]["close_code"] == {
        "exact": 20,
        "reviewed": 25,
        "passes": True,
    }
    assert report["decision"] == "scale"
    assign(data, ["111116-22"], None)
    report = score(data)
    assert report["overall"]["passes"] and report["decision"] == "revise"


def test_activity_evidence_and_inventory():
    data = inputs()
    original = data[5]
    without_two = original.with_columns(
        pl.when(pl.col("code") == "111111")
        .then(pl.lit('["a0"]'))
        .otherwise(pl.col("confirmed_activity_ids"))
        .alias("confirmed_activity_ids"),
        pl.when(pl.col("code") == "111111")
        .then(pl.lit('["p111111-0"]'))
        .otherwise(pl.col("review_ids"))
        .alias("review_ids"),
        pl.when(pl.col("code") == "111111")
        .then(pl.lit("Joint activity only"))
        .otherwise(pl.col("scope_exception"))
        .alias("scope_exception"),
    )
    data[5] = without_two
    with pytest.raises(ValueError, match="scope exception"):
        score(data)
    data[4]["cohort"]["111111"]["scope_exception"] = "Joint activity only"
    assert score(data)["decision"] == "scale"
    for invalid in ('["p111112-0"]', '["p111111-1"]', '["invented"]'):
        data[5] = without_two.with_columns(
            pl.when(pl.col("code") == "111111")
            .then(pl.lit(invalid))
            .otherwise(pl.col("review_ids"))
            .alias("review_ids")
        )
        with pytest.raises(ValueError, match="evidence"):
            score(data)
    data[5] = original
    assign(data, ["111111-8"], "999991")
    assign(data, ["111111-9"], None)
    report = score(data)
    assert report["unreviewed_eligible"] == 456
    assert report["second_reviewed_exact"] == 48
    assert report["outcomes"] == {
        "exact": 142,
        "broader_ambiguous": 1,
        "different_code": 1,
    }
    assert report["estimates"]["111111"]["estimated_candidates_for_25"] == 38
    assert len(report["exact_example_ids"]) == 142
    evidence = dict(
        report["comparison"],
        status="clear",
        role_counts={"validation": 3, "test": 2},
        match_counts={
            k: {"exact": 0, "near_duplicate": 0} for k in ("validation", "test")
        },
    )
    assert (
        score(data, evidence)["fitting_clearance"] == "index_clear_other_checks_pending"
    )
    evidence["match_counts"]["test"]["exact"] = 1
    evidence["status"] = "issue"
    assert score(data, evidence)["fitting_clearance"] == "blocked"


def test_fresh_review_records_earlier_confusion_disposition():
    from labor_market_embeddings.synthetic_naics.review import confusion_followup

    data = inputs()
    prior = {"codes": ["111111", "111112"], "count": 2}
    clean = score(data)
    assert confusion_followup([prior], clean)[0]["status"] == "resolved"
    assign(data, ["111111-8"], None)
    assert confusion_followup([prior], score(data))[0]["status"] == "requires_review"
    assign(data, ["111111-8", "111111-9"], "111112")
    assert confusion_followup([prior], score(data))[0]["status"] == "recurring"
    assign(data, ["111111-8", "111111-9"], None)
    assert confusion_followup([prior], score(data))[0]["status"] == "requires_review"


def test_ledger_accounts_for_failed_generation_history_and_unavailable_estimates():
    data = inputs()
    inactive = (
        data[3]
        .head(1)
        .with_columns(
            pl.lit(False).alias("active"),
            pl.lit(False).alias("mechanically_eligible"),
            pl.lit("history").alias("example_id"),
            pl.lit("failed").alias("response_status"),
            pl.lit(["generation_error", "empty_text"]).alias("rejection_reasons"),
        )
    )
    data[3] = pl.concat([data[3], inactive], how="vertical_relaxed")
    code = "111111"
    ids = [
        r["example_id"] for r in data[0].to_dicts() if r["example_id"].startswith(code)
    ]
    assign(data, ids, None)
    data[5] = data[5].with_columns(
        [
            pl.when(pl.col("code") == code)
            .then(pl.lit("[]"))
            .otherwise(pl.col(field))
            .alias(field)
            for field in ("confirmed_activity_ids", "review_ids")
        ]
    )
    report = score(data)
    assert report["estimates"][code]["estimated_candidates_for_25"] is None
    history = [g for g in report["yield"]["by_attempt_code_format"] if not g["active"]]
    assert len(history) == 1
    assert (
        history[0]["attempted"],
        history[0]["generated"],
        history[0]["eligible"],
    ) == (1, 0, 0)
    assert history[0]["rejection_reasons"] == {"generation_error": 1, "empty_text": 1}
    assert report["yield"]["active"]["attempted"] == 600


def test_sample_and_activity_registry_must_be_complete():
    data = inputs()
    activities = data[5]
    for bad in (activities.slice(1), pl.concat([activities, activities.head(1)])):
        data[5] = bad
        with pytest.raises(ValueError, match="code"):
            score(data)
    data[5] = activities
    data[3] = data[3].slice(1)
    with pytest.raises(ValueError, match="25 active"):
        score(data)


def test_unrecognized_six_digit_single_pass_and_resolution():
    data = inputs()
    assign(data, ["111111-8"], "888888")
    with pytest.raises(ValueError, match="Unknown assigned code"):
        score(data)
    data = inputs()
    data[1] = data[1].with_columns(
        pl.when(pl.col("review_id") == "s111111-0")
        .then(pl.lit(None))
        .otherwise(pl.col("assigned_code"))
        .alias("assigned_code")
    )
    data[2] = pl.DataFrame(
        [("p111111-0", "888888", "outside code", "Chris")],
        schema=RESOLUTION,
        orient="row",
    )
    with pytest.raises(ValueError, match="Unknown assigned code"):
        score(data)
