"""Public and authored Parquet fixtures for the two independent run paths."""

import hashlib
import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.retrieval import cli, run
from labor_market_embeddings.retrieval.admission import metadata_digest
from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import fit_references

CONFIG = Path(__file__).resolve().parents[2] / "config/naics_retrieval_2022.json"
ARMS = {"bm25", "char_trigram", "frozen_dense", "fusion"}
A, B = "111111", "222222"
PAIR = "ita_text_pairs.parquet"
LABEL = "ita_text_pair_codes.parquet"
KEYS = ["private-case-a", "private-case-b"]
WORDING = "synthetic secret wording"
FIELDS = ["case_id", "judgment", "leaves", "ancestor"]


@pytest.fixture
def refs():
    manifest = CandidateManifest(
        pl.DataFrame(
            {"code": ["11", "22", A, B], "parent_code": [None, None, "11", "22"], "level": [2, 2, 6, 6]}
        ),
        pl.DataFrame(
            {"code": [A, B], "field": ["title"] * 2, "text": ["beans", "quarry"], "role": [None, None]}
        ),
        pl.DataFrame(),
        "a" * 64,
    )

    def encode(texts):
        unit = np.zeros((len(texts), 384))
        unit[:, 0] = 1.0
        return unit, 0

    return fit_references(manifest, json.loads(CONFIG.read_text()), encoder=encode)


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(root, refs, track):
    paths = {name + "_root": str(root / name) for name in ("source", "audit", "output")}
    for path in paths.values():
        Path(path).mkdir()
    source = Path(paths["source_root"])
    base = pl.DataFrame(
        {
            "case_id": [*KEYS, "outside"],
            "description": [WORDING, None, "other"],
            "partition": ["validation"] * 3,
            "phrase_id": ["p1", "p2", "p3"],
        }
    )
    if track == "filed":
        tables = {
            PAIR: base.with_columns(
                pl.Series("record_weight", [2, 3, 1]),
                pl.Series("exact_copy", [True, False, False]),
                pl.Series("conflict", [True, False, False]),
            ),
            LABEL: pl.DataFrame(
                {
                    "case_id": [KEYS[0]] * 5 + [KEYS[1]],
                    "partition": ["validation"] * 6,
                    "code": [B, A, A, A, B, A],
                    "source_year": [2023, 2022, 2024, 2024, 2024, 2025],
                    "edition": [2022, 2022, 2017, 2022, 2022, 2022],
                    "headline_eligible": [True, True, True, False, True, True],
                    "company_fallback": [False, False, False, False, True, False],
                }
            ),
        }
        scopes = ["R-FILED-DEV"]
    else:
        judged = base.with_columns(
            pl.Series("judgment", ["leaf", "insufficient", "leaf"]),
            pl.Series("leaves", [[B, A], [], [A]]),
            pl.lit(None, dtype=pl.String).alias("ancestor"),
            pl.Series("inclusion_probability", [0.5, 0.25, 1.0]),
        )
        tables = {"judged.parquet": judged}
        scopes = ["R-ADJ-SAMPLE", "R-ADJ-JUDGMENTS", "R-ADJ-DEV"]
    members = {}
    for name, table in tables.items():
        table.with_columns(pl.lit("unused").alias("unapproved")).write_parquet(source / name)
        members[name] = pin(source / name)
    (source / "manifest.json").write_text(json.dumps(members))
    policy = {
        "metrics": ["input_hit", "display_hit", "mrr"],
        "groups": ["all"],
        "weightings": ["pair", "record" if track == "filed" else "population"],
        "minimum_cell_size": 1,
        "suppression": "withhold_entire_artifact",
    }
    admission = dict(
        status="admitted",
        consumer="specs/industry-owner-text-retrieval-benchmark.md",
        revision="fixture-rev",
        receipt="fixture-decision",
        verified_by="fixture",
        verified_at="2026-12-08T12:00:00Z",
        role=scopes[-1],
        track=track,
        partition="validation",
        release="fixture-release",
        scopes=scopes,
        manifest="manifest.json",
        manifest_digest=pin(source / "manifest.json"),
        members=members,
        projection={name: table.columns for name, table in tables.items()},
        eligible_keys_digest=metadata_digest({"case_ids": KEYS}),
        grouping="descriptive only",
        allowed_outputs=["scorecard.json"],
        public_outputs=[],
        schema_version="owner-text-v1",
        output_policy={"scorecard.json": policy},
        **paths,
    )
    freeze = {
        "admission_digest": metadata_digest(admission),
        "reference_digest": refs.digest,
        "candidate_digest": refs.receipt["candidate_digest"],
        "eligible_keys": KEYS,
        "eligible_keys_digest": admission["eligible_keys_digest"],
        "projection": admission["projection"],
        "purpose": "authored fixture",
        "scoring": "fixed-depth",
        "tie_rule": "ascending code",
        "strata": "output_policy",
        "thresholds": "diagnostic",
        "uncertainty": "descriptive",
        "output_terms": "output_policy",
        "decision": "pending",
        "uses": [],
        "public_outputs": [],
        "output_policy": admission["output_policy"],
        "input_depth": 2,
        "display_depth": 1,
    }
    if track == "adjudicated":
        labels = [
            {"case_id": KEYS[0], "judgment": "leaf", "leaves": [A, B], "ancestor": None},
            {"case_id": KEYS[1], "judgment": "insufficient", "leaves": [], "ancestor": None},
        ]
        freeze["judgments_digest"] = metadata_digest({"judgments": labels})
    return admission, freeze


def develop(refs, records, **kwargs):
    admission, freeze = records
    return run.run_development(
        refs,
        track=admission["track"],
        admission=admission,
        freeze=freeze,
        source=Path(admission["source_root"]),
        run_id="fixture",
        operator="test",
        authorized_out=kwargs.get("out", Path(admission["output_root"])),
    )


