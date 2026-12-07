"""Verify the signed Wave 9 stop and derive the pre-exclusion requirements."""

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release
from . import scale_wave9_execution as execution
from .cli import _hash, _json
from .scale_resume import _owned_bytes
from .scale_wave7_requalification import _audited_incumbents, _receipt_files
from .scale_wave8_requalification import _repeat_comparison, check_protection

RUN_NAME = "scale-2022-wave9-requalification"
ASSEMBLY = "2ee86418c574291fb2b99cee1a507a35ac2873c8b0d71500ea1b0260d06c505d"
RELEASE = "262e13bf157dc5365bd48545cdadad90d6a7882403be6ae08912b64f5787769a"
HELD_TRANCHES = ("w009-r1-initial", "w009-r2-repair")
RUN = execution.RUN_NAME
ASSEMBLY_PATH = f"{RUN}/assemblies/{ASSEMBLY}"
RELEASE_PATH = f"{RUN}/releases/{RELEASE}"
QUALIFICATION = f"{RUN}/qualifications/w009-r2-repair"
HANDOFF = "scale-2022-wave9-handoffs/round-2"
PINS = {
    "scale-2022-wave8-requalification/scoped-pass/receipt.json": "9491d1b17a19ffcb4b971567e4309d8f7989f0921c02cbf4c09a0f0a52b53255",
    "scale-2022-wave9-execution/requests/w009-r1-initial/receipt.json": "df2725016fca93ec4673fd63d1a71897119734feb5761db29d1e8771870d095c",
    "scale-2022-wave9-execution/requests/w009-r2-repair/receipt.json": "4664b414cd78a52e1630acf0c5a1fd8f8b41ec7aeb28094344c2f95611cff5c4",
    "scale-2022-wave9-execution/qualifications/w009-r2-repair/receipt.json": "63563204033a52ec13bb64145f296517e222e2856405e1e7ca99fab21b570be3",
    f"{ASSEMBLY_PATH}/receipt.json": "3b65b7a34d2c0ff9f0824ad84d840941a55f487633c378ce8c3a1ceb09d080d8",
    f"{ASSEMBLY_PATH}/candidates.jsonl": "78708b6d057a3f1201c212655017c16c5a146455720003750cfda01728e49473",
    f"{ASSEMBLY_PATH}/comparison-template.json": "31accc7693d42b5a00a4dd305cd367c05b9897a2b4cb70e6420f84b5411a8b00",
    f"{RELEASE_PATH}/receipt.json": "f9591f40f9e018ce5a63ef78bfead8fd33c0cb291b45ccff9a6c1d10e9fe2f07",
    f"{RELEASE_PATH}/corpus.parquet": "a547900694d71ae0913cc3d75ff1a62b19ef8fcfc39cceb6ac6cc6c710792061",
    f"{RELEASE_PATH}/report.json": "b02afa001549ae1e17ed8a6e64af35e9f97462035e46094eefabf06433f2d087",
    "scale-2022-wave9-handoffs/round-2/comparison.json": "b94ed812e942e8c08bcbc49b72068d77aa5ac76d0eb0486dbd8fe5181b19ba51",
    "scale-2022-wave9-handoffs/round-2/verified-replay.json": "1f2e9cd27987bbdedb70c5795f393d6db1d110805297851bb279769db5bd6ebe",
    "scale-2022/manifest.parquet": "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195",
    "scale-2022/references.parquet": "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125",
    "scale-2022/config.json": "a8061cdf9ea0b1d43573950acbd07ff15daec2829e96b7f58d8e3f0d14ef1fe4",
}


@dataclass(frozen=True)
class Wave9Stop:
    artifact_root: Path
    ledger: execution.Wave9Execution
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


def _check_counts(evidence):
    if set(evidence) != {
        "baseline",
        "augmented",
        "assembly_sha256",
        "baseline_sha256",
        "input_sha256",
        "schema_version",
    }:
        raise ValueError("Unexpected held comparison inventory")
    for arm, count, validation, test in (
        ("baseline", 0, (0, 0), (0, 0)),
        ("augmented", 22232, (1, 0), (0, 1)),
    ):
        record = evidence[arm]
        expected = {
            role: {"exact": exact, "near_duplicate": near}
            for role, (exact, near) in (("validation", validation), ("test", test))
        }
        if (
            record["candidate_count"] != count
            or record["role_counts"] != {"validation": 4042, "test": 3013}
            or record["match_counts"] != expected
        ):
            raise ValueError("Unexpected held comparison inventory")


