"""Official codebook documents and fold-specific training pairs."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol

import polars as pl


SEED = 20261205
PER_CODE = 4
MANIFEST = ["code", "group_code", "phrase", "document", "source_locator"]


@dataclass(frozen=True)
class AdaptationCorpus:
    documents: pl.DataFrame
    audit: pl.DataFrame
    digest: str


@dataclass(frozen=True)
class TextVectors:
    frozen: pl.DataFrame
    adapted: pl.DataFrame | None
    record: dict


class TextProvider(Protocol):
    def vectors(self, excluded_groups: frozenset[str]) -> TextVectors: ...


def _clean(value):
    return " ".join((value or "").split())


def build_adaptation_corpus(code_text: pl.DataFrame, phrases: pl.DataFrame) -> AdaptationCorpus:
    targets = {}
    copies = {}
    for code, group, title, definition in code_text.select(
        "code", "group_code", "title", "definition"
    ).sort("code").iter_rows():
        if len(code) != 6 or not code.isdigit():
            continue
        title, definition = _clean(title), _clean(definition)
        if code in targets or not title or not group:
            raise ValueError(f"Invalid codebook document for {code}")
        document = title if not definition or definition == title else f"{title}\n{definition}"
        targets[code] = group, document
        copies[code] = {s.casefold() for s in (title, definition, _clean(document))}

    rows = phrases.select("code", "text", "kind", "source_locator").sort(
        "code", "source_locator", "kind", "text"
    ).rows()
    assignments = defaultdict(set)
    for code, raw, kind, _ in rows:
        if code in targets and kind in {"index", "example"}:
            assignments[_clean(raw).casefold()].add(code)

    seen = set()
    audit = []
    for code, raw, kind, locator in rows:
        phrase = _clean(raw)
        key = phrase.casefold()
        group, document = targets.get(code, (None, None))
        if code not in targets:
            reason = "nonleaf_or_unknown"
        elif kind not in {"index", "example"} or not key:
            reason = "ineligible"
        elif len(assignments[key]) > 1:
            reason = "ambiguous"
        elif key in copies[code]:
            reason = "target_copy"
        elif (code, key) in seen:
            reason = "duplicate"
        else:
            reason = "accepted"
            seen.add((code, key))
        audit.append((code, group, phrase, document, locator, raw, kind, reason))
    documents = pl.DataFrame([(code, *values) for code, values in targets.items()],
                             schema=dict.fromkeys(["code", "group_code", "document"], pl.String),
                             orient="row")
    audited = pl.DataFrame(audit, schema=dict.fromkeys(MANIFEST + ["raw", "kind", "reason"], pl.String),
                           orient="row")
    digest = sha256((documents.write_json() + audited.write_json()).encode()).hexdigest()
    return AdaptationCorpus(documents, audited, digest)


def adaptation_manifest(corpus: AdaptationCorpus, excluded_groups: frozenset[str]) -> pl.DataFrame:
    return corpus.audit.filter(
        (pl.col("reason") == "accepted") & ~pl.col("group_code").is_in(sorted(excluded_groups))
    ).select(MANIFEST)


def training_entries(manifest: pl.DataFrame) -> pl.DataFrame:
    indices = []
    for (code,), group in manifest.with_row_index().group_by("code", maintain_order=True):
        ordered = sorted(group.select("index", "phrase").iter_rows(), key=lambda row:
                         sha256(f"{SEED}|{code}|{row[1].casefold()}".encode()).digest())
        indices.extend(ordered[i % len(ordered)][0] for i in range(PER_CODE))
    return manifest[indices, :]
