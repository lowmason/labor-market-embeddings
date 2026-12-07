"""Freeze and qualify the 36 authorized replacements and additions after Wave 5."""

import fcntl
import io
import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from .cli import _hash, _json, _publish
from .scale_design import _reference_locators, _validate_plan
from .scale_ledger import (
    SLOT_FORMAT,
    _dump,
    _generator_ids,
    freeze_requests,
    screen_snapshot,
)
from .scale_release import CORPUS_SCHEMA, _valid_metadata
from .scale_requalification import (
    REVIEW_STAGE_FILES,
    _ContinuationLedger,
    _owned_path,
    _verified_node,
)
from .scale_resume import _check_output_paths, _owned_bytes, verified_wave4_dispatch
from .scale_review import (
    ReviewHistory,
    _identity,
    _joined,
    _pairs,
    _rate,
    read_pending_review,
    read_review_history,
)
from .screen import normalize

COHORT = "w005-r1-initial"
AUDIT = f"design-audits/{COHORT}"
ACTIVITY = f"requalification-activities/{COHORT}"
STAGE = "wave5-cohort"
PARENT_NAME = "scale-2022-wave4-requalification"
RUN_NAME = "scale-2022-wave5-requalification"
REVISION = "scale-wave5-plan9-v1"
STOP = (5, 3, "repair")
STOP_NAME = "w005-r3-repair"
STOP_SHA = "51a65549d8d4cc6d6f7239eae1a47ee54eaf77d49734878b6fbc6009b2fc9a5b"
SCREEN_SHA = "81d142646c0a6bd9dd8310c4164e1411edbc5e016f3a5c9a37623ab85eac541c"
CHECKPOINT_SHA = "493120166b716479a906d2fc62c43ec81e7fdc6120225684b3f9ee3a0b757fad"
CORPUS_SHA = "b4c120d9dc95f91b186ed9f8479bee522ff1982426bd3778244c0db99f4a2309"
REFERENCES_SHA = "e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125"
MANIFEST_SHA = "baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195"
PLAN_FILE = "specs/plans/9-synthetic-naics-2022-wave-5-requalification-revised.md"
PLAN_SHA = "6a9ed2067fcabab9d7e422a5e52fd0c698f516e205c909d287dbd3a1ecc564fb"
DESIGN_SHA = "6a2b9f65c7a69eef20a14a8aba0e6c413ed51677068812187f6c0c0c83d0a07c"
PRIOR_PREFLIGHT_SHA = "439167507f53b7451b8f0fdbc2470303d3ae441bbff671369bc759c2afb9c724"
PREFLIGHT_PINS = {
    "owner-approval.json": "43657a0ea36d0a3e2efb19095fae234364822a2d700425a411558942150fdca6",
    "preflight-review.md": "57515b58da5f8136e522a10de79ac0a913d155a7b2ffe316198f1c66facad137",
    "production-review.md": "dc9798dde93534284053cc62e318347d01a45a637f199c58c6773ea11e61bd7e",
    "production-witnesses.json": "7aed2c8f60283d21a7fa655e2918685e57ea49574b87b57829902142a65a9e25",
}
TERMINAL_AUDITS = (
    "3d403ac39bafa1099c79cd58bc4a32961fb07e48bdea6544610200583e1d81bd",
    "0997082205a0671c1f35076da7bd7957a461039a5214268ae1a64901773f8a03",
)
DESIGNER, PREFLIGHT_REVIEWER = "plan9-design", "preflight9"
DEALERS = ("441222", "441227")
REVISED_DUAL = ("533110", "622210", "713950")
OFFICE = "459410"
TARGETS = tuple(sorted((*DEALERS, *REVISED_DUAL, OFFICE)))
BOUNDARY = dict(
    zip(
        (*DEALERS, *REVISED_DUAL),
        ("811490", "811490", "523910", "621420", "722513"),
        strict=True,
    )
)
INCUMBENT_SLOTS = {
    **dict.fromkeys(
        (
            "111130",
            "111320",
            "111334",
            "423690",
            "423710",
            "423720",
            "423730",
            "423740",
            "423810",
            "423820",
            "459910",
            "517121",
            "524128",
            "524130",
            "524210",
            "532412",
            "532420",
            "532490",
            "713950",
            "812331",
        ),
        (1, 2),
    ),
    "111199": (3, 5),
    "485111": (3, 4),
    "485119": (1, 3),
    "533110": (1, 6),
    "622210": (1, 8),
}
HELD_CODES = set(TARGETS) | set(INCUMBENT_SLOTS)
_CURRENT = ContextVar("verified_wave5_cohort", default=None)


def approved_slots():
    """Plan 9's entire authorized write set."""
    groups = {
        **{code: {"A": (1, 2, 9, 18), "B": (3, 10, 11, 19, 23)} for code in DEALERS},
        **{code: {"B": (10, 19, 23)} for code in REVISED_DUAL},
        OFFICE: {"office_retail": range(14, 23)},
    }
    return [
        {
            "code": code,
            "slot": slot,
            "format": SLOT_FORMAT[slot],
            "activity_id": family,
            "attempt": 1,
            "contrast_index": 0 if slot == 23 else None,
        }
        for code, families in sorted(groups.items())
        for slot, family in sorted(
            (s, f) for f, slots in families.items() for s in slots
        )
    ]


def validate_slots(slots):
    if sorted(slots, key=lambda r: (r["code"], r["slot"])) != approved_slots():
        raise ValueError("Expected only the signed Plan 9 slot schedule")


def _definition(row):
    return f"2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!{row}"


