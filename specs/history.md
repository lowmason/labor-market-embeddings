# Development history

## 1-national-naics-employment-growth — 2026-12-05
Plan: specs/plans/completed/1-national-naics-employment-growth.md · Spec: specs/completed/national-naics-employment-growth.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 1

Differences from the design:
- Deviation (Task 9): the real source run used hash-verified copies for Census inputs after HTTP 403, and addressed official-header, rounding, checkpoint, and lagged-release compatibility as documented in the findings. Source: plan, Task 9.

## 2-state-naics-employment-growth — 2026-12-05
Plan: specs/plans/completed/2-state-naics-employment-growth.md · Spec: specs/completed/state-naics-employment-growth.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 2

Differences from the design:
- Deviation (Task 1): Added a test package marker to prevent a pytest module-name collision with national tests. Source: plan, Task 1.
- Deviation (Task 5): Reused shared reference fitting and extracted additive preprocessing in existing Stage 2 modules so independent predictions survive incomplete fits. Source: plan, Task 5.
- Deviation (Task 7): Published keyed feature subsets per split and added bounded split concurrency for the full study. Source: plan, Task 7.
- Deviation (Task 8): The first combined run stopped on reference parity. Fixed state-profile reduction order, regenerated references, and replayed the combined run to retain inner objective histories. The final replay used three workers under host memory pressure. Source: plan, Task 8.

## 3-synthetic-naics-2022-pairs — 2026-12-05
Plan: specs/plans/completed/3-synthetic-naics-2022-pairs.md · Spec: specs/completed/synthetic-naics-2022-pairs.md (retired)

Differences from the design:
- Deviation (Task 3): The seed lives in the sampling module and the immutable review receipts. Adjudication uses a separate screening revision and preserves the original yield. Source: plan, Task 3.
- Deviation (Task 4): Versioned reports can attach Census-cited confusion evidence and recover original yield from partially ingested attempts through verified origin receipts. Source: plan, Task 4.
- Deviation (Task 5): The isolated checkout used absolute paths for the pinned cached inputs and the durable local artifacts. Codex workers generated the descriptions and two separate model reviewers handled the blind passes. Source: plan, Task 5.

## 4-synthetic-naics-2022-pairs — 2026-12-06
Plan: specs/plans/completed/4-synthetic-naics-2022-pairs.md · Spec: specs/completed/synthetic-naics-2022-pairs.md (retired)

Differences from the design:
- Deviation (Task 2): The shared pilot prompt builder accepts optional slot assignments, with the original pilot behavior covered by existing tests. Source: plan, Task 2.
- Deviation (Task 3): The CLI publishes independent pass locks, the disagreement handoff and the post-label activity packet in separate steps before final qualification. Source: plan, Task 3.
- Deviation (Task 4): The isolated runner uses the pinned upstream method with digest-verified local incumbent Parquets and emits a counts-only envelope. Source: plan, Task 4.
- The approved stop left a verified partial corpus of 2,486 descriptions and a clear Census comparison. Source: specs/synthetic-naics-2022-scale-findings.md.
- Deferred: 1 item. Source: specs/deferred_items.md, § 4-synthetic-naics-2022-pairs.

## 5-synthetic-naics-2022-wave-1-requalification — 2026-12-06
Plan: specs/plans/completed/5-synthetic-naics-2022-wave-1-requalification.md · Spec: specs/completed/synthetic-naics-2022-wave-1-requalification.md (retired)

- The independent audit confirmed both bottled-water activities and the tour exception. The frozen eligible Census evidence fell short on the flavored-still-water contrast, so the cohort held before request export. Source: specs/synthetic-naics-2022-wave-1-requalification-findings.md.
- Deviation (Task 5): Ran the same pytest suite with the worktree's Python 3.12 virtual environment because the default uv cache was write-restricted. All 390 tests passed.
- The original scale backlog item remains open. Source: specs/deferred_items.md, § 4-synthetic-naics-2022-pairs.

## 6-synthetic-naics-2022-wave-3-requalification — 2026-12-06

[Plan](plans/completed/6-synthetic-naics-2022-wave-3-requalification.md)

