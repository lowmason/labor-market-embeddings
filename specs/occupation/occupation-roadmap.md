# SOC 2018 occupation roadmap

> For agentic workers: REQUIRED SKILL: derive-roadmap — resume via its
> reconcile step; route each unticked stage per its ROUTING line; never plan
> this document wholesale.

## Gap analysis

Source: [Approved occupation specification](occupation-spec.md), §§1–4 and V1–V5. The owner approved the three study designs and the seven-stage partition on December 7, 2026.

| Req | Verdict | Evidence | Remaining work |
| --- | --- | --- | --- |
| §1 | missing | No SOC consumer in `src/`, `config/` or `tests/`. The spec’s producer inventory identifies the Stage 4 hierarchy. | Pin occupation content and mappings, then verify evidence roles by consumer and partition. |
| §2 | missing | No occupation retrieval benchmark or scorer found in those directories. Producer Stage 35 covers titles. | Recover duties, obtain blinded job judgments and evaluate a coder’s shortlist. |
| §3 | missing | No occupation-pair ranking or judging pipeline found. Producer Stage 38 supplies a national staffing panel. | Develop rankings independently and establish which external criterion can judge each claim. |
| §4 | missing | No linked-worker prediction study found. Producer Stage 11 released descriptive flows. | Secure a person-level assignment, reconcile the eligible panel and compare forecasts. |

## Stages

The order follows the spec’s rollout. Shared SOC identity comes first. Stages 2–4 can then proceed independently, in the spec’s listed order when several are ready. Each produces a feasibility finding even if evidence is unavailable. Each comparison (Stages 5–7) consumes only its own qualifying finding and carries its own release decision. Before opening any sealed judge, freeze the candidate, strongest eligible reference, support, practical margins and uncertainty procedure under V1.

- [ ] Stage 1: Fix SOC identity and evidence roles
      Objective: Give each study a reproducible occupation universe and a record of what evidence it may use.
      Spec: §1, V1
      Gap closed: §1 shared catalog and source lineage.
      Consumes: Approved spec and its producer manifest references.
      Produces: Versioned SOC catalog, O*NET and Census mapping records, and a source-role inventory keyed by use, release and partition.
      Exit: The catalog reconciles to 867 detailed codes. Mapping coverage, ambiguous codes, shared upstream inputs and unresolved assignments are visible for each use.
      ROUTING: writing-plans

- [ ] Stage 2: Establish the real-job benchmark
      Objective: Determine which jobs can support an independent judgment of acceptable SOC codes.
      Spec: §§1–2, V1–V2
      Gap closed: §2 benchmark and leakage checks.
      Consumes: Stage 1 catalog and retrieval source inventory.
      Produces: A coverage and adjudication finding and, where qualified, a job benchmark with separate development, calibration and sealed partitions.
      Exit: The finding reconciles source cases to recovered duties, blinded double-coded jobs, acceptable alternatives and referrals. It reports coder agreement, template and employer overlap, and the population eligible for scoring.
      ROUTING: brainstorming

- [ ] Stage 3: Qualify relatedness criteria
      Objective: Establish the claim each occupation-pair criterion can judge.
      Spec: §§1, 3, V1, V3
      Gap closed: §3 independent development and judging protocol.
      Consumes: Stage 1 relatedness inventory and the producer’s Stage 38 manifest and reconciliation.
      Produces: A finding on independent work-content evidence, an independent development-source assignment and a prespecified staffing scoring protocol, with unresolved items identified.
      Exit: The finding identifies which comparisons may proceed. The protocol reserves the adopted three-digit OEWS panel and all derivatives for evaluation only, excluding training, negative mining, curriculum, tuning and model selection. It fixes common support, missing-cell handling, normalization and scoring before access to judge values. The four-digit panel serves only as a coverage diagnostic.
      ROUTING: brainstorming

- [ ] Stage 4: Qualify the linked-worker prediction panel
      Objective: Determine whether CPS can support the three next-month outcomes at the observed occupation grain.
      Spec: §§1, 4, V1, V4
      Gap closed: §4 prediction assignment and panel feasibility.
      Consumes: Stage 1 CPS inventory and Census mapping records, plus producer Stage 11 documentation.
      Produces: A feasibility finding and, conditional on a person-level prediction assignment, a reconciled employed-origin panel and split manifest.
      Exit: The finding records the assignment disposition. For an admitted panel it reconciles all three classes, unlinked and unresolved records, longitudinal weights and switch sensitivity by employer continuity. Otherwise it identifies the missing permission or fields.
      ROUTING: writing-plans

- [ ] Stage 5: Evaluate the coder’s shortlist
      Objective: Decide whether the candidate improves acceptable-code retrieval at a useful human review workload.
      Spec: §§1–2, V1–V2, V5
      Gap closed: §2 comparison and release.
      Consumes: Stage 2 admitted benchmark, assigned partitions and Stage 1 catalog.
      Produces: A frozen full-catalog retriever and reference comparison, with a retrieval-specific decision record.
      Exit: Equivalent list and paragraph inputs give identical full rankings. Sealed results report acceptable-code accuracy, shortlist recall ceiling, referral workload and cost with paired uncertainty. Agency-code agreement has its own denominator.
      ROUTING: writing-plans

- [ ] Stage 6: Evaluate frozen occupation rankings
      Objective: Measure how well independently developed rankings recover each qualified external criterion.
      Spec: §§1, 3, V1, V3, V5
      Gap closed: §3 ranking comparison and claim scope.
      Consumes: Stage 3 independent development assignment and signed protocol for each eligible judge, plus Stage 1 catalog and profiles.
      Produces: Frozen symmetric rankings and a relatedness decision record for each supported claim.
      Exit: A dated freeze precedes judging. The comparison reports equal-anchor graded nDCG, Recall@k, paired uncertainty and support losses against the strongest eligible reference. OEWS results reconcile anchor and pair counts to Stage 38 and support only a national industry-staffing claim. A work-content claim requires its own independent criterion.
      ROUTING: writing-plans

- [ ] Stage 7: Evaluate occupation features for worker prediction
      Objective: Determine whether occupation features replace or augment the strongest occupation-effects reference.
      Spec: §§1, 4, V1, V4–V5
      Gap closed: §4 matched forecast comparison and release.
      Consumes: Stage 4 assigned person-level panel and split manifest, plus Stage 1 mappings and eligible features.
      Produces: A matched prediction comparison and a decision to replace, augment, retain the reference or report inconclusive evidence.
      Exit: Paired survey-weighted losses and calibration are reported for later months and separately for withheld occupations, with repeated people grouped and fallback cases identified. The decision uses margins frozen before judging and records uncertainty on common workers.
      ROUTING: writing-plans

## Stage-spec stamp

> Roadmap: specs/occupation/occupation-roadmap.md, Stage N — on plan completion, tick the stage and re-validate later stages against what shipped.

## Completion

Re-run the gap rubric against §§1–4 and V1–V5 across the accumulated system. Cite the implementing plan and a test or artifact for each finding. Check each release against its population, evidence versions, inputs, eligible keys, score direction, uncertainty and fallback. Record the supported claim and any retained reference separately for each use. An unresolved assignment or inconclusive feasibility finding leaves the affected comparison open until it receives a new stage or an explicit deferral with the reason recorded.