def test_public_receipt_replays_all_four_complete_rankings(tmp_path, refs):
    results = [
        json.loads(run.run_preflight(refs.manifest, refs, out=tmp_path / dest).read_text())
        for dest in ("first", "second")
    ]
    first, second = results
    assert first["fixture"] and first["candidate_digest"] == refs.manifest.digest
    assert first["reference_digest"] == refs.digest
    assert first["rankings"] == second["rankings"] and first["rankings_digest"] == second["rankings_digest"]
    assert first["reserved_entries_used"] == 0 and first["dense_dimensions"] == 384
    assert first["scorable_queries"] > 0 and first["unscorable_queries"] > 0
    assert set(first["rankings"]) == ARMS
    for queries in first["rankings"].values():
        assert len(queries) == first["scorable_queries"]
        assert all(sorted(codes) == [A, B] for codes in queries)
    assert first["telemetry"]["device"] == "cpu"


@pytest.mark.parametrize("track", ["filed", "adjudicated"])
def test_development_reports_distinct_labels_denominators_and_private_routing(tmp_path, refs, track):
    rec = fixture(tmp_path, refs, track)
    path = develop(refs, rec)
    result = json.loads(path.read_text())
    assert path == tmp_path / "output" / "fixture" / "scorecard.json"
    assert result["track"] == track and result["comparison_status"] == "pending"
    assert result["label"] == ("filed_agreement" if track == "filed" else "adjudicated_acceptable_codes")
    assert {row["arm"] for row in result["rows"]} == ARMS
    assert {row["group"] for row in result["rows"]} == {"all"}
    assert all(s not in path.read_text() for s in [*KEYS, WORDING, "phrase_id", "cluster_id"])
    metric = {
        r["weighting"]: r for r in result["rows"] if r["arm"] == "bm25" and r["metric"] == "display_hit"
    }
    if track == "filed":
        assert (
            metric["pair"]["numerator"],
            metric["pair"]["denominator"],
            metric["record"]["denominator"],
        ) == (0, 2, 5)
    else:
        assert (
            metric["pair"]["numerator"],
            metric["pair"]["denominator"],
            metric["population"]["denominator"],
        ) == (1, 1, 2)
    events = [json.loads(s) for s in (tmp_path / "audit/fixture.jsonl").read_text().splitlines()]
    assert [e["status"] for e in events] == ["opening", "success", "promotion_intent", "promoted"]
    assert events[-1]["artifacts"] == {"scorecard.json": pin(path)}
    assert events[-1]["public_outputs"] == []
    assert events[-1]["eligible_count"] == 2
    with pytest.raises(FileExistsError):
        develop(refs, rec)
    assert pin(path) == events[-1]["artifacts"][path.name]


@pytest.mark.parametrize(
    "track,defect",
    [
        ("filed", "permit"),
        ("adjudicated", "permit"),
        ("filed", "candidate"),
        ("filed", "wrong_out"),
        ("adjudicated", "link"),
        ("adjudicated", "judgment_pin"),
        ("filed", "actual_keys"),
        ("adjudicated", "role"),
        ("filed", "no_policy"),
    ],
)
def test_refusal_never_scores_or_emits_aggregate(tmp_path, refs, track, defect, monkeypatch):
    a, f = fixture(tmp_path, refs, track)
    out = tmp_path / "output"
    if defect == "permit":
        a["status"] = "pending"
    if defect == "candidate":
        f["candidate_digest"] = "c" * 64
    if defect == "wrong_out":
        out = tmp_path / "other"
    if defect == "link":
        f["uses"] = ["linked_filed"]
    if defect == "judgment_pin":
        f["judgments_digest"] = "f" * 64
    if defect == "actual_keys":
        f["eligible_keys"] = [KEYS[0], "absent"]
        a["eligible_keys_digest"] = f["eligible_keys_digest"] = metadata_digest(
            {"case_ids": sorted(f["eligible_keys"])}
        )
    if defect == "role":
        a["role"] = "R-ADJ-JUDGMENTS"
    if defect == "no_policy":
        del f["output_policy"]
    f["admission_digest"] = metadata_digest(a)
    monkeypatch.setattr(type(refs), "rank", lambda *args: pytest.fail("unexpected ranking"))
    with pytest.raises(ValueError):
        develop(refs, (a, f), out=out)
    assert not list((tmp_path / "output").iterdir())
    assert not (tmp_path / "other").exists()


def test_small_cell_suppresses_whole_artifact_and_no_metadata_leaks(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "adjudicated")
    a["scopes"].append("R-ADJ-PUBLISH")
    a["public_outputs"] = f["public_outputs"] = ["scorecard.json"]
    f["uses"] = ["publication"]
    a["output_policy"]["scorecard.json"]["minimum_cell_size"] = 2
    f["admission_digest"] = metadata_digest(a)
    path = develop(refs, (a, f))
    result = json.loads(path.read_text())
    assert result == {"label": "adjudicated_acceptable_codes", "track": "adjudicated", "status": "suppressed"}
    assert {p.name for p in path.parent.iterdir()} == {"scorecard.json"}


def test_failed_promotion_leaves_no_score_and_spends_id(tmp_path, refs, monkeypatch):
    rec = fixture(tmp_path, refs, "filed")

    def fail(*args):
        raise OSError(WORDING)

    monkeypatch.setattr(run.os, "rename", fail)
    with pytest.raises(OSError):
        develop(refs, rec)
    events = (tmp_path / "audit/fixture.jsonl").read_text()
    assert '"promotion_failed"' in events and WORDING not in events
    assert not list((tmp_path / "output").iterdir())
    assert [p.name for p in (tmp_path / "audit").iterdir()] == ["fixture.jsonl"]


def test_cli_requires_reference_inputs_and_track_controls(capsys):
    with pytest.raises(SystemExit) as help_exit:
        cli.main(["--help"])
    assert help_exit.value.code == 0 and "{preflight,develop}" in capsys.readouterr().out
    with pytest.raises(SystemExit) as missing:
        cli.main(["develop", "--track", "filed"])
    assert missing.value.code == 2 and "--admission" in capsys.readouterr().err


def assign_member(records, name, frame):
    admission, freeze = records
    source = Path(admission["source_root"])
    frame.write_parquet(source / name)
    admission["members"][name] = pin(source / name)
    (source / "manifest.json").write_text(json.dumps(admission["members"]))
    admission["manifest_digest"] = pin(source / "manifest.json")
    admission["projection"][name] = frame.columns
    freeze["admission_digest"] = metadata_digest(admission)


