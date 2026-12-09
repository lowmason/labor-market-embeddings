"""Stage 5 authored fixture operation checks."""

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from labor_market_embeddings.retrieval import shortlist_run as runner
from labor_market_embeddings.retrieval.admission import metadata_digest
from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import RankBatch
from labor_market_embeddings.retrieval.shortlist_admission import CONSUMER
from labor_market_embeddings.retrieval.shortlist_run import run_shortlist_preflight


@pytest.fixture
def public_inputs():
    leaves = [f"3111{i:02}" for i in range(20)]
    parents = sorted({code[:5] for code in leaves})
    nodes = (
        [(code, code[:5], 6) for code in leaves]
        + [(code, "3111", 5) for code in parents]
        + [("3111", None, 4)]
    )
    manifest = CandidateManifest(
        pl.DataFrame(nodes, schema=["code", "parent_code", "level"], orient="row"),
        pl.DataFrame(
            [(code, "title", "Test", None) for code in leaves],
            schema=["code", "field", "text", "role"],
            orient="row",
        ),
        pl.DataFrame(),
        "",
    )
    manifest = replace(manifest, digest=manifest.content_digest())
    config = json.loads(
        (Path(__file__).resolve().parents[2] / "config/naics_shortlist_2022.json").read_text()
    )
    config["candidate_digest"] = manifest.digest
    ranks = pl.DataFrame(
        [
            (case, "bm25", code, rank, 1.0 / rank)
            for case in ("fixture-1", "fixture-2")
            for rank, code in enumerate(leaves, 1)
        ],
        schema=["case_id", "arm", "code", "rank", "score"],
        orient="row",
    )
    status = pl.DataFrame(
        {"case_id": ["fixture-1", "fixture-2", "fixture-3"], "status": ["ranked", "ranked", "unscorable"]}
    )
    batch = RankBatch(ranks, status, {"query_truncation_count": 0})
    references = SimpleNamespace(
        manifest=manifest,
        digest="e" * 64,
        receipt={"candidate_digest": manifest.digest, "batch_size": 64},
        rank=lambda queries, **kwargs: batch,
    )
    return references, config


def test_preflight_replays_without_runtime_in_semantic_digest(tmp_path, public_inputs):
    references, config = public_inputs
    receipts = []
    for name in ("first", "replay"):
        path = run_shortlist_preflight(
            references, config, scorer=lambda pairs: [0.0] * len(pairs), out=tmp_path / name
        )
        receipts.append(json.loads(path.read_text()))
    assert receipts[0]["semantic_digest"] == receipts[1]["semantic_digest"]
    for arm in receipts[0]["arms"].values():
        assert len(arm["rankings"]) == 40
        assert len(arm["query_status"]) == 3
        assert "full_pipeline_seconds" in arm["runtime"]


def test_refuses_non_stage5_assignment_before_open():
    import pytest

    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    with pytest.raises(ValueError, match="assignment"):
        authorize_shortlist_read(
            {"consumer": "stage4", "status": "admitted"}, {}, purpose="fit", scorer_digest="a" * 64
        )


def _bind(admission, freeze):
    admission["operation_digest"] = metadata_digest(
        {k: v for k, v in freeze.items() if k != "admission_digest"}
    )
    freeze["admission_digest"] = metadata_digest(admission)


@pytest.fixture
def filed_records(tmp_path, public_inputs):
    references, config = public_inputs
    dirs = {f"{name}_root": str(tmp_path / name) for name in ["source", "audit", "output"]}
    for path in dirs.values():
        Path(path).mkdir()
    source = Path(dirs["source_root"])
    keys = ["fixture-1", "fixture-2", "fixture-3"]
    frame = pl.DataFrame(
        {
            "case_id": keys,
            "partition": ["validation"] * 3,
            "description": ["Shelters", "Repair", ""],
            "phrase_id": keys,
            "record_weight": [1.0] * 3,
            "exact_copy": [False] * 3,
            "conflict": [False] * 3,
        }
    )
    codes = frame.select("case_id", "partition").with_columns(
        pl.lit("311100").alias("code"),
        pl.lit(2022).alias("edition"),
        pl.lit(2024).alias("source_year"),
        pl.lit(True).alias("headline_eligible"),
        pl.lit(False).alias("company_fallback"),
    )
    members, projections = {}, {}
    for name, table in [("ita_text_pairs.parquet", frame), ("ita_text_pair_codes.parquet", codes)]:
        table.write_parquet(source / name)
        members[name] = hashlib.sha256((source / name).read_bytes()).hexdigest()
        projections[name] = table.columns
    inventory = json.dumps(members).encode()
    (source / "members.json").write_bytes(inventory)
    policy = {
        "scorecard.json": {
            "metrics": ["hit_at_5"],
            "groups": ["all"],
            "weightings": ["pair"],
            "minimum_cell_size": 1,
            "suppression": "withhold_entire_artifact",
        }
    }
    eligible = metadata_digest({"case_ids": keys})
    admission = dict(
        kind="fixture",
        status="admitted",
        consumer=CONSUMER,
        purpose="filed",
        revision="r5",
        release="authored",
        receipt="fixture",
        verified_by="fixture",
        verified_at="2026-12-08T12:00:00Z",
        track="filed",
        role="R-FILED-DEV",
        scopes=["R-FILED-DEV"],
        partition="validation",
        authorized_use="historical_diagnostic",
        allowed_outputs=list(policy),
        public_outputs=[],
        output_policy=policy,
        eligible_keys_digest=eligible,
        manifest="members.json",
        manifest_digest=hashlib.sha256(inventory).hexdigest(),
        members=members,
        projection=projections,
        grouping="authored",
        schema_version="owner-text-v1",
        **dirs,
    )
    names = ["original", "cross_encoder", "listwise"]
    arms, models, authorities = {}, {}, {}
    for name in names:
        pin = runner._arm_identity(config, "bm25", references.digest, name)
        models[name] = {"model": config["model"], "scorer_digest": pin}
        authorities[name] = {
            "consumer": CONSUMER,
            "scorer_digest": pin,
            "revision": "r5",
            "status": "admitted",
            "purposes": ["filed", "development", "final"],
            "kind": "fixture",
        }
        arms[name] = {
            "scorer_digest": pin,
            "config_digest": metadata_digest(config),
            "kind": "fixture",
            "model_receipt_digest": metadata_digest(models[name]),
            "authority_scope_digest": metadata_digest(authorities[name]),
            "model_verified_at": admission["verified_at"],
            "authority_verified_at": admission["verified_at"],
        }
    freeze = dict(
        purpose="filed",
        revision="r5",
        reference_digest=references.digest,
        candidate_digest=references.manifest.digest,
        public_outputs=[],
        projection=projections,
        eligible_keys=keys,
        eligible_keys_digest=eligible,
        uses=[],
        device="cpu",
        reference_arm="bm25",
        arms=arms,
        model_receipts=models,
        scorer_authorities=authorities,
        config_digest=metadata_digest(config),
        kind="fixture",
        output_policy=policy,
    )
    freeze.update(
        dict.fromkeys(
            ("scoring", "tie_rule", "strata", "thresholds", "uncertainty", "output_terms", "decision"),
            "assigned",
        )
    )
    freeze.update(release=admission["release"], partition=admission["partition"])
    _bind(admission, freeze)
    return admission, freeze


