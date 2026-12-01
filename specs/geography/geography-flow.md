# Geography flow judge for ACS commuting shares

**Proposal for owner review, 2026-12-01.** The geography flow method has no
owner rulings yet. This proposal uses committed aggregates from O20 and
Stage 28. The owner-approved commuting role is prospective and a scoring
read requires the upstream commuting entry to name the approved consumer
and its admitting commit. [O20 owner decisions][o20-owner] · [O20 commuting assignment][o20-flow]

The upstream source is the O20 worktree of `embedding-data` at
`03def79cda114d4a661083e91286e8a1ef7e1192`. The links below identify
files and sections at that commit.

## Intent and scope

Ask whether one frozen geography artifact improves predictions of the
published forward share for an ordered residence-to-workplace PUMA cell,
compared with one frozen reference. Judge both on the same retained cells.
An origin can contribute with one retained cell. The result applies to
the covered origins and cells of the sealed 2023–2024 panel.

The target is the destination share among eligible civilian workers at work
with an identified domestic residence and workplace and applicable non-home
transportation. Each observed value uses the published residence-origin
denominator for the strict observed product. The scope is cell agreement
on this measure. Destination ranking, commuting totals, the other
commuting strata, migration and other consumers remain outside the scope.
The candidate belongs to a versioned geography embedding space.
[Domain ADR][adr] · [ACS family and denominator definitions][target-family]

## Approaches

| Approach | Consequence for this judge |
| --- | --- |
| **Recommended for owner review: native PUMA artifact plus a directed predictor** | Resolve residence and workplace endpoints directly to role-compatible place features. Compare a gravity reference with the same gravity score plus a frozen directed geography term. This tests the incremental value of the geography artifact on the covered panel. A compatible artifact and independent calibration evidence still need to be named. |
| County artifact with a separately validated bridge | Reuse a county artifact only if independent evidence supports a role-specific bridge to both native PUMA definitions and a share prediction over the original eligible destination domain. Mapping assumptions would become part of the tested method. The committed county-first proposal concerns a LODES county ranking benchmark. A county-only artifact triggers owner review of the bridge and coverage gap. |

The committed project base `832b0312c69fc3f83f0a3a3c33e997b9558d7a49` supplies
the domain ADR and a research proposal. No native-PUMA artifact, frozen
directed prediction package or approved bridge is identified in that base.
[County research proposal][county] · [Project scope][scope]

## Artifact, endpoint map and prediction

Freeze and name the artifact ID, version, digest, geography frame, feature
sources and training lineage. Approve a separate, versioned mapping receipt
and directed predictor. For each endpoint, match the native type, state,
area code and definition vintage against independently sourced geography
metadata. Keep codes as strings. Map `residence_puma` into the origin role
and `work_migration_puma` into the workplace role. Require the registry's
`residence` and `workplace` roles respectively and validate the 2020 PUMA
vintage for each endpoint. Require one unambiguous feature record for
each typed endpoint used in its role. Keep an explicit unresolved reason
for a missing or ambiguous match and preserve direction in all keys. Freeze
the frame and mapping without using r5 values, observed pair membership or
support counts to choose matches or fill features.
[ACS unit definition][target-units] · [Committed unit registry schema][contract]

Propose a distance-and-size reference. For an origin `o` and a workplace
destination `d`, use

```text
z_ref(o,d) = beta * log(1 + jobs(d)) - alpha * log(1 + distance(o,d) / 1 km)
z_candidate(o,d) = z_ref(o,d) + x_origin(o)^T W x_workplace(d)
```

Use great-circle distances between pinned role-specific representative
points and independently measured job counts on the compatible workplace
frame. The log offsets keep zero distances and zero measured jobs finite.
Missing inputs require a mapping or coverage disposition. Include
within-area flows by default. Origin scale cancels when normalizing within
one origin. The two `x` terms are frozen artifact vectors in their mapped
roles. Fit the reference first and use the same coefficients in both
predictors. The candidate adds an unconstrained bilinear matrix `W` shared
across endpoints, with no fitted endpoint-ID terms. An unconstrained matrix
and the ordered roles allow the added score to be asymmetric. Propose fitting
the reference and then `W` by conditional likelihood on independently
authorized OD counts in compatible endpoint and choice frames. The owner
must approve the inputs, calibration source, scope and objective, and
fitted versions before a read. Freeze those choices, all coefficients,
feature preprocessing, map, frame and prediction code. The calibration
evidence must establish independence from the judge, including overlapping
evidence used for descriptive checks. [O20 read conditions][o20-read]

