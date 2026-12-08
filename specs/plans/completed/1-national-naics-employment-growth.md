# National NAICS Employment Growth Implementation Plan

**Status: COMPLETE (2026-12-05)** — executed via subagent-driven-development; nothing deferred.

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and run the national QCEW pilot comparing the selected ridge reference, frozen MiniLM control, and fresh NAICS code-text challenger.

**Architecture:** Qualify public inputs and write separate feature and target tables before constructing time and group splits. Fit both text arms and the ridge models against explicit split keys, then score the published predictions with one paired evaluator. Keep training artifacts local and write the Stage 1 findings from measured outputs.

**Tech Stack:** Python 3.12, `uv`, Hatchling, Polars with Calamine for Census workbooks, NumPy, SciPy, scikit-learn, pytest, and Sentence Transformers plus Hugging Face Datasets in an optional `hf` extra.

**Spec:** [National NAICS employment growth](../../completed/national-naics-employment-growth.md), approved by the owner on December 5, 2026 at `f72880e`.

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 1 — on plan completion, tick the
stage and re-validate later stages against what shipped.

## Global Constraints

- “Implement the study from scratch in `labor-market-embeddings`. Limit PyTorch to Hugging Face integration.” Keep imports that require the `hf` group in `hf_text.py`, loaded only for a real encoder run.
- Apply §§3–5 of the spec. Use the 2012–2025 stable-industry panel for the primary result, 2022–2025 for the broader coverage check, feature years 2018–2024 for outer forecasting, and feature years 2013–2017 for the pre-fit resolution check. Label the common NAICS 2022 result retrospective.
- Use public BLS releases and official Census classification text. Use no predecessor training artifact or benchmark text in any fit. Freeze source bytes and classification rules before outcomes are scored.
- The text model starts from `sentence-transformers/all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Use the same 256-token input limit, attention-mask mean pooling, L2 normalization, and fold-local 16-component PCA for both arms.
- Preserve the approved penalty grid `0.0001, 0.001, 0.01, 0.1, 1`, five transfer folds, minimum four earlier inner-training feature years, and 2% practical RMSE rule. Apply the same downstream tuning opportunity and score keys to the two text arms.
- Keep graph challengers, industry–place pairs, adaptation on employment outcomes, versioned model releases, and scheduled reruns outside this plan. Keep ordinary tests offline. Acquire and fit on the real inputs in Task 9.
- Resolve and lock dependencies when implementing Task 1. Store downloads, study tables, and checkpoints under ignored `artifacts/naics-growth/`. Put the findings and their source and run identifiers in the repository.

## Review Focus

1. A six-digit code keeps its spelling while accepting part of another industry at a revision. The panel excludes it even when a filtered concordance makes the link look unique. Task 2, `test_unchanged_spelling_with_partial_inflow_is_excluded`.
2. The same national industry cell is present as an observed zero in one year and is withheld in another. The coverage output distinguishes the states and neither row supplies a log employment value. Task 3, `test_zero_and_suppression_get_distinct_eligibility_reasons`.
3. A previous reference year has a label scheduled for release after the forecast origin. The split excludes it even when the label is present in the downloaded archive. Task 4, `test_later_release_does_not_enter_training`.
4. An inner transfer fit has two excluded groups. The adaptation manifest excludes both groups, including a descendant outside the stable QCEW cohort. Task 5, `test_inner_manifest_excludes_both_holdouts_and_nonstable_descendants`.
5. One text arm produces a different set of predictions, or one transfer fold fails. The scorer reports the missing arm or fold and refuses a pooled contrast on mismatched rows. Task 7, `test_mismatched_rows_and_partial_transfer_are_reported`.

## Decisions

- **D1** (owner, plan review, 2026-12-05): approve Plan 1 and execute it in order via subagent-driven-development through the real-data pilot and findings. Applied in: Tasks 1–9.

---

## File Structure

| Path | Responsibility |
| --- | --- |
| `pyproject.toml`, `uv.lock`, `.gitignore` | Package, Python and optional training dependencies, and local output exclusions |
| `config/naics_growth_sources.toml` | Official source locations, annual release evidence, and explicit scope rulings for exceptional concordance links |
| `src/labor_market_embeddings/growth/sources.py` | Acquire or verify public inputs, project national CSVs, and read the frozen receipt |
| `src/labor_market_embeddings/growth/naics.py` | Official industry structure, code text, activity phrases, and stable-cohort bridge |
| `src/labor_market_embeddings/growth/panel.py` | Private national QCEW cells, reconciliation, features, targets, and coverage |
| `src/labor_market_embeddings/growth/splits.py` | Release-aware forecast and validation keys, group folds, and pre-fit resolution |
| `src/labor_market_embeddings/growth/text.py`, `src/labor_market_embeddings/growth/hf_text.py` | Adaptation manifests and cache identity, plus the isolated Hugging Face integration |
| `src/labor_market_embeddings/growth/forecast.py` | Fold-local preprocessing, ridge, selection, and feature-only outer prediction |
| `src/labor_market_embeddings/growth/score.py` | Paired results, sensitivity checks, decisions, and descriptive diagnostics |
| `src/labor_market_embeddings/growth/run.py`, `src/labor_market_embeddings/growth/cli.py`, `README.md` | Pilot entry points, output assembly, and invocation instructions |
| `specs/labor-market-embeddings-stage-1-findings.md` | Measured evidence and Stage 2 input |

The `growth` package initializer can be empty. The table interfaces use strings for codes and `Int64` years and `Float64` model values. Sort keys explicitly, assert required columns, and reject duplicate keys at the producing boundary. Define types alongside the task that owns them. Use `Path` for file interfaces and Parquet for local table outputs.

### Task 1: Public source receipt and national input projection

**Files:**

- Create: `pyproject.toml`, `uv.lock`, `.gitignore`
- Create: `config/naics_growth_sources.toml`
- Create: `src/labor_market_embeddings/__init__.py`, `src/labor_market_embeddings/growth/__init__.py`, `src/labor_market_embeddings/growth/sources.py`
- Test: `tests/growth/test_sources.py`

**Interfaces:**

- Consumes: `read_catalog(path: Path) -> SourceCatalog` parses public URLs, the annual release entries, and optional cited scope rulings. The catalog defines unique `source_id` values and the relative local names.
- Produces: `acquire_inputs(catalog: SourceCatalog, root: Path) -> Path` publishes `inputs.json`; `verify_inputs(receipt_path: Path) -> VerifiedInputs` verifies hashes and exposes `file(source_id: str) -> Path`, `release_date(year: int) -> date | None`, `missing_years: tuple[int, ...]`, and `scope_rulings: tuple[ScopeRuling, ...]`. A `ScopeRuling` has `from_vintage, from_code, to_vintage, to_code, coverage, source_locator`. `project_national_csv(archive: Path, year: int, destination: Path) -> str` returns the selected member name.
- Receipt entry fields: `source_id`, `url`, `requested_year`, `released_on`, `release_evidence`, `revision_status`, `retrieved_at`, `status`, `path`, `sha256`; add `archive_sha256` and `archive_member` for a ZIP projection. Unavailable entries have `status = "unavailable"` and a reason, and supply no file. Use an explicit `catalog_sha256` and record the cited release and scope metadata in the receipt.

- [x] **Step 1: Write failing source tests.** Create a tiny annual ZIP with one `2012.annual US000 U.S. TOTAL.csv` and one state member. Use a local archive and a fake fetcher or local file handler.

  ```python
  assert project_national_csv(archive, 2012, national) == "2012.annual US000 U.S. TOTAL.csv"
  assert read_csv(national)["area_fips"].unique().to_list() == ["US000"]
  with pytest.raises(ValueError, match="sha256"):
      verify_inputs(receipt_with_modified_projection)
  ```

  `test_two_national_members_are_rejected` asserts that two candidate members produce an error and publish no destination. `test_unavailable_year_has_no_source_path` asserts a missing year is visible and `.file("qcew_2012")` gives a source-specific error.

- [x] **Step 2: Run the source tests before adding the implementation.** Create the Python 3.12 `uv` project and test dependency group as part of this task, then run `uv run pytest -q tests/growth/test_sources.py`. Expect failure because `growth.sources` or its functions are absent.

- [x] **Step 3: Implement the public input path.** Map `qcew_{year}` for `2012` through `2025` to the BLS annual by-area archive `https://data.bls.gov/cew/data/files/{year}/csv/{year}_annual_by_area.zip`. Select a single basename that identifies `US000` and the requested annual year, then check the member’s `area_fips`, `year`, and annual `qtr` values. Read the member as a stream to a temporary file and publish verified bytes atomically. Discard the transient archive after recording its hash. Keep the exact archive/member names and reuse a valid receipt for a same-input retry. Never join rows from different pulls of an annual file.

  Register `structure_2012`, `structure_2017`, `structure_2022`, `concordance_2012_2017` and `concordance_2017_2022` with the official URLs in [reference inputs][reference-inputs]. Register `descriptions_2022` and `index_2022` using `https://www.census.gov/naics/2022NAICS/2022_NAICS_Descriptions.xlsx` and `https://www.census.gov/naics/2022NAICS/2022_NAICS_Index_File.xlsx`. Use `released_on` for the documented final annual publication, with its source in `release_evidence`. Task 9 fills and checks the actual release evidence, recording unknown dates explicitly. Read the public HTML or downloads at execution time only. Add package dependencies for Polars with `fastexcel`, NumPy, SciPy, scikit-learn and `pytest` as a dev dependency, and put `sentence-transformers` and `datasets` in the optional `hf` extra. Lock with `uv lock`. Ignore `artifacts/` and standard Python caches.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_sources.py`; expect all source tests to pass. Run `uv lock --check`; expect the lock to be current.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: qualify national QCEW study sources`.

