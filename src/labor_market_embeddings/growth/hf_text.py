"""Pinned MiniLM integration. Optional training libraries load only for real runs."""
import json
from collections import Counter
from hashlib import file_digest, sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

import numpy as np
import polars as pl

from .naics import NaicsData
from .text import (PER_CODE, SEED, AdaptationCorpus, TextProvider, TextVectors,
                   adaptation_manifest, build_adaptation_corpus, training_entries)

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
WINDOW = 256
TRAINING = dict(num_train_epochs=1, per_device_train_batch_size=32, seed=SEED, data_seed=SEED,
                optim="adamw_torch", learning_rate=2e-5, weight_decay=0.01,
                lr_scheduler_type="linear", warmup_steps=0.1, bf16=False, fp16=False,
                eval_strategy="no", save_strategy="no", load_best_model_at_end=False)
RECIPE = dict(training=TRAINING, loss="MultipleNegativesRankingLoss", scale=20.0,
              sampler="NO_DUPLICATES", minimum_batch=2, examples_per_code=PER_CODE,
              window=WINDOW, pooling="attention-mask mean", normalization="L2", dtype="float32")


class ScheduledBatches:
    """Materialize one epoch so the scheduler and loader see the same batches."""

    def __init__(self, batches, batch_size, drop_last):
        self.batches = [batch for batch in batches if len(batch) >= 2]
        self.batch_size = batch_size
        self.drop_last = drop_last

    def __iter__(self):
        return iter(self.batches)

    def __len__(self):
        return len(self.batches)