def linked_assignment(admission, freeze, name):
    admission["linked_filed_assignment"] = {
        "receipt": "fixture custodian filed assignment",
        "role": "R-FILED-DEV",
        "release": admission["release"],
        "partition": "validation",
        "member": name,
        "member_digest": admission["members"][name],
        "eligible_keys_digest": freeze["linked_keys_digest"],
        "coding_unit": "custodian-mapped establishment description",
        "link_quality": "producer-approved common cases",
    }
    freeze["admission_digest"] = metadata_digest(admission)


def test_approved_linked_filed_aggregate_keeps_common_and_full_denominators(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "adjudicated")
    link = "linked-filed.parquet"
    linked = pl.DataFrame(
        {
            "case_id": [KEYS[0]],
            "partition": ["validation"],
            "code": [B],
            "source_year": [2025],
            "edition": [2022],
            "headline_eligible": [True],
            "company_fallback": [False],
        }
    )
    a["scopes"] += ["R-ADJ-LINK", "R-FILED-DEV"]
    f["uses"] = ["linked_filed"]
    a["linked_filed_assignment"] = "fixture producer-approved native pair to custodian case crosswalk"
    f["linked_keys"] = [KEYS[0]]
    a["linked_keys_digest"] = f["linked_keys_digest"] = metadata_digest({"case_ids": f["linked_keys"]})
    a["allowed_outputs"].append("linked-filed.json")
    a["output_policy"]["linked-filed.json"] = a["output_policy"]["scorecard.json"] | {"weightings": ["pair"]}
    assign_member((a, f), link, linked)
    linked_assignment(a, f, link)
    primary = develop(refs, (a, f))
    record = json.loads((primary.parent / "linked-filed.json").read_text())
    assert json.loads(primary.read_text())["label"] == "adjudicated_acceptable_codes"
    assert (record["label"], record["linked_count"], record["adjudicated_count"]) == (
        "linked_filed_agreement",
        1,
        2,
    )
    assert {row["denominator"] for row in record["rows"]} == {1}
    assert KEYS[0] not in json.dumps(record)


def comparison_fixture(tmp_path, refs, with_basis):
    a, f = fixture(tmp_path, refs, "adjudicated")
    keys = [f"study-private-{i}" for i in range(5)]
    df = pl.DataFrame(
        {
            "case_id": keys,
            "partition": ["validation"] * 5,
            "description": ["beans"] * 5,
            "phrase_id": keys,
            "judgment": ["leaf"] * 5,
            "leaves": [[A]] * 5,
            "ancestor": [None] * 5,
            "cluster_id": keys,
            "split": ["calibration"] * 2 + ["estimation"] * 3,
            "design_method": ["cluster"] * 5,
            "inclusion_probability": [0.5] * 5,
        },
        schema_overrides={"ancestor": pl.String},
    )
    f["eligible_keys"] = keys
    a["eligible_keys_digest"] = f["eligible_keys_digest"] = metadata_digest({"case_ids": keys})
    f["judgments_digest"] = metadata_digest({"judgments": df.select(FIELDS).to_dicts()})
    comparison = {
        "operating_point": {
            "input_depth": 2,
            "display_depth": 1,
            "referrals_per_100": 0.0,
            "minimum_gain_pp": 3.0,
            "max_accepted_error": 0.1,
        },
        "primary_weighting": "population",
        "supported_precision": with_basis,
        "precision_basis_digest": "d" * 64 if with_basis else None,
        "calibration_groups_digest": metadata_digest({"groups": [(k, k) for k in keys[:2]]}),
        "estimation_groups_digest": metadata_digest({"groups": [(k, k) for k in keys[2:]]}),
    }
    a["comparison"] = f["comparison"] = comparison
    f.update(scoring="calibrated-development", thresholds="calibration", decision="freeze_comparison")
    a["grouping"] = "fixture independent clusters, split by group"
    a["scopes"].append("R-ADJ-LINK")
    f["uses"] = ["linkage"]
    assign_member((a, f), "judged.parquet", df)
    return a, f, keys


@pytest.mark.parametrize("with_basis,expected", [(True, "frozen"), (False, "pending")])
def test_comparison_requires_frozen_precision_and_disjoint_groups(tmp_path, refs, with_basis, expected):
    a, f, keys = comparison_fixture(tmp_path, refs, with_basis)
    path = develop(refs, (a, f))
    assert json.loads(path.read_text())["comparison_status"] == expected
    entry = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])
    comparison = entry["comparison"]
    assert comparison["status"] == expected and not any(k in json.dumps(comparison) for k in keys)
    if with_basis:
        assert comparison["interval"]["seed"] == 0
        assert comparison["comparator"] == "bm25" and comparison["precision"]["basis_digest"] == "d" * 64
        assert comparison["calibration"]["split_digest"] == f["comparison"]["calibration_groups_digest"]
        assert comparison["estimation_split_digest"] == f["comparison"]["estimation_groups_digest"]
    else:
        assert not comparison["comparator"] and "unsupported_precision" in comparison["pending_reasons"]


def test_preflight_receipt_reconciles_case_coverage_and_semantic_hash(tmp_path, refs):
    result = json.loads(run.run_preflight(refs.manifest, refs, out=tmp_path).read_text())
    assert sorted(result["query_status"].values()) == ["ranked", "ranked", "unscorable"]
    assert (
        result["truncation"]["queries"] == 0
        and result["truncation"]["candidate_fields"] == result["scorer"]["candidate_truncation_by_field"]
    )
    assert result["scorable_query_order"] == ["fixture-1", "fixture-2"]
    assert result["candidate_receipt"]["leaf_count"] == 2
    assert result["eligible_index_entries"] == 0
    assert result["scorer"]["candidate_digest"] == result["candidate_digest"]
    assert result["semantic_digest"] == metadata_digest(
        {k: v for k, v in result.items() if k not in {"telemetry", "semantic_digest"}}
    )