def _index(row):
    return f"2022_NAICS_Index_File.xlsx:2022NAICS!{row}"


def _source_plan(activities, contrasts, *, exception=None):
    result = {
        "activities": {
            key: description for key, (description, _) in activities.items()
        },
        "activity_locators": {key: sources for key, (_, sources) in activities.items()},
        "contrasts": [
            {
                "activity_id": family,
                "alternative_code": alternative,
                "distinguishing_fact": fact,
                "source_locators": [*activities[family][1], _definition(locator)],
            }
            for family, alternative, locator, fact in contrasts
        ],
    }
    if exception:
        result.update(
            scope_exception=exception, scope_exception_locators=[_definition(1186)]
        )
    return result


def _dealer_plan(vehicle, definition, other):
    return _source_plan(
        {
            "A": (
                f"Retail new {vehicle} to end users as the establishment's primary business.",
                [_definition(definition)],
            ),
            "B": (
                f"Sell new {vehicle} to end users and operate an in-house shop performing substantive mechanical diagnosis or repairs on them. A parts counter, delivery preparation or a referral alone is insufficient.",
                [_definition(definition)],
            ),
        },
        [
            (
                "B",
                "811490",
                1987,
                "The establishment sells new vehicles and performs repairs in its own shop. The alternative is a repair-only operation.",
            ),
            (
                "A",
                "532284",
                1528,
                "Customers buy the vehicles from the dealer. The alternative offers their temporary rental.",
            ),
            other,
        ],
    )


def approved_design(references):
    """Build the signed source and contrast plan against eligible references."""
    design = {
        "441222": _dealer_plan(
            "boats",
            1074,
            (
                "A",
                "423910",
                978,
                "Retail boat buyers are end users. Merchant wholesalers sell to resellers.",
            ),
        ),
        "441227": _dealer_plan(
            "motorcycles or ATVs",
            1075,
            (
                "A",
                "441222",
                1074,
                "The dealer sells motorcycles or ATVs. The alternative is a boat dealership.",
            ),
        ),
        OFFICE: _source_plan(
            {
                "office_retail": (
                    "Retail new office supplies or stationery to final buyers.",
                    [_definition(1186), _index(14912), _index(14913)],
                )
            },
            [
                (
                    "office_retail",
                    "449110",
                    1120,
                    "The store retails office supplies or stationery. The alternative primarily sells furniture.",
                ),
                (
                    "office_retail",
                    "449210",
                    1127,
                    "The store retails office supplies or stationery. The alternative primarily sells consumer electronics.",
                ),
                (
                    "office_retail",
                    "459210",
                    1180,
                    "The store retails office supplies or stationery. The alternative primarily sells published reading materials.",
                ),
            ],
            exception="The eligible definition and index identify retailing new office supplies, stationery and eligible office assortments as one activity.",
        ),
        "533110": _source_plan(
            {
                "A": (
                    "Grant use rights to eligible intangible assets in exchange for royalties or license fees.",
                    [_definition(1544), _index(16764), _index(16769), _index(16772)],
                ),
                "B": (
                    "Handle actual trades in oil royalty interests on another party's account. Establish the interest and the work on behalf of another without assuming compensation, ownership, title mechanics or oilfield operations.",
                    [_index(16768)],
                ),
            },
            [
                (
                    "B",
                    "523910",
                    1453,
                    "The establishment transacts in oil royalty interests on behalf of others. A principal dealer trades on its own account.",
                ),
                (
                    "B",
                    "523999",
                    1458,
                    "The transaction concerns oil royalty interests. The alternative brokerage transaction concerns an oil lease.",
                ),
                (
                    "A",
                    "541110",
                    1549,
                    "The establishment grants rights to use patents. The alternative represents clients in patent law.",
                ),
            ],
        ),
        "622210": _source_plan(
            {
                "A": (
                    "Operate a licensed psychiatric or substance-abuse inpatient hospital providing treatment and monitoring.",
                    [_definition(1822)],
                ),
                "B": (
                    "The same licensed psychiatric or substance-abuse hospital provides primary staffed inpatient treatment and monitoring and itself delivers outpatient treatment to people who return home between visits. Referrals or scheduling alone do not qualify.",
                    [_definition(1822)],
                ),
            },
            [
                (
                    "B",
                    "621420",
                    1797,
                    "The establishment primarily provides staffed inpatient hospital treatment and operates its own outpatient service. The alternative is primarily outpatient.",
                ),
                (
                    "A",
                    "623220",
                    1834,
                    "The facility provides inpatient medical hospital treatment and monitoring. Medical care is incidental to the alternative's residential counseling or rehabilitation.",
                ),
                (
                    "A",
                    "622110",
                    1819,
                    "The hospital specializes in psychiatric or substance-abuse treatment. The alternative is a general medical and surgical hospital.",
                ),
            ],
        ),
        "713950": _source_plan(
            {
                "A": (
                    "Run an establishment whose primary business is operating real bowling lanes.",
                    [_definition(1922)],
                ),
                "B": (
                    "Operate real bowling lanes as the primary business and prepare and serve food at the same establishment. Packaged concessions, vending and food supplied by a separate tenant do not qualify.",
                    [_definition(1922)],
                ),
            },
            [
                (
                    "B",
                    "722513",
                    1956,
                    "The establishment primarily operates bowling lanes and prepares and serves food on site with counter ordering and payment before eating. The alternative primarily provides limited-service meals.",
                ),
                (
                    "A",
                    "713120",
                    1906,
                    "The business operates real bowling lanes. The alternative operates an amusement arcade.",
                ),
                (
                    "A",
                    "713940",
                    1920,
                    "The business primarily operates bowling lanes. The alternative is a general fitness or recreational sports center.",
                ),
            ],
        ),
    }
    evidence = _reference_locators(references)
    return {
        code: _validate_plan(code, plan, *evidence) for code, plan in design.items()
    }