class SentenceBackend:
    def __init__(self):
        self.snapshot = None

    @property
    def version(self):
        return version("sentence-transformers")

    def load_base(self, device):
        from huggingface_hub import snapshot_download
        from sentence_transformers import SentenceTransformer

        if self.snapshot is None:
            local = snapshot_download(
                repo_id=MODEL, revision=REVISION,
                allow_patterns=["config.json", "config_sentence_transformers.json", "modules.json",
                                "sentence_bert_config.json", "1_Pooling/config.json", "model.safetensors",
                                "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "vocab.txt"],
            )
            snapshot = Path(local).resolve(strict=True)
            expected = (f"models--{MODEL.replace('/', '--')}", "snapshots", REVISION)
            if snapshot.parts[-3:] != expected or not snapshot.is_dir():
                raise ValueError(f"Unexpected pinned MiniLM snapshot: {snapshot}")
            self.snapshot = snapshot
        model = SentenceTransformer(str(self.snapshot), local_files_only=True, device=device)
        if model[1].pooling_mode != "mean":
            raise ValueError("Pinned MiniLM checkpoint must use mean pooling")
        model.max_seq_length = WINDOW
        model.float()
        return model

    def encode(self, model, documents, *, batch_size=None):
        model.requires_grad_(False)
        model.eval()
        lengths = model.tokenizer(documents, truncation=False, padding=False,
                                  return_length=True, verbose=False)["length"]
        batch_options = {} if batch_size is None else {"batch_size": batch_size}
        return (model.encode(documents, normalize_embeddings=True, convert_to_numpy=True,
                             show_progress_bar=False, **batch_options),
                sum(int(n > WINDOW) for n in lengths))

    def fit(self, model, entries, stage, device):
        from datasets import Dataset
        from sentence_transformers import SentenceTransformerTrainer, SentenceTransformerTrainingArguments
        from sentence_transformers.base.sampler import BatchSamplers
        from sentence_transformers.sentence_transformer.losses import MultipleNegativesRankingLoss

        scheduled = []

        class Trainer(SentenceTransformerTrainer):
            def get_batch_sampler(self, dataset, batch_size, drop_last, **kwargs):
                raw = super().get_batch_sampler(dataset, batch_size, drop_last, **kwargs)
                batches = ScheduledBatches(raw, batch_size, drop_last)
                if not batches:
                    raise ValueError("No batch with at least two distinct target codes")
                scheduled[:] = batches.batches
                return batches

        dataset = Dataset.from_dict({"anchor": entries["phrase"].to_list(),
                                     "positive": entries["document"].to_list()})
        args = SentenceTransformerTrainingArguments(
            output_dir=str(stage / "trainer"), batch_sampler=BatchSamplers.NO_DUPLICATES,
            report_to="none", use_cpu=device == "cpu", **TRAINING)
        resolved_device = str(args.device)
        requested_device_matches = (device == resolved_device if ":" in device
                                    else device == resolved_device.partition(":")[0])
        if args.world_size != 1 or not requested_device_matches:
            raise ValueError(f"Requested one {device} device, trainer selected {args.device}")
        trainer = Trainer(model=model, args=args, train_dataset=dataset,
                          loss=MultipleNegativesRankingLoss(model, scale=RECIPE["scale"]))
        trainer.train()
        if trainer.state.global_step != len(scheduled):
            raise ValueError("Trainer stopped before the final scheduled update")
        exposure = Counter(entries["code"][i] for batch in scheduled for i in batch)
        model.save_pretrained(stage / "checkpoint")
        return {"resolved_device": resolved_device, "updates": trainer.state.global_step, "examples": sum(exposure.values()),
                "exposure_by_code": dict(exposure)}


def _hash(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


class HFProvider:
    def __init__(self, corpus: AdaptationCorpus, cache_dir: Path, device: str, backend):
        self.corpus = corpus
        self.cache_dir = cache_dir
        self.device = device
        self.backend = backend
        self.control = None

    def _encode(self, model):
        documents = self.corpus.documents
        values, truncated = self.backend.encode(model, documents["document"].to_list())
        if (values.ndim != 2 or len(values) != len(documents) or not np.isfinite(values).all()
                or not np.allclose(np.linalg.norm(values, axis=1), 1, atol=1e-5)):
            raise ValueError("Expected one finite unit-length vector per document")
        return documents.select("code").with_columns(pl.Series("vector", values.tolist())), truncated

    def _read_cache(self, entry, identity):
        record = json.loads((entry / "record.json").read_bytes())
        if (record.get("cache_key") != entry.name or record.get("status") != "complete"
                or any(record.get(k) != v for k, v in identity.items())):
            raise ValueError("Cache receipt identity mismatch")
        tables = {}
        for arm in ("frozen", "adapted"):
            data = (entry / f"{arm}.parquet").read_bytes()
            if sha256(data).hexdigest() != record.get(f"{arm}_sha256"):
                raise ValueError(f"Cache table hash mismatch for {arm}")
            tables[arm] = pl.read_parquet(data)
        frozen, truncated = self.control
        if not frozen.equals(tables["frozen"]) or truncated != record.get("frozen_truncated"):
            raise ValueError("Cache frozen vectors disagree with current pinned inference")
        return TextVectors(frozen, tables["adapted"], record)

    def vectors(self, excluded_groups: frozenset[str]) -> TextVectors:
        manifest = adaptation_manifest(self.corpus, excluded_groups)
        # Earlier entries lack hashes for the frozen and adapted tables.
        identity = dict(cache_format=3, excluded_groups=sorted(excluded_groups), corpus_hash=self.corpus.digest,
                        manifest_hash=sha256(manifest.write_json().encode()).hexdigest(),
                        model=MODEL, revision=REVISION, recipe_hash=_hash(RECIPE),
                        device=self.device, version=self.backend.version)
        key = _hash(identity)
        entry = self.cache_dir / key
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if self.control is None:
            self.control = self._encode(self.backend.load_base(self.device))
        frozen, truncated = self.control
        start = monotonic()
        eligible = self.corpus.documents.filter(~pl.col("group_code").is_in(sorted(excluded_groups)))
        pair_counts = Counter(manifest["code"])
        sparse_codes = {code: pair_counts[code] for code in eligible["code"]
                        if pair_counts[code] < PER_CODE}
        record = dict(**identity, recipe=RECIPE, cache_key=key, frozen_truncated=truncated,
                      source_edition="2022 NAICS", pairs=manifest.height,
                      codes_with_fewer_than_four_phrases=sparse_codes,
                      audit_counts=dict(Counter(self.corpus.audit["reason"])))
        try:
            if entry.exists():
                return self._read_cache(entry, identity)
            with TemporaryDirectory(dir=self.cache_dir) as staging:
                stage = Path(staging) / "entry"
                stage.mkdir()
                entries = training_entries(manifest)
                if entries["code"].n_unique() < 2:
                    raise ValueError("Adaptation requires two distinct target codes")
                model = self.backend.load_base(self.device)
                budget = self.backend.fit(model, entries, stage, self.device)
                elapsed = monotonic() - start
                adapted, adapted_truncated = self._encode(model)
                with (stage / "checkpoint/model.safetensors").open("rb") as weights:
                    checkpoint_hash = file_digest(weights, "sha256").hexdigest()
                record.update(**budget, status="complete", device_seconds=elapsed,
                              adapted_truncated=adapted_truncated, checkpoint_hash=checkpoint_hash)
                self.corpus.audit.write_parquet(stage / "corpus-audit.parquet")
                self.corpus.documents.write_parquet(stage / "documents.parquet")
                manifest.write_parquet(stage / "manifest.parquet")
                for arm, table in (("frozen", frozen), ("adapted", adapted)):
                    path = stage / f"{arm}.parquet"
                    table.write_parquet(path)
                    with path.open("rb") as saved:
                        record[f"{arm}_sha256"] = file_digest(saved, "sha256").hexdigest()
                (stage / "record.json").write_text(json.dumps(record, sort_keys=True))
                try:
                    stage.rename(entry)
                except OSError:
                    if entry.is_dir():
                        return self.vectors(excluded_groups)
                    raise
                return TextVectors(frozen, adapted, record)
        except Exception as exc:
            record.update(status="failed", error=f"{type(exc).__name__}: {exc}",
                          elapsed_seconds=monotonic() - start)
            (self.cache_dir / f"{key}.{uuid4().hex}.failed.json").write_text(json.dumps(record))
            return TextVectors(frozen, None, record)


def make_hf_provider(naics: NaicsData, cache_dir: Path, device: str = "cpu") -> TextProvider:
    return HFProvider(build_adaptation_corpus(naics.code_text, naics.phrases),
                      cache_dir, device, SentenceBackend())
