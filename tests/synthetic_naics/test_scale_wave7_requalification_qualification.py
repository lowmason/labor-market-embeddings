import pytest

from labor_market_embeddings.synthetic_naics import (
    scale_wave7_requalification_qualification as q,
)


@pytest.mark.parametrize("basis", ["assortment", "channel"])
def test_primary_work_required(basis):
    assert not q.audit_passes(
        {"code": "449210"},
        {
            "primary_work_confirmed": True,
            "substantive_contrast": True,
            "contrast_basis": basis,
        },
    )


def test_unconfirmed_primary_work():
    assert not q.audit_passes(
        {"code": "562219"},
        {
            "primary_work_confirmed": False,
            "substantive_contrast": True,
            "contrast_basis": "primary_work",
            "boundary_confirmed": True,
        },
    )


@pytest.mark.parametrize(
    "case",
    ["tampered", "screen", "proposal", "resolution_metadata", "blank_assignment"],
)
def test_scoped_packet_and_review_replay(tmp_path, case, monkeypatch):
    from types import SimpleNamespace

    import polars as pl

    qualification = q.Qualification.__new__(q.Qualification)
    qualification.run = tmp_path
    qualification.nodes = {
        "requests": q._publish_node(tmp_path, "requests", {"requests.jsonl": b""}, {})
    }
    qualification.request_digest = "a" * 64
    request = {
        "code": "449210",
        "slot": 9,
        "format": "compact_description",
        "source_locators": ["ref"],
        "witness_ids": ["incumbent"],
        "incumbent_example_id": None,
        "alternative_code": None,
        "distinguishing_fact": "Repairing the device.",
        "disposition": "second_activity",
    }
    qualification.requests = [request]
    qualification.design = {"generator_id": "gen", "records": [request]}
    qualification.contributors = {"gen"}
    qualification.refs = pl.DataFrame(
        [
            {
                "code": "449210",
                "kind": "definition",
                "locator": "ref",
                "text": "Example definition",
            }
        ]
    )
    qualification.config = {
        "reference_codes": {"449210"},
        "reference_locators": {"ref"},
    }
    qualification.prior = {}
    qualification.corpus = pl.DataFrame(
        [
            {
                "example_id": "incumbent",
                "code": "449210",
                "description": "Selling fictional devices.",
                "format": "short_phrase",
                "slot": 1,
                "source_locators": ["ref"],
                "alternative_code": None,
                "distinguishing_fact": None,
                "activity_id": "retail",
                "prompt_revision": "p",
                "model_version": "m",
                "generation_config": "{}",
                "batch_sha256": "b" * 64,
                "activity_sha256": "c" * 64,
                "judgment_sha256": "d" * 64,
                "provenance": "synthetic",
            }
        ],
        schema=q.CORPUS_SCHEMA,
    )
    qualification.history = []
    rates = {"attempted": 2500, "eligible": 2495, "overall": {"exact": 2447}}
    qualification.stop = {
        "activity_coverage": {
            "449210": {"confirmed_activity_ids": ["retail"], "scope_exception": None}
        },
        "recurring_pairs": [],
        "first_round": rates,
        "wave_rates": {"7": {"passes": True}},
    }
    qualification.source = SimpleNamespace(
        protected={"incumbent"}, audited={"449210": {"incumbent"}}
    )
    qualification.ledger = SimpleNamespace(
        config={"review_seed": 19},
        manifest=pl.DataFrame({"code": ["449210"], "wave": [7]}),
    )
    responses = [
        {
            "code": "449210",
            "slot": 9,
            "generator_id": "gen",
            "description": "Works on a fictional product.",
            "error": None,
        }
    ]
    paths = qualification.prepare_reviews(responses, model_version="fixture")
    import json

    rows = []
    for phase, path in paths.items():
        row = json.loads((path / "packet.jsonl").read_text())
        assert set(row) == {"description", "review_id"}
        rows.append(
            [
                {
                    k: v
                    for k, v in {
                        "review_id": row["review_id"],
                        "description_sha256": q._hash(row["description"].encode()),
                        "assigned_code": "449210",
                        "rationale": "fixture assessment",
                        "reference_locator": "ref",
                        "reviewer_id": phase,
                        "review_pass": phase,
                    }.items()
                }
            ]
        )
    with pytest.raises(ValueError, match="independent"):
        qualification.lock_reviews(rows[0], [{**rows[1][0], "reviewer_id": "primary"}])
    resolutions = []
    if case in {"resolution_metadata", "blank_assignment"}:
        rows[1][0]["assigned_code"] = None
        resolutions = [
            {
                "review_id": rows[0][0]["review_id"],
                "assigned_code": "449210",
                "resolver_id": "independent resolver",
                "rationale": "Fixture evidence",
            }
        ]
        if case == "blank_assignment":
            resolutions[0]["assigned_code"] = ""
            with pytest.raises(ValueError, match="assigned code"):
                qualification.lock_reviews(*rows, resolutions)
            return
        resolutions[0].update(
            model_version="fixture", review_config={"setting": "fixture"}
        )
    qualification.lock_reviews(*rows, resolutions)
    qualification.lock_reviews(*rows, resolutions)
    assert list(qualification.assignments.values()) == ["449210"]
    audit = {
        "code": "449210",
        "slot": 9,
        "auditor_id": "independent auditor",
        "description_sha256": rows[0][0]["description_sha256"],
        "primary_work_confirmed": True,
        "substantive_contrast": True,
        "boundary_confirmed": False,
        "rationale": "Fixture contrasts evaluated work.",
        "contrast_basis": "primary_work",
        "reference_locator": "ref",
    }
    corpus, summary, report = qualification.finish([audit])
    assert summary["decision"] == "pass"
    assert summary["first_round"] == rates
    assert summary["ordinary_repair_rounds_spent"] == 2
    assert summary["followup_attempts"] == 0
    assert report["admitted"] == corpus.height == 2

    def reject_staging(*args, **kwargs):
        pytest.fail("Replay attempted to stage evidence on disk")

    monkeypatch.setattr(q, "TemporaryDirectory", reject_staging)
    assert qualification.replay()[1] == summary
    if case in {"screen", "proposal"}:
        directory = tmp_path / case
        directory.rename(tmp_path / ("archived-" + case))
        with pytest.raises((FileNotFoundError, ValueError)):
            qualification.replay()
        assert not directory.exists()
        return
    (paths["secondary"] / "packet.jsonl").write_bytes(b"changed")
    with pytest.raises(ValueError):
        qualification.replay()