def test_disclosure_suppresses_complementary_small_group(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    source = Path(a["source_root"])
    pairs = pl.read_parquet(source / PAIR, columns=a["projection"][PAIR])
    codes = pl.read_parquet(source / LABEL, columns=a["projection"][LABEL])
    pairs = pairs.with_columns(pl.Series("exact_copy", [True, False, True]))
    codes = pl.concat([codes, codes.head(1).with_columns(pl.lit("outside").alias("case_id"))])
    assign_member((a, f), PAIR, pairs)
    assign_member((a, f), LABEL, codes)
    a["eligible_keys_digest"] = f["eligible_keys_digest"] = metadata_digest(
        {"case_ids": sorted([*KEYS, "outside"])}
    )
    f["eligible_keys"] = [*KEYS, "outside"]
    policy = a["output_policy"]["scorecard.json"]
    policy.update(groups=["all", "exact_copy=true"], minimum_cell_size=2)
    f["admission_digest"] = metadata_digest(a)
    assert json.loads(develop(refs, (a, f)).read_text())["status"] == "suppressed"


def test_wrong_projection_and_altered_staged_artifact_are_refused(tmp_path, refs, monkeypatch):
    a, f = fixture(tmp_path, refs, "filed")
    real = run.run_admitted_read

    def tamper(*args, **kwargs):
        paths = real(*args, **kwargs)
        (staged,) = (tmp_path / "audit").rglob("scorecard.json")
        staged.write_text("unexpected")
        return paths

    monkeypatch.setattr(run, "run_admitted_read", tamper)
    with pytest.raises(ValueError, match="changed"):
        develop(refs, (a, f))
    assert not (tmp_path / "output/fixture").exists()
    assert '"promotion_failed"' in (tmp_path / "audit/fixture.jsonl").read_text()


def test_development_cli_executes_fixture_and_redacts_refusal(tmp_path, refs, monkeypatch, capsys):
    a, f = fixture(tmp_path, refs, "adjudicated")
    args = [
        "develop",
        "--config",
        str(CONFIG),
        "--track",
        "adjudicated",
        "--run-id",
        "fixture",
        "--operator",
        "test",
        "--source",
        a["source_root"],
        "--out",
        a["output_root"],
    ]
    for name, record in [("admission", a), ("freeze", f)]:
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(record))
        args.extend(["--" + name, str(path)])
    for name in ("structure", "descriptions", "index", "roles"):
        args.extend(["--" + name, str(tmp_path / name)])
    monkeypatch.setattr(cli, "load_candidates", lambda *args: refs.manifest)
    monkeypatch.setattr(cli, "fit_references", lambda *args, **kwargs: refs)
    assert cli.main(args) == 0
    receipt_path = Path(capsys.readouterr().out.strip())
    assert json.loads(receipt_path.read_text())["label"] == "adjudicated_acceptable_codes"
    assert cli.main(args) == 1
    failure = capsys.readouterr()
    assert "FileExistsError" in failure.err and WORDING not in failure.err


def test_filed_fallback_is_descriptive_and_native_conflicts_survive(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    source = Path(a["source_root"])
    codes = pl.read_parquet(source / LABEL, columns=a["projection"][LABEL]).with_columns(
        pl.when(pl.col("company_fallback")).then(pl.lit(A)).otherwise(pl.col("code")).alias("code")
    )
    assign_member((a, f), LABEL, codes)
    result = json.loads(develop(refs, (a, f)).read_text())
    (row,) = [
        r
        for r in result["rows"]
        if r["metric"] == "display_hit" and r["arm"] == "bm25" and r["weighting"] == "pair"
    ]
    assert row["numerator"] == 1
    audit = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])
    assert audit["filed_flags"]["conflict"]["true"] == 1
    assert audit["filed_flags"]["company_fallback"]["true"] == 1
    assert audit["filed_flags"]["exact_copy"]["true"] == 1


def test_preflight_rejects_unapproved_index_or_wrong_manifest(tmp_path, refs):
    from dataclasses import replace

    bad = refs.manifest.fields.head(1).with_columns(
        pl.lit("index").alias("field"), pl.lit("validation").alias("role")
    )
    wrong = replace(refs.manifest, fields=bad)
    with pytest.raises(ValueError, match="Index role"):
        run.run_preflight(wrong, refs, out=tmp_path / "reserved")
    with pytest.raises(ValueError, match="identities"):
        run.run_preflight(replace(refs.manifest, digest="f" * 64), refs, out=tmp_path / "mismatch")
    assert not list(tmp_path.iterdir())


def test_projected_physical_field_map_and_row_filters(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    source = Path(a["source_root"])
    pairs = pl.read_parquet(source / PAIR, columns=a["projection"][PAIR]).rename(
        {"description": "native_repr"}
    )
    change = pairs.head(1).with_columns(pl.lit("sealed").alias("partition"))
    assign_member((a, f), PAIR, pl.concat([pairs, change]))
    a["column_map"] = {PAIR: {key: ("description" if key == "native_repr" else key) for key in pairs.columns}}
    f["admission_digest"] = metadata_digest(a)
    assert json.loads(develop(refs, (a, f)).read_text())["label"] == "filed_agreement"


def test_missing_approved_column_or_mutated_release_refuses_without_output(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    a["projection"][PAIR].remove("exact_copy")
    f["admission_digest"] = metadata_digest(a)
    with pytest.raises(ValueError, match="projection"):
        develop(refs, (a, f))
    log = (tmp_path / "audit/fixture.jsonl").read_text()
    assert '"refused"' in log and '"opening"' not in log
    assert not list((tmp_path / "output").iterdir())


def test_private_interval_output_binds_frozen_plan_and_realized_dependence(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    src = Path(a["source_root"])
    pairs = pl.read_parquet(src / PAIR, columns=a["projection"][PAIR]).with_columns(
        pl.col("case_id").alias("cluster_id"), pl.lit("cluster").alias("design_method")
    )
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"] | {
        "metrics": ["mrr"],
        "weightings": ["pair"],
    }
    f["uncertainty"] = "paired_intervals"
    a["interval_plan"] = f["interval_plan"] = {"comparator": "bm25", "replicates": 10000, "seed": 73}
    assign_member((a, f), PAIR, pairs)
    path = develop(refs, (a, f))
    it = json.loads((path.parent / "intervals.json").read_text())
    assert {row["arm"] for row in it["rows"]} == ARMS - {"bm25"}
    assert all(
        row["comparator"] == "bm25"
        and row["cluster_count"] == row["paired_count"] == 2
        and row["replicates"] == 10000
        and row["seed"] == 73
        for row in it["rows"]
    )
    assert all(key not in json.dumps(it) for key in KEYS)
    audit = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])
    assert audit["run_digest"] == metadata_digest(
        {
            "run_id": "fixture",
            "admission_digest": f["admission_digest"],
            "freeze_digest": metadata_digest(f),
            "reference_digest": refs.digest,
            "artifacts": audit["artifacts"],
        }
    )


