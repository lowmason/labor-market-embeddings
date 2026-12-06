# State × Six-Digit NAICS Employment Growth Implementation Plan

**Status: COMPLETE (2026-12-05)** — executed via subagent-driven-development; nothing deferred.

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the qualified state-by-industry pilot and measure whether a compact pair representation improves known-pair and held-out combination forecasts.

**Architecture:** Project the pinned annual QCEW files and publish separate fit, prediction and scoring manifests. Fit the reference arms and the rank-eight challenger inside each dated split. Freeze forecasts and use a separate scoring command to join outcomes and record findings.

**Tech Stack:** Python 3.12, uv, Polars, NumPy, SciPy, scikit-learn and pytest. The existing optional Hugging Face integration can regenerate frozen MiniLM vectors for a provenance check.

**Spec:** [State × six-digit NAICS employment growth](../../completed/state-naics-employment-growth.md), approved by the owner on December 5, 2026.

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 2 — on plan completion, tick the stage and re-validate later stages against what shipped.

## Global Constraints

- Use the pinned public QCEW archive extracts, state frame, and Stage 1 bridge and codebook. The primary frame covers 2012–2025, 51 jurisdictions and 919 stable industries. Use direct private all-size statewide detail at level 58 and coverage denominators at level 51. Preserve the original disclosure and vintage fields. Label the work retrospective on the common 2022 frame.
- Primary feature-year origins are 2018–2024. Preserve five fixed combination folds, the minimum of four prior inner-training feature years, and the release cutoff at every fit. A prediction key depends on inputs and training support. Outer future-observation eligibility is applied in scoring.
- Freeze the grid `0.0001, 0.001, 0.01, 0.1, 1`, primary text width 16, sensitivity widths 32 and 64, joint rank eight, float64 solver, and 30 alternating sweeps before forecasting. Five complete origins and a 2% practical relative RMSE gain are part of the regime-specific decision in §5 of the spec.
- The 2022–2025 full-codebook window has one descriptive 2024 feature-year origin. Its simple forecasts and coverage stay outside model selection and the pilot decision.
- Reuse the existing dependency lock and Stage 1 ridge primitive. Keep PyTorch within Hugging Face integration. Keep offline fixtures small and separate from the real-data run. Store input archives and generated artifacts under the ignored `artifacts/` directory or in an explicitly supplied local input directory.
- Confine product changes to this state-level workflow. Versioned releases, scheduled reruns, and transfer to entirely new states or industries are outside this plan.

## Review Focus

- A pair with positive released predictors and a suppressed next-year target still receives a forecast, and scoring accounts for that row without treating the target as zero. Tasks 2 and 7.
- Changes to earlier values for an outer-held pair leave transforms, tuning and the fitted model invariant. Changes to held-out origin features may affect only that pair's forecast input. Task 5.
- A single failed inner rotation makes its grid point ineligible. If every candidate fails, the model keeps the frozen validation year and the comparison is incomplete. Task 4.
- A numerically valid partial five-fold run remains visibly incomplete even when the other folds and arms produce reasonable losses. Task 6.
- A rerun pointed at a modified archive or forecast file fails the receipt check, and previously published output remains usable. Tasks 1 and 7.

## Decisions

None.

## File Structure

| Path | Responsibility |
| --- | --- |
| `config/state_naics_sources.json` | Exact bytes of the verified Stage 2 source receipt, including official archive URLs, hashes, release dates and upstream receipt identities. |
| `src/labor_market_embeddings/state_growth/sources.py` | Authenticate local inputs and project statewide QCEW annual cells. |
| `src/labor_market_embeddings/state_growth/panel.py` | Join the fixed frames and build disclosure, coverage, feature and label tables. |
| `src/labor_market_embeddings/state_growth/splits.py` | Enumerate dated slices, entity support and distinct fit, prediction and score keys. |
| `src/labor_market_embeddings/state_growth/features.py` | Fit and apply training-only economic transforms, indicators, state composition and NAICS PCA. |
| `src/labor_market_embeddings/state_growth/references.py` | Fit and select the ridge references and emit both simple forecasts. |
| `src/labor_market_embeddings/state_growth/interaction.py` | Fit the low-rank residual interaction and produce pair vectors. |
| `src/labor_market_embeddings/state_growth/forecast.py` | Run split-local reference and joint fits, collect predictions, choices, vectors and failures. |
| `src/labor_market_embeddings/state_growth/score.py` | Validate prediction and outcome joins, score paired arms and apply the two decision rules. |
| `src/labor_market_embeddings/state_growth/run.py`, `src/labor_market_embeddings/state_growth/cli.py` | Publish and verify receipts and expose the runnable workflow. |
| `tests/state_growth/` | Focused fixtures for input provenance, split leakage, fitting, scoring and an offline run. |
| `specs/labor-market-embeddings-stage-2-findings.md` | Preserve the qualification evidence and append real-data model and timing findings. |

