# Stage 4 design for the NAICS owner-text benchmark and retrieval references

**Status · December 8, 2026.** Complete. The owner-approved design was implemented by Plan 18. The two protected benchmark claims remain pending. [Industry requirements][industry] · [Stage 3 findings][assignments] · [Roadmap][roadmap]

## Purpose

Measure what exhaustive retrieval can put in front of a coder working from one establishment’s description of its principal activity. Establish a documented development benchmark, score four references on the same cases and give Stage 5 a frozen comparison rule for testing adaptation and reranking. The study has two outcomes: agreement with filed NAICS codes for historical continuity, and coverage of independently adjudicated acceptable codes for the coding workflow.

The predecessor’s char-trigram reference led at Hit@1 on 8,508 noncopied ITA validation pairs (36.06% versus 33.77%), while the five-seed, 16-dimensional dense reference led at Hit@10 (66.60% versus 55.49%). On 3,768 distinct phrasings the lexical reference led at MRR. The ITA filings are from a program-selected population, and their labels are self-reported. The historical read established neither an acceptable-code score nor a practical margin for this successor. [Predecessor results][history]

## Approaches

| Approach | Trade-off |
| --- | --- |
| Prepare references and both benchmark tracks in parallel | Work starts on eligible public inputs, fixtures and published aggregates. Each development read proceeds when its own admission and prerequisites clear. A delayed track leaves its own claim pending. |
| Qualify the adjudicated benchmark first | Settle the coder packet, judgment process and sample support before building references. Reference work would depend on producer and coder availability. |

The owner chose the parallel approach on December 8, 2026. Stage 4 covers the matched reference study and development benchmark. Adaptation, reranking, deployment, corpus release and sealed openings fall outside its scope.

## Work available before admission

- Reconcile the predecessor’s published release and partition pins, label and exact-copy policies, counts and scores for pair, copied and phrase-balanced reports. Account for the 125,616 validation pairs, including 117,108 exact copies and 8,508 other pairs with 3,768 distinct normalized phrasings. Reproduce the published figures from the pinned aggregate record where it contains the necessary inputs, using the published precision. Label any figures available only as reported aggregates and identify what a row-level replication would require. [Historical source and scores][history]
- Build a candidate manifest and four scorers from the permitted codebook evidence. Draft the filed-code projection, the adjudication and sampling protocol, the decision rule and the opening checklist. Exercise the full ranking and scorecard on eligible public inputs and fixtures with known outcomes. Fixture results verify the workflow and carry no owner-text performance claim.
- Request the separate development admissions and dependence or linkage receipts from the producer. Record the pending permission, responsible party and claim affected for any unavailable item. Stage 3 grants permission for reference preparation under R-CODEBOOK-REF. [Retrieval dispositions][assignments]

## Exact-search references

Rank all 1,012 six-digit national NAICS 2022 leaves for every scorable query, with one ordering per arm. Give the four arms the same eligible text fields and candidate keys. Keep titles, definitions, illustrative examples and individually authorized examples/training index entries identifiable by field and source locator. Preserve the source and destination of directional exclusions. Apply any use of those exclusions consistently at the field level, with the same interpretation of support for the destination and exclusion from the source. Reserved Census validation and test phrases and reserved write-ins stay outside the candidate fields. A new Census diagnostic needs its own admission. [Reference requirements][industry] · [Codebook dispositions][assignments]

The four arms are exact word BM25, exact character n-gram retrieval, exhaustive similarity with full-width frozen text vectors, and lexical–dense rank fusion. Freeze the field transformations, tokenization, field aggregation, dense checkpoint and pooling, normalization, similarity, fusion inputs and weights, and a deterministic tie rule. Use the same available query description in each arm. Record truncation, missing fields and fallback handling. Report runtime and ranking latency with batch size and hardware. The planner selects these implementation details under a common fixture and public-input preflight, with the configuration fixed before the affected protected read. Existing NAICS readers and the pinned frozen encoder loader are reuse candidates if they preserve the authorized field lineage and reference contract.

