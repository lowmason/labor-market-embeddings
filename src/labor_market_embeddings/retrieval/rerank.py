"""Rerank a frozen NAICS shortlist with one shared pass of pair logits."""

import platform
from collections import defaultdict
from collections.abc import Callable, Sequence
from copy import deepcopy
from functools import partial
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import polars as pl
from scipy.special import expit

from ..synthetic_naics.inputs import _ALLOWED_ROLES
from .adapt import validate_recipe
from .candidates import CandidateManifest, _canonical_json
from .references import _FIELDS, _RANK_SCHEMA, RankBatch, _normalize
from .scorecard import _hierarchy
from .shortlist import BoundedArm, CandidateLists, _digest, _statuses, _validate_lists

PairScorer = Callable[[Sequence[tuple[str, str]]], Sequence[float]]

_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
_WINDOW = 256
_BATCH_SIZE = 32
_PENALTY = 0.15
_TRUNCATION = "longest_first"
_PINS = {
    "model": {"id": _MODEL, "revision": _REVISION, "weights": "safetensors", "dtype": "float32"},
    "rendering": {
        "input": "description",
        "fields": list(_FIELDS),
        "normalization": "NFKC and collapsed whitespace",
        "layout": "title-cased field headings; snippets joined by space; fields separated by newline",
    },
    "inference": {
        "max_tokens": _WINDOW, "truncation": _TRUNCATION, "truncation_side": "right",
        "batch_size": _BATCH_SIZE, "warmup_batches": 0,
    },
    "recipe": {
        "original": "reference scores and order",
        "cross_encoder": "descending sigmoid relevance",
        "listwise": "greedy relevance minus penalty if an earlier selection shares the official group",
        "industry_group_level": 4,
        "same_group_penalty": _PENALTY,
        "confidence": "first score minus second score in arm order",
        "tie": "ascending code for learned arms",
        "failure": "refer affected case for malformed logits or recognized scoring failure",
    },
    "model_tuning_trials": 0,
}


class PairScoringError(RuntimeError):
    """Recognized scoring failure that applies only to the input pairs."""

    def __init__(self, message: str = "Pair scoring failed", *, truncated: int = 0):
        super().__init__(message)
        self.truncated = truncated


def _validate_config(config):
    recipe = {name: value for name, value in config.items() if name not in {"candidate_digest", "adaptation"}}
    if _canonical_json(recipe) != _canonical_json(_PINS):
        raise ValueError("Incompatible NAICS reranking configuration")
    if "adaptation" in config:
        validate_recipe(config["adaptation"])
    digest = config.get("candidate_digest")
    if not isinstance(digest, str) or not digest.strip():
        raise ValueError("A candidate manifest digest pin is required")


class _LocalPairScorer:
    def __init__(self, model, tokenizer, device, torch):
        self.model = model
        self.tokenizer = tokenizer
        self.device = device
        self.torch = torch
        self.hardware = {"machine": platform.machine(), "processor": platform.processor()}
        if device.type == "cuda":
            self.hardware["accelerator"] = torch.cuda.get_device_name(device)
        elif device.type == "mps":
            self.hardware["accelerator"] = "Apple Metal Performance Shaders"

    def __call__(self, pairs):
        logits, _ = self.score_with_truncation(pairs)
        return logits

    def score_with_truncation(self, pairs):
        if not pairs:
            return [], 0
        if len(pairs) > _BATCH_SIZE:
            raise ValueError("Pair batch exceeds the pinned batch size")
        queries, documents = map(list, zip(*pairs, strict=True))
        truncated = 0
        try:
            lengths = self.tokenizer(
                queries, documents, truncation=False, padding=False, return_length=True, verbose=False,
            )["length"]
            truncated = sum(length > _WINDOW for length in lengths)
            tokens = self.tokenizer(
                queries, documents, max_length=_WINDOW, truncation=_TRUNCATION,
                padding=True, return_tensors="pt",
            ).to(self.device)
            with self.torch.inference_mode():
                logits = self.model(**tokens).logits
            if logits.shape != (len(pairs), 1) or logits.dtype != self.torch.float32:
                raise ValueError("Pinned model must return one FP32 logit per pair")
            # The device-to-host copy waits for the logits before the scoring timer stops.
            return logits[:, 0].cpu().tolist(), truncated
        except self.torch.OutOfMemoryError as exc:
            raise PairScoringError("Pair scoring ran out of device memory", truncated=truncated) from exc


