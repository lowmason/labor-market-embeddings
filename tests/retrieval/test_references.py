import json
from math import log, sqrt
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from labor_market_embeddings.retrieval import references
from labor_market_embeddings.retrieval.candidates import CandidateManifest
from labor_market_embeddings.retrieval.references import fit_references

CODES = ("111110", "111120")
ARMS = ("bm25", "char_trigram", "frozen_dense", "fusion")
DIMENSIONS = 384
CONFIG_PATH = Path(__file__).resolve().parents[2] / "config/naics_retrieval_2022.json"


def _manifest(*fields, codes=CODES):
    rows = [
        (code, field, text, f"fixture:{number}", number if field == "index" else None,
         "examples" if field == "index" else None)
        for number, (code, field, text) in enumerate(fields)
    ]
    return CandidateManifest(
        nodes=pl.DataFrame({
            "code": [*reversed(codes), "11111"],
            "parent_code": [code[:-1] for code in reversed(codes)] + ["1111"],
            "level": [6] * len(codes) + [5],
        }),
        fields=pl.DataFrame(
            rows, orient="row",
            schema={
                "code": pl.String, "field": pl.String, "text": pl.String, "locator": pl.String,
                "entry_id": pl.Int64, "role": pl.String,
            },
        ),
        exclusions=pl.DataFrame({
            "source_code": [CODES[0]], "destination_code": [CODES[1]],
            "destination_literal": [CODES[1]], "text": ["zqx"], "locator": ["fixture:ex"],
        }),
        digest="fixture-candidates",
    )


def _encode(texts):
    vectors = np.zeros((len(texts), DIMENSIONS))
    for vector, text in zip(vectors, texts, strict=True):
        if text == "ōIL–SEED" or text == "Bean growers":
            vector[0] = 1
        elif text == "Ōil–seed":
            vector[1] = 1
        elif text == "Growing legumes":
            vector[3] = 1
        else:
            vector[2] = 1
    return vectors, 0


def _queries(*rows):
    return pl.DataFrame(
        rows, orient="row", schema={"case_id": pl.String, "description": pl.String},
    )


def _arm(batch, arm, case="match"):
    return batch.rankings.filter((pl.col("arm") == arm) & (pl.col("case_id") == case))


@pytest.fixture
def config():
    return json.loads(CONFIG_PATH.read_text())


@pytest.fixture
def reference_set(config):
    manifest = _manifest(
        (CODES[0], "title", "Bean growers"),
        (CODES[1], "title", "Ōil–seed"),
        (CODES[0], "index", "Growing legumes"),
        ("11111", "title", "Ancestor wording"),
    )
    return fit_references(manifest, config, encoder=_encode)


def test_every_arm_ranks_all_leaves_and_preserves_unscorable_cases(reference_set):
    result = reference_set.rank(_queries(
        ("match", "ōIL–SEED"), ("other", "legumes"), ("missing", None), ("blank", "\t　\n"),
    ))

    assert result.query_status.rows() == [
        ("match", "ranked"), ("other", "ranked"), ("missing", "unscorable"), ("blank", "unscorable"),
    ]
    assert set(result.rankings["case_id"]) == {"match", "other"}
    assert set(result.rankings["arm"]) == set(ARMS)
    for case in ("match", "other"):
        for arm in ARMS:
            ranked = _arm(result, arm, case)
            assert sorted(ranked["code"]) == list(CODES)
            assert ranked["rank"].to_list() == [1, 2]


def test_replays_all_score_ties_in_code_order_and_ignores_exclusions(reference_set):
    queries = _queries(("match", "zqx"), ("tie", "vjj"))
    first = reference_set.rank(queries)
    second = reference_set.rank(queries)

    assert first.rankings.equals(second.rankings)
    assert first.query_status.equals(second.query_status)
    for case in ("match", "tie"):
        for arm in ARMS:
            assert _arm(first, arm, case)["code"].to_list() == list(CODES)
        for arm in ARMS[:3]:
            assert _arm(first, arm, case)["score"].to_list() == [0.0, 0.0]


