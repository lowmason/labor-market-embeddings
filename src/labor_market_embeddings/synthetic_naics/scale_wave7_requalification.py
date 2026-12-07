"""Verify the stopped Wave 7 evidence and freeze the signed Plan 13 tranche."""

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from . import scale_wave7_execution as execution
from .cli import _hash, _json, _publish
from .scale_ledger import SLOT_FORMAT
from .scale_requalification import _owned_path
from .scale_resume import _owned_bytes

AUDIT_SHA256 = "397cc61a95fb9ed52cc7bdbd40f243a3bdb2e010d7e74dbd740d05e310652c88"
DESIGN_SHA256 = "0dccaacbd1d32b4fe6d75c8dc31299d40d89d121baddbc1fda14d4f777dd651f"
RUN_NAME = "scale-2022-wave7-requalification"
DIVERSITY = frozenset(
    [
        "311613",
        "424120",
        "424130",
        "424210",
        "424310",
        "424340",
        "424350",
        "424420",
        "424430",
        "424440",
        "424450",
        "424460",
        "424480",
        "424510",
        "449110",
        "449210",
        "456199",
        "457210",
        "458210",
        "459110",
        "459120",
        "459130",
        "459210",
        "459420",
    ]
)
CODES = DIVERSITY | {"562219"}
CLOSE_LOCATORS = frozenset(
    {
        "2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!1725",
        "2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!499",
        "2022_NAICS_Index_File.xlsx:2022NAICS!17835",
    }
)
_RELEASE = "e69adebc65ddd0fce2b87fdb200cb7bc674784232b5fd3be8034d94a2bb039ee"
_HANDOFF = "scale-2022-wave7-handoffs/round-3"
_PINS = {
    f"{_HANDOFF}/cold-replay.json": "f9ba05619fda7e29f598df3719acfcf07c472cda7860256dcd60b9f026c327af",
    f"{_HANDOFF}/comparison.json": "c7de818fc2d1cc0682c0159b26616f97f2cc62811a65bb0f7fc1def2d53c8d3c",
    "scale-2022/manifest.parquet": "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195",
    "scale-2022/references.parquet": "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125",
}
_ROUND_PINS = {
    "requests": (
        execution.INITIAL_SHA256,
        "8f608e9a9a9adde8337cea1e90dd18a1cb575a890a51efdaad8158af3f5dc989",
        "caf73d1013e1adeae0a7cf69b08d71bdfb7cd1af16f40afe6954ffe600faabb6",
    ),
    "qualifications": (
        "54d15e6b61093b46288df55b6e96d0fc8318a6413248e0f71a90fb6df56a4d96",
        "3d544d4c4e5f29158c59231dc4a2d320864120ef7374f818343fa0d0dcd975c5",
        "3ff262c34d794f78b31d1a64714e2d42fe88046024993cdd35bc469f75adf775",
    ),
    "screens": (
        "14db6e5404c330418b0759160a3d8c93c9c30886980688fa9eab78c090951453",
        "1a4b20b17cbbca6fcb4ce1b4790b82b643d5030a023ff850afc1c0b133e790a2",
        "bb33c6d42a79c2019412721301758f536b92d826ea3ca71d1f6ae0dbd8addfde",
    ),
}


@dataclass
class Source:
    pins: dict
    slots: dict
    locators: dict
    protected: set
    audited: dict
    ledger: object = None


def _receipt_files(root, key, digest):
    node = _owned_path(root, key)
    receipt = json.loads(_owned_bytes(node, "receipt.json", digest))
    if {p.name for p in node.iterdir()} != {"receipt.json", *receipt["files"]}:
        raise ValueError(f"Unexpected inventory at {key}")
    return receipt, {
        name: _owned_bytes(node, name, sha) for name, sha in receipt["files"].items()
    }


