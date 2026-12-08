# Independent ACS workplace area-mix judge

> **Historical design record.** The owner moved this specification and its implementation plan to `embedding-data` on December 1, 2026. The producer-owned specification governs the method and admission for both panels. [Authoritative workplace area-mix specification](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/independent-workplace-area-mix.md)

**Consumer design approved by the owner · 2026-12-01.** This spec records
the approved method for both observed workplace judges assigned by O20 [^o20].
Each panel awaits qualification of its frozen artifacts, development
sources and mappings, then the upstream admitting-commit decision.

## Claim and approaches

For a named frozen artifact and decoder, ask whether they improve the ordering
of two observed industry or occupation shares within a workplace Public Use
Microdata Area (PUMA), relative to a frozen reference. The claim is about
ranking on the screened, mapped 2023–2024 workplace frame. It supports a
specific use of the named representation in a workplace composition
predictor. Geographic transfer, share calibration and generic embedding
relatedness require their own evidence.

| Approach | What the comparison would establish | Trade-off |
| --- | --- | --- |
| **Owner selected one judging-only opening per ready panel** | Compare a single frozen candidate and matched reference on all covered workplace PUMAs in that panel. Both are developed independently of the judge. | Preserves coverage and keeps the claim on the evaluated frame. |
| Workplace PUMA holdout if an unseen-place claim is needed | Freeze a place split before predictor development. Hold all cells of each typed PUMA together. Define geographic blocks and purge overlapping training footprints, including shared county, metro, crosswalk and spatial-neighbor inputs as applicable. Document any held-out place exposure during artifact fitting or feature construction. Report the holdout frame and its own coverage. | Tests transfer under the specified exposure restrictions and costs coverage. Requires independently permitted development data and separate owner approval of the split and target population. |

The two panels may open separately. Each gets one opening for its approved
frozen comparison. The judging results support a claim about that comparison.
Any follow-up design or artifact version needs its own independent evidence
and authorization. If one panel opens first, restrict its detailed coverage
and score results to the judge operator. Keep them from those who develop,
choose or approve the other panel's arms or mappings until those decisions
are frozen. Use the same restriction for descriptive results on overlapping
evidence. If separation cannot be documented, the later panel needs new
independent judging evidence.

## Panel scope and measured coverage

Both panels use r5 source `acs`, family `area_mix`, view `observed`, strict
`civilian_employed` (`civilian_employed:strict`), sample set
`annual-core-2023-2024` and measure `forward_share`. The origin is a typed
2020 `work_migration_puma` in its workplace role. Each denominator
covers eligible at-work civilians with an applicable domestic workplace,
valid non-home transportation and a usable category in that dimension.
Keep the original denominator, omitted cells as missing and
`size_gate_pending`. The pooled estimate is a ratio of pooled masses.
Use the Stage 28 screen at stored precision on defined positive shares with
`n_unweighted ≥ 1`, positive replicate SE and `se / value ≤ 0.30`.
Source definitions [^targets] · Stage 28 decision [^stage28]

| Judge | Full product ID | Category type and product vintage |
| --- | --- | --- |
| Industry | `62dc8d653f76d49ea49c50f0051bc03e1a7f20cba41f3f4a81e0fb19b47d8b48` | `acs_industry_category`, `acs-naics2022-puma2020` |
| Occupation | `ae8af6931ba0fa3c4bc985b7ffc22a0c21f20788d9156729dd1a78f13f97e7f9` | `acs_occupation_category`, `acs-soc2018-puma2020` |

| Judge | PUMAs with ≥1 | ≥2 | ≥3 | ≥5 | ≥10 | Retained / published shares | Retained / published unweighted support |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Industry | 1,004/1,004 | 1,004/1,004 | 1,004/1,004 | 970/1,004 | 645/1,004 | 22,207/161,478 | 1,381,269/1,974,424 |
| Occupation | 997/1,004 | 971/1,004 | 930/1,004 | 829/1,004 | 566/1,004 | 24,999/276,514 | 1,067,871/1,974,424 |

