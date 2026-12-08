"""Execute the bounded Wave 6 ledger from Plan 9's signed opening."""

import fcntl
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident

import polars as pl

from . import scale_wave5
from .cli import _hash, _json, _publish
from .scale_ledger import SLOT_FORMAT, ScaleLedger, _dispatch, _generator_ids
from .scale_release import _digest
from .scale_requalification import _owned_path
from .scale_resume import (
    WAVE5_PROOF,
    WAVE6_REQUEST,
    Opening,
    Wave4Dispatch,
    Wave5Dispatch,
    _check_output_paths,
    _check_wave5_dispatch_root,
    _owned_bytes,
    _wave5_sources,
)
from .scale_review import _frame, _identity, _joined, review_state
from .scale_wave5_release import COLD_REVIEWER, verify_release_artifacts

RUN_NAME = "scale-2022-wave6-execution"
PASS_SHA256 = "e847ba2f4767ca3b58171034c234f3fc967ae0badb797bcb3bcf24e45b6d5daf"
INITIAL_SHA256 = "a8ac95f849ce8f849e6a3d886c1b887138d33b9557caa6b855f7addddc35dfe3"
INITIAL_CODE_COUNT = 100
PRIOR_SELECTED = 12_442
PRIOR_GAPS = 58
GRAIN_CULTIVATION_CODE = "111199"
TRANCHES = tuple(
    _dispatch(6, n, "initial" if n == 1 else "repair") for n in range(1, 4)
)
# The independently signed Plan 9 preflight cites these eligible definitions
# for the 22 incumbent-only scope exceptions, including the revised 111199.
INCUMBENT_EXCEPTION_DEFINITIONS = {
    "111130": 10,
    "111199": 19,
    "111320": 28,
    "111334": 33,
    "423690": 953,
    "423710": 956,
    "423720": 958,
    "423730": 960,
    "423740": 962,
    "423810": 965,
    "423820": 967,
    "459910": 1194,
    "485111": 1246,
    "485119": 1249,
    "517121": 1395,
    "524128": 1467,
    "524130": 1469,
    "524210": 1472,
    "532412": 1536,
    "532420": 1538,
    "532490": 1540,
    "812331": 2008,
}
_CURRENT = ContextVar("wave6_execution", default=None)


def is_execution_dir(run):
    return run.name == RUN_NAME or run.resolve().name == RUN_NAME


def _check_root(run):
    if run.absolute() != run.resolve() or run.name != RUN_NAME:
        raise ValueError(f"Expected the execution ledger at {RUN_NAME}")
    _check_output_paths(run)
    if {p.name for p in (run / "requests").glob("*")} - set(TRANCHES):
        raise ValueError("Only bounded Wave 6 request tranches are authorized")


def _request_files(root):
    directory = _owned_path(root, WAVE6_REQUEST)
    raw = _owned_bytes(directory, "receipt.json", INITIAL_SHA256)
    receipt = json.loads(raw)
    if {p.name for p in directory.iterdir()} != {"receipt.json", *receipt["files"]}:
        raise ValueError("Initial Wave 6 request payload inventory changed")
    return receipt, {
        "receipt.json": raw,
        **{
            name: _owned_bytes(directory, name, sha)
            for name, sha in receipt["files"].items()
        },
    }


def _verified_initial(source_root, source, design, binding, proof):
    if _hash(proof) != PASS_SHA256:
        raise ValueError("Plan 9 pass differs from the authorized execution input")
    original = Wave5Dispatch(source_root, source, design, binding)
    original._verify_initial_request(INITIAL_SHA256)
    receipt, files = _request_files(source_root)
    if (
        receipt["review_evidence"] != {WAVE5_PROOF: PASS_SHA256}
        or len(receipt["manifest_order"]) != INITIAL_CODE_COUNT
        or receipt["manifest_order"] != list(design)
        or receipt["attempted"] != INITIAL_CODE_COUNT * len(SLOT_FORMAT)
    ):
        raise ValueError("Initial Wave 6 differs from its signed manifest inventory")
    return files


