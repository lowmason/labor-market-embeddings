# Geographic relatedness and county employment forecasting roadmap

> For agentic workers: REQUIRED SKILL: derive-roadmap — resume via its
> reconcile step; route each unticked stage per its ROUTING line; never plan
> this document wholesale.

## Gap analysis

Source: [Approved geography specification](geography-spec.md). The audit covers this repository’s source, tests, configuration and study findings, plus the producer’s public geography build, calibration finding and fixture implementation. The producer owns evidence assignments and admission. This repository owns candidate fitting and comparison records. [Parent ownership decision](../labor-market-embeddings.md)

| Req | Verdict | Evidence and remaining work |
| --- | --- | --- |
| §1 | out-of-repo | The producer built the [county frame and membership edges](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/stage-5-geography-reference-build.md) and [reconciled historical blocks to role-specific PUMAs](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/geography-flow-historical-calibration.md). Consumer joins, exposure aggregation and vintage losses still need verification on each study population. |
| §2 | out-of-repo | The [commuting protocol](geography-flow.md) assigns the ACS panel to a named consumer. County assignments and the cross-study overlap ledger remain open. |
| §3 | missing | No county composition benchmark or independently judged shortlist found in local source, tests or findings. |
| §4 | missing | The producer’s historical flow finding qualifies 2015 jobs for PUMA calibration. No local county destination-ranking evaluation or assigned county judging panel was found. |
| §5 | implemented-differently | The producer’s [Plan 32](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/plans/completed/32-geography-flow.md#later-opening-gate) implements a fixture judge. Its [historical qualification](https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/findings/geography-flow-historical-calibration.md) documents real mapping losses and the missing 2014 jobs total. A fitted real package, admission and a sealed comparison are outstanding. |
| §6 | missing | The [state × industry pilot](../labor-market-embeddings-stage-2-findings.md#panel-and-qualification) uses annual statewide releases. No county-quarter vintage replay or county transfer benchmark was found. |
| §7 | missing | The state pilot records a decision for state–industry pairs. No county augmentation or replacement decision was found. |

## Stages

The project owner approved this 11-stage partition on December 7, 2026.

The order follows the spec’s rollout rule. Verify evidence before fitting and freeze comparisons before judging. Stages 2–5 can proceed independently after Stage 1. Each can end with a documented coverage or permission gap. Only its own comparison waits for that gap to close. The numbers give an order for ready work without assigning a higher value to one study.

- [ ] Stage 1: Establish geographic keys and consumer evidence roles
      Objective: Make each study’s eligible places and permitted inputs traceable to producer records.
      Spec: §§1–2
      Gap closed: §1 shared identity and aggregation checks, §2 evidence inventory.
      Consumes: Approved geography spec, producer geography bundle and named source decisions.
      Produces: Versioned frame and endpoint checks, exposure reconciliation and an evidence ledger keyed by study, source, vintage and role.
      Exit: Real records reconcile county membership, internal flows and unmapped mass. The ledger distinguishes granted and pending uses and identifies overlap requiring review.
      ROUTING: writing-plans

- [ ] Stage 2: Qualify independent county composition evidence
      Objective: Determine which counties and observations can support an independent neighbor judgment.
      Spec: §§1–3
      Gap closed: §3 benchmark eligibility and comparison design.
      Consumes: Stage 1 frame and composition ledger entries.
      Produces: A finding on producer assignments, eligible training and judging tables, support and temporal independence, plus a frozen comparison protocol if qualified.
      Exit: The finding identifies a reproducible benchmark or the specific missing evidence. A qualified protocol fixes shortlist, ties, strata and useful performance before judging.
      ROUTING: brainstorming

- [ ] Stage 3: Establish county commuting coverage
      Objective: Identify which LODES origins, destinations and periods can support a directed ranking claim.
      Spec: §§1–2, 4
      Gap closed: §4 panel qualification and holdout design.
      Consumes: Stage 1 frame and commuting ledger entries.
      Produces: A state-year coverage and overlap finding, with a qualified county panel and frozen comparison protocol where supported.
      Exit: The finding reconciles main and auxiliary flows, missing coverage and the 2015 calibration overlap. A qualified protocol fixes available endpoint features, spatial and later-year splits, leakage checks and useful gains.
      ROUTING: brainstorming

- [ ] Stage 4: Resolve native-PUMA fit eligibility
      Objective: Establish whether the producer can authorize calibration on the full workplace frame.
      Spec: §§1–2, 5
      Gap closed: §5 historical input qualification and fit disposition.
      Consumes: Stage 1 PUMA identities and ledger, historical calibration finding and approved commuting protocol.
      Produces: A fit-readiness finding covering Northwest Hills, historical mapping loss and population differences, with the producer’s fit disposition.
      Exit: The finding cites either the disclosure-cleared jobs evidence and authorization for a specific fit, or the precise outstanding condition. A pending or declined fit blocks Stage 8.
      ROUTING: writing-plans

- [ ] Stage 5: Establish recoverable county forecast origins
      Objective: Determine where genuine as-of forecasts can be evaluated against both target releases.
      Spec: §§1–2, 6–7
      Gap closed: §6 vintage feasibility and cutoff replay.
      Consumes: Stage 1 county frame and forecast ledger entries.
      Produces: County-by-origin release inventory, eligibility and exclusion report, and separately identified pseudo-real-time coverage.
      Exit: Replaying a historical cutoff identifies available features and training labels and traces each scoreable target to both releases. Coverage shortfalls identify which claims can proceed.
      ROUTING: writing-plans

- [ ] Stage 6: Judge county economic neighbors
      Objective: Decide whether compact county profiles preserve useful independently observed neighbors.
      Spec: §3
      Gap closed: §3 held-out comparison and decision.
      Consumes: Stage 2 qualified benchmark and frozen protocol.
      Produces: Reproducible full and compact rankings and a use-specific decision record.
      Exit: Independent observations yield paired ranking and stability summaries by origin and support, with the selected representation or an inconclusive finding.
      ROUTING: writing-plans

- [ ] Stage 7: Judge county commuting destinations
      Objective: Determine whether a directed county interaction improves on gravity for covered origins.
      Spec: §4
      Gap closed: §4 held-out comparison and decision.
      Consumes: Stage 3 qualified panel and protocol, including independently sourced county features.
      Produces: Directed rankings and a decision record scoped to the tested periods, places and transfer regime.
      Exit: The decision reports origin-level ranking, held-out flow fit, calibration, paired uncertainty and subgroup losses against the frozen reference.
      ROUTING: writing-plans

- [ ] Stage 8: Fit and freeze the native-PUMA package
      Objective: Deliver the exact predictors and endpoint maps the producer can review for sealed admission.
      Spec: §§2, 5
      Gap closed: §5 real prediction package and admission disposition.
      Consumes: Stage 4 qualified inputs and affirmative fit authorization.
      Produces: Frozen package, mapping and calibration receipts, full workplace registry and a separately recorded producer admission disposition.
      Exit: Package identities and full-frame predictions reproduce independently of ACS judge cells. An affirmative admission identifies the exact package and evidence members eligible for Stage 9.
      ROUTING: writing-plans

- [ ] Stage 9: Judge published native-PUMA commuting shares
      Objective: Measure the admitted predictors’ agreement with published shares on covered origins and cells.
      Spec: §5
      Gap closed: §5 production comparison and interpretation.
      Consumes: Stage 8 frozen package and affirmative producer admission.
      Produces: Producer opening record, coverage disposition and approved aggregate comparison.
      Exit: The record shows either the protocol’s stop reason or the paired origin-average loss difference and its prescribed uncertainty disposition.
      ROUTING: writing-plans

- [ ] Stage 10: Compare county forecasts in development
      Objective: Select a reference and freeze the county transfer comparison on the qualified origins.
      Spec: §§6–7
      Gap closed: §6 model comparison and split design, §7 decision preregistration.
      Consumes: Stage 5 qualified origins, target releases and cutoff replay.
      Produces: Reproducible development forecasts, frozen reference and candidates, holdout manifest and preregistered augmentation and replacement rules.
      Exit: Rolling and spatial development runs reproduce eligible predictions, including withheld-county fallbacks. The frozen record identifies the primary vintage, key strata, calibration criterion and noninferiority test before combined-holdout access.
      ROUTING: brainstorming

- [ ] Stage 11: Decide whether county features improve or simplify forecasts
      Objective: Resolve augmentation and replacement separately on the combined future and spatial holdout.
      Spec: §§6–7
      Gap closed: §6 held-out evaluation, §7 adoption decisions.
      Consumes: Stage 10 frozen models, holdout and decision rules.
      Produces: Forecast scorecard and two decisions tied to the evaluated artifact, origins and vintages.
      Exit: The scorecard reports both target vintages, paired uncertainty and subgroup calibration and losses. Each decision cites its applicable margin and records adoption, retention of the reference or an inconclusive result.
      ROUTING: writing-plans

## Stage-spec stamp

> Roadmap: specs/geography/geography-roadmap.md, Stage N — on plan completion, tick the stage and re-validate later stages against what shipped.

## Completion

Re-run the gap rubric over §§1–7 against shipped artifacts, producer decisions and stage findings. Record each study’s population, coverage, uncertainty and decision. A feasibility finding can close an investigation while its comparison remains blocked. Add a stage for each outstanding requirement or record an explicit deferral and reason before retiring the roadmap.