def test_checkpoint_written_before_gate_success_and_durable_within_audit_workspace(
    tmp_path, refs, monkeypatch
):
    rec = fixture(tmp_path, refs, "filed")
    gate = run.run_admitted_read

    def observe(*args, **kwargs):
        destinations = gate(*args, **kwargs)
        (recovery,) = (tmp_path / "audit").rglob("recovery.json")
        journal = json.loads(recovery.read_text())
        assert journal["artifacts"]["scorecard.json"] == pin(recovery.parent / "artifacts/scorecard.json")
        assert journal["freeze_digest"] == metadata_digest(rec[1])
        assert not destinations[0].exists()
        return destinations

    monkeypatch.setattr(run, "run_admitted_read", observe)
    assert develop(refs, rec).is_file()


@pytest.mark.parametrize(
    "field", ["scoring", "tie_rule", "strata", "thresholds", "uncertainty", "decision", "output_terms"]
)
def test_refuse_unimplemented_freeze_procedure_before_opening(tmp_path, refs, field):
    a, f = fixture(tmp_path, refs, "filed")
    f[field] = "different procedure"
    with pytest.raises(ValueError, match="procedure"):
        develop(refs, (a, f))
    assert '"opening"' not in (tmp_path / "audit/fixture.jsonl").read_text()


def test_linked_comparison_uses_same_cases_for_both_label_sets(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "adjudicated")
    a["scopes"] += ["R-ADJ-LINK", "R-FILED-DEV"]
    f["uses"] = ["linked_filed"]
    a["linked_filed_assignment"] = "fixture assignment for linked validated pairs"
    f["linked_keys"] = [KEYS[0]]
    a["linked_keys_digest"] = f["linked_keys_digest"] = metadata_digest({"case_ids": f["linked_keys"]})
    a["allowed_outputs"].append("linked-filed.json")
    a["output_policy"]["linked-filed.json"] = a["output_policy"]["scorecard.json"] | {"weightings": ["pair"]}
    linked = pl.DataFrame(
        {
            "case_id": [KEYS[0]],
            "partition": ["validation"],
            "code": [B],
            "source_year": [2023],
            "edition": [2022],
            "headline_eligible": [True],
            "company_fallback": [False],
        }
    )
    assign_member((a, f), "linked-filed.parquet", linked)
    linked_assignment(a, f, "linked-filed.parquet")
    path = develop(refs, (a, f))
    report = json.loads((path.parent / "linked-filed.json").read_text())

    def first_hit(rows):
        return next(
            (r["estimate"], r["denominator"])
            for r in rows
            if r["arm"] == "bm25" and r["metric"] == "display_hit"
        )

    assert first_hit(report["rows"]) == (0, 1)
    assert first_hit(report["adjudicated_rows"]) == (1, 1)
    assert all(row["track"] == "adjudicated" for row in report["adjudicated_rows"])


def test_linked_role_receipt_binds_member_pin_before_source_opening(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "adjudicated")
    name = "linked-filed.parquet"
    a["scopes"] += ["R-ADJ-LINK", "R-FILED-DEV"]
    f["uses"] = ["linked_filed"]
    f["linked_keys"] = [KEYS[0]]
    a["linked_keys_digest"] = f["linked_keys_digest"] = metadata_digest({"case_ids": f["linked_keys"]})
    a["allowed_outputs"].append("linked-filed.json")
    a["output_policy"]["linked-filed.json"] = a["output_policy"]["scorecard.json"]
    linked = pl.DataFrame(
        {
            "case_id": [KEYS[0]],
            "partition": ["validation"],
            "code": [A],
            "source_year": [2024],
            "edition": [2022],
            "headline_eligible": [True],
            "company_fallback": [False],
        }
    )
    assign_member((a, f), name, linked)
    linked_assignment(a, f, name)
    a["linked_filed_assignment"]["member_digest"] = "d" * 64
    f["admission_digest"] = metadata_digest(a)
    with pytest.raises(ValueError, match="linked filed assignment"):
        develop(refs, (a, f))
    assert '"opening"' not in (tmp_path / "audit/fixture.jsonl").read_text()


@pytest.mark.parametrize("small", ["arm", "comparator", "cluster"])
def test_interval_requires_contributors_on_each_side(tmp_path, refs, small):
    # An arm can accept a different subset from its comparator under the same threshold workload.
    keys = [f"case-{n}" for n in range(4)]
    rows = pl.DataFrame(
        {
            "case_id": keys,
            "description": ["beans"] * 4,
            "judgment": ["leaf"] * 4,
            "leaves": [[A]] * 4,
            "ancestor": [None] * 4,
            "phrase_id": keys,
            "cluster_id": ["same", "same", "c", "d"] if small == "cluster" else [None] * 4,
            "design_method": ["cluster"] * 4,
            "inclusion_probability": [0.1] * 4,
        }
    )
    batch = refs.rank(rows.select("case_id", "description"))
    allowed = {"case-0", "case-1"} if small == "cluster" else {"case-0"}
    limiting_arm = "bm25" if small == "comparator" else "fusion"
    actions = [
        (k, arm, "display" if arm != limiting_arm or k in allowed else "refer", None)
        for k in keys
        for arm in ARMS
    ]
    panel = run.score_panel(
        batch,
        rows,
        refs.manifest,
        track="adjudicated",
        input_depth=2,
        display_depth=1,
        actions=pl.DataFrame(
            actions,
            orient="row",
            schema=dict.fromkeys(["case_id", "arm", "action", "broader_code"], pl.String),
        ),
    )
    report = run._interval_artifact(
        panel,
        rows,
        {
            "metrics": ["accepted_error"],
            "groups": ["all"],
            "weightings": ["population"],
            "minimum_cell_size": 2,
        },
        "adjudicated",
        {"input_depth": 2, "display_depth": 1},
        {"comparator": "bm25", "replicates": 10000, "seed": 7},
        "frozen",
    )
    assert report == {"track": "adjudicated", "label": "adjudicated_acceptable_codes", "status": "suppressed"}


