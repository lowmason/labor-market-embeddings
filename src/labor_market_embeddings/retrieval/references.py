"""Fit and apply the four exhaustive, candidate-only retrieval references."""

import json
import platform
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from importlib.metadata import version
from time import perf_counter

import numpy as np
import polars as pl
from scipy.sparse import csr_array
from sklearn.feature_extraction.text import TfidfVectorizer

from ..growth.hf_text import MODEL, REVISION, WINDOW, SentenceBackend
from .candidates import CandidateManifest

Encoder = Callable[[Sequence[str]], tuple[np.ndarray, int]]

_FIELDS = ("title", "definition", "example", "index")
_COMPONENT_ARMS = ("bm25", "char_trigram", "frozen_dense")
_DEFAULT_BATCH_SIZE = 64
_DIMENSIONS = 384
_BM25_K1 = 1.2
_BM25_B = 0.75
_RRF_OFFSET = 60
_UNIT_NORM_TOLERANCE = 1e-5
_WORD_PATTERN = re.compile(r"[^\W_]+")
_RECIPE = {
    "fields": list(_FIELDS),
    "normalization": "NFKC and collapsed whitespace; lexical casefold; dense case preserved",
    "field_aggregation": "join snippets in manifest order with a space",
    "score_aggregation": "arithmetic mean over four fields; unavailable fields contribute zero",
    "exclusions": "audit metadata only",
    "bm25": {
        "tokenization": "Unicode alphanumeric words",
        "k1": _BM25_K1,
        "b": _BM25_B,
        "idf": "log1p((N - df + 0.5) / (df + 0.5))",
        "document_statistics": "all candidate leaves per field, including zero-length fields",
        "query_terms": "unique tokens",
    },
    "char_trigram": {
        "tokenization": "within Unicode alphanumeric words with two boundary markers on each side",
        "term_frequency": "raw",
        "idf": "log((1 + N) / (1 + df)) + 1",
        "normalization": "L2",
        "similarity": "cosine",
        "dtype": "float64",
    },
    "frozen_dense": {
        "model": MODEL,
        "revision": REVISION,
        "dimensions": _DIMENSIONS,
        "max_tokens": WINDOW,
        "pooling": "attention-mask mean",
        "normalization": "L2",
        "similarity": "cosine",
    },
    "fusion": {"inputs": list(_COMPONENT_ARMS), "offset": _RRF_OFFSET, "weights": [1, 1, 1]},
    "sort": "descending score, then ascending code",
    "unscorable": "null or empty after normalization",
}
_RANK_SCHEMA = {
    "case_id": pl.String, "arm": pl.String, "code": pl.String, "rank": pl.Int64, "score": pl.Float64,
}
_STATUS_SCHEMA = {"case_id": pl.String, "status": pl.String}


@dataclass(frozen=True)
class RankBatch:
    """Rankings and coverage keyed by case, with aggregate runtime telemetry."""

    rankings: pl.DataFrame
    query_status: pl.DataFrame
    telemetry: dict


def _normalize(text: str | None) -> str:
    return " ".join(unicodedata.normalize("NFKC", text or "").split())


def _words(text: str) -> list[str]:
    return _WORD_PATTERN.findall(text)


def _trigrams(text: str) -> list[str]:
    grams = []
    for word in _words(text):
        padded = f"^^{word}$$"
        grams.extend(padded[start:start + 3] for start in range(len(padded) - 2))
    return grams


def _word_counts(
    token_lists: Sequence[Sequence[str]], vocabulary: dict[str, int], *, binary: bool = False,
) -> csr_array:
    data = []
    columns = []
    row_starts = [0]
    for tokens in token_lists:
        for token, frequency in Counter(tokens).items():
            if token in vocabulary:
                columns.append(vocabulary[token])
                data.append(1 if binary else frequency)
        row_starts.append(len(data))
    return csr_array(
        (data, columns, row_starts), shape=(len(token_lists), len(vocabulary)), dtype=np.float64,
    )