def _publish_opening(run, binding, proof, files):
    with TemporaryDirectory(dir=run.parent) as temporary:
        stage = Path(temporary) / RUN_NAME
        request = stage / WAVE6_REQUEST
        request.mkdir(parents=True)
        for name, raw in files.items():
            (request / name).write_bytes(raw)
        (stage / WAVE5_PROOF).parent.mkdir(parents=True)
        (stage / WAVE5_PROOF).write_bytes(proof)
        (stage / "receipt.json").write_bytes(_json(binding))
        _publish(stage, run)


def _opening_plans(source, report):
    plans = {
        **source.parent.opening.plans,
        **source.parent.read_requests(5, 1)[0],
        **source.design,
    }
    definitions = set(
        source.references.filter(pl.col("kind") == "definition")
        .select("code", "locator")
        .iter_rows()
    )
    for code, row in INCUMBENT_EXCEPTION_DEFINITIONS.items():
        if code not in report["activity_coverage"]:
            continue
        locator = scale_wave5._definition(row)
        if (code, locator) not in definitions:
            raise ValueError(
                f"Missing eligible Plan 9 scope exception citation for {code}"
            )
        rationale = (
            "Grain and planting-stock production both witness one field-cultivation activity."
            if code == GRAIN_CULTIVATION_CODE
            else "Plan 9 independently confirmed a single substantive work activity in the eligible definition."
        )
        plans[code] = {
            **plans[code],
            "scope_exception": rationale,
            "scope_exception_locators": [locator],
        }
    return plans


def _scope_crosswalk(code, witnesses, selected):
    if code != GRAIN_CULTIVATION_CODE:
        return {}
    return {
        "signed_activity_id": "grain_field_cultivation",
        "witness_crosswalk": [
            {
                "example_id": eid,
                "historical_activity_id": selected[eid]["activity_id"],
                "signed_activity_id": "grain_field_cultivation",
            }
            for eid in witnesses
            if eid in selected
        ],
    }


def _audit_projection(corpus, report, history, plans, reviewed):
    """Represent the signed selection as the current ordinary activity evidence."""
    old = {r["code"]: r for r in history.activities.iter_rows(named=True)}
    rows = corpus.partition_by("code", as_dict=True)
    signed = report["activity_coverage"]
    if set(signed) != scale_wave5.HELD_CODES or any(
        value["passes"] is not True for value in signed.values()
    ):
        raise ValueError("Missing signed Plan 9 activity coverage")
    audits = []
    for code, previous in sorted(old.items()):
        selected = rows.get((code,))
        if selected is None:
            raise ValueError(f"Missing selected activity evidence for {code}")
        signed_code = signed.get(code, {})
        ids = {reviewed[eid]["review_id"] for eid in selected["example_id"]}
        boundary = signed_code.get("boundary")
        boundaries = set(previous["boundary_review_ids"]) & ids
        if boundary:
            review = selected.filter(pl.col("example_id") == boundary)["example_id"]
            if len(review) != 1:
                raise ValueError(f"Missing signed Plan 9 boundary for {code}")
            boundaries.add(reviewed[review.item()]["review_id"])
        provenance = {}
        if signed_code:
            provenance = {
                "auditor_id": COLD_REVIEWER,
                "activity_sha256": PASS_SHA256,
                "audit_provenance": {
                    "basis": "derived signed Plan 9 opening projection",
                    "authority_sha256": PASS_SHA256,
                    "source_activity_sha256": previous["activity_sha256"],
                    "fresh_activity_sha256": report["activity_sha256"]
                    if signed_code.get("fresh")
                    else None,
                },
                "rationale": plans[code].get("scope_exception")
                or (
                    "Plan 9 verified the selected incumbent and fresh work witnesses and the required close boundary."
                ),
                **_scope_crosswalk(
                    code,
                    signed_code.get("incumbent", []),
                    {row["example_id"]: row for row in selected.to_dicts()},
                ),
            }
        audits.append(
            {
                **previous,
                **provenance,
                "review_ids": sorted(ids),
                "rejected_review_ids": [],
                "confirmed_activity_ids": sorted(set(selected["activity_id"])),
                "boundary_review_ids": sorted(boundaries),
                "diversity_verified": code in signed or previous["diversity_verified"],
                "scope_exception": (
                    plans[code].get("scope_exception")
                    if signed_code
                    else previous["scope_exception"]
                ),
            }
        )
    if set(old) != {code for (code,) in rows}:
        raise ValueError("Missing an original activity record for the Plan 9 selection")
    return _frame(audits)