def _authorization(evidence_dir):
    try:
        for filename, digest in PREFLIGHT_PINS.items():
            _owned_bytes(evidence_dir, filename, digest)
        _owned_bytes(evidence_dir.parent.parent, PLAN_FILE, PLAN_SHA)
    except (OSError, ValueError) as exc:
        raise ValueError("Missing or stale Plan 9 authorization") from exc
    approval = json.loads(
        _owned_bytes(
            evidence_dir, "owner-approval.json", PREFLIGHT_PINS["owner-approval.json"]
        )
    )
    witnesses = json.loads(
        _owned_bytes(
            evidence_dir,
            "production-witnesses.json",
            PREFLIGHT_PINS["production-witnesses.json"],
        )
    )
    if approval != {
        "approved": True,
        "date": "2026-12-06",
        "plan_sha256": PLAN_SHA,
        "preflight_sha256": PREFLIGHT_PINS["preflight-review.md"],
        "production_witnesses_sha256": PREFLIGHT_PINS["production-witnesses.json"],
        "schema": 1,
    } or {k: v for k, v in witnesses.items() if k != "witnesses"} != {
        "approved": True,
        "corpus_sha256": CORPUS_SHA,
        "plan_sha256": PLAN_SHA,
        "preflight_sha256": PREFLIGHT_PINS["preflight-review.md"],
        "prior_preflight_sha256": PRIOR_PREFLIGHT_SHA,
        "references_sha256": REFERENCES_SHA,
        "reviewer": PREFLIGHT_REVIEWER,
        "schema": 1,
        "stop_sha256": STOP_SHA,
    }:
        raise ValueError("Missing or stale Plan 9 authorization")
    return witnesses["witnesses"]


def _row_key(row):
    return row["code"], row["slot"]


def _witnesses(witnesses, corpus, historical, history, original_audits):
    expected = {
        (code, slot) for code, slots in INCUMBENT_SLOTS.items() for slot in slots
    }
    if len(witnesses) != len(expected) or {_row_key(r) for r in witnesses} != expected:
        raise ValueError("Missing a required verified incumbent witness")
    selected = {_row_key(r): r for r in corpus.to_dicts()}
    _, reviewed = _joined(historical, history.judged)
    audits = {r["code"]: r for r in history.activities.to_dicts()}
    terminal_codes = {
        code for code, r in audits.items() if r["activity_sha256"] == STOP_SHA
    }
    originals = {
        code: decision for shard in original_audits for code, decision in shard.items()
    }
    if originals.keys() != terminal_codes or len(originals) != sum(
        map(len, original_audits)
    ):
        raise ValueError("Invalid raw terminal activity decision coverage")
    for index, shard in enumerate(original_audits, start=1):
        if any(
            _identity(row["auditor_id"]) != f"wave5-r3-activity-{index}"
            or _identity(row["auditor_id"]) != _identity(audits[code]["auditor_id"])
            for code, row in shard.items()
        ):
            raise ValueError("Invalid raw terminal activity reviewer role")
    authorized = {_row_key(r) for r in approved_slots()}
    for witness in witnesses:
        key = _row_key(witness)
        row = selected.get(key, {})
        eid = witness["example_id"]
        source = reviewed.get(eid, {})
        audit = audits[key[0]]
        checks = (audit, originals[key[0]])
        review_id = witness["review_id"]
        if (
            key in authorized
            or row.get("example_id") != eid
            or row.get("description") != source.get("description")
            or not source.get("active")
            or not source.get("mechanically_eligible")
            or source["outcome"] != "exact"
            or source["assigned_code"] != key[0]
            or _row_key(source) != key
            or source["review_id"] != review_id
            or source["description_sha256"] != witness["description_sha256"]
            or row["activity_id"] != source["activity_id"]
            or row["judgment_sha256"] != source["judgment_sha256"]
            or source["judgment_sha256"] != witness["label_receipt_sha256"]
            or row["activity_sha256"] != witness["activity_receipt_sha256"]
            or audit["activity_sha256"] != STOP_SHA
            or row["activity_sha256"] != STOP_SHA
            or any(
                review_id not in check["review_ids"]
                or review_id in check["rejected_review_ids"]
                or row["activity_id"] not in check["confirmed_activity_ids"]
                or check["independent_of_generation"] is not True
                for check in checks
            )
        ):
            raise ValueError(f"Lost or changed verified incumbent witness at {key}")