def _run(public_inputs, records, run_id="fixture-run"):
    references, config = public_inputs
    admission, freeze = records
    return runner.run_shortlist_operation(
        references,
        config,
        purpose=freeze["purpose"],
        admission=admission,
        freeze=freeze,
        source=Path(admission["source_root"]),
        out=Path(admission["output_root"]),
        run_id=run_id,
        operator="fixture",
    )


def test_authorized_run_publishes_only_frozen_outputs(monkeypatch, filed_records, public_inputs):
    torch = pytest.importorskip("torch")

    from labor_market_embeddings.retrieval.rerank import _LocalPairScorer

    class AuthoredScorer(_LocalPairScorer):
        def score_with_truncation(self, pairs):
            return [0.0] * len(pairs), 0

    monkeypatch.setattr(
        runner, "load_pair_scorer", lambda *a, **kw: AuthoredScorer(None, None, torch.device("cpu"), torch)
    )
    path = _run(public_inputs, filed_records)
    assert [p.name for p in path.parent.iterdir()] == ["scorecard.json"]
    report = json.loads(path.read_text())
    assert report["label"] == "filed_agreement" and report["status"] == "complete"
    assert set(row["metric"] for row in report["rows"]) == {"hit_at_5"}
    assert not {"description", "case_id", "rank", "code", "decision"}.intersection(report["rows"][0])
    assert "fixture-1" not in path.read_text()
    admission, _ = filed_records
    log = Path(admission["audit_root"]) / "fixture-run.jsonl"
    events = [json.loads(line) for line in log.read_text().splitlines()]
    assert [e["status"] for e in events].count("opening") == 1
    intent = next(e for e in events if e["status"] == "promotion_intent")
    assert intent["artifacts"] == {"scorecard.json": hashlib.sha256(path.read_bytes()).hexdigest()}
    assert log.stat().st_mode & 0o077 == 0
    with pytest.raises((ValueError, FileExistsError)):
        _run(public_inputs, filed_records)
    assert len(log.read_text().splitlines()) == len(events)


def _scorer(monkeypatch, *, fail_calibration=False):
    torch = pytest.importorskip("torch")

    from labor_market_embeddings.retrieval.rerank import _LocalPairScorer

    class AuthoredScorer(_LocalPairScorer):
        def score_with_truncation(self, pairs):
            if fail_calibration and pairs[0][0] == "Calibration shelters":
                return [float("nan")] * len(pairs), 0
            return [3.0 - i / 10 for i, _ in enumerate(pairs)], 0

    monkeypatch.setattr(
        runner, "load_pair_scorer", lambda *a, **kw: AuthoredScorer(None, None, torch.device("cpu"), torch)
    )


