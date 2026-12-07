import polars as pl
import pytest


def _paired_frames():
    screen = pl.DataFrame(
        {
            "example_id": ["first", "second", "third"],
            "active": [True, True, False],
            "mechanically_eligible": [True, True, False],
            "normalized_text": ["wood doors", "steel gates", "timber sash"],
        }
    )
    corpus = pl.DataFrame({"example_id": ["first"]})
    return screen, corpus


def test_projection_retains_every_attempt_and_deactivates_nonsurvivors():
    from labor_market_embeddings.synthetic_naics.scale_wave9_opening import (
        _survivor_screen,
    )

    original, corpus = _paired_frames()
    screened = _survivor_screen(original, corpus)
    assert screened["active"].to_list() == [True, False, False]
    assert screened.drop("active").equals(original.drop("active"))


@pytest.mark.parametrize("unknown", ["third", "foreign"])
def test_projection_rejects_unavailable_prior_survivor(unknown):
    from labor_market_embeddings.synthetic_naics.scale_wave9_opening import (
        _survivor_screen,
    )

    original, _ = _paired_frames()
    with pytest.raises(ValueError, match="prior survivor"):
        _survivor_screen(original, pl.DataFrame({"example_id": [unknown]}))


def test_projected_activity_evidence_uses_only_active_exact_reviews():
    from labor_market_embeddings.synthetic_naics.scale_wave9_opening import (
        _project_activities,
    )

    audit = {
        "code": "321911",
        "auditor_id": "source-auditor",
        "activity_sha256": "a" * 64,
        "scope_exception": None,
        "diversity_verified": True,
        "review_ids": ["old-a", "live-b", "live-c"],
        "rejected_review_ids": ["old-d"],
        "boundary_review_ids": ["old-a", "live-c"],
        "confirmed_activity_ids": ["a", "b", "c"],
    }
    corpus = pl.DataFrame(
        {"example_id": ["first", "second"], "code": ["321911", "321911"]}
    )
    reviewed = {
        "first": {"review_id": "live-b", "activity_id": "b"},
        "second": {"review_id": "live-c", "activity_id": "c"},
    }
    result = _project_activities(pl.DataFrame([audit]), corpus, reviewed).row(
        0, named=True
    )
    assert result == {
        **audit,
        "confirmed_activity_ids": ["b", "c"],
        "review_ids": ["live-b", "live-c"],
        "rejected_review_ids": [],
        "boundary_review_ids": ["live-c"],
    }
    with pytest.raises(ValueError, match="activity"):
        _project_activities(pl.DataFrame([audit]), corpus.head(1), reviewed)
