# Observed ACS staffing relatedness

**Status** The owner approved the consumer design on 2026-12-01. The
independent fit evidence, frozen fitted releases and mapping, and upstream
admission are pending. O20 assigns this staffing consumer at embedding-data
`03def79cda114d4a661083e91286e8a1ef7e1192`.

## Question and panel

For a fixed observed industry, can a frozen industry embedding and a staffing
readout order two observed occupations by their shares of employment more
accurately than a frozen reference? The result concerns ordering within the
screened 2023–2024 staffing panel. The comparisons use
[separate embedding spaces by domain](adr/0001-keep-embedding-spaces-separate-by-domain.md).
Ranking industries for an occupation or comparing industry staffing profiles
would require another owner decision and evidence for that relation.

Use r5 product
`52407c90b0462ad4ea53b53139303d9c13837cfc2402fc763787ae8e7b7bdf79`,
family `staffing_pattern`, dimension `industry_occupation`, view `observed`,
policy `strict`, universe `civilian_employed`, pooled years 2023 and 2024,
measure `forward_share`. The published denominator for each share includes
all eligible workers with an observed occupation in that industry under the
upstream definition. Keep that denominator and `size_gate_pending` when
screening and mapping. A retained share is defined and positive, has
`n_unweighted ≥ 1`, and has a positive replicate SE with `se / value ≤ 0.30`
at stored precision. Omitted cells stay missing. The Stage 28 histogram has
**255 of 257 industries (99.22%)** with two or more retained occupations.
That is pre-mapping coverage. Final usable coverage is unknown.

## Artifact and reference

**Candidate.** Use D9 with an explicit industry-conditioned readout. Start from
naics-embedder's D9 industry-only MiniLM text table, the unreduced 384-dimensional
NAICS 2022 vectors in `checkpoints/plan9_exit/text_only.parquet` with SHA-256
`f4fb4f574f880c940ee8cf44c7f86615638e59f113b527d0b86973cd45ba32ff`.
A candidate readout takes the mapped industry vector and returns one finite score
per supported typed ACS occupation. The readout is regularized and
linear, with a scalar output for each occupation. Higher scores
predict larger shares within that industry. D9 supplies industry features.
The readout supplies the directional staffing prediction. Any use of occupation
vectors would require the owner to approve a different readout whose vector
operations respect the occupation space.

An occupation retrieval artifact queried with a fixed industry description could
also yield a directional ranking. Its query and label mapping would need to
support the same observed industry and occupation identities, and its score
would primarily start from text relevance. The D9 approach gives the staffing
comparison a single explicit industry representation and a readout fitted to
the intended relation. Direct cross-domain vector similarity is ruled out by
the ADR.

**Reference.** Use a matched industry-identifier readout with one-hot
indicators over the same mapped NAICS nodes in place of D9 vectors. Use the same
independently permitted training evidence, outcome, objective, mapping, and
development and tuning budget in both arms. The reference can learn
industry-specific rankings, and the comparison measures the incremental value
of D9 under the specified readouts. Require documented fit support for the industry and the occupation
under the common development rules. A cold-start fallback would require
its own owner-approved rule and coverage report. Freeze the exact fitted
arms, scores or scoring procedures, and provenance.

The committed artifact records identify D9. The reviewed records supply no
compatible frozen staffing readout, matched reference, or approved independent
fit source. These are dependencies for admission. Record
the exact source, vintage, evidence permissions, independence from the judging
cells and their derivatives, and any feature, calibration, or tuning inputs.
Give the readout, reference, mapping and any fitted components immutable
identities. If any of these are unavailable, keep the panel sealed.

## Typed mappings and eligible industries

