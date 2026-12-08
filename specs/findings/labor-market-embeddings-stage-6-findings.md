# Stage 6 shared-employer judge findings and Stage 7 handoff

**Disposition: pending.** Stage 6 reconciled the published ITA counts and implemented and tested the qualification procedure with authored fixtures. The documentary replay produced no operational scores. There were zero protected openings, zero request dispatches and zero fitted arms. Judge qualification, independent employer replication and Stage 7 comparison remain pending.

The owner approved the Plan 20 qualification defaults on December 8, 2026 (D1). The same day the owner approved delegated execution from spec revision `319f162` through the Stage 6 checkpoint (D2). The successor practical margin requires a separate decision informed by admitted evidence.

## Documentary reconciliation

The target is recovery of shared-employer links in the observed portfolios of program-selected OSHA ITA filing employers with eligible six-digit native NAICS 2022 records and usable unreconstructed EINs, filing years 2023–2025. Filing rules can overrepresent designated industries. Self-reported industry codes are unvalidated. The native-code restriction excluded 333,721 of 798,908 records (41.8%) in 2024–2025. Portfolios can be partial and shared-employer counts understated. EINs identify tax-filing entities, so links across EINs within a firm are missed. These conditions limit any published score to this observed relation. [Producer protocol][producer] · [Stage 3 evidence][roles]

| Documentary measure | Count and denominator |
| --- | --- |
| Official NAICS 2022 leaf universe | 1,012 detailed industries |
| Industries in the published marginals | 991 of 1,012 (97.92%) |
| Positive-gain anchors in published target rows | 909 of 991 marginal industries (91.73%), or 909 of 1,012 official leaves (89.82%) |
| Published positive cells and pairs | 39,152 directed cells reconcile to 19,576 unordered pairs |
| Eligible population | 155,436 distinct EINs with an eligible record across the filing window |
| Pairs crossing historical anchor parts | 9,842 of 19,576 unordered published pairs (50.28%) |
| Pairs with both ends historically sealed | 5,159 of 19,576 unordered published pairs (26.35%) |

The historical pair counts describe the predecessor validation/sealed split at `2b2029c`, measured November 23, 2026. An anchor split can still expose the same unordered relation through its reverse direction. The successor needs its own exposure inventory and counts on its frozen eligible frame. Member checks, admitted leaf-key identity, eligible partner coverage overall and by sector, sector counts and padded-EIN sensitivity remain pending. [Producer contract][producer] · [Stage 3 dispositions][roles]

| Release identity | Documentary pin |
| --- | --- |
| Release | `stage10_ita_establishment_20261116_r1` |
| Producer contract | `b89845901213961908c161349b8f0edcedf69e4c` |
| `outputs.json` | `e19b0d58f61f106c3994aa6fe51f4fb71244188145dd90f8cccaa8dc8a8b09df` |
| `ita_co_ownership.parquet` | `ef823b0c5134556f6d522a45578202b645b2296f26e3e4ab76282bf37cde564a` |
| `co_ownership_marginals.parquet` | `7b4a832573ddf3f737f4146e04580dba325dffbb62259ea864ef038c7661e893` |

The common basis counts each EIN once per pooled industry marginal `n(a)`, once in `m(a)` when present alongside another eligible industry in a filing year, and once for `J(a,b)` when both industries occur in the same EIN and year at least once. The producer share is `J(a,b)/n(a)`. The predecessor continuity gain is `J(a,b)/m(b)`. Published positives require `J ≥ 1`. An employer-year rebuild requires separate owner approval, CO6 and a matching population, total, counts and marginals. Preserve unreconstructed EINs in the headline.

An admitted frame must establish exact six-digit keys, compatible counts and marginals, unique directed cells, reciprocal counts, no self-pairs and valid count bounds. Record separate denominators for official leaves, marginal coverage, positive-gain anchors and eligible and observable partners, with sector results where authorized. Distinguish observed positives, certified observable zeros, suppressed and out-of-scope cells. Restricted projections require a producer attestation for reverse cells and marginal checks outside visible keys. Freeze an authenticated candidate-frame and eligibility digest, with prior exposure and mirror policy, before scoring. That digest is pending.

## Development, confirmation and inference