class Wave6Opening(Opening):
    """Reconstitute the current scope while preserving all historical attempts."""

    wave = 5
    bounded_wave = 6

    def __init__(self, source, selection):
        self.corpus, self.report, history = selection
        self.prior_opening = previous = source.parent.opening
        self.sequence = history.sequences["w005-requalified"]
        self.historical_wave_rates = self.report["historical_wave_rates"]
        if (
            self.report["precomparison_pass"] is not True
            or self.corpus.height != PRIOR_SELECTED
            or len(self.report["quota_deficits"]) != PRIOR_GAPS
            or set(self.historical_wave_rates) != set(map(str, range(1, 6)))
            or not all(rate["passes"] for rate in self.historical_wave_rates.values())
            or self.historical_wave_rates != history.qualifications[-1]["wave_rates"]
        ):
            raise ValueError("Plan 9 opening differs from its signed pass inventory")

        self.screen = source.read_full_screen()
        self.incumbents = set(self.corpus["example_id"])
        self.retired = set(self.screen["example_id"]) - self.incumbents
        _, reviewed = _joined(self.screen, history.judged)
        self.selected_ids = defaultdict(set)
        for row in self.corpus.iter_rows(named=True):
            eid = row["example_id"]
            evidence = reviewed.get(eid, {})
            if (
                not evidence.get("active")
                or not evidence.get("mechanically_eligible")
                or evidence.get("outcome") != "exact"
                or any(
                    evidence.get(field) != row[field]
                    for field in (
                        "code",
                        "slot",
                        "activity_id",
                        "description",
                        "judgment_sha256",
                        "batch_sha256",
                    )
                )
            ):
                raise ValueError(f"Missing current evidence for prior example {eid}")
            self.selected_ids[row["code"]].add(eid)
        self.screen = self.screen.with_columns(
            pl.col("example_id").is_in(self.incumbents).alias("active")
        )
        self.plans = _opening_plans(source, self.report)
        self.spent = previous.spent.copy()
        self.request_order = previous.request_order.copy()
        self.source_roots = previous.source_roots.copy()
        self.original_request = previous.original_request
        child_ids = set(
            self.screen.filter(pl.col("origin") == "wave5_fresh")["example_id"]
        )
        self.fresh_reviews = previous.fresh_reviews | {
            row["review_id"] for eid, row in reviewed.items() if eid in child_ids
        }
        self._bind_origins(source)
        if (
            not set(self.screen["request_sha256"]) <= self.request_order.keys()
            or not set(self.screen["batch_sha256"]) <= self.source_roots.keys()
        ):
            raise ValueError("Missing an original request or response origin")

        self.history = deepcopy(history)
        self.history.activities = _audit_projection(
            self.corpus, self.report, history, self.plans, reviewed
        )
        self.history.evidence = [(WAVE5_PROOF, PASS_SHA256)]
        coverage = {}
        audits = {r["code"]: r for r in self.history.activities.to_dicts()}
        for (code,), rows in self.corpus.partition_by("code", as_dict=True).items():
            audit = audits[code]
            check = {
                "confirmed_activity_ids": audit["confirmed_activity_ids"],
                "scope_exception": audit["scope_exception"],
                "passes": audit["diversity_verified"]
                and len(audit["confirmed_activity_ids"])
                >= (1 if audit["scope_exception"] else 2),
            }
            self.check_coverage(code, check, rows.to_dicts())
            if not check["passes"]:
                raise ValueError(
                    f"Missing or displaced signed activity witness for {code}"
                )
            coverage[code] = check
        self.history.qualifications.append(
            {
                "dispatch": "w005-requalified",
                "wave": 5,
                "sequence": self.sequence,
                "decision": "pass",
                "first_round": self.historical_wave_rates["5"],
                "wave_rates": self.historical_wave_rates,
                "failed_rate_waves": [],
                "pending_semantic_codes": [],
                "exhausted_semantic_codes": [],
                "activity_coverage": coverage,
                "recurring_pairs": deepcopy(self.report["recurring_pairs"]),
                "quota_deficits": deepcopy(self.report["quota_deficits"]),
                "repairs": [],
                "new_primary_reviews": int(
                    sum(history.judged["sequence"] == self.sequence)
                ),
                "secondary_reviews": int(
                    history.judged.filter(pl.col("sequence") == self.sequence)[
                        "needs_second_review"
                    ].sum()
                ),
                "disagreements": self.report.get("disagreements", 0),
                "adjudications": self.report.get("adjudications", 0),
            }
        )

    def _bind_origins(self, source):
        parent_history = source.parent_history
        prior_order = {
            sha: parent_history.sequences[Path(path).parent.name]
            for path, sha in parent_history.evidence
        }
        for ledger in (source.parent, source):
            for name in ledger._names("requests"):
                request, sha = ledger._verify(f"requests/{name}")
                self.spent.update(
                    (request["round"], code) for code in request["batches"].values()
                )
                self.request_order[sha] = (
                    parent_history.sequences[name]
                    if ledger is source.parent
                    else self.sequence,
                    max(
                        (
                            prior_order[d]
                            for d in request["review_evidence"].values()
                            if d in prior_order
                        ),
                        default=self.prior_opening.sequence
                        if ledger is source.parent
                        else self.sequence - 1,
                    ),
                )
            for name in ledger._names("responses"):
                raw = _owned_path(
                    ledger.root, f"responses/{name}/receipt.json"
                ).read_bytes()
                self.source_roots[_hash(raw)] = ledger.root

    def check_coverage(self, code, coverage, selected):
        if code not in self.selected_ids:
            return
        self.prior_opening.check_coverage(code, coverage, selected)
        by_id = {row["example_id"]: row for row in selected}
        dropped = sorted(self.selected_ids[code] - by_id.keys())
        if dropped:
            coverage["missing_prior_example_ids"] = dropped
            coverage["passes"] = False
        signed = self.report["activity_coverage"].get(code)
        if signed:
            incumbent = signed.get("incumbent", [])
            fresh = signed.get("fresh", {})
            boundary = signed.get("boundary")
            present_fresh = {
                activity: [
                    eid
                    for eid in witnesses
                    if eid in by_id and by_id[eid]["activity_id"] == activity
                ]
                for activity, witnesses in fresh.items()
            }
            coverage.update(
                incumbent=[eid for eid in incumbent if eid in by_id],
                fresh=present_fresh,
                boundary=boundary if boundary in by_id else None,
                **_scope_crosswalk(code, incumbent, by_id),
            )
            coverage["passes"] &= (
                (
                    code not in scale_wave5.INCUMBENT_SLOTS
                    or len(coverage["incumbent"]) == 2
                )
                and all(len(ids) >= 2 for ids in present_fresh.values())
                and (
                    code not in scale_wave5.BOUNDARY or coverage["boundary"] is not None
                )
                and coverage["scope_exception"]
                == self.plans[code].get("scope_exception")
            )

    def preserve_selection(self, selected):
        """Keep original row values and provenance for every selected prior ID."""
        added = selected.filter(~pl.col("example_id").is_in(self.incumbents))
        survived = self.corpus.filter(
            pl.col("example_id").is_in(set(selected["example_id"]))
        )
        return pl.concat([survived, added]).sort("code", "slot")


