"""Stage 5 verified producer assignments and pre-opening study checks."""

from dataclasses import asdict, replace
from datetime import datetime

import polars as pl

from .admission import (
    FILED_MEMBERS,
    ReadPermit,
    _digest,
    _filename,
    _make_permit,
    _strings,
    _text,
    metadata_digest,
)
from .run import _ADJ, _DESIGN, _STRATA, _column_map, _keys, _normalization
from .scorecard import _metrics
from .shortlist_study import _TARGET, _ready, validate_study_groups

CONSUMER = "specs/industry-naics-shortlist-comparison.md"
_INDEPENDENT = {"R-INDEP-" + state for state in ("AZ", "ND", "MA", "MD", "OH", "SC", "NYDBE")}
_FIT = {"R-SYN-FIT"} | _INDEPENDENT
_SOURCE_CLEARANCES = {
    "R-INDEP-NYDBE": "verified_pairs_and_edition",
    "R-INDEP-AZ": "editable_firm_field_and_certifier_codes",
    "R-INDEP-ND": "firm_text_separate_from_work_category",
    "R-INDEP-MA": "primary_or_all_code_export_and_certifier_edits",
    "R-INDEP-MD": "current_export_authorship_and_terms",
    "R-INDEP-OH": "certification_migration_and_supplementary_text",
    "R-INDEP-SC": "authored_description_in_named_export",
}
_PARTITIONS = {
    "fit": {"training"},
    "filed": {"validation"},
    "development": {"development", "validation"},
    "final": {"final", "sealed"},
}
_USES = {
    "fit": "fit_encoder",
    "filed": "historical_diagnostic",
    "development": "calibration_and_estimation",
    "final": "final_evaluation",
}


def _fit_source(admission, freeze):
    source = admission["fit_source"]
    role = admission["role"]
    if role not in _FIT or source["role"] != role or source["release"] != admission["release"]:
        raise ValueError("Wrong fit source assignment")
    if source["source_id"] != role.removeprefix("R-"):
        raise ValueError("Wrong source identity")
    if (
        source["projection_digest"] != metadata_digest(admission["projection"])
        or source["members_digest"] != metadata_digest(admission["members"])
        or source["eligible_keys_digest"] != admission["eligible_keys_digest"]
        or source["benchmark_inputs"] != "excluded"
        or source["source_class"]
        != ("codebook_derived" if role == "R-SYN-FIT" else "independent_establishment")
    ):
        raise ValueError("Source qualification differs from assigned release, fields, or keys")
    required = {
        "rights",
        "authorship",
        "coding_authority",
        "edition",
        "coverage",
        "firm_concentration",
        "query_overlap",
        "ita_judge_overlap",
        "census_judge_overlap",
        "eligible_fields",
    }
    if role == "R-SYN-FIT":
        if source.get("qualification") not in {"accepted_284_gaps", "qualified_replacement"}:
            raise ValueError("Synthetic qualification unresolved")
        required |= {"checkpoint", "qualification_receipt"}
    if role in _SOURCE_CLEARANCES:
        required.add(_SOURCE_CLEARANCES[role])
    if role == "R-INDEP-NYDBE":
        if source.get("disposition") != "producer_hold_lifted":
            raise ValueError("New York producer hold")
        required.add("hold_disposition")
    for name in required:
        receipt = source["clearances"][name]
        if (
            receipt["status"] != "accepted"
            or receipt["role"] != role
            or receipt["release"] != admission["release"]
        ):
            raise ValueError("Missing source-specific fit clearance")
        _text(receipt, "evidence")
    if not freeze["objective_digest"] or freeze["public_outputs"] or len(admission["members"]) != 1:
        raise ValueError("Fit requires a private single-source assignment")
    _digest(freeze["objective_digest"])


def _final_scorers(admission, freeze, study):
    arms = freeze["arms"]
    if (
        study["reference"] != freeze["reference_arm"]
        or study["reference_digest"] != freeze["reference_digest"]
        or set(arms) != {"original", study["challenger"]}
        or arms != study["arm_pins"]
        or study["operating_point"] != asdict(_TARGET)
        or freeze["operating_point"] != asdict(_TARGET)
        or study["precision"]["kind"] != freeze["kind"]
        or study["precision"]["group_pins_digest"] != admission["group_pins_digest"]
    ):
        raise ValueError("Final scorers or operating point differ from the prior selection")
    cutoff = datetime.fromisoformat(study["selection_cutoff"])
    for name, arm in arms.items():
        model = freeze["model_receipts"][name]
        scope = freeze["scorer_authorities"][name]
        if (
            not _ready(arm, study["precision"], cutoff)
            or arm["config_digest"] != freeze["config_digest"]
            or arm["model_receipt_digest"] != metadata_digest(model)
            or arm["authority_scope_digest"] != metadata_digest(scope)
            or arm["scorer_digest"] != scope["scorer_digest"]
            or arm["scorer_digest"] != model["scorer_digest"]
            or scope["status"] != "admitted"
            or scope["consumer"] != CONSUMER
            or scope["revision"] != admission["revision"]
            or scope["kind"] != freeze["kind"]
            or "final" not in scope["purposes"]
        ):
            raise ValueError("Final scorer lacks verified authority at the prior selection")


