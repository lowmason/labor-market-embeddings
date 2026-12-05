# Stage 2 design for state × six-digit NAICS employment growth

**Status · December 5, 2026.** Proposed modeling and evaluation design for the owner-selected state panel. Coverage qualification is complete. [Roadmap][roadmap] · [Coverage findings][coverage]

## 1. Question and scope

Does a compact state–industry vector improve annual private covered-employment growth forecasts beyond local economic predictors, separate state and industry features, and regularized interactions? The two claims are **forward prediction for known pairs** and **transfer to withheld combinations of supported states and industries**. Evaluate each claim on its own population. Held-out combinations still have disclosed local predictors at the forecast date. The result concerns state-level point forecasts on disclosed cells with an observable growth target. County and metro forecasts, transfer to entirely new states or industries, vector similarity claims, and artifact release are outside this pilot. [Project specification][project] · [Domain decision][domain-adr]

| Approach | Role in the comparison |
| --- | --- |
| Additive state and industry features | Measure what the two entities contribute independently, using hierarchy, regularized effects and separate vectors. |
| Regularized interaction terms | A state × sector effect can transfer through broader groups. An exact-pair effect can capture persistent local growth differences on known pairs. A full bilinear interaction tests the same input vectors at higher capacity. |
| Learned low-rank interaction | Proposed challenger. Share the interaction across states and industries and produce one compact vector for each supported pair. |

Stage 1 found an inconclusive national embedding result, with zero growth having the lowest primary RMSE. Carry forward the simple forecasts, ridge comparison and origin-level checks. Use Stage 1's frozen encoder as a controlled input, with the national width findings informing only the local sensitivity settings. [Stage 1 findings][national]

## 2. Panel and forecast clock

- **Primary population.** Use annual QCEW for 2012–2025, all establishment sizes (`size_code = 0`), private ownership (`own_code = 5`), the 50 states and District of Columbia, and directly published statewide six-digit industry rows (`agglvl_code = 58`). Use statewide private totals (`agglvl_code = 51`) as coverage denominators. Reuse Stage 1's verified one-to-one bridges from NAICS 2012 and 2017 to the 919 stable NAICS 2022 industries. Preserve the native QCEW codes and vintage and use the two-character state FIPS, canonical six-digit NAICS code and feature year as the panel key. The panel is unbalanced. Keep suppressed, absent, invalid and disclosed-zero cells distinct. Use direct cells throughout, including for specialty trades. [Coverage findings][coverage] · [BLS aggregation levels][levels] · [BLS annual file layout][layout]
- **Inputs and label.** For pair $(s,i)$, let $E_t$ be annual-average covered jobs at workplaces in the state. At feature year $t$, require disclosed positive employment at $t-1$ and $t$, plus positive annual-average establishments and nominal annual wages at $t$. Predict $y_t = 100(\log E_{t+1}-\log E_t)$ in log growth points. Scoring requires disclosed positive employment at $t+1$. The future disclosure and positivity check belongs to the scoring mask; forecasts and fitted transforms use origin-available data. [Coverage findings][coverage] · [BLS annual file layout][layout]
- **Time of forecast.** Let $d_t$ be the first-quarter full QCEW release that finalizes annual values for year $t$, using the pinned dates in the qualification receipt. Require $d_{t-1}\le d_t$ for the lag. A fitting row from feature year $r$ requires $r<t$ and $d_{r+1}\le d_t$. Apply the same date rule at each inner origin. An outcome used for inner selection must also be released by the outer origin. The target year is already underway at the forecast date. State the result as a retrospective backtest on the common 2022 classification and archived extracts. Historical file bytes and codebook availability at every origin would be needed to substantiate a real-time claim. [Coverage findings][coverage] · [BLS publication schedule][schedule]

Freeze the source, bridge, state frame, feature rules, release dates and split identities before comparing models. Bind the qualification receipt at `artifacts/naics-state-stage2/sources.json` to SHA-256 `e9e3cc04cf0bb1391f39e0a39a10cb1eadf0e58678bd4b6b03d78f35ddcdb34e`, and hash the derived key manifests before fitting. The qualified scoreable set has **194,580 known-pair rows**, covering **30,647 distinct pairs**, and **196,929 held-out combination rows**, covering **31,142 distinct pairs**, over the seven origins. [Coverage findings][coverage]

Maintain three key manifests per split. **Fit keys** require eligible features, a disclosed positive target-year employment observation, an available label by the fit date and the split's exclusions. **Prediction keys** require origin-available features and training support under the applicable regime. Build them from the feature-year and lagged observations. The qualification files named `*_forecast_candidates.parquet` already apply a next-year disclosure and positivity filter and belong to label and score qualification. **Score keys** are the intersection of the prediction keys with the independent target eligibility mask. Keep outer target values and the target eligibility mask on the scoring side. Validate frozen predictions against the prediction manifest before joining labels and reconcile the resulting score keys to qualification.