def _check_stop(summary):
    pairs = summary["recurring_pairs"]
    opened = [p for p in pairs if p["status"] == "open"]
    first = summary["first_round"]
    if not (
        summary["decision"] == "stop"
        and summary["sequence"] == 27
        and set(summary["pending_semantic_codes"])
        == set(summary["exhausted_semantic_codes"])
        == CODES
        and {c for c, a in summary["activity_coverage"].items() if not a["passes"]}
        == DIVERSITY
        and not any(
            summary[k]
            for k in (
                "failed_rate_waves",
                "deferred_semantic_codes",
                "unrepairable_semantic_codes",
            )
        )
        and len(opened) == 1
        and len(pairs) == 9
        and sum(p["status"] == "resolved" for p in pairs) == 8
        and opened[0]["codes"] == ["325315", "562219"]
        and opened[0]["affected_codes"] == ["562219"]
        and opened[0]["latest_distinct_miss"] == 27
        and summary["activity_coverage"]["325315"]["scope_exception"]
        and (first["attempted"], first["eligible"], first["overall"]["exact"])
        == (2500, 2495, 2447)
        and all(rate["passes"] for rate in first["by_format"].values())
        and len(summary["quota_deficits"]) == 69
    ):
        raise ValueError("Source differs from the Plan 13 stop")


def _last_activity_witnesses(selected, audited):
    witnesses = defaultdict(list)
    for code, activity, eid in selected.select(
        "code", "activity_id", "example_id"
    ).iter_rows():
        if eid in audited.get(code, set()):
            witnesses[code, activity].append(eid)
    return {ids[0] for ids in witnesses.values() if len(ids) == 1}


def _audited_incumbents(audit, judgments, selected, qualification):
    code = audit["code"]
    if audit["independent_of_generation"] is not True:
        return set()
    confirmed = set(audit["confirmed_activity_ids"])
    accepted = set()
    for review_id in set(audit["review_ids"]) - set(audit["rejected_review_ids"]):
        judgment = judgments.get(review_id)
        if (
            judgment is None
            or judgment["outcome"] != "exact"
            or judgment["assigned_code"] != code
        ):
            continue
        eid = judgment["example_id"]
        row = selected.get(eid)
        if (
            row
            and row["code"] == code
            and row["activity_id"] in confirmed
            and row["activity_sha256"] == qualification
            and row["judgment_sha256"] == judgment["receipt_sha256"]
            and _hash(row["description"].encode()) == judgment["description_sha256"]
        ):
            accepted.add(eid)
    return accepted


def verify_source(parent_root):
    """Reopen immutable evidence, including all historical attempt payloads."""
    root = Path(parent_root).absolute()
    if root != root.resolve() or root.name != execution.RUN_NAME:
        raise ValueError("Unexpected Wave 7 parent")
    ledger = execution.open_execution(root)
    fixed = {
        name: _owned_bytes(root.parent, name, digest) for name, digest in _PINS.items()
    }
    replay = json.loads(fixed[f"{_HANDOFF}/cold-replay.json"])
    if Path(replay["release"]) != root / "releases" / _RELEASE:
        raise ValueError("Unexpected cumulative release")
    archived = {}
    for stage in ("assembly", "release"):
        directory = Path(replay[stage])
        if (
            directory.parent
            != root / {"assembly": "assemblies", "release": "releases"}[stage]
        ):
            raise ValueError("Unexpected replay location")
        for name, digest in replay["digests"][stage].items():
            archived[stage, name] = _owned_bytes(
                root, directory.relative_to(root) / name, digest
            )
    corpus = archived["release", "corpus.parquet"]
    if (
        _hash(corpus)
        != "c29bf8455a95713ce23ba39927bc32e5a6a482da3c6b5d8c9c10682b53e1eb8c"
    ):
        raise ValueError("Unexpected Wave 7 corpus")
    selected = pl.read_parquet(corpus)
    selected_by_id = {
        r["example_id"]: r
        for r in selected.filter(pl.col("code").is_in(CODES)).iter_rows(named=True)
    }
    pins = dict(_PINS)
    pins[execution.OPENING_PASS] = execution.PASS_SHA256
    pins["corpus.parquet"] = _hash(corpus)
    judgments = {}
    accepted = defaultdict(set)
    for index, tranche in enumerate(execution.TRANCHES):
        for stage, hashes in _ROUND_PINS.items():
            key = f"{stage}/{tranche}"
            receipt, files = _receipt_files(root, key, hashes[index])
            pins[key] = hashes[index]
            if stage == "screens":
                for parent, digest in receipt["parents"].items():
                    if parent.startswith("responses/"):
                        _receipt_files(root, parent, digest)
            if stage == "qualifications":
                summary = json.loads(files["summary.json"])
                audits = [
                    json.loads(line) for line in files["activities.jsonl"].splitlines()
                ]
                # The signed qualification binds all preceding review stages by digest.
                pending = list(receipt["parents"].items())
                seen = set()
                while pending:
                    name, digest = pending.pop()
                    if (name, digest) in seen:
                        continue
                    seen.add((name, digest))
                    review, payloads = _receipt_files(root, f"{name}/{tranche}", digest)
                    pending.extend(review["parents"].items())
                    if name == "review-labels":
                        for line in payloads["judged.jsonl"].splitlines():
                            row = json.loads(line)
                            judgments[row["review_id"]] = {
                                **row,
                                "receipt_sha256": digest,
                            }
                for audit in audits:
                    accepted[audit["code"]] = _audited_incumbents(
                        audit, judgments, selected_by_id, hashes[index]
                    )
    _check_stop(summary)
    wave_codes = set(ledger.manifest.filter(pl.col("wave") == 7)["code"])
    protected = set(selected.filter(~pl.col("code").is_in(wave_codes))["example_id"])
    if (
        len(protected) != 14937
        or selected.height != 17431
        or selected["code"].n_unique() != 700
    ):
        raise ValueError("Unexpected predecessor or Wave 7 selection size")
    protected.update(_last_activity_witnesses(selected, accepted))
    for pair in summary["recurring_pairs"]:
        for ids in pair["resolution_review_ids"].values():
            protected.update(judgments[r]["example_id"] for r in ids if r in judgments)
    slots = defaultdict(dict)
    for code, slot, eid in selected.select("code", "slot", "example_id").iter_rows():
        slots[code][slot] = eid
    locators = defaultdict(set)
    for code, locator in (
        pl.read_parquet(fixed["scale-2022/references.parquet"])
        .select("code", "locator")
        .iter_rows()
    ):
        locators[code].add(locator)
    return Source(pins, slots, locators, protected, accepted, ledger)