class Wave6Execution(Wave4Dispatch):
    """Bound ordinary request, response, screen and qualification operations to Wave 6."""

    wave = 6
    tranches = TRANCHES
    allow_local_publication = True

    def __init__(self, run, source, design, binding, selection, source_binding):
        ScaleLedger.__init__(
            self,
            run,
            (
                source.parent.config,
                source.references,
                source.manifest,
                _hash(_json(binding)),
            ),
            review_state,
        )
        self.design = design
        self._design_digest = _hash(_json(design))
        self.opening = Wave6Opening(source, selection)
        self.source_dispatch = Path(binding["source_dispatch"])
        self.source_prepare_sha256 = _hash(_json(source_binding))
        self._source_lock_owner = None
        self._request_digests = {}
        self._verified_payloads = {}

    @property
    def opening_proof(self):
        return WAVE5_PROOF, PASS_SHA256

    def _holds_source_locks(self):
        return _CURRENT.get() is self and self._source_lock_owner == get_ident()

    def _verified_dispatch(self):
        return verified_execution(self.root)

    def _check_dispatch_root(self):
        _check_root(self.root)
        self._check_current_evidence()

    def _check_current_evidence(self):
        _owned_bytes(self.root, "receipt.json", self.prepare_sha256)
        _owned_bytes(self.root, WAVE5_PROOF, PASS_SHA256)
        _check_wave5_dispatch_root(self.source_dispatch)
        _owned_bytes(self.source_dispatch, "receipt.json", self.source_prepare_sha256)
        proof = _owned_bytes(self.source_dispatch, WAVE5_PROOF, PASS_SHA256)
        verify_release_artifacts(self.source_dispatch.parent, json.loads(proof))

    def _design(self, wave, supplied):
        if wave != self.wave or _hash(_json(supplied)) != self._design_digest:
            raise ValueError("Wave 6 requires the signed design")
        return self.design

    def _verify(self, key, expected=None, *, seen=None):
        if key != WAVE6_REQUEST:
            return super()._verify(key, expected, seen=seen)
        with self._current_dispatch() as current:
            if current is not self:
                return current._verify(key, expected, seen=seen)
            if expected not in (None, INITIAL_SHA256):
                raise ValueError(
                    "Initial Wave 6 request differs from its expected digest"
                )
            seen = {} if seen is None else seen
            if key not in seen:
                self._check_current_evidence()
                self._check_prepare(seen)
                receipt, _ = _request_files(self.root)
                _request_files(self.source_dispatch)
                # The pinned initial receipt retains its original issuer's prepare digest.
                seen[key] = receipt, INITIAL_SHA256
            return seen[key]

    def _publish_node(self, key, metadata, files):
        stage, name = key.split("/", 1)
        if key == WAVE6_REQUEST:
            raise ValueError(
                "Initial Wave 6 requests originate in signed Plan 9 custody"
            )
        if stage == "responses":
            ((request, sha),) = metadata["parents"].items()
            receipt = json.loads(
                _owned_bytes(self.root, Path(request) / "receipt.json", sha)
            )
            self._validate_generator_role(metadata["generation_config"], receipt)
        if (
            stage in {"assemblies", "releases"}
            and _digest(name)
            and self._holds_source_locks()
        ):
            return ScaleLedger._publish_node(self, key, metadata, files)
        return super()._publish_node(key, metadata, files)

    def _verify_response_contents(self, name, receipt, seen):
        ((request, _),) = receipt["parents"].items()
        self._validate_generator_role(receipt["generation_config"], seen[request][0])
        return super()._verify_response_contents(name, receipt, seen)

    def _validate_generator_role(self, settings, request):
        past = self._prior_roles(request["review_evidence"].items())
        self._require_independent("generation", _generator_ids(settings), past)

    def _prior_roles(self, evidence):
        roles = defaultdict(set)

        def node(name, stage, sha):
            directory = self.root / stage / name
            receipt = json.loads(_owned_bytes(directory, "receipt.json", sha))
            return directory, receipt

        for relative, digest in evidence:
            path = Path(relative)
            if (
                path.parts[0] != "qualifications"
                or path.parent.name not in self.tranches
            ):
                continue
            name = path.parent.name

            qualified_dir, qualified = node(name, "qualifications", digest)
            label_dir, labels = node(
                name, "review-labels", qualified["parents"]["review-labels"]
            )
            _, disagreements = node(
                name, "review-disagreements", labels["parents"]["review-disagreements"]
            )
            for phase in ("primary", "secondary"):
                stage = "locked-" + phase
                lock_dir, lock = node(name, stage, disagreements["parents"][stage])
                roles["blind review"].update(
                    self._identities(
                        _owned_bytes(
                            lock_dir,
                            "judgments.jsonl",
                            lock["files"]["judgments.jsonl"],
                        ),
                        "reviewer_id",
                    )
                )
            roles["adjudication"].update(
                self._identities(
                    _owned_bytes(
                        label_dir,
                        "resolutions.jsonl",
                        labels["files"]["resolutions.jsonl"],
                    ),
                    "resolver_id",
                )
            )
            roles["activity review"].update(
                self._identities(
                    _owned_bytes(
                        qualified_dir,
                        "activities.jsonl",
                        qualified["files"]["activities.jsonl"],
                    ),
                    "auditor_id",
                )
            )
        return roles

    @staticmethod
    def _identities(raw, field):
        return {_identity(json.loads(line)[field]) for line in raw.splitlines()}

    def _require_independent(self, role, identities, roles):
        if any(
            identities & existing for other, existing in roles.items() if other != role
        ):
            raise ValueError(
                f"Wave {self.wave} {role} identities must be independent of other execution roles"
            )

    def validate_review_role(self, stage, role, identities):
        """Keep generation, blind review, adjudication and activity roles disjoint."""
        roles = self._prior_roles(stage.prior.evidence)
        batches = (
            stage.screened()
            .filter(pl.col("wave") == self.wave)["batch_sha256"]
            .unique()
        )
        roles["generation"].update(
            identity
            for batch in batches
            for identity in stage.generators_by_batch[batch]
        )
        if role == "activity review":
            for phase in ("primary", "secondary"):
                roles["blind review"].update(
                    self._identities(
                        stage.read("locked-" + phase)["judgments.jsonl"], "reviewer_id"
                    )
                )
            roles["adjudication"].update(
                self._identities(
                    stage.read("review-labels")["resolutions.jsonl"], "resolver_id"
                )
            )
        self._require_independent(role, identities, roles)


