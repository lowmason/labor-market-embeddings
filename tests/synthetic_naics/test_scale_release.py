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


@pytest.fixture
def fictional_exclusion(tmp_path, monkeypatch):
    roles = pl.DataFrame(
        {
            "entry_id": [1, 2, 3],
            "code": ["000001"] * 3,
            "role": ["validation", "test", "training"],
            "text": ["amber cobalt garnet", "quartz spindle", "silver lilac"],
        }
    )
    csv = tmp_path / "index_roles.csv"
    roles.select("entry_id", "code", "role").write_csv(csv)
    roles.write_parquet(tmp_path / "naics_index_roles.parquet")
    pl.DataFrame(
        {col: ["incumbent"] for col in ("title", "description", "examples", "excluded")}
    ).write_parquet(tmp_path / "naics_descriptions.parquet")
    pl.DataFrame({"activity": ["violet lantern"]}).write_parquet(
        tmp_path / "naics_redirections.parquet"
    )
    pins = {
        name: _hash((tmp_path / name).read_bytes()) for name in release.INPUT_SHA256
    }
    monkeypatch.setattr(release, "INPUT_SHA256", pins)
    monkeypatch.setattr(release, "ROLE_SHA256", pins["index_roles.csv"])
    monkeypatch.setattr(release, "ROLE_COUNTS", {"validation": 1, "test": 1})
    held = [
        ("a", "Cobalt garnet amber."),
        ("b", "Garnet amber cobalt"),
        (
            "c",
            "Cobalt garnet amber. A long separate sentence about an unrelated workshop.",
        ),
        ("d", "We spin quartz spindles."),
        ("e", "Silver lilac"),
    ]
    proposal = held + [
        ("f", "QUARTZ spindle!"),
        ("g", "An exhibit featuring a quartz spindle for moving fabric."),
    ]

    def handoff(name, rows):
        frame = pl.DataFrame(rows, schema=["example_id", "description"], orient="row")
        candidates, template = tmp_path / (name + ".jsonl"), tmp_path / (name + ".json")
        candidates.write_bytes(release.candidate_bytes(frame))
        template.write_bytes(_json(release.comparison_template(frame, "a" * 64)))
        return candidates, template

    return (*handoff("held", held), *handoff("proposed", proposal), tmp_path, csv)


@pytest.fixture
def fictional_method(monkeypatch):
    import sys
    from contextlib import nullcontext
    from fractions import Fraction
    from types import SimpleNamespace

    # A pre-scored oracle for the fictional texts. The integration test below uses the Git pin.
    flags = {
        "cobalt garnet amber": ("validation", 0, 1),
        "garnet amber cobalt": ("validation", 0, 1),
        "quartz spindle": ("test", 1, 1),
        "an exhibit featuring a quartz spindle for moving fabric": ("test", 1, 0),
    }

    def verify(descriptions, roles, *, extra_texts):
        assert extra_texts[0] == "violet lantern"
        found = {
            role: {"exact": 0, "near_duplicate": 0} for role in release.ROLE_COUNTS
        }
        for text in extra_texts:
            flag = flags.get(release.normalize(text))
            if flag:
                role, exact, near = flag
                found[role]["exact"] |= exact
                found[role]["near_duplicate"] |= near
        return found

    def leaking(segments, queries, *, min_jaccard):
        assert min_jaccard == Fraction(9, 10)
        assert set(queries) == {"amber cobalt garnet", "quartz spindle"}
        assert all(len(parts) == 1 for parts in segments)
        return [parts[0] in flags for parts in segments]

    leak = SimpleNamespace(
        normalize_text=release.normalize,
        leaking_texts=leaking,
        NEAR_DUPLICATE_MIN_JACCARD=Fraction(9, 10),
    )
    method = SimpleNamespace(
        __package__="fictional_pin",
        verify_role_leakage=verify,
        role_table_fingerprint=lambda roles: _hash(
            roles.select("entry_id", "code", "role")
            .sort("entry_id")
            .write_csv()
            .encode()
        ),
    )
    monkeypatch.setitem(sys.modules, "fictional_pin.leakage", leak)
    monkeypatch.setattr(release, "_pinned_method", lambda _: nullcontext(method))
    return leak


def assert_fictional_exclusion(paths, upstream):
    wire, receipt = release.run_contributor_exclusion(*paths, upstream)
    assert pl.read_ndjson(wire)["example_id"].to_list() == ["c", "d", "e"]
    assert set(receipt) == {
        "schema_version",
        "method",
        "input_sha256",
        "baseline_sha256",
        "role_counts",
        "baseline_match_counts",
        "held",
        "proposed",
    }
    zero = {role: {"exact": 0, "near_duplicate": 0} for role in release.ROLE_COUNTS}
    assert receipt["baseline_match_counts"] == zero
    for label, n, removed, test_matches in [("held", 5, 2, 0), ("proposed", 7, 4, 1)]:
        arm = receipt[label]
        candidate_path = paths[0 if label == "held" else 2]
        matches = {
            "validation": {"exact": 0, "near_duplicate": 1},
            "test": {"exact": test_matches, "near_duplicate": test_matches},
        }
        assert arm == {
            "assembly_sha256": "a" * 64,
            "candidate_sha256": _hash(candidate_path.read_bytes()),
            "candidate_count": n,
            "excluded_synthetic_rows": removed,
            "survivor_count": 3,
            "survivor_sha256": _hash(wire),
            "match_counts": matches,
            "contributors_match_counts": matches,
            "survivors_match_counts": zero,
        }
    return wire, receipt


def test_excludes_all_historical_and_current_contributors(
    fictional_exclusion, fictional_method
):
    assert_fictional_exclusion(fictional_exclusion, None)