@dataclass(frozen=True)
class _BM25:
    vocabulary: dict[str, int]
    weights: csr_array

    @classmethod
    def fit(cls, documents: Sequence[str]) -> "_BM25":
        tokens = [_words(document) for document in documents]
        vocabulary = {term: index for index, term in enumerate(sorted({t for row in tokens for t in row}))}
        counts = _word_counts(tokens, vocabulary)
        if counts.nnz:
            lengths = np.asarray(counts.sum(axis=1))
            length_penalty = _BM25_K1 * (1 - _BM25_B + _BM25_B * lengths / lengths.mean())
            document_frequency = np.bincount(counts.indices, minlength=len(vocabulary))
            idf = np.log1p((len(documents) - document_frequency + 0.5) / (document_frequency + 0.5))
            counts.data = (
                idf[counts.indices] * counts.data * (_BM25_K1 + 1)
                / (counts.data + np.repeat(length_penalty, np.diff(counts.indptr)))
            )
        return cls(vocabulary, counts)

    def score(self, queries: Sequence[Sequence[str]]) -> np.ndarray:
        counts = _word_counts(queries, self.vocabulary, binary=True)
        return (counts @ self.weights.T).toarray()


def _dense_vectors(texts: list[str], encoder: Encoder) -> tuple[np.ndarray, int]:
    vectors, truncated = encoder(texts)
    if (
        not isinstance(vectors, np.ndarray)
        or vectors.shape != (len(texts), _DIMENSIONS)
        or not np.issubdtype(vectors.dtype, np.floating)
        or not np.isfinite(vectors).all()
    ):
        raise ValueError(f"Dense encoder must return one finite {_DIMENSIONS}-dimensional vector per text")
    vectors = vectors.astype(np.float64, copy=False)
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=_UNIT_NORM_TOLERANCE, rtol=0):
        raise ValueError("Dense encoder vectors must have unit length")
    if type(truncated) is not int or not 0 <= truncated <= len(texts):
        raise ValueError("Dense encoder truncation count must be an integer within the batch size")
    return vectors, truncated


def _dense_field(
    documents: list[str], encoder: Encoder, batch_size: int,
) -> tuple[np.ndarray, int, int]:
    vectors = np.zeros((len(documents), _DIMENSIONS))
    available = [index for index, document in enumerate(documents) if document]
    truncated = 0
    for start in range(0, len(available), batch_size):
        indices = available[start:start + batch_size]
        values, count = _dense_vectors([documents[index] for index in indices], encoder)
        vectors[indices] = values
        truncated += count
    return vectors, len(available), truncated


@dataclass(frozen=True)
class _FieldIndex:
    bm25: _BM25
    trigram_vectorizer: TfidfVectorizer | None
    trigram_documents: csr_array | None
    dense: np.ndarray

    @classmethod
    def fit(cls, documents: list[str], dense: np.ndarray) -> "_FieldIndex":
        lexical = [document.casefold() for document in documents]
        bm25 = _BM25.fit(lexical)
        if not bm25.vocabulary:
            return cls(bm25, None, None, dense)
        vectorizer = TfidfVectorizer(
            analyzer=_trigrams, dtype=np.float64, norm="l2", smooth_idf=True, sublinear_tf=False,
        )
        return cls(bm25, vectorizer, csr_array(vectorizer.fit_transform(lexical)), dense)

    def score_trigrams(self, queries):
        if self.trigram_vectorizer is None:
            return np.zeros((len(queries), self.dense.shape[0]))
        vectors = self.trigram_vectorizer.transform(queries)
        return (vectors @ self.trigram_documents.T).toarray()


def _field_documents(manifest: CandidateManifest, codes: tuple[str, ...]) -> dict[str, list[str]]:
    snippets = defaultdict(list)
    leaves = set(codes)
    for code, field, text in manifest.fields.select("code", "field", "text").iter_rows():
        if code in leaves and field in _FIELDS:
            snippets[code, field].append(text or "")
    return {field: [_normalize(" ".join(snippets[code, field])) for code in codes] for field in _FIELDS}


def _batch_size(config: dict) -> int:
    scorer = config.get("scorer", {})
    if not isinstance(scorer, dict):
        raise ValueError("Expected a frozen scorer recipe object")
    for key in scorer.keys() - {"batch_size"}:
        if key not in _RECIPE or scorer[key] != _RECIPE[key]:
            raise ValueError(f"Config changes the frozen scorer recipe for {key}")
    batch_size = scorer.get("batch_size", _DEFAULT_BATCH_SIZE)
    if type(batch_size) is not int or batch_size < 1:
        raise ValueError("Scorer batch_size must be a positive integer")
    return batch_size


