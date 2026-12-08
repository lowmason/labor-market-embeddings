"""Rebuild the signed Wave 10 stop without changing its immutable evidence."""

import fcntl
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release
from . import scale_review as review
from . import scale_wave10_execution as execution
from .cli import _hash, _json
from .generate import import_responses
from .review import packets
from .scale_ledger import _dispatch, screen_snapshot
from .scale_requalification import _owned_path
from .scale_resume import _owned_bytes
from .scale_review import ReviewHistory, _combine, _frame, _joined
from .scale_wave7_requalification import _audited_incumbents, _receipt_files
from .scale_wave7_requalification_qualification import _publish_node
from .scale_wave8_requalification import _repeat_comparison, check_protection
from .scale_wave9_opening import _historical_stages
from .screen import normalize

RUN_NAME = "scale-2022-wave10-requalification"
PLAN_SHA256 = "4727b06fa0fecf9c4dd3d400d9d28ba71e66b36ed9924d96de1fba24010be759"
RUN = execution.RUN_NAME
HELD_TRANCHES = execution.TRANCHES
ASSEMBLY = "7ccaafffcaf7b53f9cf3e7323e237fea4883bbac199d4b901ece97d75e57ecda"
RELEASE = "009ecdd7af16aca2597648103ddbe7a7d9ede180524498488e4b24d4cc0e7ce8"
ASSEMBLY_PATH = f"{RUN}/assemblies/{ASSEMBLY}"
RELEASE_PATH = f"{RUN}/releases/{RELEASE}"
QUALIFICATION = f"{RUN}/qualifications/{HELD_TRANCHES[-1]}"
SCREEN_PATH = f"{RUN}/screens/{HELD_TRANCHES[-1]}/screened.jsonl"
HANDOFF = "scale-2022-wave10-handoffs/round-3"
PLAN15_PASS = "scale-2022-wave9-requalification/scoped-pass/receipt.json"
TARGET_CODE = "334418"
REQUEST_COUNTS = dict(zip(HELD_TRANCHES, (2500, 152, 26), strict=True))
ATTEMPT_COUNT = 27_057
ADMITTED_COUNT = 24_716
PREDECESSOR_COUNT = 22_230
OPENED_COUNT = 1000
OPENED_GAPS = 284
UNOPENED_SLOTS = 300
RECURRING_PAIR_COUNT = 16
TERMINAL_SEQUENCE = 35
FORMAT_RATES = {
    "short_phrase": (783, 798),
    "compact_description": (890, 900),
    "owner_style": (492, 500),
    "close_code": (300, 300),
}
PINS = {
    PLAN15_PASS: "caa8217ddc6510a1d64d4d48003cdb7d24243a2b83c7b3f8f318bdd720e36860",
    f"{RUN}/requests/w010-r1-initial/receipt.json": "b60099998781bb0209e1d04c69c54c56bf58322eb57baa09e7b5ff0d821dc4c6",
    f"{RUN}/requests/w010-r2-repair/receipt.json": "c56ba1d81baf4536423a1b1bb27adda8dc16cfd5908078ae57e1316a7425c55c",
    f"{RUN}/requests/w010-r3-repair/receipt.json": "a8441dd7894294a6ab8d5a42a4f653d690ee488f0bb297fdf6be3522fa4535ae",
    f"{RUN}/qualifications/w010-r1-initial/receipt.json": "52c76e96e7a2f70499748a230af7799419414d1c5e8146c019e36e60061a2182",
    f"{RUN}/qualifications/w010-r2-repair/receipt.json": "91874b0622f70e942751fee78449b6581750920edd37bb7868d0c56c7fa69837",
    f"{RUN}/qualifications/w010-r3-repair/receipt.json": "1dcf635f8601e07a193cb153c64850cfcd22e9532e71ebe18650601863ba3cd0",
    SCREEN_PATH: "7199389ae9916aa1a2417aa3b5b4961173ffb705b8a4543bc9e412d314a8130f",
    f"{ASSEMBLY_PATH}/receipt.json": "d2dc4cd475c5c8ad070795ccf4c09396233119cf83497a7c079e93917a55d190",
    f"{ASSEMBLY_PATH}/candidates.jsonl": "3380ccbb29d7e081f1bc944064a6fcf0f5fd37f3a53b57e060fa2885fa4c1eea",
    f"{ASSEMBLY_PATH}/comparison-template.json": "7832571d65bc3bd4c47af67934c53d2a8fc19af8fb6a62950658cf3f78272365",
    f"{RELEASE_PATH}/receipt.json": "a0b8bce32dfd602851ff3497cc810c29881dd44c36eed0ca213d21fe1d3fb476",
    f"{RELEASE_PATH}/corpus.parquet": "ed25bbf3be3798f17b3e96ef157d1a75604ef53528154dd8f3e519307bee5db7",
    f"{RELEASE_PATH}/report.json": "a418ce6c207dfb7062d91c76b9babca37f750f5a541a61036f1384da795f1bb8",
    f"{HANDOFF}/comparison.json": "b87d8a8eb3ae304a0713c3217a82c58e28b13b5e2d6a9539e3f81c38037bd244",
    "scale-2022/manifest.parquet": "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195",
    "scale-2022/references.parquet": "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125",
    "scale-2022/config.json": "a8061cdf9ea0b1d43573950acbd07ff15daec2829e96b7f58d8e3f0d14ef1fe4",
}


@dataclass(frozen=True)
class Wave10Stop:
    """Authenticated Wave 10 selection, historical attempts and frozen inputs."""

    artifact_root: Path
    ledger: execution.Wave10Execution
    assembly: Path
    release: Path
    corpus: pl.DataFrame
    manifest: pl.DataFrame
    references: pl.DataFrame
    attempts: pl.DataFrame
    summary: dict
    report: dict
    assembly_sha256: str
    candidate_sha256: str
    template_sha256: str
    protection: dict
    review_history: ReviewHistory
    input_sha256: dict[str, str]
    comparison_sha256: str

    @property
    def protected_ids(self) -> frozenset[str]:
        return frozenset(self.protection["protected_ids"])


def _check_request_counts(counts):
    if counts != REQUEST_COUNTS:
        raise ValueError("Unexpected Wave 10 request inventory or attempt counts")


