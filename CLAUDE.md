# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Research code for single-domain embeddings of U.S. industries (NAICS 2022), occupations (SOC 2018)
and places. It succeeds `naics-embedder` (sibling checkout `../naics-embedder`); reference data
comes from the sibling `embedding-data`. Implementation is from scratch here, and PyTorch is used
only through Hugging Face integration. ADR `specs/adr/0001-keep-embedding-spaces-separate-by-domain.md`
keeps each embedding space to one domain. Work order is industry, then occupation, then geography.

## Commands

Python is pinned to 3.12. Always run through uv with the lockfile.

```sh
uv run --locked --extra hf pytest -q                                   # full suite, ~4 min
uv run --locked --extra hf pytest -q tests/retrieval/test_rerank.py     # one file
uv run --locked --extra hf pytest -q tests/growth/test_run.py::test_name  # one test
```

- Use `--extra hf` for full coverage. Without it, torch-dependent tests skip through
  `pytest.importorskip("torch")`; guard new torch tests the same way. `uv run` does not remove an
  extra once installed — use `uv sync --locked` to get back to the base environment.
- About 35 tests skip even with `hf`. They need `NAICS_EMBEDDER_REPO` (a predecessor checkout) or
  local signed dispatch archives under `artifacts/`.
- No linter, formatter or type checker is configured.

Entry points:

- Console scripts: `naics-growth` (fetch → qualify → forecast → score) and `state-naics-growth`
  (qualify → references → forecast → score).
- Module CLIs: `python -m labor_market_embeddings.{retrieval,relatedness,synthetic_naics}.cli` and
  `python -m labor_market_embeddings.synthetic_naics.scale_cli`.
- README.md holds the full run recipes and operator contracts. For `state-naics-growth`, fix
  `POLARS_MAX_THREADS=4 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1` across
  fit stages for reproducibility; `STATE_NAICS_GROWTH_WORKERS` (2–6) enables worker processes.

## Architecture

Packages under `src/labor_market_embeddings/`, each matched by `tests/<package>/`:

- `growth/` — Stage 1 national NAICS growth study. Also the shared base: NAICS codebook reading
  (`naics.py`), the Hugging Face text encoder and fine-tuning (`hf_text.py`), panel and forecast
  code. `state_growth/` and `retrieval/` import from it.
- `state_growth/` — Stage 2 state × industry growth backtest on QCEW archives, reusing Stage 1
  qualification and frozen industry vectors.
- `synthetic_naics/` — generation, screening, blind review, ledger and release of synthetic
  NAICS 2022 owner-text descriptions. Most modules are one per wave or plan
  (`scale_wave<N>_{opening,execution,requalification,...}.py`), each bound to a specific plan.
- `retrieval/` — Stages 4–5 owner-text → six-digit NAICS benchmark (BM25, char trigrams, frozen
  encoder, rank fusion, rerank, shortlist). `admission.py` gates access to producer evidence.
- `relatedness/` — Stage 6 shared-employer relatedness judge qualification, with its own admission.
- `occupation/` — planned by `specs/plans/21-occupation-spec.md` (Stage 9); not yet present.

Cross-cutting conventions:

- Every stage writes a JSON receipt with relative paths and SHA-256 digests, and the next stage
  verifies those identities before it joins data. `retrieval/admission.py:metadata_digest` hashes
  metadata objects. Each run needs a fresh output directory, so do not reuse one.
- Generated data and runs go under the gitignored `artifacts/` or an explicit input root.
- Keep NAICS and SOC codes as strings.
- Producer evidence is governed by evidence-role assignments (role IDs such as `P-JUDGE-DEV`). Code
  must not read an evidence panel without a verified admission and freeze.

## Spec paths are load-bearing

Code and tests reference files under `specs/` by literal path:

- `CONSUMER` constants in `retrieval/admission.py`, `retrieval/shortlist_admission.py` and
  `relatedness/admission.py` are frozen identity strings. They stay the same after the spec moves
  to `specs/completed/`.
- The `scale_wave*` modules pin their plan paths under `specs/plans/`.
- Some tests read findings files by path, for example
  `tests/synthetic_naics/test_scale_requalification.py`.

Before you move, rename or delete a file under `specs/`, grep `src/` and `tests/` for its path.

## Planning workflow

The work is staged in `specs/labor-market-embeddings-roadmap.md`, which names the
`derive-roadmap` skill as the way to resume. Each stage moves through a spec, a plan in
`specs/plans/` and then `completed/`. Other records:

- `specs/findings/` holds stage results.
- `specs/history.md` records deviations from each plan.
- `specs/deferred_items.md` tracks deferred work.
- `specs/adr/` holds decisions.
- `.handoff/` holds handoff briefs for fresh sessions.

Domain specs live in `specs/{industry,occupation,geography}/`.
