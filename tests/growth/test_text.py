import polars as pl

from labor_market_embeddings.growth.text import adaptation_manifest, build_adaptation_corpus, training_entries


def sample_corpus():
    texts = pl.DataFrame({
        "code": ["111111", "111219", "111311", "111312"],
        "group_code": ["1111", "1112", "1113", "1113"],
        "title": ["Wheat", "Rice", "Tea  plants", "Herbs"],
        "definition": ["", "", " Green tea ", " Herbs  "],
    })
    rows = [
        ("111111", " shared Phrase ", "index"), ("111311", "shared   phrase", "index"),
        ("111219", "rice activity", "example"), ("111311", "tea growing", "index"),
        ("111311", "TEA Growing", "example"), ("111312", "herb picking", "index"),
        ("1113", "nonleaf", "index"), ("111312", "negative", "excluded"),
        ("111311", "tea plants GREEN tea", "index"),
    ]
    phrases = pl.DataFrame([(*r, str(i)) for i, r in enumerate(rows)],
                           schema=["code", "text", "kind", "source_locator"], orient="row")
    return build_adaptation_corpus(texts, phrases)


def test_full_codebook_ambiguity_and_excluded_descendants():
    corpus = sample_corpus()
    manifest = adaptation_manifest(corpus, frozenset({"1111", "1112"}))
    assert manifest["code"].to_list() == ["111311", "111312"]
    assert [s.casefold() for s in manifest["phrase"]] == ["tea growing", "herb picking"]
    assert manifest["document"].to_list() == ["Tea plants\nGreen tea", "Herbs"]
    assert sorted(corpus.audit["source_locator"]) == sorted(map(str, range(9)))
    assert sorted(training_entries(manifest)["code"]) == ["111311"] * 4 + ["111312"] * 4
