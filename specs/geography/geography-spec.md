# Geographic relatedness and county employment forecasting

> For agentic workers: REQUIRED NEXT SKILL: derive-roadmap — do not plan
> this spec directly and do not split it into per-subsystem plans.

Uses 7 and 8 have approved evaluation designs. Use 7 asks three questions. Do counties with similar economic profiles remain neighbors on independent evidence? Can a directed score rank county commuting destinations after accounting for distance and jobs? Can a frozen predictor recover published commuting shares between native Public Use Microdata Areas (PUMAs)? Use 8 asks whether county features improve four-quarter employment forecasts or can replace a larger encoding at comparable accuracy. Each decision applies to its own artifact, population and outcome.

**Design provenance.** Parent §7 and §8 refer to the [labor-market embeddings spec](../labor-market-embeddings.md). R and E refer to line numbers in the November 30 [relatedness review](geography-relatedness-review-chatgpt.md) and [economic review](geography-economic-review-chatgpt.md). Both are research briefs with recommendations. F refers to named sections of the December 1 [approved commuting protocol](geography-flow.md). F governs the native-PUMA comparison, including its authenticated inputs. Parent §7 supplies the subsequent calibration findings. The December 7 owner decision approves the county study designs and the forecast margins. The county studies still require consumer-specific evidence assignments.

## Motivation

Two counties with similar industry shares may make useful economic peers even when few people travel between them. Conversely, a residential county can send many commuters to a nearby employment center with a different industry mix. Neither observation establishes that a county vector predicts employment growth. A direct comparison for each use allows the project to retain a useful county profile even if the gravity model wins on commuting or the spatial model wins on forecasting. (Parent §7–8, R 3–25, E 2–15.)

## Core principle

Define the measured relationship, eligible places, time period and reference model before selecting a representation. A county composition table can serve more than one study after it passes each study’s evaluation. Measured distance or adjacency supplies the physical-proximity reference. A universal cosine score for all relationships is rejected because it is symmetric, while commuting shares have ordered endpoints and an origin-specific denominator. (Parent §7–8, R 27–50.)

## Requirements

### 1. Preserve geographic identity and exposure

Use the 2025 administrative frame for the 50 states and DC. Store state FIPS as two characters, county or equivalent FIPS as five and CBSA as a separately typed five-character code. The frame has 3,144 counties or equivalents. July 2023 delineations identify 387 metropolitan and 538 micropolitan statistical areas. Use separate county–state and county–CBSA membership tables. Fifty-nine CBSAs span states, and 1,300 counties fall outside any CBSA. Distinguish outside-CBSA from unknown membership. Historical observations need a compatible identity or a documented bridge, including splits, exclusions, allocation weights and unmapped mass. (Parent, U.S. geography, R 27–76, E 79–81.)

For state or CBSA composition, sum constituent counts using the appropriate exposure, then compute shares and transform them. For commuting, sum ordered origin–destination masses and retain internal flows. A weighted average of county vectors is an approximation requiring an area-level test. Preserve the type, state, code, vintage and role of PUMA endpoints. A population-allocated workplace mix cannot identify observed county-to-county trips. Track sampling error and allocation sensitivity separately. (Parent, U.S. geography, R 51–76, 185–199, F “Artifact, endpoint map and prediction.”)

### 2. Assign evidence to each consumer

Before fitting or judging, record each source’s unit, vintage, coverage, permitted role, consumer and overlap with other inputs. Distinguish representation training, calibration, development, sealed judging and descriptive use. Permissions granted to another consumer do not transfer. Keep protected ACS target values, observed pair membership, support and overlapping descriptive results out of candidate selection and calibration. Restricted ACS migration supports aggregate description. An IRS migration evaluation would need its own assignment, suppression treatment and series-break checks. (Parent §7 and “Evidence required for release,” R 51–76, 134–152, E 101–125, F “Owner review and decision homes.”)

### 3. Evaluate economic-composition neighbors on independent observations

Build county profiles from an assigned source of directly observed industry or occupation counts. Record denominators, suppression and the treatment of zeros before forming shares. Compare full, smoothed composition using Aitchison distance with a compact representation obtained from isometric log-ratio coordinates and training-fitted principal components or another low-rank factor model. Raw-share distances give a sensitivity check. Freeze the transform and rank all other eligible counties. Judge against independently measured or genuinely later composition. Reconstruction of the training table measures compression fidelity only. (Parent §7, R 27–34, 125–139, 154–157.)

