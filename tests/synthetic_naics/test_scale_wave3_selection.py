"""Selection and counts-only promotion against fictional candidates and evidence."""

from copy import deepcopy
from types import SimpleNamespace

import polars as pl
import pytest
from test_scale_release import example, frames

from labor_market_embeddings.synthetic_naics import scale_release as release
from labor_market_embeddings.synthetic_naics import scale_wave3 as w3
from labor_market_embeddings.synthetic_naics.cli import _hash
from labor_market_embeddings.synthetic_naics.scale_review import ReviewHistory


def selection_fixture(tmp_path, monkeypatch):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave3_selection as selection,
    )

    carried = "110001"
    screens, audits, labels = [], [], []
    for code in (carried, *w3.TARGETS):
        rows = [example(code, s) for s in range(1, 26)]
        # Only the first boundary can resolve the two historical misses.
        for row in rows[23:]:
            row["alternative_code"] = "888888"
        screened, judged, audit = frames(rows)
        screens.append(screened)
        labels.append(judged)
        audits.append(audit)
    fresh_screen = pl.concat(screens[1:]).with_columns(
        pl.lit("wave3_fresh").alias("origin"), pl.lit(1).alias("round")
    )
    child = ReviewHistory(
        judged=pl.concat(labels[1:]).with_columns(
            pl.lit(1).alias("sequence"),
            pl.lit(1).alias("generated_sequence"),
            pl.lit(0).alias("dispatch_review_sequence"),
        ),
        activities=pl.concat(audits[1:]),
        qualifications=[
            {
                "secondary_reviews": 8,
                "disagreements": 0,
                "adjudications": 0,
                "new_primary_reviews": 50,
            }
        ],
        evidence=[("qualifications/child/receipt.json", "a" * 64)],
    )
    misses, miss_judged, _ = frames(
        [example(w3.TARGETS[0], s, suffix="-old") for s in (1, 2)]
    )
    misses = misses.with_columns(pl.lit(False).alias("active"))
    miss_judged = miss_judged.with_columns(
        pl.lit("different_code").alias("outcome"),
        pl.lit("999999").alias("assigned_code"),
    )
    prior = pl.concat([screens[0], misses]).with_columns(
        pl.lit("parent").alias("origin")
    )
    full = pl.concat([prior, fresh_screen], how="diagonal_relaxed")
    stop = {
        "wave_rates": {str(w): {"passes": True} for w in (1, 2, 3)},
        "first_round": {"eligible": 2},
        "decision": "stop",
        "exhausted_semantic_codes": list(w3.TARGETS),
    }
    parent = ReviewHistory(
        judged=pl.concat([labels[0], miss_judged]),
        activities=audits[0],
        sequences={"stop": 2},
        qualifications=[stop],
        evidence=[("qualifications/stop/receipt.json", "b" * 64)],
    )
    source = tmp_path / "releases" / "frozen"
    source.mkdir(parents=True)
    baseline = release.select_corpus(
        screens[0], labels[0], audits[0], pl.DataFrame({"code": [carried]})
    )
    baseline.write_parquet(source / "corpus.parquet")
    pins = {
        "release_id": "frozen",
        "corpus_sha256": _hash((source / "corpus.parquet").read_bytes()),
        "stop_sha256": "b" * 64,
        "manifest_sha256": "f" * 64,
        "comparison_sha256": "c" * 64,
    }
    ledger = SimpleNamespace(
        parent_history=parent,
        design={code: {"activities": {"a": {}, "b": {}}} for code in w3.TARGETS},
        parent=SimpleNamespace(
            root=tmp_path,
            opening=SimpleNamespace(
                check_coverage=lambda *args: None, fresh_reviews=set()
            ),
        ),
        read_full_screen=lambda: full,
        read_screen=lambda *args: (fresh_screen, "s" * 64),
        read_screen_receipt=lambda *args: (
            {"files": {"screened.jsonl": _hash(fresh_screen.write_ndjson().encode())}},
            "b" * 64,
        ),
        manifest=pl.DataFrame(
            {"code": [carried, *w3.TARGETS, "120000"], "wave": [1, 3, 3, 4]}
        ),
        policy={"parent": pins},
    )
    monkeypatch.setattr(
        selection, "read_review_history", lambda ledger, require_latest: child
    )
    return selection, ledger


def test_selected_witnesses_and_all_review_denominators_survive(tmp_path, monkeypatch):
    selection, ledger = selection_fixture(tmp_path, monkeypatch)
    proposed, report, history = selection.build_selection(ledger, None)
    assert report["precomparison_pass"]
    assert proposed.height == 75
    assert report["overall"]["reviewed"] == 50
    assert sum(r["generated"] for r in report["cohort_counts_by_code_format"]) == 50
    assert sum(r["admitted"] for r in report["cohort_counts_by_code_format"]) == 50
    assert history.judged.height == 77
    assert history.qualifications[:-1] == ledger.parent_history.qualifications
    assert report["recurring_pairs"][0]["status"] == "resolved"
    survivor_wire = release.candidate_bytes(
        proposed.filter(pl.col("example_id") != w3.TARGETS[0] + "-23")
    )
    survivors, failed, _ = selection.build_selection(ledger, survivor_wire)
    assert survivors.height == 74 and failed["activity_pass"] and failed["exact_pass"]
    assert not failed["precomparison_pass"] and not failed["confusion_pass"]
    assert failed["overall"] == report["overall"]