def test_lexical_exact_match_and_fusion_of_disagreeing_ranks(reference_set):
    result = reference_set.rank(_queries(("match", "\tōＩＬ–ＳＥＥＤ　")))

    assert _arm(result, "bm25")["code"].to_list() == list(reversed(CODES))
    assert _arm(result, "char_trigram")["code"].to_list() == list(reversed(CODES))
    assert _arm(result, "frozen_dense")["code"].to_list() == list(CODES)
    assert _arm(result, "fusion")["code"].to_list() == list(reversed(CODES))
    assert _arm(result, "fusion")["score"].to_list() == pytest.approx([
        2 / 61 + 1 / 62, 1 / 61 + 2 / 62,
    ])


def test_equal_fusion_scores_break_ties_by_code_and_replay(config):
    first, second, third = (*CODES, "111130")
    exact_match = "painting" + " unrelated" * 20
    manifest = _manifest(
        (first, "title", exact_match),
        (second, "title", "paintingx"),
        (third, "title", "painty"),
        codes=(first, second, third),
    )

    def encode(texts):
        vectors = np.zeros((len(texts), DIMENSIONS))
        components = {"painting": (1, 0), exact_match: (0.6, 0.8), "paintingx": (0, 1), "painty": (1, 0)}
        for vector, text in zip(vectors, texts, strict=True):
            vector[:2] = components[text]
        return vectors, 0

    fitted = fit_references(manifest, config, encoder=encode)
    queries = _queries(("match", "painting"))
    result = fitted.rank(queries)

    assert _arm(result, "bm25")["code"].to_list() == [first, second, third]
    assert _arm(result, "char_trigram")["code"].to_list() == [second, third, first]
    assert _arm(result, "frozen_dense")["code"].to_list() == [third, first, second]
    fusion = _arm(result, "fusion")
    assert fusion["code"].to_list() == [first, second, third]
    assert fusion["score"].n_unique() == 1
    assert fusion["score"][0] == pytest.approx(1 / 61 + 1 / 62 + 1 / 63)
    assert result.rankings.equals(fitted.rank(queries).rankings)


def test_fixed_field_denominator_and_bm25_document_length(config):
    manifest = _manifest(
        (CODES[0], "title", "Ash"),
        (CODES[1], "title", "Pine"),
        (CODES[0], "definition", "Ash woods"),
        (CODES[0], "definition", "Ash trees"),
        (CODES[0], "example", "Ash"),
        (CODES[1], "example", "Pine"),
        (CODES[1], "index", "Pine"),
    )
    references = fit_references(manifest, config, encoder=_encode)
    batch = references.rank(_queries(("match", "Ash ash")))
    bm25 = dict(_arm(batch, "bm25").select("code", "score").iter_rows())
    dense = dict(_arm(batch, "frozen_dense").select("code", "score").iter_rows())

    # The title and example have one token each. The four-token definition has two matches
    # and a field mean length of two, since the other candidate has no definition.
    assert bm25 == {CODES[0]: pytest.approx(log(2) * (2 + 4.4 / 4.1) / 4), CODES[1]: 0}
    assert dense == {CODES[0]: 0.75, CODES[1]: 0.75}


def test_character_scores_use_boundary_padding_raw_tf_and_l2(config):
    manifest = _manifest((CODES[0], "title", "A A"), (CODES[1], "title", "Ab"))
    batch = fit_references(manifest, config, encoder=_encode).rank(_queries(("match", "a ab")))
    trigram = dict(_arm(batch, "char_trigram").select("code", "score").iter_rows())

    # A has (^^a, ^a$, a$$), AB has (^^a, ^ab, ab$, b$$). Only ^^a has df=2.
    idf_squared = (log(3 / 2) + 1) ** 2
    query_norm = sqrt(4 + 5 * idf_squared)
    assert trigram == {
        CODES[0]: pytest.approx(
            (2 + 2 * idf_squared) / (4 * query_norm * sqrt(1 + 2 * idf_squared)), rel=1e-12,
        ),
        CODES[1]: pytest.approx(
            (2 + 3 * idf_squared) / (4 * query_norm * sqrt(1 + 3 * idf_squared)), rel=1e-12,
        ),
    }


