# Synthetic 2022 NAICS Wave 6 Requalification Plan

> **For agentic workers.** Use subagent-driven-development. Obtain the explicit Plan 4 decision on this revised scope before cohort execution.

**Goal.** Resolve the two exhausted Wave 6 activity holds. Open initial Wave 7 requests only after the requalification and counts-only Census comparison pass and independently replay.

**Architecture.** Reuse the verified Wave 6 execution ledger as the read-only parent of a separate continuation. Use signed source and row-level decisions for the two affected codes, the existing blind review and comparison machinery, and a dispatcher that permits only the initial Wave 7 tranche.

**Tech stack.** Python, Polars, pytest, and the pinned isolated Census comparator.

**Spec.** [Plan 4 scale requirements](completed/4-synthetic-naics-2022-pairs.md) and [verified Wave 6 stop](../synthetic-naics-2022-scale-findings.md#plan-10-wave-6-qualification-and-stop).

## Global constraints

- Bind the Wave 6 terminal qualification receipt SHA-256 `2950df9096d8152b306e7347286aecc056e733152a46476c655998d93964f8a1`, held checkpoint receipt `48d17332250ef6942cf784e83f8df3d4730634d27debbe2a0e23991b08b3d499`, frozen eligible references `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125`, and cold review `94e5f932c90a289e1e8cfc32f7e9d83b0e4e8ffb88653c762e494b17774394ea`.
- Preserve original attempts, labels, activity provenance, rate denominators, spent rounds, and the stop. Keep the 63 opened quota gaps and all unrelated selections. The parent has 25 occupied slots for each target. The proposed cohort changes three occupied slots and fills no quota gaps.
- Held-out Census evidence is counts-only. Keep the comparator isolated and use aggregate results for the opening decision. Model fitting and embedding generation are out of scope.

## Review focus

- A new activity ID cannot make a production stage or a residential population a distinct activity. The independent preflight must affirm the actual work and its eligible locators.
- An incumbent must survive in the scoped selection with a matching text digest, exact label, and activity evidence. A predecessor or audit from a different revision cannot authorize dispatch.
- A failed fresh witness, a dislodged incumbent, or a collision affecting any prior selection holds continuation. Keep the recorded recurring-pair witnesses.
- A stale or nonzero comparison, a missing role, or a nonpassing qualification holds both fresh and cached Wave 7 export.

## Decisions

- The owner approved the single-activity exception for `112210` and the revised `623990` activity design with the three-request cohort on 2026-12-07 after review of the Wave 6 stop. Wave 7 initial export remains conditional on verified clearance.

## Task 1. Preflight and freeze the scoped requalification

- [ ] Read the parent through `scale_wave6.verified_execution`. Verify the terminal and held release evidence, all 14,937 selected rows, both target inventories, and the absent Wave 7 tranche. Definition locators below refer to the frozen eligible `2022_NAICS_Descriptions` projection. Index locators refer to its frozen `2022NAICS` projection.
- [ ] Have a reviewer independent of design and generation sign the decisions below. Bind the preflight to this approved plan, parent qualification, held corpus, frozen source bytes, and current raw and merged activity audits. Verify each retained target row against its original text digest, exact-label lineage, occupied slot, and activity audit before signing a new activity mapping. Hold if any required witness or source decision fails.
- [ ] Use a sibling ledger at `artifacts/synthetic-naics/scale-2022-wave6-requalification/`. Reuse the scoped custody and signed incumbent patterns in `scale_wave5.py`, the verified parent in `scale_wave6.py`, and existing CLI review stages. Add regression cases that exercise failure before cohort publication on stale proof, mismatched activity evidence, dislodged witnesses, an extra slot, or attempted mutation of prior selections. Verify deterministic initial and cached cohort requests before live export.

| Code | Proposed source decision | Witness and boundary requirements |
| --- | --- | --- |
| `112210` | Approve a single activity, raising live hogs and pigs. Definition 68 and index rows 283, 284, 286, 287, and 289 cover production stages within that activity. Definition 129 and index 596 identify contract animal breeding as a separate service outside this scope. | Reconfirm and retain all 25 selected rows with a signed mapping from the three original stage IDs to one reviewed activity. Explicitly preserve the existing independent close witnesses at slots 23, 24, and 25 for livestock wholesaling, cattle feedlots, and slaughter. Generate zero hog descriptions. |
| `623990` | Activity A covers supervised group residence and personal care, including foster and halfway homes under definition 1841 and index rows 18473, 18477, 18480, and 18483. Activity B tests running a noncorrectional residential disciplinary camp for youth under definition 1841 and index row 18472. | A must retain the independently exact and activity-confirmed witnesses in slots 23 and 24. B must show both staffed overnight residence and the establishment delivering a structured disciplinary program, such as led group instruction. Routine house rules, a residential population, or a program name alone are insufficient. Keep the program description within the index evidence. Avoid specific treatment, legal authority, custody mechanics, or unsupported curricula. For the new close slot, distinguish a noncorrectional program from a contracted operator of a correctional institution under definition 1654 (`561210`). Preserve the two original A contrasts to `624110` and `624221`. |

## Task 2. Qualify one cohort and replay the held-out comparison

- [ ] Freeze exactly three fresh `623990` activity B attempts at slots 16 (compact), 22 (owner style), and 25 (close). All are same-format replacements. Use new attempt IDs and retain one response or explicit failure per request. Use one cohort with zero top-ups or ordinary repair rounds.
- [ ] Screen against the verified eligible references and all historical attempts. Blind-label all three, with independent second review of slot 25 and one seeded eligible non-close row. Independently adjudicate any disagreement and have a separate activity reviewer verify every fresh row. Require all three fresh witnesses to pass screening, exact labeling, and activity review and survive in their slots. Preserve the other 14,934 selected rows field for field and record any revised activity mapping in signed evidence. Confirm both affected codes, normalized uniqueness, all prior signed activity and recurring-confusion witnesses, immutable rates, and 63 opened quota gaps. If any gate fails, record the hold.
- [ ] Freeze the selected assembly and run the pinned isolated comparator for baseline and baseline plus all surviving synthetic descriptions. Require 4,042 validation and 3,013 test queries per arm, each with zero exact and zero near-duplicate matches. Use a fresh independent process to reproduce the scoped assembly, qualification, corpus and aggregate comparison and verify digests. Record only aggregate held-out evidence. Hold on any nonzero count or replay discrepancy.

## Task 3. Open initial Wave 7 on verified pass

- [ ] After the verified requalification pass, prepare and independently review the 100-code Wave 7 design from frozen eligible references in manifest order. Add only initial Wave 7 dispatch through `scale_cli.py`. Use fictional tests for a held predecessor, comparison drift, missing or stale design audit, and byte-identical fresh and cached dispatch.
- [ ] Run focused tests, the pinned repository suite, `git diff --check`, and independent whole-change review. On verified pass export exactly 100 batches and 2,500 initial slots and read them again in a fresh verified process. On hold verify zero Wave 7 request directories. Update the scale findings and deferred item with the disposition and artifact digests.