### Task 2: NAICS structure, text, and stable-industry bridge

**Files:**

- Create: `src/labor_market_embeddings/growth/naics.py`
- Test: `tests/growth/test_naics.py`

**Interfaces:**

- Consumes: `VerifiedInputs` and catalog scope rulings from Task 1.
- Produces: `read_naics(inputs: VerifiedInputs) -> NaicsData`, with `nodes` (`vintage, code, level, title, parent_code, change_indicator`), `links` (`from_vintage, from_code, to_vintage, to_code, coverage, source_locator`), `code_text` (`code, title, definition, group_code, sector_code`), and `phrases` (`code, text, kind, source_locator`). `build_stable_bridge(naics: NaicsData) -> BridgeResult` returns `accepted` (`vintage, source_code, canonical_code, source_locator`) and `excluded` (`vintage, source_code, reason`).
- Preserved hierarchy fields for downstream callers: `sector_code`, `ancestor3`, `group_code` (four-digit), and `ancestor5` from official parent links. `ancestor_codes(code: str, vintage: int) -> tuple[str, str, str, str]` is a method on `NaicsData`. `BridgeResult.accepted` includes a 2022 identity row for each code that bridges both revisions.

- [x] **Step 1: Write failing bridge and text tests.** Use artificial codes and fixtures with Census workbook headers or the exact normalized input tables.

  ```python
  def test_unchanged_spelling_with_partial_inflow_is_excluded(naics_with_partial):
      bridge = build_stable_bridge(naics_with_partial)
      assert "445110" not in bridge.accepted["canonical_code"].to_list()
      assert bridge.excluded.filter(pl.col("source_code") == "445110").height > 0

  def test_verified_direct_recode_composes_both_legs(naics_with_direct_recode):
      rows = build_stable_bridge(naics_with_direct_recode).accepted.sort("vintage")
      assert rows.select("vintage", "source_code", "canonical_code").rows() == [
          (2012, "111111", "111113"), (2017, "111112", "111113"), (2022, "111113", "111113")
      ]
  ```

  `test_examples_end_at_cross_references` asserts that an affirmative example remains in `phrases`, the accompanying cross-reference text is excluded, and the independent definition is in `code_text`. `test_merged_sector_uses_explicit_parent` asserts the sector code is `31-33` for a fixture anchored under `31-33`.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_naics.py`; expect a failure for the missing NAICS interface.

- [x] **Step 3: Implement the official readers and bridge.** Read the Census structures and change indicators for 2012, 2017 and 2022 and both complete adjacent concordances. Normalize six-digit lexical keys, retain the full relation before classification, and count cardinality in both directions. Strip a source marker from a code only into a separate qualifier field. Admit same-scope identities and direct recodes with source evidence. Require an explicit cited `full` ruling when scope is unresolved from the structured source. A scope ruling can establish evidence for a link but cannot override a split, partial edge, merge, or multiple neighbor. Use `coverage = "full" | "partial" | "unknown"`; preserve the rejection reason before composing the two accepted links. Walk the published hierarchy, including ranged sectors, to produce ancestors and prove any sole-child relationship used later.

  Read sheet `2022_NAICS_Descriptions` with columns `Code` and `Description` in row order. Keep the definition before `Illustrative Examples:` or `Cross-References:`. Read affirmative examples between the examples heading and the next section. Read `NAICS22` and `INDEX ITEM DESCRIPTION` on `2022NAICS` for index phrases. Keep source row locators for both. Decode the actual workbook headers at execution against the official inputs and fixture-test any format variant. Use the published title for a missing definition. Keep ambiguous or missing scope excluded and quantified. Cite the [BLS 2022 revision table][bls-revision] for 2017→2022 full and partial movements, and Census structure change indicators and concordances across both bridges.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_naics.py`; expect the recode, partial, hierarchy, and example tests to pass.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: build the stable NAICS bridge and code text`.

### Task 3: Qualified QCEW features, targets, and coverage

**Files:**

- Create: `src/labor_market_embeddings/growth/panel.py`
- Test: `tests/growth/test_panel.py`

**Interfaces:**

- Consumes: `VerifiedInputs`, `NaicsData`, and `BridgeResult` from Tasks 1–2.
- Produces: `build_panels(inputs: VerifiedInputs, naics: NaicsData, bridge: BridgeResult) -> StudyPanels` with `primary: Panel`, `recent: Panel`, `coverage: pl.DataFrame`, and `reconciliation: pl.DataFrame`.
- `Panel.features`: `(code, feature_year)` plus `employment_t`, `lagged_growth`, `log_employment`, `log_establishments`, `log_wages`, `sector_code`, `ancestor3`, `group_code`, `ancestor5`, and `origin_date`. `Panel.targets`: `(code, feature_year)`, `target_year`, `target_available_date`, and `growth`. `coverage`: `(panel, year, sector_code, reason)` with eligible and missing counts and disclosed employment with an explicit denominator and unavailable-mass indicator. Keep features and targets as separate tables.

- [x] **Step 1: Write failing panel tests.** Build a national fixture with a wrong ownership, an all-size control, a missing year, a suppressed row encoded as zero and a disclosed zero. Add a sole-child and a multi-child specialty trade case, and a source containing both a usable direct row and its parent.

  ```python
  def test_zero_and_suppression_get_distinct_eligibility_reasons(panel_fixture):
      panels = build_panels(panel_fixture.inputs, panel_fixture.naics, panel_fixture.bridge)
      reasons = set(panels.coverage["reason"])
      assert {"suppressed", "observed_zero"} <= reasons
      assert panel_fixture.bad_keys.isdisjoint(panels.primary.features.select("code", "feature_year").rows())

  def test_exact_year_joins_keep_missing_targets_out_of_feature_eligibility(growth_panel):
      assert ("111111", 2023) in growth_panel.features.select("code", "feature_year").rows()
      assert ("111111", 2023) not in growth_panel.targets.select("code", "feature_year").rows()
  ```

  `test_only_verified_sole_child_parent_can_supply_a_leaf` asserts use of level `17` for the verified exception, absence for a multi-child parent, and precedence for a direct level `18` record even when it is withheld. `test_reconciliation_keeps_excluded_employment_visible` asserts that an excluded disclosed code contributes to the explicit residual rather than to covered employment or to rounding. Check one growth value against `100 * log(110 / 100)`.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_panel.py`; expect failure for the missing panel builder.

