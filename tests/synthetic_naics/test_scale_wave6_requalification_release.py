"""Fictional Plan 11 selection, review custody and aggregate replay regressions."""

import json
from contextlib import contextmanager
from copy import deepcopy
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_requalification as cohort,
)
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_requalification_release as release,
)
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.scale_review import (
    JUDGED_SCHEMA,
    ReviewHistory,
    export_review,
    lock_pass,
    qualify,
)
from labor_market_embeddings.synthetic_naics.screen import normalize

pytest_plugins = ("test_scale_wave6_requalification",)


def example(code, slot, *, fresh=False):
    key = f"{code}-{slot}-{'new' if fresh else 'old'}"
    text = "A fictional description " + key
    close = cohort.SLOT_FORMAT[slot] == "close_code"
    return {
        "example_id": key,
        "description": text,
        "code": code,
        "slot": slot,
        "format": cohort.SLOT_FORMAT[slot],
        "activity_id": "B" if fresh else "original",
        "active": True,
        "mechanically_eligible": True,
        "normalized_text": normalize(text),
        "response_status": "generated",
        "rejection_reasons": [],
        "attempt": 1,
        "round": 1 if fresh else 3,
        "source_locators": ["source"],
        "activity_locators": ["source"],
        "contrast_locators": ["contrast"] if close else [],
        "alternative_code": (
            "561210" if fresh else cohort.BOUNDARIES.get((code, slot), "111111")
        )
        if close
        else None,
        "distinguishing_fact": "Distinct work" if close else None,
        "contrast_index": 2 if fresh and close else None,
        "prompt_revision": "fiction",
        "model_version": "generator",
        "generation_config": "{}",
        "batch_sha256": "0" * 64,
        "judgment_sha256": "1" * 64,
        "activity_sha256": cohort.STOP_SHA,
        "provenance": "synthetic",
        "origin": "new" if fresh else "old",
    }


def judgment(row):
    return {
        "example_id": row["example_id"],
        "review_id": "r" + row["example_id"],
        "assigned_code": row["code"],
        "outcome": "exact",
        "description_sha256": _hash(row["description"].encode()),
        "judgment_sha256": "1" * 64,
        "needs_second_review": row["slot"] in (16, 23, 24, 25),
        "independent_exact": row["slot"] in (16, 23, 24, 25),
        "sequence": 1,
        "generated_sequence": 1,
        "dispatch_review_sequence": 0,
    }


