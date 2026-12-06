import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics.screen import (
    comparison_receipt,
    screen_candidates,
)


def test_screen_reasons_and_cross_attempt_collision():
    refs = pl.DataFrame(
        {
            "code": ["111111", "222222"],
            "kind": ["definition", "title"],
            "text": ["ab cd ef gh i. Other sentence.", "other title"],
            "locator": ["d", "t"],
        }
    )
    descriptions = [
        "ab cd ef gh i j",
        "ab cd ef gh i jk",
        "OTHER TITLE!",
        "...",
        None,
        "same phrase",
        "Same phrase!",
        "collision",
        "collision",
        "invalid",
        "unique",
    ]
    candidates = pl.DataFrame(
        {
            "example_id": list("abcdefghijk"),
            "description": descriptions,
            "code": ["111111"] * 8 + ["222222", "000000", "111111"],
            "response_status": ["generated"] * 4
            + ["generation_error"]
            + ["generated"] * 6,
            "active": [True] * 7 + [False] + [True] * 3,
        }
    )
    result = screen_candidates(candidates, refs).to_dicts()
    assert [r["example_id"] for r in result if r["mechanically_eligible"]] == [
        "b",
        "f",
        "k",
    ]
    assert result[0]["match_type"] == "near" and result[0]["match_locator"] == "d"
    assert result[2]["match_type"] == "exact"
    for index, reason in [
        (3, "empty_text"),
        (4, "generation_error"),
        (6, "same_code_duplicate"),
        (7, "cross_code_collision"),
        (8, "cross_code_collision"),
        (9, "invalid_code"),
    ]:
        assert reason in result[index]["rejection_reasons"]
    cleared = screen_candidates(candidates, refs, resolutions={"collision": "i"})
    assert cleared.filter(pl.col("example_id") == "i")["mechanically_eligible"].item()


def test_comparison_receipt_rejects_inapplicable_evidence():
    rows = pl.DataFrame(
        {
            "example_id": ["a"],
            "description": ["a phrase"],
            "active": [True],
            "mechanically_eligible": [True],
        }
    )
    pending = comparison_receipt(rows, {"validation": 3, "test": 4})
    assert pending["status"] == "unavailable"
    assert (
        pending["role_table_sha256"]
        == "05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a"
    )
    complete = dict(
        pending,
        status="clear",
        role_counts={"validation": 3, "test": 4},
        match_counts={
            k: {"exact": 0, "near_duplicate": 0} for k in ("validation", "test")
        },
    )
    assert comparison_receipt(rows, complete["role_counts"], complete) == complete
    for change in (
        {"candidate_sha256": "wrong"},
        {"role_counts": {"test": 4}},
        {"method_revision": "other"},
        {"role_table_sha256": "other"},
        {"match_counts": {}},
        {"example": "secret"},
    ):
        with pytest.raises(ValueError):
            comparison_receipt(rows, complete["role_counts"], complete | change)


def test_comparison_preserves_counts_for_upstream_match_and_zero_split():
    rows = pl.DataFrame(
        {
            "example_id": ["b", "a", "c"],
            "description": ["b", "a", "c"],
            "active": [True, True, False],
            "mechanically_eligible": [True, False, False],
        }
    )
    counts = {"validation": 3, "test": 4}
    template = comparison_receipt(rows, counts)
    assert template["candidate_count"] == 1
    assert (
        template["candidate_sha256"]
        == comparison_receipt(rows[:1], counts)["candidate_sha256"]
    )
    split_matches = {
        "validation": {"exact": 0, "near_duplicate": 2},
        "test": {"exact": 0, "near_duplicate": 0},
    }
    issue = template | {
        "status": "issue",
        "role_counts": counts,
        "match_counts": split_matches,
    }
    assert comparison_receipt(rows, counts, issue) == issue
    for bad in (
        {"status": "clear"},
        {"role_counts": {"validation": True, "test": 4}},
        {"match_counts": {"validation": {"exact": 2}, "test": split_matches["test"]}},
    ):
        with pytest.raises(ValueError):
            comparison_receipt(rows, counts, issue | bad)


def test_active_same_code_and_eligible_representative():
    refs = pl.DataFrame(
        {
            "code": ["111111"],
            "kind": ["index"],
            "text": ["eligible phrase"],
            "locator": ["r"],
        }
    )
    rows = pl.DataFrame(
        {
            "example_id": list("abcde"),
            "code": ["111111"] * 5,
            "response_status": [
                "generated",
                "generation_error",
                "generated",
                "generated",
                "generated",
            ],
            "description": [
                "Novel  words!",
                "novel words",
                "NOVEL WORDS",
                "novel words",
                "Unrelated text. Eligible phrase!",
            ],
            "active": [False, True, True, True, True],
        }
    )
    scored = screen_candidates(rows.reverse(), refs).sort("example_id")
    assert scored.filter(pl.col("mechanically_eligible"))["example_id"].to_list() == [
        "c"
    ]
    assert scored["match_locator"][-1] == "r"
    from labor_market_embeddings.synthetic_naics.screen import normalize

    assert normalize("ABC_K_9") == "abc 9"


def test_collision_resolution_requires_group_membership_and_rationale(tmp_path):
    from labor_market_embeddings.synthetic_naics.cli import _resolutions

    path = tmp_path / "decisions.csv"
    path.write_text(
        "normalized_text,selected_example_id,rationale\nsame,,exclude both\n"
    )
    assert _resolutions(path)[0] == {"same": None}
    for text in ("same,,\n", "Same,id,reason\n", "same,id,reason\nsame,,exclude\n"):
        path.write_text("normalized_text,selected_example_id,rationale\n" + text)
        with pytest.raises(ValueError):
            _resolutions(path)
    refs = pl.DataFrame(
        {
            "code": ["111111", "222222"],
            "kind": ["title"] * 2,
            "text": ["a", "b"],
            "locator": ["a", "b"],
        }
    )
    rows = pl.DataFrame(
        {
            "example_id": ["old", "new"],
            "code": ["111111", "222222"],
            "description": ["same", "same"],
            "response_status": ["generated"] * 2,
            "active": [False, True],
        }
    )
    assert not screen_candidates(rows, refs, resolutions={"same": None})[
        "mechanically_eligible"
    ].any()
    for invalid in ({"same": "old"}, {"foreign": "new"}):
        with pytest.raises(ValueError):
            screen_candidates(rows, refs, resolutions=invalid)


def test_eight_of_nine_is_below_threshold_even_with_shared_prefix():
    refs = pl.DataFrame(
        {
            "code": ["111111"],
            "kind": ["title"],
            "text": ["a b c d e f g h i"],
            "locator": ["r"],
        }
    )
    candidate = pl.DataFrame(
        {
            "code": ["111111"],
            "example_id": ["x"],
            "description": ["a b c d e f g h"],
            "response_status": ["generated"],
        }
    )
    assert screen_candidates(candidate, refs)["mechanically_eligible"].item()


def test_comparison_rejects_partial_or_substituted_role_coverage():
    rows = pl.DataFrame(
        {
            "example_id": ["x"],
            "description": ["sample"],
            "active": [True],
            "mechanically_eligible": [True],
        }
    )
    coverage = {"validation": 3, "test": 4}
    for checked in ({"validation": 3}, {"validation": 2, "test": 4}):
        evidence = comparison_receipt(rows, coverage) | {
            "status": "clear",
            "role_counts": checked,
            "match_counts": {k: {"exact": 0, "near_duplicate": 0} for k in checked},
        }
        with pytest.raises(ValueError):
            comparison_receipt(rows, coverage, evidence)