def _ordered(scores: np.ndarray) -> np.ndarray:
    # Candidate columns already follow ascending code order.
    return np.argsort(-scores, axis=1, kind="stable")


def _fusion_scores(orders: list[np.ndarray]) -> np.ndarray:
    component_ranks = np.argsort(orders, axis=2) + 1
    # The same ranks in a different arm order must give exactly the same float score.
    sorted_ranks = np.sort(component_ranks, axis=0)
    return np.sum(1 / (_RRF_OFFSET + sorted_ranks), axis=0)


@dataclass(frozen=True)
class ReferenceSet:
    """The four references share one candidate universe, field order, and score policy."""

    _codes: tuple[str, ...]
    _indices: tuple[_FieldIndex, ...]
    _encoder: Encoder
    _receipt: dict
    manifest: CandidateManifest

    @property
    def receipt(self) -> dict:
        return deepcopy(self._receipt)

    @property
    def digest(self) -> str:
        return sha256(json.dumps(self._receipt, sort_keys=True).encode()).hexdigest()

    def _rank_batch(self, cases, descriptions, *, arms):
        components = _COMPONENT_ARMS if "fusion" in arms else arms
        truncated = 0
        if "frozen_dense" in components:
            query_vectors, truncated = _dense_vectors(descriptions, self._encoder)
        if "bm25" in components or "char_trigram" in components:
            lexical = [description.casefold() for description in descriptions]
        if "bm25" in components:
            tokens = [_words(description) for description in lexical]
        scores = {name: np.zeros((len(cases), len(self._codes))) for name in components}
        for index in self._indices:
            if "bm25" in scores:
                scores["bm25"] += index.bm25.score(tokens)
            if "char_trigram" in scores:
                scores["char_trigram"] += index.score_trigrams(lexical)
            if "frozen_dense" in scores:
                scores["frozen_dense"] += np.einsum("qd,cd->qc", query_vectors, index.dense)
        for score in scores.values():
            score /= len(_FIELDS)
        orders = {name: _ordered(score) for name, score in scores.items()}
        if "fusion" in arms:
            scores["fusion"] = _fusion_scores([orders[name] for name in _COMPONENT_ARMS])
            orders["fusion"] = _ordered(scores["fusion"])
        codes = np.asarray(self._codes)
        repeated_cases = np.repeat(cases, len(codes))
        ranks = np.tile(np.arange(1, len(codes) + 1), len(cases))
        rankings = []
        for arm in arms:
            score, order = scores[arm], orders[arm]
            rankings.append(pl.DataFrame({
                "case_id": repeated_cases,
                "arm": arm,
                "code": codes[order].ravel(),
                "rank": ranks,
                "score": np.take_along_axis(score, order, axis=1).ravel(),
            }, schema=_RANK_SCHEMA))
        return rankings, truncated

    def rank(self, queries: pl.DataFrame, *, arms=(*_COMPONENT_ARMS, "fusion")) -> RankBatch:
        """Rank each leaf for scorable rows and return status for every input case."""
        arms = tuple(arms)
        if not arms or not set(arms) <= {*_COMPONENT_ARMS, "fusion"} or len(set(arms)) != len(arms):
            raise ValueError("Expected distinct supported reference arms")
        return _rank_queries(queries, partial(self._rank_batch, arms=arms), self._receipt["batch_size"], self._receipt["device"])