- The independent design and activity audits confirmed both approved activities for each target. All 50 requests yielded exact, activity-confirmed admissions.
- The isolated process excluded two synthetic rows and verified zero exact and near-duplicate hits in both roles and both arms. The 7,468-row corpus and its qualification replayed byte for byte.
- The standard dispatcher consumed the verified pass and opened wave 4 with 100 batches and 2,500 initial request slots. Subsequent scale work remains on the existing deferred item. [Scale findings](synthetic-naics-2022-scale-findings.md#wave-3-requalification) · [Deferred work](deferred_items.md#4-synthetic-naics-2022-pairs--2026-12-06)

## 7-synthetic-naics-2022-wave-4-requalification — 2026-12-06

[Plan](plans/completed/7-synthetic-naics-2022-wave-4-requalification.md)

- All 25 fresh `561450` requests were mechanically eligible and exactly labeled. The independent activity audit confirmed 12 reporting and 10 rating descriptions, all of which survived Census exclusion.
- The isolated process excluded one synthetic row. The 9,950-row partial corpus and its zero-match Census comparison replayed byte for byte.
- The standard dispatcher opened wave 5 with 100 initial batches and 2,500 request slots. Remaining scale execution stays on the existing backlog item. [Scale findings](synthetic-naics-2022-scale-findings.md#wave-4-requalification) · [Deferred work](deferred_items.md#4-synthetic-naics-2022-pairs--2026-12-06)

## 17-industry-successor-evidence-assignments — 2026-12-08
Plan: specs/plans/completed/17-industry-successor-evidence-assignments.md · Spec: specs/completed/industry-successor-evidence-assignments.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 3

No differences from the design.

## 18-industry-owner-text-retrieval-benchmark — 2026-12-08
Plan: specs/plans/completed/18-industry-owner-text-retrieval-benchmark.md · Spec: specs/completed/industry-owner-text-retrieval-benchmark.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 4

Differences from the design:
- Deviation (Task 1): The pinned descriptions workbook had 932 cross-reference headings without destination clauses. The receipt records the coverage gap. Fixture clauses verified the directional parser. Source: plan, Task 1.
- Deviation (Task 6): The attached worktree resolves the predecessor Git object through the original naics-embedder checkout. Two offline locked CPU replays used the cached pinned MiniLM and matched on semantic and ranking digests. Source: plan, Task 6.
- Deviation (Task 7): The owner kept both completed drafts ready for private routing. Successor admissions, operational scores and the adjudication precision and comparator freeze remain open. → item: 18-industry-owner-text-retrieval-benchmark. Source: plan, Task 7.
- Deferred: 2 items. Source: specs/deferred_items.md, § 18-industry-owner-text-retrieval-benchmark.

## 19-industry-naics-shortlist-comparison — 2026-12-08
Plan: specs/plans/completed/19-industry-naics-shortlist-comparison.md · Spec: specs/completed/industry-naics-shortlist-comparison.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 5

Differences from the design:
- Deviation (Task 2): The reranker shares a canonical content check with the Stage 4 candidate loader. The manifest binds workbook basenames, so public replay uses the established names. Source: plan, Task 2.
- Deviation (Task 3): Stage 5 binds the selected Stage 4 reference with an optional case-level replay digest. The final review kept the attribution control outside challenger selection. Source: plan, Task 3.
- Deviation (Task 5): The runner reuses the Stage 4 byte journal and supports assigned-only reference and learned-arm execution. Approved runtime stays in the private journal. A wholly unscorable calibration arm refers every case without aborting other arms. Source: plan, Task 5.
- Deviation (Task 6): The Stage 4 and Stage 5 public paths replayed using cached model snapshots and authenticated workbooks. Operational fit and scoring had zero admitted operations, so the findings record the exact evidence still required. Both Plan 18 items remain open. → item: 19-industry-naics-shortlist-comparison. Source: plan, Task 6.
- Deferred: 5 items. Source: specs/deferred_items.md, § 19-industry-naics-shortlist-comparison.

## 20-industry-shared-employer-judge-qualification — 2026-12-08
Plan: specs/plans/completed/20-industry-shared-employer-judge-qualification.md · Spec: specs/completed/industry-shared-employer-judge-qualification.md (retired) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 6

Differences from the design:
- Ruling: Task 3 rejects additional null moves that change the multi-industry marginal m by code. Spec §2: “Use the development-qualified common count basis to estimate expected co-occurrence under an employer portfolio degree-conditioned null that preserves industry marginals.” The plan's collision-only proposal does not by itself implement this invariant. This can reduce switch acceptance or reachable state space. An operational result must demonstrate the existing mixing and budget screens or remain pending.
- Deviation (Task 3): Same-mask proposals also reject swaps across different same-year multi-industry eligibility. This preserves the multi-industry marginal, reduces reachable states and can lower acceptance. The operational checks and feasibility requirement remain in force. Source: plan, Task 3.
- Deviation (Task 5): Documentary replay and authored admission flows completed. Three producer request drafts are ready for private routing. No authority was available for dispatch or operational scoring. The independent live enrollment and reducer require the approved release scope. → item: 20-industry-shared-employer-judge-qualification. Source: plan, Task 5.
- Deviation (Task 6): The findings and handoff carry a pending qualification because no authorized measurements, freeze or practical margin were available. The planned exit permits this disposition. → item: 20-industry-shared-employer-judge-qualification. Source: plan, Task 6.
- Final review correction: The reduced precision design shares the full-sample confirmation point and frozen support. Only the reduced bootstrap draws use the separate seed stage. Source: Stage 6 findings.
- Deferred: 3 items. Source: specs/deferred_items.md, § 20-industry-shared-employer-judge-qualification.

## 21-occupation-spec — 2026-12-08
Plan: specs/plans/completed/21-occupation-spec.md · Spec: specs/occupation/occupation-spec.md (live) · Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 9

Differences from the design:
- Ruling (Task 1). The specification requires a pin for each content release. Direct BLS workbook downloads returned HTTP 403. The catalog pins the Census-hosted definitions and published April 2020 BLS corrections, plus the dated archived Direct Match Title workbook. Publisher errata checks support the pinned releases. Byte equivalence with the current canonical downloads remains unresolved. → item: 21-occupation-spec.
- Deviation (Task 4): The pinned producer protocol at `bfc7fb1` supplies sections 8–10. The Related Occupations reference uses the publisher's 26.3 release metadata. The 25.1 archive supplies the separate O*NET profiles. Consumer assignments for Stages 10–12 remain open. → item: 21-occupation-spec. Source: plan, Task 4.
- Deviation (Task 5): The attached worktree used an absolute producer root. The verified replay uses a fixed 65,536-row Parquet group size and dedicated output paths. The occupation test package gives its runner tests a distinct import name. Source: plan, Task 5.
- Final review. The inventory requires an approved scoped ancestor assignment when checking eligibility. Census aggregation rejects null observation IDs before grouping. The regressions passed on the final implementation, and the public bundle manifest stayed identical.
- Deferred: 4 items. Source: specs/deferred_items.md, § 21-occupation-spec.