In the interfaces below, `pl` is Polars, `np` is NumPy, and `Path` is `pathlib.Path`. Split identity is `(scope, regime, origin_year, fold)`, with scopes `primary` and `recent`, regimes `known_pair` and `heldout_pair`, fold `-1` for known pairs and folds `0..4` for held-out combinations. Panel keys are `(state, code, feature_year)` with string codes. Sort persisted keys lexically within each split. Forecast identity adds `width` (primary 16, sensitivities 32 and 64, recent 0) and `arm`. Use `zero`, `persistence`, `additive`, `separate`, `state_sector`, `exact_pair`, `bilinear`, `joint`, and `selected_reference` as arm names.

### Task 1 — Authenticate and project statewide QCEW inputs

**Files**

- Create: `config/state_naics_sources.json`, `src/labor_market_embeddings/state_growth/__init__.py`, `src/labor_market_embeddings/state_growth/sources.py`
- Test: `tests/state_growth/test_sources.py`

**Interfaces**

- Consumes: `artifacts/naics-state-stage2/sources.json` as the catalog seed, local ZIP files named `{year}.zip`, the Stage 1 `qualified/qualification.json` and its bridge and code-text tables, and the pinned geography `states.csv`. Use the existing qualification script under `artifacts/naics-state-stage2/` as a behavior reference.
- Produces: `project_annual(archive: Path, year: int, states: tuple[str, ...], national_sha256: str) -> tuple[pl.DataFrame, pl.DataFrame]` for detail and totals. `load_inputs(catalog: Path, archives: Path, stage1: Path, state_reference: Path) -> StateInputs` returns `detail`, `totals`, `bridge`, `code_text`, and `states` as frames, `release_dates: dict[int, date]`, and `identities: dict[str, str]` for the verified inputs.