Freeze a versioned mapping keyed by `(unit_type, unit)` in both roles
using independently permitted category identities and crosswalks.
Map `acs_industry_category` to the D9 NAICS identifier for the verified
equivalent industry. Map `acs_occupation_category` to the corresponding
output identity for both readouts, including any crosswalk from independent
development labels. Record source scheme, vintage, provenance, matched
identifier, and disposition. Use an unambiguous verified mapping. A parent node qualifies only when
independent evidence establishes category equivalence. A common ancestor
or code prefix alone is insufficient. Record and
exclude unresolved and one-to-many cases by default, and record and exclude
identity collisions that collapse distinct observed labels to one prediction
identity. Any aggregation of mappings requires its own frozen rule and
owner review. The judge checks the frozen crosswalk against the r5 unit
registry. Unlisted identities stay unresolved during the opening. A conflict
with a declared identity is an integrity failure.

Count the waterfall from all 257 published industries, including the two with
fewer than two screened occupations. Report the number with at least two
retained occupations before mapping, the number with at least two mapped and
scoreable alternatives on common candidate/reference support, and the number
with at least one usable unequal-share pair. Report counts and reasons for
mapping, unsupported-score and share-tie exclusions, plus pair counts and
candidate and reference score ties. A score expected on declared support must
be finite. An unexpected missing or nonfinite score is a run integrity failure.
The final coverage is the last industry count divided by **257**. The decision
floor is **90% final coverage (at least 232 industries)**. This is a
consumer coverage gate for at least one usable pair, distinct from the adopted
Stage 28 coverage requirement for at least one retained alternative.

## Sealed judge, score and decision

**Split.** Use one sealed judging panel. Candidate, reference, mapping and rule
development use independently permitted evidence. If a split is proposed later,
approve its unit and membership before opening, account for occupations shared
across industries, and specify exactly what each part may reveal. An
industry-level split keeps an industry's pairs together but can reuse occupations
across parts. Any proposed selection role requires the separate upstream R8.4
decision.

**Point score.** For each industry, use every unordered pair of distinct
retained occupations on common mapped support, once. Orient each pair by a
stable ordering of its typed keys. Exclude exact stored-share ties for both
arms. For each remaining pair, award 1 for an ordering that agrees with the
published shares, 0 for a reversal and 0.5 for an exact score tie. Average
within each industry, then average those means with equal industry weights.
An eligible industry contributes one mean even when it yields only one pair.
Report each arm's mean and their paired difference, candidate minus reference,
on the same pairs and industries. Pair or employment weighting would give
industries with more usable pairs or workers more influence.

**Uncertainty.** Keep the full-sample pair set, scores, and weights fixed.
Use the two pooled shares with the same numbered replicate to recompute each
observed ordering. A replicate share tie contributes 0.5 to both arms.
Recompute the paired difference for each of the 80 replicates. Report the
Stage 9 replicate dispersion formula applied to the difference,
`sqrt((4 / 80) × Σᵣ(Δᵣ − Δ)²)`, plus the replicate range and positive count.
These describe sampling stability for the ordering score conditional on the
frozen screen and mappings. Classification
and allocation uncertainty require separate evidence. Pairs share cells and
industries can share occupations, so use the coordinated ACS replicates across
the panel. An incomplete or undefined required replicate blocks a decision.
The replicate stability rule carries no nominal confidence level.

**Decision.** Require an improvement of at least 0.02 in the paired mean
concordance and a positive difference in all 80 supplied replicates, with
the final coverage floor met. If any condition fails, report the reason and
withhold a positive staffing decision.

## Opening conditions and authenticated evidence

Apply all four common read conditions in O20. The shared protocol must contain
an approved staffing entry naming this exact judge-only use, the selected
members, the approved consumer and its admitting commit. Before a real opening,
freeze the candidate, reference, mapping and rules, and log the opening with
the identities and evidence pins. Fixture results are software checks.
Keep descriptive results from overlapping cells out of candidate and reference
decisions. Cite IPUMS USA when reporting ACS evidence.

