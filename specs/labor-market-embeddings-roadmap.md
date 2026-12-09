# Labor-market embeddings roadmap

> For agentic workers: REQUIRED SKILL: derive-roadmap — resume via its
> reconcile step; route each unticked stage per its ROUTING line; never plan
> this document wholesale.

**Implementation order.** Work through [industry](#industry), [occupation](#occupation),
then [geography](#geography). Within each domain, follow the listed order for ready stages and
honor each stage’s evidence dependencies. Before advancing to the next domain, record the
current domain’s study decisions and any explicit deferrals. A blocked comparison remains
open until its evidence qualifies or a deferral is recorded.

The December 5 priorities produced the two completed growth pilots below. Their stage stamps
and the ranked release and rerun work remain part of this roadmap. The December 7 domain
partitions continue as Stages 3–26. [Overall specification](labor-market-embeddings.md)

## Outcomes

Source: [Labor-market embedding specification](labor-market-embeddings.md) and the owner’s
December 5 priorities.

Choices made:

- Implement from scratch in `labor-market-embeddings`. Limit PyTorch to Hugging Face integration.
- The initial pilots tested national industry growth first and state–industry growth second.

| # | Outcome | Spec | Track | Rank | Cost (estimate or basis) |
| --- | --- | --- | --- | --- | --- |
| O1 | A measured result on whether NAICS embeddings improve national private-employment growth forecasts alongside the hierarchy reference. | §3 | A | 1 | The predecessor’s reference panel had 2,940 code-year rows. The pilot measures runtime and the cost of qualifying additional years. |
| O2 | A measured result on whether industry–place vectors improve local industry-employment growth forecasts beyond separate industry and place features. | §9 | B | 1 | Public annual QCEW files cover multiple aggregation levels. The pilot measures panel volume, disclosed coverage and runtime at the chosen grain. |
| O3 | Versioned releases for artifacts that the pilot evidence supports. | none | B | Deferred | Scope depends on the supported artifacts and their inputs. |
| O4 | Automated reruns of the selected economic comparisons. | none | B | Deferred | Scope depends on the measured run costs and data dependencies. |

Track A is national industry forecasting (research), ranked first. Track B is local
industry forecasting (research), ranked second. A national industry result can stand on its own.
The local comparison adds a different data population, geographic coverage and a separate claim
about sparse and unseen combinations.

## Stages

- [x] Stage 1 — NAICS features for national growth
  - **Objective** Measure whether compact NAICS features add forecast value to the hierarchy reference.
  - **Outcomes** O1.
  - **Track** A.
  - **Consumes** The historical growth finding, a pinned NAICS codebook and qualified national QCEW releases.
  - **Produces** A national panel and [reference forecast comparison](findings/labor-market-embeddings-stage-1-findings.md).
  - **Exit** A real-data comparison records eligible years and industries, reference and augmented errors on common rows, forward-time and industry-group results to the extent supported, and elapsed run time. Record an inconclusive result when the panel cannot distinguish a practically useful gain.
  - **Leaves out** Industry–place pairs go to Stage 2. Versioned releases and automated reruns go to O3 and O4 after both pilots.
  - **ROUTING** brainstorming.

  > Stage 1: COMPLETE (2026-12-05) — implemented by plan 1 (specs/plans/completed/1-national-naics-employment-growth.md). Its Handoff section names what Stage 2 consumes.

  - **Known-industry follow-ups** At 16 PCA components, training on all 20,788 pairs improved RMSE by 0.0161% over the four-pair recipe, with a sign reversal when one origin was omitted. In the width sweep, four-pair adaptation at 32 components had the lowest embedding-arm RMSE (8.23345), 1.05% below one-hot ridge and above zero growth (8.22891). The Stage 1 decision remains inconclusive. [Follow-up findings](findings/labor-market-embeddings-stage-1-findings.md#known-industry-follow-ups)

- [x] Stage 2 — Industry–place features for local growth
  - **Objective** Test whether one vector per industry–place pair adds value to a local employment-growth model.
  - **Outcomes** O2.
  - **Track** B.
  - **Consumes** [Stage 1 findings and follow-ups](findings/labor-market-embeddings-stage-1-findings.md), disclosed QCEW industry-by-place series, and a qualified geography frame and industry vintage. Stage 2 starts with local coverage qualification and a local reference comparison. Use the national width results as sensitivity settings if industry vectors are reused. [Plan 1 handoff](plans/completed/1-national-naics-employment-growth.md#handoff-to-later-stages), reconciled December 5, 2026.
  - **Produces** A [coverage finding and local comparison](findings/labor-market-embeddings-stage-2-findings.md).
  - **Coverage checkpoint** The owner selected state × six-digit NAICS. The 2012–2025 stable-industry QCEW panel supports 30,647 distinct known pairs and 31,142 distinct held-out combinations across seven origins. The broader 2022–2025 window supports one descriptive origin. [Stage 2 coverage finding](findings/labor-market-embeddings-stage-2-findings.md)
  - **Exit** Record observed coverage and chosen grain, paired forecast errors and elapsed run time on qualified data. Distinguish future observations of known pairs from held-out combinations. If the data cannot support a comparison, report the measured coverage and the specific evidence needed to proceed.
  - **Leaves out** Versioned releases and automated reruns go to O3 and O4 after both pilots.
  - **ROUTING** brainstorming.

  > Stage 2: COMPLETE (2026-12-05) — implemented by plan 2 (specs/plans/completed/2-state-naics-employment-growth.md).

  - **Pilot decision** Retain the selected reference for both evaluation regimes. Across seven forecast origins, the joint model lowered RMSE by 0.00125% for known pairs and 0.00245% for held-out combinations. Both gains fell below the 2% threshold. [Stage 2 results](findings/labor-market-embeddings-stage-2-findings.md#paired-forecast-errors-and-decisions)

## Industry

### Completed retrieval corpus work

**Synthetic NAICS pilot · Completed December 5, 2026.** The pilot qualified Census-grounded
synthetic business descriptions for scaling under the revised activity design. Across 24 NAICS 2022
codes, all 600 active descriptions passed screening and all 144 fresh blind, model-assisted
judgments matched the intended six-digit code. Retrieval performance on independently sourced
establishment descriptions remains unmeasured. [Plan 3](plans/completed/3-synthetic-naics-2022-pairs.md) ·
[Pilot findings](findings/synthetic-naics-2022-pilot-findings.md#observed-results)

**Synthetic NAICS scale · Closed December 8, 2026.** Plan 4 delivered the scale pipeline, and the
follow-on plans completed generation and qualification through Wave 11. The final local snapshot
contains 25,016 verified descriptions across all 1,012 detailed NAICS 2022 codes. The snapshot has
`partial` status because 284 slots across 108 codes remain unfilled. Replay reproduced the final
artifacts and the held-out Census comparison, which found zero exact or near-duplicate matches.
The owner deferred the 25,300-description target until a downstream use requires exact per-code
quotas. [Completed Plan 4](https://github.com/lowmason/labor-market-embeddings/blob/7519c04b07d83c17038894f949d93ec93869a726/specs/plans/completed/4-synthetic-naics-2022-pairs.md) ·
[Closeout findings](https://github.com/lowmason/labor-market-embeddings/blob/7519c04b07d83c17038894f949d93ec93869a726/specs/synthetic-naics-2022-scale-findings.md#plan-4-closeout)

**Retrieval dependency.** Model fitting requires clearance for the chosen snapshot. The retrieval
study must account for its measured quota shortfalls and identify the snapshot it will use.
Independent-source admission, ITA evaluation and corpus release require separate decisions.

### Industry gap analysis

Source: [Approved industry specification](industry/industry-spec.md), §§1–6 and V1–V5. The project owner approved the six-stage partition on December 7, 2026. Stages 3–8 cover NAICS-only outputs.

| Req | Verdict | Evidence | Remaining evidence or decision |
| --- | --- | --- | --- |
| §1 | implemented-differently | [National source verification](findings/labor-market-embeddings-stage-1-findings.md#source-verification), [synthetic input receipts](findings/synthetic-naics-2022-pilot-findings.md#source-and-receipt-checks), [producer protocol][roles] | These assignments cover specific pilot inputs. Establish successor permissions, independence and opening terms for each proposed comparison. |
| §2 | missing | Successor source tree contains growth and synthetic generation. [Plan 3](plans/completed/3-synthetic-naics-2022-pairs.md) delivered corpus qualification. The [historical retrieval finding][retrieval] records two references. | Need a successor full-codebook comparison, qualified training arms and a decision on shortlist and reranker depths. |
| §3 | missing | [Historical ITA finding][retrieval] measures filed-code agreement. The [pilot judgments](findings/synthetic-naics-2022-pilot-findings.md#observed-results) concern generated descriptions. No successor owner-text scorecard in the source tree or findings. | Need an authorized real-text sample, adjudicated acceptable outcomes and a workload at which to judge the shortlist. |
| §4 | missing | The [predecessor scoring panel][ownership] exercised fixtures. No successor employer-portfolio panel or real-data comparison in the source tree or findings. | Need a named judge assignment, consistent employer-count basis, anchor coverage and effective support for the chosen gain. |
| §5 | missing | [Industry specification](industry/industry-spec.md), §5, and [producer protocol][roles]. No successor matched-input peer comparison in the source tree or findings. | Need source independence and a comparison against simple references on the same information. |
| §6 | implemented-differently | [Predecessor replacement decision][replacement] and [completed national augmentation pilot](findings/labor-market-embeddings-stage-1-findings.md#forecast-performance), plan 1 | The recorded experiments resolve their own decisions. Any new economic claim needs a changed input, purpose or population and a prospective test. |

**National growth.** On 980 industries, none of 18 replacements passed the predecessor’s joint rule. Both sealed sets stayed closed. On 888 stable industries and seven origins, adding 16 adapted text components lowered equal-industry RMSE from 8.32076 to 8.31751 (0.0390% against a 2% bar). Employment-weighted RMSE rose 0.1748%. The 0.0668% gain on withheld four-digit groups also changed sign across origin omissions. Retain the hierarchy-plus-industry reference and report zero growth (8.22891). Training-volume and width follow-ups used known industries and the same evaluation years. The best embedding width scored 8.23345. The one-origin recent panel is descriptive. The state–industry pilot is recorded under [completed pilots](#stages). [Replacement decision][replacement] · [National findings and sensitivities](findings/labor-market-embeddings-stage-1-findings.md#known-industry-follow-ups)

### Industry stages

The synthesis puts source qualification first. The order below follows that priority, then groups work by the evidence each decision consumes. Stages 4 and 6 can proceed independently once their respective source decisions exist. A missing optional training arm limits that comparison. A missing judge blocks scoring on that judge.

- [x] Stage 3: Establish successor evidence assignments
  - **Objective** Determine which retrieval and shared-employer studies the successor can conduct.
  - **Spec** §§1–5, V1–V3.
  - **Gap closed** §1 for the proposed comparisons.
  - **Consumes** Producer protocol, pilot input receipts, historical assignments and proposed successor uses.
  - **Produces** A source-by-study decision record with releases, hashes, consumer, eligible roles, exclusions, overlap evidence and freeze/opening terms.
  - **Exit** Each judge and training source has a documented disposition and permitted next action. Identify independent establishment text (including NY DBE authorship, authority and coverage), ITA filed labels, adjudication access, employer records and independent establishment counts separately. Record missing producer decisions. ITA area-mix training requires an R8.4 amendment and AM4 excludes the ACS workplace area-mix judge for that use.
  - **ROUTING** brainstorming

> Stage 3: COMPLETE (2026-12-08) — implemented by plan 17 (specs/plans/completed/17-industry-successor-evidence-assignments.md). Its Handoff section names what Stages 4–7 consume.
> Next: resume the roadmap.

- [x] Stage 4: Establish the owner-text benchmark and retrieval references
  - **Objective** Measure what exhaustive references retrieve for real establishment descriptions.
  - **Spec** §§2–3, V1–V2.
  - **Gap closed** §3 benchmark and reference scorecard, §2 exact-search references.
  - **Consumes** Stage 3 retrieval dispositions, the pinned 1,012-leaf codebook and published predecessor validation. Reference preparation can begin. Filed-code and acceptable-code comparisons each require successor admission. [plan 17, Handoff](plans/completed/17-industry-successor-evidence-assignments.md#handoff-to-later-stages) (Resolved at resume, 2026-12-08).
  - **Produces** A documented sample and paired filed-code and adjudicated scorecard on authorized development data, plus a frozen candidate comparison rule.
  - **Exit** Reconcile the historical filed-code figures. Score matched-field BM25, character n-grams, full-width frozen vectors and fusion over 1,012 leaves. Show acceptable-leaf coverage at reranker input and display depths, ancestor-only and insufficient cases, and referral workload. Record sampling weights, copy and employer/template strata, effective clusters, uncertainty and the owner's practical margin. If adjudication or power is unavailable, identify exactly which claim remains pending.
  - **ROUTING** brainstorming

> Stage 4: COMPLETE (2026-12-08) — implemented by plan 18 (specs/plans/completed/18-industry-owner-text-retrieval-benchmark.md). Its Handoff section names what Stage 5 consumes.
> Next: resume the roadmap.

- [x] Stage 5: Decide whether adaptation or reranking improves the shortlist
  - **Objective** Determine which retrieval scorer earns deployment at the agreed workload.
  - **Spec** §§1–3, V2, V5.
  - **Gap closed** §2 candidate decision and §3 deployed-score comparison.
  - **Consumes** Stage 4 references and decision rule, authorized evaluation roles, and Stage 3 fitting dispositions. The partial synthetic snapshot needs a study-specific acceptance of its shortfall or a qualified replacement, plus judge-overlap clearance. Independent text needs an admitted corpus. New York DBE is on hold. [plan 17, Handoff](plans/completed/17-industry-successor-evidence-assignments.md#handoff-to-later-stages) (Resolved at resume, 2026-12-08).
  - **Produces** A paired comparison and a decision to advance a named scorer, retain a reference or withhold a claim.
  - **Exit** Compare the same encoder across available training arms and isolate reranking on identical candidate lists. Count acceptable labels lost before reranking and after it, paired gain including misses, accepted-case error, referrals and latency. Record the frozen scorer, depths and limits before any authorized sealed opening.
  - **ROUTING** brainstorming

> Stage 5: COMPLETE (2026-12-08) — implemented by plan 19 (specs/plans/completed/19-industry-naics-shortlist-comparison.md). The [Stage 5 findings](findings/labor-market-embeddings-stage-5-findings.md) withhold advancement pending admitted evidence.
> Next: resume the roadmap.

- [x] Stage 6: Qualify the shared-employer judge and its references
  - **Objective** Determine whether observed employer portfolios can discriminate among detailed industry peer rankings.
  - **Spec** §§1, 4, V1, V3.
  - **Gap closed** §4 judge and reference decision.
  - **Consumes** Stage 3 co-ownership and records dispositions and the historical scoring contract. Use published aggregates to scope qualification. Development and sealed judging each require successor admission. Concentration and employer-cluster uncertainty require authorized evidence. [plan 17, Handoff](plans/completed/17-industry-successor-evidence-assignments.md#handoff-to-later-stages) (Resolved at resume, 2026-12-08).
  - **Produces** A coverage and support finding, reference comparison and a decision on gain, eligible peers, split, uncertainty and practical margin.
  - **Exit** Reconcile counts on one employer or employer-year basis. Report singleton and diversified-employer influence, mirror-pair exposure and independent-employer replication where supported. Compare the historical tie-aware nDCG@10 references and gain with proposed popularity, tree/text and support-sensitive alternatives under approved roles. Record whether the available records support a successor comparison.
  - **ROUTING** brainstorming

> Stage 6: COMPLETE (2026-12-08) — implemented by plan 20 (specs/plans/completed/20-industry-shared-employer-judge-qualification.md). Its Handoff section names what Stage 7 consumes. The [Stage 6 findings](findings/labor-market-embeddings-stage-6-findings.md) record qualification as pending.
> Next: resume the roadmap.

- [ ] Stage 7: Compare learned and simple peer rankings
  - **Objective** Test whether independent behavioral inputs improve recovery of the named shared-employer relation.
  - **Spec** §§4–5, V1, V3, V5.
  - **Gap closed** §5 matched-information comparison and §4 candidate decision.
  - **Consumes** Stage 6 qualified judge and frozen comparison, plus a Stage 3 independent fitting assignment with geographic support, suppression and employer-overlap evidence. County Business Patterns awaits qualification. ITA area-mix fitting needs an R8.4 amendment and a successor assignment. AM4 excludes ACS workplace area mix from judging an ITA-area-mix-trained model. [plan 17, Handoff](plans/completed/17-industry-successor-evidence-assignments.md#handoff-to-later-stages) (Resolved at resume, 2026-12-08).
    Judge qualification and comparison freeze are pending. Use the [Stage 6 findings](findings/labor-market-embeddings-stage-6-findings.md#stage-7-handoff), [custodian protocol](industry/stage-6-shared-employer-protocol.md) and [qualification defaults](../config/shared_employer_2022.json). Qualification requires authenticated, disjoint development and confirmation evidence on the distinct-EIN basis, an owner-approved absolute margin and a paired inference route. Sealed judging requires separate clearance. [plan 20, Handoff](plans/completed/20-industry-shared-employer-judge-qualification.md#handoff-to-later-stages) (Resolved at resume, 2026-12-08).
  - **Produces** A relation-specific finding and an advancement or reference-retention decision.
  - **Exit** Compare size-adjusted lift, regularized factors and a typed graph on common evidence, isolating tree, text and observed edges. Report paired top-rank performance and eligible anchor/partner coverage. A cold-start claim needs withheld incident edges. Record the missing independent criterion if proposing mobility, supply-chain or substitution claims.
  - **ROUTING** brainstorming

> Resume decision (2026-12-08): The owner approved proceeding with Stage 8 while Stage 7 stays open pending a qualified shared-employer judge, a frozen comparison protocol and an authorized independent fitting source with the required support and overlap evidence.

> Stage 7: DEFERRED (2026-12-08) — the owner approved proceeding to Stage 9 after the Stage 8 closeout. Resume Stage 7 when the shared-employer judge qualifies, the comparison protocol is frozen, and an independent fitting source is authorized with geographic support, suppression and employer-overlap evidence. [Stage 6 handoff](findings/labor-market-embeddings-stage-6-findings.md#stage-7-handoff)

- [x] Stage 8: Decide whether a new national economic study is warranted
  - **Objective** Determine what could change the national decision and whether the available panel can resolve it.
  - **Spec** §6, V1, V4.
  - **Gap closed** §6 disposition of further economic work.
  - **Consumes** Historical replacement decision, national primary and transfer findings, and known-industry follow-ups. Independent of Stages 3–7.
  - **Produces** A written decision to retain the reference and close the question, or a scoped proposal for owner approval.
  - **Exit** Reconcile both recorded decisions. A proposal identifies changed information, target, population or measurable compression benefit, a matched-information reference, origin-available inputs, known-industry and transfer estimands, and a prespecified gain or loss margin the design can resolve. Historical as-of bytes are needed for a real-time claim. Add a fitting stage at resume only if the owner approves that distinct test.
  - **ROUTING** brainstorming

> Stage 8: COMPLETE (2026-12-08) — the owner approved retaining the national forecasting reference and closing the question on existing evidence.

  - **Replacement** The predecessor retained covariates plus ancestors. Across 980 detailed industries, 0 of 18 compact candidates met noninferiority for known industries. For withheld groups, 16 met noninferiority and none was superior. [Predecessor decision](https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md)
  - **Augmentation** Retain Stage 1's hierarchy-plus-industry ridge as the reference and report zero growth alongside it. On 888 stable industries across seven annual origins, adapted text reduced equal-industry RMSE by 0.0390% for known industries and 0.0668% for withheld groups. Each gain could reverse when one origin was omitted. The best known-industry width improved on ridge by 1.05% on the same origins, below the 2% threshold and behind zero growth. Stage 1 remains inconclusive. [Primary results](findings/labor-market-embeddings-stage-1-findings.md#forecast-performance) · [Transfer results](findings/labor-market-embeddings-stage-1-findings.md#transfer-recent-coverage-and-strata) · [Known-industry follow-ups](findings/labor-market-embeddings-stage-1-findings.md#known-industry-follow-ups)
  - **Reopening criteria** Identify changed information, target, population or a measurable compression benefit. Before proposing a fitting stage for owner approval, verify evidence assignments and origin availability under V1, name a matched-information reference, and establish that fresh evaluation data can resolve a prespecified margin for known industries and withheld four-digit groups. A real-time claim requires historical as-of release files. [Industry specification](industry/industry-spec.md#6-distinguish-economic-replacement-augmentation-and-transfer)

> Resume decision (2026-12-09): The owner approved adding Stages 27–29 as explicit industry training stages, run before Stage 9 in the order 29, 27, then 28 when its gates clear. They are numbered after Stage 26 because plans and findings cite Stages 9–26 by number. The owner approved this distinct fitting test under the Stage 8 reopening criteria. The owner has not yet accepted the 284 synthetic gaps for `R-SYN-FIT`.

- [ ] Stage 27: Train a codebook-derived retrieval encoder
  - **Objective** Determine whether training on permitted codebook-derived text improves the frozen encoder on public diagnostics, and produce a checkpoint that later fitting can start from.
  - **Spec** §§1–2, V2.
  - **Gap closed** §2 codebook-derived adaptation arm.
  - **Consumes** Stage 4 candidate manifest and references [plan 18, Handoff](plans/completed/18-industry-owner-text-retrieval-benchmark.md#handoff-to-later-stages), the Stage 5 adaptation runner [plan 19, Handoff](plans/completed/19-industry-naics-shortlist-comparison.md#handoff-to-later-stages), the permitted `R-CODEBOOK-REF` disposition, and an `R-CODEBOOK-DIAGNOSTIC-DEV` development role (pending). This stage drafts the role request, and its scoring waits for the decision. [Stage 3 dispositions](findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions)
  - **Produces** A codebook-trained checkpoint with its fit receipt, a diagnostic scorecard and `specs/findings/labor-market-embeddings-stage-27-findings.md`.
  - **Exit** A paired, multi-seed comparison against the frozen encoder and the lexical references on Census index validation phrases. The finding limits its claim to Census coding-index retrieval, not owner text.
  - **ROUTING** brainstorming

- [ ] Stage 28: Compare base and codebook-pretrained starts for synthetic fitting
  - **Objective** Determine whether codebook pretraining improves an encoder fine-tuned on the synthetic descriptions at an equal fitting budget.
  - **Spec** §§1–2, V2, V5.
  - **Gap closed** §2 synthetic adaptation arm. Promotes the deferred item [Stage 5 synthetic encoder fitting](deferred_items.md#19-industry-naics-shortlist-comparison--2026-12-08).
  - **Consumes** The Stage 27 checkpoint, the `R-CODEBOOK-DIAGNOSTIC-DEV` role, and an `R-SYN-FIT` admission: the owner's study-specific acceptance of the 284 gaps, plus ITA and applicable Census overlap clearance on the exact training lineage. [Fitting conditions](industry/stage-5-shortlist-protocol.md#private-producer-decisions)
  - **Produces** Base→synthetic and codebook→synthetic endpoints with fit receipts, and `specs/findings/labor-market-embeddings-stage-28-findings.md`.
  - **Exit** A four-arm diagnostic comparison (frozen, codebook, base→synthetic, codebook→synthetic) that names the start offered as Stage 5's `adapted_synthetic` candidate. Owner-text claims stay with the Stage 5 deferred items.
  - **ROUTING** brainstorming

- [ ] Stage 29: Behavioral industry vectors for national growth
  - **Objective** Determine whether industry vectors learned from origin-available place-by-industry employment improve the national forecast over the one-hot and hierarchy references.
  - **Spec** §6, V1, V4.
  - **Gap closed** §6 behavioral-data question that Stage 8 left to owner approval.
  - **Consumes** Stage 1 panel, splits and reference [plan 1, Handoff](plans/completed/1-national-naics-employment-growth.md#handoff-to-later-stages), the qualified Stage 2 QCEW archives [plan 2, Handoff](plans/completed/2-state-naics-employment-growth.md#handoff-to-later-stages), and the Stage 8 reopening criteria.
  - **Produces** A scorecard, a decision and `specs/findings/labor-market-embeddings-stage-29-findings.md`.
  - **Exit** Known-industry and withheld-group losses for the reference, the reference plus raw place shares (matched information), the reference plus learned vectors, and zero growth, with the margin fixed before scoring. The finding records how the design meets each Stage 8 reopening criterion, or which one it cannot meet.
  - **ROUTING** brainstorming

## Occupation

### Occupation gap analysis

Source: [Approved occupation specification](occupation/occupation-spec.md), §§1–4 and V1–V5. The owner approved the three study designs and the seven-stage partition on December 7, 2026.

| Req | Verdict | Evidence | Remaining work |
| --- | --- | --- | --- |
| §1 | missing | No SOC consumer in `src/`, `config/` or `tests/`. The spec’s producer inventory identifies the Stage 4 hierarchy. | Pin occupation content and mappings, then verify evidence roles by consumer and partition. |
| §2 | missing | No occupation retrieval benchmark or scorer found in those directories. Producer Stage 35 covers titles. | Recover duties, obtain blinded job judgments and evaluate a coder’s shortlist. |
| §3 | missing | No occupation-pair ranking or judging pipeline found. Producer Stage 38 supplies a national staffing panel. | Develop rankings independently and establish which external criterion can judge each claim. |
| §4 | missing | No linked-worker prediction study found. Producer Stage 11 released descriptive flows. | Secure a person-level assignment, reconcile the eligible panel and compare forecasts. |

### Occupation stages

The order follows the spec’s rollout. Shared SOC identity comes first. Stages 10–12 can then proceed independently, in the spec’s listed order when several are ready. Each produces a feasibility finding even if evidence is unavailable. Each comparison (Stages 13–15) consumes only its own qualifying finding and carries its own release decision. Before opening any sealed judge, freeze the candidate, strongest eligible reference, support, practical margins and uncertainty procedure under V1.

- [ ] Stage 9: Fix SOC identity and evidence roles
  - **Objective** Give each study a reproducible occupation universe and a record of what evidence it may use.
  - **Spec** §1, V1
  - **Gap closed** §1 shared catalog and source lineage.
  - **Consumes** Approved spec and its producer manifest references.
  - **Produces** Versioned SOC catalog, O*NET and Census mapping records, and a source-role inventory keyed by use, release and partition.
  - **Exit** The catalog reconciles to 867 detailed codes. Mapping coverage, ambiguous codes, shared upstream inputs and unresolved assignments are visible for each use.
  - **ROUTING** writing-plans

- [ ] Stage 10: Establish the real-job benchmark
  - **Objective** Determine which jobs can support an independent judgment of acceptable SOC codes.
  - **Spec** §§1–2, V1–V2
  - **Gap closed** §2 benchmark and leakage checks.
  - **Consumes** Stage 9 catalog and retrieval source inventory.
  - **Produces** A coverage and adjudication finding and, where qualified, a job benchmark with separate development, calibration and sealed partitions.
  - **Exit** The finding reconciles source cases to recovered duties, blinded double-coded jobs, acceptable alternatives and referrals. It reports coder agreement, template and employer overlap, and the population eligible for scoring.
  - **ROUTING** brainstorming

- [ ] Stage 11: Qualify relatedness criteria
  - **Objective** Establish the claim each occupation-pair criterion can judge.
  - **Spec** §§1, 3, V1, V3
  - **Gap closed** §3 independent development and judging protocol.
  - **Consumes** Stage 9 relatedness inventory and the producer’s Stage 38 manifest and reconciliation.
  - **Produces** A finding on independent work-content evidence, an independent development-source assignment and a prespecified staffing scoring protocol, with unresolved items identified.
  - **Exit** The finding identifies which comparisons may proceed. The protocol reserves the adopted three-digit OEWS panel and all derivatives for evaluation only, excluding training, negative mining, curriculum, tuning and model selection. It fixes common support, missing-cell handling, normalization and scoring before access to judge values. The four-digit panel serves only as a coverage diagnostic.
  - **ROUTING** brainstorming

- [ ] Stage 12: Qualify the linked-worker prediction panel
  - **Objective** Determine whether CPS can support the three next-month outcomes at the observed occupation grain.
  - **Spec** §§1, 4, V1, V4
  - **Gap closed** §4 prediction assignment and panel feasibility.
  - **Consumes** Stage 9 CPS inventory and Census mapping records, plus producer Stage 11 documentation.
  - **Produces** A feasibility finding and, conditional on a person-level prediction assignment, a reconciled employed-origin panel and split manifest.
  - **Exit** The finding records the assignment disposition. For an admitted panel it reconciles all three classes, unlinked and unresolved records, longitudinal weights and switch sensitivity by employer continuity. Otherwise it identifies the missing permission or fields.
  - **ROUTING** writing-plans

- [ ] Stage 13: Evaluate the coder’s shortlist
  - **Objective** Decide whether the candidate improves acceptable-code retrieval at a useful human review workload.
  - **Spec** §§1–2, V1–V2, V5
  - **Gap closed** §2 comparison and release.
  - **Consumes** Stage 10 admitted benchmark, assigned partitions and Stage 9 catalog.
  - **Produces** A frozen full-catalog retriever and reference comparison, with a retrieval-specific decision record.
  - **Exit** Equivalent list and paragraph inputs give identical full rankings. Sealed results report acceptable-code accuracy, shortlist recall ceiling, referral workload and cost with paired uncertainty. Agency-code agreement has its own denominator.
  - **ROUTING** writing-plans

- [ ] Stage 14: Evaluate frozen occupation rankings
  - **Objective** Measure how well independently developed rankings recover each qualified external criterion.
  - **Spec** §§1, 3, V1, V3, V5
  - **Gap closed** §3 ranking comparison and claim scope.
  - **Consumes** Stage 11 independent development assignment and signed protocol for each eligible judge, plus Stage 9 catalog and profiles.
  - **Produces** Frozen symmetric rankings and a relatedness decision record for each supported claim.
  - **Exit** A dated freeze precedes judging. The comparison reports equal-anchor graded nDCG, Recall@k, paired uncertainty and support losses against the strongest eligible reference. OEWS results reconcile anchor and pair counts to Stage 38 and support only a national industry-staffing claim. A work-content claim requires its own independent criterion.
  - **ROUTING** writing-plans

- [ ] Stage 15: Evaluate occupation features for worker prediction
  - **Objective** Determine whether occupation features replace or augment the strongest occupation-effects reference.
  - **Spec** §§1, 4, V1, V4–V5
  - **Gap closed** §4 matched forecast comparison and release.
  - **Consumes** Stage 12 assigned person-level panel and split manifest, plus Stage 9 mappings and eligible features.
  - **Produces** A matched prediction comparison and a decision to replace, augment, retain the reference or report inconclusive evidence.
  - **Exit** Paired survey-weighted losses and calibration are reported for later months and separately for withheld occupations, with repeated people grouped and fallback cases identified. The decision uses margins frozen before judging and records uncertainty on common workers.
  - **ROUTING** writing-plans

## Geography

### Geography gap analysis

Source: [Approved geography specification](geography/geography-spec.md). The audit covers this repository’s source, tests, configuration and study findings, plus the producer’s public geography build, calibration finding and fixture implementation. The producer owns evidence assignments and admission. This repository owns candidate fitting and comparison records. [Parent ownership decision](labor-market-embeddings.md)

| Req | Verdict | Evidence and remaining work |
| --- | --- | --- |
| §1 | out-of-repo | The producer built the [county frame and membership edges](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/stage-5-geography-reference-build.md) and [reconciled historical blocks to role-specific PUMAs](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/geography-flow-historical-calibration.md). Consumer joins, exposure aggregation and vintage losses still need verification on each study population. |
| §2 | out-of-repo | The [commuting protocol](geography/geography-flow.md) assigns the ACS panel to a named consumer. County assignments and the cross-study overlap ledger remain open. |
| §3 | missing | No county composition benchmark or independently judged shortlist found in local source, tests or findings. |
| §4 | missing | The producer’s historical flow finding qualifies 2015 jobs for PUMA calibration. No local county destination-ranking evaluation or assigned county judging panel was found. |
| §5 | implemented-differently | The producer’s [Plan 32](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/plans/completed/32-geography-flow.md#later-opening-gate) implements a fixture judge. Its [historical qualification](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/geography-flow-historical-calibration.md) documents real mapping losses and the missing 2014 jobs total. A fitted real package, admission and a sealed comparison are outstanding. |
| §6 | missing | The [state × industry pilot](findings/labor-market-embeddings-stage-2-findings.md#panel-and-qualification) uses annual statewide releases. No county-quarter vintage replay or county transfer benchmark was found. |
| §7 | missing | The state pilot records a decision for state–industry pairs. No county augmentation or replacement decision was found. |

### Geography stages

The project owner approved this 11-stage partition on December 7, 2026.

The order follows the spec’s rollout rule. Verify evidence before fitting and freeze comparisons before judging. Stages 17–20 can proceed independently after Stage 16. Each can end with a documented coverage or permission gap. Only its own comparison waits for that gap to close. The numbers give an order for ready work without assigning a higher value to one study.

- [ ] Stage 16: Establish geographic keys and consumer evidence roles
  - **Objective** Make each study’s eligible places and permitted inputs traceable to producer records.
  - **Spec** §§1–2
  - **Gap closed** §1 shared identity and aggregation checks, §2 evidence inventory.
  - **Consumes** Approved geography spec, producer geography bundle and named source decisions.
  - **Produces** Versioned frame and endpoint checks, exposure reconciliation and an evidence ledger keyed by study, source, vintage and role.
  - **Exit** Real records reconcile county membership, internal flows and unmapped mass. The ledger distinguishes granted and pending uses and identifies overlap requiring review.
  - **ROUTING** writing-plans

- [ ] Stage 17: Qualify independent county composition evidence
  - **Objective** Determine which counties and observations can support an independent neighbor judgment.
  - **Spec** §§1–3
  - **Gap closed** §3 benchmark eligibility and comparison design.
  - **Consumes** Stage 16 frame and composition ledger entries.
  - **Produces** A finding on producer assignments, eligible training and judging tables, support and temporal independence, plus a frozen comparison protocol if qualified.
  - **Exit** The finding identifies a reproducible benchmark or the specific missing evidence. A qualified protocol fixes shortlist, ties, strata and useful performance before judging.
  - **ROUTING** brainstorming

- [ ] Stage 18: Establish county commuting coverage
  - **Objective** Identify which LODES origins, destinations and periods can support a directed ranking claim.
  - **Spec** §§1–2, 4
  - **Gap closed** §4 panel qualification and holdout design.
  - **Consumes** Stage 16 frame and commuting ledger entries.
  - **Produces** A state-year coverage and overlap finding, with a qualified county panel and frozen comparison protocol where supported.
  - **Exit** The finding reconciles main and auxiliary flows, missing coverage and the 2015 calibration overlap. A qualified protocol fixes available endpoint features, spatial and later-year splits, leakage checks and useful gains.
  - **ROUTING** brainstorming

- [ ] Stage 19: Resolve native-PUMA fit eligibility
  - **Objective** Establish whether the producer can authorize calibration on the full workplace frame.
  - **Spec** §§1–2, 5
  - **Gap closed** §5 historical input qualification and fit disposition.
  - **Consumes** Stage 16 PUMA identities and ledger, historical calibration finding and approved commuting protocol.
  - **Produces** A fit-readiness finding covering Northwest Hills, historical mapping loss and population differences, with the producer’s fit disposition.
  - **Exit** The finding cites either the disclosure-cleared jobs evidence and authorization for a specific fit, or the precise outstanding condition. A pending or declined fit blocks Stage 23.
  - **ROUTING** writing-plans

- [ ] Stage 20: Establish recoverable county forecast origins
  - **Objective** Determine where genuine as-of forecasts can be evaluated against both target releases.
  - **Spec** §§1–2, 6–7
  - **Gap closed** §6 vintage feasibility and cutoff replay.
  - **Consumes** Stage 16 county frame and forecast ledger entries.
  - **Produces** County-by-origin release inventory, eligibility and exclusion report, and separately identified pseudo-real-time coverage.
  - **Exit** Replaying a historical cutoff identifies available features and training labels and traces each scoreable target to both releases. Coverage shortfalls identify which claims can proceed.
  - **ROUTING** writing-plans

- [ ] Stage 21: Judge county economic neighbors
  - **Objective** Decide whether compact county profiles preserve useful independently observed neighbors.
  - **Spec** §3
  - **Gap closed** §3 held-out comparison and decision.
  - **Consumes** Stage 17 qualified benchmark and frozen protocol.
  - **Produces** Reproducible full and compact rankings and a use-specific decision record.
  - **Exit** Independent observations yield paired ranking and stability summaries by origin and support, with the selected representation or an inconclusive finding.
  - **ROUTING** writing-plans

- [ ] Stage 22: Judge county commuting destinations
  - **Objective** Determine whether a directed county interaction improves on gravity for covered origins.
  - **Spec** §4
  - **Gap closed** §4 held-out comparison and decision.
  - **Consumes** Stage 18 qualified panel and protocol, including independently sourced county features.
  - **Produces** Directed rankings and a decision record scoped to the tested periods, places and transfer regime.
  - **Exit** The decision reports origin-level ranking, held-out flow fit, calibration, paired uncertainty and subgroup losses against the frozen reference.
  - **ROUTING** writing-plans

- [ ] Stage 23: Fit and freeze the native-PUMA package
  - **Objective** Deliver the exact predictors and endpoint maps the producer can review for sealed admission.
  - **Spec** §§2, 5
  - **Gap closed** §5 real prediction package and admission disposition.
  - **Consumes** Stage 19 qualified inputs and affirmative fit authorization.
  - **Produces** Frozen package, mapping and calibration receipts, full workplace registry and a separately recorded producer admission disposition.
  - **Exit** Package identities and full-frame predictions reproduce independently of ACS judge cells. An affirmative admission identifies the exact package and evidence members eligible for Stage 24.
  - **ROUTING** writing-plans

- [ ] Stage 24: Judge published native-PUMA commuting shares
  - **Objective** Measure the admitted predictors’ agreement with published shares on covered origins and cells.
  - **Spec** §5
  - **Gap closed** §5 production comparison and interpretation.
  - **Consumes** Stage 23 frozen package and affirmative producer admission.
  - **Produces** Producer opening record, coverage disposition and approved aggregate comparison.
  - **Exit** The record shows either the protocol’s stop reason or the paired origin-average loss difference and its prescribed uncertainty disposition.
  - **ROUTING** writing-plans

- [ ] Stage 25: Compare county forecasts in development
  - **Objective** Select a reference and freeze the county transfer comparison on the qualified origins.
  - **Spec** §§6–7
  - **Gap closed** §6 model comparison and split design, §7 decision preregistration.
  - **Consumes** Stage 20 qualified origins, target releases and cutoff replay.
  - **Produces** Reproducible development forecasts, frozen reference and candidates, holdout manifest and preregistered augmentation and replacement rules.
  - **Exit** Rolling and spatial development runs reproduce eligible predictions, including withheld-county fallbacks. The frozen record identifies the primary vintage, key strata, calibration criterion and noninferiority test before combined-holdout access.
  - **ROUTING** brainstorming

- [ ] Stage 26: Decide whether county features improve or simplify forecasts
  - **Objective** Resolve augmentation and replacement separately on the combined future and spatial holdout.
  - **Spec** §§6–7
  - **Gap closed** §6 held-out evaluation, §7 adoption decisions.
  - **Consumes** Stage 25 frozen models, holdout and decision rules.
  - **Produces** Forecast scorecard and two decisions tied to the evaluated artifact, origins and vintages.
  - **Exit** The scorecard reports both target vintages, paired uncertainty and subgroup calibration and losses. Each decision cites its applicable margin and records adoption, retention of the reference or an inconclusive result.
  - **ROUTING** writing-plans

## Ranked list — Track A

The national growth pilot has no ranked follow-ups.

## Ranked list — Track B

On December 8, 2026, the owner deferred O3 and O4 until a downstream study identifies
an artifact to release or a comparison to rerun. The pilot track has no ranked work
remaining. [Deferred items](deferred_items.md#labor-market-embeddings-roadmap--2026-12-08)

## Stage-spec stamp

> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage N — on plan completion, tick the
> stage and re-validate later stages against what shipped.

Write all new findings under `specs/findings/`. Link each findings document from the roadmap stage or plan that produced it.

## Completion

Review O1 and O2 against their recorded findings and measured costs. Record whether the evidence
supports adoption, retaining the reference or further research for each use. Review O3 and O4
against the releases and reruns that ship, or record the decision to defer them.

### Industry completion

Re-run the gap rubric for §§1–6 against stage findings, implementing plans and recorded deferrals. Check V1–V4 against each study’s decision. For any output proposed for release, verify V5 against the actual scorer, edition, eligible keys, ordering, ties and fallback. Record a retained reference or inconclusive finding when the evidence calls for it. Route supported release and rerun work through O3 and O4. Any unmet requirement needs a new stage or an explicit deferral with its reason.

### Occupation completion

Re-run the gap rubric against §§1–4 and V1–V5 across the accumulated system. Cite the implementing plan and a test or artifact for each finding. Check each release against its population, evidence versions, inputs, eligible keys, score direction, uncertainty and fallback. Record the supported claim and any retained reference separately for each use. An unresolved assignment or inconclusive feasibility finding leaves the affected comparison open until it receives a new stage or an explicit deferral with the reason recorded.

### Geography completion

Re-run the gap rubric over §§1–7 against shipped artifacts, producer decisions and stage findings. Record each study’s population, coverage, uncertainty and decision. A feasibility finding can close an investigation while its comparison remains blocked. Add a stage for each outstanding requirement or record an explicit deferral and reason before retiring the roadmap.

[roles]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/evaluation-protocol.md
[ownership]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/completed/relatedness-artifact.md
[retrieval]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
[replacement]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md