def test_output_directory_sync_rolls_back_before_logging_failure(tmp_path, refs, monkeypatch):
    rec = fixture(tmp_path, refs, "filed")
    root = tmp_path / "output"
    sync = run._sync_dir
    saw_rename = []

    def fail_once(path):
        if path == root and not saw_rename:
            saw_rename.append((root / "fixture/scorecard.json").is_file())
            raise OSError("fixture sync failure")
        sync(path)

    monkeypatch.setattr(run, "_sync_dir", fail_once)
    with pytest.raises(OSError):
        develop(refs, rec)
    assert saw_rename == [True] and not (root / "fixture").exists()
    events = [json.loads(s) for s in (tmp_path / "audit/fixture.jsonl").read_text().splitlines()]
    assert events[-2]["status"] == "promotion_intent" and events[-1]["status"] == "promotion_failed"


def test_final_receipt_failure_preserves_verified_publication_evidence(tmp_path, refs, monkeypatch):
    rec = fixture(tmp_path, refs, "filed")
    append = run._append_event

    def fail(log, status, **values):
        if status == "promoted":
            raise OSError("fixture audit failure")
        return append(log, status, **values)

    monkeypatch.setattr(run, "_append_event", fail)
    with pytest.raises(OSError):
        develop(refs, rec)
    events = [json.loads(s) for s in (tmp_path / "audit/fixture.jsonl").read_text().splitlines()]
    assert [e["status"] for e in events[-2:]] == ["promotion_intent", "promotion_recovery_required"]
    assert events[-2]["artifacts"] == {"scorecard.json": pin(tmp_path / "output/fixture/scorecard.json")}
    assert events[-2]["freeze_digest"] == metadata_digest(rec[1])
    assert len(list((tmp_path / "audit").rglob("recovery.json"))) == 1
    with pytest.raises(FileExistsError):
        develop(refs, rec)


def test_mismatched_calibrated_comparator_withholds_interval_only(tmp_path, refs):
    a, f, _keys = comparison_fixture(tmp_path, refs, True)
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"]
    a["interval_plan"] = f["interval_plan"] = {"comparator": "fusion", "replicates": 10000, "seed": 5}
    f["uncertainty"] = "paired_intervals"
    f["admission_digest"] = metadata_digest(a)
    path = develop(refs, (a, f))
    assert json.loads(path.read_text())["comparison_status"] == "frozen"
    assert json.loads((path.parent / "intervals.json").read_text()) == {
        "status": "withheld",
        "reason": "frozen_comparator_mismatch",
        "track": "adjudicated",
    }


@pytest.mark.parametrize("basis", [True, False])
def test_calibrated_action_counts_use_estimation_judgments_only(tmp_path, refs, basis):
    a, f, _keys = comparison_fixture(tmp_path, refs, basis)
    name = "judged.parquet"
    df = pl.read_parquet(Path(a["source_root"]) / name).with_columns(
        pl.when(pl.col("case_id") == "study-private-4")
        .then(pl.lit("ancestor"))
        .otherwise(pl.col("judgment"))
        .alias("judgment"),
        pl.when(pl.col("case_id") == "study-private-4")
        .then(pl.lit([]).cast(pl.List(pl.String)))
        .otherwise(pl.col("leaves"))
        .alias("leaves"),
        pl.when(pl.col("case_id") == "study-private-4")
        .then(pl.lit("11"))
        .otherwise(pl.col("ancestor"))
        .alias("ancestor"),
    )
    # Each estimation cluster contributes a leaf, including the cluster with the ancestor packet.
    df = df.with_columns(pl.col("cluster_id").replace("study-private-4", "study-private-3"))
    f["comparison"]["estimation_groups_digest"] = metadata_digest(
        {
            "groups": df.filter(pl.col("split") == "estimation")
            .select("case_id", "cluster_id")
            .sort("case_id")
            .rows()
        }
    )
    f["judgments_digest"] = metadata_digest({"judgments": df.select(FIELDS).to_dicts()})
    f["comparison"]["operating_point"]["max_accepted_error"] = 0.5
    action_names = ["action_display", "action_refer", "action_broader", "action_clarify", "broader_agreement"]
    a["output_policy"]["scorecard.json"].update(
        metrics=["missing_rank", *action_names], groups=["judgment=ancestor"], weightings=["pair"]
    )
    assign_member((a, f), name, df)
    report = json.loads(develop(refs, (a, f)).read_text())
    cells = {r["metric"]: r for r in report["rows"] if r["arm"] == "bm25"}
    if basis:
        assert report["comparison_status"] == "frozen" and set(action_names) <= cells.keys()
        assert all(cells[m]["denominator"] == 1 for m in action_names)
        assert [cells[m]["numerator"] for m in action_names] == [1.0, 0.0, 0.0, 0.0, 0.0]
    else:
        assert report["comparison_status"] == "pending" and set(cells) == {"missing_rank"}


@pytest.mark.parametrize(
    "key,reason",
    [("minimum_gain_pp", "missing_minimum_gain"), ("max_accepted_error", "invalid_accepted_error_limit")],
)
def test_incomplete_owner_settings_keep_authorized_diagnostics(tmp_path, refs, key, reason):
    a, f, _keys = comparison_fixture(tmp_path, refs, True)
    f["comparison"]["operating_point"][key] = None
    f["admission_digest"] = metadata_digest(a)
    result = json.loads(develop(refs, (a, f)).read_text())
    assert result["comparison_status"] == "pending" and any(
        r["metric"] == "display_hit" for r in result["rows"]
    )
    event = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])
    assert reason in event["comparison"]["pending_reasons"]


