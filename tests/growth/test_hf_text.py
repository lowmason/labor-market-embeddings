import numpy as np
import pytest

from labor_market_embeddings.growth.hf_text import HFProvider, ScheduledBatches
from test_text import sample_corpus


class Backend:
    version = "fixture"

    def __init__(self):
        self.models = []
        self.documents = []
        self.fail = False

    def load_base(self, device):
        model = {"trained": False}
        self.models.append(model)
        return model

    def encode(self, model, documents):
        self.documents.append((model["trained"], tuple(documents)))
        return np.tile([1.0, 0.0], (len(documents), 1)), 0

    def fit(self, model, entries, stage, device):
        assert not model["trained"]
        model["trained"] = True
        if self.fail:
            raise RuntimeError("fixture failure")
        (stage / "checkpoint").mkdir()
        (stage / "checkpoint/model.safetensors").write_bytes(b"fixture weights")
        return {"examples": len(entries), "updates": 4}


def test_exact_cache_and_identical_documents(tmp_path):
    backend = Backend()
    provider = HFProvider(sample_corpus(), tmp_path, "cpu", backend)
    first = provider.vectors(frozenset())
    assert first.record["status"] == "complete"
    assert backend.documents[0][1] == backend.documents[1][1]
    assert backend.documents[0][0] is False and backend.documents[1][0] is True
    cached = HFProvider(sample_corpus(), tmp_path, "cpu", backend).vectors(frozenset())
    assert cached.adapted.equals(first.adapted)
    provider.vectors(frozenset({"1112"}))
    assert len([m for m in backend.models if m["trained"]]) == 2


def test_failed_fit_retains_control_and_can_retry(tmp_path):
    backend = Backend()
    provider = HFProvider(sample_corpus(), tmp_path, "cpu", backend)
    backend.fail = True
    failed = provider.vectors(frozenset())
    assert failed.adapted is None and len(failed.frozen) == 4
    assert failed.record["status"] == "failed" and "fixture failure" in failed.record["error"]
    backend.fail = False
    assert provider.vectors(frozenset()).record["status"] == "complete"
    assert backend.models[0]["trained"] is False


def test_singletons_do_not_enter_epoch_or_step_count():
    batches = ScheduledBatches([[0, 4], [1, 5], [2]], batch_size=32, drop_last=False)
    assert list(batches) == [[0, 4], [1, 5]] and len(batches) == 2


@pytest.mark.parametrize(("requested", "resolved"), [("cpu", "cpu"), ("cuda", "cuda:0"),
                                                    ("cuda:1", "cuda:1"), ("cuda:1", "cuda:0")])
def test_trainer_consumes_distinct_code_batches_and_reports_exposure(tmp_path, monkeypatch, requested, resolved):
    from types import SimpleNamespace
    import sys
    from labor_market_embeddings.growth.hf_text import SentenceBackend
    from labor_market_embeddings.growth.text import adaptation_manifest, training_entries

    entries = training_entries(adaptation_manifest(sample_corpus(), frozenset({"1111", "1112"})))
    codes = entries["code"].to_list()

    class Trainer:
        def __init__(self, model, args, train_dataset, loss):
            assert (requested, resolved) != ("cuda:1", "cuda:0"), "mismatch reached trainer"
            assert args.batch_sampler == "no_duplicates" and args.data_seed == 20261205
            assert args.seed == 20261205 and args.use_cpu == (requested == "cpu") and args.num_train_epochs == 1
            assert args.per_device_train_batch_size == 32 and loss == 20
            assert set(train_dataset) == {"anchor", "positive"}
            self.dataset = train_dataset

        def get_batch_sampler(self, dataset, batch_size, drop_last, **kwargs):
            assert dataset["positive"][0] == dataset["positive"][1]
            return [[0, 4], [1, 5], [2, 6], [3], [7]]

        def train(self):
            batches = self.get_batch_sampler(self.dataset, 32, False)
            assert len(batches) == 3
            for batch in batches:
                assert len(batch) == len({codes[i] for i in batch}) == 2
            self.state = SimpleNamespace(global_step=len(batches))

    modules = {
        "datasets": {"Dataset": SimpleNamespace(from_dict=dict)},
        "sentence_transformers": {
            "SentenceTransformerTrainer": Trainer,
            "SentenceTransformerTrainingArguments": lambda **kw: SimpleNamespace(**kw, world_size=1, device=resolved),
        },
        "sentence_transformers.base.sampler": {"BatchSamplers": SimpleNamespace(NO_DUPLICATES="no_duplicates")},
        "sentence_transformers.sentence_transformer.losses": {
            "MultipleNegativesRankingLoss": lambda model, scale: scale},
    }
    for name, members in modules.items():
        monkeypatch.setitem(sys.modules, name, SimpleNamespace(**members))
    model = SimpleNamespace(save_pretrained=lambda path: path.mkdir())
    if requested == "cuda:1" and resolved == "cuda:0":
        with pytest.raises(ValueError, match="trainer selected cuda:0"):
            SentenceBackend().fit(model, entries, tmp_path, requested)
        assert not (tmp_path / "checkpoint").exists()
        return
    budget = SentenceBackend().fit(model, entries, tmp_path, requested)
    assert budget == {"resolved_device": resolved, "updates": 3, "examples": 6, "exposure_by_code": {"111311": 3, "111312": 3}}