@contextmanager
def _verified_parent(root, witnesses):
    dispatch = _owned_path(root, "dispatch")
    with verified_wave4_dispatch(dispatch) as parent:
        fd = os.open(dispatch, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            _owned_bytes(root.parent, "scale-2022/references.parquet", REFERENCES_SHA)
            _owned_bytes(root.parent, "scale-2022/manifest.parquet", MANIFEST_SHA)
            history = read_review_history(parent, require_latest=True)
            historical, digest = parent.read_screen(*STOP, expected_sha256=SCREEN_SHA)
            stop = history.qualifications[-1]
            if (
                history.evidence[-1]
                != (f"qualifications/{STOP_NAME}/receipt.json", STOP_SHA)
                or stop["decision"] != "stop"
                or set(stop["exhausted_semantic_codes"]) != HELD_CODES
                or stop["failed_rate_waves"]
                or set(stop["wave_rates"]) != {"1", "2", "3", "4", "5"}
                or not all(r["passes"] for r in stop["wave_rates"].values())
                or any(p["status"] != "resolved" for p in stop["recurring_pairs"])
                or digest != SCREEN_SHA
            ):
                raise ValueError("Wrong frozen Wave 5 terminal qualification")
            checkpoint = _owned_path(
                root, f"operator/wave-5/cumulative/{CHECKPOINT_SHA}"
            )
            bound = json.loads(_owned_bytes(checkpoint, "receipt.json", CHECKPOINT_SHA))
            if (
                bound["decision"] != "hold"
                or bound["prepare_sha256"] != parent.prepare_sha256
                or bound["screen_sha256"] != SCREEN_SHA
                or bound["qualification_sha256"] != dict(history.evidence)
                or bound["corpus_sha256"] != CORPUS_SHA
            ):
                raise ValueError("Wrong frozen Wave 5 cumulative checkpoint")
            for filename in ("report", "comparison"):
                _owned_bytes(
                    checkpoint, f"{filename}.json", bound[f"{filename}_sha256"]
                )
            corpus = pl.read_parquet(
                io.BytesIO(_owned_bytes(checkpoint, "corpus.parquet", CORPUS_SHA))
            )
            occupied = set(corpus.select("code", "slot").iter_rows())
            opened = set(parent.manifest.filter(pl.col("wave") <= 5)["code"])
            gaps = {(c, s) for c in opened for s in SLOT_FORMAT} - occupied
            if (
                len(occupied) != 12433
                or corpus.height != len(occupied)
                or set(corpus["code"]) != opened
                or len(opened) != 500
                or len(gaps) != 67
                or sum(parent.manifest["wave"] == 6) != 100
                or any(
                    (_row_key(row) in gaps) != (row["code"] == OFFICE)
                    for row in approved_slots()
                )
            ):
                raise ValueError(
                    "Wave 5 selected occupancy differs from the authorized delta"
                )
            operator = _owned_path(root, "operator/wave-5/round-3/activity")
            decisions = []
            for index, digest in enumerate(TERMINAL_AUDITS, start=1):
                raw = _owned_bytes(operator, f"decisions-{index}.jsonl", digest)
                rows = [json.loads(line) for line in raw.splitlines()]
                shard = {row["code"]: row for row in rows}
                if len(shard) != len(rows):
                    raise ValueError(
                        "Duplicate raw terminal activity decision coverage"
                    )
                decisions.append(shard)
            _witnesses(witnesses, corpus, historical, history, decisions)
            yield parent, history, historical, corpus
        finally:
            os.close(fd)


def validate_requests(frame, design, historical):
    validate_slots(frame.select(*approved_slots()[0]).to_dicts())
    close = frame.filter(pl.col("format") == "close_code")
    if dict(close.select("code", "alternative_code").iter_rows()) != BOUNDARY or any(
        design[c]["contrasts"][0]["alternative_code"] != alt
        for c, alt in BOUNDARY.items()
    ):
        raise ValueError(
            "Request differs from the approved Plan 9 boundary alternatives"
        )
    for key in ("slot_id", "example_id"):
        identities = set(frame[key])
        if len(identities) != frame.height or identities.intersection(historical[key]):
            raise ValueError("Plan 9 reuses a prior request or candidate identity")


def _render_requests(ledger, historical):
    slots = pl.DataFrame(approved_slots())
    frame = freeze_requests(
        ledger.references,
        ledger.design,
        slots,
        run_id=ledger.config["run_id"],
        prompt_revision=REVISION,
        style_guidance=ledger.config["style_guidance"],
    ).sort("code", "slot")
    validate_requests(frame, ledger.design, historical)
    return frame.join(
        ledger.manifest.select("code", "sector_code"), on="code", maintain_order="left"
    ).with_columns(
        pl.lit(5).alias("wave"),
        pl.lit(1).alias("round"),
        pl.lit("initial").alias("tranche"),
    )


class _ScopedCohort(_ContinuationLedger):
    """Single audited cohort with on-demand custody for every operation."""

    allow_local_publication = False

    @contextmanager
    def _current_cohort(self):
        current = self.active_context.get()
        if (
            current is not None
            and current._source_lock_owner == get_ident()
            and (current.root, current.prepare_sha256)
            == (self.root, self.prepare_sha256)
        ):
            yield current
            return
        with self._verified_cohort() as current:
            if current.prepare_sha256 != self.prepare_sha256:
                raise ValueError(
                    f"Wave {self.wave} cohort binding differs from the opened ledger"
                )
            yield current

    def requests(
        self, wave, round_no, tranche, design, *, require_prior_qualification=False
    ):
        with self._current_cohort() as current:
            if (wave, round_no, tranche) != (
                self.wave,
                1,
                "initial",
            ) or design != current.design:
                raise ValueError(
                    f"Only the fixed {self.plan_name} design and cohort may be exported"
                )
            return current._verify(f"requests/{self.cohort}")[0]

    def read_batch(self, batch_id):
        with self._current_cohort() as current:
            return super(_ScopedCohort, current).read_batch(batch_id)

    def ingest(self, batch_id, raw, model_version, settings):
        with self._current_cohort() as current:
            return super(_ScopedCohort, current).ingest(
                batch_id, raw, model_version, settings
            )

    def _verify(self, key, expected=None, *, seen=None):
        with self._current_cohort() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
        if key.startswith("requests/"):
            if key != f"requests/{self.cohort}" or expected not in (
                None,
                self.request_digest,
            ):
                raise ValueError(
                    f"Request differs from the fixed {self.plan_name} cohort"
                )
            expected = self.request_digest
            _verified_node(self, self.audit, *self.audit_contents)
        return super()._verify(key, expected, seen=seen)

    def _screen_histories(self, historical, fresh, references, *, confirmed_ids):
        combined = pl.concat(
            [historical, fresh.with_columns(pl.lit(self.fresh_origin).alias("origin"))],
            how="diagonal_relaxed",
        )
        allowed = set(self.prior_corpus["example_id"]) | set(fresh["example_id"])
        screened = screen_snapshot(
            combined,
            references,
            confirmed_ids=confirmed_ids,
            incumbent_ids=set(historical["example_id"]),
        )
        return screened.with_columns(
            (pl.col("active") & pl.col("example_id").is_in(allowed)).alias("active")
        ).select(sorted(screened.columns))

    def _publish_node(self, key, metadata, files):
        allowed = {
            self.audit,
            f"requalification-activities/{self.cohort}",
            f"requests/{self.cohort}",
            f"screens/{self.cohort}",
        }
        allowed.update(
            f"{stage}/{self.cohort}"
            for stage in REVIEW_STAGE_FILES
            if stage != "qualifications"
        )
        allowed.update(f"responses/{self.cohort}.{code}" for code in self.targets)
        if key not in allowed:
            raise ValueError(
                f"{self.plan_name} requires the dedicated scoped activity gate"
            )
        return super()._publish_node(key, metadata, files)

    def _review_history_context(self):
        return self._current_cohort()

    @contextmanager
    def _publication_lock(self):
        with self._current_cohort(), super()._publication_lock():
            _check_paths(self.root)
            yield


class Wave5Cohort(_ScopedCohort):
    """Plan 9 fixed cohort."""

    plan_name = "Plan 9"
    active_context = _CURRENT
    fresh_origin = "wave5_fresh"

    wave = 5
    cohort = COHORT
    targets = TARGETS
    audit = AUDIT
    parent_stop = STOP

    def _verified_cohort(self):
        return verified_cohort(self.root)


def _check_paths(run):
    _check_output_paths(run)
    for name in ("design-audits", "requalification-activities"):
        directory = _owned_path(run, name)
        if directory.exists() and any(
            path.is_symlink() for path in directory.rglob("*")
        ):
            raise ValueError("Wave 5 cohort evidence is outside its expected location")


def _freeze_cohort_nodes(
    ledger, receipt, frame, slot_fields, *, prepare, verify_before_publish=None
):
    run = ledger.root

    def nodes(node):
        audit = node(ledger.audit, *ledger.audit_contents)
        request = node(
            f"requests/{ledger.cohort}",
            {
                "wave": ledger.wave,
                "round": 1,
                "tranche": "initial",
                "parents": {},
                "attempted": frame.height,
                "batches": {f"{ledger.cohort}.{code}": code for code in ledger.targets},
                "review_evidence": {
                    f"{ledger.audit}/receipt.json": _hash(_json(audit))
                },
            },
            {
                "design.json": _json(ledger.design),
                "slots.json": _json(
                    frame.select(*slot_fields, "slot_id", "example_id").to_dicts()
                ),
                **{
                    f"{c}.jsonl": _dump(frame.filter(pl.col("code") == c))
                    for c in ledger.targets
                },
            },
        )
        ledger.request_digest = _hash(_json(request))

    def verify_files():
        _check_paths(ledger.root)
        _owned_bytes(ledger.root, "receipt.json", ledger.prepare_sha256)
        nodes(lambda key, meta, files: _verified_node(ledger, key, meta, files))
        if ledger._names("requests") != [ledger.cohort] or ledger._names(
            "design-audits"
        ) != [ledger.cohort]:
            raise ValueError(
                f"Unexpected request or audit outside the fixed {ledger.plan_name} cohort"
            )
        if ledger._names("qualifications") or set(
            ledger._names("requalification-activities")
        ) - {ledger.cohort}:
            raise ValueError(
                f"Unexpected qualification artifact outside the scoped {ledger.plan_name} gate"
            )

    if prepare and not run.exists():
        run.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=run.parent) as temporary:
            stage = Path(temporary) / "cohort"
            stage.mkdir()
            ledger.root = stage
            (stage / "receipt.json").write_bytes(_json(receipt))
            try:
                nodes(ledger._publish_node)
                if verify_before_publish is not None:
                    verify_files()
                    verify_before_publish()
                _publish(stage, run)
            finally:
                ledger.root = run
    verify_files()