def _check_terminal(summary, screen):
    pairs = summary["recurring_pairs"]
    if (
        summary["wave"] != 10
        or summary["dispatch"] != HELD_TRANCHES[-1]
        or summary["sequence"] != screen["sequence"]
        or screen["sequence"] != TERMINAL_SEQUENCE
        or summary["decision"] != "stop"
        or summary["failed_rate_waves"] != []
        or summary["exhausted_semantic_codes"] != [TARGET_CODE]
        or len(pairs) != RECURRING_PAIR_COUNT
        or any(pair["status"] != "resolved" for pair in pairs)
        or len(summary["quota_deficits"]) != OPENED_GAPS
    ):
        raise ValueError("Unexpected held qualification")
    first = summary["first_round"]
    formats = {
        name: (rate["exact"], rate["reviewed"])
        for name, rate in first["by_format"].items()
    }
    if (
        first != summary["wave_rates"]["10"]
        or (first["eligible"], first["attempted"]) != (2498, 2500)
        or (first["overall"]["exact"], first["overall"]["reviewed"]) != (2465, 2498)
        or formats != FORMAT_RATES
    ):
        raise ValueError("Original Wave 10 rates changed")


def _check_comparison(corpus, comparison):
    status, _ = scale_release._comparison(corpus, ASSEMBLY, comparison)
    if status != "clear":
        raise ValueError("Held Census comparison did not clear")
    zero_counts = {
        role: {"exact": 0, "near_duplicate": 0} for role in scale_release.ROLE_COUNTS
    }
    for arm, candidates in (("baseline", 0), ("augmented", ADMITTED_COUNT)):
        record = comparison[arm]
        if (
            record["candidate_count"] != candidates
            or record["role_counts"] != scale_release.ROLE_COUNTS
            or record["match_counts"] != zero_counts
        ):
            raise ValueError("Unexpected held Census comparison inventory")


class _ReceiptReplay:
    """Compare each generated receipt and payload with its archived bytes."""

    def __init__(self, ledger):
        self.ledger = ledger

    def __getattr__(self, name):
        return getattr(self.ledger, name)

    def _publish_node(self, key, metadata, files):
        path = f"{RUN}/{key}"
        if path not in (ASSEMBLY_PATH, RELEASE_PATH):
            raise ValueError("Held replay produced an unexpected artifact")
        pin = PINS[f"{path}/receipt.json"]
        receipt, archived = _receipt_files(self.root.parent, path, pin)
        rebuilt = {
            "schema_version": 1,
            "stage": key.split("/")[0],
            "prepare_sha256": self.prepare_sha256,
            **metadata,
            "files": {name: _hash(raw) for name, raw in files.items()},
        }
        if files != archived or _hash(_json(rebuilt)) != pin:
            raise ValueError("Held replay differs from archived artifact")
        return receipt


def _predecessor_ids(corpus, previous):
    carried = corpus.filter(
        pl.col("example_id").is_in(previous["example_id"].implode())
    )
    if not carried.equals(previous):
        raise ValueError("Held selection changed predecessor rows")
    return sorted(previous["example_id"])


def _boundary_groups(pairs, judgments, selected):
    groups = []
    for pair in pairs:
        if (
            len(set(pair["codes"])) != 2
            or not pair["affected_codes"]
            or set(pair["affected_codes"]) != pair["resolution_review_ids"].keys()
        ):
            raise ValueError("Unexpected held recurring pair inventory")
        for code in pair["affected_codes"]:
            alternative = next(value for value in pair["codes"] if value != code)
            ids = []
            for review_id in pair["resolution_review_ids"][code]:
                judgment = judgments.get(review_id, {})
                eid = judgment.get("example_id")
                row = selected.get(eid, {})
                if (
                    judgment.get("outcome") != "exact"
                    or judgment.get("independent_exact") is not True
                    or (row.get("code"), row.get("format"), row.get("alternative_code"))
                    != (code, "close_code", alternative)
                ):
                    raise ValueError(
                        "Selection lost an accepted recurring-pair witness"
                    )
                ids.append(eid)
            if not ids:
                raise ValueError("Selection lost an accepted recurring-pair witness")
            groups.append(sorted(ids))
    return groups


def _protection(ledger, corpus, summary, history, selected):
    previous = ledger.opening.corpus
    predecessor_ids = _predecessor_ids(corpus, previous)
    opened = ledger.manifest.filter(pl.col("wave") <= 10)["code"]
    fresh = set(ledger.manifest.filter(pl.col("wave") == 10)["code"])
    target = corpus.filter(pl.col("code") == TARGET_CODE)
    inherited = corpus.filter(pl.col("code") == "623990")
    if (
        previous.height != PREDECESSOR_COUNT
        or len(selected) != corpus.height
        or corpus.height != ADMITTED_COUNT
        or len(opened) != OPENED_COUNT
        or opened.len() * len(scale_release.SLOT_FORMAT) - corpus.height != OPENED_GAPS
        or (ledger.manifest.height - opened.len()) * len(scale_release.SLOT_FORMAT)
        != UNOPENED_SLOTS
        or set(target["slot"]) != scale_release.SLOT_FORMAT.keys()
        or not {22, 25} <= set(inherited["slot"])
        or corpus.select("code", "slot").is_duplicated().any()
        or len({normalize(text) for text in corpus["description"]}) != corpus.height
    ):
        raise ValueError("Unexpected held selection inventory")

    judgments = {
        row["review_id"]: {**row, "receipt_sha256": row["judgment_sha256"]}
        for row in history.judged.iter_rows(named=True)
    }
    boundaries = _boundary_groups(summary["recurring_pairs"], judgments, selected)
    groups = {}
    for audit in history.activities.iter_rows(named=True):
        code = audit["code"]
        if code in fresh:
            activities = defaultdict(list)
            for eid in sorted(
                _audited_incumbents(
                    audit, judgments, selected, audit["activity_sha256"]
                )
            ):
                activities[selected[eid]["activity_id"]].append(eid)
            groups[code] = dict(activities)
    if groups.keys() != fresh:
        raise ValueError("Incomplete held activity inventory")
    required = {
        code: 1 if summary["activity_coverage"][code]["scope_exception"] else 2
        for code in fresh - {TARGET_CODE}
    }
    protected = set(predecessor_ids)
    protected.update(eid for ids in boundaries for eid in ids)
    for code in required:
        protected.update(ids[0] for ids in groups[code].values() if len(ids) == 1)
    protection = {
        "predecessor_ids": predecessor_ids,
        "opened_codes": sorted(opened),
        "boundary_groups": boundaries,
        "activities": groups,
        "required_activity_counts": required,
        "protected_ids": sorted(protected),
    }
    check_protection(protection, corpus)
    return protection


