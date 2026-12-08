# Stage 1 design for national NAICS employment growth

**Status · December 5, 2026.** Complete. [Recorded findings](../findings/labor-market-embeddings-stage-1-findings.md). The owner selected the longer stable-industry
panel as the primary test and the 2022–2025 NAICS 2022 window as a coverage check. The primary
challenger is a fresh NAICS code-text adaptation, with frozen MiniLM as the text control.

## 1. Question and scope

Do compact vectors adapted to NAICS code text improve forecasts of next-reference-year national
private-sector employment growth? The predecessor retained the hierarchy reference after testing
18 embedding replacements. This study adds vectors alongside lagged growth, economic covariates,
and the NAICS hierarchy. It measures the challenger’s gain over the model with those inputs and
its incremental gain over the same model with frozen MiniLM vectors. [Earlier decision][prior] ·
[Project specification][project]

Implement the study from scratch in `labor-market-embeddings`. Limit PyTorch to Hugging Face
integration. The study uses official code text for representation inputs and public QCEW annual
records for the economic panel. The results concern the eligible national industries and the
evaluation periods. Industry–place pairs, adaptation on employment outcomes, model releases and
scheduled reruns belong to later work. A graph challenger can enter a separate comparison once
its edges represent a named economic relationship backed by a qualified source, NAICS mapping,
coverage, release timing and permitted fitting role. [Roadmap][roadmap] · [Evidence roles][roles]

## 2. Approaches considered

| Approach | What it buys | Cost |
| --- | --- | --- |
| Longer panel of stable six-digit industries | More forecast years and a way to check dependence on any single year. | Requires two vintage bridges and covers a narrower industry population. |
| Broader panel within NAICS 2022 | More detailed industries under the current classification and a simpler panel construction rule. | Four annual observations give at most three growth transitions and two forecast rows per industry after adding a lagged-growth feature. |

The owner chose the longer panel for the primary comparison and the broader recent panel for the
coverage check. The owner also chose to test NAICS code-text adaptation against frozen MiniLM.
Both text arms use the same inference input and downstream model. This comparison isolates the
effect of the code-text adaptation procedure at its planned training budget.

## 3. QCEW panel

### Population, inputs and target

Use BLS Quarterly Census of Employment and Wages annual national records. Filter to `US000`,
private ownership (`own_code = 5`), all establishment sizes, and national six-digit industry by
ownership (`agglvl_code = 18`). Use the published `annual_avg_emplvl`, `annual_avg_estabs` and
`total_annual_wages`. Preserve native industry codes as strings. Each panel row is one canonical
NAICS 2022 industry and feature year $t$. Let $E_{i,t}$ denote annual-average covered jobs for
industry $i$. The target is

$$
y_{i,t} = 100[\log E_{i,t+1} - \log E_{i,t}].
$$

Require positive, disclosed employment at $t-1$, $t$ and $t+1$, and positive disclosed
establishment counts and wages at $t$. Keep missing, suppressed, out-of-scope and observed-zero
values distinct. Report rows that enter or leave eligibility and score the same eligible rows for
every arm. Determine feature eligibility from data through $t$. Apply target observability only
at scoring. An industry can contribute in one year even when it lacks a usable row in another.
[BLS annual downloads][downloads] · [BLS annual layout][layout] ·
[Predecessor coverage and grain][coverage]

### Primary panel, 2012–2025

Qualify the 2012–2025 annual files. BLS uses NAICS 2012 for the requested 2012–2016 years, NAICS 2017
for 2017–2021, and NAICS 2022 for 2022–2025. Use the Census structures and adjacent concordances
documented by `embedding-data`, and consult BLS revision materials when they distinguish full
transfers from partial redistributions. Build the stable cohort from metadata before comparing
employment outcomes. Require the full six-digit scope to map one-to-one in both directions across
both revision steps. Accept verified direct recodes. Exclude splits, mergers, partial transfers,
unresolved links and equal codes whose meanings changed. Verify uniqueness at each revision and
after composition. Document the excluded codes and the available share of private employment by
year and sector. [BLS industry vintages][vintages] · [BLS 2022 revision][revision] ·
[Reference inputs][references]

Exclude aggregate, unclassified and BLS-only industry codes from the canonical universe. For a
specialty trade industry where QCEW uses BLS-specific residential and nonresidential detail, use
the published five-digit parent only when the applicable Census hierarchy establishes that the
intended canonical six-digit industry is its sole child and the QCEW scope agrees. Require a
positive, disclosed national private parent row, record the mapping for each applicable year,
and prohibit double counting with a direct row or the BLS split rows. Otherwise mark that cell
unavailable. [BLS QCEW industry exceptions][differences] · [Historical reconciliation][coverage]

