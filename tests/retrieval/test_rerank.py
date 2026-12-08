"""Matched-list reranking checks on authored inputs."""

import json
import sys
from dataclasses import replace
from math import log
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import polars as pl
import pytest

from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import RankBatch
from labor_market_embeddings.retrieval.rerank import PairScoringError, load_pair_scorer, rerank
from labor_market_embeddings.retrieval.shortlist import take_candidates

A, B, C = "311111", "311119", "311211"
LEAVES = (A, B, C, "311212", "311213", "311221", "311224", "311225", "311230",
          "311313", "311314", "311340", "311351", "311352", "311411", "311412",
          "311421", "311422", "311423", "311511")


def _inputs(*, reverse=False, redirect_group=False):
    leaf_parents = ["31111", "31111", "31121", "31121", "31121", "31122", "31122",
                    "31122", "31123", "31131", "31131", "31134", "31135", "31135",
                    "31141", "31141", "31142", "31142", "31142", "31151"]
    industry_groups = {
        "31111": "3111", "31121": "3112", "31122": "3112", "31123": "3112",
        "31131": "3113", "31134": "3113", "31135": "3113", "31141": "3114",
        "31142": "3114", "31151": "3115",
    }
    nodes = [(leaf, parent, 6) for leaf, parent in zip(LEAVES, leaf_parents, strict=True)]
    if redirect_group:
        industry_groups["31111"] = "3112"
    nodes.extend((parent, group, 5) for parent, group in industry_groups.items())
    nodes.extend((group, None, 4) for group in sorted({"3111", *industry_groups.values()}))
    fields = [(leaf, "title", f"Sample {leaf}", None) for leaf in LEAVES]
    fields.extend([
        (A, "definition", "Ａ  definition", None), (A, "example", "An example", None),
        (A, "index", "First", "training"), (A, "index", "Second", "examples"),
        (A, "index", "Reserved", "validation"), (A, "exclusion", "Excluded", None),
    ])
    manifest = CandidateManifest(
        pl.DataFrame(nodes, schema=["code", "parent_code", "level"], orient="row"),
        pl.DataFrame(fields, schema=["code", "field", "text", "role"], orient="row"),
        pl.DataFrame(), "",
    )
    manifest = replace(manifest, digest=manifest.content_digest())
    queries = pl.DataFrame({
        "case_id": ["first", "blank", "second"],
        "description": ["  Ａ\ndescription ", None, "Second description"],
        "label": ["unused"] * 3,
    })
    ranks = pl.DataFrame([
        (case, "bm25", code, rank, 10.0 / rank)
        for case in ("first", "second")
        for rank, code in enumerate(reversed(LEAVES) if reverse else LEAVES, 1)
    ], schema=["case_id", "arm", "code", "rank", "score"], orient="row")
    status = pl.DataFrame({"case_id": ["first", "blank", "second"],
                           "status": ["ranked", "unscorable", "ranked"]})
    candidates = take_candidates(RankBatch(ranks, status, {}), manifest, arm="bm25", scorer_digest="fixture")
    config = json.loads((Path(__file__).resolve().parents[2] / "config/naics_shortlist_2022.json").read_text())
    config["candidate_digest"] = manifest.digest
    return queries, candidates, manifest, config


def _run(inputs, scorer):
    queries, candidates, manifest, config = inputs
    return rerank(queries, candidates, manifest, score_pairs=scorer, config=config)


def _ranks(arm, case="first"):
    return arm.ranked.rankings.filter(pl.col("case_id") == case)


def _logits():
    relevance = [0.90, 0.85, 0.80] + [0.60 - i * 0.02 for i in range(17)]
    return [log(value / (1 - value)) for value in relevance]


def test_same_input_and_context_changes_order():
    inputs = _inputs()
    original, cross, listwise = _run(inputs, lambda pairs: _logits())
    assert [arm.arm for arm in (original, cross, listwise)] == ["original", "cross_encoder", "listwise"]
    assert {arm.candidates.digest for arm in (original, cross, listwise)} == {inputs[1].digest}
    assert _ranks(original)["score"].to_list()[:2] == [10.0, 5.0]
    assert _ranks(cross)["code"].to_list() == list(LEAVES)
    assert _ranks(listwise)["code"].to_list()[:3] == [A, C, B]
    assert set(_ranks(listwise)["code"]) == set(LEAVES)
    assert _ranks(listwise)["score"].to_list()[:3] == pytest.approx([0.90, 0.80, 0.70])
    for arm, expected in zip((original, cross, listwise), [5.0, 0.05, 0.10], strict=True):
        assert arm.ranked.query_status.filter(pl.col("case_id") == "first")["score_gap"].item() == pytest.approx(expected)