- [x] **Step 3: Implement the panel and checks.** Use `US000`, private ownership `5`, all sizes `0`, national six-digit level `18`, and integer reference years. Use the public national five-digit level `17` only for BLS specialty trade exceptions substantiated by the hierarchy and QCEW scope for the year. Choose at most one source row per code-year and refuse duplicates. Preserve distinct missing, suppressed, zero and excluded reasons. Compute all features with exact `t-1` and `t` joins and labels with exact `t` and `t+1` joins. Read the origin date for `t` and the label release date for `t+1` from Task 1. Include all usable within-vintage 2022 codes in `recent` independently of bridge eligibility. Produce coverage and reconcile available raw published detail to BLS private national total at level `11`. Use `0.5 * (number_of_independently_rounded_detail_rows + 1)` as the employment rounding allowance in a fully reconciled, exhaustive comparison. Report missing and excluded residuals, wages without the employment rounding allowance, and unexplained discrepancies with code-year detail. Stop model scoring for unresolved identities or reconciliation failures, preserving qualification output.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_panel.py`; expect all panel tests to pass.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: assemble the national QCEW forecast panels`.

### Task 4: Forecast origins, group splits, and the pre-fit check

**Files:**

- Create: `src/labor_market_embeddings/growth/splits.py`
- Test: `tests/growth/test_splits.py`