def _check_terminal(summary):
    if (
        summary["wave"] != 9
        or summary["dispatch"] != "w009-r2-repair"
        or summary["decision"] != "pass"
        or len(summary["quota_deficits"]) != 268
    ):
        raise ValueError("Unexpected held qualification")


def _activity_groups(root, pins, selected):
    judgments, accepted = {}, {}
    for tranche in HELD_TRANCHES:
        key = f"qualifications/{tranche}"
        pin = pins[f"{key}/receipt.json"]
        receipt, files = _receipt_files(root, key, pin)
        label_pin = receipt["parents"]["review-labels"]
        _, labels = _receipt_files(root, f"review-labels/{tranche}", label_pin)
        for line in labels["judged.jsonl"].splitlines():
            row = json.loads(line)
            judgments[row["review_id"]] = {**row, "receipt_sha256": label_pin}
        for line in files["activities.jsonl"].splitlines():
            audit = json.loads(line)
            accepted[audit["code"]] = _audited_incumbents(
                audit, judgments, selected, pin
            )
    groups = {}
    for code, ids in accepted.items():
        activities = defaultdict(list)
        for eid in sorted(ids):
            activities[selected[eid]["activity_id"]].append(eid)
        groups[code] = dict(activities)
    return groups


def _boundary_groups(recurring, resolution, selected, groups, repair_pin):
    boundaries = []
    repair_pairs = {("325611", "325620"), ("332618", "332999")}
    pairs = {tuple(pair["codes"]) for pair in recurring}
    if len(pairs) != 14 or len(recurring) != 14 or not repair_pairs <= pairs:
        raise ValueError("Unexpected recurring pair inventory")
    for pair in recurring:
        if (
            pair["status"] != "resolved"
            or not pair["affected_codes"]
            or set(pair["affected_codes"]) != set(pair["resolution_review_ids"])
        ):
            raise ValueError("Unresolved held boundary")
        for code in pair["affected_codes"]:
            ids = {
                resolution[rid]
                for rid in pair["resolution_review_ids"][code]
                if rid in resolution and resolution[rid] in selected
            }
            alternative = next(c for c in pair["codes"] if c != code)
            ids = {
                eid
                for eid in ids
                if selected[eid]["code"] == code
                and selected[eid]["format"] == "close_code"
                and selected[eid]["alternative_code"] == alternative
            }
            if tuple(pair["codes"]) in repair_pairs:
                accepted = set().union(*groups[code].values())
                ids = {
                    eid
                    for eid in ids & accepted
                    if selected[eid]["activity_sha256"] == repair_pin
                }
            boundaries.append(sorted(ids))
    return boundaries


def _protection(ledger, corpus, summary, pins, resolution):
    selected = {r["example_id"]: r for r in corpus.iter_rows(named=True)}
    previous = ledger.opening.corpus
    carried = corpus.filter(
        pl.col("example_id").is_in(previous["example_id"].implode())
    )
    opened = ledger.manifest.filter(pl.col("wave") <= 9)["code"].unique()
    if (
        len(selected) != corpus.height
        or corpus.height != 22232
        or len(opened) != 900
        or corpus["description"].n_unique() != 22232
        or ledger.manifest.filter(pl.col("wave") > 9).height * 25 != 2800
        or previous.height != 19833
        or not carried.equals(previous)
    ):
        raise ValueError("Unexpected cumulative selection")
    fresh_codes = set(ledger.manifest.filter(pl.col("wave") == 9)["code"])
    groups = _activity_groups(ledger.root, pins, selected)
    if set(groups) != fresh_codes or len(fresh_codes) != 100:
        raise ValueError("Incomplete Wave 9 activity inventory")
    required = {
        code: 1 if summary["activity_coverage"][code]["scope_exception"] else 2
        for code in fresh_codes
    }
    for code, minimum in required.items():
        coverage = summary["activity_coverage"][code]
        if not coverage["passes"]:
            raise ValueError("Failed held activity coverage")
        if minimum == 1 and (
            len(coverage["confirmed_activity_ids"]) != 1
            or set(groups[code]) != set(coverage["confirmed_activity_ids"])
            or set(groups[code]) != set(ledger.design[code]["activities"])
        ):
            raise ValueError("Invalid held scope exception evidence")
    boundaries = _boundary_groups(
        summary["recurring_pairs"],
        resolution,
        selected,
        groups,
        pins["qualifications/w009-r2-repair/receipt.json"],
    )
    protection = {
        "predecessor_ids": sorted(previous["example_id"]),
        "opened_codes": sorted(opened),
        "boundary_groups": boundaries,
        "activities": groups,
        "required_activity_counts": required,
    }
    check_protection(protection, corpus)
    return protection