@contextmanager
def _cohort(parent_root, run, evidence_dir, *, prepare):
    if (
        run.resolve() != run.absolute()
        or parent_root.resolve() != parent_root.absolute()
        or evidence_dir.resolve() != evidence_dir.absolute()
        or run.absolute() != parent_root.absolute().parent / RUN_NAME / "cohort"
        or parent_root.name != PARENT_NAME
    ):
        raise ValueError("Expected the canonical Wave 5 parent and cohort directories")
    witnesses = _authorization(evidence_dir)
    receipt = {
        "schema_version": 1,
        "stage": STAGE,
        "run_dir": str(run.absolute()),
        "parent_dir": str(parent_root.absolute()),
        "evidence_dir": str(evidence_dir.absolute()),
        "parent_stop_sha256": STOP_SHA,
        "parent_screen_sha256": SCREEN_SHA,
        "parent_checkpoint_sha256": CHECKPOINT_SHA,
        "parent_corpus_sha256": CORPUS_SHA,
        "references_sha256": REFERENCES_SHA,
        "manifest_sha256": MANIFEST_SHA,
        "plan_sha256": PLAN_SHA,
        "design_sha256": DESIGN_SHA,
        "preflight_sha256": PREFLIGHT_PINS,
        "files": {},
    }
    with _verified_parent(parent_root, witnesses) as (
        parent,
        history,
        historical,
        corpus,
    ):
        config = {
            **parent.config,
            "run_id": f"{REVISION}-{PLAN_SHA}",
            "prompt_revision": REVISION,
            "pilot_cohort": {},
        }
        ledger = Wave5Cohort(
            run,
            (config, parent.references, parent.manifest, _hash(_json(receipt))),
            parent,
            history,
            SCREEN_SHA,
            {"generator_ids": []},
        )
        ledger.prior_corpus, ledger.witnesses = corpus, witnesses
        ledger.design = approved_design(parent.references)
        if _hash(_json(ledger.design)) != DESIGN_SHA:
            raise ValueError("Expected the complete approved Plan 9 generation design")
        frame = _render_requests(ledger, historical)
        ledger.audit_contents = (
            {
                "plan_sha256": PLAN_SHA,
                "design_sha256": DESIGN_SHA,
                "screen_sha256": SCREEN_SHA,
            },
            {
                "audit.json": _json(
                    {
                        "auditor_id": PREFLIGHT_REVIEWER,
                        "designer_id": DESIGNER,
                        "approved": True,
                        "authorization": PREFLIGHT_PINS,
                    }
                )
            },
        )

        _freeze_cohort_nodes(
            ledger, receipt, frame, approved_slots()[0], prepare=prepare
        )
        ledger._source_lock_owner = get_ident()
        token = _CURRENT.set(ledger)
        try:
            ledger.verify_progress()
            if (run / ACTIVITY).exists():
                _, fresh, judged, evidence = _fresh_evidence(ledger)
                _read_activity(
                    ledger, _activity_packet(ledger, fresh, judged, evidence)
                )
            yield ledger
        finally:
            ledger._source_lock_owner = None
            _CURRENT.reset(token)