Report per-origin graded ranking quality, neighbor recall, rank correlation and stability with macro and support-weighted summaries. Prespecify shortlist size, treatment of ties, minimum useful performance and support strata. Report small and disconnected counties, including any fallback to observed attributes. Prefer the full composition reference if the compact representation fails its prespecified comparison. (Parent §7 and “Evidence required for release,” R 125–156.)

### 4. Evaluate county commuting as destination ranking

Use an assigned LODES home–work jobs panel. Verify the state-year inventory and include interstate flows in auxiliary files. The reviewed 2024 release omits Alaska and Michigan workers. Freeze the covered population or select a year with the necessary coverage. Distinguish a true zero from a missing file or suppressed cell, rank every eligible destination for each origin, and report within-county flows separately. Document any overlap with the 2015 LODES observations designated for PUMA calibration. (Parent §7 and “Evidence required for release,” R 51–76, 125–157.)

Compare gravity based on origin size, destination opportunities and distance with the same reference plus an asymmetric interaction between frozen county features. Learn composition independently of the judging flows. Poisson pseudo-maximum-likelihood gravity is an option where count and zero coverage support it. Compare macro-by-origin normalized discounted cumulative gain, recovered top-k flow mass, deviance and calibration. Report distance and size bands, direct support, connectivity and metro, micro and outside-CBSA results. Use paired origin or spatial-block uncertainty. Predeclare a useful improvement in ranking and held-out fit. An aggregate flow gain alone cannot support an origin-level ranking claim. (Parent §7, R 125–160.)

Hold out contiguous blocks and a later nonoverlapping year. For unseen-place claims, exclude held-out places in both endpoint roles and remove reciprocal edges, shared-parent aggregates and message-passing paths that expose withheld flows. State which features exist for disconnected and unseen counties. Independent sender and receiver factors are a useful challenger if a shared vector loses directional information. Spectral, graph and multiview candidates require comparisons on the same permitted inputs. (Parent §7, R 101–125, 132–165.)

### 5. Preserve the approved native-PUMA commuting comparison

On the pooled 2023–2024 ACS strict observed panel, predict the published forward share of eligible civilian workers commuting from a domestic residence PUMA to a domestic workplace PUMA, with an identified workplace and non-home transportation. The 2020 frame contains 2,462 residence and 1,004 workplace PUMAs. Compare the frozen distance-and-destination-jobs score with that same score plus an ordered bilinear term on native endpoint vectors. Normalize each predictor over the full independently established workplace registry for each included origin, including below-floor and unpublished destinations. Use the published observed share directly. Renormalizing on retained cells would change the target. (Parent §7, F “Intent and scope” and “Original denominator.”)

Apply the floor of 32 unweighted observations per cell. Before mapping, 6,449 of 45,273 published cells meet it, covering all 2,462 origins. Require at least 2,216 origins and 5,805 floor-retained cells after mapping. One shared retained cell suffices for an origin with complete predictions over the full destination frame. Report origins, cells and unweighted support retained, destinations per origin and losses by reason and state. Average absolute share error within origin, then average origins equally. Report reference minus candidate loss in percentage points. Recompute the paired difference using all 80 ACS replicates on fixed cells and predictions, with variance factor 4/80. A two-sided approximate 95% interval above zero favors the candidate, below zero favors the reference, and crossing or touching zero is inconclusive. A valid undefined replicate yields a point-only inconclusive comparison. Missing or invalid required inputs stop scoring. (Parent §7, F “Authenticated evidence and coverage” and “Score, uncertainty and decision rule.”)

Fit approval and sealed admission are separate decisions. Historical 2015 LODES flows and 2024 destination jobs cover all 1,004 workplace PUMAs. The 2014 jobs cover 1,003 because Colebrook’s withheld employment leaves Northwest Hills incomplete. Document historical mapping loss and the population difference between LODES primary jobs, which may include home workers, and the ACS commuting population. The producer must admit the specific frozen package before a scoring read. The result measures agreement on covered cells. County destination rankings and unseen-place transfer require their own evaluations. (Parent §7, F “Owner review and decision homes.”)

### 6. Forecast four-quarter county covered-employment growth

For county *i* and origin quarter *t*, predict 100 × [log employment(*i*, *t* + 4) − log employment(*i*, *t*)] using the Quarterly Census of Employment and Wages (QCEW). Define the employment series consistently across quarters. Record the county and source vintage, reference period, release date, content hash and eligibility of each observation. Use only predictors released by the forecast date and training labels already available at that cutoff. Score separately against the first published and prespecified later target vintages. Label reconstructions using later information pseudo-real-time. Report exclusions for suppression, undefined log growth, incomplete history and boundary changes. (Parent §8, E 15–37, 101–135.)

