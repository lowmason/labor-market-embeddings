# Stage 5 design for the NAICS shortlist comparison

**Status · December 8, 2026.** The owner selected the staged comparison. The owner approved this design at `7cc627c`. Plan 19 completed the implementation and public verification. [Stage 5 findings][stage5] The acceptable-code panel, comparator, precision receipt and adaptation inputs await their respective decisions. [Stage 5 roadmap][roadmap] · [Stage 4 handoff][handoff]

## Purpose

Determine whether reranking or encoder adaptation improves a coder’s shortlist for the principal activity of an establishment described in its own words. Use the Stage 4 national NAICS 2022 universe, description-only query and approved operating settings. The primary outcome uses independent judgments of acceptable codes. Filed-code agreement supports historical continuity under its own label standard and admission. The decision names a scorer that advances, retains the reference or withholds a claim where the evidence cannot resolve the comparison. [Industry requirements][industry]

## Approaches

| Approach | Trade-off |
| --- | --- |
| Staged comparison | Test reranking on the selected unadapted reference’s fixed candidate lists. Compare available same-encoder training arms separately. This identifies ranking gains and changes in candidate coverage and lets reranking design proceed while fitting permissions are pending. |
| Crossed comparison | Pair every admitted encoder variant with every reranker and its original ordering. This can estimate interactions, with greater fitting and evaluation cost and a more demanding precision check. |

The owner chose the staged comparison on December 8, 2026. A full crossed experiment and production deployment are outside this design. An advance decision names the evaluated scorer configuration and supports the use that the evidence warrants.

## 1. Establish the reference

Keep Stage 4’s pinned candidate manifest and four exhaustive references (`bm25`, `char_trigram`, `frozen_dense`, `fusion`). Preserve the same 1,012 six-digit leaves, eligible field lineage, scorer versions, score and tie rules, and treatment of blank descriptions. Keep reserved Census phrases and write-ins outside candidate construction, fitting, model selection and evaluation unless a separate role expressly authorizes the affected diagnostic. Stage 4’s public replay establishes reproducibility. Operational reference scores require the admitted judge. [Reference configuration][config] · [Stage 4 findings][findings]

Calibrate each reference on the assigned calibration groups under the Stage 4 action rule. Estimate reference eligibility on disjoint development estimation groups. Among references meeting both workload and accepted-error guardrails, select the one with the highest end-to-end acceptable-leaf coverage using the frozen primary weights. Break ties by ascending arm ID. Freeze the selected arm before the advancement comparison. If no arm qualifies, report the measured failure or unavailable evidence and withhold an advancement claim. [Stage 4 decision contract][decision]

## 2. Compare rerankers on identical candidates

For each scorable case, take the first 20 codes from the frozen reference in reference order. Bind the case key, ordered codes, original scores, candidate-field receipt and reference revision to the run. Feed the same list and authorized text to the original-order control, a shallow cross-encoder that scores candidate pairs independently, and a constrained listwise reranker that can use the other candidates as context. Require a permutation of the input codes with deterministic ties. Keep cases with unscorable descriptions in the common case universe. A scorer-specific failure follows a prespecified fallback or referral and stays in the paired denominator. The planner will choose model revisions, serialization, tie handling and failure behavior with public fixtures, then freeze them before the affected comparison.

Give both rerankers the same authorized fields and development budget. Record model provenance, elapsed development budget and the allowed search or tuning steps. Calibration fits the action threshold on admitted calibration groups only. Declare any listwise confidence statistic and its calibration before estimation.

For each case with an acceptable leaf, distinguish a first-stage miss (no acceptable code in the 20), a ranking miss (an acceptable code is in the 20 but outside the first five), and an action miss (an acceptable code is in the first five but no leaf shortlist is displayed). Measure both favorable and unfavorable paired changes. Report head metrics at the declared depths and label any reciprocal-rank metric truncated at 20. Preserve Stage 4’s exhaustive scorecard behavior for its four reference arms. Validate the bounded reranking output against its input list and reuse the applicable Stage 4 metric definitions. Report latency for the whole pipeline and the added reranking step on pinned hardware and batch settings. [Stage 4 scorecard][scorecard]

## 3. Compare admitted adaptation arms

Compare the pinned frozen encoder with the same starting encoder adapted on permitted codebook-derived prose and, separately if admitted, on independent establishment descriptions. Match the query fields, candidate fields and universe, width, exact search, ranking rules and evaluation cases. Hold the training objective and budget comparable across available fitting arms and record any differences that limit attribution. Run each encoder with its own first-stage list in original order to measure effects on top-20 coverage and the end-to-end top-five shortlist. Report each arm against its frozen-encoder control for attribution. A proposed advancement still competes against the strongest eligible Stage 4 reference. Any later test of reranking an adapted list needs paired original-order and reranked runs over that same list and a prespecified evaluation.

For synthetic fitting, require R-SYN-FIT tied to the exact checkpoint with study-specific acceptance of the 284 gaps or a qualified replacement, plus applicable ITA and Census judge-overlap clearance. Independent text requires the applicable R-INDEP assignments, with fields, rights, coverage and overlap evidence. New York DBE remains on producer hold. Record authorship, coding authority, leaf coverage, firm concentration, and documented overlap with query and judge sources for each admitted corpus. Keep benchmark evidence out of fitting, generation, curricula and hard-negative mining. An unavailable fitting arm gets an explicit pending disposition and can be omitted from the measured comparison. [Stage 3 retrieval dispositions][roles]

## Evidence and comparison freeze