These IPUMS USA ACS counts come from the committed Stage 28 totals and
histograms before mapping, split and exclusions. Each denominator includes every published PUMA in that
product. Unweighted support counts source records with multiplicity. The
coverage of a mapped comparison, the availability of precisely ordered pairs
and the intersection of the resulting PUMA sets await authenticated r5
measurement. Committed receipt [^receipt] · O20 coverage and roles [^o20]

## Artifact and prediction admission

| Judge | Approved candidate lead to investigate | Approved reference design | Evidence pending |
| --- | --- | --- | --- |
| Industry | Pinned six-digit NAICS 2022 codebook-text representation. The frozen NAICS text-only D9 table is a concrete lead with a reported table hash, encoder revision and text inputs. | Same place features, category main effects and NAICS hierarchy features, with a decoder fit on the same independent development source. | Pending full lineage review, a compatible mapping, and a qualified frozen pair of predictors. [D9 receipt][d9] |
| Occupation | Frozen detailed SOC 2018 representation from SOC definitions or documented O*NET content. The committed review proposes content-based candidates. | Same place features, category main effects and SOC hierarchy features, with a decoder fit on the same independent development source. | Pending a pinned release, full lineage, a compatible mapping, and a qualified frozen pair of predictors. [Occupation review][occupation] |

**Approved decoder comparison.** Fit two versions of a regularized model
per panel on an independently sourced workplace-by-category training table.
Use a common development population, outcome, category dictionary and place
features. The reference ranking score uses a category
intercept plus interactions between fixed place covariates and pinned
nonterminal classification hierarchy indicators. Propose all audited
ancestors above the leaf, with the observed category intercept as the common
category main effect. Freeze the exact hierarchy levels and feature encoding
in the arm manifest. A category without an auditable hierarchy encoding or
candidate vector is outside common support. The candidate adds interactions
between the same place covariates and the frozen code vector. Fit the comparison
arms separately with the same objective and predeclared regularization and
validation procedure on independent development data. Return one finite
score for each supported `(workplace PUMA, observed category)` in each arm.
Ordering these scores defines the predicted order. The interaction is the
incremental feature under test. A category-only similarity or score would
give the same ordering everywhere.

The owner needs a credible, authorized training table and covariate source
for each panel, with comparable category and workplace meanings. A frozen
inference bundle must specify the actual source, training objective,
transformations, fitting and validation partitions, model settings, score
scale and model and input hashes. The comparison is conditional on those
choices. If a panel lacks a comparable training source, mapping, candidate
or reference, its predictor design remains open. A geography artifact could
instead be the named contribution in a future owner review. Such a design
would need a matched place-feature reference and an explicit category
decoder. Any approved combination of domain artifacts must specify its
feature blocks and how the decoder combines them. Interpret vector distances
only within one domain and artifact version.
[Domain-space ADR](adr/0001-keep-embedding-spaces-separate-by-domain.md)

**Provenance required from both arms.** Pin each artifact, pretrained
ancestor, source and snapshot, codebook or vocabulary, mapper, geographic
input, derived feature, fitting data, code and configuration, checkpoint,
validation and selection evidence, and decoder output contract. Document
source populations, dates, geographic footprints and upstream derivations.
Show how the full lineage avoids the judge and overlapping ACS evidence
used as outcomes, inputs or selection signals. Investigate overlap through
earlier releases, other ACS extracts or products, and upstream model or
reference features. A different file, year range or place split alone
cannot establish independence. Unknown material lineage leaves the arm
pending. R8.4 reserves these panels for judging, including for the
decoder, candidate and reference. AM4 excludes any embedding trained on
ITA area mix and any predictor or reference carrying that trained signal.
The planned NAICS relatedness artifact is an explicit example. AM4 applies
across both dimensions, both code views and all geographic splits.
O20 [^o20] · R8.4 [^r8] · AM4 [^protocol] · [NAICS relatedness design][relatedness]

