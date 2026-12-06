from copy import deepcopy

import polars as pl
import pytest

from labor_market_embeddings.synthetic_naics import scale_release as release
from labor_market_embeddings.synthetic_naics.cli import _hash, _json
from labor_market_embeddings.synthetic_naics.generate import FORMATS


def manifest_for(codes):
    return pl.DataFrame(
        {"code": codes, "wave": [1] * len(codes), "sector_code": ["11"] * len(codes)}
    )


def example(code, slot, *, activity=None, suffix=""):
    fmt = next(
        fmt
        for n, (fmt, _, _) in enumerate(FORMATS)
        if slot <= sum(v[1] for v in FORMATS[: n + 1])
    )
    eid = f"{code}-{slot:02}{suffix}"
    return {
        "example_id": eid,
        "code": code,
        "slot": slot,
        "format": fmt,
        "description": f"Fictional product {eid}",
        "activity_id": activity or ("a" if slot % 2 else "b"),
        "source_locators": [code],
        "alternative_code": "999999" if slot > 22 else None,
        "distinguishing_fact": "alternative fictional process" if slot > 22 else None,
        "prompt_revision": "fiction",
        "model_version": "fixture",
        "generation_config": "{}",
        "batch_sha256": "b" * 64,
        "judgment_sha256": "c" * 64,
        "activity_sha256": "d" * 64,
        "provenance": "synthetic",
    }


def checked(template):
    evidence = deepcopy(template)
    for key in ("baseline", "augmented"):
        evidence[key].update(
            status="clear",
            role_counts={"validation": 4042, "test": 3013},
            match_counts={
                role: {"exact": 0, "near_duplicate": 0}
                for role in ("validation", "test")
            },
        )
    return evidence


def wave_summary(codes):
    return {
        "dispatch": "w001-r1-initial",
        "wave": 1,
        "sequence": 1,
        "decision": "pass",
        "wave_rates": {"1": {"passes": True}},
        "activity_coverage": {
            code: {
                "confirmed_activity_ids": ["a", "b"],
                "passes": True,
                "scope_exception": None,
            }
            for code in codes
        },
        "recurring_pairs": [],
        "failed_rate_waves": [],
    }