def fictional_selection():
    codes = [*cohort.TARGETS, "222222"]
    rows = [example(c, s) for c in codes for s in range(1, 26)]
    fresh = [example(cohort.HOMES, s, fresh=True) for s in cohort.REPLACEMENTS]
    history = ReviewHistory(
        judged=pl.DataFrame(map(judgment, rows), schema=JUDGED_SCHEMA),
        activities=pl.DataFrame(
            [{"code": c, "boundary_review_ids": []} for c in codes]
        ),
        qualifications=[
            {
                "wave_rates": {str(w): {"passes": True} for w in range(1, 7)},
                "activity_coverage": {
                    c: {"passes": c not in cohort.TARGETS} for c in codes
                },
                "recurring_pairs": [],
                "quota_deficits": [],
            }
        ],
        sequences={"stop": 10},
    )
    witnesses = [
        {
            "example_id": r["example_id"],
            "code": r["code"],
            "slot": r["slot"],
            "review_id": judgment(r)["review_id"],
            "original_activity_id": "original",
            "reviewed_activity_id": "A",
            "description_sha256": judgment(r)["description_sha256"],
            "alternative_code": r["alternative_code"],
            "independent_exact": judgment(r)["independent_exact"],
        }
        for r in rows
        if r["code"] in cohort.TARGETS
        and (r["code"] != cohort.HOMES or r["slot"] not in cohort.REPLACEMENTS)
    ]
    ledger = SimpleNamespace(
        prior_corpus=pl.DataFrame(rows, schema=scale_release.CORPUS_SCHEMA),
        parent_history=history,
        parent=SimpleNamespace(opening=SimpleNamespace(fresh_reviews=set())),
        witnesses=witnesses,
        manifest=pl.DataFrame({"code": codes, "wave": [6] * 3}),
        prepare_sha256="3" * 64,
        request_digest="4" * 64,
        design={},
        preflight={"designer_id": "designer", "reviewer_id": "preflight"},
    )
    return ledger, rows, fresh


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "unrelated_collision",
        "missed_boundary",
        "rejected_activity",
        "missing_secondary",
        "missing_witness",
    ],
)
def test_scoped_selection_changes_only_three_slots_and_holds_losses(change):
    ledger, rows, fresh = fictional_selection()
    child = [judgment(r) for r in fresh]
    decisions = {
        r["example_id"]: {
            "review_id": j["review_id"],
            "confirmed": True,
            "boundary_confirmed": r["slot"] == 25,
        }
        for r, j in zip(fresh, child, strict=True)
    }
    if change == "unrelated_collision":
        rows[-1]["active"] = False
    if change == "missed_boundary":
        decisions[fresh[-1]["example_id"]]["boundary_confirmed"] = False
    if change == "rejected_activity":
        decisions[fresh[0]["example_id"]]["confirmed"] = False
    if change == "missing_secondary":
        child[-1]["independent_exact"] = False
    if change == "missing_witness":
        ledger.witnesses.pop()
    corpus, report, history = release._selection(
        ledger,
        pl.DataFrame([*rows, *fresh]),
        pl.DataFrame(fresh),
        pl.DataFrame(child, schema=JUDGED_SCHEMA),
        decisions,
        "5" * 64,
    )
    assert report["precomparison_pass"] == (change == "none")
    assert report["decision"] == ("pending_comparison" if change == "none" else "hold")
    assert corpus.height == ledger.prior_corpus.height
    assert history.qualifications == ledger.parent_history.qualifications
    assert (
        report["historical_wave_rates"]
        == ledger.parent_history.qualifications[-1]["wave_rates"]
    )
    retained = ledger.prior_corpus.filter(
        ~((pl.col("code") == cohort.HOMES) & pl.col("slot").is_in(cohort.REPLACEMENTS))
    )
    assert retained.sort("code", "slot").equals(
        corpus.filter(pl.col("example_id").is_in(set(retained["example_id"]))).sort(
            "code", "slot"
        )
    )
    totals = report["cohort_counts_by_code_format"]
    assert len(totals) == 2 * len(set(cohort.SLOT_FORMAT.values()))
    assert sum(r["attempted"] for r in totals if r["code"] == cohort.HOGS) == 0
    assert sum(r["admitted"] for r in totals) == report["counts"]["admitted"]
    assert bool(report["inactive_or_changed_selected_ids"]) == (
        change == "unrelated_collision"
    )
    if change == "unrelated_collision":
        with pytest.raises(ValueError, match="invalid selected"):
            release._proposal_payloads(ledger, corpus, report)
    if change == "none":
        assert report["counts"]["admitted"] == 3
        assert len(report["activity_coverage"][cohort.HOGS]["incumbent"]) == 25
        assert len(report["activity_coverage"][cohort.HOMES]["incumbent"]) == 22


def test_shadow_review_payload_and_sibling_activity_rejected(tmp_path):
    node = tmp_path / "locked-primary" / cohort.COHORT
    node.mkdir(parents=True)
    for filename in ["receipt.json", "judgments.jsonl", "unbound.json"]:
        (node / filename).write_bytes(b"{}")
    with pytest.raises(ValueError, match="inventory"):
        release._check_inventory(tmp_path)
    (node / "unbound.json").unlink()
    (tmp_path / "requalification-activities" / "w006-r2-repair").mkdir(parents=True)
    with pytest.raises(ValueError, match="inventory"):
        release._check_inventory(tmp_path)


@pytest.mark.parametrize(
    "failure", ["positive", "stale", "missing", "unbound", "clear"]
)
def test_comparison_requires_both_complete_clean_arms(failure):
    from test_scale_release import checked

    corpus = pl.DataFrame([example(cohort.HOMES, 25, fresh=True)])
    assembly = "7" * 64
    evidence = checked(scale_release.comparison_template(corpus, assembly))
    if failure == "positive":
        evidence["baseline"]["status"] = "issue"
        evidence["baseline"]["match_counts"]["validation"]["exact"] = 1
    if failure == "stale":
        evidence["assembly_sha256"] = "9" * 64
    if failure == "missing":
        del evidence["augmented"]["role_counts"]["test"]
    if failure == "unbound":
        evidence["private_text"] = "forbidden"
    if failure == "clear":
        release.verify_clear_comparison(corpus, assembly, _json(evidence))
    else:
        with pytest.raises(ValueError):
            release.verify_clear_comparison(corpus, assembly, _json(evidence))