## Frozen prediction mappings

- **Category.** Key on the full typed observed identifier, backed by the
  source scheme, paired Census code and source token in the unit registry.
  Prefer a direct observed-category predictor key. For a leaf-based
  representation, admit only an authoritative, independently documented
  one-to-one equivalence to the exact supported NAICS 2022 or SOC 2018
  leaf in the pinned artifact and training vocabulary. Check the equivalence
  against the registry. Candidate lists supply mapping evidence. Allocation
  weights require separate evidence and a new owner decision. The fallback
  for an ambiguous, aggregated, partial, special or unmapped key,
  unsupported leaf, or non-equivalent mapping collision is exclusion from the
  common pair set, with a reason. A special or aggregate with a verified
  direct observed-category key can use that direct path if both arms support
  it and the candidate supplies an admissible frozen category feature.
  Exclude a category supported only through reference features. Keep
  distinct observed keys and the observed share denominators.
- **Workplace PUMA.** Match state, area code, definition type and vintage
  plus workplace role. Require exact native coverage in the predictor and
  reference. The fallback for a missing or mismatched key is
  exclusion for both arms. A county/MSA, residence PUMA, migration role or
  different vintage needs a separately approved, independently sourced
  mapping with explicit direction, vintage, geographic footprint and
  uncertainty. Numeric code equality is insufficient.
- Freeze the mapping sources and rules, versions, coverage flags and
  fallback reasons before the opening. Confirm finite outputs and common
  support under a fixed availability rule. Performance, target shares and
  any overlap-derived results play no role in map or reference choice.
  Stage 9 unit and projection contracts [^targets]

## Pairs, uncertainty and comparison

1. In each panel and PUMA, form all unordered pairs of distinct screened
   observed categories whose mappings and scores are available in both arms.
   Orient each pair by stable typed category key for reproducibility. Use
   that same pair for the two arms. For shares `a` and `b`, compute the full
   difference `D = a − b` and `D_r = a_r − b_r` for every matched replicate
   number `r = 1…80`. Match the full product and statistic identity, including
   PUMA and each category key. Use
   `SE(D) = sqrt((4/80) × sum_r((D_r − D)^2))`. Marginal cell SEs lose the
   within-PUMA covariance. Missing, duplicate or undefined numbered values
   where Stage 28 retained a positive replicate SE are an evidence
   inconsistency. Halt the affected panel and resolve it before judging.
   Stage 9 replicate contract [^targets]
2. Treat an exact observed tie at stored precision as having no direction.
   For a nonzero difference, use its sign for the primary score
   only when `abs(D) > 1.96 × SE(D)`. A nonzero difference with zero
   difference SE qualifies if all 80 values have been verified. Count ties
   and unresolved pairs separately. This is a nominal per-pair
   sampling-precision rule. It provides no simultaneous coverage guarantee
   and is conditional on the published target construction.
3. For a resolved pair, give each predictor 1 for correct order, 0 for
   reversed order and 0.5 for an equal predicted score at frozen inference
   precision. Take the mean pair credit in each PUMA and the unweighted mean
   of those PUMA means for each arm. The headline contrast is candidate
   minus reference on that same set of PUMAs and pairs. Report both arm
   scores, the paired contrast, counts of ties, mapped alternatives, pairs
   and contributing PUMAs, and the distribution of pair counts per PUMA.
   Equal PUMA weight targets a typical contributing workplace PUMA. Pooled
   pair weighting would give greater influence to areas with more eligible
   categories.
