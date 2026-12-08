"""Assign detailed NAICS codes to waves and validate cited activity plans."""

from collections import Counter, defaultdict, deque

import polars as pl

from ..growth.naics import _DETAILED

_RANGED_SECTORS = {
    "31": "31-33",
    "32": "31-33",
    "33": "31-33",
    "44": "44-45",
    "45": "44-45",
    "48": "48-49",
    "49": "48-49",
}
_TRUCKING_GUIDANCE = "Short phrases for local freight must explicitly name a truck, trucking service, or tractor-trailer."
_SHORT_PHRASE_GUIDANCE = {
    "484110": _TRUCKING_GUIDANCE,
    "484220": _TRUCKING_GUIDANCE,
    "541120": (
        "Short phrases for a notarial office must indicate standalone, non-lawyer "
        "notarial work, such as witnessing signatures or authenticating documents."
    ),
}
_ACTIVITY_KINDS = {"definition", "index"}
_CLOSE_CONTRASTS = 3


def _support_priority(count: int) -> int:
    if count == 0:
        return 0
    if count <= 2:
        return 1
    return 2


def build_manifest(
    references: pl.DataFrame, pilot_codes: set[str], settings: dict
) -> pl.DataFrame:
    """Freeze waves by cycling through sectors with lower-support codes first."""
    definitions = set(references.filter(pl.col("kind") == "definition")["code"])
    if len(definitions) != settings["code_count"] or any(
        not isinstance(code, str) or not _DETAILED.fullmatch(code)
        for code in definitions
    ):
        raise ValueError(
            "Manifest requires the configured number of six-digit definition codes"
        )
    wave_size = settings["wave_size"]
    if (
        len(pilot_codes) != settings["pilot_code_count"]
        or not pilot_codes <= definitions
        or len(pilot_codes) > wave_size
        or wave_size <= 0
    ):
        raise ValueError("Invalid pilot codes or wave size")

    by_code = {
        code: _RANGED_SECTORS.get(code[:2], code[:2]) for code in sorted(definitions)
    }
    sectors = sorted(set(by_code.values()))
    if len(sectors) != settings["sector_count"]:
        raise ValueError("Unexpected canonical sector count")
    index_counts = Counter(references.filter(pl.col("kind") == "index")["code"])
    if index_counts.keys() - definitions:
        raise ValueError("Eligible index codes require matching detailed definitions")

    sector_codes = {sector: deque() for sector in sectors}
    for code in sorted(
        definitions - pilot_codes, key=lambda c: (_support_priority(index_counts[c]), c)
    ):
        sector_codes[by_code[code]].append(code)
    queues = deque(queue for queue in sector_codes.values() if queue)
    assignments = dict.fromkeys(pilot_codes, 1)
    position = len(pilot_codes)
    while queues:
        queue = queues.popleft()
        assignments[queue.popleft()] = position // wave_size + 1
        position += 1
        if queue:
            queues.append(queue)
    if {by_code[code] for code in assignments if assignments[code] == 1} != set(
        sectors
    ):
        raise ValueError("Opening wave must cover every canonical sector")

    return pl.DataFrame(
        [
            (code, sector, index_counts[code], assignments[code])
            for code, sector in by_code.items()
        ],
        schema={
            "code": pl.String,
            "sector_code": pl.String,
            "eligible_index_count": pl.Int64,
            "wave": pl.Int64,
        },
        orient="row",
    )