def test_cold_replay_checks_all_hashes_roles_and_pending_status():
    ledger, _, _ = fictional_selection()
    corpus = ledger.prior_corpus
    report = {
        "precomparison_pass": True,
        "selection_pass": True,
        "decision": "pending_comparison",
        "activity_sha256": "3" * 64,
        "historical_wave_rates": {"6": {"passes": True}},
    }
    payload = release._proposal_payloads(ledger, corpus, report)
    from test_scale_release import checked

    template = json.loads(payload["comparison-template.json"])
    raw = _json(checked(template))
    cold = {
        "schema_version": 1,
        "reviewer_id": "cold",
        "decision": "pass",
        "checks": dict.fromkeys(release.COLD_CHECKS, True),
        "proposal_files": {k: _hash(v) for k, v in payload.items()},
        "assembly_sha256": template["assembly_sha256"],
        "comparison_sha256": _hash(raw),
    }
    for key in (
        "identical",
        "wrong actor",
        "changed payload",
        "stale pin",
        "missing check",
        "holds",
    ):
        submission = deepcopy(cold)
        files = dict(payload)
        current_report = dict(report)
        if key == "wrong actor":
            submission["reviewer_id"] = " PRIMARY "
        if key == "changed payload":
            files["candidates.jsonl"] += b" "
        if key == "missing check":
            submission["checks"].pop(release.COLD_CHECKS[0])
        if key == "holds":
            current_report["precomparison_pass"] = False
        attestation = _json(submission)
        pin = "0" * 64 if key == "stale pin" else _hash(attestation)
        args = (
            corpus,
            current_report,
            payload,
            files,
            raw,
            attestation,
            pin,
            {"primary"},
        )
        if key == "identical":
            assert release._replayed(*args)["decision"] == "pass"
        else:
            with pytest.raises(ValueError):
                release._replayed(*args)


def test_activity_packet_and_auditor_binding(monkeypatch):
    ledger, _, fresh = fictional_selection()
    packet = release._packet(
        ledger,
        pl.DataFrame(fresh),
        pl.DataFrame(map(judgment, fresh), schema=JUDGED_SCHEMA),
        {"label": "1" * 64},
    )
    assert packet["plan_sha256"] == cohort.PLAN_SHA
    assert [r["slot"] for r in packet["rows"]] == list(cohort.REPLACEMENTS)
    monkeypatch.setattr(release, "_actors", lambda _: {"primary", "designer"})
    submission = {
        "packet_sha256": _hash(_json(packet)),
        "auditor_id": "independent",
        "decisions": [
            {
                **{
                    k: r[k]
                    for k in (
                        "example_id",
                        "activity_id",
                        "description_sha256",
                        "review_id",
                    )
                },
                "confirmed": True,
                "boundary_confirmed": r["slot"] == 25,
                "boundary_rationale": "Verified contrast" if r["slot"] == 25 else "",
                "rationale": "Audited work",
            }
            for r in packet["rows"]
        ],
    }
    for change in ["none", "reviewer", "missing", "stale", "role", "cross-slot"]:
        fields = deepcopy(submission)
        if change == "reviewer":
            fields["auditor_id"] = " PRIMARY "
        if change == "missing":
            fields["decisions"].pop()
        if change == "stale":
            fields["packet_sha256"] = "0" * 64
        if change == "role":
            fields["decisions"][1]["review_id"] = fields["decisions"][0]["review_id"]
        if change == "cross-slot":
            fields["decisions"][0].update(
                boundary_confirmed=True, boundary_rationale="wrong"
            )
        if change == "none":
            assert len(release._activity_contents(ledger, fields, packet)[2]) == 3
        else:
            with pytest.raises(ValueError):
                release._activity_contents(ledger, fields, packet)


