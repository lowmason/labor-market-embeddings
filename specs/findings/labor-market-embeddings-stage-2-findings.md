# Stage 2 state-by-industry employment-growth pilot

**Retain the inner-selected reference for both known pairs and held-out combinations.** Across
seven annual forecast origins the rank-eight joint estimator reduced equal-origin RMSE by
0.00125% for known pairs and 0.00245% for held-out combinations. Both gains fell short of the
prespecified 2% threshold. The state × sector parent also had lower RMSE in both regimes.
All qualified keys received forecasts. The qualification checkpoint below covers 30,647 distinct
known pairs and 31,142 distinct held-out pairs.

## Panel and qualification

The panel uses the 50 states and District of Columbia, private ownership, all establishment sizes
and directly published statewide six-digit industry observations at QCEW aggregation level 58.
Statewide private totals at level 51 supply the employment coverage denominator. The primary frame
uses 919 industries with a verified one-to-one bridge across NAICS 2012, 2017 and 2022 from Stage 1.
The broader 2022–2025 check uses all 1,012 NAICS 2022 national industries. The primary panel is
unbalanced. Eligibility is evaluated at each origin, and full-span disclosure is also reported.
[BLS classification](https://www.bls.gov/cew/classifications/aggregation/agg-level-titles.htm)
· [Stage 1 bridge](labor-market-embeddings-stage-1-findings.md#qualification-and-resolution)

The qualification distinguishes suppressed observations, absent rows and disclosed zeros. It
uses directly published six-digit rows and leaves out five-digit proxies. Forecasts require released,
disclosed positive employment in years t−1 and t, positive establishments and wages in year t, and
training support for the applicable regime. Scoring separately requires disclosed positive employment
in year t+1 to calculate the next-year log employment change. The Stage 1 release schedule governs
the lag and training labels. The target year is already underway at the forecast cutoff. The inputs
are retrospective archive extracts. Historical copies of the exact bytes available at each origin
are unverified. [BLS annual file layout](https://www.bls.gov/cew/about-data/downloadable-file-layouts/annual/naics-based-annual-layout.htm)

## Disclosure and evaluation support

| Population | Possible pairs | At least one disclosed year | Disclosed in every year | Share of statewide private jobs disclosed, annual range |
| --- | ---: | ---: | ---: | ---: |
| Stable industry frame, 2012–2025 | 46,869 | 34,658 | 23,832 | 81.47%–83.44% |
| Full 2022 codebook, 2022–2025 | 51,612 | 35,912 | 30,581 | 92.88%–93.38% |

In 2025, the primary frame contained 28,828 disclosed pairs, representing 110,977,575 jobs or
83.34% of statewide private employment. A further 10,556 pairs were suppressed and 7,485 were
absent. The broader check contained 32,346 disclosed pairs covering 92.88% of statewide private
employment in 2025.

| Feature-year origin | Known pairs | Held-out combinations | Eligible in both regimes |
| --- | ---: | ---: | ---: |
| 2018 | 27,551 | 27,998 | 27,541 |
| 2019 | 27,735 | 28,155 | 27,729 |
| 2020 | 27,827 | 28,170 | 27,821 |
| 2021 | 27,937 | 28,289 | 27,930 |
| 2022 | 28,157 | 28,462 | 28,151 |
| 2023 | 27,941 | 28,245 | 27,938 |
| 2024 | 27,432 | 27,610 | 27,430 |
| **Pair-origin rows** | **194,580** | **196,929** | **194,540** |
| **Distinct pairs** | **30,647** | **31,142** | **30,642** |

Known pairs have at least one earlier released training outcome from that same pair.
The held-out design assigns whole pairs to five folds using the sum of the sorted state and
industry indices modulo five. Each held-out pair is absent from the training rows, and its
state and industry each appear in other training pairs. Disclosed lagged employment for the
scoring pair can be available at the forecast date. The fitted joint representation uses
the same pair exclusions. Larger held-out counts are possible because a pair can satisfy the
two separate support conditions without having its own earlier released outcome. Each outer
origin supports the most recent earlier inner validation year, backed by at least four earlier
training years in each required rotation. There are 5,490–5,716 scored keys per held-out fold
and origin before model checks.

The short window has one descriptive assessment, using feature year 2024, target year 2025 and
available feature-year 2023 training outcomes. It supplies **30,581 known pairs**, **31,017
held-out combinations** and 30,566 keys eligible in both. It lacks the four earlier training
years needed for the primary tuning rule.

## Source verification and upstream roles

The local receipt `artifacts/naics-state-stage2/sources.json` records all 14 official BLS archive
URLs and hashes, the Stage 1 qualification hash, the state reference hash and release dates.
Receipt SHA-256 is `e9e3cc04cf0bb1391f39e0a39a10cb1eadf0e58678bd4b6b03d78f35ddcdb34e`. The
national member in each archive matched the Stage 1 projection byte for byte. An independent CSV
read matched direct rows for five jurisdictions in each year. A second calculation reproduced
annual disclosure and all 391,509 primary and 61,598 short-window regime-specific evaluation
keys. The local run directory also contains per-state coverage, fold counts, and qualification
and verification scripts. [BLS annual archives](https://www.bls.gov/cew/downloadable-data-files.htm)

The upstream `embedding-data` concordances and geography references support mapping and hierarchy
features. Its ACS workplace mix, staffing, and ITA filing shares measure other quantities and
have consumer-specific roles. The deliverable map provides no replacement panel for the annual
state-by-six-digit private payroll outcome.

## Paired forecast errors and decisions

Errors are in log growth points, for the outcome $100(\log E_{t+1}-\log E_t)$. The primary
RMSE gives equal weight to pairs within each origin and equal weight to the seven origin mean
squared losses. The employment-weighted measure weights by feature-year jobs within origin.
Held-out estimates pool the five mutually exclusive folds within each origin. Selection used
released inner outcomes and the fixed penalty grid, before any outer scoring. At primary text
width 16 the known-pair procedure selected exact-pair ridge at three origins and state × sector
at four. Across the 35 held-out splits it selected state × sector 25 times, additive eight
times and full bilinear twice.

| Forecast, width 16 | Known RMSE | Known job-weighted | Held-out RMSE | Held-out job-weighted |
| --- | ---: | ---: | ---: | ---: |
| Zero growth | 16.241282 | 9.725649 | 16.491128 | 9.737697 |
| Persist last growth | 22.610183 | 12.856616 | 22.952569 | 12.873616 |
| Additive | 16.086511 | 9.771363 | 16.309365 | 9.805853 |
| Separate state and industry vectors | 16.085371 | 9.782621 | 16.306945 | 9.814108 |
| State × sector parent | 16.083921723 | 9.782094305 | 16.305573 | 9.813691 |
| Exact-pair ridge | 16.084123 | 9.780954 | 16.305573 | 9.813691 |
| Full bilinear | 16.086549 | 9.789606 | 16.308191 | 9.821769 |
| Inner-selected reference | 16.084122058 | 9.780961 | 16.306262779 | 9.814388 |
| Rank-eight joint | 16.083921770 | 9.782094171 | 16.305863327 | 9.813640 |

**Known pairs.** Joint reduced primary RMSE by 0.00020029 points against the selected reference.
Its job-weighted RMSE was 0.012% higher, within the 2% guard. It beat both simple forecasts and
passed the support and time-sensitivity guards. Its RMSE exceeded its state × sector parent by
0.000000047 points. The practical gain and parent guards failed.

**Held-out combinations.** Joint reduced primary RMSE by 0.00039945 points and job-weighted
RMSE by 0.008% against the selected reference. It beat both simple forecasts and passed the
support and time-sensitivity guards. Its RMSE exceeded the state × sector parent by 0.00029035
points. The same two guards failed. The exact-pair arm equals its parent on these keys because
the training set excludes every year of each held-out pair.

| Feature-year origin | Known joint minus selected-reference MSE | Held-out joint minus selected-reference MSE |
| --- | ---: | ---: |
| 2018 | −0.03465623 | −0.08746017 |
| 2019 | −0.00644069 | +0.00000038 |
| 2020 | +0.00000432 | −0.07144838 |
| 2021 | +0.00000572 | +0.01423960 |
| 2022 | +0.00000047 | +0.00000011 |
| 2023 | +0.00000002 | +0.05347957 |
| 2024 | −0.00401383 | −0.00000006 |

Omitting one origin at a time gave relative gains of +0.000330% to +0.001463% for known pairs
and +0.000115% to +0.004364% for held-out combinations. Omitting the 2020 and 2021 outcomes
together gave +0.001762% and +0.000874%, respectively. All omissions kept the aggregate gain
positive. Seven years supply seven temporal observations. Additional origins and contemporaneous
source vintages would be needed to establish out-of-period or real-time performance.

## Coverage, size and training history

Across the seven origins there were 328,083 possible pair-origin cells and 884,144,779
statewide private feature-year jobs summed across years. Of those cells, 202,550 had usable
features, covering 732,427,425 jobs. Known-pair support admitted 199,507 rows and 731,555,915
jobs. Next-year disclosure and positivity reduced these to 194,580 rows and 729,885,316 jobs.
Held-out support admitted 202,501 rows and 732,348,284 jobs, of which 196,929 rows and
730,552,274 jobs qualified for scoring. Annual scored shares of statewide private employment
were 82.13%–82.86% and 82.24%–82.94%, respectively. Model failures removed zero rows or jobs.

| Regime and feature-year stratum | Scored rows | Scored jobs | Row / job retention from supported (%) | Joint / selected RMSE |
| --- | ---: | ---: | ---: | ---: |
| Known, under 100 jobs | 24,588 | 1,266,564 | 90.60 / 92.85 | 27.0773 / 27.0787 |
| Known, 100–999 | 86,621 | 37,769,293 | 97.69 / 98.31 | 16.2566 / 16.2569 |
| Known, 1,000 or more | 83,371 | 690,849,459 | 99.61 / 99.87 | 10.5782 / 10.5776 |
| Held out, under 100 jobs | 25,933 | 1,312,386 | 89.60 / 92.26 | 27.5439 / 27.5440 |
| Held out, 100–999 | 87,491 | 38,053,283 | 97.53 / 98.20 | 16.2729 / 16.2737 |
| Held out, 1,000 or more | 83,505 | 691,186,605 | 99.59 / 99.86 | 10.6098 / 10.6100 |
| Known, 1–2 prior released outcomes | 5,777 | 1,873,655 | 84.66 / 89.74 | 26.8840 / 26.8848 |
| Known, 3–5 | 34,699 | 105,328,251 | 95.94 / 99.61 | 23.4592 / 23.4593 |
| Known, 6 or more | 154,104 | 622,683,410 | 98.46 / 99.83 | 15.1760 / 15.1761 |
| Held out, zero prior outcomes in fit | 196,929 | 730,552,274 | 97.25 / 99.75 | 16.3059 / 16.3063 |

The six-or-more history group occurs in six origins. Each other populated group occurs in all
seven. Small cells had higher errors and were more likely to lose next-year coverage. Averaged
across supported held-out predictions within origin, other training pairs per state increased
from 499.6 to 533.0 and per industry from 32.8 to 34.3. Held-out evaluation measures
recombination of components observed in training, with local history available at prediction.

Across 51 jurisdictions joint RMSE ranged from 12.60 to 20.93 for known pairs and 12.66 to
20.99 for held-out combinations. Relative gains ranged from −0.0323% in Colorado to +0.0414%
in South Dakota for known pairs, and −0.0214% in Utah to +0.0315% in DC for held-out pairs.
Across 19 represented sectors, joint RMSE ranged from 9.33 to 25.02 and 9.51 to 25.20,
respectively. Known-pair gains ranged from −0.0256% (sector 55) to +0.0319% (52), and
held-out gains from −0.0147% (51) to +0.0290% (55). Sector 55 had only 826 known and 835
held-out rows over seven years. These subgroup estimates are descriptive.

| Strata | Scored rows per group | Supported rows retained | Supported jobs retained |
| --- | ---: | ---: | ---: |
| Known, jurisdiction | 1,477–5,733 | 90.94%–99.48% | 96.59%–99.98% |
| Held out, jurisdiction | 1,517–5,739 | 90.28%–99.46% | 96.54%–99.98% |
| Known, sector | 826–50,309 | 94.10%–99.17% | 97.14%–99.97% |
| Held out, sector | 835–51,366 | 93.34%–99.10% | 96.99%–99.97% |

## Overlap, width and recent full-codebook checks

On the 194,540 identical pair-origin keys across regimes, known-pair joint / reference RMSE
was 16.082905 / 16.083103, and held-out RMSE was 16.077832 / 16.078223. The larger held-out
error on each regime's full population largely disappears on common keys. The common-key
comparison describes composition and training differences, without identifying their causal effects.

| Text width, same complete keys within regime | Known joint / selected RMSE | Held-out joint / selected RMSE |
| --- | ---: | ---: |
| 16, primary | 16.083922 / 16.084122 | 16.305863 / 16.306263 |
| 32 | 16.084840 / 16.085038 | 16.305977 / 16.306145 |
| 64 | 16.083073 / 16.083247 | 16.305798 / 16.305785 |

The sensitivity widths used all 194,580 known and 196,929 held-out keys. Width 64 reversed
the small held-out gain. Only the prespecified width 16 enters either decision.

For the full 1,012-industry codebook, feature year 2024 and outcome year 2025 supplied one
descriptive assessment. The statewide private jobs denominator was 132,569,773. Both simple
forecasts covered every scoreable row. A single available training year precludes primary tuning.

| Recent regime | Rows | Feature-year jobs (% of private jobs) | Zero / persistence RMSE | Job-weighted zero / persistence |
| --- | ---: | ---: | ---: | ---: |
| Known | 30,581 | 122,499,630 (92.40%) | 13.1183 / 18.3316 | 6.6997 / 8.3780 |
| Held out | 31,017 | 122,649,522 (92.52%) | 13.2973 / 18.7022 | 6.7205 / 8.4022 |

## Estimator cost, verification and provenance

The full bilinear and rank-eight joint fits are **complete estimators** with their own penalties,
initialization and fitting procedures. At width 16 the interaction had 320 bilinear coefficients
or 288 factor entries. Across the 42 outer refits, the recorded interaction fit times summed to
3.06 s for bilinear and 6.37 s for joint. Their 735 inner trial records apiece summed to
12.42 s and 22.34 s. These timers cover the recorded arm operations and exclude shared transforms
and upstream fits. The full end-to-end timings below include that shared work. The joint estimator
improved slightly on full bilinear in both regimes. This comparison does not isolate rank as
the source of the difference.

All runs used the locked CPU environment on an Apple M4 Max with 14 cores and 36 GB of memory,
macOS arm64, Python 3.12.12, NumPy 2.5.5, SciPy 1.18.1, scikit-learn 1.9.1 and Polars 2.2.0.
The reference stage used six split workers and the final combined stage used three. Both
used two Polars threads per worker and one numerical-library thread. Scoring used one Polars thread. The fitting recipe fixed float64, rank eight, at most
30 alternating sweeps and penalties 0.0001, 0.001, 0.01, 0.1 and 1.

| Published stage | Receipt elapsed (s) | CLI wall (s) | Maximum child-process RSS (GiB) |
| --- | ---: | ---: | ---: |
| Qualification | 21.09 | 21.92 | unavailable |
| References | 1,361.14 | 1,361.78 | 3.50 |
| Combined forecasts, including reference replay | 5,050.06 | 5,053.45 | 2.49 |
| Score | 8.56 | 11.20 | 1.54 |
| Score repeat | 8.11 | 9.12 | 1.39 |

RSS is the Darwin child-process high-water mark. Concurrent workers can consume more memory
in aggregate. Qualification's sandboxed timing utility could report elapsed time only for the
resource comparison. The complete disk footprints were about 758 MiB for qualification, 250 MiB
for references, 332 MiB for forecasts and 420 KiB per score run.

The reference stage completed first with 132 partitions and 19,845 inner trial records. The
combined stage reproduced its predictions and selections at the prescribed tolerances and added
2,205 joint trial records, for 22,050 total. The primary folds supplied 2,205 full-bilinear
trials. The saved objective sequences reproduced the solver's stopping decisions on all
2,205 inner joint trials. All 735 width-16 trials converged in 3–20 sweeps. At width 32,
725 converged and 10 used the full 30-sweep budget before reaching tolerance. At width 64,
680 converged and 55 used the full budget before reaching tolerance. All 126 outer joint fits
converged in 3–8 sweeps. Every recorded inner and outer objective was finite, and every update
passed the prespecified objective-increase tolerance. Each fitted factor pair had rank-eight dimensions. There were zero failed trials,
outer fit failures, fallback predictions or scoring failures. All ten scoring tables had
identical SHA-256 hashes in two fresh directories. Independently joining the frozen forecasts to
the checkpoint employment observations and reconstructing next-year growth reproduced the
equal-pair and employment-weighted errors for every primary arm and both recent forecasts.
The 28,619-row strata table retains per-origin denominators and both errors; the contrasts table
contains joint-minus-arm MSE for each comparator and origin.

An earlier combined run stopped before scoring when reference replay exceeded the frozen
tolerance. Unordered floating-point reductions in the state composition calculation changed
the last bits of fitted coordinates, affecting the separate ridge fit and downstream arms.
Replaying the affected outer split with only the saved coordinates restored all 224,520
reference predictions exactly. Commit `9394967` retained the formula and fixed accumulation
order. Fresh references and combined forecasts used the original qualification, thresholds
and numerical environment. The earlier reference receipt recorded 1,787.53 s, and its combined
attempt stopped after 71.12 s wall time.

Commit `2f06651` added the objective history, sweep count and stopping reason to each inner
joint trial record. The final replay used the same qualification and reference receipts.
Under host memory pressure, a six-worker attempt stopped after eight completed partitions,
and the combined stage restarted with three workers. The timings above reflect that final run.
Compared with the archived forecast made before inner-objective logging, seven of the ten
score tables were byte-identical, including the summaries and decisions. The largest absolute
floating-point change in the other three tables was 2.27 × 10⁻¹³. Keys, counts, categories,
decision guards and decisions matched exactly.

| Input or local evidence | SHA-256 |
| --- | --- |
| Archive catalog and coverage checkpoint sources | `e9e3cc04cf0bb1391f39e0a39a10cb1eadf0e58678bd4b6b03d78f35ddcdb34e` |
| Stage 1 qualification | `554fe87300cc778594ba9a1c47c2b5eedbc1086d2c24a8f54357833524cc49f7` |
| Stable bridge | `e6d035d3c7b70ce5ce0cdf535ac4df966004f432fde33c8e35dcf83c02749e3b` |
| Stage 1 code text | `0b2ecd87cd9ce6c835e75ebad5fac874cd971cd38408fbb8b3ee49b71b68c9f5` |
| State reference | `6dc0176836ccc964d51185503dcf95ae6030203b2487bfceffe8922cbde536ba` |
| Frozen Stage 1 vectors | `63cec1faad95be651630abccba75ab75e502a385c5fc9c847903c91621f4336a` |
| `qualified/qualification.json` | `751af132ddd57bbea39da8fdb9c64e4774a627083d070a7381a16a850c027849` |
| Superseded `references-before-deterministic-profiles/references.json` | `ba2105d4b0aaa27ee9fc175e77f161dd94398aaccb6f964e35ce8435a69657ff` |
| `references/references.json` | `57725dd498307aacc6f5651856cc7bd829b5d419b4d542c7a64950203521e43f` |
| `forecast-before-inner-objective-logging/forecasts.json` | `f6c4dd0ed6dae2182cddba7a5eeb2569485a8d64d7a3d519651586a082b1573c` |
| `forecast/forecasts.json` | `24e9698a40096eb24b22f26df5ff581a5fc1c4d4c131255adda7d134c46192db` |
| `scored-before-inner-objective-logging/results.json` | `74290293c472a5fe880fa5432b40804d2927a3f808d7fdbdea97a4d9ceedebc0` |
| `scored/results.json` | `c0822a0bbb56993382ef1b5396f62c0a3010cccf21bdeea818a19551f3abbbad` |
| `scored-repeat-before-inner-objective-logging/results.json` | `4064905b4fce74d04c10a6ee49b9a97b9c2c97738af0f6c97c0a89a4bfebd4e5` |
| `scored-repeat/results.json` | `8a101d050c85912b2625f1ad8206b141ea8dbe7c0bd7dd03cbb6a589005c7f4a` |
| `scored/summary.parquet` | `d3d27608a8d7acb8f37ca72f89fd37eaa07358901db88b139849662e6551f94d` |
| `scored/decisions.parquet` | `7de22defe2c812cc5c105c22e99eb5ecbfede1d675e007bc9fda027e978cde6e` |

The local evidence paths are relative to `artifacts/state-naics-growth/`. Each stage receipt
binds its input identities and lists output paths, row counts and file digests. Score receipts
include measured runtimes, so the two receipts have distinct digests. The catalog records the
individual hashes of all 14 archives and their national members. [Pinned source catalog](../../config/state_naics_sources.json)