@pytest.mark.parametrize(
    "failure",
    ["residual", "inconsistent", "short_mask", "null_mask", "protected_diagnostic"],
)
def test_exclusion_holds_without_protected_diagnostics(
    fictional_exclusion, fictional_method, monkeypatch, capsys, failure
):
    import traceback

    def broken(segments, queries, **kwargs):
        if failure == "protected_diagnostic":
            print("PRIVATE fixture phrase")
            raise RuntimeError("PRIVATE fixture phrase")
        if failure == "inconsistent":
            return [False] * len(segments)
        if failure == "short_mask":
            return [True]
        if failure == "null_mask":
            return ([True, True, None, False, False, True, True])[: len(segments)]
        # One of two contributing synthetic rows still survives the pass.
        return [i == 0 for i in range(len(segments))]

    monkeypatch.setattr(fictional_method, "leaking_texts", broken)
    with pytest.raises(ValueError, match="exclusion") as caught:
        release.run_contributor_exclusion(*fictional_exclusion, None)
    assert caught.value.__context__ is None
    diagnostic = "".join(traceback.format_exception(caught.value))
    out, err = capsys.readouterr()
    assert "PRIVATE fixture phrase" not in diagnostic + out + err
    assert "amber cobalt garnet" not in str(caught.value) + out + err


@pytest.fixture
def fresh_pinned_verifier():
    import sys

    yield
    # Leave native dependencies loaded. Each pinned archive supplies a fresh package.
    for name in tuple(sys.modules):
        if name.split(".", 1)[0] == "naics_embedder":
            del sys.modules[name]


def test_exclusion_agrees_with_pinned_verifier_on_fictional_text(
    fictional_exclusion, fresh_pinned_verifier
):
    import os
    from pathlib import Path

    upstream = os.environ.get("NAICS_EMBEDDER_REPO")
    if upstream is None:
        pytest.skip("set NAICS_EMBEDDER_REPO with the isolated verifier dependencies")
    # Run the real comparator and contributor matcher strictly inside the pinned boundary.
    assert_fictional_exclusion(fictional_exclusion, Path(upstream))


def test_exclusion_holds_on_changed_historical_candidate(
    fictional_exclusion, fictional_method
):
    proposal, template = fictional_exclusion[2:4]
    frame = pl.read_ndjson(proposal).with_columns(
        pl.when(pl.col("example_id") == "a")
        .then(pl.lit("Different fictional description"))
        .otherwise(pl.col("description"))
        .alias("description")
    )
    proposal.write_bytes(release.candidate_bytes(frame))
    template.write_bytes(_json(release.comparison_template(frame, "a" * 64)))
    with pytest.raises(ValueError, match="exclusion"):
        release.run_contributor_exclusion(*fictional_exclusion, None)


@pytest.mark.parametrize(
    "fault", ["baseline", "held_counts", "overcount", "bool_count", "text_field"]
)
def test_exclusion_rejects_changed_baseline_held_or_invalid_counts(
    fictional_exclusion, fictional_method, monkeypatch, fault
):
    with release._pinned_method(None) as method:
        verify = method.verify_role_leakage

    def invalid(descriptions, roles, *, extra_texts):
        counts = verify(descriptions, roles, extra_texts=extra_texts)
        if fault == "baseline" and len(extra_texts) == 1:
            counts["test"]["exact"] = 1
        if fault == "held_counts":
            counts["validation"]["near_duplicate"] = 0
        if counts["test"]["exact"]:
            if fault == "overcount":
                counts["test"]["exact"] = 2
            if fault == "bool_count":
                counts["test"]["exact"] = True
            if fault == "text_field":
                counts["test"]["sample"] = "PRIVATE fixture phrase"
        return counts

    monkeypatch.setattr(method, "verify_role_leakage", invalid)
    with pytest.raises(ValueError, match="exclusion"):
        release.run_contributor_exclusion(*fictional_exclusion, None)


@pytest.mark.parametrize("entry_point", ["exclusion", "comparison_cli"])
def test_native_diagnostics_stay_in_isolation_and_descriptors_are_restored(
    fictional_exclusion, fictional_method, monkeypatch, capfd, entry_point
):
    import os
    import sys
    from ctypes import CDLL

    libc = CDLL(None)

    def noisy_failure(*args, **kwargs):
        libc.printf(b"fictional-private-buffered")
        os.write(1, b"fictional-private-stdout")
        os.write(2, b"fictional-private-stderr")
        raise RuntimeError("fictional-private-error")

    with release._pinned_method(None) as method:
        monkeypatch.setattr(method, "verify_role_leakage", noisy_failure)
    if entry_point == "exclusion":
        with pytest.raises(ValueError):
            release.run_contributor_exclusion(*fictional_exclusion, None)
    else:
        candidate, template, _, _, data, csv = fictional_exclusion
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "compare",
                "--candidates",
                str(candidate),
                "--template",
                str(template),
                "--data-dir",
                str(data),
                "--roles-csv",
                str(csv),
                "--upstream-repo",
                str(data),
                "--output",
                str(data / "result.json"),
            ],
        )
        with pytest.raises(SystemExit):
            release._audit_cli()
        assert not (data / "result.json").exists()
    libc.fflush(None)
    os.write(1, b"restored stdout")
    os.write(2, b"restored stderr")
    out, err = capfd.readouterr()
    assert "fictional-private" not in out + err
    assert "restored stdout" in out and "restored stderr" in err


@pytest.mark.parametrize(
    ("field", "value"), [("schema_version", True), ("candidate_count", 5.0)]
)
def test_canonical_handoff_rejects_equal_valued_wrong_types(
    fictional_exclusion, fictional_method, field, value
):
    import json

    candidates, template_path, _, _, data, csv = fictional_exclusion
    template = json.loads(template_path.read_bytes())
    template["augmented"][field] = value
    template_path.write_bytes(_json(template))
    with pytest.raises(ValueError, match="canonical"):
        release.run_comparison(candidates, template_path, data, csv, None)
    with pytest.raises(ValueError, match="exclusion"):
        release.run_contributor_exclusion(*fictional_exclusion, None)


@pytest.mark.parametrize("entry_point", ["run_comparison", "run_contributor_exclusion"])
def test_saved_python_buffers_are_drained_before_restoring_pipes(entry_point):
    import os
    import subprocess
    import sys
    from textwrap import dedent

    program = dedent("""
        import sys
        from labor_market_embeddings.synthetic_naics import scale_release as release

        original_stdout = sys.stdout.buffer
        original_stderr = sys.stderr.buffer
        def fail(*args):
            original_stdout.write(b"fictional-private-out")
            original_stderr.write(b"fictional-private-err")
            raise ValueError("fictional failure")

        release._read_handoff = fail
        entry = sys.argv[1]
        try:
            getattr(release, entry)(*([None] * (5 if entry == "run_comparison" else 7)))
        except ValueError:
            pass
        else:
            raise AssertionError("expected a rejected comparison")
        original_stdout.write(b"restored stdout")
        original_stderr.write(b"restored stderr")
    """)
    result = subprocess.run(
        [sys.executable, "-c", program, entry_point],
        env={**os.environ, "PYTHONUNBUFFERED": ""},
        capture_output=True,
        check=True,
    )
    assert result.stdout == b"restored stdout"
    assert result.stderr == b"restored stderr"