**Interfaces:**

- Consumes: `StudyPanels.primary`, the stable 2022 hierarchy and `Panel` table keys.
- Produces: `assign_group_folds(stable_groups: pl.DataFrame) -> pl.DataFrame` with `sector_code, group_code, fold` (`0`–`4`); `enumerate_splits(panel: Panel, groups: pl.DataFrame) -> tuple[OuterSplit, ...]`; `prefit_resolution(panel: Panel, splits: tuple[OuterSplit, ...]) -> dict[str, object]`.
- `OuterSplit`: `regime` (`known` or `transfer`), `origin_year`, `heldout_fold: int | None`, `train_keys`, `forecast_keys`, `inner_candidates: tuple[tuple[InnerSplit, ...], ...]` ordered latest first, and `reason: str | None`. `InnerSplit`: `validation_year`, `heldout_fold: int | None`, `train_keys`, `validation_keys`, and `excluded_groups: frozenset[str]`. The outer exclusion set is `excluded_groups` on `OuterSplit` as well. All key tables contain `code, feature_year`; `forecast_keys` are selected from features and do not depend on outer target observability.

- [x] **Step 1: Write failing split and resolution tests.** Include a dated label exactly at the origin, one posted a day late, a later validation year lacking four training years, and a transfer rotation with no scoring rows.

  ```python
  def test_later_release_does_not_enter_training(dated_panel):
      split = find_known_split(enumerate_splits(dated_panel, empty_groups()), 2018)
      keys = set(split.train_keys.rows())
      assert ("111111", 2017) in keys
      assert ("111112", 2017) not in keys

  def test_inner_transfer_keeps_outer_holdout_excluded(transfer_split):
      assert all(
          transfer_split.excluded_groups <= inner.excluded_groups
          for candidate in transfer_split.inner_candidates for inner in candidate
      )
      assert all(len(candidate) == 4 for candidate in transfer_split.inner_candidates)
  ```

  `test_missing_outer_target_does_not_change_forecast_keys` compares key tables after nulling one outer label. `test_resolution_uses_calibration_origins_only` asserts qualifying calibration years are from `2013`–`2017`, that mean persistence MSE `100` yields a practical MSE change of `3.96`, and that one calibration year reports unresolved resolution.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_splits.py`; expect failure for the missing split functions.

- [x] **Step 3: Implement the release-aware splits and resolution check.** Sort stable four-digit codes within sector, assign by index modulo five, and sort results by code. Expand training by year and admit a target only with an earlier feature year and `target_available_date <= origin_date`. Missing date evidence prevents a dated fit using that label or origin. Known-industry prediction keys require training history at the respective outer or inner fit. Build transfer outer keys only for their assigned group, and construct each candidate inner year as the four group rotations using the other three inner-training folds. Apply the four-earlier-year minimum to each inner fit. Continue to earlier candidate years if support is missing. Return planned unsupported origins with reasons. Compute the paired calibration losses and sample standard deviation before text fitting, record the `0.0396 × mean carried-forward MSE` comparison, and mark fewer than five qualified primary origins descriptive. The check cannot change the chosen threshold, candidate, or scope.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_splits.py`; expect all tests to pass, including date equality and the separate target eligibility check.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: define release-aware NAICS forecast splits`.

### Task 5: Frozen MiniLM and fold-specific code-text adaptation

**Files:**

- Create: `src/labor_market_embeddings/growth/text.py`, `src/labor_market_embeddings/growth/hf_text.py`
- Test: `tests/growth/test_text.py`, `tests/growth/test_hf_text.py`

**Interfaces:**

- Consumes: `NaicsData.code_text`, `NaicsData.phrases`, the official four-digit group in the full codebook, and the `excluded_groups` sets from Task 4.
- Produces: `build_adaptation_corpus(code_text: pl.DataFrame, phrases: pl.DataFrame) -> AdaptationCorpus`; `adaptation_manifest(corpus: AdaptationCorpus, excluded_groups: frozenset[str]) -> pl.DataFrame` with `code, group_code, phrase, document, source_locator`; and `TextProvider.vectors(excluded_groups: frozenset[str]) -> TextVectors` returning `frozen` and `adapted` tables with `code, vector` and a record of model/corpus hashes, fit budget, device and run status. Add `make_hf_provider(naics: NaicsData, cache_dir: Path, device: str) -> TextProvider` in `hf_text.py`. `TextProvider` is a narrow protocol so forecast tests can supply a fixture without loading Hugging Face.

- [x] **Step 1: Write failing text tests.** Create a codebook with a phrase shared by an allowed and a held-out code, two unique allowed examples, and an excluded descendant outside the QCEW cohort. Inject a fake Hugging Face encoder and trainer in the backend tests.

  ```python
  def test_inner_manifest_excludes_both_holdouts_and_nonstable_descendants(codebook):
      corpus = build_adaptation_corpus(codebook.code_text, codebook.phrases)
      manifest = adaptation_manifest(corpus, frozenset({"1111", "1112"}))
      assert set(manifest["group_code"]) == {"1113"}
      assert "111219" not in manifest["code"].to_list()
      assert "shared phrase" not in manifest["phrase"].str.to_lowercase().to_list()
  ```

  `test_adaptation_cache_reuses_exact_fit_only` asserts that equal group permissions, corpus and recipe reuse one fit, and a changed exclusion set starts from base weights. `test_control_and_challenger_encode_identical_documents` checks input code order, window 256, pooling and L2 normalization on the two adapter calls. `test_base_checkpoint_stays_frozen_and_failed_fit_is_reported` checks that a simulated training failure cannot populate a successful adapted cache entry. `test_same_code_positives_are_never_in_batch_negatives` checks actual prepared batch contents, including repeated phrases sampled for a sparse code.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_text.py tests/growth/test_hf_text.py`; expect failure for absent text interfaces. The test command uses the fake backend and the ordinary dependency group.