## Filed-code development track

Obtain R-FILED-DEV for the exact successor release, projection, validation partition, eligible labels and copy policy. Preserve native NAICS 2022 label provenance, conflict flags and fallback or other eligibility flags. The historical headline used eligible native 2023–2025 codes and representative text that could come from earlier filings. Treat an observed filed code set as filed agreement. Preserve the historical normalized exact-copy split and report near-copies separately where the admitted dependence evidence supports that distinction. Record shared employers, templates and time coverage, including missing linkage. Authenticate the manifest and both member files and log the authorized read. [Stage 3 ITA evidence and admission][assignments]

On common eligible cases, compare the four references using MRR, Hit@1, Hit@5, Hit@10 and the chosen workload depths, with hierarchy error and the historical phrase-balanced view. Keep pair-weighted historical comparability distinct from any record-weighted view supported by the admitted projection. Report counts, code and stratum coverage, and changes in population or scoring relative to the predecessor. If admission remains pending, report the documentary reconciliation and leave successor filed-code scores and row-level replication pending.

## Adjudicated development track

Define the target frame within the authorized establishment-description population. Sample with recorded inclusion probabilities. Oversample rare leaves, near-copies or potentially ambiguous descriptions where the custodian can construct those strata and the resulting weights support the target estimate. Retain realized coverage, nonresponse or unusable-packet counts, and the eligible population denominator. Use employer and near-duplicate or template grouping and a time partition where the evidence supports them. Keep uncertain and unmatched linkage visible and report the dependence structure actually used. Confirm the target workload and minimum useful gain with the owner before finalizing or drawing a sample intended to resolve that gain. An independently authorized descriptive feasibility sample can estimate inputs for that design.

Use a custodian to draw and link cases under R-ADJ-SAMPLE and R-ADJ-LINK as applicable. The primary packet contains a study case ID and the admitted description, with the codebook as a common reference. Withhold filed codes, model rankings, partition and stratum labels, and employer identifiers. Use only the description as the scorer query. The primary judgment concerns what a coder can defend from the same description. If the producer admits additional activity context, record its availability and capture a secondary context-assisted judgment after freezing the description-only judgments. Report changes in supported resolution separately.

Under R-ADJ-JUDGMENTS, have two coders judge cases independently. Each marks one or more defensible leaves, the most specific defensible ancestor when leaf coding is unsupported, or insufficient information. Resolve disagreements through a designated adjudicator using the same permitted evidence and freeze the reconciled labels, rubric revision, disagreement record and digest before scoring. Keep original opinions available within the permitted retention scope. Use R-ADJ-DEV for development scoring and calibration. Any disclosure requires the approved R-ADJ-PUBLISH scope. A paired filed/adjudicated view requires separately authorized linkage and the appropriate filed-code role. Report the resulting common-case denominator and differences from the full adjudicated sample. [Adjudication dispositions][assignments]

## Scorecard and Stage 5 comparison rule

Use common eligible query keys and identical outcomes for paired scorer comparisons. Preserve both label standards as independently named scorecards. At each recorded depth and for the workload chosen by the owner, report:

- Among cases with acceptable leaves, whether any acceptable leaf is present at the reranker input depth and at the display depth, best-acceptable reciprocal rank, and hierarchy error for ranked suggestions. Report candidate misses as failures in end-to-end leaf coverage, including misses on referred leaf-resolvable cases.
- Across all adjudicated cases, the shares with acceptable leaves, ancestor-only judgments and insufficient information. Report broader-code agreement for ancestor-only cases at the supported hierarchy level, and referral or clarification outcomes by judgment type. Give the case denominator for every rate. Retain unsupported leaf suggestions on ancestor-only and insufficient cases in the accepted-case error calculation.
- At the calibrated operating point, the fraction accepted for a leaf shortlist, accepted-case error (an accepted case lacks an acceptable displayed leaf), and referrals per 100 eligible cases. Compare scorer quality at a common referral workload, with the realized rate and any tie-related deviation reported. Calibrate only on authorized development data and record the calibration subset separately from any cases used to estimate the operating point’s performance.
- Phrase-balanced estimates and record- or population-weighted estimates where the available weights justify them. Show copy strata, rare leaves, cases with leaves unseen in the permitted development or calibration groups where applicable, and employer/template/time exposure. Report effective clusters and paired intervals that preserve the available dependence and sampling design. Where grouping, weights or disclosure are limited, identify which intervals or population and subgroup claims are supportable.