def test_tied_scores_replay_by_code():
    inputs = _inputs(reverse=True)
    first = _run(inputs, lambda pairs: [0.0] * len(pairs))
    second = _run(inputs, lambda pairs: [0.0] * len(pairs))
    assert _ranks(first[0])["code"].to_list() == list(reversed(LEAVES))
    assert _ranks(first[1])["code"].to_list() == sorted(LEAVES)
    assert _ranks(first[2])["code"].to_list()[:5] == [A, C, "311313", "311411", "311511"]
    for left, right in zip(first, second, strict=True):
        assert left.ranked.rankings.equals(right.ranked.rankings)
        assert left.receipt["semantic_digest"] == right.receipt["semantic_digest"]


@pytest.mark.parametrize("failure", ["nonfinite", "short", "recognized", "ragged", "nonnumeric"])
def test_nonfinite_case_refers_only_affected_arms(failure):
    def score(pairs):
        values = _logits()
        if pairs[0][0] == "A description":
            if failure == "recognized":
                raise PairScoringError("recognized scoring failure")
            if failure == "short":
                return values[:-1]
            if failure == "ragged":
                return [*values[:-1], [1.0, 2.0]]
            if failure == "nonnumeric":
                return ["0"] * len(values)
            values[0] = float("nan")
        return values

    original, cross, listwise = _run(_inputs(), score)
    assert original.ranked.query_status["status"].to_list() == ["unscorable", "ranked", "ranked"]
    for arm in (cross, listwise):
        assert arm.ranked.query_status["status"].to_list() == ["unscorable", "unscorable", "ranked"]
        assert _ranks(arm).is_empty()
        assert _ranks(arm, "second").height == 20
        assert arm.candidates.inputs.height == 40


def test_receipt_pins_latency_and_pair_budget(monkeypatch):
    ticks = iter(range(100))
    monkeypatch.setattr("labor_market_embeddings.retrieval.rerank.perf_counter", lambda: next(ticks))
    seen = []

    def score(pairs):
        seen.extend(pairs)
        return _logits()

    inputs = _inputs()
    *_, listwise = _run(inputs, score)
    assert len(seen) == 40
    assert seen[0] == ("A description", "Title: Sample 311111\nDefinition: A definition\n"
                       "Example: An example\nIndex: First Second")
    assert all(query in {"A description", "Second description"} for query, _ in seen)
    runtime = listwise.receipt["runtime"]
    assert runtime["pair_count"] == 40
    assert runtime["batch_count"] == 2
    assert runtime["batch_size"] == 32
    assert runtime["case_count"] == 3
    assert runtime["scoring_seconds"] == 2
    assert runtime["listwise_seconds"] == 2
    assert runtime["added_reranking_seconds"] > 0
    assert listwise.receipt["model_tuning_trials"] == 0
    assert listwise.receipt["candidate_list_digest"] == inputs[1].digest
    assert listwise.receipt["candidate_digest"] == inputs[2].digest


@pytest.mark.parametrize("invalid", ["config", "manifest", "list_content", "query_status", "case_universe"])
def test_incompatible_inputs_refuse_before_scoring(invalid):
    queries, candidates, manifest, config = _inputs()
    if invalid == "config":
        config["model"]["revision"] = "main"
    elif invalid == "manifest":
        config["candidate_digest"] = "different"
    elif invalid == "list_content":
        candidates = replace(candidates, inputs=candidates.inputs.with_columns(pl.col("score") * 2))
    elif invalid == "query_status":
        queries = queries.with_columns(pl.lit("").alias("description"))
    else:
        queries = queries.filter(pl.col("case_id") != "blank")

    def should_not_score(pairs):
        pytest.fail("incompatible inputs reached the scorer")

    with pytest.raises(ValueError):
        _run((queries, candidates, manifest, config), should_not_score)


def test_scorer_identity_is_stable_across_candidate_lists():
    first = _run(_inputs(), lambda pairs: _logits())
    second = _run(_inputs(reverse=True), lambda pairs: _logits())
    for left, right in zip(first, second, strict=True):
        assert left.receipt["scorer_digest"] == right.receipt["scorer_digest"]
        assert left.receipt["semantic_digest"] != right.receipt["semantic_digest"]
    assert len({arm.receipt["scorer_digest"] for arm in first}) == 3