def _nonblank(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _locators(value, code: str, field: str) -> set[str]:
    if (
        not isinstance(value, list)
        or not value
        or not all(_nonblank(item) for item in value)
    ):
        raise ValueError(f"{code}: {field} requires source locators")
    return set(value)


def _reference_locators(references: pl.DataFrame) -> tuple[dict, dict]:
    definitions = defaultdict(set)
    grounding = defaultdict(set)
    for code, kind, locator in references.select("code", "kind", "locator").iter_rows():
        if kind in _ACTIVITY_KINDS:
            grounding[code].add(locator)
        if kind == "definition":
            definitions[code].add(locator)
    return definitions, grounding


def _validate_contrasts(
    code: str, contrasts, activities: dict, definitions: dict, grounding: dict
) -> list[dict]:
    if not isinstance(contrasts, list) or len(contrasts) != _CLOSE_CONTRASTS:
        raise ValueError(f"{code}: expected exactly three close-code contrasts")
    validated = []
    pairs = set()
    for contrast in contrasts:
        if not isinstance(contrast, dict):
            raise TypeError(f"{code}: invalid contrast")
        activity = contrast.get("activity_id")
        alternative = contrast.get("alternative_code")
        fact = contrast.get("distinguishing_fact")
        if (
            not _nonblank(activity)
            or activity not in activities
            or not _nonblank(alternative)
            or alternative == code
            or alternative not in definitions
            or not _nonblank(fact)
        ):
            raise ValueError(
                f"{code}: contrast requires an intended activity, alternative definition and distinguishing fact"
            )
        if (activity, alternative, fact.strip().casefold()) in pairs:
            raise ValueError(f"{code}: duplicate contrast")
        pairs.add((activity, alternative, fact.strip().casefold()))
        locators = _locators(contrast.get("source_locators"), code, "contrast evidence")
        intended = locators & grounding[code]
        alternate = locators & definitions[alternative]
        if (
            not intended.intersection(activities[activity])
            or not alternate
            or locators != intended | alternate
        ):
            raise ValueError(
                f"{code}: contrast evidence must cite the intended activity and alternative definition"
            )
        validated.append(
            {
                "activity_id": activity,
                "alternative_code": alternative,
                "distinguishing_fact": fact.strip(),
                "source_locators": [*sorted(intended), *sorted(alternate)],
            }
        )
    return validated


def _validate_plan(code: str, plan: dict, definitions: dict, grounding: dict) -> dict:
    if not isinstance(plan, dict):
        raise TypeError(f"{code}: expected an activity plan")
    activities = plan.get("activities")
    if (
        not isinstance(activities, dict)
        or not activities
        or any(
            not _nonblank(activity) or not _nonblank(summary)
            for activity, summary in activities.items()
        )
    ):
        raise ValueError(f"{code}: expected identified, nonempty activities")
    if len({summary.strip().casefold() for summary in activities.values()}) != len(
        activities
    ):
        raise ValueError(f"{code}: activity summaries must be distinct")
    exception = plan.get("scope_exception")
    if len(activities) == 1 and not _nonblank(exception):
        raise ValueError(f"{code}: a single activity requires a cited scope exception")

    evidence = plan.get("activity_locators")
    if not isinstance(evidence, dict) or evidence.keys() != activities.keys():
        raise ValueError(f"{code}: activity evidence must cover each activity")
    locators = {
        activity: _locators(evidence[activity], code, "activity evidence")
        for activity in activities
    }
    if any(not cited <= grounding[code] for cited in locators.values()):
        raise ValueError(
            f"{code}: activity evidence must cite eligible sources for this code"
        )
    validated = {
        "activities": {
            activity: activities[activity].strip() for activity in sorted(activities)
        },
        "activity_locators": {
            activity: sorted(locators[activity]) for activity in sorted(activities)
        },
        "contrasts": _validate_contrasts(
            code, plan.get("contrasts"), locators, definitions, grounding
        ),
    }
    if exception is not None or "scope_exception_locators" in plan:
        if not _nonblank(exception):
            raise ValueError(f"{code}: expected a cited scope exception")
        cited = _locators(plan.get("scope_exception_locators"), code, "scope exception")
        if not cited <= grounding[code]:
            raise ValueError(
                f"{code}: scope exception must cite eligible sources for this code"
            )
        validated["scope_exception"] = exception.strip()
        validated["scope_exception_locators"] = sorted(cited)

    guidance = plan.get("prompt_guidance", "")
    if not isinstance(guidance, str):
        raise TypeError(f"{code}: expected text for prompt guidance")
    guidance = guidance.strip()
    short_phrase_rule = _SHORT_PHRASE_GUIDANCE.get(code)
    if short_phrase_rule and short_phrase_rule not in guidance:
        guidance = "\n".join(filter(None, (guidance, short_phrase_rule)))
    if guidance:
        validated["prompt_guidance"] = guidance
    if "prompt_revision" in plan:
        if not _nonblank(plan["prompt_revision"]):
            raise ValueError(f"{code}: expected a prompt revision")
        validated["prompt_revision"] = plan["prompt_revision"].strip()
    return validated


def validate_design(
    manifest: pl.DataFrame, references: pl.DataFrame, design: dict, *, wave: int
) -> dict:
    """Return render-ready plans after checking wave membership and eligible evidence.

    Independent activity review must still confirm that cited sources support the
    descriptions and that the proposed activities differ substantively.
    """
    codes = set(manifest.filter(pl.col("wave") == wave)["code"])
    if not codes or not isinstance(design, dict) or design.keys() != codes:
        raise ValueError(f"Design must cover exactly the codes in wave {wave}")
    definitions, grounding = _reference_locators(references)
    if not codes <= definitions.keys():
        raise ValueError(f"Wave {wave}: missing definition references")
    return {
        code: _validate_plan(code, design[code], definitions, grounding)
        for code in sorted(codes)
    }


def pilot_design(
    cohort: dict, manifest: pl.DataFrame, references: pl.DataFrame
) -> dict:
    """Cite current definitions for the authenticated pilot's carried plans."""
    definitions, _ = _reference_locators(references)
    design = {}
    for code, plan in cohort.items():
        intended = sorted(definitions[code])
        design[code] = {
            "activities": plan["activities"],
            "activity_locators": dict.fromkeys(plan["activities"], intended),
            "contrasts": [
                {
                    **contrast,
                    "source_locators": [
                        *intended,
                        *sorted(definitions[contrast["alternative_code"]]),
                    ],
                }
                for contrast in plan["contrasts"]
            ],
            "prompt_guidance": plan.get("prompt_guidance", ""),
        }
        if "scope_exception" in plan:
            design[code]["scope_exception"] = plan["scope_exception"]
            design[code]["scope_exception_locators"] = intended
    pilot_manifest = manifest.filter(pl.col("code").is_in(list(cohort)))
    return validate_design(pilot_manifest, references, design, wave=1)
