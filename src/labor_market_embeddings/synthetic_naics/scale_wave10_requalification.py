"""Rebuild the signed Wave 10 stop without changing its immutable evidence."""

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release
from . import scale_wave10_execution as execution
from .cli import _hash, _json
from .scale_ledger import _dispatch
from .scale_resume import _owned_bytes
from .scale_review import ReviewHistory, _combine, _frame, _joined
from .scale_wave7_requalification import _audited_incumbents, _receipt_files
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


def _read_history(ledger):
    """Recover complete accepted evidence through the pinned qualification chain."""
    history = ledger.opening.review_history()
    activities = {row["code"]: row for row in history.activities.iter_rows(named=True)}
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
