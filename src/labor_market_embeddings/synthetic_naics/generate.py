"""Build frozen Census-grounded prompts and validate complete batch responses."""

import hashlib
import json
from collections import defaultdict

import polars as pl

FORMATS = (
    ("short_phrase", 8, "a concise activity phrase, often five words or fewer"),
    (
        "compact_description",
        9,
        "a compact directory entry naming concrete work or products",
    ),
    (
        "owner_style",
        5,
        "a natural sentence from an owner about the work, output, or customer",
    ),
    (
        "close_code",
        3,
        "a natural establishment description making the specified distinction clear",
    ),
)


def build_requests(
    references: pl.DataFrame,
    config: dict,
    *,
    pilot_id: str,
    attempt: int,
    slot_assignments: dict | None = None,
) -> pl.DataFrame:
    """Freeze 25 activity and format assignments for each cohort industry."""
    definitions = defaultdict(list)
    indexes = defaultdict(list)
    for row in references.iter_rows(named=True):
        if row["kind"] == "definition":
            definitions[row["code"]].append(row)
        elif row["kind"] == "index":
            indexes[row["code"]].append(row)

    cited = (
        {
            row["locator"]: row
            for group in (*definitions.values(), *indexes.values())
            for row in group
        }
        if slot_assignments is not None
        else {}
    )
    rows = []
    for code, plan in config["cohort"].items():
        activities = list(plan["activities"])
        if not definitions[code] or len(plan["contrasts"]) != 3:
            raise ValueError(f"Incomplete activity design for {code}")
        slot = 0
        for fmt, count, instruction in FORMATS:
            for offset in range(count):
                activity = activities[slot % len(activities)]
                slot += 1
                assignment = {}
                if slot_assignments is not None:
                    if (code, slot) not in slot_assignments:
                        continue
                    assignment = slot_assignments[code, slot]
                    activity = assignment.get("activity_id") or activity
                sources = list(definitions[code])
                if indexes[code]:
                    sources.append(indexes[code][(slot - 1) % len(indexes[code])])
                alternative = fact = None
                if fmt == "close_code":
                    contrast = assignment.get("contrast", plan["contrasts"][offset])
                    activity = contrast["activity_id"]
                    alternative = contrast["alternative_code"]
                    fact = contrast["distinguishing_fact"]
                    if (
                        alternative == code
                        or not definitions[alternative]
                        or not fact.strip()
                    ):
                        raise ValueError(f"Invalid contrast for {code}")
                    sources.extend(definitions[alternative])
                if slot_assignments is not None:
                    locators = list(plan["activity_locators"][activity])
                    if fmt == "close_code":
                        locators.extend(contrast["source_locators"])
                    present = {row["locator"] for row in sources}
                    sources.extend(
                        cited[loc]
                        for loc in dict.fromkeys(locators)
                        if loc not in present
                    )
                revision = plan.get("prompt_revision", config["prompt_revision"])
                prompt = (
                    f"Write {instruction}. Produce original wording for a plausible establishment. "
                    "Put only its description in the description field. Omit codes, labels, names, certifications, "
                    "explanations, and quoted reference wording. Keep the primary activity identifiable. "
                    "The index item is optional industry context. Follow the assigned activity.\n"
                    f"Assigned activity: {plan['activities'][activity]}.\n"
                )
                if fact:
                    prompt += f"Distinguish the intended activity from {alternative} using this fact: {fact}.\n"
                prompt += plan.get("prompt_guidance", "") + "\n"
                prompt += "\n".join(
                    f"{s['code']} {s['kind']}: {s['text']}" for s in sources
                )
                identity = json.dumps(
                    [pilot_id, attempt, code, fmt, slot], separators=(",", ":")
                )
                rows.append(
                    {
                        "example_id": hashlib.sha256(identity.encode()).hexdigest(),
                        "code": code,
                        "format": fmt,
                        "slot": slot,
                        "activity_id": activity,
                        "source_locators": [s["locator"] for s in sources],
                        "alternative_code": alternative,
                        "distinguishing_fact": fact,
                        "prompt_revision": revision,
                        "prompt": prompt,
                    }
                )
    return pl.DataFrame(rows, infer_schema_length=None)


def import_responses(
    requests: pl.DataFrame,
    responses: pl.DataFrame,
    *,
    model_version: str,
    generation_config: dict,
) -> pl.DataFrame:
    """Require one explicit result per frozen ID, preserving original request order."""
    required = {"example_id", "description", "response_status"}
    if not required <= set(responses.columns) <= required | {"diagnostic"}:
        raise ValueError("Invalid response columns")
    if not isinstance(generation_config, dict) or not model_version.strip():
        raise ValueError("Model version and generation settings are required")
    ids = responses["example_id"].to_list()
    if (
        len(ids) != requests.height
        or len(set(ids)) != len(ids)
        or set(ids) != set(requests["example_id"])
    ):
        raise ValueError("Responses must cover exactly the assigned IDs")
    if "diagnostic" not in responses.columns:
        responses = responses.with_columns(
            pl.lit(None, dtype=pl.String).alias("diagnostic")
        )
    for row in responses.iter_rows(named=True):
        status = row["response_status"]
        if status == "generation_error":
            if not isinstance(row["diagnostic"], str) or not row["diagnostic"].strip():
                raise ValueError("Generation errors require a diagnostic")
        elif status != "generated" or not isinstance(row["description"], str):
            raise ValueError("Invalid generated response or status")
    return requests.join(
        responses, on="example_id", maintain_order="left"
    ).with_columns(
        pl.lit(model_version).alias("model_version"),
        pl.lit(json.dumps(generation_config, sort_keys=True, allow_nan=False)).alias(
            "generation_config"
        ),
    )