**Historical diagnostic pending.** A producer grant for the historical validation projection and independently pinned D9 table and provenance are required to replay tree, frozen text cosine and centered frozen text cosine on historical eligible candidates. The historical lane uses tie-aware nDCG@10, with nDCG@20, AUC, sector coverage and conditional paired anchor uncertainty as diagnostics. Its margin is 5% of the selected validation headline. The historical G6 assignment belongs to the predecessor. Public codebook parity checked all 1,024,144 ordered tree distances and identified 497 validation leaves before marginal coverage restriction. On 200 authored arrays the pinned predecessor scoring arithmetic agreed at both cutoffs. These are implementation checks. [Predecessor protocol][historical]

**Successor selection pending.** Freeze the admitted population, basis, eligibility, anchors, employer groups, candidate sets, mirrors, five ranking references and finite grid before scores. On binary, continuity and successor gain views, compare the tree, text cosine, centered text cosine, popularity and tree-text rankings on matched eligible cells and anchors with positive ideal gain. Use equal-weight mean tie-aware nDCG@10. For an observable cell with stable `E > 0` from the portfolio null, successor gain is `max(0, (J + shrink)/(E + shrink) - 1)` at `J ≥ min_j` and zero below `min_j`. An observable cell with stable `J = E = 0` has zero gain. Positive `J` with zero or unresolved `E` is unavailable at every cutoff. Screen the six combinations of `min_j ∈ {1, 2, 3}` and `shrink ∈ {2, 5}` in two EIN-disjoint selection groups. On common observable support, use the union of links with positive gain in either group as the denominator. Count links in that union with `J ≥ 1` in both groups as the numerator. A zero denominator leaves recurrence unresolved. Rank passing settings by recurrence, then minimum positive-anchor coverage across groups, lower support cutoff and larger shrinkage. Rebuild the winning gain on pooled selection clusters and select the best pooled simple reference in the frozen order above. The winning rule, support cutoff and reference are pending, and must freeze with the criterion and receipt before confirmation.

The null preserves per-EIN and per-code year-mask degrees, unique EIN-code edges and the distinct-EIN marginals. In addition to collision rejects, proposals swapping edges with differing same-year multi-industry eligibility are rejected so `m` stays fixed. This can restrict the reachable component and reduce acceptance and mixing. Count those rejections in the budget. The defaults use four chains, 20 burn proposals per edge, 32 retained states at intervals of five proposals per edge and a doubled burn/spacing diagnostic. They require at least 1% acceptance per nonstructurally immobile chain and stability for at least 95% of observed positive pairs. An expectation is stable when the two budgets differ by at most the larger of 0.5 EIN and 10% of the doubled-budget expectation. Finite checks and fixture runs leave custodian-scale runtime, memory and feasible precision pending. [Pinned recipe][config]

**Independent confirmation pending.** The approved defaults require at least 60% positive-anchor coverage, 80% observable-partner share, 50% recurrence among selection-support positive links on common observable support, passed null diagnostics and at least 100 effective supporting EINs. Count a link as recurrent when confirmation `J ≥ 1`. Obtain evidence of separately committed selection, confirmation and sealed employer groups, with all years of each EIN grouped together. Record linkage denominators for mapped, partial, ambiguous and unattributed records, breadth and concentration of support, singleton loss and the sensitivity to employers above the pooled selection EINs’ nearest-rank 99th percentile of maximum annual breadth. Report support and score losses on matched frames and recompute ideals when restricting candidate sets. Distinct anchor labels cannot establish employer disjointness.

Resample whole EIN clusters with all years together and rebuild counts, null gains and tie-aware scores per paired draw. Keep fixed arms on the common eligible frame. The full default is 1,999 draws with a 2.5th–97.5th percentile paired interval. Mark draws retaining less than 80% of eligible positive-ideal anchor support invalid and require the invalid fraction to be at most 5%. Report paired counts, effective support, invalid frequency and full and 75% precision sensitivity. Confirmation requires a positive paired point advantage for the frozen reference against frozen selection popularity. Use tree as the comparator when popularity won selection. Also require a paired 95% interval half-width of at most 0.03 for the full design. The Stage 7 owner decision binds the admitted precision result before any candidate score. For qualification, the full interval’s largest deviation from the point estimate must be at most the owner-approved absolute margin in nDCG@10 units. The margin remains pending. [Pinned recipe][config]

## Evidence and owner actions