- [x] **Step 1. Write the failing source tests.** In `test_project_annual_uses_direct_private_cells`, build a miniature annual ZIP with a `01000` member and a `US000` member. Supply level 58 private six-digit `311111`, a level 57 proxy, a public level 58 row, a nonzero size row and a private level 51 total. Assert `detail.select("state", "native_code").rows() == [("01", "311111")]`, `totals["employment"].to_list() == [20]` and that the suppressed detail row preserves `disclosure_code == "N"`. In `test_rejects_changed_archive_and_duplicate_source_key`, assert a one-byte change fails the file hash and duplicate level-58 keys raise before publication. Include a fixture with a mismatched national member digest.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_sources.py`. Expect failure for missing source interfaces before implementation.
- [x] **Step 3. Implement and pin the projection.** Copy the exact public receipt bytes to `config/state_naics_sources.json` after confirming SHA-256 `e9e3cc04cf0bb1391f39e0a39a10cb1eadf0e58678bd4b6b03d78f35ddcdb34e`. Authenticate each archive and national member with its listed SHA-256. Authenticate the supplied Stage 1 receipt and the two table bytes named by it, and authenticate the state reference against `state_reference_sha256`. Select `entity_type` `state` and `district`, check the exact state list against the receipt and keep division codes. Verify one annual member per jurisdiction and unique native keys. Retain `state`, `native_code`, `year`, `agglvl_code`, `disclosure_code`, `employment`, `establishments`, `wages`. Parse `annual_avg_estabs_count` into `establishments`. Require one disclosed positive level-51 total per state-year with native code `10`. Check 14 release dates, archive/member availability, expected annual quarter `A`, correct authority and ZIP member identity.
- [x] **Step 4. Confirm green.** Run `uv run --locked pytest -q tests/state_growth/test_sources.py`. Expect all source fixtures to pass and tampering to raise before a usable input result is returned.
- [x] **Step 5. Commit.** Stage the explicit Task 1 files and commit `feat: qualify pinned statewide QCEW sources`.
  > Deviation: Added a test package marker to prevent a pytest module-name collision with national tests.

### Task 2 — Separate features, dated labels and the split manifests

**Files**

- Create: `src/labor_market_embeddings/state_growth/panel.py`, `src/labor_market_embeddings/state_growth/splits.py`
- Test: `tests/state_growth/test_panel.py`, `tests/state_growth/test_splits.py`

**Interfaces**

- Consumes: Task 1 `StateInputs`.
- Produces: `build_panels(inputs: StateInputs) -> dict[str, StudyPanel]` keyed by scope. `StudyPanel` contains `observations`, `features`, `targets`, `coverage` as frames, `state_codes: tuple[str, ...]`, `industry_codes: tuple[str, ...]`, and `release_dates: dict[int, date]`. Features extend panel keys with `origin_date`, `employment`, `lagged_growth`, `log_employment`, `log_establishments`, `log_wages`, `division_code`, `sector_code`, `ancestor3`, `group_code`, `ancestor5`. Targets extend keys with `target_year`, `label_date`, `growth`. Coverage carries possible, absent, suppressed, invalid, missing-measure, disclosed and positive counts, disclosed jobs and published `private_jobs` by state/year and in aggregate.
- Produces: `enumerate_splits(panel: StudyPanel, scope: str) -> tuple[StudySplit, ...]`. `StudySplit` has `scope`, `regime`, `origin_year`, `fold`, `fit_keys`, `prediction_keys`, `score_keys`, `inner: tuple[InnerSplit, ...]`, and `reason: str | None`. The key frames use panel keys. `InnerSplit` has `validation_year`, `fold`, `fit_keys` and `validation_keys`. Exclusions and key counts are retained with split identity for receipts.

- [x] **Step 1. Write the failing panel and split tests.** `test_future_disclosure_only_changes_score_keys` starts with a supported positive candidate and replaces only its `t+1` disclosure with `N`. Assert the candidate is in both prediction key sets, `modified.score_keys.height == original.score_keys.height - 1`, and the disclosed-zero case also has no score key. `test_release_boundary_and_pair_rotations` supplies a label with `label_date == origin_date` and one a day later. Assert the first key is in the permitted fit and the second is absent. Assert the held-out pair is absent from every fit row of its outer fold and from all inner fits within it, and that each inner fold is absent from its own fit. Include a prediction candidate with an unsupported state or industry and one with both supported but no pair history. `test_latest_supported_inner_year_is_frozen` constructs a latest validation year that fails pre-fit support and asserts selection of the earlier qualifying year, then removes that support and asserts `reason` is populated. Verify that removing observations leaves full-frame modulo-five assignments unchanged, including for the recent 1,012-code rule.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_panel.py tests/state_growth/test_splits.py`. Expect failure for missing modules or routines.
- [x] **Step 3. Implement the panel.** Build the primary universe from the Stage 1 bridge per native vintage and the recent universe from the full `code_text` leaf frame. Preserve source locator and status as in the qualification, and join by string codes with uniqueness checks. Create feature rows using only released `t-1` and `t` observations and official 2022 hierarchy and state division. Create label rows independently with the next-year employment filter and release date. Preserve observed zero and suppression status for coverage. Join state-year totals only into coverage. Verify that disclosure partitions the possible cells and report any residual between visible detail and the aggregate denominator.
- [x] **Step 4. Implement the split rules.** Generate seven primary origins and one recent origin and assign whole pairs by the sum of zero-based sorted full-frame indices modulo five. Use `r < t` and `label_date <= d_t` for outer fit keys. Check known-pair support by prior labeled pair and transfer support by the two marginals in other fits. Build prediction keys from feature availability and support alone. Derive score keys through the independent label join. For inner rotations constrain training dates at the validation release and validation label dates at the outer release. Exclude the outer fold and the inner validation fold from the inner fit. Use the newest earlier validation year with at least four training feature years and scoreable rows in every required rotation. The recent variants have no tuning rotations and use available feature-year 2023 fits for support only.
- [x] **Step 5. Confirm green.** Run the Task 2 command. Expect all masking, release, support and fold fixtures to pass.
- [x] **Step 6. Commit.** Stage the explicit Task 2 files and commit `feat: separate statewide features and dated evaluation keys`.

### Task 3 — Fit the separate state and industry feature transforms

**Files**

- Create: `src/labor_market_embeddings/state_growth/features.py`
- Test: `tests/state_growth/test_features.py`

**Interfaces**

- Consumes: Task 2 feature schema and allowed fit rows. Raw frozen table columns are `code: String`, `vector: List(Float64)` with 384 coordinates per row.
- Produces: `read_frozen_vectors(path: Path) -> pl.DataFrame`, `fit_features(train: pl.DataFrame, frozen: pl.DataFrame, width: int) -> FeatureFit`, and `FeatureFit.transform(rows: pl.DataFrame) -> FeatureBlocks`. `FeatureBlocks` has `shared` and `effects` as SciPy CSR arrays, `state_vectors` and `industry_vectors` as `np.ndarray`, and `vector_supported` as a Boolean row mask. `FeatureFit` retains scaler and PCA arrays, indicator vocabulary and keyed state and industry coordinates for persistence and audit.