Prioritize the adjudication request for private routing. It requires R-ADJ-SAMPLE for the frame and draw, R-ADJ-JUDGMENTS for independent blinded double coding and reconciliation, and R-ADJ-DEV for the frozen development judgments and authorized scopes. Obtain inclusion probabilities, realized coverage, missing or unusable packets, weights and supported employer, template, near-copy and time grouping from the custodian. Use R-ADJ-LINK only for authorized linkage and R-ADJ-PUBLISH for any external adjudicated disclosure. The R-FILED-DEV request covers the separate historical comparison. Both requests remain ready for private routing with dispatch subject to owner authorization of recipient and channel. Verify that the producer decision expressly covers each Stage 5 use before opening evidence. [Producer request drafts and operator contract][protocol]

Separate calibration and estimation by the supported dependence groups. Keep the final advancement groups independent of cases used to choose the reference, choose the challenger or tune either scorer. Use a producer-authorized allocation and report the evidence for group separation and any unresolved overlap. Plan the draw and grouped paired 95% interval using prospective discordance, the effective cluster count, weighting, the realized or expected sampling design, and documented dependence. Record the assumptions and the precision receipt. An authorized feasibility draw can inform those inputs. If the admitted evidence cannot support the split or resolve the practical margin, withhold the advancement claim and record the gap.

Use one pool of eligible reranking and adaptation arms at a declared cutoff. Prespecify a challenger selection rule using common admitted development evidence. Select one challenger for the primary decision against the frozen reference and report the other arms as development comparisons. Arms admitted after the cutoff need a separately frozen comparison with appropriately authorized decision evidence.

Before each protected read, authenticate the named consumer and revision, purpose, approved groups or eligible keys, projection, role, release, manifests and member digests, and output permissions. Log the opening in the authorized location. Before final evaluation, freeze the comparator, challenger, field and source pins, rule for candidate and model selection, thresholds, depths, workload, weighting, interval method and output scope. Any sealed opening additionally requires its own admission, exposure clearance and pre-opening freeze. Use only the permitted outputs and keep case text, judgments, ranks and group keys private within the assigned scope.

| Owner-approved setting | Value |
| --- | --- |
| Reranker input | 20 candidates |
| Leaf shortlist display | Five codes |
| Referral target | 30 per 100 eligible cases |
| Minimum useful gain | 3 percentage points |
| Maximum accepted-case error | 10% |

Use absolute paired gain in end-to-end acceptable-leaf coverage among all leaf-resolvable cases. Credit only displayed shortlists that contain an acceptable leaf. Referred and unscorable leaf-resolvable cases count as misses. Compute workload across eligible cases and accepted-case error across displayed shortlists, including displays on ancestor-only or insufficient cases. Report realized rates and the achieved calibration threshold. Use the exact Stage 4 workload guardrail in the absence of an owner-approved tolerance. If ties, discrete weights or calibration transfer prevent the exact target, apply the guardrail as specified and report the deviation. Any tolerance requires a recorded owner decision before the comparison freeze. [Stage 4 decision contract][decision]

Advance the named challenger only if it meets both guardrails on the final groups and the lower paired 95% bound exceeds 3 percentage points. Retain the reference if the challenger fails a guardrail or the interval is wholly below the margin. An interval that contains the margin is inconclusive when the challenger meets both guardrails. Reference eligibility is determined on the development estimation groups and frozen. Report both arms’ realized workload and error on the final groups and identify any deviation when interpreting the paired gain. Missing authority, an eligible comparator, a valid interval or supported precision leaves the affected decision pending. Preserve the historical filed-code result in a separate scorecard. Report supported weighting views, copy strata, rare and unseen leaves, ancestor-only and insufficient cases, hierarchy error and evidence limitations. [Stage 4 handoff][handoff]

## Verification and exit

1. Replay the Stage 4 public preflight and use authored fixtures to verify ordered input identity across rerankers, rejection of added or omitted candidates, tie replay, unequal coverage between adaptation arms, and action, rank and input misses. Verify admission refusal, group overlap rejection, latency recording and every decision path before operational runs.
2. Before any advancement claim, verify the admission and freeze receipts, common-case and group counts, paired denominators and precision basis, candidate membership, source and judge overlap, and realized workload and error. Record any use or disclosure limits.
3. Write Stage 5 findings with the permitted paired scorecard, measured latency, named scorer and decision with its evidence scope. Provide a versioned scorer receipt with the NAICS edition, candidate universe and order, model and input pins, thresholds, tie and fallback behavior, and supported use. When evidence stays pending, record what the public verification established, each missing decision or receipt and the exact claim it blocks. Close Stage 5 at the roadmap checkpoint with the decision and evidence record.

## Rollout note

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 5

Prepare the unadapted and fixed-list reranking comparison while the producer requests await private routing. Run each protected comparison only when its own evidence and freeze clear. Adaptation proceeds source by source under its fitting and overlap assignments.

[roadmap]: ../labor-market-embeddings-roadmap.md#industry-stages
[handoff]: ../findings/labor-market-embeddings-stage-4-findings.md#stage-5-handoff
[findings]: ../findings/labor-market-embeddings-stage-4-findings.md
[industry]: ../industry/industry-spec.md#requirements
[config]: ../../config/naics_retrieval_2022.json
[decision]: ../../src/labor_market_embeddings/retrieval/decision.py
[scorecard]: ../../src/labor_market_embeddings/retrieval/scorecard.py
[roles]: ../findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions
[protocol]: ../industry/stage-4-benchmark-protocol.md
[stage5]: ../findings/labor-market-embeddings-stage-5-findings.md