@pytest.mark.parametrize("entry_point", ["comparison", "comparison_cli", "exclusion"])
def test_polars_panic_stays_in_isolation(tmp_path, entry_point):
    import subprocess
    import sys
    from textwrap import dedent

    program = dedent("""
        import os
        import sys
        from contextlib import nullcontext
        from types import SimpleNamespace

        import polars as pl
        from labor_market_embeddings.synthetic_naics import scale_release as release

        def panic(frame):
            os.write(1, b"fictional-private-stdout")
            os.write(2, b"fictional-private-stderr")
            raise pl.exceptions.PanicException("fictional-private-panic")

        empty = pl.DataFrame(schema={"example_id": pl.String, "description": pl.String})
        release._read_handoff = lambda *args: (empty, {})
        release._comparison_inputs = lambda *args: nullcontext(
            SimpleNamespace(match_counts=panic)
        )
        entry, output = sys.argv[1:]
        if entry == "comparison_cli":
            sys.argv = [
                "compare", "--candidates", "fictional-candidates", "--template",
                "fictional-template", "--data-dir", "fictional-data", "--roles-csv",
                "fictional-roles", "--upstream-repo", "fictional-upstream",
                "--output", output,
            ]
            release._audit_cli()
        elif entry == "comparison":
            release.run_comparison(*([None] * 5))
        else:
            release.run_contributor_exclusion(*([None] * 7))
    """)
    output = tmp_path / "counts.json"
    result = subprocess.run(
        [sys.executable, "-c", program, entry_point, str(output)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert "fictional-private" not in result.stdout + result.stderr
    assert result.returncode == 1
    assert not output.exists()
    assert result.stdout == ""
    if entry_point == "comparison_cli":
        assert result.stderr == "Comparison failed (ValueError). No counts exported.\n"
    else:
        assert "ValueError: Census" in result.stderr


@pytest.mark.parametrize("failure", [None, "positive", "incomplete", "foreign"])
def test_plan9_requires_complete_zero_census_evidence(failure):
    from labor_market_embeddings.synthetic_naics import scale_wave5_release

    corpus = pl.DataFrame([example("110001", 1)])
    assembly = _hash(b"fictional assembly")
    evidence = checked(release.comparison_template(corpus, assembly))
    if failure == "positive":
        evidence["augmented"]["status"] = "issue"
        evidence["augmented"]["match_counts"]["test"]["near_duplicate"] = 1
    elif failure == "incomplete":
        evidence["baseline"]["role_counts"]["validation"] -= 1
    elif failure == "foreign":
        evidence["assembly_sha256"] = _hash(b"another fictional assembly")
    raw = _json(evidence)
    if failure:
        with pytest.raises(ValueError):
            scale_wave5_release.verify_clear_comparison(corpus, assembly, raw)
    else:
        scale_wave5_release.verify_clear_comparison(corpus, assembly, raw)


def plan9_write_evidence(root, source, corpus, report, history, design, monkeypatch):
    import io

    from labor_market_embeddings.synthetic_naics import scale_wave5, scale_wave5_release

    def write(path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload if isinstance(payload, bytes) else _json(payload))
        return _hash(path.read_bytes())

    operator = root / "operator/plan9"
    proposal = operator / "proposal"
    stream = io.BytesIO()
    corpus.write_parquet(stream)
    artifacts = {
        "corpus.parquet": stream.getvalue(),
        "candidates.jsonl": release.candidate_bytes(corpus),
        "report.json": report,
        "parent-rates.json": history.qualifications[-1]["wave_rates"],
    }
    hashes = {name: write(proposal / name, value) for name, value in artifacts.items()}
    identity = {
        "schema_version": 1,
        "cohort_prepare_sha256": source.prepare_sha256,
        "cohort_request_sha256": source.request_digest,
        "parent_stop_sha256": scale_wave5.STOP_SHA,
        "parent_checkpoint_sha256": scale_wave5.CHECKPOINT_SHA,
        "activity_sha256": report["activity_sha256"],
        "corpus_sha256": hashes["corpus.parquet"],
        "candidate_sha256": hashes["candidates.jsonl"],
        "qualification_report_sha256": hashes["report.json"],
        "parent_rates_sha256": hashes["parent-rates.json"],
    }
    assembly = write(proposal / "identity.json", identity)
    hashes["identity.json"] = assembly
    comparison = checked(release.comparison_template(corpus, assembly))
    hashes["comparison.json"] = write(proposal / "comparison.json", comparison)
    parent_counts = checked(
        release.comparison_template(source.prior_corpus, _hash(b"fictional parent"))
    )
    parent_digest = write(operator / "parent-comparison.json", parent_counts)
    write(
        root.parent
        / scale_wave5.PARENT_NAME
        / "operator/wave-5/cumulative"
        / scale_wave5.CHECKPOINT_SHA
        / "comparison.json",
        parent_counts,
    )
    cold = write(
        operator / "cold-review.json",
        {
            "schema_version": 1,
            "reviewer": "cold_replay9",
            "approved": True,
            "assembly_sha256": assembly,
            "proposal_files": hashes,
            "parent_comparison_sha256": parent_digest,
            "checks": {
                "byte_identical_replay": True,
                "preserved_history": True,
                "all_activity_witnesses": True,
                "zero_recurring_pairs": True,
                "quota_accounting": True,
                "complete_zero_census": True,
            },
        },
    )
    design_digest = write(operator / "wave6-design.json", design)
    audit = write(
        operator / "wave6-design-audit.json",
        {
            "schema_version": 1,
            "decision": "approved",
            "reviewer_id": "independent-fictional-reviewer",
            "designers": ["first-fictional-designer", "second-fictional-designer"],
            "design_sha256": design_digest,
            "references_sha256": scale_wave5.REFERENCES_SHA,
            "manifest_sha256": scale_wave5.MANIFEST_SHA,
            "approved_codes": sorted(design),
        },
    )
    for name, value in {
        "ASSEMBLY_SHA256": assembly,
        "COMPARISON_SHA256": hashes["comparison.json"],
        "PARENT_COMPARISON_SHA256": parent_digest,
        "COLD_REVIEW_SHA256": cold,
        "WAVE6_DESIGN_SHA256": design_digest,
        "WAVE6_AUDIT_SHA256": audit,
    }.items():
        monkeypatch.setattr(scale_wave5_release, name, value)
    return operator


@pytest.mark.parametrize(
    "loss", [None, "predecessor", "code", "boundary", "activity", "handoff"]
)
def test_wave8_exclusion_gates(
    fictional_exclusion, fictional_method, monkeypatch, loss
):
    old, old_template, candidates, template, data, roles = fictional_exclusion
    frame, handoff = release._read_handoff(candidates, template)
    codes = dict.fromkeys(frame["example_id"], "000001")
    protection = {
        "predecessor_ids": ["e"],
        "opened_codes": ["000001"],
        "boundary_groups": [["c"]],
        "activities": {"000001": {"x": ["c"], "y": ["e"]}},
        "required_activity_counts": {"000001": 2},
    }
    if loss == "predecessor":
        protection["predecessor_ids"].append("a")
    if loss == "code":
        codes["a"] = "000002"
        protection["opened_codes"].append("000002")
    if loss == "boundary":
        protection["boundary_groups"].append(["a", "b"])
    if loss == "activity":
        protection["activities"]["000001"]["x"] = ["a", "b"]
    binding = {
        "assembly_sha256": handoff["assembly_sha256"],
        "candidate_sha256": _hash(candidates.read_bytes()),
        "template_sha256": _hash(template.read_bytes()),
        "protection_sha256": _hash(_json(protection)),
    }
    expected = {
        "validation": {"exact": 0, "near_duplicate": 1},
        "test": {"exact": 1, "near_duplicate": 1},
    }
    monkeypatch.setattr(release, "_WAVE8_MATRIX", expected)
    monkeypatch.setattr(release, "_WAVE8_SIZE", 7)
    if loss == "handoff":
        candidates, template = old, old_template
        monkeypatch.setattr(
            release, "_comparison_inputs", lambda *args: pytest.fail("opened")
        )
    args = candidates, template, data, roles, data, binding, protection, codes
    if loss:
        with pytest.raises(ValueError):
            release._wave8_selection(*args)
    else:
        wire, receipt = release._wave8_selection(*args)
        assert receipt["selection"]["excluded_synthetic_rows"] == 4
        assert receipt["selection"]["survivor_count"] == 3
        assert receipt["selection"]["match_counts"] == expected
        assert _hash(wire) == receipt["selection"]["survivor_sha256"]


def test_wave8_stage_publishes_only_fixed_hold(tmp_path, monkeypatch, capsys):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave8_requalification as wave,
    )

    def failed_stop(_):
        raise ValueError("private diagnostic")

    monkeypatch.setattr(wave, "verify_wave8_stop", failed_stop)
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    assert release._publish_wave8_stage(tmp_path) == 1
    destination = tmp_path / wave.RUN_NAME / "exclusion"
    assert [entry.name for entry in destination.iterdir()] == ["counts.json"]
    assert (destination / "counts.json").read_bytes() == _json({"status": "hold"})
    assert capsys.readouterr() == ("", "")


def test_wave8_pinned_mixed_matrix(tmp_path, monkeypatch, fresh_pinned_verifier):
    import os
    from pathlib import Path

    upstream = os.environ.get("NAICS_EMBEDDER_REPO")
    if upstream is None:
        pytest.skip("set NAICS_EMBEDDER_REPO to test the pinned comparator")
    roles = pl.DataFrame(
        {
            "entry_id": [1, 2, 3, 4],
            "code": ["000001"] * 4,
            "role": ["validation", "test", "test", "test"],
            "text": [
                "amber cobalt garnet",
                "quartz spindle",
                "crimson orchard",
                "a b c d e f g h i",
            ],
        }
    )
    roles_csv = tmp_path / "index_roles.csv"
    roles.select("entry_id", "code", "role").write_csv(roles_csv)
    roles.write_parquet(tmp_path / "naics_index_roles.parquet")
    pl.DataFrame(
        {col: ["incumbent"] for col in ("title", "description", "examples", "excluded")}
    ).write_parquet(tmp_path / "naics_descriptions.parquet")
    pl.DataFrame({"activity": ["violet lantern"]}).write_parquet(
        tmp_path / "naics_redirections.parquet"
    )
    pins = {
        name: _hash((tmp_path / name).read_bytes()) for name in release.INPUT_SHA256
    }
    monkeypatch.setattr(release, "INPUT_SHA256", pins)
    monkeypatch.setattr(release, "ROLE_SHA256", pins["index_roles.csv"])
    monkeypatch.setattr(release, "ROLE_COUNTS", {"validation": 1, "test": 3})
    rows = [
        ("a", "An exhibit featuring amber cobalt garnet and crimson orchard."),
        ("b", "We work with amber cobalt garnet in this workshop."),
        ("c", "An exhibit featuring a quartz spindle for moving fabric."),
        ("d", "We arrange a b c d e f g h i on a board."),
        ("e", "We spin quartz spindles."),
        (
            "f",
            "i h g f e d c b a. A long separate sentence about an unrelated workshop.",
        ),
        ("g", "An unrelated shape."),
        ("h", "Our team works in the crimson orchard during harvest."),
        # Each single-letter word contributes one distinct padded trigram.
        ("i", "i h g f e d c b a j"),  # 9/10
        ("j", "i h g f e d c b a j k"),  # 9/11
    ]
    monkeypatch.setattr(release, "_WAVE8_SIZE", len(rows))
    frame = pl.DataFrame(rows, schema=["example_id", "description"], orient="row")
    candidates, template = tmp_path / "candidates.jsonl", tmp_path / "template.json"
    candidates.write_bytes(release.candidate_bytes(frame))
    template.write_bytes(_json(release.comparison_template(frame, "a" * 64)))
    protection = {
        "predecessor_ids": ["g"],
        "opened_codes": ["000001"],
        "boundary_groups": [["f"]],
        "activities": {"000001": {"x": ["e"], "y": ["f"]}},
        "required_activity_counts": {"000001": 2},
    }
    codes = dict.fromkeys(frame["example_id"], "000001")
    binding = {
        "assembly_sha256": "a" * 64,
        "candidate_sha256": _hash(candidates.read_bytes()),
        "template_sha256": _hash(template.read_bytes()),
        "protection_sha256": _hash(_json(protection)),
    }
    wire, receipt = release._wave8_selection(
        candidates,
        template,
        tmp_path,
        roles_csv,
        Path(upstream),
        binding,
        protection,
        codes,
    )
    assert pl.read_ndjson(wire)["example_id"].to_list() == ["e", "f", "g", "j"]
    assert receipt["selection"]["excluded_synthetic_rows"] == 6
    assert receipt["selection"]["match_counts"] == {
        "validation": {"exact": 1, "near_duplicate": 0},
        "test": {"exact": 3, "near_duplicate": 1},
    }
    assert set(receipt) == {
        "schema_version",
        "method",
        "role_counts",
        "input_sha256",
        "baseline_sha256",
        "baseline_match_counts",
        *binding,
        "selection",
    }


@pytest.mark.parametrize(
    "change",
    ["assembly_sha256", "template_sha256", "candidate_sha256", "protection", "codes"],
)
def test_wave8_raw_child_rejects_substituted_requests(tmp_path, monkeypatch, change):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave8_requalification as wave,
    )

    protection = {"predecessor_ids": ["a"]}
    codes = {"a": "000001"}
    binding = {
        "assembly_sha256": wave.ASSEMBLY,
        "candidate_sha256": wave.PINS[f"{wave.ASSEMBLY_PATH}/candidates.jsonl"],
        "template_sha256": wave.PINS[f"{wave.ASSEMBLY_PATH}/comparison-template.json"],
        "protection_sha256": _hash(_json(protection)),
    }
    monkeypatch.setattr(
        release, "_WAVE8_PROTECTION_PIN", binding["protection_sha256"], raising=False
    )
    monkeypatch.setattr(release, "_WAVE8_CODES_PIN", _hash(_json(codes)), raising=False)
    if change in binding:
        binding[change] = "a" * 64
    elif change == "protection":
        protection["predecessor_ids"] = []
        binding["protection_sha256"] = _hash(_json(protection))
    else:
        codes["a"] = "000002"
    request = {"binding": binding, "protection": protection, "codes": codes}
    (tmp_path / "request.json").write_bytes(_json(request))

    def reached(*args, **kwargs):
        pytest.fail("Substituted request reached attribution")

    monkeypatch.setattr(release, "_wave8_selection", reached)
    assert release._wave8_child([tmp_path, *([tmp_path] * 5)]) == 1
    assert {p.name for p in tmp_path.iterdir()} == {"request.json"}