def _read_history(ledger, *, stages=None):
    """Recover complete accepted evidence through the pinned qualification chain."""
    history = ledger.opening.review_history()
    activities = {row["code"]: row for row in history.activities.iter_rows(named=True)}
    if stages is None:
        stages = _historical_stages(
            ledger.root,
            HELD_TRANCHES,
            PINS[f"{QUALIFICATION}/receipt.json"],
            PINS[PLAN15_PASS],
        )
    judgments = []
    for name, (screen, attempts, summary, rows, audits) in zip(
        HELD_TRANCHES, stages, strict=True
    ):
        path = f"qualifications/{name}/receipt.json"
        history.evidence.append((path, PINS[f"{RUN}/{path}"]))
        history.sequences[name] = screen["sequence"]
        history.qualifications.append(summary)
        judgments.extend(rows)
        activities.update((audit["code"], audit) for audit in audits)
    initial = stages[0][1]
    history.original_eligible.update(
        initial.filter((pl.col("wave") == 10) & pl.col("mechanically_eligible"))[
            "example_id"
        ]
    )
    history.judged = _combine(history.judged, judgments)
    history.activities = _frame(list(activities.values()))
    return history, screen, attempts


def _check_attempts(ledger, attempts, history, report):
    if (
        attempts.height != ATTEMPT_COUNT
        or report["counts"]["attempted"] != ATTEMPT_COUNT
        or history.judged.height != report["counts"]["reconciled"]
    ):
        raise ValueError("Incomplete cumulative attempt history")
    indexed, _ = _joined(attempts, history.judged)
    if not set(indexed).issuperset(ledger.opening.screen["example_id"]):
        raise ValueError("Cumulative attempt history lost predecessor attempts")
    current = attempts.filter(pl.col("wave") == 10)
    _check_request_counts(
        {
            _dispatch(10, round_no, tranche): count
            for round_no, tranche, count in current.group_by("round", "tranche")
            .len()
            .iter_rows()
        }
    )
    for name, count in REQUEST_COUNTS.items():
        request_sha = PINS[f"{RUN}/requests/{name}/receipt.json"]
        if current.filter(pl.col("request_sha256") == request_sha).height != count:
            raise ValueError("Unexpected attempt count for a signed Wave 10 request")


def _replay_release(ledger, fixed, release):
    """Rebuild the archived assembly and release around a fresh counts-only result."""
    comparison = fixed[f"{HANDOFF}/comparison.json"]
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for name in ("candidates.jsonl", "comparison-template.json"):
            (directory / name).write_bytes(fixed[f"{ASSEMBLY_PATH}/{name}"])
        output = directory / "comparison.json"
        _repeat_comparison(directory, output)
        if output.read_bytes() != comparison:
            raise ValueError("Held Census comparison replay differs")
        # Reporting also rebuilds the assembly before binding the comparison.
        if (
            scale_release.publish_local(
                _ReceiptReplay(ledger), report=True, comparison_path=output
            )
            != release
        ):
            raise ValueError("Held release replay differs")


def verify_wave10_stop(artifact_root: Path) -> Wave10Stop:
    """Authenticate and replay the held Wave 10 checkpoint from its original inputs."""
    root = Path(artifact_root).absolute()
    fixed = {path: _owned_bytes(root, path, pin) for path, pin in PINS.items()}
    assembly, release = root / ASSEMBLY_PATH, root / RELEASE_PATH
    corpus = pl.read_parquet(fixed[f"{RELEASE_PATH}/corpus.parquet"])
    report = json.loads(fixed[f"{RELEASE_PATH}/report.json"])
    _check_comparison(corpus, json.loads(fixed[f"{HANDOFF}/comparison.json"]))
    with execution.verified_execution(root / RUN) as ledger:
        if any(
            set(ledger._names(stage)) != set(HELD_TRANCHES)
            for stage in ("requests", "screens", "qualifications")
        ):
            raise ValueError(
                "Unexpected Wave 10 request, screen or qualification inventory"
            )
        requests = {}
        for round_no, name in enumerate(HELD_TRANCHES, 1):
            _, _, receipt, _ = ledger.read_requests(
                10,
                round_no,
                "initial" if round_no == 1 else "repair",
                expected_sha256=PINS[f"{RUN}/requests/{name}/receipt.json"],
            )
            requests[name] = receipt["attempted"]
        _check_request_counts(requests)
        history, terminal, attempts = _read_history(ledger)
        summary = history.qualifications[-1]
        _check_terminal(summary, terminal)
        if terminal["files"]["screened.jsonl"] != PINS[SCREEN_PATH]:
            raise ValueError("Held terminal screen differs from its pin")
        _check_attempts(ledger, attempts, history, report)
        selected = {row["example_id"]: row for row in corpus.iter_rows(named=True)}
        protection = _protection(ledger, corpus, summary, history, selected)
        _replay_release(ledger, fixed, release)
        return Wave10Stop(
            artifact_root=root,
            ledger=ledger,
            assembly=assembly,
            release=release,
            corpus=corpus,
            manifest=ledger.manifest,
            references=ledger.references,
            attempts=attempts,
            summary=summary,
            report=report,
            assembly_sha256=ASSEMBLY,
            candidate_sha256=PINS[f"{ASSEMBLY_PATH}/candidates.jsonl"],
            template_sha256=PINS[f"{ASSEMBLY_PATH}/comparison-template.json"],
            protection=protection,
            review_history=history,
            input_sha256=dict(PINS),
            comparison_sha256=PINS[f"{HANDOFF}/comparison.json"],
        )


SCOPE_SOURCE_SHA256 = "aa8994c5b095aeed42c3f7b96eb8441f13fd4fdc1a699715bbac81bfabefcfff"
SCOPE_ACTIVITY_SHA256 = (
    "d940b73c18512093adf39c647473c9a8360897f62c142eb3d25c10e5a92a466a"
)
SCOPE_DESIGN_SHA256 = None
SCOPE_DESIGN_AUDIT_SHA256 = None
SCOPE_INPUTS = "scope-inputs"
TARGET_REQUESTS = "target-requests"
TARGET_RESPONSE = "target-response"
TARGET_RESPONSE_COMMITMENT = "target-response-commitment"
TARGET_REVIEW_COMMITMENT = "target-review-commitment"
TARGET_REVIEW = "target-reviews"
TARGET_REVIEW_HOLD = "target-review-hold"
TARGET_EVIDENCE_HOLD = "target-evidence-hold"
TARGET_RESPONSE_HOLD = "target-response-hold"
TARGET_QUALIFICATION = "target-qualification"
TARGET_FORMAT = "compact_description"
TARGET_SCREEN = "target-screen"
TARGET_DESCENDANTS = (
    TARGET_SCREEN,
    "target-primary",
    "target-secondary",
    TARGET_REVIEW_COMMITMENT,
    TARGET_REVIEW,
    TARGET_REVIEW_HOLD,
    TARGET_EVIDENCE_HOLD,
    TARGET_RESPONSE_HOLD,
    TARGET_QUALIFICATION,
)
REPLACEMENT_SLOTS = (10, 12, 14, 16)
COMPONENT_LOADING = "component_loading"
DEFINITION = "2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!"
INDEX = "2022_NAICS_Index_File.xlsx:2022NAICS!"
SCOPE_RELATIONS = {
    f"{DEFINITION}762": "same_operation",
    f"{INDEX}10259": "direct_operation",
    f"{INDEX}10260": "board_application",
    f"{INDEX}10262": "indexed_product_only",
    f"{INDEX}10263": "board_application",
    f"{INDEX}10265": "direct_operation",
}
ADJACENT_DEFINITIONS = {
    "334412": f"{DEFINITION}758",
    "334413": f"{DEFINITION}759",
    "334111": f"{DEFINITION}743",
}