def test_full_inventory_needs_every_code_and_format():
    codes = [str(110000 + i) for i in range(1012)]
    manifest = manifest_for(codes).with_columns(
        wave=pl.Series([i // 100 + 1 for i in range(len(codes))])
    )
    corpus = pl.DataFrame([example(c, s) for c in codes for s in range(1, 26)])
    snapshot = "e" * 64
    waves = [wave_summary(codes)]
    waves[-1]["wave_rates"] = {str(w): {"passes": True} for w in range(1, 12)}

    def report(frame):
        return release.coverage_report(
            frame,
            manifest,
            waves,
            checked(release.comparison_template(frame, snapshot)),
            assembly_sha256=snapshot,
        )

    result = report(corpus)
    assert result["status"] == "complete"
    assert result["admitted"] == 25300 and {
        r["admitted"] for r in result["by_code"]
    } == {25}
    assert list(result["format_counts"].values()) == [8096, 9108, 5060, 3036]
    broken = pl.concat(
        [
            corpus[:-1],
            corpus[-25:-24].with_columns(
                pl.lit("surplus").alias("example_id"),
                pl.lit("Distinct surplus").alias("description"),
            ),
        ]
    )
    result = report(broken)
    assert result["status"] == "partial"
    assert result["deficits"] == [
        {"code": codes[-1], "format": "close_code", "deficit": 1}
    ]
    assert "quota_slots" in result["blocking_gates"]


def frames(rows):
    screened, judgments = [], []
    for r in rows:
        eid = r["example_id"]
        screened.append(
            {
                **r,
                "active": True,
                "mechanically_eligible": True,
                "normalized_text": release.normalize(r["description"]),
                "round": 2,
                "response_status": "generated",
            }
        )
        judgments.append(
            {
                "example_id": eid,
                "review_id": "r" + eid,
                "assigned_code": r["code"],
                "outcome": "exact",
                "description_sha256": _hash(r["description"].encode()),
                "judgment_sha256": r["judgment_sha256"],
                "needs_second_review": r["format"] == "close_code",
                "independent_exact": True,
                "sequence": 2,
                "generated_sequence": 2,
                "dispatch_review_sequence": 1,
            }
        )
    activity = {
        "code": rows[0]["code"],
        "review_ids": [r["review_id"] for r in judgments],
        "boundary_review_ids": [
            j["review_id"] for j in judgments if j["needs_second_review"]
        ],
        "confirmed_activity_ids": sorted({r["activity_id"] for r in rows}),
        "activity_sha256": "d" * 64,
        "independent_of_generation": True,
        "diversity_verified": True,
        "scope_exception": None,
    }
    return pl.DataFrame(screened), pl.DataFrame(judgments), pl.DataFrame([activity])


def test_review_and_comparison_must_bind_final_snapshot():
    code = "110001"
    manifest = manifest_for([code])
    screen, judged, audit = frames([example(code, s) for s in range(1, 4)])
    judged = judged.with_columns(
        pl.when(pl.col("example_id").str.ends_with("02"))
        .then(None)
        .otherwise(pl.col("assigned_code"))
        .alias("assigned_code"),
        pl.when(pl.col("example_id").str.ends_with("02"))
        .then(pl.lit("broader_ambiguous"))
        .otherwise(pl.col("outcome"))
        .alias("outcome"),
    )
    audit = audit.with_columns(pl.lit(["r110001-01"]).alias("review_ids"))
    corpus = release.select_corpus(screen, judged, audit, manifest)
    assert corpus["slot"].to_list() == [1]
    with pytest.raises(ValueError, match="digest"):
        release.select_corpus(
            screen.with_columns(pl.lit("changed").alias("description")),
            judged,
            audit,
            manifest,
        )
    snap = "e" * 64
    template = release.comparison_template(corpus, snap)

    def status(evidence):
        return release.coverage_report(
            corpus, manifest, [], evidence, assembly_sha256=snap
        )["comparison_status"]

    assert status(None) == "pending" and status(checked(template)) == "clear"
    for field in ("assembly_sha256", "baseline_sha256", "input_sha256"):
        with pytest.raises(ValueError):
            status(checked(template) | {field: "f" * 64})
    for key in ("baseline", "augmented"):
        for mutate in ("role", "stale", "sample", "match", "bool_count"):
            evidence = checked(template)
            sub = evidence[key]
            if mutate == "role":
                del sub["role_counts"]["test"]
            elif mutate == "stale":
                sub["candidate_sha256"] = "0" * 64
            elif mutate == "sample":
                sub["samples"] = ["fictional forbidden field"]
            elif mutate == "bool_count":
                sub["candidate_count"] = bool(sub["candidate_count"])
            else:
                sub["match_counts"]["test"]["exact"] = 1
                sub["status"] = "issue"
                assert status(evidence) == "issue"
                continue
            with pytest.raises(ValueError):
                status(evidence)


def test_joint_boundary_and_activity_selection_reports_incompatible_slots():
    code = "110001"
    rows = [
        example(code, 1, activity="a"),
        example(code, 23, activity="a"),
        example(code, 23, activity="b", suffix="x"),
        example(code, 24, activity="b"),
    ]
    s, j, a = frames(rows)
    rid = lambda i: "r" + rows[i]["example_id"]
    pair = lambda other, ids: {
        "codes": [code, other],
        "affected_codes": [code],
        "status": "resolved",
        "resolution_review_ids": {code: ids},
    }
    pairs = [pair("999999", [rid(1), rid(3)]), pair("888888", [rid(2)])]
    s = s.with_columns(
        pl.when(pl.col("example_id") == rows[2]["example_id"])
        .then(pl.lit("888888"))
        .otherwise(pl.col("alternative_code"))
        .alias("alternative_code")
    )
    corpus = release.select_corpus(s, j, a, manifest_for([code]), recurring_pairs=pairs)
    assert set(corpus["example_id"]) == {rows[i]["example_id"] for i in (0, 2, 3)}
    blocked = release.select_corpus(
        s,
        j,
        a,
        manifest_for([code]),
        recurring_pairs=[pair("999999", [rid(1)]), pairs[1]],
    )
    waves = [
        wave_summary([code])
        | {
            "recurring_pairs": [pair("999999", [rid(1)]), pairs[1]],
            "resolution_examples": dict(
                j.select("review_id", "example_id").iter_rows()
            ),
        }
    ]
    report = release.coverage_report(blocked, manifest_for([code]), waves, None)
    assert code in report["unresolved_confusion_codes"]


def test_row_normalization_cannot_admit_duplicate_queries():
    c = "110001"
    rows = [example(c, 1), example(c, 2)]
    rows[1]["description"] = rows[0]["description"].upper() + "!"
    with pytest.raises(ValueError, match="normalized"):
        release.select_corpus(*frames(rows), manifest_for([c]))


def test_isolated_runner_verifies_bytes_and_returns_only_baseline_and_augmented_counts(
    tmp_path, monkeypatch
):
    import json
    from contextlib import nullcontext
    from types import SimpleNamespace

    n = 4042 + 3013
    role_rows = pl.DataFrame(
        {
            "entry_id": range(n),
            "code": ["110001"] * n,
            "text": [f"fiction {i}" for i in range(n)],
            "role": ["validation"] * 4042 + ["test"] * 3013,
        }
    )
    role_path = tmp_path / "index_roles.csv"
    role_rows.select("entry_id", "code", "role").write_csv(role_path)
    role_rows.write_parquet(tmp_path / "naics_index_roles.parquet")
    pl.DataFrame({"title": ["Fictional baseline"]}).write_parquet(
        tmp_path / "naics_descriptions.parquet"
    )
    pl.DataFrame({"activity": ["Incumbent fictional redirection", None]}).write_parquet(
        tmp_path / "naics_redirections.parquet"
    )
    pins = {
        name: _hash((tmp_path / name).read_bytes()) for name in release.INPUT_SHA256
    }
    monkeypatch.setattr(release, "INPUT_SHA256", pins)
    monkeypatch.setattr(release, "ROLE_SHA256", pins["index_roles.csv"])
    query = pl.DataFrame(
        {"example_id": ["01"], "description": ["Synthetic fictional work"]}
    )
    candidate = tmp_path / "candidates.jsonl"
    candidate.write_bytes(release.candidate_bytes(query))
    template_path = tmp_path / "template.json"
    template_path.write_bytes(_json(release.comparison_template(query, "a" * 64)))
    calls = []

    def verify(desc, roles, *, extra_texts):
        calls.append(extra_texts)
        if len(calls) == 2:
            raise ValueError(
                "held-out queries match training text: {'test': {'exact': 1, 'near_duplicate': 0}}"
            )
        return {
            "validation": {"exact": 0, "near_duplicate": 0},
            "test": {"exact": 0, "near_duplicate": 0},
        }

    method = SimpleNamespace(
        verify_role_leakage=verify,
        role_table_fingerprint=lambda roles: _hash(
            roles.select("entry_id", "code", "role")
            .sort("entry_id")
            .write_csv()
            .encode()
        ),
    )
    monkeypatch.setattr(release, "_pinned_method", lambda repo: nullcontext(method))

    def audit():
        return release.run_comparison(
            candidate, template_path, tmp_path, role_path, tmp_path
        )

    evidence = audit()
    assert calls == [
        ["Incumbent fictional redirection"],
        ["Incumbent fictional redirection", "Synthetic fictional work"],
    ]
    assert (
        evidence["baseline"]["status"] == "clear"
        and evidence["augmented"]["status"] == "issue"
    )
    assert "fiction" not in json.dumps(evidence)
    with pytest.raises(ValueError, match="canonical|digest"):
        candidate.write_bytes(candidate.read_bytes() + b"\n")
        audit()
    candidate.write_bytes(release.candidate_bytes(query))
    (tmp_path / "naics_descriptions.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="igest"):
        audit()
    assert len(calls) == 2


def test_duplicate_slot_and_wrong_boundary_cannot_cover_a_missing_slot():
    code = "110001"
    manifest = manifest_for([code])
    corpus = pl.DataFrame(
        [example(code, s) for s in range(1, 25)] + [example(code, 24, suffix="x")]
    )
    witness = example(code, 23)["example_id"]
    wave = wave_summary([code]) | {
        "recurring_pairs": [
            {
                "codes": [code, "888888"],
                "affected_codes": [code],
                "resolution_review_ids": {code: ["proof"]},
            }
        ],
        "resolution_examples": {"proof": witness},
    }
    report = release.coverage_report(corpus, manifest, [wave], None)
    assert report["deficits"] == [{"code": code, "format": "close_code", "deficit": 1}]
    assert report["unresolved_confusion_codes"] == [code]


def test_reserve_second_activity_or_cited_exception():
    code = "110001"
    manifest = manifest_for([code])
    rows = [
        example(code, 1, activity="a"),
        example(code, 1, activity="b", suffix="retry"),
        example(code, 2, activity="a"),
    ]
    s, j, a = frames(rows)
    corpus = release.select_corpus(s, j, a, manifest)
    assert corpus["activity_id"].to_list() == ["b", "a"]
    no_room = release.select_corpus(*frames(rows[:2]), manifest)
    wave = wave_summary([code])
    assert release.coverage_report(no_room, manifest, [wave], None)[
        "failed_activity_codes"
    ] == [code]
    wave["activity_coverage"][code]["scope_exception"] = (
        "Frozen and independently verified single activity"
    )
    assert (
        release.coverage_report(no_room, manifest, [wave], None)[
            "failed_activity_codes"
        ]
        == []
    )


def test_comparison_output_atomic_on_interruption_and_conflicting_replay(
    tmp_path, monkeypatch
):
    import os
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "counts.json"
    counts = {"verified": "fictional"}

    def interrupt(staged, dest):
        assert staged.read_bytes() == _json(counts)
        raise OSError("before commit")

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", interrupt)
        with pytest.raises(OSError, match="before commit"):
            release._publish_counts(path, counts)
    assert not path.exists()
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(release._publish_counts, path, counts) for _ in range(2)]
        for future in futures:
            future.result()
    with pytest.raises(ValueError, match="Conflicting"):
        release._publish_counts(path, {"changed": True})
    assert path.read_bytes() == _json(counts)
