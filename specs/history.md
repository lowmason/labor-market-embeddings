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