def test_no_replacement_or_reuse_of_removed_activity(tmp_path, monkeypatch):
    selection, ledger = selection_fixture(tmp_path, monkeypatch)
    proposed, _, _ = selection.build_selection(ledger, None)
    only_one = proposed.filter(
        (pl.col("code") != w3.TARGETS[1])
        | (pl.col("activity_id") != "b")
        | (pl.col("slot") == 2)
    )
    surviving, report, _ = selection.build_selection(
        ledger, release.candidate_bytes(only_one)
    )
    assert set(surviving["example_id"]) == set(only_one["example_id"])
    assert not report["activity_pass"] and not report["precomparison_pass"]
    carried = proposed.filter(
        (pl.col("code") != "110001") | (pl.col("activity_id") == "a")
    )
    _, report, _ = selection.build_selection(ledger, release.candidate_bytes(carried))
    assert not report["activity_coverage"]["110001"]["passes"]
    edited = proposed.with_columns(pl.lit("edited fictional text").alias("description"))
    with pytest.raises(ValueError, match="subset"):
        selection.build_selection(ledger, release.candidate_bytes(edited))


def test_remediation_counts_differ_from_matching_queries_and_bind_both_wires():
    from labor_market_embeddings.synthetic_naics import (
        scale_wave3_selection as selection,
    )

    candidates = pl.DataFrame([example("110001", s) for s in range(1, 5)])
    proposed = release.candidate_bytes(candidates)
    survivors = release.candidate_bytes(candidates[:1])
    evidence = {
        "schema_version": 1,
        "historical_comparison_sha256": "a" * 64,
        "proposed_candidate_sha256": _hash(proposed),
        "surviving_candidate_sha256": _hash(survivors),
        "proposed_count": 4,
        "surviving_count": 1,
        "excluded_synthetic_rows": 3,
        "net_quota_change": -3,
        "matched_queries": {"validation": 2, "test": 0},
    }
    selection._validate_remediation(evidence, candidates, candidates[:1], "a" * 64)
    for key, value in (
        ("excluded_synthetic_rows", 2),
        ("surviving_count", True),
        ("matched_queries", {"test": 1}),
        ("proposed_candidate_sha256", "0" * 64),
        ("samples", ["fictional"]),
    ):
        with pytest.raises(ValueError, match="remediation"):
            selection._validate_remediation(
                deepcopy(evidence) | {key: value}, candidates, candidates[:1], "a" * 64
            )


def test_exact_contributors_counts_queries_independently_of_rows_across_chunks():
    from labor_market_embeddings.synthetic_naics import (
        scale_wave3_selection as selection,
    )

    descriptions = [
        "Sells Red kites here",
        "red kite shop",
        "Red KITE repair",
        "red kiteboard",
    ]
    queries = {
        "validation": ["RED   kite", "red kite"],
        "test": ["kite repair", "repair"],
    }
    normalize = lambda value: " ".join(value.lower().split())
    for size in (1, 2, 5):
        flags, counts = selection.exact_contributors(
            descriptions, queries, normalize, chunk_size=size
        )
        assert flags == [False, True, True, False]
        assert counts == {"validation": 2, "test": 2}
    with pytest.raises(ValueError, match="empty"):
        selection.exact_contributors(descriptions, {"test": [" "]}, normalize)