### Original denominator

For each origin, define a common complete eligible destination frame
`D(o)` independently of r5 target rows. The proposed default is the same
full domestic registry of compatible 2020 workplace PUMAs for every origin.
The frame receipt must document how it represents eligible destinations in
the original at-work, non-home, strict observed target scope.
The origin's published share denominator is the pooled weighted mass of
all eligible workers with an identified workplace. Use the original target
`value` directly. For each predictor, translate scores into shares on that
same destination domain:

```text
p_model(o,d) = exp(z_model(o,d)) / sum_{k in D(o)} exp(z_model(o,k))
```

The model denominator represents predicted mass over the eligible domain.
Keep the published origin mass as an audit field, out of model inputs. The
normalizer includes below-floor and otherwise unscored destinations within
the domain. An independently defined potential destination can receive model
mass even if r5 has no published cell for it. The observed cell remains
missing. The r5 positive-cell roster and the retained or mapped intersection
are for auditing and scoring eligibility. Using them to normalize predictions
would both disclose target support to the predictors and change the share
being compared.

Require predictions from both models for every destination in the frame at
each included origin. A missing predictor input disqualifies every affected
origin under the frozen coverage rules. With a common destination frame,
one missing destination input can disqualify all origins. A separately
estimated residual mass would need an owner-approved, independently supported
rule for the entire omitted set before scoring. Audit all original published
destinations against the frame before filtering cells. A published
destination missing from the frame is a compatibility failure and stops
the opening. Verify the two normalizers before computing losses.
[O20 denominator and missing-cell rules][o20-read] · [ACS pooled estimation][target-estimation]

## Authenticated evidence and coverage

The intended stratum is `commuting_flow`, dimension `flow`, view `observed`,
policy `strict`, `civilian_employed`, pooled 2023–2024, `forward_share`.
Use the full product ID
`8d38d5d4875b7d3082d94d3d1e442153feb841e1a66bc852dd64598b4ca7116a`.
The adopted screen is `n_unweighted >= 32`. Preserve `size_gate_pending`
and the published denominator. The count floor defines the retained panel,
including cells with relatively imprecise shares. Stage 28 reports
6,449 of 45,273 published cells, 1,830,249 of 1,974,424 unweighted support
(92.6979%), and 2,462 of 2,462 published origins with at least one retained
cell. These figures precede mapping and prediction restrictions. The
committed aggregates give no count of origins with two retained destinations.
[Stage 28 decision and roster][stage28-decision] · [Stage 28 floor coverage][stage28-floor]

Before any real judging read, the approved protocol entry must specify this
exact role, product, measure, run and members, and name the approved spec
and admitting commit. Use `stage9_acs_targets_20261126_r5` at
`derived/acs/targets/stage9_acs_targets_20261126_r5/` in the designated data
root. Authenticate `outputs.json` against detached SHA-256
`674b8ab76a231d3c7751a7828df7554be5d3d62368b0b9e4ad37486db9484c26`.
Check byte size and SHA-256 of each member against that inventory and its
O20 pin where listed, before parsing it. A mismatch stops the read. Obtain
the evidence entry amendment before using a new member or run for scoring.
[O20 input pins and read conditions][o20-read] · [Stage 28 input checks][stage28-inputs]

| Member | Required evidence in the approved read |
| --- | --- |
| `report.json` | Full product record and registered metadata, including the exact period, sample set and vintage. |
| `targets_observed.parquet` | Published point values, typed ordered endpoints, count and flags for the named stratum. Start from all published cells in it. |
| `target_support.parquet` | Exact product ID and defined pooled cell records, with `record_kind=cell`, `component_year=0` and `point_status=defined`. Use adopted support counts and original cell and origin masses. |
| `target_units.parquet` | Native typed identity, state, code, definition vintage and role evidence for both endpoints. Verify membership and compatible roles. |
| `replicate_estimates.parquet` | Exact product and statistic keys, replicate IDs 1–80, estimate and status for retained points. Required for the proposed uncertainty calculation and must be named in the approved evidence entry. |