def load_pair_scorer(config: dict, *, device: str) -> PairScorer:
    """Load the pinned local safetensors checkpoint in FP32 evaluation mode."""
    _validate_config(config)
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    local = snapshot_download(
        repo_id=_MODEL, revision=_REVISION, local_files_only=True,
        allow_patterns=["config.json", "model.safetensors", "special_tokens_map.json",
                        "tokenizer.json", "tokenizer_config.json", "vocab.txt"],
    )
    snapshot = Path(local).resolve(strict=True)
    expected = (f"models--{_MODEL.replace('/', '--')}", "snapshots", _REVISION)
    if snapshot.parts[-3:] != expected or not (snapshot / "model.safetensors").is_file():
        raise ValueError("Incompatible pinned cross-encoder snapshot")
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
    if tokenizer.truncation_side != _PINS["inference"]["truncation_side"]:
        raise ValueError("Incompatible pinned tokenizer truncation side")
    model = AutoModelForSequenceClassification.from_pretrained(
        snapshot, use_safetensors=True, trust_remote_code=False, local_files_only=True, dtype=torch.float32,
    )
    if model.config.num_labels != 1 or model.config.max_position_embeddings < _WINDOW:
        raise ValueError("Incompatible pinned cross-encoder model configuration")
    target = torch.device(device)
    model = model.to(target, dtype=torch.float32).requires_grad_(False).eval()
    return _LocalPairScorer(model, tokenizer, target, torch)


def _validated_inputs(queries, candidates, manifest, config):
    _validate_config(config)
    if manifest.digest != config["candidate_digest"] or candidates.candidate_digest != manifest.digest:
        raise ValueError("Incompatible candidate manifest digest pin")
    if manifest.content_digest() != manifest.digest:
        raise ValueError("Incompatible candidate manifest content")
    statuses, keys, ranked_keys = _statuses(candidates.query_status)
    inputs, _ = _validate_lists(candidates.inputs, ranked_keys, manifest.leaf_codes)
    if candidates.digest != _digest(
        inputs, statuses, candidates.arm, manifest.digest, candidates.scorer_digest,
    ):
        raise ValueError("Candidate shortlist or provenance differs from its pin")

    if queries.schema.get("case_id") != pl.String or queries.schema.get("description") not in (pl.String, pl.Null):
        raise ValueError("Expected string query keys and descriptions")
    case_keys = queries["case_id"]
    if case_keys.null_count() or case_keys.n_unique() != queries.height or set(case_keys) != keys:
        raise ValueError("Queries must cover the exact eligible case universe with unique case keys")
    descriptions = {case: _normalize(text) for case, text in queries.select("case_id", "description").iter_rows()}
    if {case for case, text in descriptions.items() if text} != ranked_keys:
        raise ValueError("Query scorable status differs from the pinned shortlist")
    return inputs, statuses, descriptions


def _group_codes(manifest, codes):
    levels, paths = _hierarchy(manifest)
    groups = {}
    for code in codes:
        ancestors = [node for node in paths[code] if levels[node] == _PINS["recipe"]["industry_group_level"]]
        if len(ancestors) != 1:
            raise ValueError("Expected one official four-digit industry group per leaf")
        groups[code] = ancestors[0]
    return groups