| Claim or use | Status and requirement |
| --- | --- |
| P-RECORDS-AGG | Documentary reconciliation complete. Authority covers published summaries. |
| P-JUDGE-DEV | Pending purpose-specific producer authorization for historical validation replay and separately for successor development selection, with release, exact consumer revision, split, permitted eligible keys, disclosure schema and projection, manifest and member hashes. Obtain D9 pins and reference use authority for the historical lane. |
| P-RECORDS-SUPPORT | Pending CO6 counts-only producer authority and supported linkage denominators on the matching basis, with distinct count and grouping attestations, certified zeros and visibility flags, official universe digest and exact mirror and marginal checks. |
| P-RECORDS-EMPLOYER | Pending separate purpose-specific selection and confirmation receipts with authenticated group commitments, disjointness, support, concentration, common-frame contrasts, recurrence and uncertainty. Require a feasible custodian commitment to score future frozen arms in the same paired draws, or a documented producer route to the required scoped records. Stage 7 requires operational clearance for the selected route. |
| P-JUDGE-SEALED | Unopened for the successor and held for Stage 7. Obtain separate successor admission, prior-exposure clearance, exact manifest and member pins and a complete comparison freeze before one logged opening. |

The checked-in live registry is empty. Operational use of any admitted purpose requires independent custodian review of substantive attestations, authorized exact-revision scope and output policy, and separately reviewed operator enrollment and reducer. The enrollment binds authority and verifier, official universe, source manifest and members, release, fields and keys, purpose and partition, and private receipt and freeze commitments. The owner must authorize a named recipient and private channel before dispatching any producer request. [Operator protocol and request drafts][operator]

## Stage 7 handoff

Carry the documentary release and member pins above. A usable freeze still needs the authenticated candidate-frame and eligibility digest, successor split and exposure record, admitted population and basis, selected gain and support cutoff, frozen simple reference and rankings, approved absolute margin, supported paired uncertainty and authorized inference route. After freezing the complete comparison and clearing the sealed gate, reserve one exclusive logged opening for the exact release and freeze. Report the number of relevant unordered pairs crossing the frozen parts over all relevant eligible unordered pairs. Recompute the both-ends-sealed sensitivity with restricted anchors and candidates and a new ideal. Compare fixed arms on matched support. Advance a challenger only if the lower paired 95% bound is strictly above the frozen absolute margin.

Stage 7 fitting additionally requires a separate Stage 3 independent fitting assignment, pinned release, geographic support, suppression and direct employer-overlap evidence or an authorized defensible bound and sensitivity. County Business Patterns awaits qualification. ITA area mix requires an R8.4 amendment and successor assignment. AM4 excludes ACS workplace area mix as judge for an ITA-area-mix-trained model. Keep co-ownership and evidence of the same relation outside fitting, curricula and hard-negative mining. Without a qualifying independent assignment and its admitted support and overlap evidence, Stage 7 remains a no-fit design. A fitted comparison needs both independent fitting authorization and a qualified frozen judge. [Stage 3 shared-employer dispositions][roles]

## Verification

Two fresh locked public replays were byte-identical to each other and to the retained public replay. Pinned source documents support the counts. All three public receipts had SHA-256 `23bdc4aa49ff32274e20309a86e9fe9dcd49dc48d69455607385d7761d2eef2a`. Both existing checkouts matched their entry HEAD, status, staged and unstaged diffs and all ten preservation hashes.

The 118-test relatedness suite exercises panel identity and support, reciprocal counts and hidden-marginal attestations, matched eligibility and ties, scoring, whole-EIN arithmetic, null stability and uncertainty, independent selection and confirmation, digest and partition refusal, protected-input authentication and bounded aggregate publication. Independent mutation checks caught 29/29 for panel and public reconciliation, 22/22 for scoring, 19/19 for employer inference, 29/29 for qualification and 20/20 for admission and CLI. Authenticated opening tests used authored fixtures only. The locked full suite reported 1,526 passed and 35 skipped in 171.31 seconds. The documentation checkpoint passed `git diff --check`. [Public replay config and defaults][config]

[producer]: https://github.com/lowmason/embedding-data/blob/b89845901213961908c161349b8f0edcedf69e4c/specs/evaluation-protocol.md#section-3-ita-co-ownership
[historical]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/completed/relatedness-artifact.md#44-scoring
[roles]: labor-market-embeddings-stage-3-findings.md#shared-employer-dispositions
[operator]: ../industry/stage-6-shared-employer-protocol.md
[config]: ../../config/shared_employer_2022.json