Join observed targets and pooled support one-to-one on the full logical
statistic key (observed view, source, family, measure, both typed endpoints,
universe, sample set and vintage). Verify scope and count equality, unique
keys, defined support and flags. Join the unit registry twice by
`(unit_type, unit)` and require one registry match in each role. Check that
published cells reconstruct each positive pooled origin denominator using
the original weighted masses before applying the floor or mapping. Stop on
a reconciliation failure. Use aggregate-only evidence under R8.1 and cite
IPUMS USA when reporting results. [Stage 28 join and support rule][stage28-rule] · [ACS member schemas][contract] · [Source spec R8][r8]

After the admitting gate, verify authenticated post-mapping coverage inside
the logged, sealed evaluation. The following are **proposed consumer
minimums** for owner approval:

- At least 90% of all 2,462 published origins, or 2,216 origins, with at
  least one shared retained cell and full denominator support.
- At least 90% of the 6,449 floor-retained cells, or 5,805 cells, in the
  resulting shared score set. Also report cell coverage against all 45,273
  published cells.
- Complete, compatible normalization support for both models at every
  included origin.

Freeze the mapping, eligibility rules and thresholds before reading.
Report the actual paired cell intersection and distinct typed destinations
per typed origin, along with counts and losses at the floor, endpoint
and full-denominator checks. Give retention relative to the original
published origin universe, including origins with zero scoreable cells; show
cell and support coverage against original and floor-retained totals.
Break out losses by reason and origin state so geographic concentration is
visible. A candidate and reference with different coverage still use the
same final cells and origins. Additional geographic exclusions, split
restrictions or cell intersections require exact new counts. A coverage minimum failure or
frame compatibility gap ends this opening before scoring. Return the gap to
the owner. Any revised comparison needs separate approval and independent
support for its changes. The aggregates establish pre-mapping coverage only. [O20 additional count requirements][o20-flow]

## Score, uncertainty and decision rule

Propose one sealed panel for judging a fixed artifact on the mapped set.
The panel gives no validation or selection split. R8.4 bars training,
curriculum construction, hard-negative mining and model selection for the
evaluated embedder. This includes target-derived inputs and any calibration
or decoder fit on the judging evidence. Keep overlapping descriptive results
out of candidate and reference decisions. Apply AM4 as stated in O20. This
judge uses directed commuting shares, and a later area-mix use would
require review under AM4. The wage exception is scoped to its own file.
[O20 read conditions][o20-read] · [R8.4][r8] · [AM4][am4]

An unseen-place claim would require a separate owner decision. Predefine
spatial blocks and buffer rules independent of the outcomes. Specify which
roles can repeat and how neighboring areas and cross-block pairs are handled.
For a claim about wholly unseen places, exclude held-out places in both
roles from training and calibration, including paths through neighboring
features or graph edges. Specify how to produce predictions for those places
under the same restrictions.
Keep the original eligible destination domain and remeasure coverage under
any split. The current proposal makes a claim for the covered panel.

Use absolute share error per cell. Average over the shared retained cells
for each origin, then average the origin means equally. For each model
`m`, with score set `S(o)` for origin `o` and contributing origins `O`:

```text
L_m = mean_{o in O} [ mean_{d in S(o)} |p_m(o,d) - r5_share(o,d)| ]
Delta = L_ref - L_candidate
```

Report both losses and the paired improvement in percentage points. This
weighting gives a one-cell origin the same influence as an origin with many
retained destinations. A pooled cell mean would weight each origin by its
retained cell count.

For uncertainty, hold the maps, score cells, thresholds and predictions
fixed. Join the original r5 share estimate for each of the 80 replicates to
the same product and statistic keys, once per replicate. Recompute both
losses and their difference `Delta_r` on the full fixed score set using
the same replicate index for every cell across all origins. Use the r5
variance factor `4/80` on the sum of squared deviations of `Delta_r`
from the full-sample `Delta`. Retain finite signed replicate estimates at
stored precision. This proposed joint replicate calculation preserves the
published sampling dependence across cell shares and gives a working
sampling SE conditional on the fixed panel. It omits mapping uncertainty,
artifact uncertainty and selection of the retained panel. Absolute error
can be nonsmooth at ties, so the proposed normal interval is approximate.

