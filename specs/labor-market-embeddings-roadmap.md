# Labor-market embeddings roadmap

> For agentic workers: REQUIRED SKILL: derive-roadmap — resume via its
> reconcile step; route each unticked stage per its ROUTING line; never plan
> this document wholesale.

**Approved by the project owner · December 5, 2026.** Start with national NAICS employment
growth, then investigate NAICS × geography embeddings. Schedule versioned releases and automated
reruns after both pilots. The consolidated specification describes the other research uses.

## Outcomes

Source: [Labor-market embedding specification](labor-market-embeddings.md) and the owner’s
December 5 priorities.

Choices made:

- Implement from scratch in `labor-market-embeddings`. Limit PyTorch to Hugging Face integration.
- Start with the economic use of NAICS embeddings. Investigate one vector per industry–place pair next.

| # | Outcome | Spec | Track | Rank | Cost (estimate or basis) |
| --- | --- | --- | --- | --- | --- |
| O1 | A measured result on whether NAICS embeddings improve national private-employment growth forecasts alongside the hierarchy reference. | §3 | A | 1 | The predecessor’s reference panel had 2,940 code-year rows. The pilot measures runtime and the cost of qualifying additional years. |
| O2 | A measured result on whether industry–place vectors improve local industry-employment growth forecasts beyond separate industry and place features. | §9 | B | 1 | Public annual QCEW files cover multiple aggregation levels. The pilot measures panel volume, disclosed coverage and runtime at the chosen grain. |
| O3 | Versioned releases for artifacts that the pilot evidence supports. | none | B | After both pilots | Scope depends on the supported artifacts and their inputs. |
| O4 | Automated reruns of the selected economic comparisons. | none | B | After both pilots | Scope depends on the measured run costs and data dependencies. |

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
  - **Produces** A national panel, a reference forecast comparison and `specs/labor-market-embeddings-stage-1-findings.md`.
  - **Exit** A real-data comparison records eligible years and industries, reference and augmented errors on common rows, forward-time and industry-group results to the extent supported, and elapsed run time. Record an inconclusive result when the panel cannot distinguish a practically useful gain.
  - **Leaves out** Industry–place pairs go to Stage 2. Versioned releases and automated reruns go to O3 and O4 after both pilots.
  - **ROUTING** brainstorming.

  > Stage 1: COMPLETE (2026-12-05) — implemented by plan 1 (specs/plans/completed/1-national-naics-employment-growth.md). Its Handoff section names what Stage 2 consumes.

  - **Known-industry follow-ups** At 16 PCA components, training on all 20,788 pairs improved RMSE by 0.0161% over the four-pair recipe, with a sign reversal when one origin was omitted. In the width sweep, four-pair adaptation at 32 components had the lowest embedding-arm RMSE (8.23345), 1.05% below one-hot ridge and above zero growth (8.22891). The Stage 1 decision remains inconclusive. [Follow-up findings](labor-market-embeddings-stage-1-findings.md#known-industry-follow-ups)

- [x] Stage 2 — Industry–place features for local growth
  - **Objective** Test whether one vector per industry–place pair adds value to a local employment-growth model.
  - **Outcomes** O2.
  - **Track** B.
  - **Consumes** [Stage 1 findings and follow-ups](labor-market-embeddings-stage-1-findings.md), disclosed QCEW industry-by-place series, and a qualified geography frame and industry vintage. Stage 2 starts with local coverage qualification and a local reference comparison. Use the national width results as sensitivity settings if industry vectors are reused. [Plan 1 handoff](plans/completed/1-national-naics-employment-growth.md#handoff-to-later-stages), reconciled December 5, 2026.
  - **Produces** A coverage finding, an eligible local comparison and `specs/labor-market-embeddings-stage-2-findings.md`.
  - **Coverage checkpoint** The owner selected state × six-digit NAICS. The 2012–2025 stable-industry QCEW panel supports 30,647 distinct known pairs and 31,142 distinct held-out combinations across seven origins. The broader 2022–2025 window supports one descriptive origin. [Stage 2 coverage finding](labor-market-embeddings-stage-2-findings.md)
  - **Exit** Record observed coverage and chosen grain, paired forecast errors and elapsed run time on qualified data. Distinguish future observations of known pairs from held-out combinations. If the data cannot support a comparison, report the measured coverage and the specific evidence needed to proceed.
  - **Leaves out** Versioned releases and automated reruns go to O3 and O4 after both pilots.
  - **ROUTING** brainstorming.

  > Stage 2: COMPLETE (2026-12-05) — implemented by plan 2 (specs/plans/completed/2-state-naics-employment-growth.md).

  - **Pilot decision** Retain the selected reference for both evaluation regimes. Across seven forecast origins, the joint model lowered RMSE by 0.00125% for known pairs and 0.00245% for held-out combinations. Both gains fell below the 2% threshold. [Stage 2 results](labor-market-embeddings-stage-2-findings.md#paired-forecast-errors-and-decisions)

## Ranked list — Track A

The shared follow-up is on Track B’s ranked list so it follows both pilots.

## Ranked list — Track B

Approved for consideration after both pilots. Set the order from the pilot findings.

1. O3 — Versioned releases for supported artifacts.
2. O4 — Automated reruns of the selected comparisons.

## Stage-spec stamp

> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage N — on plan completion, tick the
> stage and re-validate later stages against what shipped.

## Completion

Review O1 and O2 against their recorded findings and measured costs. Record whether the evidence
supports adoption, retaining the reference or further research for each use. Review O3 and O4
against the releases and reruns that ship, or record the decision to defer them.