4. For sensitivity to sampling uncertainty in the directions, keep the full
   estimate's screened, mapped and resolved pair set fixed. Recompute the
   entire paired contrast 80 times using the sign of each same-numbered
   replicate difference across all contributing areas. Award 0.5 to each
   arm for a replicate share tie. Report the replicate range and how many
   replicate contrasts exceed zero. Interpret this as
   sensitivity for a rank statistic on fixed support. The range has no
   confidence-level interpretation. It does not measure mapping error or
   extrapolation to other places. Pairs reuse categories, PUMAs may share
   spatial and input footprints, and the two panels share the workplace
   frame, period and overlapping workers. Do not treat pairs, PUMAs or
   panels as independent votes or use an IID pair/PUMA bootstrap.
5. **Approved use.** Report each panel separately. A panel with adequate
   coverage supports a directional advantage on its scored frame when
   the point contrast and all 80 replicate contrasts exceed zero. Otherwise
   report the measured contrast and whether it is sensitive to the replicate
   orders. This reporting rule describes the frozen comparison in its scored
   frame. Any joint decision would need a predeclared joint estimand, shared
   PUMA count and dependence-aware decision rule. Use aligned replicates
   across both panels if sampling sensitivity is to be assessed jointly.

## Coverage and authorized opening

Following consumer owner review, the upstream owner must approve the
applicable ACS area-mix panel entry in `specs/evaluation-protocol.md` and
name the approved consumer spec and exact admitting commit before the
first r5 read for this use. Freeze both arms, the maps, coverage and order
rules, and the reporting decision before the opening. Report fixture
checks as software checks. O20 [^o20] · Shared protocol [^protocol]

**Approved consumer floor.** Require at least 904 of the 1,004 published
PUMAs per panel to have a common mapped pair and at least 904 to have a
resolved, scorable pair. This rounds 90% of the published PUMA denominator up
and applies to the mapped and resolved comparisons.
Measure the following as a gated preflight of the authorized opening, after
freezing the configurations and before computing any artifact agreement.

1. In the designated data root, locate
   `derived/acs/targets/stage9_acs_targets_20261126_r5`. Authenticate
   `outputs.json` against the detached SHA-256
   `674b8ab76a231d3c7751a7828df7554be5d3d62368b0b9e4ad37486db9484c26`.
   Verify bytes and SHA-256 of `report.json`, `targets_observed.parquet`,
   `target_support.parquet`, `target_units.parquet` and
   `replicate_estimates.parquet` against the authenticated inventory and the
   O20 member pins where listed. Stop on a mismatch. The approved upstream
   entry must name these members for the use. Amend its evidence entry before
   using a different run or additional table. O20 pins [^o20]
2. Resolve each admitted product ID in `report.json`. Select target,
   support and replicate rows only for the admitted panel. Start from
   every published typed workplace PUMA and its observed targets in that
   product.
   Join targets one-to-one to defined pooled cell support for the product
   and full typed statistic key, including the view and stratum. Reconcile
   row counts and the adopted screen with the committed aggregates. Join the
   registry on typed unit keys and require exact identity. Apply the frozen
   maps and common prediction availability, then count distinct alternatives
   and pairs per PUMA. Join matched numbered replicates for the order rule and
   record the number of PUMAs with a resolved pair.
3. Report, for each panel, the number of distinct published PUMAs, the numbers
   with at least two screened categories, at least two commonly mapped
   alternatives, and at least one resolved pair. Use 1,004 as the all-frame
   denominator. Include counts of losses from place and category coverage,
   unavailable predictions, exact ties and unresolved orders, along with
   state and mapping-fallback summaries. Treat losses as changes to the
   population represented by the comparison. Retain the typed PUMA sets
   from this preflight in the restricted opening record. If both panels
   have reached preflight, take their exact intersections from those saved
   sets and report the shared counts for mapped pairs and resolved pairs.
   A joint decision or common mapped-set analysis would require those
   counts as an explicit gate, plus the size and coverage of its final
   common set.
