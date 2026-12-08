# Stage 4 findings for the NAICS owner-text benchmark and retrieval references

**December 8, 2026.** Four matched references passed the public preflight over all 1,012 national NAICS 2022 leaves. The historical filed-code reconciliation is complete at the published aggregate level. Both successor development tracks await producer decisions. The owner approved the operating targets, and the Stage 5 comparator and advancement decision remain pending. [Stage 4 design][design] · [Stage 3 retrieval dispositions][assignments]

## Public codebook and references

The public preflight authenticated the structure, descriptions and coding-index workbooks and the pinned predecessor index-role inventory under R-CODEBOOK-REF. The manifest contains 2,125 hierarchy nodes, including 1,012 leaves, with 1,012 titles, 1,012 definitions and 2,015 illustrative examples. The coding index has 20,373 entries across 1,010 leaves. The references used 6,118 examples-role and 7,200 training-role entries. All 4,042 validation-role and 3,013 test-role entries were reserved, and the preflight recorded zero reserved entries used. Reserved Census write-ins remain outside the candidate fields and selection. The pinned descriptions workbook has 932 cross-reference headings without destination clauses. Fixtures verified directional endpoints where clauses supply them. The four scorers use exclusion clauses only as manifest audit metadata. [Pinned source and scorer configuration][config] · [Candidate manifest loader][candidates]

All four arms score the same title, definition, illustrative-example and eligible index fields. Each component averages the four field scores equally, with zero for an unavailable field. Each arm sorts by descending score and then ascending NAICS code. Null or blank descriptions are recorded as unscorable and produce no rankings. [Reference implementation][references]