def _panel_records(records, public_inputs, purpose, study=None, *, probability=1.0):
    from labor_market_embeddings.retrieval.shortlist_study import validate_study_groups

    admission, freeze = records
    groups = pl.DataFrame(
        [
            {
                "case_id": f"{split}-{i}",
                "cluster_id": f"{split}-{i}",
                "split": split,
                "inclusion_probability": probability,
                "design_method": "cluster",
            }
            for split in ("calibration", "estimation", "final")
            for i in range(10)
        ]
    )
    group_digest = metadata_digest(validate_study_groups(groups))
    splits = ["final"] if purpose == "final" else ["calibration", "estimation"]
    rows = groups.filter(pl.col("split").is_in(splits)).with_columns(
        pl.when(
            pl.col("case_id").str.ends_with("-0")
            | pl.col("case_id").str.ends_with("-1")
            | pl.col("case_id").str.ends_with("-2")
        )
        .then(pl.lit(""))
        .when(pl.col("split") == "calibration")
        .then(pl.lit("Calibration shelters"))
        .otherwise(pl.lit("Shelters"))
        .alias("description"),
        pl.lit("leaf").alias("judgment"),
        pl.lit(["311100"]).alias("leaves"),
        pl.lit(None, dtype=pl.String).alias("ancestor"),
        pl.col("case_id").alias("phrase_id"),
        pl.lit("development" if purpose == "development" else "sealed").alias("partition"),
    )
    name = "adjudicated.parquet"
    source = Path(admission["source_root"])
    rows.write_parquet(source / name)
    members = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()}
    inventory = json.dumps(members).encode()
    (source / "members.json").write_bytes(inventory)
    labels = rows.select("case_id", "judgment", "leaves", "ancestor").sort("case_id").to_dicts()
    keys = sorted(rows["case_id"])
    eligible = metadata_digest({"case_ids": keys})
    policy = {
        "scorecard.json": {
            "metrics": ["end_to_end_display_hit"],
            "groups": ["all"],
            "weightings": ["population"],
            "minimum_cell_size": 1,
            "suppression": "withhold_entire_artifact",
        }
    }
    output = "study" if purpose == "development" else "decision"
    policy[output + ".json"] = {
        "minimum_cell_size": 1,
        "suppression": "withhold_entire_artifact",
        "schema": output + "-v1",
    }
    role = "R-ADJ-DEV" if purpose == "development" else "R-ADJ-SEALED"
    admission.update(
        purpose=purpose,
        projection={name: rows.columns},
        members=members,
        group_pins_digest=group_digest,
        eligible_keys_digest=eligible,
        output_policy=policy,
        allowed_outputs=list(policy),
        groups_require_linkage=False,
        partition=rows["partition"][0],
        role=role,
        scopes=["R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS", role],
        track="adjudicated",
        authorized_use="calibration_and_estimation" if purpose == "development" else "final_evaluation",
        manifest_digest=hashlib.sha256(inventory).hexdigest(),
    )
    freeze.update(
        purpose=purpose,
        projection=admission["projection"],
        eligible_keys=keys,
        eligible_keys_digest=eligible,
        allocation=groups.to_dicts(),
        judgments_digest=metadata_digest({"judgments": labels}),
        output_policy=policy,
        selection_cutoff="2026-12-08T13:00:00Z",
        seed=11,
        operating_point=asdict(runner._TARGET),
    )
    precision_evidence = {
        name + "_digest": {"fixture": name}
        for name in (
            "review",
            "calculation",
            "weight_assumptions",
            "cluster_assumptions",
            "authority_scope",
            "output_scope",
            "workload_assessment",
        )
    }
    freeze["precision_evidence"] = precision_evidence
    freeze["precision"] = {k: metadata_digest(v) for k, v in precision_evidence.items()}
    freeze["precision"].update(
        group_pins_digest=group_digest,
        review="approved",
        kind="fixture",
        reviewed_at=admission["verified_at"],
        method="paired_design_simulation",
        design_method="cluster",
        workload_attainable=True,
        target_probability=0.8,
        minimum_gain_pp=3.0,
        true_gain_pp=6.0,
        baseline=dict(favorable=0.16, unfavorable=0.10, effective_clusters=10, clear_probability=0.85),
        reduced_support=dict(favorable=0.26, unfavorable=0.20, effective_clusters=5, clear_probability=0.65),
    )
    references, config = public_inputs

    def rank(queries, *, arms=("bm25", "char_trigram", "frozen_dense", "fusion")):
        cases = queries.filter(pl.col("description") != "")["case_id"]
        status = queries.select(
            "case_id",
            pl.when(pl.col("description") != "")
            .then(pl.lit("ranked"))
            .otherwise(pl.lit("unscorable"))
            .alias("status"),
        )
        ranks = pl.DataFrame(
            [
                (case, arm, code, rank, 1.0 / rank)
                for case in cases
                for arm in arms
                for rank, code in enumerate(references.manifest.leaf_codes, 1)
            ],
            schema=["case_id", "arm", "code", "rank", "score"],
            orient="row",
        )
        return RankBatch(ranks, status, {})

    references.rank = rank
    if purpose == "final":
        freeze["study"] = study
        freeze["arms"] = study["arm_pins"].copy()
        review = {"group_pins_digest": group_digest, "selection_or_tuning_exposure": "none"}
        admission.update(
            prior_study_digest=study["freeze_digest"],
            sole_run_id="sealed-run",
            verified_at="2026-12-09T12:00:00Z",
            exposure={
                "status": "cleared",
                "study_digest": study["freeze_digest"],
                "group_pins_digest": group_digest,
                "review": review,
                "evidence_digest": metadata_digest(review),
            },
        )
    freeze.update(release=admission["release"], partition=admission["partition"])
    _bind(admission, freeze)
    return records


@pytest.mark.parametrize("restricted_output", [None, "study.json", "scorecard.json"])
def test_reference_mismatch_reports_measured_winner_without_using_reranker(
    monkeypatch, filed_records, public_inputs, restricted_output
):
    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    refs, config = public_inputs
    rank = refs.rank

    def favor_another_reference(queries, **kwargs):
        batch = rank(queries, **kwargs)
        penalized = (pl.col("arm") == "bm25") & pl.col("case_id").str.starts_with("estimation")
        first, sixth = refs.manifest.leaf_codes[0], refs.manifest.leaf_codes[5]
        rows = batch.rankings.with_columns(
            pl.when(penalized & (pl.col("rank") == 1))
            .then(pl.lit(sixth))
            .when(penalized & (pl.col("rank") == 6))
            .then(pl.lit(first))
            .otherwise(pl.col("code"))
            .alias("code")
        )
        return RankBatch(rows, batch.query_status, batch.telemetry)

    refs.rank = favor_another_reference
    monkeypatch.setattr(runner, "load_pair_scorer", lambda *a, **kw: pytest.fail("loading mismatched scorer"))
    if restricted_output:
        freeze["output_policy"][restricted_output]["minimum_cell_size"] = 2
    _bind(admission, freeze)
    path = _run(public_inputs, filed_records)
    assert json.loads(path.read_text()) == {"status": "suppressed"}
    study = json.loads((path.parent / "study.json").read_text())
    if restricted_output:
        assert study == {"status": "suppressed"}
        return
    assert study["status"] == "pending"
    assert study["pending_reasons"] == ["reference_mismatch"]
    selection = study["reference_selection"]
    assert selection["comparator"] == "char_trigram"
    assert selection["arms"]["bm25"]["end_to_end_display_hit"] == 0.0
    assert selection["arms"]["char_trigram"]["end_to_end_display_hit"] == 0.7

    # A new authorized freeze can use the measured winner on the same development allocation.
    freeze["reference_arm"] = selection["comparator"]
    for name, arm in freeze["arms"].items():
        pin = runner._arm_identity(config, freeze["reference_arm"], refs.digest, name)
        freeze["model_receipts"][name]["scorer_digest"] = pin
        freeze["scorer_authorities"][name]["scorer_digest"] = pin
        arm.update(
            scorer_digest=pin,
            model_receipt_digest=metadata_digest(freeze["model_receipts"][name]),
            authority_scope_digest=metadata_digest(freeze["scorer_authorities"][name]),
        )
    _bind(admission, freeze)
    _scorer(monkeypatch)
    rerun = _run(public_inputs, filed_records, run_id="dev-reassigned")
    frozen = json.loads((rerun.parent / "study.json").read_text())
    assert frozen["status"] == "frozen"
    assert frozen["reference"] == selection["comparator"]
    assert frozen["stage4_rule_digest"] == metadata_digest(selection)