- [x] **Step 3: Implement corpus, contrastive adaptation, and inference.** Normalize full-codebook phrase assignments once, then drop ambiguity, copies, non-leaf and negative entries as in §4. Filter the manifest using the split’s full exclusion set, with no fold-specific recomputation of the ambiguity filter. Use `title + "\n" + definition`, falling back to title for an empty definition, for all prediction documents. Keep original provenance for accepted and excluded phrases.

  Use a fixed pilot recipe. Draw four training entries per represented code in deterministic order from a seed-ordered phrase list, cycling a list shorter than four. Use ascending SHA-256 of `20261205|code|normalized_phrase` to order the pool. Train one epoch with batch size 32, seed and data seed `20261205`, AdamW at `2e-5`, weight decay `0.01`, linear schedule and 10% warmup, float32, and `MultipleNegativesRankingLoss(scale=20.0)` with `BatchSamplers.NO_DUPLICATES`. Present the trainer with only `anchor` and `positive` text columns, with a fixed target string per code. A batch must have at least two distinct target codes. Use the trainer’s supported sampler factory to exclude singleton batches from both iteration and the reported step count. Record actual exposure. Use CPU by default and record any selected device before scoring. Disable evaluation-based checkpoint selection and save the final scheduled weights. Use the pinned MiniLM revision in both arms and record version, pooling, input truncation, seed, examples, updates, device time and actual checkpoint hash. Only the Hugging Face integration imports the optional backend. [Training API][sbert-training] · [Batch sampler][sbert-sampler]

  Reuse a checkpoint only for the same sorted excluded groups, full corpus hash, filtered manifest, base revision, recipe, and device. Use the all-codebook fit for the known and recent comparisons. In transfer, use both outer and current inner exclusions when applicable. The fixed encoder computes vectors for every requested code, including held-out codes, only at inference. Fit PCA later in Task 6. Publish complete cache entries atomically and make a failed training fit visible to the runner.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_text.py tests/growth/test_hf_text.py`; expect all tests to pass with no model download. The real checkpoint smoke check is in Task 9.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: add frozen and NAICS-adapted text encoders`.

### Task 6: Fold-local ridge, model selection, and predictions

**Files:**

- Create: `src/labor_market_embeddings/growth/forecast.py`
- Test: `tests/growth/test_forecast.py`

**Interfaces:**

- Consumes: `Panel`, `OuterSplit`, `InnerSplit`, and `TextProvider`.
- Produces: `fit_block_ridge(blocks: tuple[scipy.sparse.spmatrix | np.ndarray, ...], y: np.ndarray, penalties: tuple[float, ...]) -> BlockRidge`; `BlockRidge.predict(blocks: tuple[scipy.sparse.spmatrix | np.ndarray, ...]) -> np.ndarray`; `predict_primary(panel: Panel, splits: tuple[OuterSplit, ...], text: TextProvider) -> ForecastResult`; `predict_recent(panel: Panel, selection: SelectedFit | None, text: TextProvider) -> ForecastResult`.
- `ForecastResult.predictions` columns: `regime` (`known`, `transfer`, `recent`), `origin_year` (feature year), `fold` (`-1` for non-transfer), `code`, `arm`, `prediction`; there is no outcome column. Arm IDs are `zero`, `persistence`, `hierarchy`, `hierarchy_leaf`, `selected`, `frozen`, `adapted`. `ForecastResult.expected_keys` contains the forecast identity without the `arm` column, including any attempted keys that failed to produce a prediction. `ForecastResult.selections` records `SelectedFit` per supported outer split, containing reference family, ridge penalties per arm, chosen inner year and keys, and `ForecastResult.failures` records scoped diagnostics. Store the final known-industry 2024 selection for the recent check.

