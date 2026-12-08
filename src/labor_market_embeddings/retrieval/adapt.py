"""Fit a fixed endpoint on already admitted and normalized Stage 5 examples."""
import json
from collections import Counter, defaultdict
from hashlib import file_digest, sha256
from pathlib import Path
from random import Random
from time import perf_counter
from uuid import UUID, uuid4

import polars as pl

from ..growth.hf_text import MODEL, REVISION, WINDOW, SentenceBackend
from .candidates import CandidateManifest, _canonical_json
from .references import Encoder, _field_documents, _normalize

RECIPE = {
    "model": MODEL, "revision": REVISION, "window": WINDOW, "dimensions": 384,
    "pooling": "attention-mask mean", "normalization": "L2", "dtype": "float32",
    "objective": "cross entropy on cosine logits", "positive": "official title and definition",
    "temperature": 0.05, "batch_size": 32, "updates": 500, "seed": 0,
    "optimizer": "AdamW", "learning_rate": 2e-5, "weight_decay": 0.01,
    "max_grad_norm": 1.0,
}


def validate_recipe(recipe):
    if _canonical_json(recipe) != _canonical_json(RECIPE):
        raise ValueError("Incompatible adaptation recipe")


def _corpus(examples, manifest, config):
    validate_recipe(config.get("adaptation"))
    if manifest.content_digest() != manifest.digest or manifest.digest != config.get("candidate_digest"):
        raise ValueError("Candidate manifest pin mismatch")
    columns = ["example_id", "description", "code"]
    if set(examples.columns) != set(columns) or any(examples.schema[c] != pl.String for c in columns):
        raise ValueError("Expected only normalized fitting columns")
    rows = examples.select(columns).sort("example_id")
    if rows["example_id"].n_unique() != rows.height:
        raise ValueError("Duplicate fitting example_id")
    fields = _field_documents(manifest, manifest.leaf_codes)
    targets = {code: title + " " + definition for code, title, definition in
               zip(manifest.leaf_codes, fields["title"], fields["definition"], strict=True)
               if title and definition}
    by_code = defaultdict(list)
    for key, text, code in rows.iter_rows():
        if not key or not key.strip() or not _normalize(text) or code not in targets:
            raise ValueError("Unsupported label or empty fitting example")
        by_code[code].append((key, _normalize(text)))
    if len(by_code) < RECIPE["batch_size"]:
        raise ValueError("Too few distinct supported codes for the fixed batch size")
    return rows, by_code, targets


def _hashes(path):
    hashes = {}
    for file in sorted(path.rglob("*")):
        if file.is_symlink():
            raise ValueError("Unexpected symlink in checkpoint")
        if file.is_file():
            with file.open("rb") as stream:
                hashes[file.relative_to(path).as_posix()] = file_digest(stream, "sha256").hexdigest()
    if not hashes or not any(file.endswith(".safetensors") for file in hashes):
        raise ValueError("Incomplete checkpoint")
    return hashes


def _check_model(model):
    if (model.get_embedding_dimension() != 384 or model.max_seq_length != WINDOW
            or model[1].pooling_mode != "mean"):
        raise ValueError("Invalid checkpoint width, window or pooling")


def _loss(model, queries, positives):
    import torch
    from torch.nn import functional as F

    vectors = []
    tokens = 0
    for texts in (queries, positives):
        features = {k: (v.to(model.device) if torch.is_tensor(v) else v) for k, v in model.tokenize(texts).items()}
        tokens += int(features["attention_mask"].sum().item())
        output = model(features)["sentence_embedding"]
        vectors.append(F.normalize(output, dim=1))
    logits = vectors[0] @ vectors[1].T / RECIPE["temperature"]
    return F.cross_entropy(logits, torch.arange(len(queries), device=model.device)), tokens