def _documents(manifest, codes):
    snippets = defaultdict(lambda: defaultdict(list))
    fields = manifest.fields.filter(
        pl.col("code").is_in(codes)
        & pl.col("field").is_in(_FIELDS)
        & ((pl.col("field") != "index") | pl.col("role").is_in(_ALLOWED_ROLES)),
    )
    for code, field, text in fields.select("code", "field", "text").iter_rows():
        if normalized := _normalize(text):
            snippets[code][field].append(normalized)
    documents = {
        code: "\n".join(
            f"{field.title()}: {' '.join(snippets[code][field])}" for field in _FIELDS if snippets[code][field]
        )
        for code in codes
    }
    if any(not document for document in documents.values()):
        raise ValueError("Shortlist leaf lacks eligible manifest text")
    return documents


def _relevance(score_pairs, pairs):
    try:
        raw_logits, truncated = score_pairs(pairs)
    except PairScoringError as exc:
        return None, exc.truncated
    except FloatingPointError:
        return None, 0
    try:
        logits = np.asarray(raw_logits)
    except (TypeError, ValueError, OverflowError):
        return None, truncated
    if logits.shape != (len(pairs),) or logits.dtype.kind not in "fiu" or not np.isfinite(logits).all():
        return None, truncated
    return expit(logits.astype(np.float64)), truncated


def _with_truncation(score_pairs, pairs):
    return score_pairs(pairs), 0


def _listwise_order(relevance, groups):
    remaining = dict(relevance)
    selected_groups = set()
    output = []
    while remaining:
        code, score = min(
            ((code, score - _PENALTY if groups[code] in selected_groups else score)
             for code, score in remaining.items()),
            key=lambda item: (-item[1], item[0]),
        )
        output.append((code, score))
        selected_groups.add(groups[code])
        del remaining[code]
    return output


def _case_orders(inputs, descriptions, documents, groups, score_pairs, names):
    original, cross, listwise = {}, {}, {}
    pair_seconds = scoring_seconds = cross_seconds = listwise_seconds = 0.0
    pair_count = truncated_total = 0
    started = perf_counter()
    partitions = inputs.partition_by("case_id", as_dict=True)
    partition_seconds = perf_counter() - started
    for (case,), ranks in partitions.items():
        original[case] = ranks.select("code", "score").rows()
        started = perf_counter()
        codes = ranks["code"].to_list()
        pairs = [(descriptions[case], documents[code]) for code in codes]
        pair_count += len(pairs)
        pair_seconds += perf_counter() - started
        started = perf_counter()
        relevance, truncated = _relevance(score_pairs, pairs)
        by_code = dict(zip(codes, relevance.tolist(), strict=True)) if relevance is not None else None
        scoring_seconds += perf_counter() - started
        truncated_total += truncated
        if by_code is None:
            continue

        started = perf_counter()
        if "cross_encoder" in names:
            cross[case] = sorted(by_code.items(), key=lambda item: (-item[1], item[0]))
        cross_seconds += perf_counter() - started
        started = perf_counter()
        if "listwise" in names:
            listwise[case] = _listwise_order(by_code, groups)
        listwise_seconds += perf_counter() - started

    timings = {"scoring_seconds": scoring_seconds, "cross_encoder_seconds": cross_seconds,
               "listwise_seconds": listwise_seconds, "pair_construction_seconds": pair_seconds,
               "partition_seconds": partition_seconds}
    return (original, cross, listwise), pair_count, truncated_total, timings


def _arm_frames(name, orders, cases):
    statuses = pl.DataFrame([
        (case, "ranked", orders[case][0][1] - orders[case][1][1]) if case in orders else (case, "unscorable", None)
        for case in cases
    ], schema={"case_id": pl.String, "status": pl.String, "score_gap": pl.Float64}, orient="row")
    ranks = pl.DataFrame([
        (case, name, code, rank, score)
        for case, order in orders.items() for rank, (code, score) in enumerate(order, 1)
    ], schema=_RANK_SCHEMA, orient="row")
    return ranks, statuses


