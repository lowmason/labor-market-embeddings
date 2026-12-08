# Synthetic 2022 NAICS Wave 6 Slot 16 Requalification Plan

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status.** Approved for execution under Plan 4 on 2026-12-07.

**Goal.** Qualify one compact `623990` replacement for slot 16, carry forward the exact witnesses in slots 22 and 25, and open initial Wave 7 only after a verified pass and a fresh clear Census comparison.

**Architecture.** Read the original Wave 6 checkpoint and Plan 11 cohort as immutable evidence. Adopt the two Plan 11 witnesses through a signed, row-level verification and qualify the single new candidate in a separate ledger. Require independent replay before Wave 7 dispatch.

**Tech stack.** Python, Polars, pytest, and the pinned isolated Census comparator.

**Spec.** [Plan 4 scale requirements](completed/4-synthetic-naics-2022-pairs.md), [Plan 11 scoped decision](11-synthetic-naics-2022-wave-6-requalification.md), and [verified Plan 11 hold](../synthetic-naics-2022-scale-findings.md#plan-11-wave-6-targeted-requalification).

## Global constraints

- One fresh generation request for `623990`, slot 16, format `compact_description`, activity B. Keep every attempt and its disposition. This scope allows zero retries, top-ups, ordinary repairs, or generation for another slot or code.
- Preserve the Wave 6 terminal stop, the Plan 11 hold, historical rate denominators and outcomes, and spent repair rounds. The original Wave 6 checkpoint is the parent of record. Keep 14,937 selected rows, 600 opened codes, 63 opened quota gaps, and the four resolved recurring pairs with zero open pairs. The successful selection changes only slots 16, 22, and 25 relative to that parent, and only slot 16 relative to the Plan 11 diagnostic selection.
- Keep Census evidence counts-only. The isolated comparison may return aggregate counts and verification digests. Protected text and row-level match details stay inside the comparator. Model fitting and embedding generation are out of scope.

## Review focus

- A description can show staffed lodging and scheduled instruction while leaving primary activity unclear. Exact blind classification and an affirmative check of the primary activity are separate requirements.
- The Plan 11 diagnostic corpus cannot authorize continuation on its own. Adopt two exact rows only through their original receipts and matching selected values.
- A new candidate can invalidate an earlier selection through a collision or add a recurring confusion. Recheck global history and current inventory, including superseded attempts, with the original rates fixed.
- A prior clear comparison can refer to a different corpus. Bind the new comparison and independent replay to the same assembly and reject missing, stale, or nonzero counts before returning fresh or cached Wave 7 requests.

## Decisions

- The requested scope is residential care as the primary activity for slot 16, preservation of both exact Plan 11 witnesses, counts-only Census evidence, and fitting out of scope.
- **D1** (owner, plan review, 2026-12-07). Merge the verified Wave 6 and Plan 11 histories, deduplicate records, keep the ambiguous slot 16 attempt, and give slots 22 and 25 incumbent priority. Applied in Task 2.
- **D2** (owner, plan review, 2026-12-07). Use two independent blind reviewers and a separate adjudicator if needed. Exclude design, source review, witness adoption, and generation participants. Recheck eligibility on replay. Applied in Task 2.
- **D3** (owner, plan review, 2026-12-07). Independently pin the replay approval and verify qualification, audited design, manifest, and frozen references on every new or cached Wave 7 export. Applied in Task 3.
- **Execution approval** (owner, 2026-12-07). Approved the revised Plan 12 under Plan 4. Pin these approved bytes before live execution.

## Task 1. Verify the parent and sign witness adoption

**Inputs and outputs.** Use the shared artifact root `/Users/lowell/Projects/labor-market-embeddings/artifacts/synthetic-naics`. Read `scale-2022-wave6-execution/` through `scale_wave6.verified_execution` and `scale-2022-wave6-requalification/cohort/` through `scale_wave6_requalification.verified_cohort`. Create `scale-2022-wave6-slot16-requalification/` as the separate run root. Keep the signed preflight under `.sdd/12-synthetic-naics-2022-wave-6-slot-16-requalification/`.

- [ ] Verify the Wave 6 terminal receipt `2950df9096d8152b306e7347286aecc056e733152a46476c655998d93964f8a1` and parent release receipt `48d17332250ef6942cf784e83f8df3d4730634d27debbe2a0e23991b08b3d499`. Verify the pinned Plan 11 and signed preflight, its locked primary and secondary reviews, reconciled labels, independent activity audit, and cold hold replay `c250175626b5ae40f29165defc1fd9f1b4e8ece2d0f3b668a471e03189c8fe2b`. Bind the verified Plan 11 diagnostic assembly `b54f4f5fdf000a27598ad07716bad153cd5065f79a7632ea46f8c645cd57e454` and corpus `d72630be1b46621b4d1926e5fba20ee2a72e387ba62ff1c32427ee2543977264` as evidence of the two selected witness rows.
- [ ] Obtain a signed adoption decision from a reviewer independent of design and generation. For each witness below, match its occupied slot, format, candidate ID, original description digest, both locked exact judgments, reconciled exact label, activity B confirmation, and every stored selected field. For slot 25, also verify the recorded `561210` boundary. Carry both rows forward field for field. Preserve the 22 original selected activity A rows and their signed mapping, including the independent close witnesses in slots 23 and 24. Retain the signed `112210` single-activity decision and all 25 selected hog rows, including the three independent close witnesses. Keep the mappings in signed evidence.

| Slot | Format | Plan 11 example ID | Required original evidence |
| --- | --- | --- | --- |
| 22 | `owner_style` | `feb45bed7fdcdce791f27dec32bedcddd52b92e4252217b076d901972d7f6e11` | Both reviews exact, reconciled exact, activity B confirmed |
| 25 | `close_code` | `5fe3b3994d3e6bea82bbc4f3470b6cf5b782947dcf10784a9d527b23547261a9` | Both reviews exact, reconciled exact, activity B and `561210` contrast confirmed |

- [ ] Have the same preflight review verify the compact design against frozen eligible references SHA-256 `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125`. Use `2022_NAICS_Descriptions!1841` for primary residential care with supervision and personal care, and `2022NAICS!18472` for the noncorrectional residential disciplinary camp activity. Use definition 1654 and index rows 17364–17365 for the retained close witness’s correctional contracting boundary. Pin the signed decision to the approved plan, exact request scope, parent, verified Plan 11 evidence, and eligible reference bytes.
- [ ] Add focused fictional tests before changing Python. Check that changed witness text or lineage, missing second-review evidence, a held diagnostic offered as a promoted checkpoint, stale signatures, and an extra slot each fail before publication. Implement the separate cohort using the scoped custody patterns in `scale_wave6_requalification.py` and `scale_wave5.py`. Keep Plan 11’s three-request entry point and hold semantics intact. Verify dry fixture publication and cached reopening yield identical request bytes and exactly one slot.

## Task 2. Qualify the fresh compact description

**Request requirements.** Lead with what the establishment operates and provides. The first clause should establish that it runs a staffed residential care facility for youth. Include concrete evidence of supervised overnight residence and daily personal care. Then describe a structured disciplinary program delivered by the same establishment as part of residential care, such as supervised staff-led group sessions. The program should be substantive enough to distinguish activity B from ordinary house rules in activity A. Instruction-centered copy with lodging as an amenity, generic accommodation, routine rules alone, and correctional contracting fail the design. Keep the compact format. Exclude unsupported curricula, legal authority, treatment claims, custody mechanics, and source phrase copying.

- [ ] Freeze one new attempt ID for the occupied slot. Ingest one response or explicit failure. Build one history from the verified Wave 6 terminal screen and all three verified Plan 11 attempts. Deduplicate identical records by attempt ID and hold on conflicting records for the same ID. Preserve original sequence and locked judgments, including the ambiguous Plan 11 slot 16 attempt. Treat adopted slots 22 and 25 as confirmed incumbents. Screen the fresh row against this history and the frozen eligible references. Test a normalized duplicate of the ambiguous Plan 11 row and a same-code duplicate of an adopted witness. Both block the fresh row and preserve the adopted witness. A mechanical failure or collision that dislodges any required row holds the cohort.
- [ ] Give the eligible candidate to two distinct blind reviewers through separately locked packets, each with opaque ID, description, and the existing eligible full codebook. Exclude intended code, activity, prior judgments, slot metadata, and prompt rationale from the packets. Reconcile disagreements through a distinct blind adjudicator under the existing rules. Exclude design, source review, witness adoption, and generation participants from both blind reviews and adjudication. Verify actor eligibility at publication and on replay of cached evidence. Test that a conflicting reviewer or adjudicator is rejected on both paths.
- [ ] Require a reconciled exact `623990` label. Use a separate activity auditor to confirm from the text that the establishment primarily runs residential care with staffed overnight supervision and personal care, and that its own structured noncorrectional program distinguishes activity B. Missing evidence or ambiguous primary activity holds even if both services appear in the description.
- [ ] Assemble from the verified parent plus the two signed adoptions and the eligible, exact, activity-confirmed new row. Verify the three replacements survive in their assigned slots, normalized descriptions are unique, and the other 14,934 rows match the parent field for field. Check both affected codes, all previous activity decisions and close witnesses, the four resolved pairs against global review history, immutable historical rates, and all quota totals. Use regression fixtures for a broader or ambiguous judgment, independent activity rejection, and an earlier-row collision. On any failed gate, record `hold`, preserve the original parent and all receipts, and verify zero Wave 7 request exports.

## Task 3. Compare, replay, and open initial Wave 7

- [ ] Freeze the candidate assembly and run the pinned isolated `labor_market_embeddings.synthetic_naics.scale_release` comparator on the incumbent baseline and baseline plus every selected synthetic description. Use the pinned upstream repository, data, and roles from Plan 4. Require the following counts in **each** arm. Record aggregate counts and verified method, input, baseline, candidate, and assembly bindings. Any missing role, nonzero count, or stale binding holds.

| Held-out role | Queries per arm | Exact matches per arm | Near duplicates per arm |
| --- | ---: | ---: | ---: |
| Validation | 4,042 | 0 | 0 |
| Test | 3,013 | 0 | 0 |

- [ ] Have an independent reviewer in a fresh process rebuild custody, qualification, report, and corpus from immutable receipts and rerun the isolated comparator. Require identical proposal bytes and counts-only comparison bytes. Pin the expected replay approval digest in trusted release evidence external to the replay file. Use `scale_wave5_release.verify_clear_comparison` and the replay pattern in `scale_wave6_requalification_release.py` to issue a new pass receipt bound to the approved scope, witness adoptions, fresh attempt, assembly, comparison, and pinned replay approval.
- [ ] Only after the verified pass, prepare and independently audit the 100-code Wave 7 design in manifest order from frozen eligible references. Wire the initial-only dispatcher through `scale_cli.py`. Bind the dispatch receipt to the verified qualification, replay approval, exact design and design audit, manifest, and frozen references. Verify these bindings before publishing fresh requests and before returning cached requests. Test that a substituted replay approval, a design changed after audit, manifest or reference drift, a nonzero count, or a held predecessor blocks both paths. Check exact dispatch inventory and byte-identical cached and fresh reads. Run the focused tests in `tests/synthetic_naics/`, the pinned full suite, independent whole-change review, and `git diff --check` before live Wave 7 export.
- [ ] Export exactly 100 initial Wave 7 code batches and 2,500 request slots. Read the export again in a fresh verified process and record the receipt and inventory. This is the initial request export milestone. Record pass or hold, counts-only comparison and replay digests, outcome for slot 16, and Wave 7 inventory in the scale findings and deferred ledger. Keep fitting status `out_of_scope`.