def test_recorded_recurring_witness_must_survive_even_when_another_resolves_pair():
    ledger, rows, fresh = fictional_selection()
    wrong = [example("222222", 6), example("222222", 7)]
    for i, r in enumerate(wrong):
        r.update(
            example_id=f"miss-{i}",
            active=False,
            description=f"historical miss {i}",
            normalized_text=f"miss {i}",
        )
    labels = [
        {
            **judgment(r),
            "assigned_code": "111111",
            "outcome": "different_code",
            "sequence": 1,
        }
        for r in wrong
    ]
    ledger.parent_history.judged = pl.concat(
        [ledger.parent_history.judged, pl.DataFrame(labels, schema=JUDGED_SCHEMA)]
    )
    witness_ids = [
        judgment(r)["review_id"]
        for r in rows
        if r["code"] == "222222" and r["slot"] in (23, 24)
    ]
    ledger.parent_history.qualifications[-1]["recurring_pairs"] = [
        {
            "codes": ["111111", "222222"],
            "resolution_review_ids": {"222222": witness_ids},
        }
    ]
    ledger.parent_history.activities = pl.DataFrame(
        [{"code": "222222", "boundary_review_ids": witness_ids}]
    )
    ledger.parent_history.judged = ledger.parent_history.judged.with_columns(
        pl.when(pl.col("review_id").is_in(witness_ids))
        .then(pl.lit(3))
        .otherwise(pl.col("generated_sequence"))
        .alias("generated_sequence"),
        pl.when(pl.col("review_id").is_in(witness_ids))
        .then(pl.lit(2))
        .otherwise(pl.col("dispatch_review_sequence"))
        .alias("dispatch_review_sequence"),
    )
    reviewed = release._joined(
        pl.DataFrame(rows + wrong), ledger.parent_history.judged
    )[1]
    child = pl.DataFrame(map(judgment, fresh), schema=JUDGED_SCHEMA)
    pairs, passes = release._current_pairs(
        ledger, reviewed, ledger.prior_corpus, child, {}
    )
    assert passes and pairs[0]["status"] == "resolved"
    reviewed["222222-23-old"]["active"] = False
    pairs, passes = release._current_pairs(
        ledger, reviewed, ledger.prior_corpus, child, {}
    )
    assert not passes and pairs[0]["status"] == "resolved"


@pytest.fixture
def screened_cohort(monkeypatch, fictional_cohort):
    from labor_market_embeddings.synthetic_naics import scale_cli

    root, run, evidence_dir, signed, evidence = fictional_cohort
    base_verified = cohort._verified_parent
    source, prior, _ = fictional_selection()
    evidence["witnesses"] = source.witnesses
    signed.write_bytes(_json(evidence))
    monkeypatch.setattr(cohort, "PREFLIGHT_SHA", _hash(signed.read_bytes()))
    for r in prior:
        r.update(
            slot_id="slot" + r["example_id"],
            wave=6,
            sector_code=r["code"][:2],
            tranche="repair",
        )
    old = pl.DataFrame(prior)

    @contextmanager
    def verified(parent_root, review):
        with base_verified(parent_root, review) as (base, *_):
            parent = SimpleNamespace(**vars(base))
            parent.references = pl.concat(
                [
                    parent.references,
                    pl.DataFrame(
                        [
                            {
                                "code": c,
                                "text": "definition " + c,
                                "kind": "definition",
                                "locator": "fixture:" + c,
                            }
                            for c in [cohort.HOGS, "222222"]
                        ]
                    ).select(parent.references.columns),
                ]
            )
            parent.config = json.loads(scale_cli.SCALE_CONFIG.read_bytes())
            parent.manifest = pl.DataFrame(
                [
                    {
                        "code": c,
                        "wave": 6 if c in source.manifest["code"] else 7,
                        "sector_code": c[:2],
                    }
                    for c in sorted(set(parent.references["code"]))
                ]
            )
            parent.opening = source.parent.opening
            parent.read_screen = lambda *args, **kw: (old, cohort.SCREEN_SHA)
            yield parent, source.parent_history, old, source.prior_corpus

    monkeypatch.setattr(cohort, "_verified_parent", verified)
    cohort.prepare_cohort(root, run, evidence_dir)
    with cohort.verified_cohort(run) as ledger:
        batch = f"{cohort.COHORT}.{cohort.HOMES}"
        requests = ledger.read_batch(batch)[0]
        outcomes = [
            {
                "example_id": r["example_id"],
                "description": f"Fictional staff lead overnight camp {r['slot']}",
                "response_status": "generated",
            }
            for r in requests.to_dicts()
        ]
        ledger.ingest(
            batch,
            pl.DataFrame(outcomes).write_ndjson().encode(),
            "fixture",
            {"worker_id": "generator"},
        )
        args = ledger, 6, 1, "initial"
        ledger.screen(6, 1, "initial")
        export_review(*args)
        answers = []
        for phase in ("primary", "secondary"):
            packet_path = run / f"review-{phase}" / cohort.COHORT / "packet.jsonl"
            for r in map(json.loads, packet_path.read_text().splitlines()):
                answers.append(
                    {
                        "review_id": r["review_id"],
                        "description_sha256": _hash(r["description"].encode()),
                        "review_pass": phase,
                        "reviewer_id": phase,
                        "assigned_code": cohort.HOMES,
                        "rationale": "fixture",
                        "reference_locator": cohort.scale_wave5._definition(1841),
                    }
                )
    return run, answers, evidence


