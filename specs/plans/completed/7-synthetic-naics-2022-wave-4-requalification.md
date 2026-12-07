# Synthetic 2022 NAICS Wave 4 Requalification Implementation Plan

**Status: COMPLETE (2026-12-06)** via subagent-driven-development. The verified cohort and counts-only comparison passed, and wave 5 opened at initial request export.

> **For agentic workers:** REQUIRED SUB-SKILL is subagent-driven-development. Execute the tasks in order and use the checkboxes to track verification. Review this plan before starting execution.

**Goal.** Requalify `561450` (Credit Bureaus) and make the first wave 5 request export contingent on a verified activity pass and a replayed zero-match Census comparison.

**Architecture.** Create a separate continuation linked to the immutable wave 4 stop. The isolated comparison selects ordinary synthetic survivors and emits aggregate evidence. The standard scale dispatcher verifies the full chain before opening the next manifest wave.

**Tech stack.** Python 3.12, Polars, pytest, and the pinned upstream Census verifier.

**Spec.** [Plan 4 scale requirements](4-synthetic-naics-2022-pairs.md) and [wave 4 qualification findings](../../synthetic-naics-2022-scale-findings.md#wave-4-qualification). [Plan 6](6-synthetic-naics-2022-wave-3-requalification.md) supplies the requalification precedent.

## Global constraints

- Preserve frozen waves, manifest ordering, original denominators, spent repair budgets, all historical attempts and the full reviewed confusion history. Use the existing `naics-scale` worktree at `6ae4bb5` or a descendant.
- Limit generation to a single fresh 25-request cohort for `561450`. Use zero top-ups and zero additional ordinary repair rounds. A failed execution gate records a hold.
- Census evidence outside isolation is limited to aggregate comparison and exclusion counts plus artifact-level digests. The ordinary surviving corpus and ordinary quota report are required. Match identities, text, normalized phrases, row-level hashes, match maps, code-level match counts and match-derived hints stay inside isolation. Suppress protected exception details.
- The output is local and partial. Model fitting and embedding generation are out of scope. The wave 5 scope ends at initial request export.

## Review focus

- Two labels for the same reporting service cannot satisfy the activity gate. Test a generic reporting row labeled as a rating service.
- A single held-out query can flag several synthetic rows. Test that every contributor is excluded with separate query and row totals.
- The verifier treats synthetic descriptions as whole extra texts. Test a fictional multi-sentence description and overlapping exact and near flags against the pinned method.
- A zero-match survivor set can lose a required witness. Test activity and confusion witness loss and confirm that neither permits dispatch.
- A cached wave 5 export can outlive one of its inputs. Test fresh and cached export with a valid chain, then with mutated ancestors or a swapped receipt.

## Decisions

- Owner directed a targeted plan following the wave 4 stop and previously required a verified requalification pass, counts-only Census evidence, and model fitting out of scope. The 25-request split, witness minimum and export boundary below follow the prior targeted requalification precedent.

## Execution

### Task 1. Bind the stop and freeze the activity design

- [x] Use parent `/Users/lowell/Projects/labor-market-embeddings/artifacts/synthetic-naics/scale-2022-wave3-requalification/` and sibling child `scale-2022-wave4-requalification/`. Verify the parent preparation, manifest, wave 3 pass, wave 4 first-round evidence and both repair DAGs. Bind `dispatch/qualifications/w004-r3-repair/receipt.json` to SHA-256 `6bc04a6d38eebc1632ca3069d66c890c07591fdaed4bad0c0d5680cd7de818e4` and the held checkpoint under `operator/wave-4/cumulative/` to `e1afc4feb3b7f4715f1a5e6cc18f60ca32d238e42bf1d5400f060ebf21da06ac`. Verify all four checkpoint file digests against the findings, capture parent fingerprints, and confirm 9,954 admissions, 46 opened quota gaps and wave 5 unopened.
- [x] Audit two proposed activities against the frozen eligible sources. Credit-history reporting compiles credit and related histories and furnishes a report for customers evaluating creditworthiness. Use `2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!1675` and eligible Index rows 17492, 17493 and 17495. Credit rating services assess creditworthiness and issue a rating as the primary deliverable. Use `2022_NAICS_Index_File.xlsx:2022NAICS!17494` with the same definition. Audit the work and output as a distinct service. A score incidental to a history report, a change of customer or delivery channel, and an unspecified investigation cannot stand in for the second family.
- [x] Pre-audit these three contrasts and freeze their assignments. Use `561611` Investigation and Personal Background Check Services for credit-history reporting versus general background checks, `561440` Collection Agencies for reporting versus collecting or remitting debts, and `522390` Other Activities Related to Credit Intermediation for producing a credit rating versus supporting a credit transaction. Check each against the eligible 2022 definition and record the operative fact and locators. Hold before generation if either family or any contrast lacks affirmative support. Bind the independent audit to the design and reference digests.
- [x] Freeze the 25 slots below with new request and candidate IDs, a new prompt revision and the contrast assignments above. Reuse the ordinary eligible 1,012-code references. Keep the cohort design scoped to `561450` and confirm all 25 slots are unique before exporting. The held-out comparison inputs and results never enter worker packets.

| Proposed activity | Short | Compact | Owner-style | Close-code | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Credit-history reporting | 4 | 5 | 2 | 2 | 13 |
| Credit rating services | 4 | 4 | 3 | 1 | 12 |
| Total | 8 | 9 | 5 | 3 | 25 |

### Task 2. Run the cohort and verify qualification

- [x] Use the bounded cohort structure in `src/labor_market_embeddings/synthetic_naics/scale_wave3.py` as precedent. Put wave 4-specific continuation checks in `src/labor_market_embeddings/synthetic_naics/scale_wave4.py` and exercise the normal request path with fixture coverage in `tests/synthetic_naics/test_scale_requalification.py`. Prove the frozen 25 slots are the only cohort requests permitted and a changed or unsupported design refuses export. Run the tests red before implementation and green before real export.
- [x] Record one response or explicit failure per slot. Run the standard mechanical screen against all attempts, including superseded, rejected and Census-excluded rows. Require at least **20 of 25** fresh mechanically eligible. Verify any effect from global collision rules on prior admissions and carry the original history and rates forward.
- [x] Blind primary-review every mechanically eligible row against the full eligible codebook. Independently second-review every eligible close-code row and one seeded eligible non-close row using seed `20221205`. Lock both review passes and independently adjudicate disagreements. Require **at least 90% exact overall and 80% exact in every format**, using all reconciled eligible judgments. An empty format denominator, missing review, or unresolved disagreement holds the cohort.
- [x] Independently confirm row-level activities from the work and deliverable shown. Test that a generic credit report cannot qualify as rating work merely through its assigned label. For the renewed `561450` slots, select only fresh exact-reviewed, activity-confirmed rows under the standard per-format limits. Require **at least two selected fresh rows per audited family after Census exclusion**. Check recurring unordered confusion pairs against full history and the existing witness. For any pair requiring resolution, require the standard fresh exact, second-reviewed close-code witness for each affected intended code. If the fixed cohort cannot supply the required evidence, hold.
- [x] Freeze the proposed assembly from the held snapshot plus the lawful cohort delta. Keep non-target evidence and selected rows intact subject to standard collision and isolated exclusion decisions. Keep previous exclusions outside the selectable pool, retain them in historical screening, and record unfilled slots as quota gaps. Verify that no other code gained rows through this cohort.

### Task 3. Clear the Census issue inside isolation

- [x] Reproduce the held comparison with the existing `scale_release.run_comparison` and its pinned inputs and canonical candidate serialization. Use `naics_embedder.panels.index_roles.verify_role_leakage` at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. The baseline has zero matches in both roles. The held augmented arm has one validation near duplicate and zero other counts. Each arm must cover 4,042 validation and 3,013 test queries. Hold on any discrepancy.
- [x] In `src/labor_market_embeddings/synthetic_naics/scale_release.py`, reuse the digest-verified input loading and pinned import boundary for contributor exclusion. Inside isolation use the pinned `leakage.leaking_texts` on one normalized whole extra-text segment per synthetic description, with both held-out roles and the pinned threshold. Preserve whole-word containment for exacts and binary character-within-word trigram Jaccard of at least 0.90 for near duplicates. Keep the incumbent baseline fixed. On the held corpus, reconcile verifier counts against the contributors-only texts and prove that the held survivors clear. On the proposed assembly, exclude the union of all exact and near contributors in one pass. Keep exclusions out of later selection and retain excluded attempts in history.
- [x] In `tests/synthetic_naics/test_scale_release.py`, exercise fictional one-query/multiple-row attribution, whole-description semantics, exact/near flag overlap, current and historical exclusion, and sanitized failure output. Assert complete contributor removal, distinct query and removal totals, counts-only evidence, and equality with pinned verifier semantics. A residual match or inconsistent attribution holds the gate.
- [x] Run the standard comparison on the exact surviving corpus, with unchanged baseline and full augmented arm. Require zero exact and zero near-duplicate counts in validation and test for both arms. Replay independently in a fresh process against the same verified inputs and require byte-identical counts receipts and corpus/report artifacts. Recheck normalized uniqueness, lineage, format limits, activity and confusion witnesses for `561450` and affected carried codes, and verify the waves 1–3 selection against its held parent. Hold on a lost witness, unexplained coverage change, incomplete comparison or any digest mismatch.

### Task 4. Verify the continuation through the standard wave 5 entry point

- [x] Wire the verified child into `scale_cli.open_ledger` and `scale_resume.py`, following the prior continuation boundary. Bind the new pass receipt to the stop, held checkpoint, frozen manifest, verified design and audit, full fresh review and selection chain, counts-only exclusion and comparison/replay, final corpus and report, and retained quota and confusion state. Require the current receipt and ancestry for both fresh and cached requests. Keep the original parent dispatch boundary in force.
- [x] In `tests/synthetic_naics/test_scale_requalification.py` and `tests/synthetic_naics/test_scale_cli.py`, prove that only wave 5 round 1 initial can open next and that parent, wrong-wave, repair, and alternate-flag attempts fail. Test missing, held, stale, swapped and tampered evidence through both request and replay paths. Test that custody, review and witness failures prevent dispatch even with zero comparison counts. Verify a valid fixture allows idempotent export.
- [x] From the worktree run `POLARS_MAX_THREADS=4 .venv/bin/pytest -q tests/synthetic_naics/test_scale_requalification.py tests/synthetic_naics/test_scale_release.py tests/synthetic_naics/test_scale_cli.py`, then `POLARS_MAX_THREADS=4 .venv/bin/pytest -q` and `git diff --check`. Require all green and independent readback of parent fingerprints, cohort and witness counts, exclusion math, both arms and roles, and final digests.
- [x] On a verified pass, export only the initial wave 5 request in manifest order through the standard dispatcher. Verify the exported receipt binds the new pass and accounts for 100 batches and 2,500 slots. On any failed gate write a held disposition and keep wave 5 closed. Record aggregate outcomes, remaining quota gaps and `fitting_status = "out_of_scope"` in the [findings](../../synthetic-naics-2022-scale-findings.md) and update the [existing deferred item](../../deferred_items.md) at execution time.

## Outcome

All 25 fresh requests were mechanically eligible and exactly labeled. Both activities retained independent evidence after Census exclusion, with 12 credit-history reporting and 10 credit-rating rows admitted. One synthetic row was excluded in isolation, and independent replay returned zero exact and near-duplicate hits in both arms and both roles. Wave 5 exported 100 initial batches and 2,500 slots. The cumulative snapshot contains 9,950 descriptions and 50 quota gaps in waves 1–4. [Findings](../../synthetic-naics-2022-scale-findings.md#wave-4-requalification)
