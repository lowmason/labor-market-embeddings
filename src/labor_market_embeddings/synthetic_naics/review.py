"""Deterministic blind review sampling and two independently ordered exports."""

import hashlib
import json

import polars as pl

FORMATS = ("short_phrase", "compact_description", "owner_style", "close_code")
REVIEW_SEED = 20221205


def _rank(seed, purpose, example_id):
    return hashlib.sha256(json.dumps([seed, purpose, example_id]).encode()).hexdigest()


def draw_review_sample(
    screened: pl.DataFrame, *, seed: int, prior_reviewed_texts: set[str]
) -> pl.DataFrame:
    active = (
        screened.filter(pl.col("active")) if "active" in screened.columns else screened
    )
    key = []
    for group in active.sort("code").partition_by("code"):
        code = group["code"][0]
        pool = [
            r
            for r in group.iter_rows(named=True)
            if r["mechanically_eligible"]
            and r["normalized_text"] not in prior_reviewed_texts
        ]
        selected = []
        activities = set()
        for fmt in (*FORMATS, None, None):
            options = [r for r in pool if fmt is None or r["format"] == fmt]
            if not options:
                if fmt is None:
                    raise ValueError(
                        f"{code}: {len(selected)} eligible examples, 6 required"
                    )
                raise ValueError(f"{code}: missing {fmt}")
            row = min(
                options,
                key=lambda r: (
                    r["activity_id"] in activities,
                    _rank(seed, "selection", r["example_id"]),
                ),
            )
            pool.remove(row)
            selected.append(row)
            activities.add(row["activity_id"])
        nonclose = min(
            (r for r in selected if r["format"] != "close_code"),
            key=lambda r: _rank(seed, "second subset", r["example_id"]),
        )
        for row in selected:
            eid = row["example_id"]
            second = row["format"] == "close_code" or row == nonclose
            key.append(
                {
                    "review_id": _rank(seed, "primary id", eid),
                    "example_id": eid,
                    "needs_second_review": second,
                    "second_review_id": _rank(seed, "second id", eid)
                    if second
                    else None,
                }
            )
    return pl.DataFrame(key).sort("review_id")


def packets(key, screened, *, seed):
    joined = key.join(
        screened.select("example_id", "description"), on="example_id", validate="1:1"
    )
    result = []
    for field in ("review_id", "second_review_id"):
        included = joined.filter(pl.col(field).is_not_null())
        ranks = [_rank(seed, field + " order", eid) for eid in included["example_id"]]
        result.append(
            included.with_columns(pl.Series("order", ranks))
            .sort("order")
            .select(pl.col(field).alias("review_id"), "description")
        )
    return tuple(result)