class _ReceiptReplay:
    """Use the execution adapter with an existing-only, byte-comparing output sink."""

    def __init__(self, ledger):
        self.ledger = ledger

    def __getattr__(self, name):
        return getattr(self.ledger, name)

    def _publish_node(self, key, metadata, files):
        path = f"{RUN}/{key}"
        if path not in (ASSEMBLY_PATH, RELEASE_PATH):
            raise ValueError("Held replay produced an unexpected artifact")
        receipt, archived = _receipt_files(
            self.root.parent, path, PINS[f"{path}/receipt.json"]
        )
        rebuilt = {
            "schema_version": 1,
            "stage": key.split("/")[0],
            "prepare_sha256": self.prepare_sha256,
            **metadata,
            "files": {name: _hash(raw) for name, raw in files.items()},
        }
        if files != archived or _hash(_json(rebuilt)) != PINS[f"{path}/receipt.json"]:
            raise ValueError("Held replay differs from archived artifact")
        return receipt


def verify_wave9_stop(artifact_root: Path) -> Wave9Stop:
    """Rebuild the held assembly, counts-only comparison and release in fresh custody."""
    root = Path(artifact_root).absolute()
    fixed = {path: _owned_bytes(root, path, pin) for path, pin in PINS.items()}
    assembly, release = root / ASSEMBLY_PATH, root / RELEASE_PATH
    replay = json.loads(fixed[f"{HANDOFF}/verified-replay.json"])
    for stage, directory in (("assembly", assembly), ("release", release)):
        if replay[stage] != str(directory):
            raise ValueError("Unexpected held replay path")
        for name, digest in replay["digests"][stage].items():
            _owned_bytes(directory, name, digest)
    parent, _ = _receipt_files(
        root, ASSEMBLY_PATH, PINS[f"{ASSEMBLY_PATH}/receipt.json"]
    )
    _, files = _receipt_files(root, RELEASE_PATH, PINS[f"{RELEASE_PATH}/receipt.json"])
    _, qualification = _receipt_files(
        root, QUALIFICATION, PINS[f"{QUALIFICATION}/receipt.json"]
    )
    corpus = pl.read_parquet(files["corpus.parquet"])
    report = json.loads(files["report.json"])
    summary = json.loads(qualification["summary.json"])
    comparison = fixed[f"{HANDOFF}/comparison.json"]
    _check_terminal(summary)
    _check_counts(json.loads(comparison))
    with execution.verified_execution(root / RUN) as ledger:
        if set(ledger._names("requests")) != set(HELD_TRANCHES):
            raise ValueError("Unexpected Wave 9 request inventory")
        for round_no, tranche, count in ((1, "initial", 2500), (2, "repair", 242)):
            _, _, request, _ = ledger.read_requests(9, round_no, tranche)
            if request["attempted"] != count:
                raise ValueError("Unexpected Wave 9 attempts")
        if report["counts"]["attempted"] != 24379:
            raise ValueError("Unexpected cumulative attempt ledger")
        protection = _protection(
            ledger,
            corpus,
            summary,
            parent["qualification_sha256"],
            report["wave_qualifications"][-1]["resolution_examples"],
        )
        _, screen = _receipt_files(
            ledger.root, "screens/w009-r2-repair", parent["screen_sha256"]
        )
        attempts = pl.read_ndjson(screen["screened.jsonl"], infer_schema_length=None)
        if attempts.height != 24379 or attempts["example_id"].n_unique() != 24379:
            raise ValueError("Incomplete cumulative attempt ledger")
        replay_ledger = _ReceiptReplay(ledger)
        with TemporaryDirectory() as temporary:
            if scale_release.publish_local(replay_ledger) != assembly:
                raise ValueError("Held assembly replay differs")
            output = Path(temporary) / "comparison.json"
            # Compare private copies of exactly the handoff bytes verified above.
            for name in ("candidates.jsonl", "comparison-template.json"):
                (output.parent / name).write_bytes(fixed[f"{ASSEMBLY_PATH}/{name}"])
            _repeat_comparison(output.parent, output)
            if output.read_bytes() != comparison:
                raise ValueError("Held comparison replay differs")
            if (
                scale_release.publish_local(
                    replay_ledger, report=True, comparison_path=output
                )
                != release
            ):
                raise ValueError("Held release replay differs")
        return Wave9Stop(
            root,
            ledger,
            assembly,
            release,
            corpus,
            ledger.manifest,
            ledger.references,
            attempts,
            summary,
            report,
            ASSEMBLY,
            PINS[f"{ASSEMBLY_PATH}/candidates.jsonl"],
            PINS[f"{ASSEMBLY_PATH}/comparison-template.json"],
            protection,
        )