### Recent coverage check, 2022–2025

Apply the same source filters and disclosure rules to eligible NAICS 2022 industries, including
industries outside the stable cohort. Report counts and employment coverage for all four years
and the overlap with the primary panel. Use the 2023-feature row, with 2024 growth observed, to
fit and the 2024-feature row to forecast 2025. Score industries with both rows, reporting the full
recent sample and its stable-cohort subset using the same predictions. Use the reference family
and each arm’s penalties already selected by the primary study’s 2024 inner validation. Use the
same two encoder checkpoints as the primary known-industry comparison. Refit PCA, scaling and
coefficients using only the recent training rows. If those choices or rows are unavailable,
report coverage alone. Keep this check descriptive and separate from primary tuning and the
decision rule.

### Release timing and panel qualification

For a feature year $t$, the forecast origin is the release of the final annual QCEW inputs for
that year. Include a training target only if its employment inputs had been released by that
origin under the corresponding annual-release schedule. The horizon is the next reference year,
which may already be underway at publication. Record the source URL, reference year, release
date or revision status where known, fetch date and file hash. Record the codebook and concordance
inputs with the same precision. Use released, unadjusted annual values. Label the primary result
as a retrospective backtest on a common NAICS 2022 frame. An as-of claim requires the model,
codebook, mappings and releases to have been available by the origin. [BLS publication rules][timing]

Before any forecast scores are read, freeze the input inventory, bridge, forecast schedule and
group assignment. Freeze the adaptation corpus and training recipe on the same schedule. Check
unique source and panel keys, source vintage and ownership, positivity, disclosure, exact year
offsets, joins and eligible counts. Reconcile disclosed cells to published national private
aggregates with rounding allowances and explicit residuals for suppressed, excluded or
unclassified detail. Write exclusions and qualified years before fitting. Report insufficient
evidence when the qualified years cannot sustain the splits below.

## 4. Reference and augmented models

Use the same economic feature block for the ridge models, consisting of
$100[\log E_{i,t}-\log E_{i,t-1}]$, $\log E_{i,t}$, log establishment count and log nominal
total wages. Include an intercept and binary indicators for official two- through five-digit
NAICS 2022 ancestors. Call this **hierarchy ridge**. Compare it in inner validation with
**hierarchy plus industry ridge**, which adds a separately penalized six-digit indicator block.
Use the lower inner-validation RMSE to pick the reference at each outer split, breaking a tie in
favor of hierarchy ridge. Report both fitted references and the zero-growth and carried-forward
lagged-growth benchmarks. For held-out industries, unavailable dummy effects contribute zero
and any estimated ancestor effects contribute normally.

### Text control and primary challenger

| Arm | Features | Role |
| --- | --- | --- |
| Selected reference | Economic covariates and hierarchy, with six-digit effects if selected | Baseline for the primary economic claim |
| Frozen MiniLM control | Selected reference plus general-purpose MiniLM vectors of official NAICS code text | Measures the value of adding generic text features |
| NAICS-adapted challenger | Selected reference plus vectors from the same MiniLM checkpoint after fresh adaptation on official NAICS code–text pairs | Tests the primary claim and measures the incremental value of adaptation against frozen MiniLM |

Initialize both text encoders from `sentence-transformers/all-MiniLM-L6-v2` at
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. In the challenger, adapt a shared text encoder through
Hugging Face integration on pairs of an official activity phrase and the official title and
definition of its exact six-digit 2022 code. Build the phrase pool from the Census NAICS 2022
coding index and affirmative illustrative examples with explicit code assignments. Normalize
whitespace and deduplicate case-insensitively. Use the full official codebook once to identify
and drop phrases shared across detailed codes, then freeze that ambiguity filter before group
splitting. Drop copies of the target title, definition or combined text, along with exclusions,
ambiguous assignments and non-leaf labels. Use different exact codes as contrastive negatives,
masking other positives for the same code. Balance exposure across represented codes. Record
source editions, hashes, pair counts, excluded pairs and codes with few or zero examples. Use only
the official codebook corpus for this pilot. QCEW records enter the ridge panel. Benchmark text
and predecessor training artifacts are excluded from the adaptation corpus. [Census codebook][manual] ·
[Census reference downloads][census-references] · [Pinned encoder][encoder]