- [x] **Step 1. Write the failing feature tests.** In `test_state_profile_averages_years_before_scaling`, use one state with sector-one share `1.0` in one year and `0.0` in the next, with different yearly total employment. Assert the training profile coordinate before standardization is `sqrt(0.5)` and the column is zero when its standard deviation is zero. In `test_industry_pca_ignores_row_multiplicity_and_unused_codes`, duplicate one training code across fit rows, then modify a frozen vector for a code outside the fit. Assert unchanged PCA training mean, components and training-code coordinates. Assert an unknown fitted indicator level has zero columns activated for that field. In `test_frozen_hash_and_dimensions`, reject changed bytes, duplicate codes, a ragged vector and a nonfinite vector. Use a test-only trusted digest injected at the reader's private validation boundary for small fixture files.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_features.py`. Expect missing transform interfaces.
- [x] **Step 3. Implement the feature transforms.** Verify frozen bytes against `63cec1faad95be651630abccba75ab75e502a385c5fc9c847903c91621f4336a` and require exact leaf-frame code coverage when combining with the catalog. Use full-SVD PCA on sorted unique training industries, project train-supported industries, and standardize scores over those unique entities. Require the requested number of finite nonzero components, based on `largest singular value × max(input matrix shape) × floating-point epsilon`. Build state vectors from within-state-year fitting-cell sector shares, averaging across available years, square-rooting and scaling over distinct fit states. Align sectors by their official sorted codes. Fit population means and standard deviations over training rows for economic columns. Map constant columns to zero. Use `OneHotEncoder(handle_unknown="ignore")` for the hierarchy and effect blocks on the fitted levels only. Flag missing supported-component vectors for additive fallback. To regenerate vectors for cross-checking, use Stage 1's `growth.run.real_text` and its frozen control with the pinned revision and recipe. Record the identity and stop the full comparison if the frozen artifact cannot be authenticated.
- [x] **Step 4. Confirm green.** Run the Task 3 command and expect the profile, PCA, hash and unknown-level fixtures to pass.
- [x] **Step 5. Commit.** Stage the explicit Task 3 files and commit `feat: fit fold-local state and NAICS feature blocks`.

### Task 4 — Fit the references and select penalties on common inner rows

**Files**

- Create: `src/labor_market_embeddings/state_growth/references.py`
- Test: `tests/state_growth/test_references.py`

**Interfaces**

- Consumes: Task 3 `FeatureBlocks` and `growth.forecast.fit_block_ridge(blocks, y, penalties)` for the additive and separate models.
- Produces: `FitRows` with ordered features, `FeatureBlocks`, and `growth: np.ndarray`; `ValidationRotation` with `fold: int`, `train: FitRows` and `validation: FitRows`; `ReferenceChoice` with `penalties: dict[str, tuple[float, ...]]`, `inner_rmse: dict[str, float]`, `family: str | None`, and `trials: pl.DataFrame`; `select_references(rotations: tuple[ValidationRotation, ...]) -> ReferenceChoice`; `fit_references(train: FitRows, choice: ReferenceChoice) -> ReferenceFits`; `ReferenceFits.predict(rows: pl.DataFrame, blocks: FeatureBlocks) -> dict[str, np.ndarray]` for fitted arms and the selected-reference copy.
- Produces: `fit_bilinear(train: FitRows, residuals: np.ndarray, penalty: float) -> np.ndarray` in shape `(state_width, industry_width)`; `ReferenceFits.residuals(train: FitRows) -> np.ndarray` for the fitted state × sector parent; and `simple_forecasts(rows: pl.DataFrame) -> dict[str, np.ndarray]` for `zero` and `persistence`. Selection failure raises `IncompleteSelection` with a partial `ReferenceChoice` and the missing arms. Keep current inner year at the orchestration layer. Only a complete reference choice assigns the selected-reference family.

