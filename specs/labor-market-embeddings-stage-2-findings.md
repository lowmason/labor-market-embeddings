# Stage 2 state-by-industry employment-growth coverage

The 2012–2025 private QCEW panel supports known-pair and held-out combination comparisons at all
seven planned forecast origins. Across those origins, 30,647 distinct state–industry pairs support
known-pair forecasts and 31,142 support held-out tests. These are counts of eligible evaluation
keys. Forecast accuracy and the usefulness of a joint representation remain unmeasured.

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
uses directly published six-digit rows and leaves out five-digit proxies. A forecast candidate
needs disclosed positive employment in years (t-1), (t) and (t+1), with positive
establishment counts and wages in feature year (t). The outcome is the next-year log employment
change. Apply the Stage 1 release schedule to the lag and to the labels available for training.
The inputs are retrospective archive extracts. Historical copies of the exact bytes available at
each origin are unverified. [BLS annual file layout](https://www.bls.gov/cew/about-data/downloadable-file-layouts/annual/naics-based-annual-layout.htm)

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
scoring pair can be available at the forecast date. A future joint representation fit must honor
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
