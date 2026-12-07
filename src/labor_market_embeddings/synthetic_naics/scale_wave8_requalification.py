"""Verify the signed Wave 8 stop and derive the pre-exclusion requirements."""

import json
import os
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_release
from . import scale_wave8_execution as execution
from .cli import _hash, _json
from .scale_resume import _owned_bytes
from .scale_wave7_requalification import _audited_incumbents, _receipt_files

RUN_NAME = "scale-2022-wave8-requalification"
ASSEMBLY = "0d7bd520724567cdf1f76e87c585411f214cd0f9cefbba5905f0c49817022311"
RELEASE = "efd41bba658de8aa40465d954ecb5e9516332f0deac60e3143622d64aade5328"
HELD_TRANCHES = ("w008-r1-initial", "w008-r2-repair")
RUN = execution.RUN_NAME
ASSEMBLY_PATH = f"{RUN}/assemblies/{ASSEMBLY}"
RELEASE_PATH = f"{RUN}/releases/{RELEASE}"
QUALIFICATION = f"{RUN}/qualifications/w008-r2-repair"
HANDOFF = "scale-2022-wave8-handoffs/round-2"
PINS = {
    f"{QUALIFICATION}/receipt.json": "79e56814e7b43ade7e273a194778e2730dbff3acd58ce8dbb4a50d186d1f3903",
    f"{ASSEMBLY_PATH}/receipt.json": "c03109bec28445898526b6604098dadbc2e50af1eaee5caaf301da1f17770c62",
    f"{ASSEMBLY_PATH}/candidates.jsonl": "12ac01afa2df48a06ca99e33e29070408c2816ff9bd016816fbc2b8a8e57ace1",
    f"{ASSEMBLY_PATH}/comparison-template.json": "78a461407e299c2766b488722419202d03d9bde4868e6593f427f5f43119ef84",
    f"{RELEASE_PATH}/receipt.json": "062bd05c18ae9296bed3a812c95ab6cf14efba86efbaa1021255ff0c0d4152b3",
    f"{HANDOFF}/comparison.json": "831726b45944040f550b8bd310601b929053bb47f8a6be78618d52a2d1558bbe",
    f"{HANDOFF}/cold-replay.json": "505d31d17884582e3fcc5c4efd7716db470b107505eb0fbe41182eb52aa12c3b",
    "scale-2022-wave7-requalification/operator/pass.json": "74847b6b54e691f69dafacc04807bf85d28c14acfaaec3b3a661d18f96d0df74",
    "scale-2022/manifest.parquet": "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195",
    "scale-2022/references.parquet": "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125",
}


@dataclass(frozen=True)
class Wave8Stop:
    artifact_root: Path
    ledger: execution.Wave8Execution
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
    for arm, count, validation, test in (
        ("baseline", 0, (0, 0), (0, 0)),
        ("augmented", 19837, (1, 0), (3, 1)),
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
        summary["wave"] != 8
        or summary["dispatch"] != "w008-r2-repair"
        or summary["decision"] != "pass"
        or len(summary["quota_deficits"]) != 163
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


def check_protection(protection, selected):
    """Require predecessor, boundary, code and activity support in a selection."""
    ids = set(selected["example_id"])
    if (
        not ids.issuperset(protection["predecessor_ids"])
        or set(selected["code"]) != set(protection["opened_codes"])
        or any(ids.isdisjoint(group) for group in protection["boundary_groups"])
        or any(
            sum(
                not ids.isdisjoint(group)
                for group in protection["activities"][code].values()
            )
            < minimum
            for code, minimum in protection["required_activity_counts"].items()
        )
    ):
        raise ValueError("Selection fails the signed protection requirements")


def _protection(ledger, corpus, summary, pins, resolution):
    selected = {r["example_id"]: r for r in corpus.iter_rows(named=True)}
    previous = ledger.opening.corpus
    carried = corpus.filter(
        pl.col("example_id").is_in(previous["example_id"].implode())
    )
    opened = ledger.manifest.filter(pl.col("wave") <= 8)["code"].unique()
    if (
        len(selected) != corpus.height
        or corpus.height != 19837
        or len(opened) != 800
        or previous.height != 17427
        or not carried.equals(previous)
    ):
        raise ValueError("Unexpected cumulative selection")
    fresh_codes = set(ledger.manifest.filter(pl.col("wave") == 8)["code"])
    groups = _activity_groups(ledger.root, pins, selected)
    if set(groups) != fresh_codes or len(fresh_codes) != 100:
        raise ValueError("Incomplete Wave 8 activity inventory")
    required = {
        code: 1 if summary["activity_coverage"][code]["scope_exception"] else 2
        for code in fresh_codes
    }
    boundaries = []
    for pair in summary["recurring_pairs"]:
        if pair["status"] != "resolved":
            raise ValueError("Unresolved held boundary")
        for code in pair["affected_codes"]:
            ids = {
                resolution[rid]
                for rid in pair["resolution_review_ids"][code]
                if rid in resolution and resolution[rid] in selected
            }
            ids = {
                eid
                for eid in ids
                if selected[eid]["code"] == code
                and selected[eid]["format"] == "close_code"
            }
            if (
                code == "562219"
                and pair["codes"] == ["325315", "562219"]
                and len(ids) != 1
            ):
                raise ValueError("Missing signed Plan 13 close witness")
            boundaries.append(sorted(ids))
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


def _repeat_comparison(assembly, output):
    upstream = Path(os.environ["NAICS_EMBEDDER_REPO"])
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            scale_release.__name__,
            "--candidates",
            str(assembly / "candidates.jsonl"),
            "--template",
            str(assembly / "comparison-template.json"),
            "--data-dir",
            str(upstream / "data"),
            "--roles-csv",
            str(upstream / "conf/data/index_roles.csv"),
            "--upstream-repo",
            str(upstream),
            "--output",
            str(output),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def verify_wave8_stop(artifact_root: Path) -> Wave8Stop:
    """Rebuild the held assembly, counts-only comparison and release in fresh custody."""
    root = Path(artifact_root).absolute()
    fixed = {path: _owned_bytes(root, path, pin) for path, pin in PINS.items()}
    assembly, release = root / ASSEMBLY_PATH, root / RELEASE_PATH
    replay = json.loads(fixed[f"{HANDOFF}/cold-replay.json"])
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
            raise ValueError("Unexpected Wave 8 request inventory")
        for round_no, tranche, count in ((1, "initial", 2500), (2, "repair", 236)):
            _, _, request, _ = ledger.read_requests(8, round_no, tranche)
            if request["attempted"] != count:
                raise ValueError("Unexpected Wave 8 attempts")
        if report["counts"]["attempted"] != 18901 + 2500 + 236:
            raise ValueError("Unexpected cumulative attempt ledger")
        protection = _protection(
            ledger,
            corpus,
            summary,
            parent["qualification_sha256"],
            report["wave_qualifications"][-1]["resolution_examples"],
        )
        _, screen = _receipt_files(
            ledger.root, "screens/w008-r2-repair", parent["screen_sha256"]
        )
        attempts = pl.read_ndjson(screen["screened.jsonl"], infer_schema_length=None)
        if attempts.height != report["counts"]["screened"]:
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
        return Wave8Stop(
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