def test_unavailable_weighting_marks_private_aggregate_partial(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    a["output_policy"]["scorecard.json"]["weightings"] = ["pair", "population"]
    f["admission_digest"] = metadata_digest(a)
    result = json.loads(develop(refs, (a, f)).read_text())
    assert result["status"] == "partial" and {r["weighting"] for r in result["rows"]} == {"pair"}


def test_conditional_metric_complement_within_group_is_suppressed(tmp_path, refs):
    a, f, _ = comparison_fixture(tmp_path, refs, False)
    name = "judged.parquet"
    table = pl.read_parquet(Path(a["source_root"]) / name)
    table = table.with_columns(
        pl.when(pl.col("case_id") == "study-private-4")
        .then(pl.lit("insufficient"))
        .otherwise(pl.col("judgment"))
        .alias("judgment"),
        pl.when(pl.col("case_id") == "study-private-4")
        .then(pl.lit([]).cast(pl.List(pl.String)))
        .otherwise(pl.col("leaves"))
        .alias("leaves"),
    )
    f["judgments_digest"] = metadata_digest({"judgments": table.select(FIELDS).to_dicts()})
    a["output_policy"]["scorecard.json"].update(metrics=["missing_rank", "input_hit"], minimum_cell_size=2)
    assign_member((a, f), name, table)
    assert json.loads(develop(refs, (a, f)).read_text())["status"] == "suppressed"


def test_failed_rollback_retains_intent_after_output_became_visible(tmp_path, refs, monkeypatch):
    rec = fixture(tmp_path, refs, "filed")
    root = tmp_path / "output"
    sync, rename = run._sync_dir, run.os.rename

    def sync_except_root(path):
        if path == root:
            raise OSError("fixture root sync")
        return sync(path)

    def refuse_rollback(src, dst):
        if src == root / "fixture":
            raise OSError("fixture rollback")
        return rename(src, dst)

    monkeypatch.setattr(run, "_sync_dir", sync_except_root)
    monkeypatch.setattr(run.os, "rename", refuse_rollback)
    with pytest.raises(OSError):
        develop(refs, rec)
    events = [json.loads(s) for s in (tmp_path / "audit/fixture.jsonl").read_text().splitlines()]
    assert events[-1]["status"] == "promotion_recovery_required" and events[-1]["phase"] == "rollback"
    assert events[-2]["artifacts"] == {"scorecard.json": pin(root / "fixture/scorecard.json")}
    assert len(list((tmp_path / "audit").rglob("recovery.json"))) == 1


def test_public_interval_requires_verified_dependence_coverage(tmp_path, refs):
    a, f = fixture(tmp_path, refs, "filed")
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"] | {
        "metrics": ["mrr"],
        "weightings": ["pair"],
    }
    a["interval_plan"] = f["interval_plan"] = {"comparator": "bm25", "replicates": 10000, "seed": 3}
    f["uncertainty"] = "paired_intervals"
    f["uses"] = ["publication"]
    a["public_outputs"] = f["public_outputs"] = ["intervals.json"]
    f["admission_digest"] = metadata_digest(a)
    path = develop(refs, (a, f))
    assert json.loads((path.parent / "intervals.json").read_text()) == {
        "track": "filed",
        "label": "filed_agreement",
        "status": "suppressed",
    }


def test_diagnostic_with_held_operating_metrics_marks_output_partial(tmp_path, refs):
    a, f, _ = comparison_fixture(tmp_path, refs, False)
    a["output_policy"]["scorecard.json"].update(metrics=["input_hit", "action_display"], weightings=["pair"])
    f["admission_digest"] = metadata_digest(a)
    result = json.loads(develop(refs, (a, f)).read_text())
    assert result["status"] == "partial" and {r["metric"] for r in result["rows"]} == {"input_hit"}


@pytest.mark.parametrize(
    "count,comparator,arm,counts,suppress",
    [
        (5, (0, 1, 2), (1, 2, 3), (5, 3, 3, 4), True),
        (5, (0, 1), (2, 3), (5, 2, 2, 4), True),
        (6, (0, 1, 2), (1, 2, 3), (6, 3, 3, 4), True),
        (7, (0, 1, 2, 3), (2, 3, 4), (7, 3, 4, 5), True),
        (7, (2, 3, 4), (0, 1, 2, 3), (7, 4, 3, 5), True),
        (7, (0, 1, 2), (2, 3, 4), (7, 3, 3, 5), True),
        (8, (0, 1, 2, 3), (2, 3, 4, 5), (8, 4, 4, 6), False),
    ],
    ids=["five-overlap", "neither", "six-overlap", "arm-only", "comparator-only", "both", "all-adequate"],
)
def test_interval_withholds_small_complement_of_paired_union(refs, count, comparator, arm, counts, suppress):
    keys = [f"test-{n}" for n in range(count)]
    cases = pl.DataFrame(
        {
            "case_id": keys,
            "description": ["beans"] * count,
            "judgment": ["leaf"] * count,
            "leaves": [[A]] * count,
            "ancestor": [None] * count,
            "phrase_id": keys,
            "cluster_id": keys,
            "design_method": ["cluster"] * count,
        }
    )
    batch = refs.rank(cases.select("case_id", "description"))
    display = {name: {keys[n] for n in arm} for name in ARMS}
    display["bm25"] = {keys[n] for n in comparator}
    actions = pl.DataFrame(
        [(key, arm, "display" if key in display[arm] else "refer", None) for key in keys for arm in ARMS],
        orient="row",
        schema=dict.fromkeys(["case_id", "arm", "action", "broader_code"], pl.String),
    )
    depths = {"input_depth": 2, "display_depth": 1}
    panel = run.score_panel(batch, cases, refs.manifest, track="adjudicated", actions=actions, **depths)
    plan = {"comparator": "bm25", "replicates": 10000, "seed": 7}
    contrasts = run.paired_intervals(
        panel, cluster_by_case=cases.select("case_id", "cluster_id", "design_method"), **plan
    )
    conditional = contrasts.filter((pl.col("metric") == "accepted_error") & (pl.col("group") == "all"))
    assert conditional.select(
        "group_count", "arm_count", "comparator_count", "paired_count"
    ).unique().rows() == [counts]
    policy = {
        "metrics": ["accepted_error", "action_display"],
        "groups": ["all"],
        "weightings": ["pair"],
        "minimum_cell_size": 2,
    }
    report = run._interval_artifact(panel, cases, policy, "adjudicated", depths, plan, "frozen", public=True)
    if suppress:
        assert report == {
            "status": "suppressed",
            "label": "adjudicated_acceptable_codes",
            "track": "adjudicated",
        }
    else:
        assert report["status"] == "complete" and len(report["rows"]) == 6


