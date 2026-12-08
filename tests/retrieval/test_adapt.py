import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.retrieval import adapt
from labor_market_embeddings.retrieval.references import fit_references, rank_dense_arm
from labor_market_embeddings.retrieval.candidates import CandidateManifest

CONFIG = Path(__file__).resolve().parents[2] / "config/naics_shortlist_2022.json"


def manifest(n):
    codes = [str(111110 + i) for i in range(n)]
    fields = [(code, field, f"{field} {i}") for i, code in enumerate(codes)
              for field in ("title", "definition")]
    candidate = CandidateManifest(
        nodes=pl.DataFrame({"code": codes, "level": [6] * n}),
        fields=pl.DataFrame(fields, schema=["code", "field", "text"], orient="row"),
        exclusions=pl.DataFrame(), digest="",
    )
    return replace(candidate, digest=candidate.content_digest())


def test_frozen_dense_parity_and_adapted_membership():
    candidate = manifest(21)
    queries = pl.DataFrame({"case_id": ["a", "b"], "description": ["query", " "]})

    def encoder(target):
        def encode(texts):
            vectors = np.zeros((len(texts), 384))
            for vector, text in zip(vectors, texts):
                vector[target if text == "query" else int(text.split()[-1])] = 1
            return vectors, 0
        return encode

    frozen = encoder(0)
    stage4 = fit_references(candidate, {}, encoder=frozen).rank(queries)
    standalone = rank_dense_arm(queries, candidate, encoder=frozen, arm="frozen_dense", batch_size=4)
    assert standalone.rankings.equals(stage4.rankings.filter(pl.col("arm") == "frozen_dense"))
    assert standalone.query_status.equals(stage4.query_status)
    adapted = rank_dense_arm(queries, candidate, encoder=encoder(20), arm="adapted", batch_size=4)
    assert sorted(adapted.rankings["code"]) == list(candidate.leaf_codes)
    assert adapted.rankings["code"][0] == standalone.rankings["code"][20]


def examples(n):
    return pl.DataFrame({"example_id": [str(i) for i in range(n)],
                         "description": [f"work {i % 2}" for i in range(n)],
                         "code": [str(111110 + i % 2) for i in range(n)]})


@pytest.fixture
def tiny(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    from transformers import BertConfig, BertModel, BertTokenizer
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(1)
    torch.manual_seed(8)
    base = tmp_path / "base"
    base.mkdir()
    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "title", "definition", "work", "0", "1"]
    (base / "vocab.txt").write_text("\n".join(vocab))
    BertTokenizer(vocab=str(base / "vocab.txt")).save_pretrained(base)
    BertModel(BertConfig(vocab_size=len(vocab), hidden_size=384, num_hidden_layers=1,
                         intermediate_size=32, num_attention_heads=6, hidden_dropout_prob=0,
                         attention_probs_dropout_prob=0)).save_pretrained(base)
    def load(self, device):
        model = SentenceTransformer(str(base), device=device, local_files_only=True)
        model.max_seq_length = 256
        return model
    monkeypatch.setattr(adapt.SentenceBackend, "load_base", load)
    monkeypatch.setattr(adapt, "RECIPE", {**adapt.RECIPE, "updates": 3, "batch_size": 2})
    candidate = manifest(2)
    config = {"adaptation": adapt.RECIPE.copy(), "candidate_digest": candidate.digest}
    return candidate, config


def test_training_fixture_has_finite_update_and_reloads(tiny, tmp_path, monkeypatch):
    candidate, config = tiny
    from sentence_transformers import SentenceTransformer
    prediction = []
    save = SentenceTransformer.save_pretrained
    def capture(model, *args, **kwargs):
        prediction.extend(model.encode(["work 0", "work 1"], normalize_embeddings=True))
        return save(model, *args, **kwargs)
    monkeypatch.setattr(SentenceTransformer, "save_pretrained", capture)
    receipt = adapt.fit_adapted_encoder(examples(4), candidate, config=config, device="cpu", out=tmp_path)
    assert 0 <= receipt["final_probe_loss"] < receipt["initial_probe_loss"]
    assert receipt["max_parameter_update"] > 0
    enc = adapt.load_adapted_encoder(tmp_path, receipt, device="cpu")
    vectors, _ = enc(["work 0", "work 1"])
    np.testing.assert_allclose(vectors, prediction, atol=1e-6)
    assert receipt["tokens"] > 0


def test_rejects_checkpoint_hash_or_width_mismatch(tiny, tmp_path):
    candidate, config = tiny
    receipt = adapt.fit_adapted_encoder(examples(2), candidate, config=config, device="cpu", out=tmp_path)
    with pytest.raises(ValueError):
        adapt.load_adapted_encoder(tmp_path, dict(receipt, dimensions=383), device="cpu")
    checkpoint = tmp_path / receipt["run_id"] / "checkpoint" / "config.json"
    checkpoint.write_text("{}")
    with pytest.raises(ValueError, match="checkpoint"):
        adapt.load_adapted_encoder(tmp_path, receipt, device="cpu")