@dataclass(frozen=True)
class ScopeDecision:
    """Authenticated disposition, existing row crosswalk and optional replacement slot."""

    disposition: str
    source_sha256: str
    audit_sha256: str
    source: dict
    activity_audit: dict
    crosswalk: tuple[dict, ...]
    slot: int | None
    incumbent_id: str | None


@dataclass(frozen=True)
class TargetEvidence:
    """One sealed qualification. New attempt and judgment are optional."""

    decision: ScopeDecision
    status: str
    request_count: int
    crosswalk: tuple[dict, ...]
    receipt_path: Path
    receipt_sha256: str
    attempt: dict | None = None
    judgment: dict | None = None
    displaced_id: str | None = None


def _fields(record, names, purpose):
    if not isinstance(record, dict) or set(record) != set(names.split()):
        raise ValueError(f"Invalid {purpose} fields")


def _has_text(value):
    return isinstance(value, str) and bool(value.strip())


def _scope_input(run, name, pin=None, *, required=True):
    path = f"{SCOPE_INPUTS}/{name}.json"
    target = _owned_path(run, path)
    if not required and not target.exists():
        return None
    raw = _owned_bytes(run, path, pin) if pin else target.read_bytes()
    record = json.loads(raw)
    if raw != _json(record):
        raise ValueError(f"Noncanonical signed record at {path}")
    return record


def _scope_anchors():
    return {
        "held_corpus_sha256": PINS[f"{RELEASE_PATH}/corpus.parquet"],
        "qualification_sha256": PINS[f"{QUALIFICATION}/receipt.json"],
    }


def _check_signature(record, anchors):
    if (
        type(record["schema_version"]) is not int
        or record["schema_version"] != 1
        or record["code"] != TARGET_CODE
        or record["independent"] is not True
        or any(record[key] != value for key, value in anchors.items())
    ):
        raise ValueError("Invalid signature attestation or held evidence binding")


def _check_citations(refs, source):
    target = refs.filter(
        (pl.col("code") == TARGET_CODE) & pl.col("kind").is_in(["definition", "index"])
    )
    locators = {row["locator"]: row["kind"] for row in target.iter_rows(named=True)}
    boundary_keys = set(
        refs.filter(pl.col("kind") == "definition")
        .select("code", "locator")
        .iter_rows()
    )
    citations, boundaries = source["eligible_sources"], source["boundaries"]
    if (
        locators
        != {
            path: "definition" if path.startswith(DEFINITION) else "index"
            for path in SCOPE_RELATIONS
        }
        or target.height != len(SCOPE_RELATIONS)
        or not isinstance(citations, dict)
        or citations.keys() != SCOPE_RELATIONS.keys()
        or not isinstance(boundaries, dict)
        or boundaries.keys() != ADJACENT_DEFINITIONS.keys()
    ):
        raise ValueError("Incomplete frozen scope citations")
    for entry in citations.values():
        _fields(entry, "relation rationale", "source citation")
        if not _has_text(entry["rationale"]):
            raise ValueError("Missing source citation rationale")
    for code, locator in ADJACENT_DEFINITIONS.items():
        entry = boundaries[code]
        _fields(entry, "locator rationale", "boundary citation")
        if (
            entry["locator"] != locator
            or (code, locator) not in boundary_keys
            or not _has_text(entry["rationale"])
        ):
            raise ValueError("Invalid adjacent definition citation")


def _check_second_activity(source, relations):
    activity = source["second_activity"]
    _fields(
        activity,
        "id production_action inputs output observable_cue primary_boundary basis source_locator",
        "distinct production operation",
    )
    if any(not _has_text(value) for value in activity.values()):
        raise ValueError(
            "Missing observable evidence of a distinct production operation"
        )
    locator = activity["source_locator"]
    if (
        activity["basis"] != "distinct_production_operation"
        or normalize(activity["id"]) == normalize(COMPONENT_LOADING)
        or normalize(activity["production_action"])
        == normalize(source["operation"]["description"])
        or locator not in SCOPE_RELATIONS
        or SCOPE_RELATIONS[locator] in {"board_application", "indexed_product_only"}
        or relations != {**SCOPE_RELATIONS, locator: "separate_operation"}
    ):
        raise ValueError(
            "A second activity requires a cited distinct production operation"
        )


def _check_scope_source(stop, source):
    _fields(
        source,
        "schema_version code reviewer_id independent disposition references_sha256 "
        "held_corpus_sha256 qualification_sha256 operation eligible_sources boundaries "
        "rationale witness_ids second_activity",
        "scope source approval",
    )
    _check_signature(
        source,
        {
            **_scope_anchors(),
            "references_sha256": PINS["scale-2022/references.parquet"],
        },
    )
    _check_citations(stop.references, source)
    disposition = source["disposition"]
    operation = source["operation"]
    _fields(operation, "id description observable_cues", "scope operation")
    cues = operation["observable_cues"]
    if (
        operation["id"] != COMPONENT_LOADING
        or not _has_text(operation["description"])
        or not isinstance(cues, list)
        or not cues
        or not all(_has_text(cue) for cue in cues)
        or not _has_text(source["rationale"])
        or disposition not in ("scope_exception", "second_activity", "hold")
    ):
        raise ValueError("Missing assessment of the scope operation")
    relations = {
        loc: entry["relation"] for loc, entry in source["eligible_sources"].items()
    }
    if disposition == "second_activity":
        _check_second_activity(source, relations)
    elif relations != SCOPE_RELATIONS or source["second_activity"] is not None:
        raise ValueError("Unsupported scope exception or hold")


def _target_rows(stop):
    return stop.corpus.filter(pl.col("code") == TARGET_CODE).sort("slot").to_dicts()