## 3. Reference models and challenger

All fitted arms use the same permitted rows within a split. The shared economic covariates are carried-forward local growth $100(\log E_t-\log E_{t-1})$, log employment, log establishments and log nominal annual wages. Fit equal-row mean squared loss, leave the intercept unpenalized, and scale economic covariates from the training rows. Leave indicators at 0 or 1. An unknown indicator level contributes zero. Geography indicators use the pinned state frame, and industry indicators use the official 2022 hierarchy. Include the following forecasts at every primary split.

| Arm | Forecast |
| --- | --- |
| Zero growth | Predict zero. |
| Carried-forward growth | Predict the pair's latest log growth. |
| Additive ridge | Economic covariates, Census division and NAICS two- through five-digit ancestor indicators in one penalty block. State and six-digit industry effects share a separate ridge penalty. |
| Separate vectors | Add the state and industry vectors as separate linear terms to additive ridge, with one shared penalty for the vector coefficients. |
| State × sector ridge | Add a regularized state × official NAICS sector indicator to the separate-vector forecast. |
| Exact-pair ridge | Add a regularized state × six-digit industry intercept to the state × sector forecast. Its contribution on held-out pairs is zero. |
| Full bilinear ridge | Add the ridge-penalized full outer product of the two input vectors to the state × sector forecast. This is a transfer-capable reference with the same input information as the challenger. |
| Joint embedding | Add a learned eight-coordinate interaction vector to the state × sector forecast. See the fitting rule below. |

### Separate vector inputs

**Industry.** Reuse the frozen Stage 1 MiniLM vectors from official 2022 titles and definitions. The saved `frozen.parquet` has SHA-256 `63cec1faad95be651630abccba75ab75e502a385c5fc9c847903c91621f4336a`. If materializing the vectors again, use the pinned checkpoint and inference recipe and check the result against the saved vectors. Within each split, fit 16-component PCA on one vector per distinct industry in the fitting rows. Center and scale the resulting coordinates on those same training industries. Apply the transform at inference. Use 32 and 64 industry components as prespecified sensitivity settings. At each width rerun the inner procedure on the same keys and record the separate-vector, full bilinear and joint contrasts. Keep the primary width at 16 and the joint rank at eight. [Stage 1 text inputs][national-text] · [Stage 1 width findings][national-width]

**State.** Form a composition vector using only the split's fitting rows. For each state and training feature year, sum feature-year employment by official NAICS sector and divide by the sum of employment across those fitting rows in the state-year. Average shares over that state's available training years with equal year weights. Take the square root of each coordinate and standardize across distinct training states. An empty sector contributes zero mass in this observed fitting sample. Suppressed and absent employment remain unavailable. Published all-industry totals serve coverage reporting. Apply one fitted state vector to that state's scoring rows. State and industry transforms use only the allowed training entities and values. Map constant standardized columns to zero.

### Joint embedding

Let $g_s$ and $a_i$ be those standardized state and industry vectors. Learn matrices $U$ and $V$ with eight columns. The pair vector and its contribution are

$$
z_{s,i}=(U^Tg_s)\odot(V^Ta_i),\qquad
\widehat y_{s,i,t}=\widehat y^{\mathrm{state\times sector}}_{s,i,t}+\mathbf{1}^Tz_{s,i}.
$$

Fit on residuals from the fitted state × sector reference. Minimize the mean squared residual error plus $\lambda(\lVert U\rVert_F^2+\lVert V\rVert_F^2)$. The interaction is $g_s^TUV^Ta_i$ with rank at most eight. The same learned projections produce a vector for a withheld pair from its supported components. The exported unit is a pair within one split and checkpoint. The model predicts growth and supplies no calibrated predictive distribution. Its coordinates depend on the fit and have no cross-fit alignment guarantee.

Fit the full bilinear ridge on the same residuals, with the unscaled products of standardized inputs as columns. Full ridge shrinks the entries of the coefficient matrix. The factor penalty shrinks its singular values as well as limiting rank through the eight-column parameterization. The paired score compares these two complete estimators. For either fit, counts and mean residuals per pair can replace the annual rows if the fit weights each pair by its row count and uses the same mean-loss normalization.

Initialize the joint fit at each penalty from the rank-eight truncated SVD of the full ridge coefficient matrix at the same penalty. Split the singular values evenly between the factors by taking their square roots. Alternate exact ridge updates of $U$ and $V$, starting with $U$. Use float64 and at most 30 full sweeps. Stop when the objective decreases by at most $10^{-6}$ of the previous objective, using a floor of $10^{-12}$ in the denominator. Use the last finite iterate at the budget limit and log the iteration count, objective and stopping reason. Treat a nonfinite fit or objective increase beyond numerical tolerance as a failed trial. Pin the linear algebra environment and the numerical tolerances in the run configuration.