def test_lexical_arms_tokenize_unicode_letters(config):
    manifest = _manifest((CODES[0], "title", "Å"), (CODES[1], "title", "É"))
    result = fit_references(manifest, config, encoder=_encode).rank(_queries(("match", "é")))

    for arm in ("bm25", "char_trigram"):
        assert _arm(result, arm)["code"].to_list() == list(reversed(CODES))


def test_candidate_lexical_weights_do_not_depend_on_other_queries(reference_set):
    first = reference_set.rank(_queries(("match", "Seed")))
    second = reference_set.rank(_queries(("other", "Bean"), ("match", "Seed"), ("again", "Seed")))
    assert first.rankings.equals(second.rankings.filter(pl.col("case_id") == "match"))


def test_dense_uses_case_spacing_full_width_and_aggregates_candidate_snippets(config):
    def encode(texts):
        vectors = np.zeros((len(texts), DIMENSIONS))
        for vector, text in zip(vectors, texts, strict=True):
            index = -1 if text in {"Mixed Case", "First Example Second Example"} else 0
            vector[index] = 1
        return vectors, sum("Example" in text for text in texts)

    manifest = _manifest(
        (CODES[0], "example", "First\tExample"),
        (CODES[0], "example", "Second Example"),
        (CODES[1], "example", "lower case"),
    )
    references = fit_references(manifest, config, encoder=encode)
    result = references.rank(_queries(("match", " Ｍixed　Case ")))

    assert _arm(result, "frozen_dense").select("code", "score").rows() == [
        (CODES[0], 0.25), (CODES[1], 0.0),
    ]
    assert references.receipt["candidate_truncation_by_field"] == {
        "title": 0, "definition": 0, "example": 1, "index": 0,
    }


@pytest.mark.parametrize("stage", ["fit", "rank"])
@pytest.mark.parametrize("defect", ["shape", "nonfinite", "nonunit", "truncation"])
def test_malformed_encoder_output_raises_before_return(config, stage, defect):
    manifest = _manifest((CODES[0], "title", "Bean growers"), (CODES[1], "title", "Ōil–seed"))

    def broken(texts):
        vectors, _ = _encode(texts)
        if stage == "fit" or texts == ["query"]:
            if defect == "shape":
                return vectors[:, :-1], 0
            if defect == "nonfinite":
                vectors[0, -2] = np.nan
            if defect == "nonunit":
                vectors[0, :] = 0.0
            if defect == "truncation":
                return vectors, len(texts) + 1
        return vectors, 0

    if stage == "fit":
        with pytest.raises(ValueError, match="Dense encoder"):
            fit_references(manifest, config, encoder=broken)
    else:
        references = fit_references(manifest, config, encoder=broken)
        with pytest.raises(ValueError, match="Dense encoder"):
            references.rank(_queries(("match", "query")))


def test_receipt_and_telemetry_record_batch_size_coverage_and_aggregate_truncation(config):
    config["scorer"]["batch_size"] = 1

    def encode(texts):
        assert len(texts) == 1
        vectors, _ = _encode(texts)
        return vectors, int(texts[0] == "Private query")

    manifest = _manifest((CODES[0], "title", "Bean growers"), (CODES[1], "title", "Ōil–seed"))
    references = fit_references(manifest, config, encoder=encode)
    again = fit_references(manifest, config, encoder=encode)
    result = references.rank(_queries(("one", "Private query"), ("two", "short"), ("three", None)))

    assert references.digest == again.digest
    receipt = references.receipt
    assert receipt["candidate_digest"] == manifest.digest
    assert receipt["recipe"]["frozen_dense"]["dimensions"] == DIMENSIONS
    assert receipt["device"] == "cpu"
    assert receipt["batch_size"] == 1
    assert receipt["candidate_field_coverage"] == {"title": 2, "definition": 0, "example": 0, "index": 0}
    assert "numpy" in receipt["library_versions"]
    assert result.telemetry["query_truncation_count"] == 1
    assert result.telemetry["batch_size"] == 1
    assert result.telemetry["device"] == "cpu"
    assert result.telemetry["hardware"]["machine"]
    assert result.telemetry["elapsed_seconds"] > 0
    assert result.telemetry["mean_query_latency_seconds"] > 0
    assert "Private query" not in json.dumps(result.telemetry)


