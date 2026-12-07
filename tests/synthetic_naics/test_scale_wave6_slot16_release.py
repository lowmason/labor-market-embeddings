"""Plan 12 history, independent review, activity findings and selection regressions."""

from types import SimpleNamespace

import polars as pl
import pytest
from test_scale_wave6_requalification_release import fictional_selection, judgment

from labor_market_embeddings.synthetic_naics import scale_wave6_requalification as prior
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_requalification_release as shared,
)
from labor_market_embeddings.synthetic_naics import scale_wave6_slot16 as cohort
from labor_market_embeddings.synthetic_naics import (
    scale_wave6_slot16_release as release,
)
from labor_market_embeddings.synthetic_naics.scale_review import (
    JUDGED_SCHEMA,
    build_review_key,
)

pytest_plugins = ("test_scale_wave6_slot16",)


@pytest.mark.parametrize("duplicate", ["ambiguous", "adopted"])
def test_fresh_duplicate_cannot_supersede_plan11(duplicate):
    def row(eid, slot, text, origin):
        return {
            "example_id": eid,
            "code": prior.HOMES,
            "slot": slot,
            "wave": 6,
            "round": 1,
            "response_status": "generated",
            "description": text,
            "origin": origin,
        }

    original = pl.DataFrame([row("original", 1, "original selected fixture", "parent")])
    old = [
        row("ambiguous", 16, "Prior ambiguous fixture", "diagnostic"),
        row(cohort.ADOPTIONS[22], 22, "Adopted fixture", "diagnostic"),
        row(cohort.ADOPTIONS[25], 25, "Close fixture", "diagnostic"),
    ]
    ledger = SimpleNamespace(
        plan11_screen=pl.DataFrame(old),
        fresh_origin="new",
        plan11=SimpleNamespace(
            fresh_origin="diagnostic",
            diagnostic_decisions={r["example_id"]: {} for r in old},
            diagnostic_corpus=pl.DataFrame(
                {"example_id": ["original", *cohort.ADOPTIONS.values()]}
            ),
        ),
    )
    text = old[0 if duplicate == "ambiguous" else 1]["description"].upper() + "!"
    fresh = pl.DataFrame([row("00000", 16, text, "new")])
    refs = pl.DataFrame(
        [
            {
                "code": prior.HOMES,
                "locator": "unit",
                "kind": "index",
                "text": "unrelated reference",
            }
        ]
    )
    result = cohort.Slot16Cohort._screen_histories(
        ledger, original, fresh, refs, confirmed_ids={"original"}
    )
    assert result.filter(pl.col("example_id") == "00000")[
        "rejection_reasons"
    ].item().to_list() == ["same_code_duplicate"]
    assert set(result.filter(pl.col("active"))["example_id"]) == {
        "original",
        *cohort.ADOPTIONS.values(),
    }


def test_sole_compact_candidate_has_two_opaque_review_ids():
    row = {
        "code": prior.HOMES,
        "format": "compact_description",
        "example_id": "fixture",
        "active": True,
        "mechanically_eligible": True,
    }
    [key] = build_review_key(pl.DataFrame([row]), set(), seed=1).to_dicts()
    assert key["needs_second_review"] and key["second_review_id"] != key["review_id"]
    assert row["example_id"] not in (key["second_review_id"], key["review_id"])


@pytest.mark.parametrize("field", release.ACTIVITY_FIELDS)
def test_activity_confirmation_needs_each_affirmative_finding(field):
    answer = {
        **dict.fromkeys(release.ACTIVITY_FIELDS, True),
        field: False,
        "confirmed": True,
    }
    with pytest.raises(ValueError, match="requires every"):
        release._activity_contents(None, {"decisions": [answer]}, {})