@pytest.mark.parametrize("fault", ["extra_field", "wrong_count", "changed_wire"])
def test_wave8_parent_rejects_noncanonical_response(
    fictional_exclusion, monkeypatch, fault
):
    import subprocess
    from pathlib import Path
    from types import SimpleNamespace

    _, _, candidates, template, data, roles = fictional_exclusion
    frame, handoff = release._read_handoff(candidates, template)
    protection = {}
    stop = SimpleNamespace(
        assembly_sha256=handoff["assembly_sha256"],
        candidate_sha256=_hash(candidates.read_bytes()),
        template_sha256=_hash(template.read_bytes()),
        protection=protection,
        corpus=frame.with_columns(pl.lit("000001").alias("code")),
    )
    binding = {
        "assembly_sha256": stop.assembly_sha256,
        "candidate_sha256": stop.candidate_sha256,
        "template_sha256": stop.template_sha256,
        "protection_sha256": _hash(_json(protection)),
    }
    monkeypatch.setattr(release, "_wave8_binding", lambda: binding)
    monkeypatch.setattr(release, "_WAVE8_SIZE", frame.height)

    def substitute(command, *, stdin, stdout, stderr, check):
        assert stdin == stdout == stderr == subprocess.DEVNULL and check
        directory = Path(command[command.index("--wave8-child") + 1])
        wire = release.candidate_bytes(frame.slice(1))
        receipt = release._wave8_receipt(binding, handoff["baseline_sha256"], wire, 1)
        if fault == "extra_field":
            receipt["extra"] = "private diagnostic"
        elif fault == "wrong_count":
            receipt["selection"]["candidate_count"] += 1
        else:
            wire += b"private diagnostic"
        (directory / "survivors.jsonl").write_bytes(wire)
        (directory / "counts.json").write_bytes(_json(receipt))

    monkeypatch.setattr(release.subprocess, "run", substitute)
    with pytest.raises(ValueError) as error:
        release.run_wave8_contributor_exclusion(
            candidates, template, data, roles, data, stop=stop
        )
    assert str(error.value) == release._WAVE8_HOLD
    assert error.value.__context__ is None