For an eligible feature row with both components supported, compute the joint forecast even if the pair has zero training rows. If either component lacks support or its vector is unavailable, fall back to additive ridge with available hierarchy and effects and log the reason. The fallback can be reported for diagnosis. A fallback in a required arm on a qualified key counts as an incomplete comparison for its fold. For missing local predictors there is no forecast in this pilot.

### Tuning and matching model capacity

Use the same inner keys for every arm. For additive ridge, tune the two penalties over the Cartesian product of `0.0001, 0.001, 0.01, 0.1, 1`. Use that same five-value grid for each added block. Tune in order from additive ridge to separate vectors to state × sector ridge. When fitting separate vectors, retain the selected additive penalties and refit the coefficients with the new block. For state × sector and each subsequent interaction, freeze the fitted parent and fit the new block to its training residuals. Exact-pair, full bilinear and joint each start from the same state × sector fit. Their extra blocks see the same rows and get the same number of penalty trials. Report fitted parameter counts and elapsed fit time to show the cost of the different model classes.

Select penalties by lowest equal-row RMSE among trials that predict every inner scoring key across the required rotations. For tied scores prefer larger penalties, comparing the economic and hierarchy penalty before the state and industry effect penalty. Log failed trials. If a required arm has no complete trial, mark the outer split incomplete using the original inner year. Choose the reference family separately for each known-pair origin and each held-out outer fold among the five fitted references, using their selected inner RMSE and breaking ties in table order. The simple forecasts remain fixed benchmarks. Refit the full sequence with those choices on the outer training set for each arm. Freeze all outer predictions before scoring. Arm, rank, width, penalty, checkpoint and split selection use the fixed design and inner data.

## 4. Evaluation splits

Use outer feature years 2018–2024, with outcomes for 2019–2025. At a given origin the **known-pair** and **held-out combination** fits are independent. Training windows expand as labels become available under the release rule.

| Regime | Outer fit and evaluation | Inner tuning |
| --- | --- | --- |
| Known pair | Fit on all permitted earlier rows. Score a pair only if it has at least one released outcome in the fitting rows. | At the latest earlier feature year with released labels by the outer origin, use earlier released training rows and validate only on pairs supported by that inner fit. Require at least four distinct training feature years and scoreable validation rows. |
| Held-out combination | At each origin, rotate through the five pair folds. Exclude every training year of all pairs in the outer fold. Score that fold's pairs only if both the state and the six-digit industry appear in other permitted training pairs. | At the latest earlier feature year with released labels by the outer origin, rotate the other four pair folds as inner validation holdouts. Exclude the union of the outer and current inner fold from fitting. Each rotation requires at least four distinct training feature years and scoreable validation rows with both components supported. Pool the four validation predictions by row before selecting penalties and references. |

For either regime, try earlier validation years only if the latest one fails the pre-fit support rules. Record a split as unavailable if none qualifies. For the primary frame, assign a pair to `(state_index + industry_index) mod 5` using the zero-based positions in the sorted **full** 51-state and 919-industry frames, including combinations with no observations. Keep those assignments fixed across years and independent of disclosure and employment. [Coverage findings][coverage]

Apply the pair exclusions before constructing any training statistic, including state profiles, scaling, PCA, residuals and interaction fits. Codebook and geography metadata may identify entities in both regimes. In a held-out fold the scoring row may supply its own released $t$ and $t-1$ inputs to the forecast. The scoring row and other years of the pair stay out of representation fitting and aggregate predictors. This measures recombination of supported components given local history in the inputs. Some held-out pairs also meet the known-pair criterion in the other regime. Report the main estimates separately and use the **194,540 common pair-origin keys** as a descriptive check on differences in the underlying populations.

### Broader 2022–2025 coverage assessment

Report the full NAICS 2022 frame separately, with feature year 2024 and target year 2025. The qualified setup has one possible training feature year, 2023, and its own fold assignment from the sorted 1,012-industry frame. It supports 30,581 known pairs and 31,017 held-out combinations before model checks. Report counts, employment coverage and the two fixed simple forecasts on the qualified rows as a descriptive assessment. The primary tuning procedure requires four earlier training years and the recent assignment can change fold membership. Keep this window out of reference and challenger selection and the Stage 2 decision. [Coverage findings][coverage]

## 5. Scores and decision rules

For each regime, pair predictions by state, industry and origin against identical eligible labels and weights. For held-out combinations, first pool the predictions across all five outer folds within each origin and verify each expected key appears once per arm. Include predictions from each split's selected family under the selected-reference procedure, which can choose different families across origins or folds. A missing, duplicate or nonfinite required prediction makes the origin incomplete for the primary paired comparison. Report partial results and the reasons separately. Use the same complete origins and keys for all required contrasts in that regime. Report the count and employment share lost through qualification and any model failure.