@pytest.mark.parametrize("failure", ["low_probability", "different_allocation"])
def test_unsupported_precision_keeps_reference_selection_pending(
    monkeypatch, filed_records, public_inputs, failure
):
    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    if failure == "low_probability":
        freeze["precision"]["baseline"]["clear_probability"] = 0.70
    else:
        freeze["precision"]["group_pins_digest"] = "f" * 64
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "load_pair_scorer", lambda *a, **kw: pytest.fail("unresolved precision"))
    path = _run(public_inputs, filed_records)
    study = json.loads((path.parent / "study.json").read_text())
    assert study["status"] == "pending"
    assert study["pending_reasons"] == ["unsupported_precision"]
    selection = study["reference_selection"]
    assert selection["status"] == "pending"
    assert selection["comparator"] is None
    assert selection["precision"]["supported"] is False
    assert selection["arms"]["bm25"]["end_to_end_display_hit"] == 0.7


def test_blank_calibration_publishes_all_referral_reference_evidence(
    monkeypatch, filed_records, public_inputs
):
    _scorer(monkeypatch)
    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    member = "adjudicated.parquet"
    root = Path(admission["source_root"])
    rows = pl.read_parquet(root / member).with_columns(
        pl.when(pl.col("split") == "calibration")
        .then(pl.lit(""))
        .otherwise(pl.col("description"))
        .alias("description")
    )
    rows.write_parquet(root / member)
    admission["members"][member] = hashlib.sha256((root / member).read_bytes()).hexdigest()
    inventory = json.dumps(admission["members"]).encode()
    (root / "members.json").write_bytes(inventory)
    admission["manifest_digest"] = hashlib.sha256(inventory).hexdigest()
    _bind(admission, freeze)

    path = _run(public_inputs, filed_records)
    study = json.loads((path.parent / "study.json").read_text())
    assert study["status"] == "pending"
    assert study["pending_reasons"] == ["no_eligible_comparator"]
    selection = study["reference_selection"]
    assert selection["comparator"] is None
    assert len(selection["arms"]) == 4
    assert all(cell["referrals_per_100"] == 100. for cell in selection["arms"].values())
    assert all(
        cell["threshold"] is None for cell in selection["calibration"]["arms"].values()
    )


def _frozen(monkeypatch, filed_records, public_inputs):
    _scorer(monkeypatch)
    _panel_records(filed_records, public_inputs, "development")
    result = _run(public_inputs, filed_records, run_id="dev")
    study = json.loads((result.parent / "study.json").read_text())
    assert study["status"] == "frozen", study
    return study


def test_final_uses_prior_study_and_spends_single_sealed_opening(monkeypatch, filed_records, public_inputs):
    study = _frozen(monkeypatch, filed_records, public_inputs)
    _panel_records(filed_records, public_inputs, "final", study)
    result = _run(public_inputs, filed_records, "sealed-run")
    decision = json.loads((result.parent / "decision.json").read_text())
    assert decision["kind"] == "fixture" and decision["decision"] == "retain_reference"
    assert decision["paired_count"] == 10
    monkeypatch.setattr(runner, "load_pair_scorer", lambda *a, **kw: pytest.fail("loading sealed scorer"))
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError, match="single-use"):
        _run(public_inputs, filed_records, "another-run")
    with pytest.raises((ValueError, FileExistsError)):
        _run(public_inputs, filed_records, "sealed-run")


def test_final_refuses_overlap_before_open(monkeypatch, filed_records, public_inputs):
    study = _frozen(monkeypatch, filed_records, public_inputs)
    admission, freeze = _panel_records(filed_records, public_inputs, "final", study)
    freeze["allocation"][-1]["cluster_id"] = freeze["allocation"][0]["cluster_id"]
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError, match="overlap"):
        _run(public_inputs, filed_records, "sealed-run")


def _fit_records(records, public_inputs):
    admission, freeze = records
    name = "fit.parquet"
    source = Path(admission["source_root"])
    rows = pl.DataFrame(
        {
            "case_id": ["x", "y"],
            "code": ["311100", "311101"],
            "description": ["Canvas", "Tents"],
            "partition": ["training"] * 2,
        }
    )
    rows.write_parquet(source / name)
    members = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()}
    inventory = json.dumps(members).encode()
    (source / "members.json").write_bytes(inventory)
    keys = rows["case_id"].sort().to_list()
    eligible = metadata_digest({"case_ids": keys})
    role = "R-SYN-FIT"
    names = (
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
        "checkpoint",
        "qualification_receipt",
    )
    clearances = {
        k: {"role": role, "release": "authored", "status": "accepted", "evidence": "fixture-" + k}
        for k in names
    }
    fit_source = dict(
        role=role,
        release="authored",
        source_id="SYN-FIT",
        qualification="accepted_284_gaps",
        clearances=clearances,
        projection_digest=metadata_digest({name: rows.columns}),
        members_digest=metadata_digest(members),
        eligible_keys_digest=eligible,
        source_class="codebook_derived",
        benchmark_inputs="excluded",
    )
    admission.update(
        purpose="fit",
        role=role,
        scopes=[role],
        track="fit",
        partition="training",
        authorized_use="fit_encoder",
        members=members,
        manifest_digest=hashlib.sha256(inventory).hexdigest(),
        projection={name: rows.columns},
        eligible_keys_digest=eligible,
        fit_source=fit_source,
        allowed_outputs=["receipt.json", "checkpoint.zip"],
    )
    examples = rows.select(pl.col("case_id").alias("example_id"), "description", "code")
    freeze.update(
        purpose="fit",
        projection=admission["projection"],
        eligible_keys=keys,
        eligible_keys_digest=eligible,
        objective_digest=metadata_digest(public_inputs[1]["adaptation"]),
        corpus_digest=hashlib.sha256(examples.write_json().encode()).hexdigest(),
    )
    freeze.update(release=admission["release"], partition=admission["partition"])
    _bind(admission, freeze)
    return records