@pytest.mark.parametrize("fault", ["empty", "directory", "link", "conflict", "foreign"])
def test_conflicting_wave8_publication_preserves_previous_stage(
    tmp_path, monkeypatch, capsys, fault
):
    from labor_market_embeddings.synthetic_naics import (
        scale_wave8_requalification as wave,
    )

    def failed_stop(_):
        raise ValueError("private failure")

    monkeypatch.setattr(wave, "verify_wave8_stop", failed_stop)
    destination = tmp_path / wave.RUN_NAME / "exclusion"
    destination.mkdir(parents=True)
    counts = destination / "counts.json"
    if fault == "directory":
        counts.mkdir()
    elif fault == "link":
        target = tmp_path / "private-name"
        target.write_bytes(_json({"status": "hold"}))
        counts.symlink_to(target)
    elif fault == "conflict":
        counts.write_bytes(b"prior receipt")
    elif fault == "foreign":
        (destination / "private-name").mkdir()
    original = list(destination.iterdir())
    assert release._publish_wave8_stage(tmp_path) == 1
    assert list(destination.iterdir()) == original
    if fault == "conflict":
        assert counts.read_bytes() == b"prior receipt"
    assert capsys.readouterr() == ("", "")


def test_wave8_public_receipt_can_be_mutated_without_changing_gate(
    fictional_exclusion, monkeypatch
):
    from pathlib import Path
    from types import SimpleNamespace

    _, _, candidates, template, data, roles = fictional_exclusion
    frame, handoff = release._read_handoff(candidates, template)
    stop = SimpleNamespace(
        assembly_sha256=handoff["assembly_sha256"],
        candidate_sha256=_hash(candidates.read_bytes()),
        template_sha256=_hash(template.read_bytes()),
        protection={},
        corpus=frame.with_columns(pl.lit("000001").alias("code")),
    )
    binding = {
        "assembly_sha256": stop.assembly_sha256,
        "template_sha256": stop.template_sha256,
        "candidate_sha256": stop.candidate_sha256,
        "protection_sha256": _hash(_json({})),
    }
    monkeypatch.setattr(release, "_wave8_binding", lambda: binding)
    monkeypatch.setattr(release, "_WAVE8_SIZE", frame.height)
    monkeypatch.setattr(release, "_WAVE8_MATRIX", deepcopy(release._WAVE8_MATRIX))

    def replay(command, **kwargs):
        directory = Path(command[command.index("--wave8-child") + 1])
        wire = release.candidate_bytes(frame.slice(1))
        receipt = release._wave8_receipt(binding, handoff["baseline_sha256"], wire, 1)
        (directory / "counts.json").write_bytes(_json(receipt))
        (directory / "survivors.jsonl").write_bytes(wire)

    monkeypatch.setattr(release.subprocess, "run", replay)
    args = candidates, template, data, roles, data
    _, receipt = release.run_wave8_contributor_exclusion(*args, stop=stop)
    receipt["selection"]["match_counts"]["test"]["exact"] = 777
    receipt["baseline_match_counts"]["test"]["exact"] = 888
    assert receipt["selection"]["contributors_match_counts"]["test"]["exact"] == 3
    assert receipt["selection"]["survivors_match_counts"]["test"]["exact"] == 0
    _, second = release.run_wave8_contributor_exclusion(*args, stop=stop)
    assert second["selection"]["match_counts"]["test"]["exact"] == 3