def _request(record, source, designers):
    if set(record) != {
        "code",
        "disposition",
        "reviewer_id",
        "incumbent_activity",
        "witness_ids",
        "activity",
        "source_locators",
        "distinguishing_fact",
        "adjacent_exclusion",
        "slot",
        "format",
        "alternative_code",
        "latest_distinct_miss",
    }:
        raise ValueError("Unexpected signed source record fields")
    code = record["code"]
    role = record["disposition"]
    reviewer = record["reviewer_id"]
    if not reviewer.strip() or reviewer.strip() in designers:
        raise ValueError(f"Independent review required for {code}")
    if role == "hold":
        raise ValueError(f"Unresolved source review for {code}")
    witnesses = set(record["witness_ids"])
    locators = set(record["source_locators"])
    occupied = source.slots[code]
    own = source.locators[code]
    frozen = set().union(*source.locators.values())
    if not (
        witnesses
        and witnesses <= set(occupied.values()) & source.audited[code]
        and locators
        and locators & own
        and locators <= frozen
        and (locators <= own or bool(record["adjacent_exclusion"]))
        and all(
            record[k].strip()
            for k in ("activity", "incumbent_activity", "distinguishing_fact")
        )
    ):
        raise ValueError(f"Incomplete signed source evidence for {code}")
    if code == "562219":
        if (
            role != "close_code"
            or record["alternative_code"] != "325315"
            or record["latest_distinct_miss"] != 27
            or record["format"] != "close_code"
            or not CLOSE_LOCATORS <= locators
        ):
            raise ValueError("Invalid signed close-code boundary")
    elif (
        role not in ("scope_exception", "second_activity")
        or record["alternative_code"] is not None
        or record["latest_distinct_miss"] is not None
    ):
        raise ValueError(f"Invalid diversity disposition for {code}")
    if (
        role == "second_activity"
        and record["activity"].strip().casefold()
        == record["incumbent_activity"].strip().casefold()
    ):
        raise ValueError(f"A second activity must be distinct for {code}")
    slot, fmt = record["slot"], record["format"]
    if role == "scope_exception":
        if slot is not None or fmt is not None:
            raise ValueError("Scope exceptions cannot request attempts")
        return None
    if type(slot) is not int or slot not in SLOT_FORMAT or SLOT_FORMAT[slot] != fmt:
        raise ValueError(f"Invalid signed slot or format for {code}")
    incumbent = occupied.get(slot)
    if incumbent and (
        incumbent in source.protected | witnesses
        or any(
            other not in occupied
            for other, compatible in SLOT_FORMAT.items()
            if compatible == fmt
        )
    ):
        raise ValueError(
            f"Occupied slot conflicts with reserved evidence or vacancy for {code}"
        )
    return {**record, "incumbent_example_id": incumbent}


