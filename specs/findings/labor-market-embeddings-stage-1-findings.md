# National private-sector employment growth pilot

**The primary comparison is inconclusive.** Across seven annual origins and 888 stable industries, the NAICS-adapted model reduced equal-industry RMSE by 0.0390% against the selected hierarchy-plus-industry reference. The required gain was 2%. Omitting a single origin could reverse the direction, and the zero-growth forecast had lower RMSE than either model. The adapted model’s 0.0312% improvement over frozen MiniLM also reversed in a sensitivity check. These results provide no basis for promoting the adapted model in Stage 2.

## Population and timing

The primary population comprises U.S. six-digit industries with a verified one-to-one scope across the 2012, 2017 and 2022 NAICS classifications. The QCEW panel spans 2012–2025. The broader coverage check uses the 2022 classification over 2022–2025. The forecast target is 100 times the next-reference-year change in log annual average private employment. A job held at two establishments counts at each establishment. The forecast origin is the following year's first-quarter full release, when BLS finalizes the feature year's annual averages. Much of the target reference year has already elapsed at that point. [BLS release calendar](https://www.bls.gov/cew/release-calendar.htm)

The comparisons are retrospective on a common NAICS 2022 frame. The 14 annual data files came from the December 2026 archive. Each source record identifies the original ZIP, national member, projected CSV digest, final annual release date and download time. The records establish the release schedule. Historical copies of the exact bytes available at each origin were unavailable.

Post-run review added an explicit release-date check for lagged employment. Requalification produced all 13 original pilot tables byte for byte, so the original forecasts and scores remain the reported run.

## Source verification

All 14 national QCEW projections and seven official Census workbooks passed the input hash checks. The Census server returned HTTP 403 to the standard fetcher during the first acquisition. The recovery used five workbooks authenticated against the local classification-codes source manifest, a direct Census download of the descriptions and a hash-verified copy of the official index. The receipt records the recovery path for each workbook. SHA-256 of the input receipt is `eca04cbda2519f78a7c1b8c47be6bb32d439c92b57d32b5f6c22a22c6953dae3`. The catalog digest is `e3ac1479fec3c61bcc8693f093ff817bcf900b03593a0e4912b8fd2e1bbf38c5`.

The 2017–2022 Census concordance assigns all of 515112 Radio Stations to 516110 Radio Broadcasting Stations. Each code appears once, with the complete industry title, and the workbook indicates neither a split nor a merger. Six additional vintage links have matching official structure titles and unchanged codes, with punctuation differences or common misspellings in their concordance titles. The catalog records the individual rows and decisions. [Census 2017–2022 concordance](https://www.census.gov/naics/concordances/2017_to_2022_NAICS.xlsx) · [Census 2012–2017 concordance](https://www.census.gov/naics/concordances/2012_to_2017_NAICS.xlsx)

An independent CSV calculation for 2025 selected U.S. private, all-size annual records and summed all 1,000 published detail rows. They cover 133,160,265 annual average jobs against a published aggregate of 133,160,274. The nine-job difference falls within the rounding allowance for independently rounded industry estimates. Detail wages sum exactly to the published $10,532,191,402,092. In 2012, 1,052 of 1,054 detailed rows were disclosed. The aggregate exceeded the disclosed sum by 19,416 jobs and $1,174,964,618 in wages. The two suppressed cells carry zero placeholders.

## Qualification and resolution

The official structures contain 1,065 six-digit industries in 2012, 1,057 in 2017 and 1,012 in 2022. An independent traversal of the two concordances reproduced the 919 canonical industries in the frozen bridge. The exclusions amount to 146, 138 and 93 native codes, respectively. Of the 919 stable industries, 888 supply usable private observations throughout the study. They account for 86.8% of national private employment in 2012 and 89.4% in 2025. The broader 2022-codebook panel has 980 usable industries and covers 99.8% of the 2025 total. The coverage denominator includes all national private covered jobs.

| Year | Stable eligible industries | Stable jobs | Private employment share | Recent eligible industries | Recent jobs | Private employment share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2022 | 888 | 114,229,115 | 88.74% | 980 | 128,423,027 | 99.77% |
| 2023 | 888 | 116,778,923 | 88.95% | 980 | 131,014,124 | 99.79% |
| 2024 | 888 | 118,218,062 | 89.17% | 980 | 132,353,656 | 99.84% |
| 2025 | 888 | 119,010,244 | 89.37% | 980 | 132,959,099 | 99.85% |

All 888 primary industries first entered feature eligibility in 2013 and all 980 recent industries first entered in 2023, once a prior-year observation was available. Neither panel recorded later entries or exits. The primary panel contains 11,544 feature rows and 10,656 available targets. Seven outer feature years, 2018–2024, contribute 888 paired forecast opportunities each. The first origin has 4,440 training rows and the final origin has 9,768. The 281 four-digit groups are assigned to five folds of 64, 61, 59, 51 and 46 groups. The recent panel contains 2,940 feature rows and 1,960 observed targets. An independent comparison with the published CSVs reproduced national private employment, wages and the sums of disclosed six-digit employment and wages in every year.

The pre-fit resolution check flagged **limited resolution**. Across the five calibration feature years, 2013–2017, the sample standard deviation of paired origin mean-squared-loss differences between the simple forecasts was 490.16. The proposed 2% relative RMSE change corresponds to 11.02 squared growth points on the carried-forward baseline. The 2013 calibration origin contributed a paired loss difference of −1,110.38. The seven evaluation origins supply repeated comparisons over time, but the calibration check indicates substantial uncertainty about gains near the practical threshold.

Qualification exposed two fixture-to-production differences. The official annual CSV names the establishment measure `annual_avg_estabs_count`. National detail employment figures are independently rounded, including when a Census industry has no corresponding private QCEW cell. Commit `32246fc` corrected the parser and reconciliation. All 14 years retain a partial-coverage flag, with zero unexplained wages or employment under the qualified checks.

## Text inputs and model budget

Both text arms start with `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. They use the same 1,012 official 2022 industry documents, 256-token window, attention-mask mean pooling and L2 normalization. The initial inference canary exposed a removed private Transformers configuration field. The corrected loader in commit `f79cb2b` verifies the resolved pinned local snapshot. Full frozen inference passed before adaptation. [Base checkpoint](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

The example and index audit considered 22,691 source phrases. It retained 20,788, removed 1,442 duplicates, excluded 303 ambiguous phrases and excluded 158 copies of the target text. The full-codebook corpus SHA-256 is `d9a43f06d8794fbcfc5aac30db21a318e7567ba9bf1d12f5a87cbb257ce1683a`. The all-codebook run trained for one epoch, with four exposures per eligible code. Its 4,004 examples span 1,001 industries and 126 optimizer updates. It used 77.17 CPU device seconds and produced checkpoint `c41431e42cf3ef3af370bd8ecaea5b0b3b6fa18bb5f378c88196054f4e2a7cad`. Both its frozen and adapted inference passes reported zero truncated documents.

All 16 adaptation fits finished. The all-codebook fit serves known industries. Five fits excluded an entire outer group fold and ten excluded the union of an outer and an inner fold. An independent check verified the 16 expected exclusion sets, all manifest, checkpoint and vector hashes, and zero held-out group entries in the training manifests. All fits shared the same frozen vector hash. The runs used 45,042 of 45,044 planned exposures across 1,416 optimizer updates. The minimum batch size of two left one singleton unused in each of two inner fits. Industry 449110 had three exposures in one fit and 311821 had three in another. All other represented industries received four per fit. The fits used 1,342.41 CPU device seconds in aggregate (22.37 minutes), with individual durations of 44.42–117.91 seconds. The recipe digest is `bb376ac9beed3cbab9302fb387f6693e35a969521add5c0a7a98ed46b412a31c`.

## Forecast performance

The two text arms add fold-local 16-component PCA scores to the selected economic and hierarchy reference. Both had the same five-point penalty grid from 0.0001 to 1. The seven known-industry origins all selected hierarchy ridge with a separate six-digit industry effect. For transfer, 29 of the 35 outer splits selected hierarchy ridge alone and six selected the industry effect. The forecast tables contain only model identities, industry-year keys and predictions. They include 87,024 primary predictions and 6,860 recent predictions. All 42 primary split forecasts and the recent forecast had scoreable labels, with zero failed folds or missing paired prediction sets.

| Known-industry forecast | Equal-industry RMSE | Employment-weighted RMSE |
| --- | ---: | ---: |
| Zero growth | 8.22891 | 7.39175 |
| Carried-forward growth | 11.04036 | 9.71267 |
| Hierarchy ridge | 8.35637 | 7.55024 |
| Hierarchy plus industry ridge (selected) | 8.32076 | 7.53427 |
| Reference plus frozen MiniLM | 8.32010 | 7.54347 |
| Reference plus NAICS-adapted MiniLM | 8.31751 | 7.54744 |

Each origin contributes equally to the primary RMSE. The employment-weighted result normalizes weights within each origin. The adapted model’s weighted RMSE rose 0.1748% against the reference, within the maximum 2% increase. It beat carried-forward growth and trailed zero growth. Seven scored origins cleared the five-origin support minimum.

| Comparison | Known-industry gain | Leave-one-origin-out range | Gain omitting 2020 and 2021 outcomes | Pooled transfer gain |
| --- | ---: | ---: | ---: | ---: |
| Adapted vs selected | +0.0390% | -0.0112% to +0.0835% | +0.1093% | +0.0668% |
| Adapted vs frozen | +0.0312% | -0.0015% to +0.0428% | +0.0410% | +0.1164% |
| Frozen vs selected | +0.0079% | -0.0459% to +0.0733% | +0.0683% | -0.0496% |

The table below shows mean squared loss by feature year. A negative difference favors the first model. Each primary origin covers 888 identical industry keys, or 6,216 paired rows across the full period.

| Feature year | Target year | Selected MSE | Frozen MSE | Adapted MSE | Adapted − selected | Adapted − frozen | Frozen − selected |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2018 | 2019 | 25.2794 | 25.2886 | 25.3494 | 0.0700 | 0.0608 | 0.0092 |
| 2019 | 2020 | 227.9654 | 228.1570 | 228.0157 | 0.0504 | -0.1413 | 0.1916 |
| 2020 | 2021 | 57.2274 | 57.2320 | 57.2347 | 0.0073 | 0.0027 | 0.0046 |
| 2021 | 2022 | 72.4788 | 73.0064 | 72.6920 | 0.2131 | -0.3144 | 0.5276 |
| 2022 | 2023 | 34.8352 | 34.6919 | 34.7746 | -0.0605 | 0.0828 | -0.1433 |
| 2023 | 2024 | 41.9656 | 41.7981 | 41.7881 | -0.1775 | -0.0100 | -0.1675 |
| 2024 | 2025 | 24.8934 | 24.3950 | 24.4125 | -0.4809 | 0.0175 | -0.4984 |

A second calculation joined frozen predictions to the qualified labels by code and feature year. It reproduced all seven arms’ aggregate RMSE and all three relative improvements to numerical precision. In the 2018 origin it returned 5.03481 RMSE for the adapted model and 5.02786 for the selected reference.

### Transfer, recent coverage and strata

All five held-out group folds contributed once per industry to each of seven pooled transfer origins. Relative to the selected model, the adapted model’s 0.0668% transfer gain ranged from −0.0335% to +0.2155% when omitting one origin. Against frozen MiniLM, the adapted model gained 0.1164% with a leave-one-out range of +0.0110% to +0.2155% and a gain of +0.0191% after removing both pandemic outcomes. This modest transfer increment concerns previously withheld four-digit groups. The reference comparison remained sensitive to the chosen origins.

The recent descriptive forecast uses feature year 2024 and outcome year 2025. Its training observations come from feature year 2023. The fit uses the last primary known-industry model choices and refits preprocessing and coefficients on the recent training rows. The change in coverage adds 92 industries to the evaluation.

| Recent population | Paired industries | Selected RMSE | Frozen RMSE | Adapted RMSE | Adapted vs selected | Adapted vs frozen | Frozen vs selected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Broader 2022 panel | 980 | 5.77778 | 5.72013 | 5.70748 | +1.2167% | +0.2212% | +0.9977% |
| Stable subset of recent fit | 888 | 5.89296 | 5.83053 | 5.81344 | +1.3494% | +0.2931% | +1.0594% |

Across known-industry origins, adapted versus selected RMSE improved 0.111% in the smallest employment tercile and 0.091% in the middle tercile, and worsened 0.102% in the largest. Sector comparisons ranged from a 1.601% deterioration in construction (23) to a 1.172% improvement in health care and social assistance (62). Size strata are ranked within each origin. These descriptive comparisons do not alter the primary decision.

## Known-industry follow-ups

Both follow-ups reused the original seven origins and 6,216 scored industry-year keys, the archived
frozen MiniLM vectors, and the original one-hot ridge and zero-growth forecasts. The one-hot
reference includes the economic and hierarchy terms plus a regularized six-digit industry effect.
Each text arm adds features to that reference. These are retrospective sensitivity checks on the
original evaluation years.

### All-pairs adaptation

One epoch over all 20,788 eligible code-text pairs took 650 updates and 747.44 seconds on CPU.
Compared with the four-pair recipe, the run varied phrase coverage, exposure by industry and
the number of updates together. At 16 components, RMSE was 8.31617 against 8.31751 for the
four-pair fit, an improvement of 0.0161%. The leave-one-origin-out improvement ranged from
−0.0088% to +0.0282%. The sign reversed on omitting the 2019 feature-year origin. The run used
one seed and evaluated known industries only.

### Embedding width

The width sweep reused the saved vectors from all three encoders. It fit PCA on distinct training
industries within each split and retuned the text-arm ridge penalties on the original inner keys at
each width. The 384-dimensional arm used the raw coordinates with training-row standardization.
Its penalty search used a direct Cholesky solve of the same ridge objective. At the selected
penalties, validation predictions agreed with the original solver within 6.67 × 10⁻⁷ across all
21 inner fits. The outer fits used the original solver.

| Features | Frozen MiniLM RMSE | Four-pair RMSE | All-pairs RMSE |
| --- | ---: | ---: | ---: |
| 16 PCA components | 8.32010 | 8.31751 | 8.31617 |
| 32 PCA components | 8.32424 | 8.23345 | 8.31683 |
| 64 PCA components | 8.33702 | 8.24070 | 8.23944 |
| 128 PCA components | 8.34433 | 8.28222 | 8.28184 |
| 384 coordinates without PCA | 8.36848 | 8.29429 | 8.30629 |

Four-pair adaptation at 32 components had the lowest embedding-arm RMSE, 1.0493% below one-hot
ridge (8.32076). Its improvement ranged from +0.086% to +1.957% when omitting one origin. The best
all-pairs arm used 64 components, with a 0.9773% overall gain and a +0.009% to +1.813% omission
range. The best frozen arm used 16 components. Every embedding arm trailed zero growth (8.22891)
overall, and every gain over one-hot ridge fell below the original 2% threshold. The sweep
identifies widths worth testing on fresh data. The Stage 1 decision remains inconclusive.

| Evidence | Path within ignored local `artifacts/` | SHA-256 |
| --- | --- | --- |
| All-pairs training receipt | `naics-growth-all-pairs/training.json` | `fd87246cd41385935b3f90d3f22118b209aadc0a043471f9e2eb1cbf4e76d385` |
| All-pairs origin omissions | `naics-growth-all-pairs/leave_one_origin_out.csv` | `b18910584861a7f38c2817734f24499aeb826c98641fc97eaee228c42ed42012` |
| Width sweep RMSE | `naics-growth-width-sweep/rmse.csv` | `13ca2e63b971aa4fef4d3c391eeee21af725c0262a069e423e4fb732e294579b` |
| Width sweep origin omissions | `naics-growth-width-sweep/leave_one_origin_out.csv` | `8bf5dbc5ef99216e18e1f6d5359c60f555ffa9c2cf4bdd489e094d196d20d70e` |

## Run identity and Stage 2 use

The full-codebook frozen inference took 4.09 seconds. Qualification took 1.24 seconds, the forecast stage took 1,584.47 seconds (26.41 minutes), and scoring took 0.26 seconds. The forecast receipt times downstream work starting after the initial frozen canary. The run used a single CPU device with sentence-transformers 6.3.0, Transformers 5.26.0 and PyTorch 2.15.0 for the Hugging Face integration. Forecast fitting used scikit-learn 1.9.1. Downstream PCA, scaling and ridge fitting used each fold’s training rows. Evaluation used held-out keys. The public input acquisition encountered a Census access error, and the production parser, reconciliation and snapshot-identity checks required repairs before this run.

| Stage | Receipt within the ignored run directory | SHA-256 |
| --- | --- | --- |
| Public inputs | `inputs/inputs.json` | `eca04cbda2519f78a7c1b8c47be6bb32d439c92b57d32b5f6c22a22c6953dae3` |
| Qualified panel and splits | `qualified/qualification.json` | `554fe87300cc778594ba9a1c47c2b5eedbc1086d2c24a8f54357833524cc49f7` |
| Frozen predictions | `forecast/forecasts.json` | `747872208df1b16897c2ffd167173390b9996813ac2305169df03a33162f6976` |
| Paired scores | `scored/results.json` | `6a28398f1dde2315412d7a719cd9a7bef62f6b574392598e16a587f1f5e714b1` |

The qualification receipt identifies the stable bridge by `e6d035d3c7b70ce5ce0cdf535ac4df966004f432fde33c8e35dcf83c02749e3b` and the split inventory by `7d1aa3bc8fdea733a15b5cfbb5b5fe343a441bb824289a75fdadece575c51500`. Repeating scoring from the frozen inputs produced byte-identical paired, origin, summary, sensitivity, strata and failure tables.

Stage 2 can reuse the qualification methods and paired reference comparisons. Establish geographic
and industry scope continuity, disclosed coverage and forecast support on the local panel before
fitting a joint representation. Treat the national widths as sensitivity settings for any reused
industry vectors. The national results provide no basis for choosing a local encoder or width.
The single recent origin and the withheld-group comparison support descriptive follow-up within
their own populations. The experiment did not evaluate a graph representation, geographic
transfer or a prospective release-vintage forecast.