def _group_checks(admission, freeze, purpose):
    groups = pl.DataFrame(freeze["allocation"])
    pins = validate_study_groups(groups)
    if metadata_digest(pins) != admission["group_pins_digest"]:
        raise ValueError("Custodian group or weight pin mismatch")
    splits = ["final"] if purpose == "final" else ["calibration", "estimation"]
    keys = groups.filter(pl.col("split").is_in(splits))["case_id"].to_list()
    if set(keys) != set(freeze["eligible_keys"]):
        raise ValueError("Group allocation differs from assigned projection")
    if pins["final"]["weight_digest"] is None or any(not p["weight_digest"] for p in pins.values()):
        raise ValueError("Missing custodian population weights")
    _digest(freeze["judgments_digest"])
    if purpose == "final":
        study = freeze["study"]
        calculated = metadata_digest({k: v for k, v in study.items() if k != "freeze_digest"})
        if (
            study["status"] != "frozen"
            or calculated != study["freeze_digest"]
            or calculated != admission["prior_study_digest"]
            or pins != study["group_pins"]
        ):
            raise ValueError("Final study freeze or group allocation mismatch")
        _final_scorers(admission, freeze, study)
        exp = admission["exposure"]
        if (
            exp["status"] != "cleared"
            or exp["study_digest"] != calculated
            or exp["evidence_digest"] != metadata_digest(exp["review"])
            or exp["review"]["group_pins_digest"] != admission["group_pins_digest"]
            or exp["review"]["selection_or_tuning_exposure"] != "none"
            or exp["group_pins_digest"] != admission["group_pins_digest"]
        ):
            raise ValueError("Final exposure clearance mismatch")
        if admission["partition"] == "sealed":
            _filename(admission["sole_run_id"])
        if datetime.fromisoformat(study["selection_cutoff"]) >= datetime.fromisoformat(
            admission["verified_at"]
        ):
            raise ValueError("Final authority must follow selection freeze")


def authorize_shortlist_read(
    admission: dict, freeze: dict, *, purpose: str, scorer_digest: str
) -> ReadPermit:
    """Return a byte permit only after validating its projected members and output policy."""
    permit, _, _ = _shortlist_contract(admission, freeze, purpose=purpose, scorer_digest=scorer_digest)
    return permit


def _shortlist_contract(admission, freeze, *, purpose, scorer_digest):
    """Authenticate once and share the checked projections with the consuming operation."""
    if admission.get("consumer") != CONSUMER or admission.get("status") != "admitted":
        raise ValueError("Missing Stage 5 producer assignment")
    if (
        purpose not in _PARTITIONS
        or freeze.get("purpose") != purpose
        or admission.get("purpose") != purpose
        or admission["partition"] not in _PARTITIONS[purpose]
        or freeze["partition"] != admission["partition"]
        or freeze["release"] != _text(admission, "release")
        or freeze["revision"] != _text(admission, "revision")
        or freeze["reference_digest"] != _digest(scorer_digest)
        or metadata_digest(admission) != freeze["admission_digest"]
        or metadata_digest({k: v for k, v in freeze.items() if k != "admission_digest"})
        != admission["operation_digest"]
    ):
        raise ValueError("Operation differs from verified assignment")
    role = _text(admission, "role")
    scopes = frozenset(_strings(admission["scopes"]))
    uses = frozenset(_strings(freeze["uses"]))
    track = {"fit": "fit", "development": "adjudicated", "final": "adjudicated", "filed": "filed"}[purpose]
    roles = {
        "fit": _FIT,
        "development": {"R-ADJ-DEV"},
        "filed": {"R-FILED-DEV"},
        "final": {"R-ADJ-SEALED" if admission["partition"] == "sealed" else "R-ADJ-FINAL"},
    }
    required = {role}
    if track == "adjudicated":
        required |= {"R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS"}
        if "publication" in uses:
            required.add("R-ADJ-PUBLISH")
        if "linkage" in uses:
            required.add("R-ADJ-LINK")
    if (
        role not in roles[purpose]
        or not required <= scopes
        or admission["track"] != track
        or admission.get("authorized_use") != _USES[purpose]
        or uses - {"publication", "linkage"}
        or ("linkage" in uses and track != "adjudicated")
    ):
        raise ValueError("Missing source or assessment assignment")
    if (
        track == "adjudicated"
        and "linkage" not in uses
        and admission.get("groups_require_linkage") is not False
    ):
        raise ValueError("Linked dependence groups require scope")
    if admission.get("kind") not in {"fixture", "operational"} or admission["kind"] != freeze["kind"]:
        raise ValueError("Invalid producer evidence kind")
    _keys(freeze["eligible_keys"], admission["eligible_keys_digest"])
    if purpose == "fit":
        _fit_source(admission, freeze)
    if track == "adjudicated":
        _group_checks(admission, freeze, purpose)
    permit = _make_permit(admission, freeze, track, scorer_digest, role, scopes, uses, CONSUMER)
    if purpose == "final" and permit.partition == "sealed":
        permit = replace(permit, sole_run_id=admission["sole_run_id"])
    if type(freeze.get("private_runtime", False)) is not bool or (
        freeze.get("private_runtime", False) and admission.get("private_runtime") is not True
    ):
        raise ValueError("Private runtime logging needs explicit permission")
    mappings, policies = _projection_and_outputs(admission, freeze, permit)
    return permit, mappings, policies


