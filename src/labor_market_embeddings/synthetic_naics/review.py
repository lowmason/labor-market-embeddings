"""Deterministic blind review sampling and two independently ordered exports."""

import hashlib
import json
import math
from collections import Counter, defaultdict

import polars as pl

from .screen import comparison_receipt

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


JUDGMENT_FIELDS = {
    "review_id",
    "reviewer_id",
    "review_pass",
    "assigned_code",
    "rationale",
    "reference_locator",
}
RESOLUTION_FIELDS = {"review_id", "assigned_code", "rationale", "resolver_id"}
ACTIVITY_FIELDS = {
    "code",
    "confirmed_activity_ids",
    "scope_exception",
    "rationale",
    "review_ids",
}


def _indexed(frame, field, columns, expected):
    if set(frame.columns) != columns:
        raise ValueError(f"Expected columns {sorted(columns)}")
    rows = {row[field]: row for row in frame.iter_rows(named=True)}
    missing = expected - rows.keys()
    foreign = rows.keys() - expected
    duplicates = frame.filter(pl.col(field).is_duplicated())[field].to_list()
    if missing or foreign or duplicates:
        raise ValueError(
            f"Invalid {field}: missing {sorted(missing)}, foreign {list(foreign)}, duplicated {duplicates}"
        )
    return rows


def _assignment(row, config):
    code = row["assigned_code"] or None
    if code is not None and (
        code not in config["reference_codes"]
        or len(code) != 6
        or not code.isascii()
        or not code.isdigit()
    ):
        raise ValueError(f"Unknown assigned code for {row['review_id']}: {code}")
    if not (row["rationale"] or "").strip():
        raise ValueError(f"Missing rationale for {row['review_id']}")
    return code


def reconcile(sample, judgments, resolutions, config):
    """Validate blind passes and adjudications without consulting intended labels."""
    second = dict(
        sample.filter(pl.col("needs_second_review"))
        .select("review_id", "second_review_id")
        .iter_rows()
    )
    primary_ids = set(sample["review_id"])
    secondary_ids = set(second.values())
    if (
        len(primary_ids) != sample.height
        or len(secondary_ids) != len(second)
        or primary_ids & secondary_ids
    ):
        raise ValueError("Invalid review key namespaces")
    rows = _indexed(
        judgments, "review_id", JUDGMENT_FIELDS, primary_ids | secondary_ids
    )
    assigned = {}
    identities = {"primary": set(), "secondary": set()}
    for rid, row in rows.items():
        phase = "primary" if rid in primary_ids else "secondary"
        reviewer = (row["reviewer_id"] or "").strip().casefold()
        if (
            phase != row["review_pass"]
            or not reviewer
            or row["reference_locator"] not in config["reference_locators"]
        ):
            raise ValueError(f"Invalid pass, reviewer or reference for {rid}")
        identities[phase].add(reviewer)
        assigned[rid] = _assignment(row, config)
    if identities["primary"] & identities["secondary"]:
        raise ValueError("Passes require independent reviewer identities")
    disagreements = {
        rid for rid, sid in second.items() if assigned[rid] != assigned[sid]
    }
    decisions = _indexed(resolutions, "review_id", RESOLUTION_FIELDS, disagreements)
    for rid, row in decisions.items():
        if not (row["resolver_id"] or "").strip():
            raise ValueError(f"Missing resolver for {rid}")
        assigned[rid] = _assignment(row, config)
    return {rid: assigned[rid] for rid in primary_ids}


def _rate(rows, threshold):
    exact = sum(row["outcome"] == "exact" for row in rows)
    return {
        "exact": exact,
        "reviewed": len(rows),
        "passes": bool(rows) and 100 * exact >= threshold * len(rows),
    }


def _json_list(raw):
    values = json.loads(raw) if isinstance(raw, str) else raw
    if (
        not isinstance(values, list)
        or any(not isinstance(v, str) for v in values)
        or len(values) != len(set(values))
    ):
        raise ValueError("Expected a list of distinct string IDs")
    return values


def _diversity(checks, cohort, reviewed):
    records = _indexed(checks, "code", ACTIVITY_FIELDS, set(cohort))
    diversity = {}
    for code, row in records.items():
        activities = _json_list(row["confirmed_activity_ids"])
        ids = _json_list(row["review_ids"])
        evidence = {
            r["review_id"]: r["activity_id"]
            for r in reviewed
            if r["code"] == code and r["outcome"] == "exact"
        }
        if (
            not set(ids) <= evidence.keys()
            or set(activities) != {evidence[rid] for rid in ids}
            or not set(activities) <= cohort[code]["activities"].keys()
            or not (row["rationale"] or "").strip()
        ):
            raise ValueError(f"Unsubstantiated activity evidence for {code}")
        exception = row["scope_exception"] or ""
        if exception and exception != cohort[code].get("scope_exception"):
            raise ValueError(f"Unverified scope exception for {code}")
        diversity[code] = {
            **row,
            "confirmed_activity_ids": activities,
            "review_ids": ids,
            "passes": len(activities) >= 2 or bool(activities and exception),
        }
    return diversity


def yield_counts(rows):
    reasons = Counter(reason for row in rows for reason in row["rejection_reasons"])
    return {
        "attempted": len(rows),
        "generated": sum(r["response_status"] == "generated" for r in rows),
        "eligible": sum(r["mechanically_eligible"] for r in rows),
        "rejection_reasons": dict(reasons),
    }