def _rank_queries(queries, rank_batch, batch_size, device):
    start = perf_counter()
    for column in ("case_id", "description"):
        if queries.schema.get(column) not in (pl.String, pl.Null):
            raise ValueError(f"queries must include a String {column} column")
    case_keys = queries["case_id"]
    if case_keys.null_count() or case_keys.n_unique() != queries.height:
        raise ValueError("queries case_id values must be unique and nonnull")

    cases = []
    descriptions = []
    statuses = []
    for case, description in queries.select("case_id", "description").iter_rows():
        normalized = _normalize(description)
        statuses.append((case, "ranked" if normalized else "unscorable"))
        if normalized:
            cases.append(case)
            descriptions.append(normalized)

    rankings = []
    truncated = 0
    batch_elapsed = 0.0
    query_latency_total = 0.0
    batches = 0
    for offset in range(0, len(cases), batch_size):
        batch_start = perf_counter()
        stop = min(offset + batch_size, len(cases))
        batch, count = rank_batch(cases[offset:stop], descriptions[offset:stop])
        rankings.extend(batch)
        truncated += count
        duration = perf_counter() - batch_start
        batch_elapsed += duration
        query_latency_total += duration * (stop - offset)
        batches += 1

    ranked = pl.concat(rankings) if rankings else pl.DataFrame(schema=_RANK_SCHEMA)
    status = pl.DataFrame(statuses, orient="row", schema=_STATUS_SCHEMA)
    telemetry = {
        "device": device,
        "hardware": {"machine": platform.machine(), "processor": platform.processor()},
        "batch_size": batch_size,
        "elapsed_seconds": perf_counter() - start,
        "mean_batch_latency_seconds": batch_elapsed / batches if batches else None,
        "mean_query_latency_seconds": query_latency_total / len(cases) if cases else None,
        "query_truncation_count": truncated,
    }
    return RankBatch(ranked, status, telemetry)


def fit_references(
    manifest: CandidateManifest, config: dict, *, device: str = "cpu", encoder: Encoder | None = None,
) -> ReferenceSet:
    """Fit the references using the authenticated candidate fields alone."""
    batch_size = _batch_size(config)
    codes = manifest.leaf_codes
    if not codes or len(codes) != len(set(codes)):
        raise ValueError("Expected unique NAICS leaf codes in the candidate manifest")
    packages = ["numpy", "polars", "scipy", "scikit-learn"]
    resolved_device = device
    encoder_mode = "injected_fixture"
    if encoder is None:
        backend = SentenceBackend()
        model = backend.load_base(device)
        resolved_device = str(model.device)
        encoder_mode = "pinned_sentence_backend"
        packages.extend(("sentence-transformers", "transformers", "huggingface-hub", "torch"))

        def encoder(texts):
            return backend.encode(model, texts, batch_size=batch_size)

    indices = []
    coverage = {}
    truncation = {}
    for field, documents in _field_documents(manifest, codes).items():
        dense, coverage[field], truncation[field] = _dense_field(documents, encoder, batch_size)
        indices.append(_FieldIndex.fit(documents, dense))

    receipt = {
        "recipe": deepcopy(_RECIPE),
        "library_versions": {package: version(package) for package in packages},
        "requested_device": device,
        "device": resolved_device,
        "batch_size": batch_size,
        "encoder": encoder_mode,
        "candidate_digest": manifest.digest,
        "candidate_field_coverage": coverage,
        "candidate_truncation_by_field": truncation,
    }
    return ReferenceSet(codes, tuple(indices), encoder, receipt, manifest)


def rank_dense_arm(queries: pl.DataFrame, manifest: CandidateManifest, *, encoder: Encoder,
                   arm: str, batch_size: int) -> RankBatch:
    """Score the official leaves using the Stage 4 field and tie rules."""
    batch_size = _batch_size({"scorer": {"batch_size": batch_size}})
    codes = np.asarray(manifest.leaf_codes)
    if manifest.content_digest() != manifest.digest or not len(codes) or len(set(codes)) != len(codes):
        raise ValueError("Invalid dense candidate manifest")
    matrices = [_dense_field(documents, encoder, batch_size)[0]
                for documents in _field_documents(manifest, manifest.leaf_codes).values()]

    def score(cases, descriptions):
        vectors, truncated = _dense_vectors(descriptions, encoder)
        scores = sum(np.einsum("qd,cd->qc", vectors, matrix) for matrix in matrices) / len(_FIELDS)
        order = _ordered(scores)
        return [pl.DataFrame({
            "case_id": np.repeat(cases, len(codes)), "arm": arm,
            "code": codes[order].ravel(), "rank": np.tile(np.arange(1, len(codes) + 1), len(cases)),
            "score": np.take_along_axis(scores, order, axis=1).ravel(),
        }, schema=_RANK_SCHEMA)], truncated

    return _rank_queries(queries, score, batch_size, getattr(encoder, "device", "injected"))