@contextmanager
def verified_execution(run, *, prepare=False):
    """Open the execution root with independently verified Plan 9 source custody."""
    _check_root(run)
    dispatch = run.parent / scale_wave5.RUN_NAME / "dispatch"
    with _wave5_sources(dispatch) as (source, design, source_binding, proof):
        fd = os.open(dispatch, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            files = _verified_initial(dispatch, source, design, source_binding, proof)
            binding = {
                "schema_version": 1,
                "stage": "wave6-execution",
                "run_dir": str(run.resolve()),
                "source_dispatch": str(dispatch.resolve()),
                "source_prepare_sha256": _hash(_json(source_binding)),
                "source_initial_sha256": INITIAL_SHA256,
                "files": {WAVE5_PROOF: PASS_SHA256},
            }
            selection = scale_wave5.build_selection(source)
            ledger = Wave6Execution(
                run, source, design, binding, selection, source_binding
            )
            if prepare:
                _publish_opening(run, binding, proof, files)
            ledger._source_lock_owner = get_ident()
            token = _CURRENT.set(ledger)
            try:
                ledger._verify(WAVE6_REQUEST)
                yield ledger
            finally:
                ledger._source_lock_owner = None
                _CURRENT.reset(token)
        finally:
            os.close(fd)


def prepare_execution(run):
    """Publish an immutable local copy of the verified opening request and pass."""
    with verified_execution(run, prepare=True):
        pass


def open_execution(run):
    with verified_execution(run) as ledger:
        return ledger