@pytest.mark.parametrize(
    "change", ["consumer", "revision", "fit_assignment", "overlap", "projection", "benchmark_source"]
)
def test_refuses_wrong_consumer_fit_scope_or_final_freeze_before_open(
    change, monkeypatch, filed_records, public_inputs
):
    admission, freeze = _fit_records(filed_records, public_inputs)
    if change == "consumer":
        admission["consumer"] = "stage4"
    elif change == "revision":
        freeze["revision"] = "different"
    elif change == "fit_assignment":
        admission["fit_source"]["role"] = "R-INDEP-ND"
    elif change == "overlap":
        admission["fit_source"]["clearances"]["census_judge_overlap"]["status"] = "pending"
    elif change == "projection":
        admission["fit_source"]["projection_digest"] = "f" * 64
    else:
        admission["fit_source"]["benchmark_inputs"] = "included"
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError):
        _run(public_inputs, filed_records)


def test_final_refuses_frozen_challenger_change(monkeypatch, filed_records, public_inputs):
    study = _frozen(monkeypatch, filed_records, public_inputs)
    admission, freeze = _panel_records(filed_records, public_inputs, "final", study)
    # The proposed scorer has a valid local identity, but its previous scope receipt differs.
    name = study["challenger"]
    freeze["scorer_authorities"][name]["different"] = "assignment"
    freeze["arms"] = {k: dict(v) for k, v in freeze["arms"].items()}
    freeze["arms"][name]["authority_scope_digest"] = metadata_digest(freeze["scorer_authorities"][name])
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError, match="prior selection"):
        _run(public_inputs, filed_records, "sealed-run")


def test_postopening_judgment_mismatch_terminal(monkeypatch, filed_records, public_inputs):
    _scorer(monkeypatch)
    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    freeze["judgments_digest"] = "f" * 64
    _bind(admission, freeze)
    with pytest.raises(ValueError, match="judgment pin"):
        _run(public_inputs, filed_records)
    log = Path(admission["audit_root"]) / "fixture-run.jsonl"
    assert [json.loads(line)["status"] for line in log.read_text().splitlines()] == ["opening", "failed"]
    assert not list(Path(admission["output_root"]).iterdir())
    with pytest.raises(FileExistsError):
        _run(public_inputs, filed_records)


def test_fit_promotes_only_assigned_private_checkpoint(monkeypatch, filed_records, public_inputs):
    from zipfile import ZipFile

    admission, freeze = _fit_records(filed_records, public_inputs)

    def fit(examples, manifest, *, out, config, device):
        assert examples.columns == ["example_id", "description", "code"]
        assert examples.rows() == [("x", "Canvas", "311100"), ("y", "Tents", "311101")]
        model = out / "authored" / "checkpoint"
        model.mkdir(parents=True)
        (model / "fixture.txt").write_text("authored checkpoint bytes")
        return {"run_id": "authored", "status": "complete", "checkpoint_digest": "a" * 64}

    monkeypatch.setattr(runner, "fit_adapted_encoder", fit)
    admission["private_runtime"] = freeze["private_runtime"] = True
    _bind(admission, freeze)
    _run(public_inputs, filed_records)
    audit = json.loads((Path(admission["audit_root"]) / "fixture-run.jsonl").read_text().splitlines()[-1])
    record = audit["runtime"]["phases"]["fit"]
    assert record["device"] == "cpu" and record["elapsed_seconds"] >= 0
    assert record["fit_receipt_digest"] == metadata_digest(
        {"run_id": "authored", "status": "complete", "checkpoint_digest": "a" * 64}
    )
    root = Path(admission["output_root"]) / "fixture-run"
    assert {p.name for p in root.iterdir()} == {"receipt.json", "checkpoint.zip"}
    with ZipFile(root / "checkpoint.zip") as bundle:
        assert bundle.read("authored/checkpoint/fixture.txt") == b"authored checkpoint bytes"
    assert root.stat().st_mode & 0o077 == 0


def test_refuses_unapproved_workload_tolerance(monkeypatch, filed_records, public_inputs):
    _panel_records(filed_records, public_inputs, "development")
    admission, freeze = filed_records
    freeze["operating_point"]["workload_tolerance_per_100"] = 1.0
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError, match="operating point"):
        _run(public_inputs, filed_records)


@pytest.mark.parametrize(
    "change",
    ["judge", "exposure", "weights", "release", "projection", "publication", "linkage", "precision", "kind"],
)
def test_adjudication_scope_is_bound_before_open(change, monkeypatch, filed_records, public_inputs):
    study = _frozen(monkeypatch, filed_records, public_inputs)
    admission, freeze = _panel_records(filed_records, public_inputs, "final", study)
    if change == "judge":
        admission["scopes"].remove("R-ADJ-JUDGMENTS")
    elif change == "exposure":
        admission["exposure"]["review"]["selection_or_tuning_exposure"] = "not_cleared"
        admission["exposure"]["evidence_digest"] = metadata_digest(admission["exposure"]["review"])
    elif change == "weights":
        freeze["allocation"][-1]["inclusion_probability"] = 0.25
    elif change == "release":
        admission["release"] = "different"
    elif change == "projection":
        freeze["projection"] = {k: v[:-1] for k, v in freeze["projection"].items()}
    elif change == "publication":
        freeze["uses"] = ["publication"]
        admission["public_outputs"] = freeze["public_outputs"] = ["scorecard.json"]
    elif change == "linkage":
        admission["groups_require_linkage"] = True
    elif change == "precision":
        freeze["study"]["precision"]["group_pins_digest"] = "e" * 64
    else:
        admission["kind"] = "operational"
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "_publish_run", lambda *a: pytest.fail("protected opening"))
    with pytest.raises(ValueError):
        _run(public_inputs, filed_records, "sealed-run")