def test_selection_preserves_equal_exposure(tiny, tmp_path):
    candidate, config = tiny
    for n in (2, 7):
        receipt = adapt.fit_adapted_encoder(examples(n), candidate, config=config, device="cpu", out=tmp_path)
        assert receipt["updates"] == 3 and receipt["examples"] == 6
        assert receipt["exposure_by_code"] == {"111110": 3, "111111": 3}
    for column, value in [("example_id", "duplicate"), ("code", "999999"), ("code", "111110")]:
        with pytest.raises(ValueError):
            adapt.fit_adapted_encoder(examples(4).with_columns(pl.lit(value).alias(column)),
                                      candidate, config=config, device="cpu", out=tmp_path)


def test_interrupted_fit_restarts_from_original_under_fresh_id(tiny, tmp_path, monkeypatch):
    candidate, config = tiny
    with monkeypatch.context() as patch:
        def stop(*args):
            raise KeyboardInterrupt()
        patch.setattr(adapt, "_loss", stop)
        with pytest.raises(KeyboardInterrupt):
            adapt.fit_adapted_encoder(examples(2), candidate, config=config, device="cpu", out=tmp_path)
    failed_path, = tmp_path.glob("*/receipt.json")
    failed = json.loads(failed_path.read_bytes())
    assert failed["status"] == "failed"
    receipt = adapt.fit_adapted_encoder(examples(2), candidate, config=config, device="cpu", out=tmp_path)
    assert receipt["run_id"] != failed["run_id"]
    assert json.loads(failed_path.read_bytes()) == failed
    with pytest.raises(ValueError):
        adapt.load_adapted_encoder(tmp_path, failed, device="cpu")


def test_rejects_recipe_drift_and_unpinned_manifest():
    from labor_market_embeddings.retrieval.rerank import _validate_config

    config = json.loads(CONFIG.read_text())
    _validate_config(config)
    config["adaptation"]["updates"] -= 1
    with pytest.raises(ValueError, match="adaptation"):
        _validate_config(config)
    candidate = manifest(2)
    config = {"candidate_digest": "wrong", "adaptation": adapt.RECIPE}
    with pytest.raises(ValueError, match="manifest"):
        adapt._corpus(examples(2), candidate, config)


def test_rejects_wrong_effective_model_width(tiny):
    model = adapt.SentenceBackend().load_base("cpu")
    model.truncate_dim = 383
    with pytest.raises(ValueError, match="width"):
        adapt._check_model(model)


def test_extra_checkpoint_file_rejected_before_model_load(tiny, tmp_path):
    candidate, config = tiny
    receipt = adapt.fit_adapted_encoder(examples(2), candidate, config=config, device="cpu", out=tmp_path)
    checkpoint = tmp_path / receipt["run_id"] / "checkpoint"
    (checkpoint / "undocumented.txt").write_text("This file does not affect inference.")
    with pytest.raises(ValueError, match="checkpoint hashes"):
        adapt.load_adapted_encoder(tmp_path, receipt, device="cpu")


def test_unequal_leaf_coverage_with_matched_update_budget(tiny, tmp_path):
    candidate = manifest(3)
    production = json.loads(CONFIG.read_text())["adaptation"]
    assert (production["batch_size"], production["updates"]) == (32, 500)
    config = {"candidate_digest": candidate.digest, "adaptation": adapt.RECIPE.copy()}
    extra = pl.DataFrame({"example_id": ["extra"], "description": ["work third"], "code": ["111112"]})
    for rows, expected_codes in [(examples(4), 2), (pl.concat([examples(4), extra]), 3)]:
        receipt = adapt.fit_adapted_encoder(rows, candidate, config=config, device="cpu", out=tmp_path)
        assert (receipt["available_examples"], receipt["available_codes"]) == (rows.height, expected_codes)
        assert (receipt["examples"], receipt["updates"]) == (6, 3)
        assert sum(receipt["exposure_by_code"].values()) == 6
        assert receipt["candidate_digest"] == candidate.digest


def test_training_targets_use_official_title_and_definition(tiny):
    candidate, config = tiny
    _, _, targets = adapt._corpus(examples(2), candidate, config)
    assert targets == {"111110": "title 0 definition 0", "111111": "title 1 definition 1"}


def test_loss_is_cosine_cross_entropy_at_approved_temperature():
    torch = pytest.importorskip("torch")
    from scipy.special import logsumexp

    class FixedEncoder:
        device = torch.device("cpu")

        def tokenize(self, texts):
            return {"texts": texts, "attention_mask": torch.ones(len(texts), 1)}

        def __call__(self, features):
            values = {"q0": [2., 0.], "q1": [0., 3.], "p0": [0., 4.], "p1": [3., 4.]}
            return {"sentence_embedding": torch.tensor([values[t] for t in features["texts"]])}

    loss, tokens = adapt._loss(FixedEncoder(), ["q0", "q1"], ["p0", "p1"])
    logits = np.array([[0., 0.6], [1., 0.8]]) / 0.05
    assert loss.item() == pytest.approx((logsumexp(logits, axis=1) - np.diag(logits)).mean())
    assert tokens == 4