def prepare_cohort(parent_root: Path, run: Path, evidence_dir: Path):
    """Freeze or replay exactly the authorized Plan 9 cohort."""
    with _cohort(parent_root, run, evidence_dir, prepare=True) as ledger:
        return ledger


@contextmanager
def verified_cohort(run: Path):
    """Keep source custody active while consuming the fixed cohort."""
    binding = json.loads(_owned_path(run, "receipt.json").read_bytes())
    with _cohort(
        run.parent.parent / PARENT_NAME,
        run,
        Path(binding["evidence_dir"]),
        prepare=False,
    ) as ledger:
        yield ledger


def open_cohort(run: Path):
    with verified_cohort(run) as ledger:
        return ledger


def score_fresh(fresh, judged):
    """Score the complete reconciled eligible denominator for each format."""
    validate_slots(fresh.select(*approved_slots()[0]).to_dicts())
    indexed, reviewed = _joined(fresh, judged)
    eligible = {eid for eid, r in indexed.items() if r["mechanically_eligible"]}
    if reviewed.keys() != eligible:
        raise ValueError("Fresh labels must reconcile every mechanically eligible row")
    overall = _rate(reviewed.values(), 90)
    formats = {
        fmt: _rate([r for r in reviewed.values() if r["format"] == fmt], 80)
        for fmt in sorted(set(SLOT_FORMAT.values()))
    }
    return {
        "mechanical_pass": len(eligible) >= 29,
        "exact_pass": overall["passes"] and all(r["passes"] for r in formats.values()),
        "overall": overall,
        "by_format": formats,
        "counts": {
            "attempted": len(indexed),
            "generated": sum(
                r["response_status"] == "generated" for r in indexed.values()
            ),
            "eligible": len(eligible),
            "reviewed": overall["reviewed"],
            "exact": overall["exact"],
        },
    }


def _reconciled(ledger):
    latest = ledger.latest_screen()
    if not latest:
        raise ValueError(
            "Scoped activity qualification requires the verified fresh screen"
        )
    _, evidence = read_pending_review(ledger, *latest, ReviewHistory())
    if f"review-labels/{ledger.cohort}/receipt.json" not in evidence:
        raise ValueError(
            "Scoped activity qualification requires locked reconciled labels"
        )
    directory = ledger.root / "review-labels" / ledger.cohort
    digest = evidence[f"review-labels/{ledger.cohort}/receipt.json"]
    labels = json.loads(_owned_bytes(directory, "receipt.json", digest))
    raw = _owned_bytes(directory, "judged.jsonl", labels["files"]["judged.jsonl"])
    judged = (
        pl.DataFrame([json.loads(line) for line in raw.splitlines()]).with_columns(
            pl.lit(digest).alias("judgment_sha256")
        )
        if raw
        else ReviewHistory().judged
    )
    return latest, evidence, judged


def _fresh_evidence(ledger):
    latest, evidence, judged = _reconciled(ledger)
    full = ledger.read_full_screen()
    fresh = full.filter(pl.col("origin") == "wave5_fresh")
    if _hash(_dump(fresh)) != latest[1]["files"]["screened.jsonl"]:
        raise ValueError("Plan 9 fresh attempt history differs from the screen receipt")
    return full, fresh, judged, evidence


def _activity_packet(ledger, fresh, judged, evidence, *, plan_sha=None):
    _, exact = _joined(fresh, judged.filter(pl.col("outcome") == "exact"))
    fields = (
        "example_id",
        "code",
        "slot",
        "format",
        "activity_id",
        "description",
        "description_sha256",
        "review_id",
        "judgment_sha256",
        "activity_locators",
        "alternative_code",
        "distinguishing_fact",
        "contrast_locators",
        "independent_exact",
        "needs_second_review",
    )
    return {
        "plan_sha256": PLAN_SHA if plan_sha is None else plan_sha,
        "design": ledger.design,
        "request_sha256": ledger.request_digest,
        "review_evidence": evidence,
        "rows": [
            {k: row[k] for k in fields} for row in sorted(exact.values(), key=_row_key)
        ],
    }