def test_pinned_encoder_contract_and_truncation(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    from labor_market_embeddings.growth.hf_text import SentenceBackend, MODEL, REVISION

    from labor_market_embeddings.growth import run
    from labor_market_embeddings.growth import hf_text

    snapshot = tmp_path / "models--sentence-transformers--all-MiniLM-L6-v2" / "snapshots" / REVISION
    snapshot.mkdir(parents=True)
    downloads, loaded = [], []

    def download(repo_id, revision, allow_patterns):
        assert repo_id == MODEL and revision == REVISION
        downloads.append(revision)
        return str(snapshot)

    class Model:
        def __init__(self, name, device, local_files_only):
            assert name == str(snapshot) and device == "cpu" and local_files_only
            loaded.append(name)

        def __getitem__(self, index):
            if index == 0:
                # Locked BertConfig supplies no private commit metadata.
                return SimpleNamespace(auto_model=SimpleNamespace(config=SimpleNamespace()))
            assert index == 1
            return SimpleNamespace(pooling_mode="mean")

        def get_sentence_embedding_dimension(self):
            return 384

        def float(self):
            pass

        def requires_grad_(self, enabled):
            assert not enabled

        def eval(self):
            pass

        def tokenizer(self, docs, **options):
            assert not options["truncation"]
            return {"length": [256, 257]}

        def encode(self, documents, normalize_embeddings, convert_to_numpy, show_progress_bar):
            assert self.max_seq_length == 256 and normalize_embeddings and convert_to_numpy
            return np.eye(len(documents), 384)

    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(SentenceTransformer=Model))
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(snapshot_download=download))
    adapter = SentenceBackend()
    provider = HFProvider(sample_corpus(), tmp_path, "cpu", adapter)
    monkeypatch.setattr(run, "_load", lambda *args: ({"blocked_reason": None}, {"code_text": None, "phrases": None}, "q"))
    monkeypatch.setattr(hf_text, "make_hf_provider", lambda *args: provider)
    assert run.real_text(tmp_path / "qualification.json", tmp_path, "cpu").control[1] == 1
    adapter.load_base("cpu")
    assert downloads == [REVISION] and loaded == [str(snapshot), str(snapshot)]


def test_wrong_snapshot_revision_fails_before_loading(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    from labor_market_embeddings.growth.hf_text import SentenceBackend

    snapshot = tmp_path / "models--sentence-transformers--all-MiniLM-L6-v2" / "snapshots" / ("a"*40)
    snapshot.mkdir(parents=True)
    monkeypatch.setitem(sys.modules, "huggingface_hub", SimpleNamespace(
        snapshot_download=lambda **kwargs: str(snapshot)))
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=lambda *args, **kw: pytest.fail("unexpected model load")))
    with pytest.raises(ValueError, match="snapshot"):
        SentenceBackend().load_base("cpu")


@pytest.mark.parametrize("changed", ["frozen", "adapted", "fresh_control"])
def test_cache_hit_requires_both_original_tables_and_current_control(tmp_path, changed):
    import polars as pl

    backend = Backend()
    provider = HFProvider(sample_corpus(), tmp_path, "cpu", backend)
    original = provider.vectors(frozenset())
    altered = original.frozen.with_columns(pl.col("vector").list.reverse())
    current = HFProvider(sample_corpus(), tmp_path, "cpu", backend)
    if changed == "fresh_control":
        current.control = (altered, 0)
    else:
        altered.write_parquet(tmp_path / original.record["cache_key"] / f"{changed}.parquet")
    result = current.vectors(frozenset())
    assert result.adapted is None
    assert result.frozen.equals(current.control[0])
    assert result.record["status"] == "failed" and "cache" in result.record["error"].lower()
    assert len([m for m in backend.models if m["trained"]]) == 1