@pytest.mark.parametrize("remove", ["design_method", "replicate_weights"])
def test_short_resampling_plan_requires_both_producer_columns_before_opening(
    tmp_path, refs, remove, monkeypatch
):
    a, f, _keys = comparison_fixture(tmp_path, refs, True)
    name = "judged.parquet"
    source = Path(a["source_root"]) / name
    projected = (
        pl.read_parquet(source).with_columns(pl.lit([2.0, 2.0]).alias("replicate_weights")).drop(remove)
    )
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"]
    a["interval_plan"] = f["interval_plan"] = {"comparator": "bm25", "seed": 73, "replicates": 2}
    f["uncertainty"] = "paired_intervals"
    assign_member((a, f), name, projected)
    monkeypatch.setattr(run, "run_admitted_read", lambda *args, **kwargs: pytest.fail("unexpected opening"))
    with pytest.raises(ValueError, match="10,000"):
        develop(refs, (a, f))
    assert '"opening"' not in (tmp_path / "audit/fixture.jsonl").read_text()


def test_guardrail_failure_keeps_calibrated_estimation_actions(tmp_path, refs):
    a, f, keys = comparison_fixture(tmp_path, refs, True)
    name = "judged.parquet"
    source = Path(a["source_root"]) / name
    projected = pl.read_parquet(source).with_columns(pl.lit([B]).alias("leaves"))
    f["judgments_digest"] = metadata_digest({"judgments": projected.select(FIELDS).to_dicts()})
    a["output_policy"]["scorecard.json"].update(
        metrics=["action_display", "accepted_error", "end_to_end_display_hit"], weightings=["pair"]
    )
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"]
    a["interval_plan"] = f["interval_plan"] = {"comparator": "bm25", "seed": 73, "replicates": 10000}
    f["uncertainty"] = "paired_intervals"
    assign_member((a, f), name, projected)
    path = develop(refs, (a, f))
    report = json.loads(path.read_text())
    rule = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])["comparison"]
    assert rule["pending_reasons"] == ["no_eligible_comparator"] and rule["comparator"] is None
    assert report["status"] == "complete" and report["comparison_status"] == "pending"
    assert rule["interval"]["seed"] == 73
    cells = {r["metric"]: (r["numerator"], r["denominator"]) for r in report["rows"] if r["arm"] == "bm25"}
    assert cells == {"action_display": (3, 3), "accepted_error": (3, 3), "end_to_end_display_hit": (0, 3)}
    assert len(keys) == 5


def test_short_producer_draw_plan_accepts_verified_mapped_design(tmp_path, refs):
    a, f, _keys = comparison_fixture(tmp_path, refs, True)
    name = "judged.parquet"
    table = (
        pl.read_parquet(Path(a["source_root"]) / name)
        .with_columns(
            pl.lit("bootstrap_replicate_weights").alias("producer_method"),
            pl.lit([2.0, 2.0]).alias("producer_draws"),
        )
        .drop("design_method")
    )
    a["allowed_outputs"].append("intervals.json")
    a["output_policy"]["intervals.json"] = a["output_policy"]["scorecard.json"] | {
        "weightings": ["population"]
    }
    f["uncertainty"] = "paired_intervals"
    a["interval_plan"] = f["interval_plan"] = {"comparator": "bm25", "seed": 73, "replicates": 2}
    a["column_map"] = {
        name: {
            key: {"producer_method": "design_method", "producer_draws": "replicate_weights"}.get(key, key)
            for key in table.columns
        }
    }
    assign_member((a, f), name, table)
    path = develop(refs, (a, f))
    report = json.loads((path.parent / "intervals.json").read_text())
    assert report["status"] == "complete" and report["comparison_status"] == "frozen"
    assert all(row["replicates"] == row["defined_replicates"] == 2 for row in report["rows"])


def test_undefined_primary_draws_keep_admitted_estimation_point_scores(tmp_path, refs):
    a, f, keys = comparison_fixture(tmp_path, refs, True)
    name = "judged.parquet"
    last = pl.col("case_id") == keys[-1]
    frame = pl.read_parquet(Path(a["source_root"]) / name).with_columns(
        pl.when(last).then(pl.lit("insufficient")).otherwise(pl.col("judgment")).alias("judgment"),
        pl.when(last).then(pl.lit([]).cast(pl.List(pl.String))).otherwise(pl.col("leaves")).alias("leaves"),
    )
    f["judgments_digest"] = metadata_digest({"judgments": frame.select(FIELDS).to_dicts()})
    f["comparison"]["operating_point"]["max_accepted_error"] = 0.5
    a["output_policy"]["scorecard.json"].update(
        metrics=["action_display", "end_to_end_display_hit"], weightings=["pair"]
    )
    assign_member((a, f), name, frame)
    report = json.loads(develop(refs, (a, f)).read_text())
    rule = json.loads((tmp_path / "audit/fixture.jsonl").read_text().splitlines()[-1])["comparison"]
    assert (
        rule["pending_reasons"] == ["undefined_primary_replicate_denominator"] and rule["comparator"] is None
    )
    assert rule["primary_zero_weight_replicates"] > 0
    assert report["comparison_status"] == "pending"
    cells = {r["metric"]: (r["numerator"], r["denominator"]) for r in report["rows"] if r["arm"] == "bm25"}
    assert cells == {"action_display": (3, 3), "end_to_end_display_hit": (2, 2)}