Use `stage9_acs_targets_20261126_r5` under `derived/acs/targets/` in the
designated data root. Match the detached SHA-256 of `outputs.json` before
trusting the inventory. Check the authenticated size and SHA-256 of every
member used, plus each O20 pin when available, before reading that member.
A mismatch stops the read. Amend the evidence entry before changing the run or
adding a scoring member. Use these member roles at an authorized opening.

| Member | Role | SHA-256 source |
| --- | --- | --- |
| `outputs.json` | Detached inventory pin | `674b8ab76a231d3c7751a7828df7554be5d3d62368b0b9e4ad37486db9484c26` |
| `report.json` | Confirm the published product roster and denominator | `28be9855a917167e9ef0a7b57f98ac042f3850e327f3645c3398e31a17bb588e` |
| `targets_observed.parquet` | Select the exact product, apply the adopted cell screen and obtain the point shares | `172dbb991f8d83c4133a218ea1e70d70864d72c0f9fc0ee99f7e69495869ba14` |
| `target_support.parquet` | Match defined pooled cell support (`component_year = 0`) by full statistic key for the screen and support audit. Use this table for any further cell or denominator support evidence. | `765bec4eb6033ea1d04ba1eb69b5f0483ceae349355b9fc89fba12686d28dde4` |
| `target_units.parquet` | Check typed keys, source schemes, and mapping provenance | Authenticated inventory |
| `replicate_estimates.parquet` | Join the exact view and statistic keys and require replicate numbers 1 through 80 for both cells. Use the matched values for uncertainty on a pair contrast or the paired panel score. | Authenticated inventory |

The adopted direct screen satisfies the common count gate within the named scope.
Individual cell SEs screen the cells. Sampling precision for an ordering
or difference requires paired replicate evidence. R8.4 keeps targets and their derivatives out of training,
curriculum, hard-negative mining, model selection and decoder fitting. The wage
selection exception is specific to that file. AM4 continues to bar ACS workplace
area mix from judging an ITA-area-mix-trained artifact in either dimension,
code view or split. This panel measures staffing. A derived area-mix judge
would require separate review under AM4.

## Owner decisions and homes

The owner made these decisions in interactive review on 2026-12-01.

| Decision | Owner ruling | Home |
| --- | --- | --- |
| Candidate design | Carry D9 and the regularized industry-conditioned readout forward. Require the exact frozen readout and independently permitted fit evidence before admission. | Artifact and reference in this spec |
| Mapping and coverage | Use verified typed mappings and the common fit-support and ambiguity exclusions. Require at least one usable pair in 232 of all 257 published industries. | Typed mappings and eligible industries in this spec |
| Split | Use one sealed panel with no split. | Sealed judge, score and decision in this spec |
| Reference | Use the matched one-hot industry-identifier readout. | Artifact and reference in this spec |
| Score | Use all usable pairs on common support, exclude observed-share ties, give prediction ties half credit, and weight eligible industries equally. | Sealed judge, score and decision in this spec |
| Uncertainty and decision | Use matched ACS replicates. Require a gain of at least two percentage points, a positive paired difference in all 80 replicates, and the final coverage floor. | Sealed judge, score and decision in this spec |

The staffing entry in embedding-data's shared evaluation protocol owns the
judge-only admission, named evidence members and admitting consumer commit.
Stage 28 eligibility decisions remain in its dated finding. This design uses
committed aggregate evidence.

## Source record

- embedding-data `03def79cda114d4a661083e91286e8a1ef7e1192`,
  `specs/evaluation-protocol-acs-targets.md`, “Owner review and decision
  homes,” “Staffing pattern and workplace area mix,” and “Read conditions
  for all four families.” At the same revision, see `specs/acs-targets.md`,
  the Stage 28 finding `specs/naics-evaluation-data-stage-28-findings.md`, and
  `specs/findings/stage-28-acs-headline-eligibility-result.json`.
- naics-embedder `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`,
  `specs/findings/economic-decision.md` for the D9 path and pin, and
  `specs/completed/relatedness-artifact.md` §§4.1 and 4.4 for the staffing
  assignment and the D9 variant.