def grouped_yield(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[
            (row["origin_attempt"], row["active"], row["code"], row["format"])
        ].append(row)
    return [
        dict(origin_attempt=a, active=active, code=c, format=f, **yield_counts(group))
        for (a, active, c, f), group in sorted(groups.items())
    ]


def score_review(
    sample: pl.DataFrame,
    judgments: pl.DataFrame,
    resolutions: pl.DataFrame,
    screened: pl.DataFrame,
    config: dict,
    *,
    comparison: dict | None,
    activity_checks: pl.DataFrame,
) -> dict:
    """Score a complete frozen pilot using the authenticated reference projection."""
    assigned = reconcile(sample, judgments, resolutions, config)
    history = screened.to_dicts()
    active = [r for r in history if r["active"]]
    cohort = config["cohort"]
    if len(cohort) != 24 or Counter(r["code"] for r in active) != Counter(
        dict.fromkeys(cohort, 25)
    ):
        raise ValueError("Expected 24 codes with 25 active slots each")
    eligible = {r["example_id"]: r for r in active if r["mechanically_eligible"]}
    reviewed = []
    pairs = Counter()
    for item in sample.iter_rows(named=True):
        eid, rid = item["example_id"], item["review_id"]
        if eid not in eligible:
            raise ValueError(f"Ineligible review example {rid}")
        row = eligible[eid]
        code = assigned[rid]
        outcome = (
            "exact"
            if code == row["code"]
            else "different_code"
            if code
            else "broader_ambiguous"
        )
        reviewed.append(
            dict(
                row,
                review_id=rid,
                outcome=outcome,
                assigned_code=code,
                needs_second_review=item["needs_second_review"],
            )
        )
        if outcome == "different_code":
            pairs[tuple(sorted((row["code"], code)))] += 1
    by_format = {
        fmt: _rate([r for r in reviewed if r["format"] == fmt], 80) for fmt in FORMATS
    }
    overall = _rate(reviewed, 90)
    diversity = _diversity(activity_checks, cohort, reviewed)
    estimates = {}
    for code in cohort:
        group = [r for r in reviewed if r["code"] == code]
        if (
            len(group) != 6
            or len({r["example_id"] for r in group}) != 6
            or {r["format"] for r in group} != set(FORMATS)
            or any(
                not r["needs_second_review"]
                for r in group
                if r["format"] == "close_code"
            )
            or not any(
                r["needs_second_review"] for r in group if r["format"] != "close_code"
            )
        ):
            raise ValueError(f"Invalid six-item review coverage for {code}")
        counts = yield_counts([r for r in active if r["code"] == code])
        exact = _rate(group, 90)["exact"]
        product = counts["eligible"] * exact
        estimates[code] = dict(
            **counts,
            reviewed=len(group),
            exact=exact,
            screening_shortfall=25 - counts["eligible"],
            estimated_candidates_for_25=math.ceil(
                25 * counts["attempted"] * len(group) / product
            )
            if product
            else None,
        )
    roles = config["sources"]["index_roles"]
    receipt = comparison_receipt(
        screened,
        {k: roles["counts"][k] for k in ("validation", "test")},
        comparison,
        role_table_sha256=roles["sha256"],
    )
    confusion = [
        {
            "codes": list(pair),
            "count": n,
            "distinguishing_facts": sorted(
                {
                    contrast["distinguishing_fact"]
                    for code in pair
                    for contrast in cohort.get(code, {}).get("contrasts", [])
                    if contrast["alternative_code"] in pair
                }
            ),
            "review_ids": sorted(
                r["review_id"]
                for r in reviewed
                if r["outcome"] == "different_code"
                and tuple(sorted((r["code"], r["assigned_code"]))) == pair
            ),
            "corrective_action": "Revise the affected boundary and independently review a fresh sample.",
        }
        for pair, n in sorted(pairs.items())
        if n >= 2
    ]
    passes = (
        overall["passes"]
        and all(v["passes"] for v in by_format.values())
        and not confusion
        and all(v["passes"] for v in diversity.values())
        and len(eligible) >= 480
    )
    inventory = {r["example_id"]: r["outcome"] for r in reviewed}
    return {
        "decision": "scale" if passes else "revise",
        "overall": overall,
        "by_format": by_format,
        "recurring_confusion": confusion,
        "review_results": [
            {
                k: r[k]
                for k in (
                    "review_id",
                    "example_id",
                    "code",
                    "format",
                    "assigned_code",
                    "outcome",
                    "needs_second_review",
                )
            }
            for r in reviewed
        ],
        "outcomes": dict(Counter(inventory.values())),
        "exact_example_ids": sorted(e for e, o in inventory.items() if o == "exact"),
        "second_reviewed_exact": sum(
            r["needs_second_review"] and r["outcome"] == "exact" for r in reviewed
        ),
        "unreviewed_eligible": len(eligible) - len(reviewed),
        "diversity": diversity,
        "estimates": estimates,
        "yield": {
            "active": yield_counts(active),
            "by_attempt_code_format": grouped_yield(history),
        },
        "comparison": receipt,
        "fitting_clearance": "pending"
        if receipt["status"] == "unavailable"
        else "blocked"
        if receipt["status"] == "issue"
        else "index_clear_other_checks_pending",
    }


def confusion_followup(prior, current):
    """Record disposition only after a fresh exact-label review of affected codes."""
    recurring = {tuple(r["codes"]) for r in current["recurring_confusion"]}
    findings = []
    for row in prior:
        codes = row["codes"]
        affected = [r for r in current["review_results"] if r["code"] in codes]
        if tuple(codes) in recurring:
            status = "recurring"
        elif (
            _rate(affected, 90)["passes"]
            and all(
                _rate([r for r in affected if r["format"] == fmt], 80)["passes"]
                for fmt in FORMATS
            )
            and all(
                current["diversity"][c]["passes"]
                for c in codes
                if c in current["diversity"]
            )
        ):
            status = "resolved"
        else:
            status = "requires_review"
        findings.append({**row, "status": status})
    return findings