def _held_contributors(stop):
    identities = {
        review._identity(value) for value in getattr(stop.ledger, "_passed", ())
    }
    configurations = stop.attempts.filter(pl.col("code") == TARGET_CODE)[
        "generation_config"
    ].drop_nulls()
    for raw in configurations.unique():
        if not _has_text(raw):
            continue
        settings = json.loads(raw)
        identities.update(
            review._identity(settings[key])
            for key in ("worker_id", "designer_id", "generator_id", "agent_id")
            if _has_text(settings.get(key))
        )
    return identities


def _scope_crosswalk(stop, source, audit):
    _fields(
        audit,
        "schema_version code auditor_id independent source_sha256 held_corpus_sha256 "
        "qualification_sha256 rows",
        "activity audit approval",
    )
    _check_signature(audit, {**_scope_anchors(), "source_sha256": _hash(_json(source))})
    retained = _target_rows(stop)
    signers = {
        review._identity(source["reviewer_id"]),
        review._identity(audit["auditor_id"]),
    }
    if len(signers) != 2 or signers & _held_contributors(stop):
        raise ValueError("Independent source and activity signers are required")
    if (
        not isinstance(audit["rows"], list)
        or [row["slot"] for row in retained] != list(scale_release.SLOT_FORMAT)
        or len(audit["rows"]) != len(retained)
    ):
        raise ValueError("Incomplete retained row coverage")
    history = stop.review_history
    historical = history.activities.filter(pl.col("code") == TARGET_CODE)
    if historical.height != 1:
        raise ValueError("Missing ordinary row coverage")
    judgment_rows = history.judged.filter(
        pl.col("example_id").is_in([r["example_id"] for r in retained])
    )
    judgments = {
        row["review_id"]: {**row, "receipt_sha256": row["judgment_sha256"]}
        for row in judgment_rows.iter_rows(named=True)
    }
    by_example = {row["example_id"]: row for row in judgments.values()}
    audited = _audited_incumbents(
        historical.row(0, named=True),
        judgments,
        {row["example_id"]: row for row in retained},
        audit["qualification_sha256"],
    )
    if judgment_rows.height != len(retained) or audited != by_example.keys():
        raise ValueError("Incomplete ordinary exact judgment or activity coverage")
    crosswalk, witnesses = [], []
    direct_witness = False
    for proof, row in zip(audit["rows"], retained, strict=True):
        _fields(
            proof,
            "slot example_id description_sha256 historical_activity_id review_id "
            "second_review_id operation_id coverage_confirmed cue direct_component_loading",
            "retained row coverage",
        )
        eid = row["example_id"]
        judgment = by_example[eid]
        if (
            type(proof["slot"]) is not int
            or proof["slot"] != row["slot"]
            or proof["example_id"] != eid
            or proof["description_sha256"] != judgment["description_sha256"]
            or proof["historical_activity_id"] != row["activity_id"]
            or proof["review_id"] != judgment["review_id"]
            or proof["second_review_id"] != judgment["second_review_id"]
            or proof["operation_id"] != COMPONENT_LOADING
            or proof["coverage_confirmed"] is not True
            or not _has_text(proof["cue"])
            or type(proof["direct_component_loading"]) is not bool
        ):
            raise ValueError("Invalid retained row coverage")
        if judgment["independent_exact"] is True and judgment["second_review_id"]:
            witnesses.append(eid)
            direct_witness |= proof["direct_component_loading"]
        crosswalk.append({**proof, "canonical_row_sha256": _hash(_json(row))})
    if not direct_witness or source["witness_ids"] != witnesses:
        raise ValueError(
            "Missing exact and independently audited incumbent witness evidence"
        )
    return tuple(crosswalk)


def _replacement(stop, source):
    if source["disposition"] != "second_activity":
        return None, None
    reserved = stop.protected_ids | set(source["witness_ids"])
    for row in _target_rows(stop):
        if (
            row["slot"] in REPLACEMENT_SLOTS
            and row["activity_id"] == "activity_2"
            and row["format"] == TARGET_FORMAT
            and row["example_id"] not in reserved
        ):
            return row["slot"], row["example_id"]
    return None, None


def _scope_root(stop, run):
    root = Path(run).absolute()
    if root != stop.artifact_root / RUN_NAME or root.resolve() != root:
        raise ValueError("Expected the sole canonical Wave 10 requalification run")
    return root


@contextmanager
def _target_lock(root):
    # Lock the canonical run directory so every public phase sees a stable custody graph.
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def verify_scope_decision(stop: Wave10Stop, run: Path) -> ScopeDecision:
    """Reconcile the independently pinned source and activity records with held rows."""
    if not (SCOPE_SOURCE_SHA256 and SCOPE_ACTIVITY_SHA256):
        raise ValueError("Missing trusted scope approval pins")
    root = _scope_root(stop, run)
    source = _scope_input(root, "source", SCOPE_SOURCE_SHA256)
    audit = _scope_input(root, "activity-audit", SCOPE_ACTIVITY_SHA256)
    _check_scope_source(stop, source)
    crosswalk = _scope_crosswalk(stop, source, audit)
    slot, incumbent = _replacement(stop, source)
    return ScopeDecision(
        source["disposition"],
        SCOPE_SOURCE_SHA256,
        SCOPE_ACTIVITY_SHA256,
        source,
        audit,
        crosswalk,
        slot,
        incumbent,
    )


def _verified_scope(stop, root, decision):
    if decision != verify_scope_decision(stop, root):
        raise ValueError("Supplied scope decision differs from authenticated evidence")


def _scope_parents(decision):
    return {
        "approved_plan": PLAN_SHA256,
        "scope_source": decision.source_sha256,
        "activity_audit": decision.audit_sha256,
        "held_qualification": _scope_anchors()["qualification_sha256"],
        "held_corpus": _scope_anchors()["held_corpus_sha256"],
    }