Use one prespecified recipe and seed for every fresh adaptation fit. The implementation plan
records the optimizer, update budget, batch construction and device before any forecast scores
are read. Keep the final scheduled checkpoint and record training examples, updates and elapsed
time. Use one checkpoint trained on all eligible official code text for the known-industry and
recent coverage comparisons. For transfer, initialize each fit from the original MiniLM
checkpoint. Exclude the outer holdout from each outer adaptation fit and exclude both the outer
holdout and the current inner holdout from each inner adaptation fit. Apply these exclusions to
positive pairs and negatives, including official descendants outside the QCEW stable cohort.
Reuse a fit across forecast years only when the permitted training groups, corpus hash and
recipe hash match. A failed adaptation fit makes its fold unavailable for the paired comparison.
Record the failure and any reference or control scores for that fold separately.

At inference, use each code’s official title and definition for both text arms, including when
encoding a held-out code. Normalize each field’s whitespace and join title then definition with a
newline. Use the title alone for an empty definition. Use the same 256-token limit, attention-mask
mean pooling and L2 normalization in both arms. Freeze the encoder for downstream fitting and
check finite, unique-keyed vectors and truncation. Fit 16-component PCA separately for each text
arm, on one vector per industry with a ridge training row. Apply the learned transform to
validation and evaluation vectors. A fold needs 16 components with nonzero variance in both arms
to enter the paired comparison. Append each arm’s components as a separately penalized block to
the same reference family selected for that split.

### Fit and tune the ridge models

Fit ridge using mean squared error plus a separate squared-coefficient penalty for each active
block. Use one penalty for the economic and ancestor terms together, one for six-digit effects
where present, and one for the embedding where present. Fit numerical scaling on the fold’s
training rows, including the transformed component scores. Keep indicators at 0 or 1, set
constant scaled columns to zero, and leave the intercept unpenalized. For each active penalty,
use `0.0001, 0.001, 0.01, 0.1, 1`. Tune using the same inner split and grid for common blocks in
all arms. Use identical rows and penalty search budgets for the two text arms. Resolve grid ties
in favor of the larger penalties, comparing base, industry and embedding penalties in that order.
Fit preprocessing and coefficients again on the outer training set with the selected parameters.
Forecast with all arms before opening the outer labels for scoring. Use the same fitting rule
and prespecified adaptation procedure at every origin.

## 5. Evaluation and decision

### Time and industry splits

For the known-industry comparison, use expanding windows and score each qualified feature
year from 2018 through 2024. Train on earlier feature years with available outcomes. Retain
scoring rows for industries with a training outcome. For inner validation, take the most recent
prior feature year with at least four earlier eligible training feature years and scoreable rows.
Fit inner preprocessing and coefficients on its earlier years, and score inner rows only for
industries with an outcome in that inner training window. Use an earlier inner validation year
if the latest fails these checks. Mark an outer origin unscorable when none qualifies. Later
origins may use earlier outcomes once released. Freeze the procedure across origins and collect
outer errors after all outer predictions are fixed.

For the transfer comparison, sort the eligible four-digit ancestor groups within each sector by
code and assign them in round-robin order to five folds. Define the groups from the stable cohort
and official hierarchy alone. At each outer origin, withhold all training-year rows for one group
fold and score that fold at the origin. For inner validation, take the latest prior feature year
for which all four remaining group folds can serve as inner holdouts with scoreable rows and at
least four earlier training feature years per rotation. Fit each rotation on its earlier years
from the other three folds and pool all four sets of predictions to select the model and
penalties. Try an earlier inner validation year if the latest fails these checks. Mark an
outer fold unscorable when none qualifies. The held-out groups’ own disclosed
lagged inputs may enter their forecasts. This measures transfer across groups excluded from model
fitting, fresh NAICS-specific adaptation and fitted preprocessing, for industries whose lagged
QCEW data are available. Both text arms share upstream MiniLM pretraining. The fixed codebook
ambiguity check and the title and definition at inference use publicly available held-out code
metadata. Report transfer separately from the known-industry result.

### Pre-fit check of support and resolution

Count qualified primary origins before fitting the challenger. Fewer than five origins
permit a descriptive comparison only. Using feature years 2013–2017, compute paired differences in
annual mean squared error between zero growth and carried-forward growth on common eligible
rows. Compare the sample standard deviation of those annual differences with the MSE change
equivalent to a 2% reduction in carried-forward RMSE, which is `0.0396 × mean carried-forward MSE`.
Record limited resolution if the observed variation exceeds that change, and record unresolved
resolution if fewer than two calibration years qualify. This check describes variation in a
reference-only comparison. It supplies no estimate of the embedding arm’s sampling variance and
leaves the candidate, evaluation years and decision threshold fixed.