def test_replay_binds_both_selections_and_counts_and_blocks_lost_witness(
    tmp_path, monkeypatch
):
    import json
    from contextlib import nullcontext
    from types import MethodType

    from test_scale_release import checked

    from labor_market_embeddings.synthetic_naics.cli import _json
    from labor_market_embeddings.synthetic_naics.scale_ledger import ScaleLedger

    selection, ledger = selection_fixture(tmp_path, monkeypatch)
    ledger.root = tmp_path / "checkpoint" / "cohort"
    ledger.root.mkdir(parents=True)
    ledger.prepare_sha256 = "e" * 64
    ledger._publication_lock = nullcontext
    ledger._publish_node = MethodType(ScaleLedger._publish_node, ledger)
    ledger.read_screen_receipt = lambda *args: (
        {
            "files": {
                "screened.jsonl": _hash(
                    ledger.read_screen(3, 1)[0].write_ndjson().encode()
                )
            },
            "parents": {"requests/cohort": "d" * 64},
            "review_evidence": {"audit": "a" * 64},
            "full_screen_sha256": "f" * 64,
        },
        "b" * 64,
    )
    ledger.policy["preflight_sha256"] = {"audit": "a" * 64}
    monkeypatch.setattr(w3, "verify_fingerprints", lambda ledger: None)
    pinned = ledger.policy["parent"]
    hist_dir = ledger.root.parent / "operator" / "historical"
    hist_dir.mkdir(parents=True)
    prior = pl.read_parquet(
        ledger.parent.root / "releases" / "frozen" / "corpus.parquet"
    )
    historical = checked(release.comparison_template(prior, "3" * 64))
    historical["augmented"]["status"] = "issue"
    historical["augmented"]["match_counts"]["validation"]["exact"] = 2
    pinned.update(
        comparison_sha256=_hash(_json(historical)),
        assembly_sha256="3" * 64,
        assembly_receipt_sha256="4" * 64,
    )
    reproduction = {
        **historical,
        "assembly_receipt_sha256": pinned["assembly_receipt_sha256"],
        "comparison_receipt_sha256": pinned["comparison_sha256"],
        "corpus_sha256": pinned["corpus_sha256"],
        "synthetic_contributing_rows": 2,
    }
    (hist_dir / "reproduction.json").write_bytes(_json(reproduction))
    monkeypatch.setattr(w3, "HISTORICAL_SHA256", _hash(_json(reproduction)))
    proposal = selection.publish_proposed(ledger)
    assert {p.name for p in proposal.iterdir()} == {"receipt.json"}
    with selection.staged_proposal(ledger) as staged:
        assert staged.stat().st_mode & 0o777 == 0o600
        assert staged.parent.stat().st_mode & 0o777 == 0o700
        proposed_wire = staged.read_bytes()
    assert not staged.parent.exists()
    assert json.loads((proposal / "receipt.json").read_bytes())[
        "candidate_sha256"
    ] == _hash(proposed_wire)
    proposed = pl.read_ndjson(proposed_wire)
    for slot, expected in ((1, "pass"), (23, "hold")):
        kept = proposed.filter(pl.col("example_id") != w3.TARGETS[0] + f"-{slot:02}")
        wire = release.candidate_bytes(kept)
        evidence = {
            "schema_version": 1,
            "historical_comparison_sha256": pinned["comparison_sha256"],
            "proposed_candidate_sha256": _hash(proposed_wire),
            "surviving_candidate_sha256": _hash(wire),
            "proposed_count": 75,
            "surviving_count": 74,
            "excluded_synthetic_rows": 1,
            "net_quota_change": -1,
            "matched_queries": {"validation": 2, "test": 0},
        }
        survivors, remediation, counts = (
            tmp_path / n for n in ("survivors.jsonl", "remediation.json", "counts.json")
        )
        survivors.write_bytes(wire)
        remediation.write_bytes(_json(evidence))
        assembly = selection.publish_assembly(ledger, survivors, remediation)
        counts.write_bytes(
            _json(
                checked(
                    json.loads((assembly / "comparison-template.json").read_bytes())
                )
            )
        )
        receipt = selection.publish_qualification(ledger, assembly, counts)
        assert json.loads(receipt.read_bytes())["decision"] == expected
        assert receipt == selection.publish_qualification(ledger, assembly, counts)
        digest = _hash(receipt.read_bytes())
        if expected == "hold":
            with pytest.raises(ValueError, match="hold"):
                selection.verified_qualification(ledger, receipt, digest)
            continue
        corpus, report, hist = selection.verified_qualification(ledger, receipt, digest)
        assert release.candidate_bytes(corpus) == wire and report["decision"] == "pass"
        assert {r["code"] for r in report["by_code"]} == set(ledger.manifest["code"])
        assert set(report["cohort_by_code"]) == set(w3.TARGETS)
        assert (
            report["comparison_status"] == "clear"
            and hist.qualifications[-1]["decision"] == "pass"
        )
        final_wire = assembly / "candidates.jsonl"
        final_wire.write_bytes(proposed_wire)
        with pytest.raises(ValueError):
            selection.verified_qualification(ledger, receipt, digest)
        final_wire.write_bytes(wire)
        with pytest.raises(ValueError):
            selection.verified_qualification(ledger, receipt, "0" * 64)

        counts_obj = json.loads(counts.read_bytes())
        missing_role = deepcopy(counts_obj)
        del missing_role["augmented"]["role_counts"]["test"]
        submissions = [
            (b"private invalid bytes", "comparison_invalid"),
            (_json({"unexpected": "private invalid bytes"}), "comparison_invalid"),
            (_json(counts_obj | {"assembly_sha256": "0" * 64}), "comparison_stale"),
            (_json(missing_role), "comparison_role_coverage"),
            (b"null", "comparison_invalid"),
        ]
        for submission, reason in submissions:
            counts.write_bytes(submission)
            held = selection.publish_qualification(ledger, assembly, counts)
            proof = json.loads(held.read_bytes())
            assert proof["decision"] == "hold"
            assert proof["submitted_comparison_sha256"] == _hash(submission)
            held_report = json.loads((held.parent / "report.json").read_bytes())
            assert reason in held_report["outstanding_reasons"]
            assert proof["assembly_sha256"] == assembly.name
            for artifact in held.parent.iterdir():
                assert b"private invalid bytes" not in artifact.read_bytes()
            assert held == selection.publish_qualification(ledger, assembly, counts)
            with pytest.raises(ValueError, match="hold"):
                selection.verified_qualification(ledger, held, _hash(held.read_bytes()))