def activity_packet(ledger):
    """Return the exact fresh descriptions and their locked lineage for independent audit."""
    with ledger._current_cohort() as current:
        _, fresh, judged, evidence = _fresh_evidence(current)
        return _activity_packet(current, fresh, judged, evidence)


def _activity_actors(ledger, *, source_actors=None):
    previous = (
        {DESIGNER, PREFLIGHT_REVIEWER} if source_actors is None else set(source_actors)
    )
    for code in ledger.targets:
        receipt, _ = ledger._verify(f"responses/{ledger.cohort}.{code}")
        previous.update(_generator_ids(receipt["generation_config"]))
    for stage, filename, field in (
        ("locked-primary", "judgments.jsonl", "reviewer_id"),
        ("locked-secondary", "judgments.jsonl", "reviewer_id"),
        ("review-labels", "resolutions.jsonl", "resolver_id"),
    ):
        directory = ledger.root / stage / ledger.cohort
        receipt = json.loads(_owned_path(directory, "receipt.json").read_bytes())
        raw = _owned_bytes(directory, filename, receipt["files"][filename])
        previous.update(_identity(json.loads(line)[field]) for line in raw.splitlines())
    return previous


def _activity_contents(ledger, submission, packet, *, actors=None, boundary_slot=23):
    digest = _hash(_json(packet))
    expected = {r["example_id"]: r for r in packet["rows"]}
    if (
        not isinstance(submission, dict)
        or set(submission) != {"packet_sha256", "auditor_id", "decisions"}
        or submission["packet_sha256"] != digest
        or _identity(submission["auditor_id"])
        in (_activity_actors(ledger) if actors is None else actors)
        or not isinstance(submission["decisions"], list)
    ):
        raise ValueError(
            "scoped cohort needs an independent activity audit bound to the current packet"
        )
    decisions = {}
    binding_fields = {"review_id", "description_sha256", "activity_id"}
    decision_fields = binding_fields | {
        "example_id",
        "confirmed",
        "boundary_confirmed",
        "rationale",
        "boundary_rationale",
    }
    for answer in submission["decisions"]:
        if not isinstance(answer, dict):
            raise TypeError("Invalid scoped cohort fresh activity decision")
        source = expected.get(answer.get("example_id"))
        if (
            source is None
            or answer["example_id"] in decisions
            or set(answer) != decision_fields
            or any(answer[k] != source[k] for k in binding_fields)
            or any(
                type(answer[k]) is not bool for k in ("confirmed", "boundary_confirmed")
            )
            or not isinstance(answer["rationale"], str)
            or not answer["rationale"].strip()
            or not isinstance(answer["boundary_rationale"], str)
            or bool(answer["boundary_rationale"].strip())
            != answer["boundary_confirmed"]
            or (
                answer["boundary_confirmed"]
                and not (
                    answer["confirmed"]
                    and source["slot"] == boundary_slot
                    and source["independent_exact"]
                    and source["needs_second_review"]
                )
            )
        ):
            raise ValueError(
                "Invalid scoped cohort fresh activity or boundary witness decision"
            )
        decisions[answer["example_id"]] = answer
    if decisions.keys() != expected.keys():
        raise ValueError(
            "Every exact scoped cohort fresh row requires its own activity decision"
        )
    canonical = {**submission, "decisions": [decisions[e] for e in sorted(decisions)]}
    return (
        {
            "packet_sha256": digest,
            "plan_sha256": packet["plan_sha256"],
            "review_evidence": packet["review_evidence"],
        },
        {"decisions.json": _json(canonical)},
        decisions,
    )


def publish_activity(ledger, submission):
    """Seal independent row-level work and boundary decisions without changing prior audits."""
    with ledger._current_cohort() as current, current._publication_lock():
        _, fresh, judged, evidence = _fresh_evidence(current)
        packet = _activity_packet(current, fresh, judged, evidence)
        metadata, files, _ = _activity_contents(current, submission, packet)
        return current._publish_node(ACTIVITY, metadata, files)


def _read_activity(ledger, packet):
    directory = ledger.root / ACTIVITY
    receipt = json.loads(_owned_path(directory, "receipt.json").read_bytes())
    submission = json.loads(
        _owned_bytes(directory, "decisions.json", receipt["files"]["decisions.json"])
    )
    metadata, files, decisions = _activity_contents(ledger, submission, packet)
    verified = _verified_node(ledger, ACTIVITY, metadata, files)
    return decisions, _hash(_json(verified))


def _scoped_corpus(prior, full, reviewed, decisions, activity_digest, *, slots=None):
    """Take admissible fresh rows only in their own authorized slots."""
    before = {_row_key(row): row for row in prior.to_dicts()}
    allowed = {_row_key(row) for row in (approved_slots() if slots is None else slots)}
    admitted = {}
    for eid, answer in decisions.items():
        row = reviewed[eid]
        if not (
            answer["confirmed"]
            and row["active"]
            and row["mechanically_eligible"]
            and row["outcome"] == "exact"
        ):
            continue
        position = _row_key(row)
        selected = {
            **row,
            "activity_sha256": activity_digest,
            "provenance": "synthetic",
        }
        if (
            position not in allowed
            or position in admitted
            or not _valid_metadata(selected)
        ):
            raise ValueError("Unauthorized scoped selected row or provenance")
        admitted[position] = selected
    after = before | admitted
    corpus = pl.DataFrame([after[k] for k in sorted(after)], schema=CORPUS_SCHEMA)
    active = set(
        full.filter(pl.col("active") & pl.col("mechanically_eligible"))["example_id"]
    )
    selected_ids = set(corpus["example_id"])
    normalized = {normalize(text) for text in corpus["description"]}
    valid = (
        selected_ids <= active
        and len(normalized) == corpus.height
        and "" not in normalized
    )
    return corpus, admitted, valid