@pytest.mark.parametrize("failure", ["ambiguous", "activity", "collision", "none"])
def test_plan12_selection_replays_ambiguous_history_and_two_adoptions(
    monkeypatch, tmp_path, failure
):
    ledger, rows, diagnostic = fictional_selection()
    ledger.root = tmp_path / cohort.RUN_NAME / "cohort"
    ledger.root.mkdir(parents=True)
    (tmp_path / prior.RUN_NAME).mkdir()
    (tmp_path / prior.PARENT_NAME).mkdir()
    monkeypatch.setattr(
        release,
        "EXPECTED_INVENTORY",
        {"selected_rows": 75, "opened_codes": 3, "quota_gaps": 0, "recurring_pairs": 0},
    )
    labels = [judgment(r) for r in diagnostic]
    labels[0].update(
        assigned_code=None, outcome="broader_ambiguous", independent_exact=False
    )
    decisions = {
        r["example_id"]: {
            "review_id": j["review_id"],
            "confirmed": True,
            "boundary_confirmed": r["slot"] == 25,
        }
        for r, j in zip(diagnostic, labels, strict=True)
    }
    base, _, history = shared._selection(
        ledger,
        pl.DataFrame(rows + diagnostic),
        pl.DataFrame(diagnostic),
        pl.DataFrame(labels, schema=JUDGED_SCHEMA),
        decisions,
        "5" * 64,
    )
    ledger.plan11 = SimpleNamespace(
        diagnostic_corpus=base,
        diagnostic_decisions=decisions,
        diagnostic_history=history,
    )
    for source in (ledger, ledger.plan11, ledger.parent):
        source._names = lambda _: [cohort.COHORT]
    monkeypatch.setattr(
        cohort, "ADOPTIONS", {r["slot"]: r["example_id"] for r in diagnostic[1:]}
    )
    fresh = dict(
        diagnostic[0],
        example_id="new",
        description="fresh independent fixture",
        normalized_text="fresh independent fixture",
    )
    label = judgment(fresh)
    if failure == "ambiguous":
        label.update(
            assigned_code=None, outcome="broader_ambiguous", independent_exact=False
        )
    if failure == "collision":
        rows[-1]["active"] = False
    decision = {
        "new": {
            "confirmed": failure != "activity",
            "boundary_confirmed": False,
            "review_id": label["review_id"],
        }
    }
    args = (
        ledger,
        pl.DataFrame(rows + diagnostic + [fresh]),
        pl.DataFrame([fresh]),
        pl.DataFrame([label], schema=JUDGED_SCHEMA),
        decision,
        "6" * 64,
    )
    corpus, report, combined = release._selection(*args)
    assert report["wave7_request_exports"] == 0
    sibling = ledger.root.parent / "dispatch/requests/w007-r1-initial"
    sibling.mkdir(parents=True)
    current, reopened, _ = release._selection(*args)
    if failure == "none":
        assert release._proposal_payloads(
            ledger, current, reopened
        ) == release._proposal_payloads(ledger, corpus, report)
    else:
        assert reopened["decision"] == "hold"
        assert reopened["wave7_request_exports"] == 1
        assert reopened["replacements_verified"] is False
        (ledger.root.parent / "unknown").symlink_to(
            tmp_path / prior.PARENT_NAME, target_is_directory=True
        )
        with pytest.raises(ValueError, match="Linked directory"):
            release._selection(*args)
    assert report["decision"] == ("pending_comparison" if failure == "none" else "hold")
    assert report["exact_pass"] == (failure != "ambiguous")
    assert report["activity_pass"] == (failure not in {"activity", "ambiguous"})
    assert report["selection_pass"] == (failure != "collision")
    assert all(eid in corpus["example_id"] for eid in cohort.ADOPTIONS.values())
    assert (
        combined.judged.filter(pl.col("example_id") == diagnostic[0]["example_id"])[
            "outcome"
        ].item()
        == "broader_ambiguous"
    )