- [x] **Step 1: Write failing forecasting tests.** Use at least 17 independent training vectors for the PCA success fixture, and separate examples with an absent leaf or a constant column.

  ```python
  def test_block_ridge_uses_mean_loss_scaling():
      x = np.array([[-1.0], [1.0]])
      model = fit_block_ridge((x,), np.array([-2.0, 2.0]), (1.0,))
      np.testing.assert_allclose(model.predict((x,)), [-1.0, 1.0])

  def test_outer_labels_leave_predictions_and_selection_unchanged(pilot_fixture):
      initial = predict_primary(pilot_fixture.panel, pilot_fixture.splits, pilot_fixture.text)
      altered = predict_primary(pilot_fixture.with_changed_current_outer_labels(),
                                pilot_fixture.splits, pilot_fixture.text)
      assert initial.predictions.equals(altered.predictions)
      assert initial.selections == altered.selections
  ```

  Use a single outer origin in the label mutation fixture so the changed outcomes are unavailable to every fit. `test_excluded_training_rows_leave_transfer_fit_unchanged` mutates excluded-group feature values and targets in prior-year panel rows, while holding the origin features fixed, and asserts identical selections and predictions. `test_pca_centers_unique_training_codes_only` repeats one code’s training years and mutates a held-out vector, asserting the fitted PCA training mean is unchanged and each code enters PCA once. `test_unknown_industry_uses_estimated_ancestors` asserts the unseen six-digit dummy is zero. `test_rank_deficient_text_prevents_paired_forecast` asserts a rank-15 arm yields a recorded unavailable paired fold. `test_reference_family_and_ties_are_shared` asserts an inner RMSE tie prefers `hierarchy` and penalty ties favor larger shared, leaf, then embedding penalties. `test_recent_reuses_2024_selection` asserts only feature-year 2023 fits and 2024 forecasts, with no inner tuning in recent data.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_forecast.py`; expect failure at the missing forecast interface.

- [x] **Step 3: Implement block ridge and the split runner.** Use a sparse design for dummies, centered numerical blocks with training means and population standard deviations, and zero values for constant columns. Fit separate PCA for each text arm on sorted distinct training industries before numerical scaling. Use deterministic full SVD and qualify 16 nonzero components with the standard matrix-rank tolerance. For penalties `λ_j`, fit scikit-learn `Ridge(alpha=n_train, fit_intercept=True, solver="lsqr", tol=1e-10)` on concatenated blocks `X_j / sqrt(λ_j)` and apply the same column scaling at prediction. This implements mean squared error plus blockwise penalties. Keep economic and ancestor terms in one block, with optional leaf and text blocks. Use zero for unavailable dummy coefficients.

  For each outer split, take the latest qualifying common inner candidate after the pre-score feature/rank checks. Evaluate the grid and pick the reference family using pooled inner equal-industry RMSE within the origin, breaking ties as specified. For transfer use the same four inner held-out rotations for every model. Tune frozen and adapted readouts separately on the selected shared family with identical grids and rows. Refit both reference families, the selected reference, and both text models on the authorized outer training keys. Read only the training and inner-validation targets named by those keys. Produce target-free outer forecasts and failure records. A failed adaptation fit keeps the paired comparison unavailable for its corresponding fold and permits standalone diagnostics. For recent data use the 2024 known selection and all-codebook checkpoint, fit from only 2023 feature rows with released 2024 labels, and predict 2024 feature rows for the seen cohort. Report coverage alone if the 2024 choice or usable rows are missing. Carry the same predictions into the overlap summary.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_forecast.py`; expect the objective, PCA, group fallback, mutation, and recent inheritance tests to pass.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: fit and forecast the matched national growth arms`.

### Task 7: Paired scoring, sensitivity, and pilot decision

**Files:**

- Create: `src/labor_market_embeddings/growth/score.py`
- Test: `tests/growth/test_score.py`

**Interfaces:**

- Consumes: target-free `ForecastResult` plus `StudyPanels` and the stable 2022 code set. Scoring can see target availability. Fit functions cannot consume this result.
- Produces: `score_study(primary: ForecastResult, recent: ForecastResult, panels: StudyPanels, stable_codes: frozenset[str]) -> StudyScores`; `StudyScores.paired`, `.origin_losses`, `.summary`, `.sensitivity`, `.strata`, `.decision`, and `.failures`. `.decision` carries `primary_status` (`follow_up`, `retain_reference`, `inconclusive`), the observed guards, and `adaptation_gain_supported: bool`. Each row of `.paired` has common prediction identity, observed growth, and origin employment before any arm differences are aggregated.

- [x] **Step 1: Write failing scoring tests using hand-computed losses.** Provide arm predictions and separate target and feature tables. Give one year two squared errors of 4 and another year one squared error of 16.

  ```python
  def test_origin_means_receive_equal_weight(two_origin_scores):
      summary = score_study(**two_origin_scores).summary
      assert summary_for(summary, "known", "selected")["rmse"] == pytest.approx(sqrt(10))

  def test_mismatched_rows_and_partial_transfer_are_reported(incomplete_scores):
      scored = score_study(**incomplete_scores)
      assert "missing_arm_rows" in scored.failures["reason"].to_list()
      assert "incomplete_transfer_origin" in scored.failures["reason"].to_list()
      assert not scored.summary.filter(pl.col("regime") == "transfer").height
  ```

  `test_all_arms_omitting_the_same_expected_row_is_reported` asserts a failure even when the observed keys agree across arms. `test_weighting_is_normalized_within_origin` uses different jobs per origin to assert that the two origin means still weigh equally. `test_primary_gate_and_adaptation_increment_are_separate` verifies that exceeding the 2% selected-reference threshold can qualify the primary contrast while an advantage for frozen MiniLM leaves the attribution flag false. Add hand-scored cases for fewer than five origins, the employment-weighted 2% guard, and sign reversals after omitting an origin or jointly omitting outcome years 2020 and 2021.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_score.py`; expect failure for the missing paired scorer.