def _activity_coverage(corpus, witnesses, admitted, decisions):
    selected = set(corpus["example_id"])
    incumbent = {c: [] for c in INCUMBENT_SLOTS}
    for row in witnesses:
        if row["example_id"] in selected:
            incumbent[row["code"]].append(row["example_id"])
    coverage = {
        c: {"incumbent": sorted(ids), "passes": len(ids) == 2}
        for c, ids in incumbent.items()
    }
    for code in TARGETS:
        remaining = coverage.get(code, {"passes": True})
        groups = {
            activity: sorted(
                r["example_id"]
                for (c, _), r in admitted.items()
                if c == code and r["activity_id"] == activity
            )
            for activity in {
                r["activity_id"] for r in approved_slots() if r["code"] == code
            }
        }
        close = admitted.get((code, 23))
        boundary = (
            close["example_id"]
            if (close and decisions[close["example_id"]]["boundary_confirmed"])
            else None
        )
        coverage[code] = {
            **remaining,
            "fresh": groups,
            "boundary": boundary,
            "passes": remaining["passes"]
            and all(len(ids) >= 2 for ids in groups.values())
            and (code == OFFICE or boundary is not None),
        }
    return coverage


def _combined_judgments(parent_history, child):
    offset = max(parent_history.sequences.values())
    return pl.concat(
        [
            parent_history.judged,
            child.with_columns(
                pl.col("sequence", "generated_sequence", "dispatch_review_sequence")
                + offset
            ),
        ],
        how="diagonal_relaxed",
    )


def build_selection(ledger):
    """Replay the separate requalification decision and return its scoped proposal."""
    with ledger._current_cohort() as current:
        full, fresh, child, evidence = _fresh_evidence(current)
        score = score_fresh(fresh, child)
        packet = _activity_packet(current, fresh, child, evidence)
        decisions, digest = _read_activity(current, packet)
        parent = current.parent_history
        judged = _combined_judgments(parent, child)
        _, reviewed = _joined(full, judged)
        corpus, admitted, valid = _scoped_corpus(
            current.prior_corpus, full, reviewed, decisions, digest
        )
        coverage = _activity_coverage(corpus, current.witnesses, admitted, decisions)
        boundary_reviews = {
            rid for group in parent.activities["boundary_review_ids"] for rid in group
        }
        boundary_reviews.update(
            r["review_id"] for r in decisions.values() if r["boundary_confirmed"]
        )
        selected_ids = set(corpus["example_id"])
        pairs = _pairs(
            (
                {**row, "active": row["active"] and eid in selected_ids}
                for eid, row in reviewed.items()
            ),
            boundary_reviews,
            continuation_review_ids=current.parent.opening.fresh_reviews
            | set(child["review_id"]),
        )
        occupied = set(corpus.select("code", "slot").iter_rows())
        codes = current.manifest.filter(pl.col("wave") <= 5)["code"]
        passed_activity = set(coverage) == HELD_CODES and all(
            c["passes"] for c in coverage.values()
        )
        passed_confusion = all(p["status"] == "resolved" for p in pairs)
        counts = []
        for (code, fmt), attempts in fresh.partition_by(
            "code", "format", as_dict=True
        ).items():
            rows = [reviewed[eid] for eid in attempts["example_id"] if eid in reviewed]
            counts.append(
                {
                    "code": code,
                    "format": fmt,
                    "attempted": attempts.height,
                    "generated": sum(attempts["response_status"] == "generated"),
                    "eligible": sum(attempts["mechanically_eligible"]),
                    "reviewed": len(rows),
                    "exact": sum(r["outcome"] == "exact" for r in rows),
                    "admitted": sum(
                        eid in selected_ids for eid in attempts["example_id"]
                    ),
                }
            )
        report = {
            **score,
            "cohort_counts_by_code_format": sorted(
                counts, key=lambda r: (r["code"], r["format"])
            ),
            "counts": {**score["counts"], "admitted": len(admitted)},
            "activity_sha256": digest,
            "historical_qualification_sha256": dict(parent.evidence),
            "historical_wave_rates": parent.qualifications[-1]["wave_rates"]
            if parent.qualifications
            else {},
            "activity_coverage": coverage,
            "activity_pass": passed_activity,
            "confusion_pass": passed_confusion,
            "selection_pass": valid,
            "recurring_pairs": pairs,
            "quota_deficits": [
                {"code": c, "slot": s, "reason": "quota"}
                for c in sorted(codes)
                for s in SLOT_FORMAT
                if (c, s) not in occupied
            ],
            "precomparison_pass": score["mechanical_pass"]
            and score["exact_pass"]
            and passed_activity
            and passed_confusion
            and valid,
        }
        history = ReviewHistory(
            judged=judged,
            activities=parent.activities,
            qualifications=parent.qualifications.copy(),
            evidence=parent.evidence.copy(),
            original_eligible=parent.original_eligible.copy(),
            sequences={
                **parent.sequences,
                "w005-requalified": max(parent.sequences.values()) + 1,
            },
        )
        return corpus, report, history