def test_projected_groups_must_reconcile_after_open(monkeypatch, filed_records, public_inputs):
    _scorer(monkeypatch)
    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    group = freeze["allocation"][0]
    group["cluster_id"] = "different"
    from labor_market_embeddings.retrieval.shortlist_study import validate_study_groups

    admission["group_pins_digest"] = metadata_digest(
        validate_study_groups(pl.DataFrame(freeze["allocation"]))
    )
    freeze["precision"]["group_pins_digest"] = admission["group_pins_digest"]
    _bind(admission, freeze)
    with pytest.raises(ValueError, match="Projected keys"):
        _run(public_inputs, filed_records)
    assert not list(Path(admission["output_root"]).iterdir())


@pytest.mark.parametrize("advance_to_final", [False, True])
def test_adapted_arm_uses_its_admitted_checkpoint_and_own_dense_order(
    monkeypatch, filed_records, public_inputs, advance_to_final
):
    from zipfile import ZipFile

    from labor_market_embeddings.retrieval import shortlist_run

    _scorer(monkeypatch, fail_calibration=advance_to_final)
    admission, freeze = _panel_records(filed_records, public_inputs, "development", probability=.5)
    refs, config = public_inputs
    refs.receipt["batch_size"] = 32
    name = "adapted_synthetic"
    run = "1" * 32
    payload = b"authored inert fixture bytes"
    files = {"fixture.bin": hashlib.sha256(payload).hexdigest()}
    receipt = {
        "format": 1,
        "run_id": run,
        "status": "complete",
        "candidate_digest": refs.manifest.digest,
        "dimensions": 384,
        "recipe": config["adaptation"],
        "checkpoint_files": files,
        "checkpoint_digest": metadata_digest(files),
    }
    member = "synthetic.zip"
    path = Path(admission["source_root"]) / member
    with ZipFile(path, "w") as archive:
        archive.writestr(run + "/receipt.json", json.dumps(receipt))
        archive.writestr(run + "/checkpoint/fixture.bin", payload)
    admission["members"][member] = hashlib.sha256(path.read_bytes()).hexdigest()
    admission["projection"][member] = ["checkpoint"]
    inventory = json.dumps(admission["members"]).encode()
    (path.parent / "members.json").write_bytes(inventory)
    admission["manifest_digest"] = hashlib.sha256(inventory).hexdigest()
    freeze["adapted_models"] = {name: {"member": member, "receipt": receipt}}
    for arm, endpoint in [("frozen_dense_control", refs.digest), (name, receipt["checkpoint_digest"])]:
        pin = runner._dense_identity(arm, config, refs.digest, endpoint)
        model = {"model": config["adaptation"], "scorer_digest": pin}
        scope = {**freeze["scorer_authorities"]["original"], "scorer_digest": pin}
        if arm == name:
            scope.update(
                fit_role="R-SYN-FIT",
                fit_admission_digest="a" * 64,
                fit_receipt_digest=metadata_digest(receipt),
                archive_digest=admission["members"][member],
            )
        freeze["scorer_authorities"][arm] = scope
        freeze["model_receipts"][arm] = model
        freeze["arms"][arm] = {
            **freeze["arms"]["original"],
            "scorer_digest": pin,
            "model_receipt_digest": metadata_digest(model),
            "authority_scope_digest": metadata_digest(scope),
        }
    _bind(admission, freeze)
    calls = []

    def load(root, pin, *, device):
        assert pin == receipt
        assert (root / run / "checkpoint" / "fixture.bin").read_bytes() == payload
        return object()

    fixture_dense_rank = refs.rank

    def dense(queries, manifest, *, encoder, arm, batch_size):
        batch = fixture_dense_rank(queries)
        ranks = batch.rankings.filter(pl.col("arm") == "bm25").with_columns(
            pl.lit(arm).alias("arm"),
            (21 - pl.col("rank")).alias("rank"),
            (1.0 / (21 - pl.col("rank"))).alias("score"),
        )
        if advance_to_final:
            ranks = batch.rankings.filter(pl.col("arm") == "bm25").with_columns(pl.lit(arm).alias("arm"))
        calls.append(arm)
        return RankBatch(ranks, batch.query_status, {})

    monkeypatch.setattr(shortlist_run, "load_adapted_encoder", load)
    monkeypatch.setattr(shortlist_run, "rank_dense_arm", dense)
    path = _run(public_inputs, filed_records)
    rows = json.loads(path.read_text())["rows"]
    score = {row["arm"]: row["estimate"] for row in rows}
    assert score[name] == (0.7 if advance_to_final else 0) and score["frozen_dense_control"] == 0.7
    assert calls == [name, name]
    study = json.loads((path.parent / "study.json").read_text())
    paired = {
        (row["arm"], row["comparator"]): row
        for row in study["development_pairs"]
        if row["metric"] == "end_to_end_display_hit"
    }
    assert set(paired) == {
        ("cross_encoder", "original"),
        ("listwise", "original"),
        (name, "frozen_dense_control"),
    }
    adapted = paired[name, "frozen_dense_control"]
    assert adapted["paired_count"] == 10
    assert adapted["favorable_count"] == 0
    assert adapted["unfavorable_count"] == (0 if advance_to_final else 7)
    assert adapted["favorable_weight"] == 0.0
    assert adapted["unfavorable_weight"] == (0.0 if advance_to_final else 14.0)
    if advance_to_final:
        assert paired["cross_encoder", "original"]["unfavorable_count"] == 7
        assert paired["cross_encoder", "original"]["unfavorable_weight"] == 14.0
        assert score["original"] == .7
        assert score["cross_encoder"] == 0.
        assert study["evaluations"]["cross_encoder"]["threshold"] is None
        assert study["challenger"] == name
        archive_pin = admission["members"][member]
        _panel_records(filed_records, public_inputs, "final", study, probability=.5)
        admission["members"][member] = archive_pin
        admission["projection"][member] = ["checkpoint"]
        inventory = json.dumps(admission["members"]).encode()
        (Path(admission["source_root"]) / "members.json").write_bytes(inventory)
        admission["manifest_digest"] = hashlib.sha256(inventory).hexdigest()
        admission["private_runtime"] = freeze["private_runtime"] = True
        _bind(admission, freeze)
        monkeypatch.setattr(
            runner, "load_pair_scorer", lambda *a, **kw: pytest.fail("unassigned final model")
        )
        monkeypatch.setattr(runner, "rerank", lambda *a, **kw: pytest.fail("unassigned final inference"))
        _require_bm25_queries(monkeypatch, refs)
        result = _run(public_inputs, filed_records, "sealed-run")
        assert json.loads((result.parent / "decision.json").read_text())["paired_count"] == 10
        audit = json.loads((Path(admission["audit_root"]) / "sealed-run.jsonl").read_text().splitlines()[-1])
        assert set(audit["runtime"]["phases"]["final"]["arms"]) == {"original", name}
        assert (
            audit["runtime"]["phases"]["final"]["arms"][name]["checkpoint_digest"]
            == receipt["checkpoint_digest"]
        )
        assert calls == [name, name, name]