def test_publish_verified_wave8_stop_without_repeating_cold_replay(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave8_requalification as wave,
    )

    stop = SimpleNamespace(artifact_root=tmp_path, assembly=tmp_path)
    monkeypatch.setattr(
        wave, "verify_wave8_stop", lambda root: pytest.fail("unexpected repeat")
    )
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    receipt = {"fixture": 1}
    monkeypatch.setattr(
        release,
        "run_wave8_contributor_exclusion",
        lambda *a, **k: (b"selection", receipt),
    )
    assert release.publish_wave8_exclusion(stop) == 0
    assert release.publish_wave8_exclusion(stop) == 0
    folder = tmp_path / wave.RUN_NAME / "exclusion"
    assert (folder / "survivors.jsonl").read_bytes() == b"selection"
    counts = folder / "counts.json"
    alternative = tmp_path / "private-name"
    counts.rename(alternative)
    counts.symlink_to(alternative)
    assert release.publish_wave8_exclusion(stop) == 1
    assert counts.is_symlink()


def test_wave8_cli_conflict_reports_only_stage_error(tmp_path):
    import subprocess
    import sys

    from labor_market_embeddings.synthetic_naics import (
        scale_wave8_requalification as wave,
    )

    stage = tmp_path / wave.RUN_NAME / "exclusion"
    stage.mkdir(parents=True)
    (stage / "private-fixture-name").mkdir()
    result = subprocess.run(
        [sys.executable, "-B", "-m", release.__name__, "--wave8-stage", str(tmp_path)],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr == release._WAVE8_HOLD + "\n"
    assert (stage / "private-fixture-name").is_dir()


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "predecessor",
        "boundary",
        "code",
        "exception",
        "activity",
        "template",
        "candidate",
        "binding",
        "codes",
        "protection",
        "baseline",
        "contributors",
        "changed_evidence",
        "short_flags",
        "residual",
        "wrong_matrix",
    ],
)
def test_wave9_isolated_reconciliation(
    tmp_path, monkeypatch, fresh_pinned_verifier, fault
):
    import json
    import os
    from pathlib import Path

    if "NAICS_EMBEDDER_REPO" not in os.environ:
        pytest.skip("set NAICS_EMBEDDER_REPO to run the pinned comparison fixture")
    upstream = Path(os.environ["NAICS_EMBEDDER_REPO"])
    # Reversed single-letter words share padded trigrams, but are not an exact phrase.
    roles = pl.DataFrame(
        {
            "entry_id": [1, 2],
            "code": ["000001"] * 2,
            "role": ["validation", "test"],
            "text": ["i h", "a b c d e f g h i"],
        }
    )
    roles_csv = tmp_path / "index_roles.csv"
    roles.select("entry_id", "code", "role").write_csv(roles_csv)
    roles.write_parquet(tmp_path / "naics_index_roles.parquet")
    pl.DataFrame(
        {col: ["incumbent"] for col in ("title", "description", "examples", "excluded")}
    ).write_parquet(tmp_path / "naics_descriptions.parquet")
    pl.DataFrame({"activity": ["violet lantern"]}).write_parquet(
        tmp_path / "naics_redirections.parquet"
    )
    pins = {
        name: _hash((tmp_path / name).read_bytes()) for name in release.INPUT_SHA256
    }
    monkeypatch.setattr(release, "INPUT_SHA256", pins)
    monkeypatch.setattr(release, "ROLE_SHA256", pins["index_roles.csv"])
    monkeypatch.setattr(release, "ROLE_COUNTS", {"validation": 1, "test": 1})
    rows = [
        ("a", "i h g f e d c b a j"),
        ("b", "a cabinet labelled i h"),
        ("bb", "i h on the workshop floor"),
        ("c", "h g f e d c b a i. Woodworking shop with many tools."),
        ("d", "g f e d c b a i hickory"),
        ("e", "j i g h f e d c b a k"),
        ("f", "i hazel"),
    ]
    frame = pl.DataFrame(rows, schema=["example_id", "description"], orient="row")
    candidates, template = tmp_path / "candidates.jsonl", tmp_path / "template.json"
    candidates.write_bytes(release.candidate_bytes(frame))
    template.write_bytes(_json(release.comparison_template(frame, "a" * 64)))
    codes = dict.fromkeys(frame["example_id"], "000001")
    protection = {
        "predecessor_ids": ["a" if fault == "predecessor" else "c"],
        "opened_codes": ["000001"],
        "boundary_groups": [["b" if fault == "boundary" else "d"]],
        "activities": {
            "000001": {"x": ["a" if fault == "activity" else "d"], "y": ["c"]}
        },
        "required_activity_counts": {"000001": 2},
    }
    if fault in ("code", "exception"):
        codes["a"] = "000002"
        protection["opened_codes"].append("000002")
        if fault == "exception":
            codes["c"] = "000002"
            protection["activities"]["000001"]["y"] = ["e"]
            protection["activities"]["000002"] = {"sole": ["a"]}
            protection["required_activity_counts"]["000002"] = 1
    binding = {
        "assembly_sha256": "a" * 64,
        "candidate_sha256": _hash(candidates.read_bytes()),
        "template_sha256": _hash(template.read_bytes()),
        "protection_sha256": _hash(_json(protection)),
    }
    monkeypatch.setattr(release, "_wave9_binding", lambda: binding.copy())
    monkeypatch.setattr(release, "_WAVE9_CODES_PIN", _hash(_json(codes)))
    monkeypatch.setattr(release, "_WAVE9_SIZE", frame.height)
    request = {"binding": binding.copy(), "protection": protection, "codes": codes}
    if fault in ("template", "candidate", "binding", "codes", "protection"):
        monkeypatch.setattr(
            release,
            "_comparison_inputs",
            lambda *a: pytest.fail("Protected data opened"),
        )
        if fault == "template":
            template.write_bytes(template.read_bytes() + b" ")
        elif fault == "candidate":
            candidates.write_bytes(candidates.read_bytes() + b" ")
        elif fault == "binding":
            request["binding"]["assembly_sha256"] = "b" * 64
        elif fault == "codes":
            codes["c"] = "000003"
        else:
            protection["predecessor_ids"] = []
    if fault in ("binding", "protection", "codes"):
        monkeypatch.setattr(
            release,
            "_wave9_selection",
            lambda *a, **k: pytest.fail("Invalid child request reached the selector"),
        )
    if fault in ("baseline", "contributors"):
        original_counts = release._ComparisonInputs.match_counts

        def changed_counts(inputs, partition):
            counts = original_counts(inputs, partition)
            if fault == "baseline" and partition.height == 0:
                counts["test"]["exact"] = 1
            if fault == "contributors" and partition.height == 3:
                counts["test"]["near_duplicate"] = 0
            return counts

        monkeypatch.setattr(release._ComparisonInputs, "match_counts", changed_counts)
    if fault == "changed_evidence":
        original_exclusion = release._exclude_contributors

        def altered_evidence(*args):
            wire, evidence = original_exclusion(*args)
            evidence["contributors_match_counts"]["validation"]["exact"] = 0
            return wire, evidence

        monkeypatch.setattr(release, "_exclude_contributors", altered_evidence)
    if fault == "wrong_matrix":
        monkeypatch.setattr(
            release,
            "_WAVE9_MATRIX",
            {
                "validation": {"exact": 0, "near_duplicate": 1},
                "test": {"exact": 1, "near_duplicate": 0},
            },
        )
    if fault in ("short_flags", "residual"):
        original = release.importlib.import_module

        def altered(name, *args, **kwargs):
            module = original(name, *args, **kwargs)
            if name.endswith(".leakage"):
                monkeypatch.setattr(
                    module,
                    "leaking_texts",
                    lambda *a, **k: (
                        [True, True, True, False, False, False]
                        if fault == "short_flags"
                        else [True, False, False, False, False, False, False]
                    ),
                )
            return module

        monkeypatch.setattr(release.importlib, "import_module", altered)
    (tmp_path / "request.json").write_bytes(_json(request))
    result = release._wave9_child(
        [tmp_path, candidates, template, tmp_path, roles_csv, upstream]
    )
    if fault:
        assert result == 1
        assert not (tmp_path / "survivors.jsonl").exists()
        assert not (tmp_path / "counts.json").exists()
    else:
        assert result == 0
        receipt = json.loads((tmp_path / "counts.json").read_bytes())
        wire = (tmp_path / "survivors.jsonl").read_bytes()
        assert wire == release.candidate_bytes(frame.slice(3))
        assert receipt["selection"]["excluded_synthetic_rows"] == 3
        assert (
            receipt["selection"]["match_counts"]
            == receipt["selection"]["contributors_match_counts"]
            == {
                "validation": {"exact": 1, "near_duplicate": 0},
                "test": {"exact": 0, "near_duplicate": 1},
            }
        )
        assert receipt["selection"]["survivor_sha256"] == _hash(wire)