def _record_hash(record):
    return _hash(
        json.dumps(
            record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    )


def _verify_audit(directory, design, design_digest):
    audit = json.loads(_owned_bytes(directory, "source-audit.json", AUDIT_SHA256))
    decisions = {r["code"]: r for r in audit["records"]}
    if (
        audit["decision"] != "approve"
        or audit["draft_sha256"] != design_digest
        or audit["designer_id"] != design["designer_id"]
        or len(audit["records"]) != len(design["records"])
        or set(decisions) != {r["code"] for r in design["records"]}
    ):
        raise ValueError("Invalid independent audit signature or coverage")
    for record in design["records"]:
        decision = decisions[record["code"]]
        if not (
            decision["decision"] == "approve"
            and decision["draft_sha256"] == design_digest
            and decision["reviewer_id"] == record["reviewer_id"] == audit["reviewer_id"]
            and decision["disposition"] == record["disposition"]
            and decision["source_record_sha256"] == _record_hash(record)
            and decision["decision_sha256"]
            == _record_hash(
                {k: v for k, v in decision.items() if k != "decision_sha256"}
            )
        ):
            raise ValueError(
                f"Invalid independent audit signature for {record['code']}"
            )


def freeze_requests(parent_root, run, design_path, design_sha256):
    """Publish or reopen byte-identical requests from an independently pinned design."""
    data, _ = freeze_request_context(parent_root, run, design_path, design_sha256)
    return data


def freeze_request_context(
    parent_root, run, design_path, design_sha256, *, existing_only=False
):
    """Return the verified request bytes and the same verified source snapshot."""
    root, run = Path(parent_root).absolute(), Path(run).absolute()
    if run != run.resolve() or run != root.parent / RUN_NAME:
        raise ValueError("Unexpected requalification output location")
    source = verify_source(root)
    path = Path(design_path)
    design = json.loads(_owned_bytes(path.parent, path.name, design_sha256))
    if design_sha256 != DESIGN_SHA256:
        raise ValueError(
            "Only the independently approved source review can authorize requests"
        )
    _verify_audit(path.parent, design, design_sha256)
    records = design["records"]
    if len(records) != len(CODES) or {r["code"] for r in records} != CODES:
        raise ValueError("Signed design must cover exactly the scoped 25 codes")
    contributors = {design[k].strip() for k in ("designer_id", "generator_id")}
    if "" in contributors:
        raise ValueError("Missing design or generation identity")
    requests = []
    for record in sorted(records, key=lambda r: r["code"]):
        request = _request(record, source, contributors)
        if request:
            requests.append(request)
    lines = [
        json.dumps(r, sort_keys=True, ensure_ascii=False).encode() + b"\n"
        for r in requests
    ]
    data = b"".join(lines)
    evidence = _json(
        {
            "stage": "wave7-requalification-requests",
            "design_sha256": design_sha256,
            "source_audit_sha256": AUDIT_SHA256,
            "source": source.pins,
            "request_sha256": [_hash(line) for line in lines],
            "attempt_cap": len(lines),
            "followup_attempts": 0,
            "files": {"requests.jsonl": _hash(data)},
        }
    )
    directory = _owned_path(run, "requests")
    if existing_only or directory.exists():
        _receipt_files(run, "requests", _hash(evidence))
        return data, source
    run.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=run) as temporary:
        stage = Path(temporary) / "requests"
        stage.mkdir()
        (stage / "requests.jsonl").write_bytes(data)
        (stage / "receipt.json").write_bytes(evidence)
        if not directory.exists():
            _publish(stage, directory)
        _receipt_files(run, "requests", _hash(evidence))
    return data, source
