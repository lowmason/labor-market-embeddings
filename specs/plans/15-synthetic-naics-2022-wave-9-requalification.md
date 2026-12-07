# Synthetic 2022 NAICS Wave 9 Requalification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox syntax for tracking.

**Goal.** Clear the Wave 9 Census hold and open Wave 10 initial dispatch after an independent replay verifies semantic qualification and zero exact and near-duplicate Census matches.

**Architecture.** Reproduce the held Wave 9 checkpoint, then apply one deletion-only pass using the pinned isolated comparator. Requalify the surviving selection and bind Wave 10 dispatch to the independently replayed release and independently audited request design.

**Tech stack.** Python, Polars, pytest, the synthetic NAICS scale ledger and the pinned Census leakage comparator.

**Spec.** [Plan 4 scale continuation](completed/4-synthetic-naics-2022-pairs.md), the [Wave 9 stop](../synthetic-naics-2022-scale-findings.md#wave-9-generation-and-qualification), and [Plan 14 mixed-match requalification](14-synthetic-naics-2022-wave-8-requalification.md).

## Global constraints

- Freeze the 2022 six-digit NAICS manifest, eligible references, configuration, Census role inventory, baseline and comparison method. Preserve the Wave 9 held checkpoint and all 24,379 attempts, including excluded descriptions, for later global collision screening. Keep the approved predecessor and Wave 9 execution ledgers immutable.
- Keep Census evidence counts-only. The isolated worker may publish aggregate arm and role counts, a single aggregate synthetic exclusion total and artifact-level digests. Release the ordinary synthetic survivor selection only after its in-process protection checks pass. Keep Census text, row identifiers and hashes, matching synthetic IDs, scores, contributor maps, per-code Census counts, exclusion diffs and newly vacant slot lists out of logs, receipts and review or design packets. Use only frozen eligible references and ordinary synthetic evidence for design and review.
- Preserve all 19,833 Plan 14 rows field for field, including `623990` slots 22 and 25. Preserve every surviving Wave 9 row's fields, all 900 opened codes, independently qualified activity evidence and scope exceptions, all 14 resolved recurring pairs, and fixed first-round rate gates. Report quota gaps in aggregate.
- Keep model fitting, embeddings and tuning out of scope. Stop at verified initial Wave 10 dispatch. Wave 10 response generation and qualification are a later execution step.

## Review focus

- One matched Census record can have multiple synthetic contributors, and contributors can overlap across roles or methods. Task 2 tests both cases and checks the exact validation and near test counts separately.
- A changed template, candidate handoff or baseline can appear internally consistent. Tasks 1 and 2 test rejection against trusted pins before attribution.
- A zero-match selection can lose an exact witness, a scope exception or the last support for an activity. Tasks 2 and 3 test that each case holds dispatch.
- Exclusion can be accidentally undone by ordinary ledger replay. Task 3 tests persistent selection eligibility and preservation of excluded text in full attempt history.
- A caller can supply a new approval digest that matches a substituted approval. Task 4 tests authentication against independent pins on both export and reopen.

## Decisions

- Proposed for approval. Apply one deletion-only pass across the frozen held selection. Allow quota-only deficits when all semantic, coverage and rate safeguards pass. Hold for a separate remediation decision if a contributor cannot be removed within those safeguards or any match remains.
- Proposed for approval. Require independent cold replay before Wave 10 design approval and dispatch. End execution at an initial export that a new process reopens byte for byte.

## Task 1. Bind and reproduce the held Wave 9 checkpoint

**Files and interface.** Add `src/labor_market_embeddings/synthetic_naics/scale_wave9_requalification.py` and `tests/synthetic_naics/test_scale_wave9_requalification.py`. Implement `verify_wave9_stop(artifact_root: Path) -> Wave9Stop`. It returns the verified held assembly, release, full attempt ledger, frozen inputs and protection inventory for Tasks 2–4. Use `artifacts/synthetic-naics/scale-2022-wave9-requalification/` as the scoped run ledger.

- [ ] Add failing tests for swapped tranche or wave, altered or missing pins, a changed arm or role inventory, and either of the two nonzero cells moving to another role or match type. Check that failures leave the scoped run unpublished.
- [ ] Load through `scale_wave9_execution.verified_execution` against the existing Wave 9 run. Verify terminal `w009-r2-repair` qualification `pass`, both accepted tranches (2,500 initial and 242 repair attempts), all 24,379 historical attempts, and 22,232 unique selected descriptions across 900 opened codes. Reconcile 19,833 unchanged Plan 14 rows and 2,399 Wave 9 rows, with 268 opened gaps and 2,800 unopened slots.
- [ ] Build protection from the verified synthetic evidence before exclusion. Bind all predecessor IDs and 900 opened codes, all required incumbent witnesses, and accepted exact close-code witness groups for all applicable sides of the 14 resolved recurring pairs. Include the Wave 9 repair evidence for `325611`–`325620` and `332618`–`332999`. For each Wave 9 code, require surviving independently confirmed support for at least two distinct activities or for the approved exception's cited activity. Verify the protection inventory against the held selection.
- [ ] Rebuild the held assembly and release in a fresh ledger context and run the isolated comparator on the canonical held handoff. Verify byte equality with the held artifacts and the exact matrix below. The baseline has zero added candidates and the augmented arm has 22,232. Hold if any pin, inventory or count differs.
- [ ] Run `.venv/bin/python -m pytest -q tests/synthetic_naics/test_scale_wave9_requalification.py`. Commit the verified-input checkpoint after the tests pass.

| Arm | Role | Census records | Exact | Near duplicate |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 1 | 0 |
| Augmented | Test | 3,013 | 0 | 1 |

Paths below are relative to `artifacts/synthetic-naics/`. Within `scale-2022-wave9-execution/`, **assembly** denotes `assemblies/2ee86418c574291fb2b99cee1a507a35ac2873c8b0d71500ea1b0260d06c505d/` and **release** denotes `releases/262e13bf157dc5365bd48545cdadad90d6a7882403be6ae08912b64f5787769a/`.

| Anchor | Expected SHA-256 |
| --- | --- |
| `scale-2022-wave8-requalification/scoped-pass/receipt.json` | `9491d1b17a19ffcb4b971567e4309d8f7989f0921c02cbf4c09a0f0a52b53255` |
| `scale-2022-wave9-execution/requests/w009-r1-initial/receipt.json` | `df2725016fca93ec4673fd63d1a71897119734feb5761db29d1e8771870d095c` |
| `scale-2022-wave9-execution/requests/w009-r2-repair/receipt.json` | `4664b414cd78a52e1630acf0c5a1fd8f8b41ec7aeb28094344c2f95611cff5c4` |
| `scale-2022-wave9-execution/qualifications/w009-r2-repair/receipt.json` | `63563204033a52ec13bb64145f296517e222e2856405e1e7ca99fab21b570be3` |
| Assembly `receipt.json` | `3b65b7a34d2c0ff9f0824ad84d840941a55f487633c378ce8c3a1ceb09d080d8` |
| Assembly `candidates.jsonl` | `78708b6d057a3f1201c212655017c16c5a146455720003750cfda01728e49473` |
| Assembly `comparison-template.json` | `31accc7693d42b5a00a4dd305cd367c05b9897a2b4cb70e6420f84b5411a8b00` |
| Release `receipt.json` | `f9591f40f9e018ce5a63ef78bfead8fd33c0cb291b45ccff9a6c1d10e9fe2f07` |
| Release `corpus.parquet` | `a547900694d71ae0913cc3d75ff1a62b19ef8fcfc39cceb6ac6cc6c710792061` |
| Release `report.json` | `b02afa001549ae1e17ed8a6e64af35e9f97462035e46094eefabf06433f2d087` |
| `scale-2022-wave9-handoffs/round-2/comparison.json` | `b94ed812e942e8c08bcbc49b72068d77aa5ac76d0eb0486dbd8fe5181b19ba51` |
| `scale-2022-wave9-handoffs/round-2/verified-replay.json` | `1f2e9cd27987bbdedb70c5795f393d6db1d110805297851bb279769db5bd6ebe` |
| `scale-2022/manifest.parquet` | `baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195` |
| `scale-2022/references.parquet` | `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125` |
| `scale-2022/config.json` | `a8061cdf9ea0b1d43573950acbd07ff15daec2829e96b7f58d8e3f0d14ef1fe4` |

## Task 2. Reconcile the exact validation and near test matches inside isolation

**Files and interface.** Extend `src/labor_market_embeddings/synthetic_naics/scale_release.py` and `tests/synthetic_naics/test_scale_release.py`. Add `run_wave9_contributor_exclusion(candidates_path: Path, template_path: Path, data_dir: Path, roles_csv: Path, upstream_repo: Path, *, stop: Wave9Stop) -> tuple[bytes, dict]`. Return canonical survivor bytes and a closed-schema aggregate receipt, both bound to the held handoff and protection inventory.

- [ ] Add failing fictional-fixture tests for multiple contributors to one exact query, a contributor hit by both methods or roles, whole-description segmentation, the pinned near threshold, incomplete attribution, input substitution, residual matches and suppression of protected text in exceptions. A contributor counted twice by the raw checks must be excluded once. Exercise loss of a predecessor or required witness, an activity or exception, and whole-code coverage. Each must produce only a sanitized hold.
- [ ] Reuse the Plan 14 isolation boundary, handoff verification, `_comparison_inputs` and `_exclude_contributors`. Authenticate candidate bytes, comparison template, assembly, protection inventory and the 22,232-row input before opening protected source data. Verify the frozen input and baseline digests through the held comparison receipt and the existing upstream checks. Use `verify_role_leakage` at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. Keep one normalized whole-description segment per synthetic candidate, exact whole-word containment and binary character-within-word trigram Jaccard at the pinned 0.90 cutoff.
- [ ] In the child process, remove the union of rows flagged by the exact and near checks. Recount contributor-only queries and reconcile the entire augmented matrix, including validation exact = 1 and test near = 1. Derive the excluded-row count independently. Require zero exact and near matches among survivors in both roles, reconcile `22,232 = survivors + excluded`, and run all protection checks before emitting bytes. Publish one bound survivor artifact and its aggregate receipt. Return a sanitized hold if any check fails.
- [ ] Run `.venv/bin/python -m pytest -q tests/synthetic_naics/test_scale_release.py`. Confirm earlier comparator entry points still pass their fixture contracts. Commit the isolation checkpoint and run the single bound live exclusion.

## Task 3. Requalify the survivors and obtain independent replay

**Files and interfaces.** Add `src/labor_market_embeddings/synthetic_naics/scale_wave9_requalification_release.py` and `tests/synthetic_naics/test_scale_wave9_requalification_release.py`. Implement `qualify_survivors(stop: Wave9Stop, survivor_bytes: bytes, exclusion_receipt: dict, run: Path) -> Path` and `independent_replay(stop: Wave9Stop, run: Path, reviewer_id: str) -> dict`. The qualification receipt binds the survivor assembly, corpus, report, exclusion receipt and fresh comparison.

- [ ] Add failing tests for a rewritten or reordered selection, an unexplained deletion, an excluded candidate re-entering selection, a missing historical attempt, stale comparison, lost evidence despite a zero-match comparison, and a successful quota-only loss. Assert a quota-only loss adds exactly the excluded-row count to the 268 opened gaps and retains all 2,800 unopened slots until dispatch.
- [ ] Verify that surviving synthetic rows form a canonical subset with original fields, global normalized uniqueness, all 19,833 Plan 14 rows, and all 900 opened codes. Retain all 24,379 attempts in the continuation proof, including excluded rows. Bind the survivor selection as the approved opening selection so excluded rows remain part of screening history without regaining release eligibility.
- [ ] Recompute activity qualification from surviving independently confirmed evidence for all 100 Wave 9 codes. Verify continued support for the three approved Wave 9 foundry exceptions (`331512`, `331513`, `331524`), inherited exceptions and all 14 resolved pairs. Require zero semantic and rate holds. Keep initial mechanical `2,499/2,500`, exact `2,469/2,499` and all per-format rate inputs frozen. Report aggregate gaps and `fitting_status=out_of_scope`.
- [ ] Run a fresh full baseline and augmented comparison against the final survivor assembly. Require all eight exact or near count cells to be zero with 4,042 validation and 3,013 test records per arm. Require the passing qualification and the comparison to bind to the same final assembly. Run `.venv/bin/python -m pytest -q tests/synthetic_naics/test_scale_wave9_requalification_release.py`.
- [ ] Have a reviewer independent of implementation, live exclusion and Wave 10 design replay from the immutable Wave 9 and upstream pins in a fresh process. Reproduce the exclusion, final qualification, corpus, report, receipts and fresh counts-only comparison byte for byte. Authenticate the reviewer's role and canonical approval against a digest independently pinned in reviewed code or trusted release configuration outside the run artifacts. Issue a scoped pass only when the approval, qualification and all-zero comparison bind to the same release. Otherwise record a sanitized hold and stop before dispatch. Commit the verified release checkpoint.

## Task 4. Audit and open initial Wave 10

**Files and interface.** Extend the scoped release module and tests with `dispatch_wave10(run: Path, *, replay_sha256: str, audit_sha256: str, reopen: bool = False) -> Path`. Route `wave10-initial` through `src/labor_market_embeddings/synthetic_naics/scale_cli.py` and extend `tests/synthetic_naics/test_scale_cli.py`. Use the Plan 14 audited design and sealed dispatch patterns.

- [ ] Add failing export and reopen tests for held qualification, either nonzero match type in either role, replaced approval with a matching caller digest, input or design drift, missing or modified sealed requests and attempts to open Wave 10 from the ordinary Wave 9 execution path. Reopen must require an existing sealed export.
- [ ] After the independently replayed pass, design requests for the 100 codes marked `wave == 10` in frozen manifest order. Use the scope evidence in the frozen eligible references. Require 25 requests per code with 8 short, 9 compact, 5 owner-style and 3 close-code slots. Have an auditor independent of the designers, implementation, live exclusion and replay reviewer approve the canonical design. Bind the approved pass, design bytes, full ordered code list, manifest, references and role identities. Pin the canonical approval digest independently of the run artifacts.
- [ ] Authenticate the approved Plan 15 digest, scoped qualification, survivor assembly, fresh counts-only comparison, both independent approvals, configuration, audited design, manifest and references on both export and reopen. Treat the caller's digests as assertions against trusted pins. Bind the selected opening corpus and full attempt-history proof in the dispatch chain. Verify every sealed payload on reopen, with a fail-closed result before issuing any dispatch receipt if a check fails.
- [ ] Run `.venv/bin/python -m pytest -q tests/synthetic_naics`, `.venv/bin/python -m pytest -q`, independent whole-change review and `git diff --check` before live dispatch. Resolve review findings and verify final reviewed bytes before export.
- [ ] Export 100 initial Wave 10 batches and 2,500 requests. Reopen them in a fresh process and confirm identical receipt and payload bytes. Record the pass or hold in `specs/synthetic-naics-2022-scale-findings.md` and `specs/deferred_items.md` with counts-only Census evidence and aggregate quota totals. Stop at verified export or the first unmet gate.

## Execution handoff

Approve and pin this plan before live execution. Run the checkpoints in order with separate live operator, independent replay reviewer and Wave 10 design auditor. Keep a hold in effect whenever the count, protection, replay or dispatch authorization evidence fails.