@pytest.mark.parametrize("source_role", ["designer_id", "reviewer_id"])
@pytest.mark.parametrize("role", ["primary", "secondary", "adjudication"])
@pytest.mark.parametrize("cached", [False, True], ids=["submission", "imported"])
def test_source_actors_excluded_from_review(
    tmp_path, monkeypatch, screened_cohort, source_role, role, cached
):
    run, answers, evidence = screened_cohort
    actor = " " + evidence[source_role].upper() + " "

    def write(name, rows):
        path = tmp_path / name
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    with cohort.verified_cohort(run) as ledger:
        args = ledger, 6, 1, "initial"
        if role == "adjudication":
            secondary = next(r for r in answers if r["review_pass"] == "secondary")
            secondary.update(
                assigned_code=cohort.HOGS, reference_locator="fixture:" + cohort.HOGS
            )
            qualify(*args, judgments=write("answers", answers))
            diff = json.loads(
                (
                    run / "review-disagreements" / cohort.COHORT / "packet.jsonl"
                ).read_bytes()
            )
            path = write(
                "resolutions",
                [
                    {
                        "review_id": diff["review_id"],
                        "assigned_code": cohort.HOMES,
                        "resolver_id": actor,
                        "rationale": "Fixture adjudication",
                    }
                ],
            )
            stage = "review-labels"

            def submit():
                qualify(*args, resolutions=path)
        elif role == "primary":
            rows = [
                {**r, "reviewer_id": actor} for r in answers if r["review_pass"] == role
            ]
            path = write("primary", rows)
            stage = "locked-primary"

            def submit():
                lock_pass(*args, role, path)
        else:
            for row in answers:
                if row["review_pass"] == role:
                    row["reviewer_id"] = actor
            path = write("answers", answers)
            # The combined import must reject the second team before either lock is published.
            stage = "locked-primary"

            def submit():
                qualify(*args, judgments=path)

        if not cached:
            with pytest.raises(ValueError, match="independent of.*design"):
                submit()
            assert not (run / stage / cohort.COHORT).exists()
            return

        # Import byte-consistent evidence produced by the earlier permissive verifier.
        with monkeypatch.context() as legacy:
            legacy.setattr(
                cohort.Wave6Cohort,
                "validate_review_role",
                lambda *args: None,
                raising=False,
            )
            submit()
        assert (run / stage / cohort.COHORT / "receipt.json").is_file()

    with pytest.raises(ValueError, match="independent of.*design"):
        cohort.open_cohort(run)