- **Primary metric.** Compute mean squared loss with equal weight per pair within origin. Take the square root of the mean of those origin losses with equal weight per origin. Report the joint arm's relative RMSE gain as $100(1-\mathrm{RMSE}_{\rm joint}/\mathrm{RMSE}_{\rm reference})$. A positive value favors the challenger. Report the joint arm against the selected reference and each fitted reference, plus absolute RMSE and paired differences in origin mean squared loss. A zero reference RMSE permits an absolute comparison only.
- **Secondary metrics and support.** Compute employment-weighted RMSE with feature-year employment weights normalized within origin and equal weight per origin. Report errors and row and job coverage by state, sector, feature-year employment band (`<100`, `100–999`, `≥1,000`) and released training pair history (`0`, `1–2`, `3–5`, `6+` outcomes). For held-out pairs also summarize the number of other training pairs supporting each state and industry. Include coverage denominators and show sparse strata as descriptive. These diagnostics identify where the result applies.
- **Time sensitivity.** Report each origin's paired loss difference, the range of the gain when omitting each origin in turn, and the gain after excluding the 2020 and 2021 outcomes together if both are scored. These descriptive checks characterize temporal variation for the pilot. Treat seven annual origins as seven temporal observations. The pair and fold counts measure coverage. Interval-based inference belongs to confirmation with additional origins. Report width sensitivities on their common complete rows and keep them outside the promotion rule.

Set the proposed minimum useful gain at **2% relative primary RMSE reduction** against the inner-selected reference procedure, using Stage 1's practical margin as the design default. In each regime separately, advance the joint model to confirmation only with at least **five complete outer origins**, a gain of at least **2%**, lower primary RMSE than the two simple forecasts and the state × sector parent, positive gains against the selected reference procedure in all specified time sensitivity checks, and employment-weighted RMSE no more than **2% higher** than that procedure. Report an inconclusive result for insufficient complete origins, an undefined threshold comparison, a sign reversal in a time sensitivity, or a time sensitivity that brings an overall positive gain to zero. With adequate support and a stable result that misses a performance guard, retain the selected-reference procedure as the benchmark for that regime. Report the full bilinear comparison as the evidence on accuracy and cost at the two estimator capacities. Favorable evidence for one regime supports follow-up for that regime.

## 6. Deliverables and verification

Start with the local reference forecasts on the frozen split contract. Record reference support, fit failures and base runtime before fitting the joint candidate. Fix the input and solver configuration and model recipe before any outer score is opened. Save feature, label and split manifests separately, fitted transform and model identities per split, joint factors and keyed vectors for supported scoring pairs, frozen predictions, paired scores, coverage, exclusions and failure records. Record preprocessing, fitting and scoring duration, trial counts and device/environment. Extend the Stage 2 findings with both regime decisions, the descriptive recent assessment and the evidence needed where a comparison remains unresolved. [Stage 2 findings][coverage]

Verify source and key parity with the qualification counts. On fixtures, check lag/label release cutoffs, disclosure and score eligibility, known-pair support, and exact outer and inner pair exclusions. Perturb outer outcomes and excluded pairs' training-period values and confirm fitted transforms, model selection and fitted models are invariant for the affected splits. Check that the joint fit scores a withheld pair with supported components, that exact-pair ridge gives a zero adjustment on that row, and that the state-profile and additive fallbacks follow their support rules. Verify the bilinear identity and objective on a small controlled case, validate strict prediction joins and test equal-origin and employment-weighted errors against hand calculations. Repeat scoring from saved predictions and compare the outputs. The implementation plan chooses package layout, the ridge solver implementation and artifact paths.

> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 2 — on plan completion, tick the stage and re-validate later stages against what shipped.

[roadmap]: labor-market-embeddings-roadmap.md#stages
[project]: labor-market-embeddings.md#9-investigate-industryplace-embeddings
[domain-adr]: adr/0001-keep-embedding-spaces-separate-by-domain.md
[coverage]: labor-market-embeddings-stage-2-findings.md
[national]: labor-market-embeddings-stage-1-findings.md
[national-text]: labor-market-embeddings-stage-1-findings.md#text-inputs-and-model-budget
[national-width]: labor-market-embeddings-stage-1-findings.md#embedding-width
[levels]: https://www.bls.gov/cew/classifications/aggregation/agg-level-titles.htm
[layout]: https://www.bls.gov/cew/about-data/downloadable-file-layouts/annual/naics-based-annual-layout.htm
[schedule]: https://www.bls.gov/opub/hom/cew/presentation.htm#publications