4. Log the one opening for each admitted panel with its owner approval,
   run and verified member identities, artifact and consumer pins, scope,
   coverage checks and disposition. Aggregate coverage below the frozen
   floor closes the opening without agreement scores. For an input or
   software failure before any coverage or score is disclosed, log the
   failure and any replay of the same frozen comparison as part of the
   same opening, with access limited to the judging operator and the inputs
   and method unchanged. Changes to a pin or a method return to owner review
   and require the applicable evidence approval and read gate. Once the panel
   discloses results, its opening is spent. Publish only aggregates and
   cite IPUMS USA. Apply the cross-panel disclosure rule above.

The measured coverage in this spec comes from committed aggregates. Measuring
post-mapping and resolved-pair coverage requires the named authenticated
members and frozen mappings.

## Owner review and decision homes

| Consumer decision | Owner ruling and evidence needed |
| --- | --- |
| Artifact and claim for each panel | Investigate the frozen NAICS D9 text representation for industry and a pinned SOC content representation for occupation. Each panel still needs a qualified candidate, independently frozen predictor pair, and complete training, feature and selection lineage, including overlap and AM4 checks. |
| Category and workplace mapping | Require exact native workplace PUMA matches. Accept direct observed category keys or documented one-to-one equivalents to a supported leaf, with coverage in both arms and an artifact feature in the candidate. Record exclusions and review the pinned mapping evidence for each panel. |
| Reference and predictor comparison | Use the matched hierarchy reference in each panel and add code-vector interactions in the candidate. Fit both arms on the same independent workplace development evidence with a common fitting and validation procedure. Review each panel's actual sources and frozen arm manifest before admission. |
| Pair selection and aggregation | Form every unordered pair of distinct screened categories supported by both arms within a workplace PUMA. Score all resolved pairs with equal weight within PUMA, then weight each contributing PUMA equally. |
| Coverage | Require at least 904 out of 1,004 published PUMAs per panel at both the common mapped-pair and resolved-pair checks. Measure coverage during authenticated preflight. If both panels reach preflight, report their shared counts from the saved eligibility sets. |
| Split and dependence | Use one judging-only opening per ready panel on the evaluated workplace frame, with cross-panel disclosure controls. A later unseen-place claim requires a separate holdout design. |
| Ties and uncertainty | Require an absolute share difference above 1.96 times its SE using all 80 matched replicates. Exclude exact observed ties from the directional score. Award half credit for predicted ties and report replicate order sensitivity on fixed pairs. |
| Use of results | Report each panel separately as dependent evidence. Describe a directional advantage only when the panel passes coverage and its point contrast and all 80 replicate contrasts exceed zero. |

Record each panel's evidence here once it qualifies. Stage 28 owns
eligibility. The shared evaluation protocol owns assignments, evidence pins,
read conditions and the later admitting commit. O20 decision homes [^o20]

## Source versions

- Consumer tree base `832b0312c69fc3f83f0a3a3c33e997b9558d7a49`.
- Upstream source paths are in `embedding-data` at
  `03def79cda114d4a661083e91286e8a1ef7e1192`.
- The NAICS design and text-only evidence are from `naics-embedder` at
  `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`.

[^o20]: O20, `specs/evaluation-protocol-acs-targets.md`, especially “Read conditions for all four families,” “Staffing pattern and workplace area mix,” and “Owner review and decision homes.”
[^protocol]: Shared protocol, `specs/evaluation-protocol.md`, Rules 1–5 and §4 AM4.
[^r8]: Source specification, `specs/embedding-evaluation-data-spec.md`, R8.4.
[^stage28]: Stage 28, `specs/naics-evaluation-data-stage-28-findings.md`, §§1.1 and 3.
[^receipt]: Stage 28 aggregate receipt, `specs/findings/stage-28-acs-headline-eligibility-result.json`.
[^targets]: ACS definitions, `specs/acs-targets.md`, “Family definitions and measures,” “Separate projections,” “Point estimates and replicate SEs,” and “Unit and target metadata.”
[d9]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/reference-configuration.md
[relatedness]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/completed/relatedness-artifact.md#41-families-and-roles
[occupation]: occupation/occupation-relatedness-review-chatgpt.md
