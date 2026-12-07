# Synthetic 2022 NAICS Wave 7 Requalification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status.** Approved on 2026-12-07. Wave 8 remains closed.

**Goal.** Clear all 24 Wave 7 activity-diversity holds, resolve the reopened `325315`–`562219` pair, and verify that the cumulative selection has zero held-out Census matches before opening Wave 8.

**Architecture.** Continue from the immutable Wave 7 stop in a separate scoped ledger. Independently review a bounded set of new synthetic descriptions, exclude Census contributors inside the pinned isolated comparator, and replay qualification on the surviving selection before authorizing initial dispatch.

**Tech stack.** Python, Polars, pytest, and the pinned isolated Census comparator.

**Spec.** [Plan 4 scale requirements](completed/4-synthetic-naics-2022-pairs.md) · [Wave 7 terminal findings](../synthetic-naics-2022-scale-findings.md#wave-7-generation-and-qualification) · [Plan 6 exact-exclusion precedent](completed/6-synthetic-naics-2022-wave-3-requalification.md) · [Plan 12 replay and dispatch precedent](12-synthetic-naics-2022-wave-6-slot-16-requalification.md).

## Global constraints

- Preserve the original stop, all attempts and dispositions, and the original denominators and rates. Wave 7 initially screened 2,495/2,500 and returned 2,447/2,495 exact labels. Its four format rates passed. Both ordinary repair rounds remain spent.
- Propose one scoped tranche with at most 25 new attempts. Allow one same-format attempt per held diversity code that lacks sufficient verified evidence, and one close-code attempt for `562219`. Count an explicit generation error against the cap. The tranche has zero follow-up attempts and zero quota-only requests. Wave 8 generation and qualification require separate authorization.
- Start with 17,431 held rows across 700 codes and 69 quota gaps, including six Wave 7 gaps. Protect all 14,937 Plan 12 predecessor rows field for field, including `623990` slots 22 and 25. A conflict with a protected row holds release. Report genuine quota-only gaps on the surviving selection by the usual coverage rules.
- Keep held-out Census evidence counts-only. The isolated process may return aggregate counts and artifact-level verification digests. The ordinary final synthetic selection may leave isolation for release and replay. Held-out text, row-level identities or hashes, matched synthetic IDs, per-code hit counts, contributor maps, and match-derived guidance stay inside isolation. Author, generation, and review packets use frozen eligible references and synthetic history only.
- Model fitting and embedding generation are out of scope. Publish artifacts locally and keep the overall scale corpus status `partial` and `fitting_status = "out_of_scope"`.

## Review focus

- A different assortment, customer, package, channel, equipment, scale, or sales destination can leave the underlying activity identical. An unsupported scope exception also leaves a hold.
- A close witness generated before the latest distinct miss cannot close a reopened pair. A candidate whose primary business remains ambiguous cannot qualify by using a waste-treatment term.
- Four matched Census queries can have a different number of synthetic contributors. A synthetic row can contribute through whole-word containment, and multiple rows can contribute to one query.
- A zero-count selection can lose a required activity or confusion witness, or conflict with a protected predecessor row. Qualification must be recomputed on the surviving selection.
- A valid replay or design receipt for different bytes cannot authorize fresh or cached Wave 8 requests.

## Decisions

- Requested scope covers all 24 activity holds, the reopened pair, all four exact Census matches, and opening Wave 8 only through requalification. Census evidence is counts-only and model fitting is out of scope.
- Proposed for approval. Authorize the single capped tranche and a single isolated exact-contributor exclusion pass on the cumulative proposal. Treat any unresolved requirement after this pass as a hold requiring a new decision. Opening means verified initial request export.

## Task 1. Bind the stop and audit the repair design

**Files and custody.** Work in the existing `artifacts/worktrees/naics-scale` worktree. Artifact paths below are relative to `/Users/lowell/Projects/labor-market-embeddings/artifacts/synthetic-naics/`. Create `scale-2022-wave7-requalification/` for the continuation and keep the approved plan and signed preflight bindings under `.sdd/13-synthetic-naics-2022-wave-7-requalification/`. Reuse the parent verification in `src/labor_market_embeddings/synthetic_naics/scale_wave7_execution.py` and the scoped ledger pattern in `scale_wave6_slot16.py`. Add `scale_wave7_requalification.py` with focused tests in `tests/synthetic_naics/test_scale_wave7_requalification.py`.

- [ ] Test refusal of a substituted parent, modified historical attempt, widened code or slot scope, and changed slot format. Verify the source through `scale_wave7_execution.open_execution`. Bind all three Wave 7 request and qualification receipts, the signed Plan 12 opening, immutable rates, terminal screen and cumulative release, reviewed confusion chronology, actual manifest, and frozen eligible references. Confirm the stop has exactly the 24 diversity holds below, one open pair, eight resolved pairs, and zero outstanding rate or other semantic gates. Check the evidence pins before issuing any requests and again on release.

| Frozen artifact | SHA-256 |
| --- | --- |
| `scale-2022-wave7-execution/qualifications/w007-r3-repair/receipt.json` | `3ff262c34d794f78b31d1a64714e2d42fe88046024993cdd35bc469f75adf775` |
| `scale-2022-wave7-execution/releases/e69adebc65ddd0fce2b87fdb200cb7bc674784232b5fd3be8034d94a2bb039ee/corpus.parquet` | `c29bf8455a95713ce23ba39927bc32e5a6a482da3c6b5d8c9c10682b53e1eb8c` |
| `scale-2022-wave7-handoffs/round-3/comparison.json` | `c7de818fc2d1cc0682c0159b26616f97f2cc62811a65bb0f7fc1def2d53c8d3c` |
| `scale-2022-wave7-handoffs/round-3/cold-replay.json` | `f9ba05619fda7e29f598df3719acfcf07c472cda7860256dcd60b9f026c327af` |
| `scale-2022/manifest.parquet` | `baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195` |
| `scale-2022/references.parquet` | `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125` |

- [ ] Have a source reviewer independent of design and generation sign one record per held code. Record the confirmed incumbent activity and surviving witness IDs, the proposed second substantive activity and its definition or index locators, observable evidence that distinguishes it, an adjacent exclusion where relevant, and the intended slot and format. For wholesale and retail, check the establishment's primary activity in each work example. Product swaps and ordinary fulfillment or service steps alone supply no second activity. For `311613`, test the underlying processing work against the definition and industry boundaries before proposing a contrast. When frozen sources support only one substantive activity, require an independently signed, code-specific scope exception with citations and an exact audited incumbent. An unsuccessful design search is insufficient for an exception. Hold before generation if any code has neither a supported second activity nor a supported exception.

| Group | Codes to audit |
| --- | --- |
| Rendering and meat byproduct processing | `311613` |
| Merchant wholesalers | `424120`, `424130`, `424210`, `424310`, `424340`, `424350`, `424420`, `424430`, `424440`, `424450`, `424460`, `424480`, `424510` |
| Retailers and fuel dealers | `449110`, `449210`, `456199`, `457210`, `458210`, `459110`, `459120`, `459130`, `459210`, `459420` |

- [ ] Design one fresh `562219` close-code witness against `325315`. Lead with the establishment accepting discarded organics for nonhazardous waste treatment. Make treatment of received waste the primary business, with composting as the treatment process. The comparison boundary is a business primarily manufacturing compost. Verify the distinction against frozen definition rows 1725 and 499 and index row 17835. Check that the existing `325315` evidence and scope exception are preserved. The terminal receipt identifies only `562219` as an affected intended code. Pin the request to the chosen existing close-code slot and to the latest distinct miss at sequence 27.
- [ ] Freeze the exact code, slot, format, activity, alternative where applicable, and digest of every signed request. Use a vacant compatible slot when available. For an occupied slot preserve the incumbent until an eligible exact replacement survives the gates, and reserve unaffected last witnesses. Verify fixture exports and cached reopening yield identical request bytes and enforce the cap.

## Task 2. Generate and qualify the scoped tranche

- [ ] Lock one response or explicit failure per signed request. Reuse the existing screening and blind-review paths in `scale_review.py`. Preserve historical dispositions, including rejected, excluded, superseded, and mislabelled attempts. Merge by attempt ID with identity checks. Screen the new descriptions against the entire verified synthetic history, all current incumbents, and frozen eligible references.
- [ ] Have two independent blind reviewers review every eligible new description through separate locked packets containing opaque IDs, text and the full eligible codebook. Exclude design, source-review, and generation participants from both blind reviews and adjudication. A separate eligible adjudicator may reconcile disagreements under the existing rules. Recheck reviewer eligibility and packet bindings on replay. Use an independent activity auditor to confirm the actual primary work and the substantive contrast from the description. For the close-code witness require both original blind labels exact for `562219` and an affirmative audit of the `325315` boundary. A reconciled label alone cannot supply that witness.
- [ ] Require two distinct activities supported by exact, independently audited rows for each diversity code, or a signed exception with surviving exact audited evidence. For `562219`, require the fresh close witness generated after sequence 27 with dispatch review anchored at or after 27. Keep historical misses in the pair ledger and out of selection. Recompute recurring pairs globally and reserve active witnesses for all nine pairs. Require zero open pairs and zero semantic holds in the provisional selection. Hold on an unresolved new candidate failure, a new recurring pair, witness loss, or a protected-row conflict.
- [ ] Add fixtures for assortment- or channel-only changes, a missing scope citation, reviewer reuse, unconfirmed primary work, and a previously accepted but stale close witness. Check that the immutable rates and exhausted ordinary repair budgets are unchanged. Freeze the cumulative proposal with verified row lineage, normalized uniqueness, stable slots and formats, and the ordinary counts and coverage report.

## Task 3. Clear the four Census matches inside isolation

**Files and interface.** Extend the isolated contributor-exclusion path in `src/labor_market_embeddings/synthetic_naics/scale_release.py`. Use a Wave 7-specific entry point with a fixed held-count contract and exact-only exclusion. Keep existing callers of `run_contributor_exclusion` on their existing contract. Bind the held and proposed assembly handoffs, method and comparator inputs. Return only the ordinary final survivor selection and aggregate evidence with artifact digests. Extend the release tests under `tests/synthetic_naics/`.

- [ ] Add fictional fixtures with one validation and three test hits, where one query matches multiple rows by whole-word containment and one row contributes to more than one query. Assert that query counts and excluded-row counts are separate. Test stale bindings, changed baseline, near-duplicate discovery, an excluded row returning through reselection, a protected-row conflict, and loss of a required witness. Check both emitted files and error output for row-level or match-derived leakage.
- [ ] In isolation, reproduce the pinned Wave 7 counts on the full held assembly with the unchanged baseline and upstream method. Each arm must contain 4,042 validation and 3,013 test queries. Verify the held synthetic contributors reconcile to one exact validation hit and three exact test hits. Their identities remain in the isolated process.

| Arm | Validation exact | Test exact | Validation near | Test near |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 0 | 0 | 0 | 0 |
| Augmented, held Wave 7 | 1 | 3 | 0 | 0 |
| Augmented, required final | 0 | 0 | 0 | 0 |

- [ ] In one isolated exact-only exclusion pass, remove every synthetic contributor in the cumulative proposal using the pinned normalization and whole-word containment rules. Reconcile contributor and survivor counts with the verifier. Preserve the unmodified historical ledger and all original attempts. Do not rewrite descriptions, change arms or thresholds, assume four removals, or diagnose matches by releasing results from narrower cohorts. A near duplicate, unexplained count, missing contributor reconciliation, or loss of a protected predecessor row produces a hold. Generation and review receive no feedback from the exclusion process.
- [ ] Materialize the surviving selection once. Bind it to its own assembly and candidate digest. Use the existing pinned comparator in a separate process on the unchanged baseline and baseline plus **every** survivor. Require 4,042 validation and 3,013 test queries per arm and zero exact and near matches in every role and arm. Release only the normal verified survivor artifact, aggregate comparison and removal counts, quota totals, and artifact-level digests. There is no match-derived per-code reporting or further repair tranche.

## Task 4. Requalify the survivors and open initial Wave 8

**Files and interface.** Add the release gate in `src/labor_market_embeddings/synthetic_naics/scale_wave7_requalification_release.py` and its focused tests. Wire the initial-only Wave 8 dispatcher through `scale_cli.py`, following the independently pinned replay pattern in `scale_wave6_requalification_release.py`. Use the verified upstream assembly and signed Wave 8 design as dispatcher inputs.

- [ ] Replay qualification against the **surviving** cumulative selection. Confirm all 24 holds are cleared, all nine recurring pairs resolved, original rates and attempts intact, all 14,937 protected predecessor rows unchanged, and all other activity decisions still supported. Check lineage, global uniqueness, stable quotas and formats, and the absence of excluded rows from the release. Report new or remaining quota-only gaps without spending new attempts. Any failed gate produces a held receipt and zero Wave 8 request exports.
- [ ] Have an independent reviewer in a fresh process reconstruct provenance, screening, reviews, assembly, exclusion, and final comparison from immutable artifacts. Require byte-identical survivor corpus, report, receipts and counts-only comparison. Pin the independent replay approval digest in trusted release evidence outside the replay approval file. Issue the pass only when all semantic and Census gates verify against the same final assembly.
- [ ] After a verified pass, prepare and independently audit the 100-code Wave 8 design in manifest order against frozen eligible references. Bind fresh and cached exports to the qualified assembly, comparison, independent replay approval, audited design, manifest and references. Test that a held pass, replaced replay approval, changed design or audit, changed inputs, nonzero Census count, or a loss of a required witness prevents both fresh export and cached reopening. Test the target allocation of 25 slots per code with 8 short, 9 compact, 5 owner-style and 3 close-code requests.
- [ ] Run `uv run --offline --no-sync pytest -q tests/synthetic_naics`, `uv run --offline --no-sync pytest -q`, independent whole-change review, and `git diff --check` before live Wave 8 export. Resolve findings and repeat the relevant verification on the final bytes.
- [ ] Export and reopen in a fresh verified process exactly 100 initial Wave 8 batches and 2,500 requests in manifest order. Record the receipt, counts-only Census result, resolved activities and pair, quota position, and pass or hold in `specs/synthetic-naics-2022-scale-findings.md` and `specs/deferred_items.md`. Stop at initial request export. A hold preserves the original stop and records the outstanding gate.

## Execution handoff

Approve the plan and pin its bytes before live work. Subagent-driven execution is recommended for the separate source design, blind review, isolated comparison, and independent replay responsibilities.