def _arm(name, frames, candidates, pins, runtime, added_seconds, assembly_seconds):
    ranks, statuses = frames
    scorer = {**deepcopy(pins), "arm": name}
    semantic = {
        **scorer,
        "scorer_digest": sha256(_canonical_json(scorer)).hexdigest(),
        "candidate_list_digest": candidates.digest,
    }
    telemetry = {
        **runtime, "added_reranking_seconds": added_seconds, "output_assembly_seconds": assembly_seconds,
        "ranked_case_count": statuses.filter(pl.col("status") == "ranked").height,
    }
    receipt = {**semantic, "semantic_digest": sha256(_canonical_json(semantic)).hexdigest(), "runtime": telemetry}
    return BoundedArm(name, candidates, RankBatch(ranks, statuses, telemetry), receipt)


def rerank(
    queries: pl.DataFrame, candidates: CandidateLists, manifest: CandidateManifest, *,
    score_pairs: PairScorer, config: dict, authorized_arms=("original", "cross_encoder", "listwise"),
) -> tuple[BoundedArm, ...]:
    """Return the reference, cross-encoder, and listwise orders over the same candidates."""
    names = tuple(authorized_arms)
    if ("original" not in names or not set(names) <= {"original", "cross_encoder", "listwise"}
            or not set(names) & {"cross_encoder", "listwise"} or len(set(names)) != len(names)):
        raise ValueError("Expected original and assigned learned orders")
    started = perf_counter()
    inputs, statuses, descriptions = _validated_inputs(queries, candidates, manifest, config)
    validated = perf_counter()
    codes = inputs["code"].unique().to_list()
    groups = _group_codes(manifest, codes) if codes and "listwise" in names else {}
    documents = _documents(manifest, codes) if codes else {}
    rendered = perf_counter()

    local = score_pairs if isinstance(score_pairs, _LocalPairScorer) else None
    score_with_counts = local.score_with_truncation if local else partial(_with_truncation, score_pairs)
    (original, cross, listwise), pair_count, truncated, timings = _case_orders(
        inputs, descriptions, documents, groups, score_with_counts, names,
    )
    orders_by_name = {"original": original, "cross_encoder": cross, "listwise": listwise}
    frames = {}
    assembly = {}
    for name in names:
        assembly_started = perf_counter()
        frames[name] = _arm_frames(name, orders_by_name[name], statuses["case_id"])
        assembly[name] = perf_counter() - assembly_started
    elapsed = perf_counter() - started
    preparation = validated - started + timings["partition_seconds"]
    rendering = rendered - validated
    runtime = {
        **timings,
        "elapsed_seconds": elapsed,
        "preparation_seconds": preparation,
        "rendering_seconds": rendering,
        "device": str(local.device) if local else "injected",
        "dtype": _PINS["model"]["dtype"] if local else None,
        "hardware": local.hardware.copy() if local else {
            "machine": platform.machine(), "processor": platform.processor(),
        },
        "warmup_batches": _PINS["inference"]["warmup_batches"],
        "batch_size": _BATCH_SIZE,
        "batch_count": len(original),
        "case_count": statuses.height,
        "scorable_case_count": len(original),
        "failed_case_count": len(original) - max(len(cross), len(listwise)),
        "pair_count": pair_count,
        "pair_truncation_count": truncated if local else None,
    }
    pins = {
        **_PINS,
        "candidate_digest": manifest.digest,
        "reference_arm": candidates.arm,
        "reference_scorer_digest": candidates.scorer_digest,
        "scorer_backend": "local_checkpoint" if local else "injected",
    }
    shared_seconds = preparation + rendering + timings["pair_construction_seconds"] + timings["scoring_seconds"]
    return tuple(
        _arm(name, frames[name], candidates, pins, runtime,
             0.0 if name == "original" else shared_seconds + timings[name + "_seconds"] + assembly[name],
             assembly[name])
        for name in names
    )
