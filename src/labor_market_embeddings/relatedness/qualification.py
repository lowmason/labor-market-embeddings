"""Deterministic decisions on independently authenticated custodian aggregates.

The caller supplies a trusted verifier selected by operator policy. It must bind
the exact purpose and content digest to an admitted producer or owner record.
No JSON field in a submitted receipt can select that verifier.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import asdict, dataclass
from decimal import Decimal
from itertools import product
from math import isfinite
from re import fullmatch
from typing import Any

from labor_market_embeddings.relatedness.scoring import ARMS
from labor_market_embeddings.retrieval.admission import metadata_digest


def _pin(value):
    if not isinstance(value, str) or not fullmatch("[0-9a-f]{64}", value):
        raise ValueError("missing evidence digest")
    return value


class VerifiedReceipt:
    """Bind an immutable snapshot of a verified receipt to its authorized purpose."""

    def __init__(self):
        raise TypeError("use the trusted admission verifier")

    @classmethod
    def from_verifier(cls, body: Mapping, *, purpose: str, verifier: Callable):
        snapshot = json.dumps(dict(body), allow_nan=False)
        digest = metadata_digest(json.loads(snapshot))
        result = object.__new__(cls)
        result._proof = (_pin(verifier(purpose, digest)), purpose, digest, snapshot)
        return result

    def read(self, purpose):
        provenance, granted, digest, snapshot = self._proof
        if granted != purpose:
            raise ValueError(f"missing authorized {purpose} receipt")
        return json.loads(snapshot), {"digest": digest, "authority": provenance}


def _read(receipt, purpose):
    if not isinstance(receipt, VerifiedReceipt):
        raise TypeError(f"missing authorized {purpose} receipt")
    return receipt.read(purpose)


@dataclass(frozen=True)
class QualificationCriteria:
    anchor_fraction: float = 0.60
    partner_share: float = 0.80
    recurrence: float = 0.50
    effective_eins: int = 100
    invalid_fraction: float = 0.05
    half_width: float = 0.03


@dataclass(frozen=True)
class DevelopmentResult:
    group: str
    receipt: VerifiedReceipt


@dataclass(frozen=True)
class Selection:
    status: str
    reasons: tuple
    grid: dict
    winning_rule: str | None
    reference: str | None
    evidence: dict
    criteria: QualificationCriteria
    frame_digest: str


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("missing nonnegative integer count")
    return value


def _number(value, low, high):
    if (
        type(value) not in (int, float)
        or not isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError("invalid numeric evidence")
    return value


def _fraction(top, base):
    if _count(base) == 0 or _count(top) > base:
        raise ValueError("undefined matched denominator or inconsistent numerator")
    return top / base


def _coverage(row):
    return _fraction(row["positive_anchors"], row["anchors"]), _number(
        row["observable_share"], 0, 1
    )


def _checks(values, n):
    if len(values) != n or any(type(v) is not bool for v in values):
        raise ValueError("incomplete null diagnostics")
    return all(values)


def _sensitivity(pooled, names=("singleton", "high_breadth")):
    summaries = {}
    for name in names:
        row = pooled["sensitivities"][name]
        summary = {
            key: _count(row[key])
            for key in ("matched_peer_cells", "removed_clusters", "removed_pair_mass")
        }
        scores = {}
        for arm in row["matched"]:
            matched = _count(arm["matched_anchors"])
            scores[arm["arm"]] = {
                "matched_anchors": matched,
                "baseline": _number(arm["ndcg"], 0, 1) if matched else None,
                "sensitivity": _number(arm["ndcg_right"], 0, 1) if matched else None,
            }
        if (
            set(scores) != set(ARMS)
            or len(row["matched"]) != len(ARMS)
            or len({v["matched_anchors"] for v in scores.values()}) != 1
        ):
            raise ValueError("sensitivity requires all fixed arms on matched support")
        summaries[name] = dict(summary, scores=scores)
    return summaries


def _gain_views(views):
    result = {}
    for frame in ("original", "matched"):
        group = views[frame]
        expected = None
        result[frame] = {}
        for gain in ("binary", "continuity", "successor"):
            row = group[gain]
            n = _count(row["matched_anchors"])
            cells = _count(row["matched_peer_cells"])
            identity = (_pin(row["support_digest"]), n, cells)
            if expected is not None and identity != expected:
                raise ValueError(
                    "gain views need identical support identity and denominators"
                )
            expected = identity
            if row["arms"] != list(ARMS) or set(row["scores"]) != set(ARMS):
                raise ValueError("gain views require frozen arm order")
            for value in row["scores"].values():
                if n:
                    _number(value, 0, 1)
                elif value is not None:
                    raise ValueError("zero anchors have undefined mean")
            result[frame][gain] = row
    return result


def _bound_procedure(pre_score, frame_digest, criteria):
    expected = {"criteria": asdict(criteria), "min_j": [1, 2, 3], "shrink": [2, 5]}
    if metadata_digest(dict(pre_score)) != frame_digest or metadata_digest(
        pre_score.get("qualification")
    ) != metadata_digest(expected):
        raise ValueError(
            "qualification procedure differs from the authenticated pre-score freeze"
        )


def select_rule(
    groups: Sequence[DevelopmentResult],
    *,
    criteria: QualificationCriteria,
    frame_digest: str,
) -> Selection:
    """Evaluate an authorized joint recurrence receipt and a fresh pooled rebuild."""
    grid = {}
    evidence = {}
    try:
        _pin(frame_digest)
        if len(groups) != 2 or len({g.group for g in groups}) != 2:
            raise ValueError("two independent selection groups required")
        body, proof = _read(groups[0].receipt, "employer_selection")
        if _read(groups[1].receipt, "employer_selection")[1] != proof:
            raise ValueError("missing common joint recurrence receipt")
        if (
            sorted(body["groups"]) != sorted(g.group for g in groups)
            or body["frame_digest"] != frame_digest
            or any(_count(body[k]) for k in ("ein_overlap", "sealed_ein_overlap"))
        ):
            raise ValueError("selection frame or EIN separation unverified")
        _bound_procedure(body["pre_score"], frame_digest, criteria)
        evidence.update(receipt=proof, groups=sorted(body["groups"]))
        candidates = []
        for j, shrink in product((1, 2, 3), (2, 5)):
            rule = f"{j}/{shrink}"
            row = body["grid"][rule]
            first, second = map(_coverage, row["coverage"])
            coverage, partners = map(min, zip(first, second, strict=True))
            recurrence = _fraction(row["both_j_positive"], row["common_positive_union"])
            _count(row["lost_pairs"])
            passed = (
                _checks(row["null_checks_passed"], 2)
                and coverage >= criteria.anchor_fraction
                and partners >= criteria.partner_share
                and recurrence >= criteria.recurrence
            )
            grid[rule] = dict(
                row, recurrence=recurrence, minimum_coverage=coverage, passed=passed
            )
            if passed:
                candidates.append((recurrence, coverage, -j, shrink, rule))
        if not candidates:
            return Selection(
                "unsupported",
                ("no passing setting",),
                grid,
                None,
                None,
                evidence,
                criteria,
                frame_digest,
            )
        winner = max(candidates)[-1]
        pooled = body["pooled_rebuild"][winner]
        scores = {arm: _number(pooled["scores"][arm], 0, 1) for arm in ARMS}
        reference = max(ARMS, key=scores.__getitem__)
        evidence.update(
            scores=scores,
            rankings_digest=_pin(pooled["rankings_digest"]),
            sensitivities=_sensitivity(pooled),
            views=_gain_views(pooled["views"]),
        )
        return Selection(
            "selected", (), grid, winner, reference, evidence, criteria, frame_digest
        )
    except (ValueError, TypeError, KeyError) as error:
        return Selection(
            "pending", (str(error),), grid, None, None, evidence, criteria, frame_digest
        )


def freeze_selection(
    selection: Selection,
    *,
    pre_score: Mapping[str, Any],
    confirmation_scope: Mapping[str, Any],
) -> dict:
    if (
        selection.status != "selected"
        or selection.frame_digest != metadata_digest(dict(pre_score))
        or confirmation_scope.get("purpose") != "employer_confirmation"
        or not confirmation_scope.get("group")
        or confirmation_scope["group"] in selection.evidence["groups"]
    ):
        raise ValueError(
            "selection, pre-score frame and independent confirmation scope required"
        )
    _bound_procedure(pre_score, selection.frame_digest, selection.criteria)
    body = deepcopy(
        {
            "selection": asdict(selection),
            "pre_score": dict(pre_score),
            "confirmation_scope": dict(confirmation_scope),
        }
    )
    return dict(body, digest=metadata_digest(body))


def clears_margin(lower_95: float, margin: float) -> bool:
    return _number(lower_95, -1, 1) > _number(margin, 0, 1)


def _invalid_fraction(data):
    bad, good = map(_count, (data["invalid_draws"], data["usable_draws"]))
    if bad + good != 1999:
        raise ValueError("incomplete draw budget")
    return bad / (bad + good)


def _paired_row(data, reference):
    alt = "tree" if reference == "popularity" else "popularity"
    rows = [r for r in data["contrasts"] if {r["left"], r["right"]} == {reference, alt}]
    if len(rows) != 1:
        raise ValueError("missing fixed contrast")
    return rows[0]


def _paired_point(data, reference):
    row = _paired_row(data, reference)
    point = _number(row["point"], -1, 1)
    return point if row["left"] == reference else -point


def _interval(data, reference, n):
    if data["clusters_per_draw"] != n or n <= 0:
        raise ValueError("missing fixed paired contrast or mismatched draw size")
    row = _paired_row(data, reference)
    point, lo, hi = (
        Decimal(str(_number(row[k], -1, 1))) for k in ("point", "lower", "upper")
    )
    if hi < lo:
        raise ValueError("unordered paired interval")
    if row["right"] == reference:
        point, lo, hi = -point, -hi, -lo
    bad, good = map(_count, (data["invalid_draws"], data["usable_draws"]))
    if (
        bad + good != 1999
        or not good
        or len(data["draw_effective_support"]) != bad + good
    ):
        raise ValueError("missing valid paired draws or effective support")
    support = [_number(v, 0, n) for v in data["draw_effective_support"]]
    return {
        "point": float(point),
        "half_width": float((hi - lo) / 2),
        "maximum_deviation": float(max(point - lo, hi - point)),
        "invalid_fraction": bad / (bad + good),
        "effective_eins": _number(
            data["effective_supporting_clusters"], 0, data["total_clusters"]
        ),
        "mean_draw_effective_eins": sum(support) / len(support),
        "clusters_per_draw": n,
    }


def qualify(
    freeze: Mapping[str, Any],
    confirmation: Mapping[str, Any] | None,
    *,
    precision: Mapping[str, Any] | None,
    margin: Mapping[str, Any] | None,
    stage7_path: Mapping[str, Any] | None,
) -> dict:
    """Apply the frozen criteria. Only independently verified inputs carry authority."""
    provenance = {}
    findings = {}
    pending = []

    def receipt(source, purpose):
        data, pin = _read(source, purpose)
        if data.get("freeze_digest") != freeze["digest"]:
            raise ValueError(f"{purpose} freeze mismatch")
        provenance[purpose] = pin
        return data

    def result(status, *reasons):
        return {
            "disposition": status,
            "reasons": list(reasons),
            "authorized_provenance": provenance,
            "findings": findings,
            "unresolved": list(dict.fromkeys(pending)),
            "next_evidence": list(reasons) if status == "pending" else [],
        }

    try:
        if (
            metadata_digest({k: v for k, v in freeze.items() if k != "digest"})
            != freeze["digest"]
        ):
            raise ValueError("selection freeze digest mismatch")
        selected = freeze["selection"]
        criteria = QualificationCriteria(**selected["criteria"])
        _bound_procedure(freeze["pre_score"], selected["frame_digest"], criteria)
        conf = receipt(confirmation, "employer_confirmation")
        if (
            conf["group"] != freeze["confirmation_scope"]["group"]
            or any(
                _count(conf[k]) for k in ("selection_ein_overlap", "sealed_ein_overlap")
            )
            or conf["rankings_digest"] != selected["evidence"]["rankings_digest"]
        ):
            raise ValueError("missing independent EIN evidence or fixed rankings")
        reference = selected["reference"]
        data = conf.get("interval", {})
        # Each measurement remains evidence even if a different gate is unresolved.
        failed = []

        def gate(label, measure):
            try:
                if not measure():
                    failed.append(label)
            except (KeyError, ValueError, TypeError):
                pending.append(label)

        coverage = conf.get("coverage", {})
        gate(
            "anchor coverage",
            lambda: (
                _fraction(coverage["positive_anchors"], coverage["anchors"])
                >= criteria.anchor_fraction
            ),
        )
        gate(
            "partner coverage",
            lambda: (
                _number(coverage["observable_share"], 0, 1) >= criteria.partner_share
            ),
        )
        gate(
            "link recurrence",
            lambda: (
                _fraction(conf["replicated"], conf["common_selection_links"])
                >= criteria.recurrence
            ),
        )
        gate("null diagnostics", lambda: _checks([conf["null_checks_passed"]], 1))
        gate(
            "effective supporting EINs",
            lambda: (
                _number(
                    data["effective_supporting_clusters"],
                    0,
                    _count(data["total_clusters"]),
                )
                >= criteria.effective_eins
            ),
        )
        gate(
            "invalid draw frequency",
            lambda: _invalid_fraction(data) <= criteria.invalid_fraction,
        )
        full = {"point": None, "half_width": None, "maximum_deviation": None}
        try:
            total = _count(data["total_clusters"])
            full = _interval(data, reference, total)
        except (TypeError, KeyError, ValueError) as error:
            pending.append(str(error))
        findings.update(
            interval=full,
            coverage=coverage,
            replicated=conf.get("replicated"),
            common_selection_links=conf.get("common_selection_links"),
        )
        gate("paired point advantage", lambda: _paired_point(data, reference) > 0)
        gate("paired half-width", lambda: full["half_width"] <= criteria.half_width)

        # Publish each authorized diagnostic independently, even when a different
        # measurement cannot be computed from the same receipt.
        def record(destination, key, label, read):
            try:
                destination[key] = read()
            except (TypeError, ValueError, KeyError):
                pending.append(label)

        record(
            full,
            "invalid_fraction",
            "invalid draw frequency",
            lambda: _invalid_fraction(data),
        )
        record(
            full,
            "point",
            "paired point advantage",
            lambda: _paired_point(data, reference),
        )
        record(
            full,
            "effective_eins",
            "effective supporting EINs",
            lambda: _number(
                data["effective_supporting_clusters"], 0, _count(data["total_clusters"])
            ),
        )
        record(findings, "lost_pairs", "lost pairs", lambda: _count(conf["lost_pairs"]))
        findings["sensitivities"] = {}
        for name in ("singleton", "high_breadth"):
            record(
                findings["sensitivities"],
                name,
                f"{name} sensitivity",
                lambda name=name: _sensitivity(conf, (name,))[name],
            )
        if isinstance(conf.get("scope_limits"), str) and conf["scope_limits"].strip():
            findings["scope_limits"] = conf["scope_limits"]
        else:
            pending.append("scope limits")
        if failed:
            return result("unsupported", *failed)
        if pending:
            return result("pending", *dict.fromkeys(pending))
        design = receipt(precision, "precision")
        if (
            design["confirmation_digest"]
            != provenance["employer_confirmation"]["digest"]
        ):
            raise ValueError("precision requires the same confirmation receipt")
        if design["reduced"]["total_clusters"] != total:
            raise ValueError("reduced draws require the same source population")
        findings["reduced"] = _interval(design["reduced"], reference, 3 * total // 4)
        if findings["reduced"]["point"] != full["point"]:
            raise ValueError("reduced draws require the same point estimate")
        for k in ("dependence", "proxy_limits", "extrapolation"):
            if not isinstance(design[k], str) or not design[k].strip():
                raise ValueError(f"missing precision {k}")
            findings[k] = design[k]
        decision = receipt(margin, "owner_margin")
        if (
            decision["precision_digest"] != provenance["precision"]["digest"]
            or decision["before_candidate_scoring"] is not True
        ):
            raise ValueError(
                "owner margin must bind development findings before candidate scoring"
            )
        absolute = _number(decision["absolute_margin"], 0, 1)
        if full["maximum_deviation"] > absolute:
            return result("unsupported", "proxy cannot resolve owner margin")
        path = receipt(stage7_path, "stage7_path")
        _pin(path["commitment_digest"])
        if (
            path["mode"] == "custodian_paired_draws"
            and path["both_frozen_arms_same_draws"] is True
        ):
            pass
        elif path["mode"] == "scoped_records":
            _pin(path["reviewable_scope_digest"])
        else:
            raise ValueError("missing reviewable Stage 7 paired inference route")
        findings.update(absolute_margin=absolute, stage7_path=path["mode"])
        return result("qualified")
    except (TypeError, KeyError, ValueError) as error:
        return result("pending", str(error))