def test_latency_uses_the_observed_duration_for_each_scorable_query(config, monkeypatch):
    config["scorer"]["batch_size"] = 2
    manifest = _manifest((CODES[0], "title", "Bean growers"), (CODES[1], "title", "Ōil–seed"))
    fitted = fit_references(manifest, config, encoder=_encode)
    clock = iter([0, 2, 6, 8, 18, 20])
    monkeypatch.setattr(references, "perf_counter", lambda: next(clock))

    result = fitted.rank(_queries(("one", "first"), ("blank", None), ("two", "second"), ("three", "third")))

    assert result.telemetry["elapsed_seconds"] == 20
    assert result.telemetry["mean_batch_latency_seconds"] == 7
    assert result.telemetry["mean_query_latency_seconds"] == 6


def test_empty_rank_batches_keep_schema_and_skip_encoding(reference_set):
    empty = reference_set.rank(_queries())
    blank = reference_set.rank(_queries(("blank", ""), ("missing", None)))

    assert empty.query_status.schema == blank.query_status.schema == {
        "case_id": pl.String, "status": pl.String,
    }
    assert empty.query_status.is_empty()
    assert empty.rankings.schema == blank.rankings.schema == {
        "case_id": pl.String, "arm": pl.String, "code": pl.String, "rank": pl.Int64, "score": pl.Float64,
    }
    assert empty.rankings.is_empty() and blank.rankings.is_empty()
    assert blank.query_status.rows() == [("blank", "unscorable"), ("missing", "unscorable")]
    assert blank.telemetry["query_truncation_count"] == 0


@pytest.mark.parametrize("rows", [(("same", "a"), ("same", "b")), ((None, "a"),)])
def test_query_keys_must_be_nonnull_and_unique(reference_set, rows):
    with pytest.raises(ValueError, match="case_id"):
        reference_set.rank(_queries(*rows))


def test_config_rejects_changes_to_the_frozen_recipe(config):
    config["scorer"]["bm25"]["k1"] = 1.5
    with pytest.raises(ValueError, match="frozen scorer recipe"):
        fit_references(_manifest((CODES[0], "title", "Bean growers")), config, encoder=_encode)


def test_pinned_encoder_passes_configured_batch_size_to_sentence_model(config, monkeypatch):
    class SentenceModel:
        device = "cpu"

        def requires_grad_(self, enabled):
            assert not enabled

        def eval(self):
            pass

        def tokenizer(self, documents, **kwargs):
            return {"length": [1] * len(documents)}

        def encode(self, documents, *, batch_size=32, **kwargs):
            assert batch_size == 64
            return _encode(documents)[0]

    monkeypatch.setattr(references.SentenceBackend, "load_base", lambda self, device: SentenceModel())
    monkeypatch.setattr(references, "version", lambda package: "fixture")
    manifest = _manifest((CODES[0], "title", "Bean growers"), (CODES[1], "title", "Ōil–seed"))
    reference_set = fit_references(manifest, config)

    assert reference_set.receipt["encoder"] == "pinned_sentence_backend"
    assert reference_set.receipt["batch_size"] == 64
    result = reference_set.rank(_queries(("match", "ōIL–SEED"), ("other", "query")))
    assert _arm(result, "frozen_dense", "match")["score"].to_list() == [0.25, 0.0]
    assert _arm(result, "frozen_dense", "other")["score"].to_list() == [0.0, 0.0]