@pytest.fixture
def review_run(monkeypatch, dry):
    import json
    from contextlib import contextmanager

    from labor_market_embeddings.synthetic_naics import scale_cli
    from labor_market_embeddings.synthetic_naics.scale_review import export_review

    root, run, evidence, _, _ = dry
    source = cohort._verified_sources
    ledger, orig, diag = fictional_selection()
    monkeypatch.setattr(
        cohort, "ADOPTIONS", {r["slot"]: r["example_id"] for r in diag[1:]}
    )
    for r in orig + diag:
        r.update(
            slot_id="slot" + r["example_id"],
            wave=6,
            sector_code=r["code"][:2],
            tranche="repair",
        )

    @contextmanager
    def verified(path, review):
        with source(path, review) as (old, _):
            parent = old.parent
            parent.manifest = (
                parent.references.select("code")
                .unique()
                .with_columns(
                    pl.col("code").str.slice(0, 2).alias("sector_code"),
                    pl.lit(6).alias("wave"),
                )
            )

            parent.config = json.loads(scale_cli.SCALE_CONFIG.read_bytes())
            parent.read_screen = lambda *a, **kw: (pl.DataFrame(orig), prior.SCREEN_SHA)
            old.parent_history = ledger.parent_history
            old.prior_corpus = ledger.prior_corpus
            old.qualification_source_actors = {"historic-generator"}
            old.fresh_origin = "new"
            old.diagnostic_decisions = {r["example_id"]: {} for r in diag}
            old.diagnostic_corpus = pl.DataFrame(orig + diag)
            yield old, pl.DataFrame(orig + diag)

    monkeypatch.setattr(cohort, "_verified_sources", verified)
    cohort.prepare_cohort(root, run, evidence)
    with cohort.verified_cohort(run) as active:
        batch = f"{cohort.COHORT}.{prior.HOMES}"
        request = active.read_batch(batch)[0].row(0, named=True)
        outcome = {
            "example_id": request["example_id"],
            "description": "Independent fictional staff supply overnight residential care.",
            "response_status": "generated",
        }
        active.ingest(
            batch,
            pl.DataFrame([outcome]).write_ndjson().encode(),
            "fixture",
            {"worker_id": "fresh-generator"},
        )
        active.screen(6, 1, "initial")
        export_review(active, 6, 1, "initial")
    return run


@pytest.mark.parametrize("role", ["primary", "adjudication"])
@pytest.mark.parametrize("cached", [False, True])
def test_historical_generator_excluded_from_new_blind_roles(
    monkeypatch, tmp_path, review_run, role, cached
):
    import json

    from labor_market_embeddings.synthetic_naics.cli import _hash
    from labor_market_embeddings.synthetic_naics.scale_review import lock_pass, qualify

    def write(name, row):
        path = tmp_path / name
        path.write_text(json.dumps(row) + "\n")
        return path

    with cohort.verified_cohort(review_run) as ledger:
        args = ledger, 6, 1, "initial"
        for phase in ("primary", "secondary"):
            packet = json.loads(
                (
                    review_run / f"review-{phase}" / cohort.COHORT / "packet.jsonl"
                ).read_bytes()
            )
            row = {
                "review_id": packet["review_id"],
                "description_sha256": _hash(packet["description"].encode()),
                "review_pass": phase,
                "reviewer_id": "historic-generator" if role == "primary" else phase,
                "assigned_code": prior.HOMES if phase == "primary" else "624110",
                "rationale": "fixture",
                "reference_locator": prior.scale_wave5._definition(
                    1841 if phase == "primary" else 1845
                ),
            }
            path = write(phase, row)
            if role == "primary":

                def submit(path=path):
                    lock_pass(*args, "primary", path)

                break
            lock_pass(*args, phase, path)
        else:
            qualify(*args)
            diff = json.loads(
                (
                    review_run / "review-disagreements" / cohort.COHORT / "packet.jsonl"
                ).read_bytes()
            )
            path = write(
                "resolver",
                {
                    "review_id": diff["review_id"],
                    "assigned_code": prior.HOMES,
                    "resolver_id": "historic-generator",
                    "rationale": "fixture",
                },
            )

            def submit(path=path):
                qualify(*args, resolutions=path)

        if not cached:
            with pytest.raises(ValueError, match="independent"):
                submit()
            return
        with monkeypatch.context() as permissive:
            permissive.setattr(
                cohort.Slot16Cohort, "validate_review_role", lambda *args: None
            )
            submit()
    with (
        pytest.raises(ValueError, match="independent"),
        cohort.verified_cohort(review_run),
    ):
        pass