def _target_design(stop, root, decision):
    if decision.disposition != "second_activity" or decision.slot is None:
        raise ValueError("No unprotected and unreserved replacement slot is authorized")
    if not (SCOPE_DESIGN_SHA256 and SCOPE_DESIGN_AUDIT_SHA256):
        raise ValueError(
            "Missing trusted replacement design and independent audit pins"
        )
    design = _scope_input(root, "design", SCOPE_DESIGN_SHA256)
    audit = _scope_input(root, "design-audit", SCOPE_DESIGN_AUDIT_SHA256)
    _fields(
        design,
        "schema_version code source_sha256 activity_audit_sha256 slot incumbent_id "
        "format designer_id generator_id",
        "signed replacement design",
    )
    _fields(
        audit,
        "schema_version code design_sha256 source_sha256 activity_audit_sha256 slot "
        "incumbent_id operation_id auditor_id primary_reviewer_id secondary_reviewer_id "
        "candidate_activity_auditor_id production_action_distinct "
        "observable_discriminator_confirmed primary_boundary_confirmed rationale",
        "independent design audit",
    )
    bindings = {
        "schema_version": 1,
        "code": TARGET_CODE,
        "source_sha256": decision.source_sha256,
        "activity_audit_sha256": decision.audit_sha256,
        "slot": decision.slot,
        "incumbent_id": decision.incumbent_id,
    }
    if (
        any(
            type(row["schema_version"]) is not int
            or type(row["slot"]) is not int
            or any(row[key] != value for key, value in bindings.items())
            for row in (design, audit)
        )
        or design["format"] != TARGET_FORMAT
        or audit["design_sha256"] != SCOPE_DESIGN_SHA256
        or audit["operation_id"] != decision.source["second_activity"]["id"]
    ):
        raise ValueError(
            "Signed design and audit do not bind the authorized slot and incumbent"
        )
    if not _has_text(audit["rationale"]) or any(
        audit[field] is not True
        for field in (
            "production_action_distinct",
            "observable_discriminator_confirmed",
            "primary_boundary_confirmed",
        )
    ):
        raise ValueError(
            "The independent design audit did not confirm a distinct production operation"
        )
    roles = {
        phase: review._identity(audit[f"{phase}_reviewer_id"])
        for phase in review.PASSES
    }
    roles["candidate_activity"] = review._identity(
        audit["candidate_activity_auditor_id"]
    )
    contributors = {
        review._identity(design["designer_id"]),
        review._identity(design["generator_id"]),
        review._identity(audit["auditor_id"]),
        review._identity(decision.source["reviewer_id"]),
        review._identity(decision.activity_audit["auditor_id"]),
    }
    participants = contributors | set(roles.values())
    if len(participants) != 8 or participants & _held_contributors(stop):
        raise ValueError(
            "Independent replacement design, review and generation identities are required"
        )
    return design, audit, roles


def _target_request(stop, root, decision, *, existing_only):
    design, audit, roles = _target_design(stop, root, decision)
    activity = decision.source["second_activity"]
    example_id = _hash(
        _json(
            [
                PLAN_SHA256,
                SCOPE_DESIGN_SHA256,
                TARGET_CODE,
                TARGET_FORMAT,
                decision.slot,
            ]
        )
    )
    if example_id in stop.attempts["example_id"]:
        raise ValueError("Scoped attempt collides with a historical identity")
    request = {
        "example_id": example_id,
        "code": TARGET_CODE,
        "slot": decision.slot,
        "format": TARGET_FORMAT,
        "activity_id": activity["id"],
        "source_locators": [activity["source_locator"]],
        "alternative_code": None,
        "distinguishing_fact": activity["observable_cue"],
        "prompt_revision": "wave10-requalification-plan16",
        "prompt": (
            "Write one original compact directory description for a plausible establishment. "
            "State the primary work in the description and omit codes, names, and explanations. "
            f"Production action: {activity['production_action']} "
            f"Inputs: {activity['inputs']} Output: {activity['output']} "
            f"Observable distinction: {activity['observable_cue']} "
            f"Primary activity boundary: {activity['primary_boundary']}"
        ),
    }
    digest = _publish_node(
        root,
        TARGET_REQUESTS,
        {
            "request.json": _json(request),
            "design.json": _json(design),
            "design-audit.json": _json(audit),
        },
        {
            **_scope_parents(decision),
            "design": SCOPE_DESIGN_SHA256,
            "design_audit": SCOPE_DESIGN_AUDIT_SHA256,
        },
        existing_only=existing_only,
    )
    return request, digest, design["generator_id"], roles


def prepare_target_request(
    stop: Wave10Stop, run: Path, decision: ScopeDecision
) -> dict:
    """Seal the single request or reopen its unchanged bytes."""
    root = _scope_root(stop, run)
    with _target_lock(root):
        _verified_scope(stop, root, decision)
        _require_review_custody(root)
        spent = any(
            _owned_path(root, stage).exists()
            for stage in (
                TARGET_RESPONSE_COMMITMENT,
                TARGET_RESPONSE,
                *TARGET_DESCENDANTS,
            )
        )
        return _target_request(stop, root, decision, existing_only=spent)[0]


def _check_response(request, response, generator):
    _fields(
        response,
        "example_id generator_id model_version description error",
        "scoped response",
    )
    if (
        response["example_id"] != request["example_id"]
        or response["generator_id"] != generator
        or not _has_text(response["model_version"])
        or ((response["description"] is None) == (response["error"] is None))
        or not _has_text(
            response["description"] if response["error"] is None else response["error"]
        )
    ):
        raise ValueError("Invalid scoped response or generator provenance")


def _scoped_screen(stop, request, attempt, generation_error):
    old = stop.attempts
    held_ids = set(stop.corpus["example_id"])
    confirmed = set(
        stop.review_history.judged.filter(pl.col("outcome") == "exact")["example_id"]
    )
    combined = pl.concat([old, pl.DataFrame([attempt])], how="diagonal_relaxed")
    screen = screen_snapshot(
        combined, stop.references, confirmed_ids=confirmed, incumbent_ids=held_ids
    )
    candidate = screen.filter(pl.col("example_id") == request["example_id"]).row(
        0, named=True
    )
    text = candidate["normalized_text"]
    reasons = candidate["rejection_reasons"]
    if any(text == normalize(prior) for prior in old["description"] if text):
        reasons = sorted(set(reasons) | {"historical_duplicate"})
    if not held_ids <= set(
        screen.filter(pl.col("mechanically_eligible"))["example_id"]
    ):
        reasons = sorted(set(reasons) | {"incumbent_priority_conflict"})
    if generation_error:
        reasons = sorted(set(reasons) | {"generation_error"})
    # Keep protected match diagnostics out of scoped receipts.
    reasons = sorted(
        {
            "reference_copy" if reason.startswith("census_") else reason
            for reason in reasons
        }
    )
    return {
        **attempt,
        "normalized_text": text,
        "active": not reasons,
        "mechanically_eligible": not reasons,
        "rejection_reasons": reasons,
    }