### Scores, uncertainty and practical threshold

Within each origin, compute mean squared error over common eligible industries, then average the
origin means equally and take the square root. This is the primary equal-industry RMSE. Compute
the secondary RMSE the same way with origin-year employment weights normalized within each
origin. In the transfer test, pool held-out predictions once per industry and origin before
computing the same scores. Require a complete set of five group-fold predictions for a pooled
origin, and report partial folds separately. Report paired loss differences and relative RMSE
improvement for the adapted challenger against the selected reference and against frozen MiniLM.
Also report frozen MiniLM against the selected reference. Use identical industry-year keys,
labels and weights for those contrasts. Include origin-level losses, eligibility and coverage,
and equal-industry losses by sector and by origin employment size. Base size strata on the
origin’s measured employment alone.

Use the origin as the unit for time variation. Report the full sequence of paired origin losses
and the range of the aggregate improvement when each origin is omitted in turn. Also omit the
2020 and 2021 outcome years together when both are scored. These are sensitivity ranges. The
study treats a small number of annual origins as limited evidence even with many industry rows.

Set a **2% relative reduction in primary RMSE** against the selected reference as the proposed
minimum useful gain for the adapted challenger. The primary contrast qualifies for follow-up
when it meets all of the following conditions:

- At least five primary origins are scored, and the adapted challenger clears the 2% threshold
  against the selected reference and has lower primary RMSE than both simple benchmarks.
- The gain stays positive under each leave-one-origin-out comparison and the joint 2020–2021
  exclusion when applicable.
- Employment-weighted RMSE rises by no more than 2% relative to the selected reference.

If support is insufficient or sensitivity checks reverse the direction, report the primary
contrast as inconclusive. If the threshold or secondary guard fails with adequate support and
a stable direction, retain the selected reference as the benchmark for the tested use. Attribute
a gain to NAICS adaptation only if the challenger also improves on frozen MiniLM and that
increment stays positive in the specified origin sensitivity checks. Report a gain from frozen
MiniLM separately when it occurs. A transfer gain supports a separate transfer finding.
A favorable pilot result warrants confirmation on additional periods.

## 6. Deliverables and verification

Produce the qualified panel, paired forecasts and eligibility records, and
`specs/labor-market-embeddings-stage-1-findings.md`. Record release timing, reference and candidate
inputs, checkpoint and corpus identities, planned and actual adaptation exposure and device time,
the selected penalties by split, row counts and coverage, all evaluation results and elapsed data
preparation and fit time. This pilot evaluates point forecasts from a prespecified adaptation
recipe and seed. Carry the findings and the limits of the national panel to Stage 2. Where a
comparison cannot run, record the specific missing input or minimum support and preserve the
verified coverage result.

Verify on fixtures that vintage bridges, suppression and zero handling, the specialty trade
exception, and row eligibility follow §3. Verify code-text deduplication, the fixed full-codebook
ambiguity filter and the outer and inner holdout exclusions in adaptation manifests. Verify that
changing outer labels leaves fitted coefficients and preprocessing unchanged. For transfer, also
check that changing excluded-group rows in training years leaves both unchanged. Verify paired
row identity, origin weighting and scoring on hand-computed predictions. Reconcile a real
national input to the official aggregates before reporting model results. The implementation plan
can choose the package layout, training configuration within the specified budget policy, solver
and local artifact paths.

## Rollout note

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 1 — on plan completion, tick the
stage and re-validate later stages against what shipped.

[roadmap]: ../labor-market-embeddings-roadmap.md#stages
[project]: ../labor-market-embeddings.md#3-supply-industry-features-for-economic-prediction
[roles]: ../labor-market-embeddings.md#data-supplied-by-embedding-data
[prior]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md
[coverage]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/employment-statistics-coverage.md
[references]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/v11-ita-naics-mapping.md
[downloads]: https://www.bls.gov/cew/downloadable-data-files.htm
[layout]: https://www.bls.gov/cew/about-data/downloadable-file-layouts/annual/naics-based-annual-layout.htm
[vintages]: https://www.bls.gov/cew/classifications/industry/industry-titles.htm
[revision]: https://www.bls.gov/cew/classifications/industry/naics-2022.htm
[differences]: https://www.bls.gov/cew/additional-resources/bls-and-qcew-naics-differences.htm
[timing]: https://www.bls.gov/opub/hom/cew/presentation.htm#publications
[manual]: https://www.census.gov/naics/reference_files_tools/2022_NAICS_Manual.pdf
[census-references]: https://www.census.gov/naics/?input=alterations&year=2022
[encoder]: https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41