def _fit(rows, by_code, targets, device, checkpoint):
    import torch

    torch.manual_seed(RECIPE["seed"])
    rng = Random(RECIPE["seed"])
    model = SentenceBackend().load_base(device)
    _check_model(model)
    model.requires_grad_(True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=RECIPE["learning_rate"],
                                  weight_decay=RECIPE["weight_decay"])
    codes = sorted(by_code)
    exposure = Counter()
    order = sha256()
    tokens = 0
    probe = None
    # Track one fixed parameter throughout fitting without copying the entire encoder.
    tracked_name, tracked = next(model.named_parameters())
    original = tracked.detach().clone()
    start = perf_counter()
    for _ in range(RECIPE["updates"]):
        selected = rng.sample(codes, RECIPE["batch_size"])
        entries = [rng.choice(by_code[code]) for code in selected]
        queries = [text for _, text in entries]
        positives = [targets[code] for code in selected]
        if probe is None:
            probe = (queries, positives)
            model.eval()
            with torch.no_grad():
                initial = _loss(model, *probe)[0].item()
        model.train()
        optimizer.zero_grad()
        loss, count = _loss(model, queries, positives)
        if not torch.isfinite(loss):
            raise ValueError("Nonfinite adaptation loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), RECIPE["max_grad_norm"], error_if_nonfinite=True)
        optimizer.step()
        tokens += count
        exposure.update(selected)
        order.update(_canonical_json([key for key, _ in entries]))
    model.eval()
    with torch.no_grad():
        final = _loss(model, *probe)[0]
        delta = (tracked - original).abs().max()
        if not torch.isfinite(final) or not torch.isfinite(delta) or delta <= 0:
            raise ValueError("Invalid numerical endpoint")
    elapsed = perf_counter() - start
    model.save_pretrained(str(checkpoint), safe_serialization=True)
    return dict(updates=RECIPE["updates"], examples=exposure.total(), tokens=tokens,
                exposure_by_code=dict(exposure), available_examples=rows.height,
                available_codes=len(by_code), order_digest=order.hexdigest(),
                initial_probe_loss=initial, final_probe_loss=final.item(),
                tracked_parameter=tracked_name, max_parameter_update=delta.item(),
                device=str(model.device), device_seconds=elapsed)


def _write(run, receipt):
    temporary = run / "receipt.tmp"
    temporary.write_bytes(_canonical_json(receipt))
    temporary.replace(run / "receipt.json")


def fit_adapted_encoder(examples: pl.DataFrame, manifest: CandidateManifest, *,
                        config: dict, device: str, out: Path) -> dict:
    """Start a new run from the pinned encoder after the caller authorizes the source."""
    rows, by_code, targets = _corpus(examples, manifest, config)
    run_id = uuid4().hex
    run = out / run_id
    run.mkdir(parents=True)
    receipt = dict(format=1, status="failed", reason="incomplete", run_id=run_id,
                   candidate_digest=manifest.digest, recipe=RECIPE.copy(), dimensions=384,
                   corpus_digest=sha256(rows.write_json().encode()).hexdigest())
    _write(run, receipt)
    checkpoint = run / "checkpoint"
    try:
        budget = _fit(rows, by_code, targets, device, checkpoint)
        hashes = _hashes(checkpoint)
    except Exception as exc:
        _write(run, {**receipt, "reason": type(exc).__name__})
        raise
    del receipt["reason"]
    receipt.update(status="complete", **budget, checkpoint_files=hashes,
                   checkpoint_digest=sha256(_canonical_json(hashes)).hexdigest())
    _write(run, receipt)
    return receipt


def load_adapted_encoder(out: Path, receipt: dict, *, device: str) -> Encoder:
    """Verify a run against the independently pinned receipt before loading its export."""
    from sentence_transformers import SentenceTransformer

    run_id = receipt.get("run_id")
    if not isinstance(run_id, str) or UUID(run_id).hex != run_id:
        raise ValueError("Invalid checkpoint run id")
    run = out / run_id
    if (run.is_symlink() or receipt.get("status") != "complete" or receipt.get("format") != 1
            or receipt.get("dimensions") != 384 or json.loads((run / "receipt.json").read_bytes()) != receipt):
        raise ValueError("Invalid checkpoint receipt")
    validate_recipe(receipt.get("recipe"))
    checkpoint = run / "checkpoint"
    hashes = _hashes(checkpoint)
    if (checkpoint.is_symlink() or hashes != receipt.get("checkpoint_files")
            or sha256(_canonical_json(hashes)).hexdigest() != receipt.get("checkpoint_digest")):
        raise ValueError("Invalid checkpoint hashes")
    model = SentenceTransformer(str(checkpoint), device=device, local_files_only=True)
    _check_model(model)
    backend = SentenceBackend()

    def encode(texts):
        return backend.encode(model, list(texts))

    encode.device = str(model.device)
    return encode
