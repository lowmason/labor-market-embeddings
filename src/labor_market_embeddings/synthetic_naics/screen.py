"""Mechanical eligibility and counts-only index-comparison evidence."""

import hashlib
import re
from collections import Counter, defaultdict

import polars as pl

METHOD = "naics_embedder.panels.index_roles.verify_role_leakage@2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9"


def normalize(text):
    return re.sub("[^A-Za-z0-9]+", " ", text or "").strip().lower()


def _segments(text):
    return {
        normalize(text),
        *(normalize(s) for s in re.split(r"[.!?\n]+", text or "")),
    } - {""}


def _trigrams(text):
    return {
        word[i : i + 3]
        for token in text.split()
        for word in [f" {token} "]
        for i in range(len(word) - 2)
    }


class _References:
    def __init__(self, references):
        self.exact = {}
        for row in references.sort("locator").iter_rows(named=True):
            terms = (
                _segments(row["text"])
                if row["kind"] == "definition"
                else {normalize(row["text"])}
            )
            for term in sorted(terms - {""}):
                self.exact.setdefault(term, row["locator"])
        self.sets = {term: _trigrams(term) for term in self.exact}
        self.frequency = Counter(g for grams in self.sets.values() for g in grams)
        self.prefixes = defaultdict(list)
        for term, grams in self.sets.items():
            for gram in self.prefix(grams):
                self.prefixes[gram].append(term)

    def prefix(self, grams):
        # At 90% Jaccard, each set can have at most floor(size / 10)
        # nonshared shingles. These ordered prefixes must intersect.
        return sorted(grams, key=lambda g: (self.frequency[g], g))[
            : len(grams) // 10 + 1
        ]

    def match(self, description):
        segments = sorted(_segments(description))
        for segment in segments:
            if segment in self.exact:
                return "exact", self.exact[segment]
        for segment in segments:
            grams = _trigrams(segment)
            terms = {
                term
                for gram in self.prefix(grams)
                for term in self.prefixes.get(gram, ())
            }
            for term in sorted(terms):
                other = self.sets[term]
                if 10 * len(grams & other) >= 9 * len(grams | other):
                    return "near", self.exact[term]
        return None, None


def screen_candidates(candidates, references, *, resolutions=None):
    """Keep the complete ledger, tagging active eligible representatives."""
    lookup = _References(references)
    valid = set(references["code"])
    rows = candidates.to_dicts()
    groups = defaultdict(list)
    for row in rows:
        row.setdefault("active", True)
        text = normalize(row["description"])
        reasons = []
        if row["code"] not in valid:
            reasons.append("invalid_code")
        if not text:
            reasons.append("empty_text")
        if row["response_status"] != "generated":
            reasons.append("generation_error")
        match, locator = lookup.match(row["description"])
        if match:
            reasons.append(f"census_{match}_copy")
        row.update(
            normalized_text=text,
            rejection_reasons=reasons,
            match_type=match,
            match_locator=locator,
        )
        if text:
            groups[text].append(row)
    resolutions = dict(resolutions or {})
    for text, group in groups.items():
        if len({r["code"] for r in group}) > 1:
            chosen = resolutions.pop(text, None)
            if chosen and chosen not in {r["example_id"] for r in group if r["active"]}:
                raise ValueError(
                    "Collision resolution must select an active group member"
                )
            for row in group:
                if row["example_id"] != chosen:
                    row["rejection_reasons"].append("cross_code_collision")
        eligible = sorted(
            (r for r in group if r["active"] and not r["rejection_reasons"]),
            key=lambda r: r["example_id"],
        )
        for row in eligible[1:]:
            row["rejection_reasons"].append("same_code_duplicate")
    if resolutions:
        raise ValueError("Resolution references an unknown collision")
    for row in rows:
        row["mechanically_eligible"] = row["active"] and not row["rejection_reasons"]
    return pl.DataFrame(
        rows,
        infer_schema_length=None,
        schema_overrides={
            "match_type": pl.String,
            "match_locator": pl.String,
            "rejection_reasons": pl.List(pl.String),
        },
    )


def comparison_receipt(
    screened,
    required_role_counts,
    evidence=None,
    *,
    role_table_sha256="05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a",
):
    """Bind strict counts-only held-out comparison evidence to the active inventory."""
    candidates = (
        screened.filter(pl.col("active") & pl.col("mechanically_eligible"))
        .select("example_id", "description")
        .sort("example_id")
    )
    pending = {
        "schema_version": 1,
        "candidate_sha256": hashlib.sha256(
            candidates.write_ndjson().encode()
        ).hexdigest(),
        "candidate_count": candidates.height,
        "method_revision": METHOD,
        "role_table_sha256": role_table_sha256,
        "role_counts": {},
        "match_counts": {},
        "status": "unavailable",
    }
    if evidence is None:
        return pending
    if evidence.keys() != pending.keys() or any(
        evidence[k] != pending[k]
        for k in (
            "schema_version",
            "candidate_sha256",
            "candidate_count",
            "method_revision",
            "role_table_sha256",
        )
    ):
        raise ValueError("Inapplicable comparison receipt")
    if evidence == pending:
        return pending
    roles = evidence["role_counts"]
    matches = evidence["match_counts"]
    if (
        roles != required_role_counts
        or not isinstance(roles, dict)
        or any(type(value) is not int for value in roles.values())
        or not isinstance(matches, dict)
        or matches.keys() != roles.keys()
    ):
        raise ValueError("Invalid checked role coverage")
    for role, counts in matches.items():
        if (
            not isinstance(counts, dict)
            or set(counts) != {"exact", "near_duplicate"}
            or any(
                type(n) is not int or not 0 <= n <= roles[role] for n in counts.values()
            )
        ):
            raise ValueError("Invalid held-out match counts")
    has_matches = any(any(counts.values()) for counts in matches.values())
    if evidence["status"] != ("issue" if has_matches else "clear"):
        raise ValueError("Mismatch between comparison status and counts")
    return evidence