def test_fictional_cohort_review_to_repeatable_proposal(tmp_path, screened_cohort):
    run, answers, _ = screened_cohort
    with cohort.verified_cohort(run) as ledger:
        args = ledger, 6, 1, "initial"
        answers_path = tmp_path / "answers.jsonl"
        answers_path.write_text("".join(json.dumps(r) + "\n" for r in answers))
        qualify(*args, judgments=answers_path)
        empty = tmp_path / "empty.jsonl"
        empty.write_bytes(b"")
        qualify(*args, resolutions=empty)
        packet = release.activity_packet(ledger)
        submission = {
            "packet_sha256": _hash(_json(packet)),
            "auditor_id": "independent-activity",
            "decisions": [
                {
                    **{
                        k: r[k]
                        for k in (
                            "example_id",
                            "activity_id",
                            "review_id",
                            "description_sha256",
                        )
                    },
                    "confirmed": True,
                    "rationale": "fixture",
                    "boundary_confirmed": r["slot"] == 25,
                    "boundary_rationale": "fixture" if r["slot"] == 25 else "",
                }
                for r in packet["rows"]
            ],
        }
        release.publish_activity(ledger, submission)
        proposal = release.build_proposal(ledger)
        assert json.loads(proposal["report.json"])["decision"] == "pending_comparison"
    with cohort.verified_cohort(run) as cold:
        assert proposal == release.build_proposal(cold)


@pytest.mark.parametrize("status", ["ambiguous", "ineligible", "generation_error"])
def test_every_fresh_attempt_receives_activity_review_without_overriding_label_or_screen(
    monkeypatch, status
):
    ledger, prior, fresh = fictional_selection()
    target = fresh[1]
    for row in fresh:
        row["rejection_reasons"] = []
    labels = [judgment(row) for row in fresh]
    if status == "ambiguous":
        labels[1].update(
            assigned_code=None, outcome="broader_ambiguous", independent_exact=False
        )
    else:
        labels.pop(1)
        target.update(
            active=False,
            mechanically_eligible=False,
            rejection_reasons=["census_exact_copy"],
        )
        if status == "generation_error":
            target.update(
                response_status="generation_error",
                description=None,
                rejection_reasons=["generation_error", "empty_text"],
            )

    judged = pl.DataFrame(labels, schema=JUDGED_SCHEMA)
    packet = release._packet(ledger, pl.DataFrame(fresh), judged, {"label": "1" * 64})
    assert [r["slot"] for r in packet["rows"]] == [16, 22, 25]
    item = packet["rows"][1]
    assert item["description_sha256"] == (
        _hash(target["description"].encode()) if target["description"] else None
    )
    assert item["review_id"] == (
        judgment(target)["review_id"] if status == "ambiguous" else None
    )
    assert item["judgment_sha256"] == ("1" * 64 if status == "ambiguous" else None)
    assert item["outcome"] == ("broader_ambiguous" if status == "ambiguous" else None)
    assert item["rejection_reasons"] == target["rejection_reasons"]
    monkeypatch.setattr(release, "_actors", lambda _: {"primary"})
    submission = {
        "packet_sha256": _hash(_json(packet)),
        "auditor_id": "separate-activity",
        "decisions": [
            {
                **{
                    k: r[k]
                    for k in (
                        "example_id",
                        "activity_id",
                        "description_sha256",
                        "review_id",
                    )
                },
                "confirmed": r["response_status"] == "generated",
                "boundary_confirmed": r["slot"] == 25,
                "rationale": "Reviewed the work or confirmed the explicit failure",
                "boundary_rationale": "Reviewed the distinction"
                if r["slot"] == 25
                else "",
            }
            for r in packet["rows"]
        ],
    }
    with pytest.raises(ValueError):
        release._activity_contents(
            ledger,
            {**submission, "decisions": [submission["decisions"][i] for i in (0, 2)]},
            packet,
        )
    if status == "generation_error":
        invalid = deepcopy(submission)
        invalid["decisions"][1]["confirmed"] = True
        with pytest.raises(ValueError):
            release._activity_contents(ledger, invalid, packet)
    _, _, decisions = release._activity_contents(ledger, submission, packet)
    corpus, report, _ = release._selection(
        ledger,
        pl.DataFrame(prior + fresh, infer_schema_length=None),
        pl.DataFrame(fresh),
        judged,
        decisions,
        "5" * 64,
    )
    assert report["decision"] == "hold"
    assert report["counts"]["admitted"] == 2
    assert target["example_id"] not in corpus["example_id"]
    handoff = release._proposal_payloads(ledger, corpus, report)
    exported = {
        json.loads(line)["example_id"]
        for line in handoff["candidates.jsonl"].splitlines()
    }
    assert exported == set(corpus["example_id"])