def _score_policy(admission, freeze, permit):
    policy = freeze["output_policy"]
    if policy != admission["output_policy"] or set(policy) != set(permit.allowed_outputs):
        raise ValueError("Aggregate output inventory does not match assignment")
    allowed = {"scorecard.json"}
    if permit.purpose in {"development", "final"}:
        allowed.add("study.json" if permit.purpose == "development" else "decision.json")
    if set(policy) != allowed:
        raise ValueError("Unsupported output inventory")
    for name, terms in policy.items():
        if (
            type(terms["minimum_cell_size"]) is not int
            or terms["minimum_cell_size"] < 1
            or terms["suppression"] != "withhold_entire_artifact"
        ):
            raise ValueError("Invalid suppression scope")
        if name == "scorecard.json":
            if (
                set(terms) != {"metrics", "groups", "weightings", "minimum_cell_size", "suppression"}
                or not terms["metrics"]
                or not set(terms["metrics"]) <= set(_metrics(permit.track, bounded=True))
                or not terms["groups"]
                or not terms["weightings"]
                or not set(terms["weightings"]) <= {"population", "pair", "record", "phrase"}
            ):
                raise ValueError("Unsupported aggregate metrics or weights")
        elif terms.get("schema") != name[:-5] + "-v1" or set(terms) != {
            "schema",
            "minimum_cell_size",
            "suppression",
        }:
            raise ValueError("Unsupported study output contract")
        elif name in permit.public_outputs:
            raise ValueError("Study and decision receipts require private destinations")
    return policy


def _projection_and_outputs(admission, freeze, permit):
    purpose = permit.purpose
    if purpose == "fit":
        if set(permit.allowed_outputs) != {"receipt.json", "checkpoint.zip"} or permit.public_outputs:
            raise ValueError("Invalid private model output inventory")
        (member,) = permit.members
        mapping = _column_map(admission, permit, member, {"case_id", "partition", "description", "code"})
        return {member: mapping}, permit.allowed_outputs
    adapted = freeze.get("adapted_models", {})
    model_members = [v["member"] for v in adapted.values()]
    if (
        not set(adapted) <= {"adapted_synthetic", "adapted_independent"}
        or not set(adapted) <= set(freeze["arms"])
        or len(model_members) != len(set(model_members))
        or any(permit.projection.get(member) != ("checkpoint",) for member in model_members)
    ):
        raise ValueError("Invalid adapted artifact or projection")
    policies = _score_policy(admission, freeze, permit)
    data_members = set(permit.members) - {v["member"] for v in freeze.get("adapted_models", {}).values()}
    if purpose == "filed":
        if data_members != FILED_MEMBERS:
            raise ValueError("Filed operation requires exactly the assigned historical projection")
        mappings = _normalization(admission, freeze, permit)
    else:
        (member,) = data_members
        required = _ADJ | {"split", "cluster_id", "design_method"}
        mappings = {
            member: _column_map(
                admission, permit, member, required, _DESIGN | _STRATA | {"exact_copy", "record_weight"}
            )
        }
        if purpose == "development":
            precision = freeze["precision"]
            if precision["kind"] != freeze["kind"]:
                raise ValueError("Inconsistent precision and assignment evidence kind")
            for key, pin in precision.items():
                if key.endswith("_digest") and key != "group_pins_digest":
                    if metadata_digest(freeze["precision_evidence"][key]) != pin:
                        raise ValueError("Prospective precision evidence pin mismatch")
    return mappings, policies