def _normalized_response(request, response, generator, *, reopening):
    try:
        _check_response(request, response, generator)
    except ValueError:
        if reopening:
            raise
        return {
            "example_id": request["example_id"],
            "generator_id": generator,
            "model_version": "unreported",
            "description": None,
            "error": "missing_response" if response is None else "invalid_response",
        }
    if response["error"] is None:
        return response
    if reopening:
        if response["error"] not in {
            "generation_error",
            "missing_response",
            "invalid_response",
        }:
            raise ValueError("Unexpected sealed response status")
        return response
    return {**response, "error": "generation_error"}


def _seal_evidence_loss(root, request_sha, stage, *, existing_only):
    return _publish_node(
        root,
        stage,
        {"status.json": _json({"status": "hold", "reason": "custody_evidence_loss"})},
        {"requests": request_sha},
        existing_only=existing_only,
    )


def _target_response(stop, root, decision, response, *, reopening, existing_only=False):
    request, request_sha, generator, roles = _target_request(
        stop, root, decision, existing_only=True
    )
    response_exists = all(
        _owned_path(root, f"{TARGET_RESPONSE}/{name}").is_file()
        for name in ("receipt.json", "response.json")
    )
    commitment_exists = _owned_path(root, TARGET_RESPONSE_COMMITMENT).exists()
    downstream_exists = any(
        _owned_path(root, stage).exists() for stage in TARGET_DESCENDANTS
    )
    if (
        _owned_path(root, TARGET_RESPONSE_HOLD).exists()
        or (commitment_exists or downstream_exists)
        and not response_exists
        or response_exists
        and not commitment_exists
        or _owned_path(root, TARGET_RESPONSE).exists()
        and not response_exists
    ):
        _seal_evidence_loss(
            root, request_sha, TARGET_RESPONSE_HOLD, existing_only=existing_only
        )
        return None, None, {}, None, roles
    normalized = _normalized_response(request, response, generator, reopening=reopening)
    error = normalized["error"]
    response_bytes = _json(normalized)
    # Commit the response digest before publishing its bytes. An interrupted or
    # deleted publication consumes this request and cannot create a fresh attempt.
    commitment = _publish_node(
        root,
        TARGET_RESPONSE_COMMITMENT,
        {"commitment.json": _json({"response_sha256": _hash(response_bytes)})},
        {"requests": request_sha},
        existing_only=existing_only or commitment_exists,
    )
    sealed_response = _publish_node(
        root,
        TARGET_RESPONSE,
        {"response.json": response_bytes},
        {"requests": request_sha, "commitment": commitment},
        existing_only=existing_only or response_exists,
    )
    row = import_responses(
        pl.DataFrame([{k: v for k, v in request.items() if k != "prompt"}]),
        pl.DataFrame(
            [
                {
                    "example_id": request["example_id"],
                    "description": normalized["description"] or "",
                    "response_status": "generation_error" if error else "generated",
                    "diagnostic": error,
                }
            ]
        ),
        model_version=normalized["model_version"],
        generation_config={"generator_id": generator},
    ).row(0, named=True)
    attempt = _scoped_screen(
        stop,
        request,
        {
            **row,
            "wave": 10,
            "round": 3,
            "tranche": "plan16-requalification",
            "request_sha256": request_sha,
            "batch_sha256": sealed_response,
            "provenance": "synthetic",
        },
        error is not None,
    )
    seed = stop.ledger.config["review_seed"]
    frame = pl.DataFrame([attempt])
    key = review.build_review_key(frame, set(), seed=seed)
    handoffs = {
        phase: packet.row(0, named=True)
        for phase, packet in zip(
            review.PASSES, packets(key, frame, seed=seed), strict=True
        )
        if packet.height
    }
    verify_screen = existing_only or response_exists or reopening
    try:
        if _owned_path(root, TARGET_EVIDENCE_HOLD).exists():
            raise ValueError("Scoped screen custody was lost")
        screen_sha = _publish_node(
            root,
            TARGET_SCREEN,
            {"attempt.json": _json(attempt), "review-key.json": _json(key.to_dicts())},
            {"response": sealed_response},
            existing_only=verify_screen,
        )
        for phase, packet in handoffs.items():
            _publish_node(
                root,
                f"target-{phase}",
                {"packet.json": _json(packet)},
                {"screen": screen_sha},
                existing_only=verify_screen,
            )
    except (OSError, ValueError):
        if not verify_screen:
            raise
        reason = "screen_evidence_loss"
        _seal_evidence_loss(
            root, request_sha, TARGET_EVIDENCE_HOLD, existing_only=existing_only
        )
        return (
            {
                **attempt,
                "active": False,
                "mechanically_eligible": False,
                "rejection_reasons": [reason],
            },
            key,
            {},
            None,
            roles,
        )
    return attempt, key, handoffs, screen_sha, roles


def prepare_target_reviews(
    stop: Wave10Stop, run: Path, decision: ScopeDecision, response: dict | None
):
    """Seal one response and return isolated, per-reviewer blind packets."""
    root = _scope_root(stop, run)
    with _target_lock(root):
        _verified_scope(stop, root, decision)
        _require_review_custody(root)
        return _target_response(stop, root, decision, response, reopening=False)[2]


def _require_review_custody(root):
    if _owned_path(root, TARGET_REVIEW_HOLD).exists():
        raise ValueError("Scoped review custody was lost")


def _candidate_audit(decision, attempt, audit, auditor_id):
    _fields(
        audit,
        "auditor_id example_id description_sha256 operation_id incumbent_id reference_locator "
        "operation_confirmed primary_work_confirmed substantive_contrast cue boundary_confirmed",
        "candidate activity audit",
    )
    checks = (
        "operation_confirmed",
        "primary_work_confirmed",
        "substantive_contrast",
        "boundary_confirmed",
    )
    if (
        review._identity(audit["auditor_id"]) != auditor_id
        or audit["incumbent_id"] != decision.incumbent_id
        or any(type(audit[field]) is not bool for field in checks)
        or audit["example_id"] != attempt["example_id"]
        or audit["description_sha256"] != review._text_digest(attempt["description"])
        or audit["operation_id"] != attempt["activity_id"]
        or audit["reference_locator"]
        != decision.source["second_activity"]["source_locator"]
        or not _has_text(audit["cue"])
    ):
        raise ValueError("Independent candidate activity audit has invalid provenance")
    return all(audit[field] for field in checks)


def _target_review(
    stop, root, decision, attempt, key, handoffs, screen_sha, roles, *, existing_only
):
    reopening = existing_only or any(
        _owned_path(root, stage).exists()
        for stage in (TARGET_REVIEW_COMMITMENT, TARGET_REVIEW, TARGET_QUALIFICATION)
    )
    try:
        return _review_decision(
            stop,
            root,
            decision,
            attempt,
            key,
            handoffs,
            screen_sha,
            roles,
            reopening=reopening,
        )
    except (OSError, KeyError, TypeError, ValueError):
        if existing_only or not reopening:
            raise
        _publish_node(
            root,
            TARGET_REVIEW_HOLD,
            {
                "status.json": _json(
                    {"status": "hold", "reason": "review_evidence_loss"}
                )
            },
            {"requests": attempt["request_sha256"], "screen": screen_sha},
        )
        raise ValueError("Scoped review custody was lost") from None