Propose a two-sided interval `Delta ± 1.96 * SE` and a zero improvement
margin. Call the candidate better on this panel if the full interval is
above zero, the reference better if the full interval is below zero, and
the result inconclusive otherwise. If any required replicate is
undefined, report the point contrast and unavailable interval with its
reason, and treat the result as inconclusive. Missing required member
bytes or malformed replicate keys stop the read. Avoid dropping cells
or replicates to obtain an interval. The decision applies to this frozen, judge-only comparison.
[ACS replicate rule and undefined estimates][target-estimation] · [O20 read conditions][o20-read]

## Owner review and decision homes

| Owner decision requested | Home in this spec |
| --- | --- |
| Approve the specific artifact, endpoint mapping, directed predictor and calibration provenance. If only a county artifact is available, decide whether a bridge merits a separate proposal. | [Artifact, endpoint map and prediction](#artifact-endpoint-map-and-prediction) |
| Approve the reference, common eligible destination frame and denominator compatibility evidence. | [Artifact, endpoint map and prediction](#artifact-endpoint-map-and-prediction) and [Original denominator](#original-denominator) |
| Approve or revise the origin and cell coverage minima and full-denominator coverage gate. | [Authenticated evidence and coverage](#authenticated-evidence-and-coverage) |
| Approve the sealed panel, loss, equal-origin aggregation, conditional uncertainty and comparison rule, including the improvement margin. | [Score, uncertainty and decision rule](#score-uncertainty-and-decision-rule) |

The approved artifact and predictor receipts, reference sources and
calibration records, frame and mapping receipts, authenticated member list,
and owner-recorded method decisions are prerequisites to the consumer's
admitting commit. The upstream protocol retains the family assignment,
evidence pins, authorized role and opening conditions. Stage 28 retains the
eligibility decision. After approval and admission, log the opening with
the spec and bundle IDs, verified member and predictor digests, frozen rules
and coverage disposition. A later implementation should demonstrate the
typed joins, denominator behavior, missing cells, shared coverage, equal
origin weights and paired replicate calculation on fixtures before a real
read. Report those fixture results as software checks and report only
approved aggregate judging results with their coverage and limitations.
[O20 decision homes][o20-owner] · [O20 opening conditions][o20-read]

[adr]: ../adr/0001-keep-embedding-spaces-separate-by-domain.md
[county]: https://github.com/lowmason/labor-market-embeddings/blob/832b0312c69fc3f83f0a3a3c33e997b9558d7a49/specs/geography/geography-relatedness-review-chatgpt.md?plain=1#L191
[scope]: ../../README.md
[o20-owner]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/evaluation-protocol-acs-targets.md#owner-review-and-decision-homes
[o20-flow]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/evaluation-protocol-acs-targets.md#commuting-and-restricted-secondary-migration
[o20-read]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/evaluation-protocol-acs-targets.md#read-conditions-for-all-four-families
[target-family]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/acs-targets.md#family-definitions-and-measures
[target-units]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/acs-targets.md#unit-and-target-metadata
[target-estimation]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/acs-targets.md#shared-estimation
[contract]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/src/embedding_data/acs_target_contract.py
[stage28-decision]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/naics-evaluation-data-stage-28-findings.md#1-decision
[stage28-rule]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/naics-evaluation-data-stage-28-findings.md#2-rule-and-constants
[stage28-inputs]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/naics-evaluation-data-stage-28-findings.md#3-inputs
[stage28-floor]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/naics-evaluation-data-stage-28-findings.md#55-coverage-at-a-floor-of-32
[r8]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/embedding-evaluation-data-spec.md#r8--licensing-disclosure-and-leakage
[am4]: https://github.com/lowmason/embedding-data/blob/03def79cda114d4a661083e91286e8a1ef7e1192/specs/evaluation-protocol.md#section-4-2023-ita-area-mix