@pytest.mark.parametrize(
    "fault", [None, "extra_field", "wrong_count", "changed_wire", "private_error"]
)
def test_wave9_parent_validates_child_response(fictional_exclusion, monkeypatch, fault):
    import subprocess
    from pathlib import Path
    from types import SimpleNamespace

    _, _, candidates, template, data, roles = fictional_exclusion
    frame, handoff = release._read_handoff(candidates, template)
    protection = {}
    stop = SimpleNamespace(
        assembly_sha256=handoff["assembly_sha256"],
        candidate_sha256=_hash(candidates.read_bytes()),
        template_sha256=_hash(template.read_bytes()),
        protection=protection,
        corpus=frame.with_columns(pl.lit("000001").alias("code")),
    )
    binding = {
        "assembly_sha256": stop.assembly_sha256,
        "candidate_sha256": stop.candidate_sha256,
        "template_sha256": stop.template_sha256,
        "protection_sha256": _hash(_json(protection)),
    }
    monkeypatch.setattr(release, "_wave9_binding", lambda: binding)
    monkeypatch.setattr(release, "_WAVE9_SIZE", frame.height)

    def substitute(command, *, stdin, stdout, stderr, check):
        assert stdin == stdout == stderr == subprocess.DEVNULL and check
        directory = Path(command[command.index("--wave9-child") + 1])
        wire = release.candidate_bytes(frame.slice(1))
        receipt = release._wave9_receipt(binding, handoff["baseline_sha256"], wire, 1)
        if fault == "extra_field":
            receipt["extra"] = "private diagnostic"
        elif fault == "wrong_count":
            receipt["selection"]["candidate_count"] += 1
        elif fault == "changed_wire":
            wire += b"private diagnostic"
        elif fault == "private_error":
            raise RuntimeError("private diagnostic")
        (directory / "survivors.jsonl").write_bytes(wire)
        (directory / "counts.json").write_bytes(_json(receipt))

    monkeypatch.setattr(release.subprocess, "run", substitute)
    if fault is None:
        wire, receipt = release.run_wave9_contributor_exclusion(
            candidates, template, data, roles, data, stop=stop
        )
        assert wire == release.candidate_bytes(frame.slice(1))
        assert receipt["selection"]["survivor_sha256"] == _hash(wire)
        return
    with pytest.raises(ValueError) as error:
        release.run_wave9_contributor_exclusion(
            candidates, template, data, roles, data, stop=stop
        )
    assert str(error.value) == release._WAVE9_HOLD
    assert error.value.__context__ is None