**Proposed operating rule for owner review.** Make the primary Stage 5 effect the absolute percentage-point gain in end-to-end acceptable-leaf coverage at the display depth, among cases with an acceptable leaf, at a fixed referral workload. Credit a hit only when a shortlist is displayed and contains an acceptable leaf. Use accepted-case error as a guardrail and first-stage coverage as the diagnostic for omissions before reranking. Use the strongest eligible Stage 4 reference under this workload and guardrail as the comparator, selected on admitted development evidence with a deterministic tie rule. Filed-code results are a separate historical and diagnostic comparison.

The study owner sets the display depth, reranker input depth, referral workload, minimum useful gain and tolerated accepted-case error before the affected comparison. Record these decisions and use prospective paired precision or power at the effective cluster count to determine whether the study can resolve the margin. Freeze the comparator, metrics, weighting, interval and model-selection rules before the Stage 5 comparison. On an authorized evaluation, advance only if the paired interval clears the agreed practical gain and the error and workload guardrails hold. Keep the reference as the default where evidence shows no advancement, and label uncertainty that spans the practical margin as inconclusive. A missing owner decision, admissible panel, suitable reference or adequate precision leaves the corresponding advancement claim pending. Document the evidence or decision needed to resolve it.

## Freeze, verification and exit

Before any protected read, record the producer’s named consumer, admitting revision, release, role, partition, eligible keys or frozen sampling rule at the appropriate gate, permitted projection and aggregate outputs. Authenticate applicable manifest and member hashes, and freeze the candidate manifest, scorer identities, score and tie rules, strata, thresholds, uncertainty and output terms for that read. Log date, operator, purpose, release, partition, pins, code or run ID, keys or key digest and output locations. A missing pin, mismatch or absent permission holds the affected read. Store protected text, row-level judgments, group identities and links within the admitted scope. Protected observations are excluded from fit data, generation seeds, curricula and hard-negative mining. [Opening controls][assignments]

1. Verify the candidate manifest has exactly 1,012 unique eligible leaves, correct field permissions and provenance, and directional exclusions with traceable endpoints. Check that all arms rank the same complete universe and replay ties consistently.
2. Reconcile published counts and scores. Exercise the scoring and preflight on fixtures covering multiple acceptable leaves, misses at each depth, ancestor-only and insufficient outcomes, referral and weighting, and rejection of unauthorized or mismatched inputs.
3. Record both tracks in `specs/findings/labor-market-embeddings-stage-4-findings.md`. For each cleared track, publish the permitted sample and coverage description, paired reference scores, uncertainty, and run and provenance summary. For any pending track, report what preflight established and state the missing admission, evidence, precision or owner decision and the exact claim that stays pending.
4. Hand Stage 5 the candidate and scorer manifests, the benchmark and scoring contract, applicable development evidence and the frozen comparison rule. If freeze inputs remain pending, hand over the proposed rule and list each unresolved item. Stage 5 advancement depends on those gates. Stage 4 exit records whether its reference work and each benchmark comparison are ready, measured, inconclusive or pending.

## Rollout note

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 4

Prepare the reference and benchmark workspaces together. Each protected development track can run once its own admissions and preread freeze clear. Stage 5 consumes the matched references and comparison rule and requires the applicable fitting and judging assignments. Any later sealed read requires separate admission, a pre-opening freeze and a logged opening. Stage 6 can proceed on its own source decisions.

[industry]: ../industry/industry-spec.md#requirements
[assignments]: ../findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions
[roadmap]: ../labor-market-embeddings-roadmap.md#industry-stages
[history]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