def test_empty_case_remains_unscorable_without_scoring():
    queries, candidates, manifest, config = _inputs()
    blank = queries.filter(pl.col("case_id") == "blank")
    candidates = take_candidates(
        RankBatch(candidates.inputs.clear().with_columns(pl.lit("bm25").alias("arm")),
                  candidates.query_status.filter(pl.col("case_id") == "blank"), {}),
        manifest, arm="bm25", scorer_digest="fixture",
    )
    for arm in _run((blank, candidates, manifest, config), lambda pairs: pytest.fail("scored blank case")):
        assert arm.ranked.rankings.is_empty()
        assert arm.ranked.query_status.rows() == [("blank", "unscorable", None)]
        assert arm.receipt["runtime"]["pair_count"] == 0


def test_listwise_reads_official_parent_links():
    # Redirect the fixture link so string-prefix grouping and tree grouping disagree.
    arms = _run(_inputs(redirect_group=True), lambda pairs: _logits())
    assert _ranks(arms[2])["code"].to_list()[:3] == [A, B, C]
    assert _ranks(arms[2])["score"].to_list()[:3] == pytest.approx([0.90, 0.70, 0.65])


def test_local_backend_records_per_run_truncation():
    from labor_market_embeddings.retrieval.rerank import _LocalPairScorer

    class FixtureBackend(_LocalPairScorer):
        def __init__(self):
            self.device = "cpu"
            self.hardware = {"machine": "fixture-machine"}

        def score_with_truncation(self, pairs):
            return _logits(), 2

    scorer = FixtureBackend()
    for _ in range(2):
        _, _, listwise = _run(_inputs(), scorer)
        receipt = listwise.receipt
        assert receipt["scorer_backend"] == "local_checkpoint"
        assert receipt["runtime"]["pair_truncation_count"] == 4
        assert receipt["runtime"]["device"] == "cpu"
        assert receipt["runtime"]["dtype"] == "float32"
        assert receipt["runtime"]["hardware"] == {"machine": "fixture-machine"}
        assert receipt["runtime"]["warmup_batches"] == 0


@pytest.mark.parametrize("change", ["compatible", "snapshot", "tokenizer", "model"])
def test_load_pair_scorer_pins_local_artifact(change, monkeypatch, tmp_path):
    config = _inputs()[3]
    repo = "cross-encoder/ms-marco-MiniLM-L6-v2"
    revision = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
    snapshot = tmp_path / "models--cross-encoder--ms-marco-MiniLM-L6-v2" / "snapshots" / (
        "main" if change == "snapshot" else revision
    )
    snapshot.mkdir(parents=True)
    (snapshot / "model.safetensors").touch()
    model = Mock(config=SimpleNamespace(num_labels=2 if change == "model" else 1, max_position_embeddings=512))
    model.to.return_value = model.requires_grad_.return_value = model.eval.return_value = model
    tokenizer = Mock(truncation_side="left" if change == "tokenizer" else "right")
    tokenizer_loader = Mock(return_value=tokenizer)
    model_loader = Mock(return_value=model)
    download = Mock(return_value=str(snapshot))
    fp32 = object()
    device = SimpleNamespace(type="cpu")
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32=fp32, device=Mock(return_value=device)))
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(snapshot_download=download))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=SimpleNamespace(from_pretrained=tokenizer_loader),
        AutoModelForSequenceClassification=SimpleNamespace(from_pretrained=model_loader),
    ))

    if change != "compatible":
        with pytest.raises(ValueError):
            load_pair_scorer(config, device="cpu")
        return

    scorer = load_pair_scorer(config, device="cpu")
    assert callable(scorer)
    assert download.call_args.kwargs["repo_id"] == repo
    assert download.call_args.kwargs["revision"] == revision
    assert download.call_args.kwargs["local_files_only"] is True
    assert "model.safetensors" in download.call_args.kwargs["allow_patterns"]
    tokenizer_loader.assert_called_once_with(snapshot, local_files_only=True, trust_remote_code=False)
    model_loader.assert_called_once_with(
        snapshot, use_safetensors=True, trust_remote_code=False, local_files_only=True, dtype=fp32,
    )
    model.to.assert_called_once_with(device, dtype=fp32)
    model.requires_grad_.assert_called_once_with(False)
    model.eval.assert_called_once_with()