def test_publish_verified_wave9_stop_without_repeating_cold_replay(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification as wave,
    )

    stop = SimpleNamespace(artifact_root=tmp_path, assembly=tmp_path)
    monkeypatch.setattr(
        wave, "verify_wave9_stop", lambda root: pytest.fail("unexpected repeat")
    )
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification_release as scoped,
    )

    receipt = {"fixture": 1}
    monkeypatch.setattr(scoped, "COUNTS_SHA256", _hash(_json(receipt)))
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", _hash(b"selection"))
    monkeypatch.setattr(
        release,
        "run_wave9_contributor_exclusion",
        lambda *a, **k: (b"selection", receipt),
    )
    assert release.publish_wave9_exclusion(stop) == 0
    monkeypatch.setattr(
        release,
        "run_wave9_contributor_exclusion",
        lambda *a, **kw: pytest.fail("repeated live exclusion"),
    )
    assert release.publish_wave9_exclusion(stop) == 0
    folder = tmp_path / wave.RUN_NAME / "exclusion"
    assert (folder / "survivors.jsonl").read_bytes() == b"selection"
    counts = folder / "counts.json"
    alternative = tmp_path / "private-name"
    counts.rename(alternative)
    counts.symlink_to(alternative)
    assert release.publish_wave9_exclusion(stop) == 1
    assert counts.is_symlink()
    assert (folder.parent / "hold/status.json").read_bytes() == _json(
        {"stage": "exclusion", "decision": "hold"}
    )


@pytest.mark.parametrize("sealed", [False, True])
def test_wave9_exclusion_failure_persists_preexport_hold(tmp_path, monkeypatch, sealed):
    import fcntl
    import os
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification as wave,
    )

    run = tmp_path / wave.RUN_NAME
    run.mkdir()
    if sealed:
        (run / "wave10-initial").mkdir()
    stop = SimpleNamespace(artifact_root=tmp_path, assembly=tmp_path)
    locks = []

    def fail(*args, **kwargs):
        fd = os.open(run, os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                locks.append(True)
            else:
                locks.append(False)
        finally:
            os.close(fd)
        raise ValueError("private diagnostic")

    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", fail)
    for _ in range(2):
        assert release.publish_wave9_exclusion(stop) == 1
    assert locks == ([] if sealed else [True])
    assert (run / "hold").exists() == (not sealed)
    if not sealed:
        assert (run / "hold/status.json").read_bytes() == _json(
            {"stage": "exclusion", "decision": "hold"}
        )


def test_wave9_missing_exclusion_after_assembly_is_held(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification as wave,
    )

    run = tmp_path / wave.RUN_NAME
    (run / "assembly").mkdir(parents=True)
    stop = SimpleNamespace(artifact_root=tmp_path, assembly=tmp_path)
    monkeypatch.setenv("NAICS_EMBEDDER_REPO", str(tmp_path))
    monkeypatch.setattr(
        release,
        "run_wave9_contributor_exclusion",
        lambda *a, **kw: pytest.fail("retried after assembly"),
    )
    assert release.publish_wave9_exclusion(stop) == 1
    assert (run / "hold/status.json").is_file()
    assert not (run / "exclusion").exists()


@pytest.mark.parametrize("filename", ["counts.json", "survivors.jsonl", "unexpected"])
def test_wave9_conflicting_exclusion_preserves_bytes_and_holds(
    tmp_path, monkeypatch, filename
):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification as wave,
    )
    from labor_market_embeddings.synthetic_naics import (
        scale_wave9_requalification_release as scoped,
    )

    run = tmp_path / wave.RUN_NAME
    exclusion = run / "exclusion"
    exclusion.mkdir(parents=True)
    payloads = {"counts.json": _json({"fixture": 1}), "survivors.jsonl": b"selection"}
    monkeypatch.setattr(scoped, "COUNTS_SHA256", _hash(payloads["counts.json"]))
    monkeypatch.setattr(scoped, "SURVIVOR_SHA256", _hash(payloads["survivors.jsonl"]))
    for name, raw in payloads.items():
        (exclusion / name).write_bytes(raw)
    changed = exclusion / filename
    changed.write_bytes(b"altered")
    worker = Mock()
    monkeypatch.setattr(release, "run_wave9_contributor_exclusion", worker)
    stop = SimpleNamespace(artifact_root=tmp_path, assembly=tmp_path)
    assert release.publish_wave9_exclusion(stop) == 1
    assert changed.read_bytes() == b"altered"
    assert (run / "hold/status.json").read_bytes() == _json(
        {"stage": "exclusion", "decision": "hold"}
    )
    if filename in payloads:
        changed.write_bytes(payloads[filename])
    else:
        changed.unlink()
    assert release.publish_wave9_exclusion(stop) == 1
    worker.assert_not_called()