- [x] **Step 1. Write the failing reference tests.** `test_unknown_exact_pair_contributes_zero` asserts `pred["exact_pair"][i] == pred["state_sector"][i]` for a new pair with a supported state and industry, and that the exact-pair contrast is nonzero for a fitted pair with a nonzero residual. `test_bilinear_matches_direct_weighted_ridge` compares the grouped sufficient statistics fit to `np.linalg.solve(X.T @ X + len(y) * penalty * np.eye(X.shape[1]), X.T @ y)` for repeated-pair rows. `test_failed_rotation_invalidates_a_grid_point` supplies complete grid trials and a trial that fails one rotation. Assert selection from complete trials only, pooled squared-error weighting by row count, the larger penalty on a tie and table order for a family tie. Assert `IncompleteSelection` with trial evidence when no complete trial survives. Include a case in which two outer folds choose different families.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_references.py`. Expect failure at the missing reference interfaces.
- [x] **Step 3. Implement the reference fit sequence.** Use the 25 ordered shared/effect penalty combinations for additive ridge. Hold the chosen additive penalties fixed and jointly refit its coefficients with the separate-vector block at five penalties. Freeze the fitted separate parent for state × sector shrinkage. From the same fitted state × sector residuals, independently fit exact pair and full bilinear arms, each at five penalties. Fit residual indicator blocks without another intercept, using `sum(residual) / (group_count + n * penalty)` for a group's adjustment and zero for an unsupported group. Fit the bilinear block without another intercept using the outer products of the standardized inputs in state-major order and the same mean-loss normalization. Accumulate weighted sufficient statistics from pair means and counts in bounded batches and avoid dense exact-pair indicator matrices. Sweep grid points on the same ordered validation keys across all rotations, use row-pooled RMSE and exclude a point if any required prediction is missing, duplicated, nonfinite or a fallback. For tied penalties prefer larger values in specification order. Pick the fitted family per outer split by its selected inner RMSE and break family ties in spec table order. Fit all reference families anew on the outer fit rows. Emit the simple forecasts without fitting.
- [x] **Step 4. Confirm green.** Run the Task 4 command and expect deterministic fixture selection and numerical ridge parity.
- [x] **Step 5. Commit.** Stage the explicit Task 4 files and commit `feat: fit and tune statewide employment-growth references`.

### Task 5 — Fit the joint pair vector and orchestrate target-free forecasts

**Files**

- Create: `src/labor_market_embeddings/state_growth/interaction.py`, `src/labor_market_embeddings/state_growth/forecast.py`
- Test: `tests/state_growth/test_interaction.py`, `tests/state_growth/test_forecast.py`

**Interfaces**

- Consumes: Task 3 transforms and Task 4 reference fitting, residuals and trial conventions.
- Produces: `fit_joint(state: np.ndarray, industry: np.ndarray, residuals: np.ndarray, counts: np.ndarray, within_pair_sse: float, bilinear: np.ndarray, penalty: float) -> JointFit`. Inputs contain one row per fitting pair with its mean residual and positive annual-row count. `within_pair_sse` is the sum of squared annual deviations from those pair means. `JointFit` retains `u`, `v`, `objectives: tuple[float, ...]`, and `stop_reason: str`. `JointFit.embed(state: np.ndarray, industry: np.ndarray) -> np.ndarray` returns eight coordinates per pair.
- Produces: `OuterPacket` with `(scope, regime, origin_year, fold)`, `fit: pl.DataFrame` (features plus that split's permitted `growth`), `predict: pl.DataFrame` (features only), `inner: tuple[InnerPacket, ...]`, and `reason: str | None`. `InnerPacket` carries `fold`, `validation_year` and the permitted `fit` and `validation` frames, each with features and released `growth`. `forecast_split(packet: OuterPacket, frozen: pl.DataFrame, width: int, *, include_joint: bool) -> SplitForecast`. `SplitForecast` contains `predictions`, `choices`, `trials`, `pair_vectors`, `support`, and `failures` frames, plus `model_arrays: dict[str, np.ndarray]`. Predictions carry the forecast identity, `state`, `code`, `prediction`, and `fallback_reason`. Save coefficients and transforms with keyed vocabularies in choices/support artifacts and save the factors and their selected penalty with split identity. Pair vectors carry forecast split and width plus `state`, `code` and `vector`.

- [x] **Step 1. Write the failing joint and leakage tests.** `test_rank_eight_vector_and_objective` uses a controlled matrix with at least eight dimensions per input, verifies `z.shape[1] == 8`, `z.sum(axis=1)` equals `np.einsum("ij,jk,ik->i", g, fit.u @ fit.v.T, a)`, and checks the logged objective against the unaggregated annual mean loss plus the two Frobenius penalties. Include repeated pairs whose residuals differ across years. Check monotonicity within the stated tolerance and at most 30 sweeps. `test_joint_scores_new_supported_pair` asserts a finite vector and forecast for a held-out pair with supported components. For a diagnostic row with a missing component, assert the exact additive forecast is returned with a fallback reason. `test_excluded_history_and_outer_labels_leave_model_invariant` builds packets twice through the real Task 2 splits, alters held-out history and outer labels or disclosure in the second panel, and asserts equal training transforms, selected penalties, factors and frozen predictions for unaffected feature inputs in the held-out split. Assert that a failure across all inner trials preserves `validation_year` in the failure record.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_interaction.py tests/state_growth/test_forecast.py`. Expect failure for missing model functions.
- [x] **Step 3. Implement the joint model.** Start from the same-penalty full-bilinear fit truncated to rank eight and split singular values by square roots. Use zero padding for unused components when the matrix rank is smaller. Alternate exact weighted ridge solves starting with `U`, using the row-count-normalized objective and no additional intercept. Include `within_pair_sse / counts.sum()` in the objective used for logging and relative stopping, since grouping removes that constant from the solves. Use the spec's tolerance with an absolute objective-increase allowance of `1e-12 * max(1, abs(previous_objective))`, log the initialized and full-sweep objectives, and record a finite budget-limit return separately from a failed fit. Reject nonfinite input and solver outputs. Tune all five joint penalties inside the fixed rotations on the state × sector residuals and reuse the corresponding same-penalty bilinear initialization. Outer refitting uses the selected choices and repeats the permitted preprocessing on outer fit rows. Compute the prediction as parent plus summed coordinates. For unsupported vectors, attach the additive fallback and count any fallback on a score key as an incomplete arm. A split without a required complete trial keeps its usable predictions and records the failure. Emit only the two simple forecasts for recent packets. Fit and measure width sensitivities separately and keep width failures distinct.
  > Deviation: Reused shared reference fitting and extracted additive preprocessing in existing Stage 2 modules so independent predictions survive incomplete fits.
