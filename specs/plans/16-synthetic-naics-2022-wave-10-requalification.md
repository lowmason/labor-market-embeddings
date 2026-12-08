# Plan 16 · Synthetic 2022 NAICS Wave 10 requalification for 334418

> Draft for review. Execute task by task via subagent-driven-development after approval. Pin the approved plan bytes in the reviewed release configuration before live execution.

**Goal.** Resolve the sole exhausted semantic hold for `334418`, Printed Circuit Assembly (Electronic Assembly) Manufacturing. Open initial Wave 11 dispatch after independent replay verifies a scoped pass and zero exact or near Census matches.

**Authority.** [Plan 4](completed/4-synthetic-naics-2022-pairs.md) defines the activity, review, screening and release gates. The [Wave 10 findings](../synthetic-naics-2022-scale-findings.md#wave-10-generation-and-qualification) record the stop. Reuse the [Plan 13](13-synthetic-naics-2022-wave-7-requalification.md) source-review, incumbent and scoped-generation patterns and the [Plan 15](15-synthetic-naics-2022-wave-9-requalification.md) independent replay and dispatch authentication patterns.

## Scope and proposed decisions

- Limit any release change to the activity decision for `334418` and, if warranted, one same-format candidate replacement for that code in a separately authorized requalification tranche. Preserve the evidence and decisions from all three ordinary Wave 10 tranches, including the terminal stop and first-round denominators. The ordinary Wave 10 repair budget remains exhausted.
- Start with an independent source review. Recommend a source-cited single-activity exception if the evidence supports it. That branch needs zero requests. A signed, substantively distinct operation supports one request. Any other result keeps Wave 11 closed. There is one scoped attempt at most, including a generation error or review failure.
- Preserve all 22,230 predecessor rows, the two `623990` witnesses in slots 22 and 25, all 16 resolved recurring pairs and their accepted witnesses, and all other admitted rows and activity decisions. Keep the original activity IDs and judgment fields on retained rows. Reconcile any revised activity designation in a signed evidence crosswalk.
- Freeze the 2022 manifest, eligible references, config, Census role inventory, baseline and comparison method. Census output is limited to counts by arm and role and artifact-level binding digests. Keep protected text, row identifiers or hashes, matching candidate IDs, similarity scores, per-code attribution and exclusion diffs out of all exported artifacts and diagnostics. Model fitting, embeddings and tuning are out of scope.
- Preserve 24,716 admitted descriptions, 1,000 opened codes and 284 opened gaps. All 25 `334418` slots are already filled. The 300 Wave 11 slots remain unopened until authorization. Stop at verified initial Wave 11 dispatch. Response generation belongs to a later run.

## Review focus

- Different board products can look like distinct activities. Task 2 requires observable differences in the production operation and an independent review of the full frozen scope.
- A new candidate can collide with a rejected historical attempt or replace a protected witness. Tasks 1–3 test complete history, incumbent priority and protected evidence.
- An exception can conceal the loss of exact support or a silent rewrite of prior rows. Tasks 2 and 3 verify surviving support and canonical row equality.
- An all-zero table can describe stale candidate bytes. Tasks 3 and 4 bind the comparison to the final selection and check it again on reopen.
- A caller can supply the correct digest for a substituted approval. Task 4 tests both approvals against independent pins.

## Task 1. Reproduce the held Wave 10 checkpoint

**Files and interface.** Add `src/labor_market_embeddings/synthetic_naics/scale_wave10_requalification.py` and `tests/synthetic_naics/test_scale_wave10_requalification.py`. Implement `verify_wave10_stop(artifact_root: Path) -> Wave10Stop` with the verified ledger, reviewed selection, complete attempts, frozen inputs and protection inventory. Use `artifacts/synthetic-naics/scale-2022-wave10-requalification/` for new run artifacts.

- [ ] Test rejection of a changed source pin, omitted repair attempt, substituted terminal decision, changed selected row or lost recurring-pair or predecessor witness.
- [ ] Reopen through `scale_wave10_execution.verified_execution` with the authenticated Plan 15 opening. Verify the 2,500 initial, 152 first-repair and 26 final-repair requests and their accepted stage chains. Verify terminal sequence from the signed receipt, decision `stop`, no failed rate waves, `334418` as the sole exhausted semantic code, and zero open recurring pairs. Recover all 27,057 historical attempts, including rejected, displaced and unselected candidates and prior exclusions, by replaying the verified stages. Preserve attempt identity, outcome and screening priority.
- [ ] Rebuild the held assembly, release and selection. Verify byte equality against the pins below, the selected row inventories above and field-for-field preservation of preceding rows. Derive protected candidate IDs from accepted evidence, including all currently required recurring-pair witnesses, and verify their membership in the held selection. Preserve the original Wave 10 mechanical rate `2498/2500`, exact rate `2465/2498` and format counts `783/798`, `890/900`, `492/500`, `300/300`.
- [ ] Run the pinned isolated comparator on the held candidate wire and authenticate the result against the held comparison pin. Both baseline and augmented arms must cover 4,042 validation and 3,013 test records each, with all eight exact and near count cells zero. The candidate counts are zero baseline additions and 24,716 augmented additions. Run the focused requalification test module and record verified input hashes.

Paths are relative to `artifacts/synthetic-naics/`. Under `scale-2022-wave10-execution/`, assembly means `assemblies/7ccaafffcaf7b53f9cf3e7323e237fea4883bbac199d4b901ece97d75e57ecda/` and release means `releases/009ecdd7af16aca2597648103ddbe7a7d9ede180524498488e4b24d4cc0e7ce8/`. Paths starting with `requests/`, `qualifications/` or `screens/` are also under that execution directory.

| Anchor | SHA-256 |
| --- | --- |
| `scale-2022-wave9-requalification/scoped-pass/receipt.json` | `caa8217ddc6510a1d64d4d48003cdb7d24243a2b83c7b3f8f318bdd720e36860` |
| `requests/w010-r1-initial/receipt.json` | `b60099998781bb0209e1d04c69c54c56bf58322eb57baa09e7b5ff0d821dc4c6` |
| `requests/w010-r2-repair/receipt.json` | `c56ba1d81baf4536423a1b1bb27adda8dc16cfd5908078ae57e1316a7425c55c` |
| `requests/w010-r3-repair/receipt.json` | `a8441dd7894294a6ab8d5a42a4f653d690ee488f0bb297fdf6be3522fa4535ae` |
| `qualifications/w010-r1-initial/receipt.json` | `52c76e96e7a2f70499748a230af7799419414d1c5e8146c019e36e60061a2182` |
| `qualifications/w010-r2-repair/receipt.json` | `91874b0622f70e942751fee78449b6581750920edd37bb7868d0c56c7fa69837` |
| `qualifications/w010-r3-repair/receipt.json` | `1dcf635f8601e07a193cb153c64850cfcd22e9532e71ebe18650601863ba3cd0` |
| `screens/w010-r3-repair/screened.jsonl` | `7199389ae9916aa1a2417aa3b5b4961173ffb705b8a4543bc9e412d314a8130f` |
| Assembly `receipt.json` | `d2dc4cd475c5c8ad070795ccf4c09396233119cf83497a7c079e93917a55d190` |
| Assembly `candidates.jsonl` | `3380ccbb29d7e081f1bc944064a6fcf0f5fd37f3a53b57e060fa2885fa4c1eea` |
| Assembly `comparison-template.json` | `7832571d65bc3bd4c47af67934c53d2a8fc19af8fb6a62950658cf3f78272365` |
| Release `receipt.json` | `a0b8bce32dfd602851ff3497cc810c29881dd44c36eed0ca213d21fe1d3fb476` |
| Release `corpus.parquet` | `ed25bbf3be3798f17b3e96ef157d1a75604ef53528154dd8f3e519307bee5db7` |
| Release `report.json` | `a418ce6c207dfb7062d91c76b9babca37f750f5a541a61036f1384da795f1bb8` |
| `scale-2022-wave10-handoffs/round-3/comparison.json` | `b87d8a8eb3ae304a0713c3217a82c58e28b13b5e2d6a9539e3f81c38037bd244` |
| `scale-2022/manifest.parquet` | `baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195` |
| `scale-2022/references.parquet` | `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125` |
| `scale-2022/config.json` | `a8061cdf9ea0b1d43573950acbd07ff15daec2829e96b7f58d8e3f0d14ef1fe4` |

## Task 2. Sign the scope decision and qualify any new evidence

**Files and interface.** Extend the Task 1 module and tests with `verify_scope_decision(stop: Wave10Stop, run: Path) -> ScopeDecision` and `qualify_target(stop: Wave10Stop, run: Path, decision: ScopeDecision) -> TargetEvidence`. Persist a closed-schema source record and independent activity audit. Bind any candidate to one signed design, slot, format and canonical attempt ID.

- [ ] Derive scope from the definition at `2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions!762` and all five frozen eligible index entries at `2022_NAICS_Index_File.xlsx:2022NAICS!10259`, `!10260`, `!10262`, `!10263` and `!10265`. Explain how each relates to loading components onto boards or manufacturing and shipping loaded boards. Explicitly check whether the definition's two formulations describe distinct production operations, and whether the personal computer modem entry establishes distinct in-scope manufacturing work. Memory boards, plotter controllers, the component being mounted, the customer and routine assembly stages alone establish no second activity. Check boundaries against bare-board manufacturing `334412` (definition row 758), semiconductor manufacture `334413` (759) and complete computer manufacture `334111` (743).
- [ ] Obtain a signed source disposition from a reviewer independent of design and generation. Record the eligible locators, operation and observable cues, boundary rationale, exact independently audited incumbent witness IDs and either `scope_exception`, `second_activity` or `hold`. For an exception, explain why the complete eligible evidence supports one substantive operation. Require an independently signed activity audit mapping at least one retained exact component-loading witness to that operation and confirming every retained `334418` row still has valid row-level coverage. Use zero generation requests and preserve every selected row byte for byte at the canonical row level.
- [ ] For a supported second activity, require a concrete description-level cue that is sufficient to distinguish that operation and establish `334418` as the primary activity. Reserve the independently exact, activity-confirmed incumbent evidence and every protected witness. Choose the lowest occupied `activity_2` compact slot among 10, 12, 14 and 16 whose incumbent is unprotected and unreserved. Bind the slot and incumbent in the independently audited design before export. If all four slots are reserved, hold. Prepare one fresh compact request with the same slot, no Census inputs and a distinct attempt ID. The existing incumbent stays selected until the replacement passes.
- [ ] Screen the fresh attempt against all 27,057 verified historical attempts under the existing global rules, keeping held incumbents' priority. Send only blind review packets to two independent reviewers. Require both to label it exactly `334418` independently, and require an activity auditor to confirm the assigned operation, its distinction from the incumbent and its primary-activity boundary. Reviewers and auditor must be distinct from each other and from source review, design and generation. Disagreement, error, mechanical failure, evidence loss or participant overlap ends the tranche with a hold. Seal any attempt and outcome once for replay.
- [ ] Test a board-product swap treated as a second operation, incomplete or changed citations, unsupported exception, missing exact or audit evidence, use of a protected slot, collision with rejected history, reviewer overlap, failed candidate, and an idempotent retry. Pass criteria are a verified exception with zero requests, or one admitted second-activity witness with both independently exact votes and distinct substantive coverage.

## Task 3. Qualify the cumulative selection and independently replay it

**Files and interface.** Add `src/labor_market_embeddings/synthetic_naics/scale_wave10_requalification_release.py` and `tests/synthetic_naics/test_scale_wave10_requalification_release.py`. Implement `qualify_selection(stop: Wave10Stop, run: Path, evidence: TargetEvidence) -> Path` and `independent_replay(stop: Wave10Stop, run: Path, reviewer_id: str) -> dict`. Reuse the shared selection and isolated comparison primitives.

- [ ] Recompute selection and qualification from authenticated ordinary and scoped evidence. For the exception branch require the same canonical rows, the same attempt history and one new signed code-level decision. For the replacement branch require exactly one allowed field-level row substitution in the same slot and format, exactly 27,058 attempts and valid selection-excluded custody of the displaced row. Verify all 16 resolved pairs in global review history, all protections, all other code decisions, original rate denominators, one row per occupied slot, normalized uniqueness, zero open semantic or rate holds and unchanged aggregate inventory. Carry quota-only gaps forward.
- [ ] Run a fresh comparison on the authenticated final candidate wire in the upstream isolated process using the frozen Plan 4 method, inputs and thresholds. Require zero exact and near matches in both roles in both arms, 4,042 validation and 3,013 test records per arm, and 24,716 augmented candidates. Bind the comparison, canonical corpus, report, scoped qualification and continuation history to the same final assembly. On any nonzero cell, produce a counts-only hold and stop.
- [ ] In a fresh process, have an independent reviewer rebuild the held checkpoint and scoped outcome from the original pins and sealed inputs, recheck participant eligibility, and reproduce the canonical qualification, selection, continuation proof, report, receipts and fresh comparison bytes. The reviewer must be independent of implementation, live operation, source review, design, generation, label review and activity audit. Require the approval to bind the exact qualification, assembly, comparison and approved plan. Pin the canonical approval digest in reviewed code or trusted release configuration outside the run artifacts before issuing the scoped pass.
- [ ] Test a purported pass with a changed survivor, false scope clearance, stale or nonzero comparison, missing attempt, reopened pair, lost witness or changed replay approval. Verify failed replays cannot publish a scoped pass.

## Task 4. Open initial Wave 11 after the authenticated pass

**Files and interface.** Extend the Task 3 module and tests with `dispatch_wave11(run: Path, *, replay_sha256: str, audit_sha256: str, reopen: bool = False) -> Path`. Route `wave11-initial` via `src/labor_market_embeddings/synthetic_naics/scale_cli.py` and extend `tests/synthetic_naics/test_scale_cli.py`. Follow the Plan 15 sealing pattern.

- [ ] After the scoped pass, design for the 12 Wave 11 codes in the frozen manifest's canonical order. Obtain an auditor independent of the designers, implementation, live operator and replay reviewer. Bind the exact design bytes, ordered codes, frozen inputs and scoped pass to the canonical design approval and independently pin that approval digest.
- [ ] Require the approved Plan 16 digest, independently pinned replay and design approvals, scoped qualification and final zero-match comparison, config, manifest, eligible references, audited design and continuation proof on export and reopen. Treat caller-supplied digests as assertions against trusted pins. Require an existing sealed receipt on reopen and validate every payload. Keep the ordinary Wave 10 path closed to Wave 11 dispatch.
- [ ] Test drift in either approval even with a matching caller digest, changed request payloads, a changed frozen input, each nonzero match category and early dispatch from either path. Run focused and full suites with the project environment, independent whole-change review and `git diff --check` before live dispatch.
- [ ] Export 12 batches and 300 requests in manifest order, 25 per code with 8 short, 9 compact, 5 owner-style and 3 close-code slots. Reopen in a fresh process and verify identical receipt and payload bytes. Record the pass or hold and aggregate inventories in `specs/synthetic-naics-2022-scale-findings.md` and `specs/deferred_items.md`. Stop at verified initial dispatch or the first unmet gate.

## Execution handoff

Run the tasks in order. From the execution worktree, set `NAICS_EMBEDDER_REPO=/Users/lowell/Projects/naics-embedder` and use the existing project environment, including the isolated comparator's audited dependencies from Wave 10. Run `.venv/bin/python -m pytest -q tests/synthetic_naics/test_scale_wave10_requalification.py` at Tasks 1 and 2, `.venv/bin/python -m pytest -q tests/synthetic_naics/test_scale_wave10_requalification_release.py` at Task 3, and `.venv/bin/python -m pytest -q tests/synthetic_naics` followed by `.venv/bin/python -m pytest -q` at Task 4. Resolve review findings before recording each verified checkpoint. Use separate records for the source decision, blind reviews if needed, independent activity audit, independent replay and Wave 11 design audit.