@pytest.mark.parametrize("change", ["compatible", "shape", "dtype"])
def test_local_pair_tokenization_and_inference(change):
    from contextlib import nullcontext

    from labor_market_embeddings.retrieval.rerank import _LocalPairScorer

    fp32 = object()
    device = SimpleNamespace(type="cpu")
    inference = Mock(side_effect=nullcontext)
    torch = SimpleNamespace(float32=fp32, inference_mode=inference, OutOfMemoryError=MemoryError)
    batch = Mock()
    batch.to.return_value = {"input_ids": "encoded"}
    tokenizer = Mock(side_effect=[{"length": [255, 256, 257]}, batch])
    logits = MagicMock(
        shape=(3, 2) if change == "shape" else (3, 1),
        dtype=object() if change == "dtype" else fp32,
    )
    model_output = Mock()
    model_output.logits = logits
    model = Mock(return_value=model_output)
    scorer = _LocalPairScorer(model, tokenizer, device, torch)
    pairs = [("description", f"Title: Sample {code}") for code in LEAVES[:3]]
    if change != "compatible":
        with pytest.raises(ValueError):
            scorer.score_with_truncation(pairs)
        return

    selected = logits.__getitem__.return_value
    selected.cpu.return_value.tolist.return_value = [0.1, 0.2, 0.3]
    scores, truncated = scorer.score_with_truncation(pairs)
    assert scores == [0.1, 0.2, 0.3]
    assert truncated == 1
    assert tokenizer.call_args_list[1].kwargs == {
        "max_length": 256, "truncation": "longest_first", "padding": True, "return_tensors": "pt",
    }
    inference.assert_called_once_with()
    model.assert_called_once_with(input_ids="encoded")
    batch.to.assert_called_once_with(device)
    selected.cpu.assert_called_once_with()


@pytest.mark.parametrize("content", ["nodes", "fields"])
def test_changed_manifest_content_refuses_original_pin(content):
    queries, candidates, manifest, config = _inputs()
    if content == "nodes":
        changed = manifest.nodes.with_columns(
            pl.when(pl.col("code") == "31111").then(pl.lit("3112"))
            .otherwise(pl.col("parent_code")).alias("parent_code"),
        )
    else:
        changed = manifest.fields.with_columns(
            pl.when(pl.col("field") == "title").then(pl.lit("Changed title"))
            .otherwise(pl.col("text")).alias("text"),
        )
    with pytest.raises(ValueError, match="manifest content"):
        _run((queries, candidates, replace(manifest, **{content: changed}), config),
             lambda pairs: pytest.fail("changed manifest reached the scorer"))


def test_reranking_cost_includes_shared_preparation_and_output_assembly(monkeypatch):
    ticks = []

    def clock():
        ticks.append(len(ticks))
        return ticks[-1]

    monkeypatch.setattr("labor_market_embeddings.retrieval.rerank.perf_counter", clock)
    original, cross, listwise = _run(_inputs(), lambda pairs: _logits())
    assert original.receipt["runtime"]["added_reranking_seconds"] == 0
    for arm in (cross, listwise):
        runtime = arm.receipt["runtime"]
        assert runtime["rendering_seconds"] == 1
        assert runtime["pair_construction_seconds"] == 2
        assert runtime["output_assembly_seconds"] == 1
        assert runtime["added_reranking_seconds"] == sum(
            runtime[name] for name in (
                "preparation_seconds", "rendering_seconds", "pair_construction_seconds",
                "scoring_seconds", f"{arm.arm}_seconds", "output_assembly_seconds",
            )
        )
    assert listwise.receipt["runtime"]["elapsed_seconds"] == ticks[-1] - ticks[0]


def test_truncation_count_survives_local_out_of_memory():
    from contextlib import nullcontext

    from labor_market_embeddings.retrieval.rerank import _LocalPairScorer

    fp32 = object()
    torch = SimpleNamespace(float32=fp32, inference_mode=nullcontext, OutOfMemoryError=MemoryError)
    batch = Mock()
    batch.to.return_value = {"input_ids": "encoded"}
    tokenizer = Mock(side_effect=[
        {"length": [257] * 20}, batch, {"length": [256] * 20}, batch,
    ])
    logits = MagicMock(shape=(20, 1), dtype=fp32)
    logits.__getitem__.return_value.cpu.return_value.tolist.return_value = _logits()
    model = Mock(side_effect=[MemoryError("fixture OOM"), SimpleNamespace(logits=logits)])
    scorer = _LocalPairScorer(model, tokenizer, SimpleNamespace(type="cpu"), torch)

    original, cross, listwise = _run(_inputs(), scorer)
    assert original.ranked.rankings.height == 40
    for arm in (cross, listwise):
        assert arm.ranked.rankings.height == 20
        assert arm.receipt["runtime"]["pair_truncation_count"] == 20
        assert arm.receipt["runtime"]["failed_case_count"] == 1
    assert model.call_count == 2