- [x] **Step 4. Confirm green.** Run the Task 5 command and expect the objective, cold-pair, fallback and leakage fixtures to pass.
- [x] **Step 5. Commit.** Stage the explicit Task 5 files and commit `feat: fit the rank-eight state-industry challenger`.

### Task 6 — Score matched forecasts and record the separate decisions

**Files**

- Create: `src/labor_market_embeddings/state_growth/score.py`
- Test: `tests/state_growth/test_score.py`

**Interfaces**

- Consumes: Task 2 officially qualified score keys, independent targets, features and coverage denominators, and Task 5 predictions and support/failure records. The support table gives a forecast key's training pair outcome count and distinct other training pairs supporting its state and industry.
- Produces: `score_study(predictions: pl.DataFrame, splits: tuple[StudySplit, ...], panels: dict[str, StudyPanel], support: pl.DataFrame, failures: pl.DataFrame) -> StudyScores`. `StudyScores` carries `coverage`, `origin_losses`, `summary`, `contrasts`, `strata`, `sensitivities`, `overlap`, `width_checks`, `failures`, and `decisions` as frames. Decision statuses are `follow_up`, `retain_reference`, `inconclusive`, with separate named guard columns. Recent scores carry scope `recent` and are outside the decision table.

- [x] **Step 1. Write the failing score tests.** `test_scores_equal_origins_and_origin_normalized_jobs` gives one origin with squared errors `[1, 9]`, employment `[3, 1]`, and another origin with one squared error `[16]`. Assert primary RMSE `sqrt((5 + 16) / 2)` and employment-weighted RMSE `sqrt((3 + 16) / 2)`. `test_incomplete_fold_excluded_from_paired_primary` uses five expected transfer folds and removes the joint forecast for one prediction key. Assert no primary result for that origin and retain its partial records. Parameterize duplicate, nonfinite, unexpected keys and scored fallback. `test_selected_reference_uses_each_fold_family` verifies the pooled selected reference when two folds have different winning family names. `test_separate_decision_guards` asserts the five-origin, 2%, both simple forecasts, sector parent, weighted 2% and sensitivity criteria independently. Include a zero reference RMSE, a sign reversal, a positive main gain falling to zero under a sensitivity, and absence of the descriptive recent check from decisions.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_score.py`. Expect failure for the missing scorer.
- [x] **Step 3. Implement strict joins and metrics.** Validate expected prediction keys for each arm before joining labels. Track missing, unexpected, duplicate, nonfinite and score-key fallback predictions with split identity. Complete primary transfer origins require all five folds with one prediction per expected key and arm. Use one common complete-origin set for the required arms within each regime. Compute losses on matched score keys using feature-year employment for weights. Pool folds within origin, then take equal-origin RMSE. Report selected, fixed and joint forecasts, joint contrasts against all fitted references, and paired origin losses. Report separate raw and matched outcomes for incomplete splits. Show the common-key cross-regime comparison using shared score keys and complete origins. Report width comparisons on common complete rows across compared widths. Keep recent scopes separate and score only the fixed forecasts. For strata, record state, sector, feature-year employment bands `<100`, `100–999`, `≥1,000`, and fit pair-outcome bins `0`, `1–2`, `3–5`, `6+`; include held-out marginal support counts. Report row and job counts from possible, feature-eligible, supported prediction, scoreable and complete sets where relevant. Use level-51 totals for statewide private job coverage, and pre-target supported prediction rows and their jobs as denominators for within-stratum score attrition.
- [x] **Step 4. Implement the decision and sensitivities.** Recompute gains over the split-local reference procedure after omitting each origin and jointly omitting target years 2020 and 2021 when present. Compare absolute errors whenever a reference denominator is zero. Follow §5's priority for inconclusive results and the positive sensitivity requirement. For each regime only, advance with at least five complete origins, at least 2% primary improvement, lower primary RMSE than both simple forecasts and the state × sector parent, and joint weighted RMSE at most `1.02 × reference_weighted_rmse`. Retain the reference procedure when an adequately supported stable result misses a guard. Keep all reasons in the output.
- [x] **Step 5. Confirm green.** Run the Task 6 command. Expect the hand-calculated metrics, incomplete-origin fixtures and regime-specific decisions to pass.
- [x] **Step 6. Commit.** Stage the explicit Task 6 files and commit `feat: score paired statewide backtests by evaluation regime`.

### Task 7 — Publish receipts and wire the command-line workflow

**Files**

- Create: `src/labor_market_embeddings/state_growth/run.py`, `src/labor_market_embeddings/state_growth/cli.py`
- Modify: `pyproject.toml`, `README.md`
- Test: `tests/state_growth/test_run.py`

**Interfaces**

- Consumes: Tasks 1–6 and Stage 1's conventions for atomic publication and SHA-256 inventories. Use stage-specific loading that verifies opened files without loading unrelated tables.
- Produces: `qualify(catalog: Path, archives: Path, stage1: Path, state_reference: Path, out: Path) -> Path`; `freeze_forecasts(qualification: Path, frozen: Path, out: Path, *, references: Path | None = None) -> Path`; `score_forecasts(qualification: Path, forecasts: Path, out: Path) -> Path`; `main() -> None`, exposed as `state-naics-growth`.
- Produces: `qualification.json`, `references.json` or `forecasts.json`, and `results.json`. Each inventory records relative paths, row counts, SHA-256 and predecessor receipt hashes. Saved split artifacts contain distinct outer `fit_keys`, `prediction_keys`, `score_keys` and inner fit and validation keys. Results identify runtime, linear algebra environment, recipe constants and output tables.

- [x] **Step 1. Write the failing integration tests.** `test_offline_receipt_round_trip` invokes the CLI pipeline on a small fixture with one future-suppressed observation and known-pair and held-out splits. It may use fewer years and smaller widths in injected fixture configuration while using the production default rules for all other inputs. Assert the suppressed key has an emitted prediction and contributes zero score rows, selected families survive handoff, and two scorings of the same frozen predictions produce identical tables. `test_forecast_loader_never_opens_outer_targets` instruments the file loader and asserts access to only split fit and validation labels and never the all-year targets or outer score-key files. `test_tampered_forecast_has_no_results_receipt` alters a published forecast table and checks nonzero exit, no new result receipt and unchanged earlier stage outputs.
- [x] **Step 2. Confirm red.** Run `uv run --locked pytest -q tests/state_growth/test_run.py`. Expect failure for the missing pipeline entry points.
- [x] **Step 3. Implement authenticated stage publication.** `qualify` emits coverage, features, and key manifests, hashes expected keys and publishes score labels separately. Materialize forecast-readable label subsets scoped to outer fit and inner fit/validation keys, with dates and whole-pair exclusions. Partition tables per split or write them in bounded batches. The forecast path reads only features, fitted-support material, those permitted label subsets, and prediction manifests. `freeze_forecasts(..., references=None)` publishes a reference-only run for primary widths and recent simple forecasts. With a compatible `references` receipt, fit the full sequence and confirm its reference rows and choices agree with the frozen reference run, within a fixed float64 tolerance of `rtol=1e-10, atol=1e-10` for predictions. Record timings for the reference run and combined run separately. Bind the reference receipt, frozen vector hash and pinned source/split identities. Persist portable numeric coefficient and transform artifacts, fits and vectors by split. The scorer checks the full forecasts receipt and the matching qualification before opening score masks and labels. Refuse altered files, wrong stage identities and nonempty output directories. Publish atomically following Stage 1's receipt pattern.
  > Deviation: Published keyed feature subsets per split and added bounded split concurrency for the full study.
- [x] **Step 4. Wire the CLI and README.** Add `state-naics-growth qualify --catalog PATH --archives DIR --stage1 PATH --state-reference PATH --out DIR`, `state-naics-growth references --qualification PATH --frozen PATH --out DIR`, `state-naics-growth forecast --qualification PATH --frozen PATH --references PATH --out DIR`, and `state-naics-growth score --qualification PATH --forecasts PATH --out DIR`. Document the commands below, the source prerequisites and where to find coverage, failures and decisions. Keep `naics-growth` behavior unchanged.
- [x] **Step 5. Confirm green.** Run `uv run --locked pytest -q tests/state_growth/test_run.py` and `uv run --locked pytest -q`. Expect the four CLI stages and existing national tests to pass. Run `uv run --locked state-naics-growth --help` and verify all four commands are listed.
- [x] **Step 6. Commit.** Stage the explicit Task 7 files and commit `feat: publish the statewide growth study workflow`.

### Task 8 — Run the pinned study and extend the findings

**Files**

- Modify: `specs/labor-market-embeddings-stage-2-findings.md`
- Read: `artifacts/naics-state-stage2/sources.json`, `artifacts/naics-state-stage2/verify.py`, and the Stage 1 qualification and frozen vector artifacts

**Interfaces**

- Consumes: Task 7 CLI and published receipts, the archive URLs and checksums in `config/state_naics_sources.json`, and the owner-approved stage spec.
- Produces: the local run receipts and a checked-in finding for both forecast regimes, the recent descriptive assessment, width sensitivities and the measured elapsed times. Use the writing-plans completion protocol only after execution and review.

- [x] **Step 1. Stage authenticated inputs.** Reuse the known local annual ZIPs from `/private/tmp/lme-stage2-qcew` if available, or acquire `2012.zip` through `2025.zip` from the exact recorded catalog URLs. Verify before consumption and reject changed bytes. The qualified Stage 1 receipt is at `artifacts/naics-growth/qualified/qualification.json`. The captured state reference with SHA-256 `6dc0176836ccc964d51185503dcf95ae6030203b2487bfceffe8922cbde536ba` is at `~/.agents/skills/geographic-codes/data/states.csv` in the qualification workspace. Choose any `artifacts/naics-growth/checkpoints/*/frozen.parquet` with the pinned hash. If a required pinned input cannot be recovered, record the missing identity and preserve the verified coverage result.
- [x] **Step 2. Qualify and reconcile the real keys.** Use fresh output directories and explicit input paths. In the fixture-free run below set `archive_dir`, `state_ref` and `frozen` to verified local paths.

  ```sh
  base=artifacts/state-naics-growth
  uv run --locked state-naics-growth qualify \
    --catalog config/state_naics_sources.json --archives "$archive_dir" \
    --stage1 artifacts/naics-growth/qualified/qualification.json \
    --state-reference "$state_ref" --out "$base/qualified"
  ```

  Expect a verified qualification receipt and matching scoreable keys for 194,580 known-pair rows, 196,929 held-out combination rows and 194,540 common keys over seven primary origins. Confirm distinct pair counts `30,647` and `31,142`, recent counts `30,581` and `31,017`, and 42 primary outer splits. Compare per-state annual disclosure and jobs with the original coverage files. If key counts differ, reconcile exact identities before proceeding. Prediction manifests may be larger because future disclosures are evaluated at scoring.
- [x] **Step 3. Run and inspect reference forecasts.** Check returned support, elapsed time and failures independently of outer scores. Record the reference receipt before starting the challenger.

  ```sh
  uv run --locked state-naics-growth references \
    --qualification "$base/qualified/qualification.json" --frozen "$frozen" \
    --out "$base/references"
  ```

- [x] **Step 4. Run and freeze the full forecast suite.** Check each split identity, the full-bilinear and joint trial counts, the primary rank and widths, objective logs and fallback records. Verify the final reference predictions against the saved reference run.
  > Deviation: The first combined run stopped on reference parity. Fixed state-profile reduction order, regenerated references, and replayed the combined run to retain inner objective histories. The final replay used three workers under host memory pressure.

  ```sh
  uv run --locked state-naics-growth forecast \
    --qualification "$base/qualified/qualification.json" --frozen "$frozen" \
    --references "$base/references/references.json" --out "$base/forecast"
  ```

- [x] **Step 5. Score both regimes and verify repeatability.** Recompute the main paired RMSE from frozen predictions and independently joined labels. Run scoring twice into separate directories and compare score table hashes. Compare arm counts, failure counts, support, width diagnostics, and each guard to the spec. Expect reproducible tables and a decision for each regime, including inconclusive when support is insufficient.

  ```sh
  uv run --locked state-naics-growth score \
    --qualification "$base/qualified/qualification.json" \
    --forecasts "$base/forecast/forecasts.json" --out "$base/scored"
  uv run --locked state-naics-growth score \
    --qualification "$base/qualified/qualification.json" \
    --forecasts "$base/forecast/forecasts.json" --out "$base/scored-repeat"
  ```

- [x] **Step 6. Write the real-data findings.** Preserve the coverage checkpoint. Add the two separate decisions, paired errors and origin omission ranges, weighting and size/history/state/sector diagnostics, overlap and width checks, recent simple forecasts, runtime and resource costs, and exact input and result receipt identities. State the historical-archive limitation and any failures, deviations or evidence still needed. Characterize the full bilinear comparison as one between complete estimators.
- [x] **Step 7. Verify and commit the evidence.** Run `uv run --locked pytest -q` and `git diff --check`, and verify the published receipt and table hashes cited by the findings. Commit `docs: record the state NAICS employment growth pilot`. After the final execution review, run the plan completion protocol to retire the plan and spec and update the Stage 2 roadmap entry.

## Handoff to later stages

None: last stage.