def test_scope_exception_requires_surviving_citation():
    row = {
        "code": "111111",
        "witness_ids": ["a"],
        "source_locators": [],
        "disposition": "scope_exception",
    }
    assert not q.surviving_design_evidence(row, {"a"})


def test_stale_close_witness():
    row = {
        "review_id": "r",
        "code": "562219",
        "assigned_code": "562219",
        "outcome": "exact",
        "format": "close_code",
        "alternative_code": "325315",
        "distinguishing_fact": "boundary",
        "active": True,
        "mechanically_eligible": True,
        "independent_exact": True,
        "needs_second_review": True,
        "round": 1,
        "generated_sequence": 27,
        "dispatch_review_sequence": 27,
        "normalized_text": "new",
    }
    misses = [
        {
            **row,
            "review_id": str(i),
            "assigned_code": "325315",
            "normalized_text": str(i),
            "outcome": "different_code",
            "sequence": i,
        }
        for i in [25, 27]
    ]
    pairs = q.global_pairs([*misses, row], {"r"})
    assert pairs[0]["status"] == "open"


def test_historical_attempt_identity_cannot_change():
    row = {
        "example_id": "a",
        "code": "449210",
        "slot": 9,
        "format": "compact",
        "description": "First.",
        "active": True,
    }
    merged = q.merge_history({}, [row])
    q.merge_history(merged, [{**row, "active": False}])
    assert merged["a",]["active"] is False
    with pytest.raises(ValueError, match="identity"):
        q.merge_history(merged, [{**row, "description": "Different."}])


def test_explicit_failure_spends_only_request():
    request = {"code": "449210", "slot": 9}
    response = {
        **request,
        "generator_id": "g",
        "description": None,
        "error": "fixture error",
    }
    assert q._response_rows([request], [response], "g") == [response]
    with pytest.raises(ValueError):
        q._response_rows([request], [response, response], "g")


def test_reopen_uses_supplied_design(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave7_requalification_release as release,
    )

    selected = tmp_path / "external" / "approved.json"
    args = SimpleNamespace(
        root=tmp_path / "parent", run=tmp_path / "run", design_path=selected
    )
    monkeypatch.setattr(q, "Qualification", lambda root, run, path: path)
    assert release._fresh_qualification(args) == selected
