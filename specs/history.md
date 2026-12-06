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