- [x] **Step 3: Implement paired scoring.** Assert each arm’s keys are unique and verify exact key identity against `expected_keys` before computing paired losses. Discard an unobservable target from all arms together. Treat a missing expected arm prediction as an origin or fold failure. Pool only full five-fold transfer origins. Keep diagnostics for partial folds and any standalone reference results. For the recent check score the full population and stable intersection from the same predictions. Use weighted and equal-industry MSE within origins and then average the origin MSEs before taking the square root. Pair the three planned contrasts and report every origin’s losses, relative improvement, leave-one-origin recomputations, and the joint pandemic-year omission. Use `undefined` with a reason for a zero relative-improvement denominator or an empty score population. Group strata by sector and equal-count employment terciles per origin, breaking employment ties by code. Use the §5 rules literally, including the reference benchmarks, employment-weighted guard and separate adapted-vs-frozen attribution result. Keep transfer and recent findings separate from the primary decision.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q tests/growth/test_score.py`; expect all arithmetic, pairing, and decision cases to pass.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: score the paired NAICS growth forecasts`.

### Task 8: Study entry points and offline integration check

**Files:**

- Create: `src/labor_market_embeddings/growth/run.py`, `src/labor_market_embeddings/growth/cli.py`
- Modify: `pyproject.toml`, `README.md`
- Test: `tests/growth/test_run.py`

**Interfaces:**

- Consumes: `acquire_inputs`, `verify_inputs`, `read_naics`, `build_stable_bridge`, `build_panels`, `enumerate_splits`, `prefit_resolution`, `make_hf_provider`, `predict_primary`, `predict_recent`, and `score_study`.
- Produces: `qualify(receipt: Path, out: Path) -> Path`; `freeze_forecasts(qualification: Path, out: Path, text: TextProvider) -> Path`; `score_forecasts(qualification: Path, forecast_receipt: Path, out: Path) -> Path`; `main(argv: Sequence[str] | None = None) -> int`, exposed as `naics-growth`. Return paths to `qualification.json`, `forecasts.json`, and `results.json`. Each receipt names and hashes its tables and records predecessor receipt hashes.
- CLI: `naics-growth fetch --catalog PATH --out DIR`; `naics-growth qualify --inputs PATH --out DIR`; `naics-growth forecast --qualification PATH --out DIR --device cpu`; `naics-growth score --qualification PATH --forecasts PATH --out DIR`. `forecast` supports an explicit device, with `cpu` the default.

- [x] **Step 1: Write the failing offline integration checks.** Generate a complete miniature study, with at least 20 training codes and enough origins for both text arms to run at rank 16. Use deterministic fixture vectors and allowed-group receipts from the fake provider. Exercise the public functions and CLI help without importing the optional training backend.

  ```python
  assert read_json(qualification)["prefit"]["qualified_origin_count"] >= 5
  assert "growth" not in pl.read_parquet(forecast_table).columns
  assert set(read_json(results)["contrasts"]) == {
      "adapted_vs_selected", "adapted_vs_frozen", "frozen_vs_selected",
  }
  with pytest.raises(ValueError, match="qualification hash"):
      score_forecasts(other_qualification, forecast_receipt, tmp_path / "bad")
  ```

  `test_ineligible_inputs_preserve_qualification_and_skip_scoring` checks that a blocked study still writes a coverage report and reason and cannot emit a favorable decision. `test_non_hf_cli_help` checks `main(["--help"])` renders all four subcommands without loading a model.

- [x] **Step 2: Verify red.** Run `uv run --locked pytest -q tests/growth/test_run.py`; expect failure for the missing entry points.

- [x] **Step 3: Implement the entry points.** `qualify` writes stable bridge, coverage, exclusions, reconciliation, split inventory, pre-fit comparison, and separate feature and target tables. Save the selected input hashes, dates and catalog identity. `forecast` loads the verified qualification and uses an injected provider or the explicit Hugging Face device. For the real provider, verify the first frozen inference against the pinned revision, 384-dimensional finite normalized vectors and the 256-token truncation rule before starting adaptation. Write forecasts, expected keys, selections, checkpoint/manifest evidence and scoped failures. At this step, record model budget, package versions, elapsed time and retained data. `score` verifies the frozen forecast and qualification relationship, then joins targets and outputs scores, sensitivity, diagnostics and decision. Fail on partial writes or mismatched receipts, retain recoverable previous outputs, and permit an explicit new run directory. Document the four commands and `--extra hf` for forecasting in the README. Keep artifact filenames and receipt paths in the CLI output.

- [x] **Step 4: Verify.** Run `uv run --locked pytest -q` and `uv run --locked naics-growth --help`. Expect the full offline suite to pass and help to list all four commands with no model required.

- [x] **Step 5: Commit.** Stage this task’s files and commit `feat: wire the national NAICS study workflow`.

### Task 9: Qualify public inputs, execute the pilot, and record findings