@pytest.mark.parametrize(
    "role,clearance",
    [
        ("R-INDEP-AZ", "editable_firm_field_and_certifier_codes"),
        ("R-INDEP-ND", "firm_text_separate_from_work_category"),
        ("R-INDEP-MA", "primary_or_all_code_export_and_certifier_edits"),
        ("R-INDEP-MD", "current_export_authorship_and_terms"),
        ("R-INDEP-OH", "certification_migration_and_supplementary_text"),
        ("R-INDEP-SC", "authored_description_in_named_export"),
        ("R-INDEP-NYDBE", "verified_pairs_and_edition"),
    ],
)
def test_independent_fit_requires_own_clearance(role, clearance, filed_records, public_inputs):
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    admission, freeze = _fit_records(filed_records, public_inputs)
    source = admission["fit_source"]
    source.update(role=role, source_id=role.removeprefix("R-"), source_class="independent_establishment")
    admission.update(role=role, scopes=[role])
    for item in source["clearances"].values():
        item["role"] = role
    clear = {"role": role, "release": "authored", "status": "accepted", "evidence": "authored clearance"}
    if role == "R-INDEP-NYDBE":
        source["clearances"]["hold_disposition"] = clear
        source["disposition"] = "producer_hold"
        _bind(admission, freeze)
        with pytest.raises(ValueError, match="producer hold"):
            authorize_shortlist_read(admission, freeze, purpose="fit", scorer_digest=public_inputs[0].digest)
        source["disposition"] = "producer_hold_lifted"
    _bind(admission, freeze)
    with pytest.raises((ValueError, KeyError)):
        authorize_shortlist_read(admission, freeze, purpose="fit", scorer_digest=public_inputs[0].digest)
    source["clearances"][clearance] = clear
    _bind(admission, freeze)
    assert (
        authorize_shortlist_read(admission, freeze, purpose="fit", scorer_digest=public_inputs[0].digest).role
        == role
    )


def test_sealed_byte_reader_enforces_assigned_run_id(monkeypatch, filed_records, public_inputs):
    from labor_market_embeddings.retrieval.admission import run_admitted_read
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    study = _frozen(monkeypatch, filed_records, public_inputs)
    admission, freeze = _panel_records(filed_records, public_inputs, "final", study)
    permit = authorize_shortlist_read(
        admission, freeze, purpose="final", scorer_digest=public_inputs[0].digest
    )
    with pytest.raises(ValueError, match="single-use"):
        run_admitted_read(
            permit,
            source=permit.source_root,
            audit_dir=permit.audit_root,
            run_id="other",
            operator="fixture",
            consume=lambda streams: pytest.fail("unassigned opening"),
        )
    assert not (permit.audit_root / "other.jsonl").exists()


@pytest.mark.parametrize("change", ["late", "scope", "scorer", "operating_point"])
def test_final_authorization_itself_checks_eligible_scorers(
    change, monkeypatch, filed_records, public_inputs
):
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    study = _frozen(monkeypatch, filed_records, public_inputs)
    admission, freeze = _panel_records(filed_records, public_inputs, "final", study)
    name = study["challenger"]
    if change == "scope":
        freeze["scorer_authorities"][name]["purposes"] = ["development"]
        freeze["arms"][name]["authority_scope_digest"] = metadata_digest(freeze["scorer_authorities"][name])
    elif change == "late":
        freeze["arms"][name]["model_verified_at"] = "2027-01-01T00:00:00Z"
    elif change == "operating_point":
        study["operating_point"]["workload_tolerance_per_100"] = 1.0
    else:
        freeze["arms"] = {key: dict(value) for key, value in freeze["arms"].items()}
        freeze["arms"][name]["scorer_digest"] = "f" * 64
        for receipt_field, pin_field in (
            ("model_receipts", "model_receipt_digest"),
            ("scorer_authorities", "authority_scope_digest"),
        ):
            freeze[receipt_field][name]["scorer_digest"] = "f" * 64
            freeze["arms"][name][pin_field] = metadata_digest(freeze[receipt_field][name])
    study["freeze_digest"] = metadata_digest({k: v for k, v in study.items() if k != "freeze_digest"})
    admission["prior_study_digest"] = study["freeze_digest"]
    admission["exposure"]["study_digest"] = study["freeze_digest"]
    _bind(admission, freeze)
    with pytest.raises(ValueError):
        authorize_shortlist_read(admission, freeze, purpose="final", scorer_digest=public_inputs[0].digest)