| Arm ID | Frozen reference |
| --- | --- |
| `bm25` | Exact word BM25 on Unicode alphanumeric tokens, with `k1=1.2` and `b=0.75`. |
| `char_trigram` | Exact cosine of L2-normalized TF–IDF vectors for boundary-padded character trigrams within words. |
| `frozen_dense` | Exhaustive cosine in all 384 dimensions of `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, with a 256-token window and attention-mask mean pooling. |
| `fusion` | Equal-weight reciprocal-rank fusion of the three complete component rankings with an offset of 60. |

Two CLI runs at `6a26320` used separate output directories. Each ranked two authored queries and recorded one blank query as unscorable. All eight rankings contained the same 1,012 unique leaves, and all 8,096 ordered positions and query statuses replayed exactly. The runs used an arm64 CPU and a configured batch size of 64. The telemetry recorded 99 truncated candidate index fields and zero query truncations. Total wall times were 12.08 s and 11.80 s, with mean observed query latencies of 10.67 ms and 11.53 ms. These timings describe the public preflight. The retained preflight files are `artifacts/stage-4-owner-text/preflight/{first,second}/preflight.json` and the corresponding `runtime.log` files. [Preflight reproduction commands][preflight]

| Identity | SHA-256 |
| --- | --- |
| Candidate manifest | `4b956625e00dd6797437d20f8564395b9dc225638ad52e28ffca2b460501a9ed` |
| Reference set | `d0dad64630c3e2ebece21c1cd126f31c15fcc78d3af81ace71abd474cf1c8a2d` |
| Authored fixture | `f965e334fb9af861fbdc035d08fd9a794f14e3e1ed257597796d5ceeecc4828b` |
| Ordered rankings | `593beb5e2e6e61a7d5a61cfaf0df49de08bd34b30c86a6a10a341b35d0e51e70` |
| Preflight semantics | `cc672701ab062996604655f69ca92c461e7440725d2d2826590f80af08015226` |

## Historical filed-code reconciliation

The pinned predecessor validation totals reconcile to 125,616 pairs, comprising 117,108 exact copies and 8,508 headline pairs over 3,768 distinct normalized phrasings. The program-selected ITA population used eligible native NAICS 2022 employer-reported codes from 2023–2025 and representative wording that could come from earlier filings. The headline removed normalized exact title or index matches and included near-copies. Pair-weighted and phrase-balanced reports use different denominators. Averaging the five published dense-seed MRR values reproduces 0.4498 for the headline, 0.7223 for copies and 0.3862 for phrasings at the published precision. The other score cells and intervals are reported aggregates. A row-level replication requires successor authority, the pinned members and eligible keys, the historical scorer artifacts and enough information to recover their ranks. A new Census diagnostic requires its own development admission. [Historical source pins, scores and reconstruction requirements][history]

## Successor development tracks

The owner directed that both producer requests be kept ready for private routing. Neither request has been sent, and no successor admission, authenticated protected opening or operational scorecard exists for either track. The exact study identifier for admissions is `specs/industry-owner-text-retrieval-benchmark.md`. Each track can proceed under its own verified producer decision and study freeze. The operator contract binds the release and roles, eligible keys or draw rule, projection, manifest and member hashes, reference identities, scoring and uncertainty, and permitted outputs before a logged read. [Producer requests and operator contract][protocol]

| Track and owner | Evidence or decision awaited | Result pending |
| --- | --- | --- |
| **Filed-code agreement** · Filed-data producer and study operator | R-FILED-DEV for the exact validation release and projection, manifest and both member pins, eligible pair keys, native label and copy rules, phrase keys and weight units. The producer supplies available near-copy, template, employer and time dependence, including missing linkage and limits on approved use. The operator freezes and authenticates the admitted read. | Paired agreement of the four references on common keys, including best eligible-label MRR, Hit@1/5/10 and chosen depths, hierarchy error and population coverage. Historical pair-weighted and phrase-balanced replication and any record-weighted extension need their respective support. |
| **Acceptable-code development** · Adjudication producer, custodian, coders and study owner | R-ADJ-SAMPLE for the description frame and draw, and R-ADJ-JUDGMENTS for two blinded coders and reconciliation. The custodian records inclusion probabilities, weights, realized strata, missing and unusable packets and supported dependence. R-ADJ-DEV must name the frozen judgment digest, admitted development keys and calibration and estimation scopes. A powered draw needs a prospective paired precision assessment. | Coverage at inputs of 20 and displays of five, best-acceptable reciprocal rank, hierarchy error, ancestor-only and insufficient outcomes, broader-code agreement where applicable, referral workload, fraction accepted and accepted-case error. Weighted and subgroup estimates and paired intervals need their supporting coverage, dependence and effective clusters. |
| **Linked or disclosed views** · Producer, custodian and study owner | R-ADJ-LINK for the specific linkage use, sources, units, eligible keys and quality, including unmatched and uncertain links. A joint filed and adjudicated view also needs R-FILED-DEV. Disclosure requires the applicable producer output scope and R-ADJ-PUBLISH for adjudicated aggregates. | Joint estimates and their common-case denominator relative to the adjudicated frame, and any external adjudicated aggregate. Standalone internal adjudicated scoring can proceed on its own admission. |

The final locked suite at `40b99d8` recorded 1,253 passed and 35 skipped. Fixture checks exercised both labeled paths, multi-label misses, ancestor-only and insufficient judgments, referral and weight denominators, the paired uncertainty contracts, and refusal for unauthorized or mismatched inputs. Stage 4 findings use only public inputs, authored fixtures and historical published aggregates. Realized owner-text coverage, copy and employer/template strata, effective clusters and scoring latency await authorized runs. [Industry requirements and verification][industry] · [Development runner instructions][runner]

## Stage 5 handoff

The owner approved a first-stage depth of **20**, a display depth of **five**, a target of **30 referrals per 100 eligible cases**, a minimum useful gain of **3 percentage points** and a maximum accepted-case error of **10%**. An authorized workload tolerance would need a recorded decision. The proposed rule uses the absolute gain in end-to-end acceptable-leaf coverage among cases with a defensible leaf. A case counts as a hit only if its displayed shortlist contains an acceptable leaf. Referred and unscorable leaf-resolvable cases stay in that denominator. Accepted-case error counts accepted cases without an acceptable displayed leaf, including ancestor-only and insufficient cases. Measure misses at first-stage input and after reranking on matched cases. [Stage 4 comparison design][design] · [Scorecard][scorecard]

Calibrate the action thresholds on admitted development groups and apply them to disjoint estimation groups. Select the eligible Stage 4 reference with the highest end-to-end acceptable-leaf coverage under the common workload and error guardrails. Use ascending arm ID for ties. Freeze the comparator, thresholds, weights and candidate-selection rule with a prospective paired precision receipt built from discordance, effective clusters and the supported sampling and dependence design. The proposed rule advances a candidate only when the lower bound of the paired 95% interval exceeds 3 percentage points and both guardrails hold. Retain the reference if a guardrail fails or the interval is wholly below the margin. An interval containing the margin is inconclusive when both guardrails hold. The admitted panel, disjoint calibration and estimation support, precision receipt and eligible comparator are all pending. [Decision rule implementation][decision]

Stage 5 can design the frozen reference and matched-candidate reranking comparison using the pinned configuration, benchmark protocol, scorecard, decision contract and CLI. Evaluation requires the applicable judge admission and freeze, including for the unadapted reference. Compare reranking at equal development budgets and record latency at the chosen input and display depths. Quantify relevant source and judge overlap and audit overlapping groups before interpreting paired intervals. A synthetic fitting arm needs an R-SYN-FIT assignment accepting the quota shortfall or a qualified replacement, plus clearance against the applicable judges. An independent text arm needs an admitted corpus with field, rights, coverage and overlap evidence. New York DBE remains on producer hold. Any sealed evaluation requires its own admission, exposure clearance, pre-opening freeze and logged opening. [Stage 3 fitting dispositions][assignments] · [Stage 5 roadmap entry][roadmap]

[design]: ../completed/industry-owner-text-retrieval-benchmark.md
[assignments]: labor-market-embeddings-stage-3-findings.md#retrieval-dispositions
[config]: ../../config/naics_retrieval_2022.json
[candidates]: ../../src/labor_market_embeddings/retrieval/candidates.py
[references]: ../../src/labor_market_embeddings/retrieval/references.py
[preflight]: ../../README.md#naics-2022-owner-text-retrieval-benchmark
[history]: ../industry/stage-4-benchmark-protocol.md#historical-documentary-reconciliation
[protocol]: ../industry/stage-4-benchmark-protocol.md
[industry]: ../industry/industry-spec.md#requirements
[runner]: ../../README.md#producer-assigned-development-scoring
[scorecard]: ../../src/labor_market_embeddings/retrieval/scorecard.py
[decision]: ../../src/labor_market_embeddings/retrieval/decision.py
[roadmap]: ../labor-market-embeddings-roadmap.md#industry-stages