def _review_decision(
    stop, root, decision, attempt, key, handoffs, screen_sha, roles, *, reopening
):
    if reopening:
        receipt_path = _owned_path(root, f"{TARGET_REVIEW}/receipt.json")
        _, archived = _receipt_files(
            root, TARGET_REVIEW, _hash(receipt_path.read_bytes())
        )
        archived_records = json.loads(archived["reviews.json"])

    def read_record(name):
        if reopening:
            return archived_records.get(name.replace("-", "_"))
        return _scope_input(root, name, required=False)

    records = {}
    reason = "mechanical_failure"
    reviewed = None
    try:
        if handoffs:
            config = review._reference_config(stop.ledger)
            digest = review._text_digest(attempt["description"])
            for phase, packet in handoffs.items():
                row = read_record(phase)
                _fields(row, " ".join(sorted(review.JUDGMENT)), "blind vote")
                if review._identity(row["reviewer_id"]) != roles[
                    phase
                ] or not _has_text(row["rationale"]):
                    raise ValueError("Invalid blind reviewer identity or rationale")
                review._validate_pass([row], [packet], phase, config, {digest: set()})
                records[phase] = row
            if all(row["assigned_code"] == TARGET_CODE for row in records.values()):
                audit = read_record("candidate-activity")
                confirmed = _candidate_audit(
                    decision, attempt, audit, roles["candidate_activity"]
                )
                records["candidate_activity"] = audit
                if confirmed:
                    reason = "qualified"
                    reviewed = {
                        **key.row(0, named=True),
                        "assigned_code": TARGET_CODE,
                        "outcome": "exact",
                        "description_sha256": digest,
                        "independent_exact": True,
                        "sequence": TERMINAL_SEQUENCE + 1,
                        "generated_sequence": TERMINAL_SEQUENCE + 1,
                        "dispatch_review_sequence": TERMINAL_SEQUENCE,
                    }
                else:
                    reason = "activity_not_confirmed"
            else:
                reason = "labels_not_both_exact"
    except (TypeError, KeyError, ValueError):
        reason = "invalid_or_incomplete_review_evidence"
    files = {
        "reviews.json": _json(records),
        "disposition.json": _json({"reason": reason}),
    }
    # Consume the decision before publication so an interrupted or lost seal
    # cannot be rebuilt from the mutable submissions.
    commitment = _publish_node(
        root,
        TARGET_REVIEW_COMMITMENT,
        {"commitment.json": _json({name: _hash(raw) for name, raw in files.items()})},
        {"requests": attempt["request_sha256"], "screen": screen_sha},
        existing_only=reopening,
    )
    review_sha = _publish_node(
        root,
        TARGET_REVIEW,
        files,
        {"screen": screen_sha, "commitment": commitment},
        existing_only=reopening,
    )
    if reviewed:
        reviewed["judgment_sha256"] = review_sha
    return reason, reviewed, review_sha


def qualify_target(
    stop: Wave10Stop, run: Path, decision: ScopeDecision
) -> TargetEvidence:
    """Seal a zero-request exception or the adjudicated result of the single scoped attempt."""
    root = _scope_root(stop, run)
    with _target_lock(root):
        _verified_scope(stop, root, decision)
        return _qualify_target(stop, root, decision)


def _qualify_target(stop, root, decision, *, existing_only=False):
    """Compare the complete existing seal when called from independent replay."""
    _require_review_custody(root)
    if existing_only:
        _owned_path(root, f"{TARGET_QUALIFICATION}/receipt.json").stat()
    parents = _scope_parents(decision)
    attempt = judgment = displaced = None
    count = 0
    if decision.disposition == "second_activity" and decision.slot is not None:
        response_path = _owned_path(root, f"{TARGET_RESPONSE}/response.json")
        reopening = response_path.exists()
        response = json.loads(response_path.read_bytes()) if reopening else None
        attempt, key, handoffs, screen_sha, roles = _target_response(
            stop,
            root,
            decision,
            response,
            reopening=reopening,
            existing_only=existing_only,
        )
        if screen_sha is None:
            reason = (
                "response_evidence_loss" if attempt is None else "screen_evidence_loss"
            )
            hold_stage = (
                TARGET_RESPONSE_HOLD if attempt is None else TARGET_EVIDENCE_HOLD
            )
            hold = _owned_path(root, f"{hold_stage}/receipt.json")
            parents.update(evidence_hold=_hash(hold.read_bytes()))
        else:
            reason, judgment, review_sha = _target_review(
                stop,
                root,
                decision,
                attempt,
                key,
                handoffs,
                screen_sha,
                roles,
                existing_only=existing_only,
            )
            parents.update(screen=screen_sha, reviews=review_sha)
        count = 1
        if judgment:
            displaced = decision.incumbent_id
    else:
        for stage in (
            TARGET_REQUESTS,
            TARGET_RESPONSE_COMMITMENT,
            TARGET_RESPONSE,
            *TARGET_DESCENDANTS[:-1],
        ):
            if _owned_path(root, stage).exists():
                raise ValueError(
                    "Zero-request scope conflicts with prior target attempt evidence"
                )
        reason = {
            "scope_exception": "scope_exception",
            "second_activity": "all_slots_reserved",
            "hold": "source_hold",
        }[decision.disposition]
    status = "pass" if reason in {"scope_exception", "qualified"} else "hold"
    outcome = {
        "schema_version": 1,
        "code": TARGET_CODE,
        "status": status,
        "disposition": decision.disposition,
        "reason": reason,
        "request_count": count,
        "displaced_id": displaced,
    }
    if judgment:
        attempt = {**attempt, "activity_sha256": parents["reviews"]}
    files = {
        "outcome.json": _json(outcome),
        "crosswalk.json": _json(decision.crosswalk),
        "attempt.json": _json(attempt),
        "judgment.json": _json(judgment),
    }
    digest = _publish_node(
        root, TARGET_QUALIFICATION, files, parents, existing_only=existing_only
    )
    return TargetEvidence(
        decision,
        status,
        count,
        decision.crosswalk,
        root / TARGET_QUALIFICATION / "receipt.json",
        digest,
        attempt,
        judgment,
        displaced,
    )