**Files:**

- Modify: `config/naics_growth_sources.toml` with verified release evidence and cited scope rulings used in this run
- Create: `specs/labor-market-embeddings-stage-1-findings.md`

**Interfaces:**

- Consumes: The verified four-command workflow and locked dependencies. Compare the committed plan and approved spec before running on the real sources.
- Produces: Stage 1 findings with panel and score identities and elapsed costs. Real data and model files stay in the ignored run directories. Stage 2 consumes the findings and their limits.

- [x] **Step 1: Verify the offline gate and prepare the source catalog.** Run `uv run --locked pytest -q` and inspect a fresh pass. Link each final QCEW annual release date to its official full-release evidence, using the BLS [annual release archive][release-archive] and [publication rules][release-rules]. Record unknown or unrecoverable dates and runs as such. Verify whole-scope recodes against the official metadata before writing a scope ruling. Leave unresolved links excluded. Use the official BLS archive paths and the cited Census files, including the official NAICS text sources.

- [x] **Step 2: Acquire the inputs.** Run `uv run --locked naics-growth fetch --catalog config/naics_growth_sources.toml --out artifacts/naics-growth/inputs`. Expect `inputs.json` with identified archive projections, file hashes, release evidence, and any unavailable years. Review reported failures and recover official inputs or retain their explicit unavailable status.

- [x] **Step 3: Qualify and freeze the study population.** Run `uv run --locked naics-growth qualify --inputs artifacts/naics-growth/inputs/inputs.json --out artifacts/naics-growth/qualified`. Expect `qualification.json`, bridge exclusions, both coverage populations, release-aware split inventory and pre-fit resolution. Independently reconcile one released national year to its published private total and verify the raw-vintage and canonical counts. Review every reconciliation failure or missing origin before training. If the panel cannot support a comparison, preserve the coverage output, publish the insufficient-evidence findings, and skip the affected fits.

- [x] **Step 4: Verify the real Hugging Face path and freeze forecasts.** Run `uv sync --locked --extra hf` and confirm it installs the locked integration. Then run `uv run --locked --extra hf naics-growth forecast --qualification artifacts/naics-growth/qualified/qualification.json --out artifacts/naics-growth/forecast --device cpu`. Expect the frozen inference canary to pass before the first adaptation. On completion expect `forecasts.json`, verified text manifests, one frozen and one all-codebook adapted representation, separate eligible group adaptation fits, and target-free prediction tables. Inspect the excluded group manifests and device/run-time records. Keep the initial recipe fixed. A failed adaptation fit can be retried with the same inputs, recipe, seed and device after a recoverable runtime error. Record failures that leave a fold unavailable.

- [x] **Step 5: Score and check the findings numerically.** Run `uv run --locked naics-growth score --qualification artifacts/naics-growth/qualified/qualification.json --forecasts artifacts/naics-growth/forecast/forecasts.json --out artifacts/naics-growth/scored`. Expect `results.json`, the three paired contrasts, origin losses, recent coverage comparison, sensitivities, and the primary decision or a scoped inconclusive record. Independently recalculate one origin’s paired RMSE and the aggregate primary contrast from saved predictions. Verify every claim against the matched score rows and decision guards.

- [x] **Step 6: Write the findings.** Record both period ranges, input and split identifiers, bridge and disclosure coverage, inability to recover as-of information where applicable, the pre-fit resolution and both transfer and recent diagnostics. Report the outcome against the hierarchy reference, the incremental contrast against frozen MiniLM, every threshold guard, training and run costs, failures, and what Stage 2 can use. Report an inconclusive result where the approved rules require it. Record the implementation scope and runtime constraints in the findings.

> Deviation: the real source run used hash-verified copies for Census inputs after HTTP 403, and addressed official-header, rounding, checkpoint, and lagged-release compatibility as documented in the findings.

- [x] **Step 7: Verify and commit the evidence.** Run `uv run --locked pytest -q`, `git diff --check`, and verify source, forecast and score receipt hashes referenced by the findings. Commit the catalog and findings as `docs: record the national NAICS employment growth pilot`. After the execution review, run the writing-plans completion protocol and the Stage 1 roadmap handoff. The completion stamp belongs to execution after reviewing the real result.

## Handoff to later stages

- Stage 2 consumes [Stage 1 findings](../../findings/labor-market-embeddings-stage-1-findings.md). The national comparison was inconclusive. The adapted arm did not clear the pilot threshold, its incremental gain over frozen MiniLM changed direction across origin-omission checks, and zero growth had the lowest equal-industry RMSE. Start Stage 2 with its own industry-by-place coverage qualification and reference comparison.
- Real QCEW files required the official establishment field and bounded rounding of partial employment detail, and the locked Hugging Face runtime required checking the pinned local snapshot directly. Final review added a lagged-release availability guard. Requalification reproduced all 13 saved pilot tables byte for byte. The findings identify the exact receipts used for fitting and scoring.

[reference-inputs]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/v11-ita-naics-mapping.md
[bls-revision]: https://www.bls.gov/cew/classifications/industry/naics-2022.htm
[sbert-training]: https://www.sbert.net/docs/sentence_transformer/training_overview.html
[sbert-sampler]: https://www.sbert.net/docs/package_reference/sentence_transformer/sampler.html
[release-archive]: https://www.bls.gov/bls/news-release/cewqtr.htm
[release-rules]: https://www.bls.gov/opub/hom/cew/presentation.htm#publications