Compare persistence and lagged growth with observed employment, establishments, wages and sector shares, regularized county effects, and a dynamic hierarchy with spatial dependence. Specify the fallback for a withheld county, such as its hierarchy mean. Compare raw composition and frozen low-rank log-ratio features in the same downstream model. Give the spatial reference the same available neighbor information as a graph challenger. Fit scaling, zero treatment, factor loadings and tuning within training folds. Additional views, temporal alignment and fine-tuning are conditional comparisons with explicit ablations for the added information or complexity. Published results from other regional prediction tasks motivate candidates only. (Parent §8, E 38–100, 120–162.)

Use rolling origins for future quarters in seen counties, contiguous outcome-blind blocks for unseen counties, and a combined future-plus-spatial holdout for the adoption decision. In the primary transfer test, withheld counties are absent from representation fitting. If deployment permits observing their unlabeled features or edges during fitting, report that regime separately. Report equal-county root mean squared error (RMSE), mean absolute error, employment-weighted error, calibration and paired block-by-time uncertainty. Show performance by size, region, support, connectivity and metro/micro/outside-CBSA status. (Parent §8, E 120–145.)

### 7. Make the forecast decision explicit

Select the strongest reference on development data and freeze it before judging. **Augmentation** requires at least a 2% relative reduction in equal-county RMSE on the combined holdout, a paired 95% interval for improvement wholly above zero, at most 2% degradation in each prespecified key stratum and maintained calibration. **Replacement** requires evidence of noninferiority within a 1% relative RMSE margin for a materially smaller representation, with no important stratum failure. Record the primary target vintage, eligible origins, key strata, calibration measure and noninferiority test before opening the holdout. Retain the reference or record an inconclusive decision when warranted by the comparison and its precision. The review’s separate 5% hurdle for a complex joint graph model has no approved counterpart in the parent spec. (Parent §8 and “Evidence required for release,” E 156–176.)

## Verification

| Check | Observable evidence |
|---|---|
| Geographic frame and evidence roles | Keys resolve uniquely by type and vintage. Aggregation reconciles counts, internal flows and unallocated mass. A producer ledger identifies the consumer, permitted reads and overlaps for each source. County study assignments are open until the ledger names them. |
| Composition and county ranking | A frozen county roster, outcome-blind blocks, independent judging periods and fold-specific inputs reproduce the candidate and reference rankings. A state-year inventory, interstate-flow reconciliation and calibration-overlap audit establish the LODES population. Independent composition evidence and LODES coverage remain open until these checks pass. |
| Native-PUMA fit and admission | A disclosure-cleared 2014 Northwest Hills aggregate or disjoint components resolve the jobs gap. Mapping and population checks support fit approval. The admitting record identifies the artifact, endpoint maps, coefficients, calibration, registry and authenticated panel members. Post-mapping coverage and denominator checks precede scoring. Both fit approval and admission remain open in the cited record. |
| Forecast feasibility | A county-by-origin vintage inventory identifies recoverable predictors, training labels and both target releases. Replaying a cutoff excludes later publications. The inventory establishes which historical origins qualify for a genuine as-of claim, an open empirical question. |
| Decision record | The frozen comparison identifies the eligible population, artifact, reference, metrics, uncertainty, coverage and subgroup losses. The forecast record gives separate augmentation and replacement decisions. The PUMA record applies the interval rule to the paired share loss. |

## Out of scope

Place-name retrieval, address geocoding, industry–place pair prediction, migration model adoption, and forecasts of wages, unemployment or shock recovery require separate studies. Neighbor similarity and forecast accuracy provide no causal estimate of the effect of changing a county’s industry mix. (Parent §7–8, R 125–131, E 15–37, 170–175.)

## Rollout note

Resolve each study’s open evidence conditions before its fit or judging read. Northwest Hills and sealed admission govern the native-PUMA comparison. Independent county evidence governs neighbor and destination ranking. Recoverable QCEW releases determine the feasible historical forecast origins. Release decisions identify the specific use, artifact version, coverage and uncertainty established by that study. (Parent §7–8 and “Evidence required for release,” F “Owner review and decision homes.”)

The geography stages follow occupation in the overall roadmap. [Geography stages](../labor-market-embeddings-roadmap.md#geography-stages)