def test_development_refuses_stale_custodian_group_pin(filed_records, public_inputs):
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    admission, freeze = _panel_records(filed_records, public_inputs, "development")
    freeze["allocation"][0]["inclusion_probability"] = 0.25
    _bind(admission, freeze)
    with pytest.raises(ValueError, match="Custodian group or weight pin"):
        authorize_shortlist_read(
            admission, freeze, purpose="development", scorer_digest=public_inputs[0].digest
        )


def _require_bm25_queries(monkeypatch, refs):
    previous = refs.rank

    def guarded(queries, *, arms=()):
        assert tuple(arms) == ("bm25",), "unexpected protected reference inference"
        return previous(queries, arms=arms)

    monkeypatch.setattr(refs, "rank", guarded)


def test_original_filed_never_loads_or_calls_pair_model(monkeypatch, filed_records, public_inputs):
    admission, freeze = filed_records
    freeze["arms"] = {"original": freeze["arms"]["original"]}
    _bind(admission, freeze)
    monkeypatch.setattr(runner, "load_pair_scorer", lambda *a, **kw: pytest.fail("unassigned pair model"))
    monkeypatch.setattr(runner, "rerank", lambda *a, **kw: pytest.fail("unassigned pair inference"))
    _require_bm25_queries(monkeypatch, public_inputs[0])
    result = json.loads(_run(public_inputs, filed_records).read_text())
    assert {r["arm"] for r in result["rows"]} == {"original"}


@pytest.mark.parametrize(
    "change", ["extra_filed_member", "unexpected_column", "fit_output", "filed_output", "archive_projection"]
)
def test_byte_permit_validates_complete_projection_and_outputs(change, filed_records, public_inputs):
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    a, f = filed_records
    if change == "fit_output":
        _fit_records(filed_records, public_inputs)
        a["allowed_outputs"].append("row-data.json")
    elif change == "filed_output":
        a["allowed_outputs"].append("row-data.json")
    elif change == "unexpected_column":
        a["projection"]["ita_text_pairs.parquet"].append("private_notes")
    else:
        a["members"]["unused.zip"] = "c" * 64
        a["projection"]["unused.zip"] = ["description"]
        if change == "archive_projection":
            f["adapted_models"] = {"adapted_synthetic": {"member": "unused.zip"}}
            f["arms"]["adapted_synthetic"] = f["arms"]["original"].copy()
    _bind(a, f)
    with pytest.raises(ValueError):
        authorize_shortlist_read(a, f, purpose=f["purpose"], scorer_digest=public_inputs[0].digest)


def test_cross_only_does_not_materialize_listwise(monkeypatch, filed_records, public_inputs):
    import importlib

    rr = importlib.import_module("labor_market_embeddings.retrieval.rerank")
    a, f = filed_records
    del f["arms"]["listwise"]
    _bind(a, f)
    _scorer(monkeypatch)
    monkeypatch.setattr(rr, "_listwise_order", lambda *a: pytest.fail("unassigned listwise order"))
    assert json.loads(_run(public_inputs, filed_records).read_text())["status"] == "complete"


def test_authorized_runtime_is_private_and_optional(monkeypatch, filed_records, public_inputs):
    a, f = filed_records
    _scorer(monkeypatch)
    for enabled in (False, True):
        run_id = str(enabled)
        a["private_runtime"] = f["private_runtime"] = enabled
        _bind(a, f)
        path = _run(public_inputs, filed_records, run_id)
        assert "runtime" not in json.loads(path.read_text())
        event = json.loads((Path(a["audit_root"]) / (run_id + ".jsonl")).read_text().splitlines()[-1])
        assert ("runtime" in event) == enabled
        if enabled:
            runtime = event["runtime"]
            assert runtime["phases"]["filed"]["reference_seconds"] >= 0
            for name, arm in runtime["phases"]["filed"]["arms"].items():
                assert arm["full_pipeline_seconds"] >= arm["added_reranking_seconds"] >= 0
                assert arm["device"] == "cpu" and arm["batch_size"] > 0
                assert arm["scorer_digest"] == f["arms"][name]["scorer_digest"]


@pytest.mark.parametrize("arm", ["bm25", "char_trigram", "frozen_dense", "fusion"])
def test_reference_subset_matches_exhaustive_and_runs_only_dependencies(arm, public_inputs):
    import numpy as np

    from labor_market_embeddings.retrieval.references import fit_references

    reference, _ = public_inputs
    config = json.loads(
        (Path(__file__).resolve().parents[2] / "config/naics_retrieval_2022.json").read_text()
    )
    seen = []

    def encode(texts):
        seen.extend(texts)
        vectors = np.zeros((len(texts), 384))
        vectors[:, 0] = 1
        return vectors, 0

    refs = fit_references(reference.manifest, config, encoder=encode)
    queries = pl.DataFrame({"case_id": ["a"], "description": ["authored query"]})
    expected = refs.rank(queries).rankings.filter(pl.col("arm") == arm)
    seen.clear()
    actual = refs.rank(queries, arms=(arm,))
    assert actual.rankings.equals(expected)
    assert seen == (["authored query"] if arm in {"frozen_dense", "fusion"} else [])


def test_listwise_only_never_sorts_cross_encoder_order(monkeypatch, filed_records, public_inputs):
    import importlib

    rr = importlib.import_module("labor_market_embeddings.retrieval.rerank")
    a, f = filed_records
    del f["arms"]["cross_encoder"]
    _bind(a, f)
    _scorer(monkeypatch)
    monkeypatch.setattr(
        rr, "sorted", lambda *a, **kw: pytest.fail("unassigned cross-encoder order"), raising=False
    )
    assert json.loads(_run(public_inputs, filed_records).read_text())["status"] == "complete"


def test_private_runtime_needs_producer_permission(filed_records, public_inputs):
    from labor_market_embeddings.retrieval.shortlist_admission import (
        authorize_shortlist_read,
    )

    a, f = filed_records
    f["private_runtime"] = True
    _bind(a, f)
    with pytest.raises(ValueError, match="runtime"):
        authorize_shortlist_read(a, f, purpose="filed", scorer_digest=public_inputs[0].digest)
