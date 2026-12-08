# Synthetic NAICS 2022 Corpus Scale Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [x]`) syntax for tracking.

**Status: COMPLETE (2026-12-06)** — executed via subagent-driven-development. Deferred items in specs/deferred_items.md.

The owner closed the scale run on 2026-12-08 after Wave 11 passed and replay verified the local corpus of 25,016 descriptions across all 1,012 codes. The corpus has `partial` status with 284 unfilled slots. The 25,300-description target is deferred. The counts-only Census comparison is clear, and model fitting remains out of scope. [Closeout findings](../../synthetic-naics-2022-scale-findings.md#plan-4-closeout)

**Goal:** Produce a local corpus of 25,300 individually verified synthetic business descriptions, targeting 25 for each of the 1,012 detailed U.S. NAICS 2022 codes, with a measured shortfall if any code cannot meet its quota.

**Architecture:** Reuse the pilot's Census projection, prompt rendering, mechanical screening and blinded review contracts. Add a separate scale CLI that locks activity designs, batches and judgments, then selects exact-label rows by code and format across resumable waves. Verify the resulting corpus against held-out Census index roles in an isolated process before marking it complete.

**Tech Stack:** Python 3.12, uv, Polars, fastexcel, pytest, Parquet and JSONL. Use file-based handoffs for Codex generation and independent review, as in the pilot. Record actual runner identities and settings in each batch receipt.

**Spec:** [Approved pilot design and scale target](../../completed/synthetic-naics-2022-pairs.md). **Evidence:** [Pilot findings](../../findings/synthetic-naics-2022-pilot-findings.md).

## Global Constraints

- Load both pinned 2022 workbooks and the frozen roles from the source configuration in `config/synthetic_naics_pilot.json`. Require 1,012 detailed definition codes, 20,373 indexed entries across 1,010 codes, and 13,318 examples- or training-role index entries. Keep labels as six-digit strings. Derive index support after role filtering and allow definition-only grounding.
- For every code, target eight short activity phrases, nine compact directory descriptions, five owner-style descriptions and three close-code descriptions. Full-corpus format totals are 8,096, 9,108, 5,060 and 3,036. Preserve the code and format quotas through replacement. Use new rows for the scale corpus, including the pilot codes.
- Ground each activity in eligible source locators. Use NY DBE aggregate style guidance. Exclude firm-authored text, certifications, protected Census index phrases and protected benchmarks from all generation, design and review handoffs.
- The acceptance rule for each row is global mechanical eligibility, a reconciled blind label matching the intended six-digit code, and a confirmed activity represented by that row. Use 90% overall and 80% per format for the first-round quality gates. Keep every reviewed outcome in those denominators. Report observed review outcomes and their limitations as model-assisted judgments.
- Keep fits, embedding generation, training configuration, ITA reads and evaluation, corpus release, and independent-source admission out of scope. Write local artifacts under ignored `artifacts/synthetic-naics/scale-2022/`. Commit code, fictional tests, design configuration and aggregate findings.
- Record canonical artifact hashes, source locators, stable slot and candidate IDs, activity and contrast evidence, model/version/settings when exposed, prompt revision, and actual attempted, generated, screened, reviewed and admitted counts. Use separate immutable request, response, screen, review and final receipts. Keep the private label key separate from packets.

## Review Focus

- A ranged sector or a code absent from the eligible index could be dropped from the opening wave or taxonomy. Task 1 tests exact Census set coverage and definition-only rendering.
- An interrupted worker or concurrent retry could replace a prior receipt or inflate the first-attempt yield. Task 2 tests partial responses, identical replay, and a conflicting retry.
- A different-code duplicate could arrive after its counterpart has passed review. Task 2 tests that both are quarantined across wave boundaries and that the earlier quota is reopened.
- A design could claim distinct activities using different packages or destinations alone, or a cohort-wide rate could hide a failed format. Task 3 tests that neither case opens the wave gate.
- A full set of rows could be published with a stale Census clearance or without exact review evidence. Task 4 tests that neither snapshot receives a complete receipt.

## Decisions

- **D1** (owner, plan review, 2026-12-06) Plan for 25,300 synthetic NAICS examples based on the successful pilot. Applied in Tasks 1–5.
- **D2** (owner, plan review, 2026-12-06) Keep model fitting out of scope. Applied in Global Constraints and Task 5.
- **D3** (owner, plan review, 2026-12-06) Approve the scale plan for commit, pull request and execution handoff. Applied in Planning Policies and Execution Handoff.

## Planning Policies

- Start with 100 codes, including all 24 pilot codes and coverage of all 20 sectors. Run the remaining 912 codes in waves of up to 100. Freeze the sequence before generation.
- Schedule 25 first-round requests per code. Allow two targeted replacement rounds of up to five additional attempts per code per round, including attempts that end in an error. The ceiling is 35,420 requests across all codes. Report remaining shortfalls at that ceiling.
- Blind-review every mechanically eligible candidate in the current pass. Independently second-review every close-code candidate and one non-close candidate per code per pass when one is available. If all first-round rows pass screening, this is 25,300 primary and 4,048 secondary judgments, before replacements, activity audits and any adjudications. Use the opening wave to measure the workload before rolling out to other waves. Generation and review are model-assisted through separate workers.
- Apply the pilot's 80% mechanical yield floor to the fixed first-round denominator of each wave. An opening wave needs 2,000 of 2,500 first-round slots to pass screening. Carry the pilot's exact-label thresholds into each wave. Treat failure of a first-round gate as a stop for dispatching later waves under the current design. A new design and its requalification require an explicit decision after reviewing the failed receipts. Use targeted replacements within a passing wave for slot, activity and confusion deficits.

## File Structure

| Path | Responsibility |
| --- | --- |
| `config/synthetic_naics_scale.json` | Freeze wave policy, format quotas, thresholds, attempt limits and review seed. Reference the pilot source pins. |
| `src/labor_market_embeddings/synthetic_naics/scale_design.py` | Build the all-code manifest, validate activity designs and assign waves. |
| `src/labor_market_embeddings/synthetic_naics/scale_ledger.py` | Freeze generation requests, ingest responses, track attempts and produce globally screened snapshots. |
| `src/labor_market_embeddings/synthetic_naics/scale_review.py` | Build blind packets, reconcile judgments, verify activities and score wave gates. |
| `src/labor_market_embeddings/synthetic_naics/scale_release.py` | Select the local corpus, bind comparison evidence and report shortfalls. |
| `src/labor_market_embeddings/synthetic_naics/scale_cli.py` | Provide the file-based commands and immutable run receipts. |
| `specs/synthetic-naics-2022-scale-findings.md` | Record aggregate results from actual execution. |

### Task 1 — Freeze the taxonomy, waves and activity designs

**Files**

- Create: `config/synthetic_naics_scale.json`
- Create: `src/labor_market_embeddings/synthetic_naics/scale_design.py`
- Create: `src/labor_market_embeddings/synthetic_naics/scale_cli.py`
- Test: `tests/synthetic_naics/test_scale_design.py`

**Interfaces**

- Consumes `inputs.load_eligible_inputs(descriptions: Path, index: Path, roles: Path, config: dict) -> pl.DataFrame`, the pilot config, and the authenticated final pilot activity plans through the report-bound prepare configuration.
- Produces `build_manifest(references: pl.DataFrame, pilot_codes: set[str], settings: dict) -> pl.DataFrame` with `code, sector_code, eligible_index_count, wave`. Produces `validate_design(manifest: pl.DataFrame, references: pl.DataFrame, design: dict, *, wave: int) -> dict`. The returned value is a render-ready cohort of code-keyed plans in the pilot `activities`, `contrasts`, `scope_exception` and `prompt_guidance` shape, plus eligible source locators for each activity and contrast. CLI `prepare --descriptions PATH --index PATH --roles PATH --pilot-run-dir PATH --run-dir PATH` writes the pinned design settings, `references.parquet` and `manifest.parquet`. Every scale command takes `--run-dir`.

- [x] **Write failing tests.** In `test_manifest_retains_definition_only_codes_and_range_sectors`, assert a definition-only code remains with index count zero and that codes from prefixes 31 and 33, 44 and 45, and 48 and 49 share their canonical sectors. In `test_manifest_covers_exact_code_set_and_balances_opening_wave`, use a 1,012-code fixture with 20 sectors and a sector of only three codes. Assert the 24 pilot codes are in wave 1, all sectors are in wave 1, sizes are `[100] * 10 + [12]`, and the complete code set matches the workbook even when the index omits a code. Assert reordered inputs produce the same result. In `test_design_rejects_unsubstantiated_context`, reject foreign source locators, self-contrasts, missing distinguishing facts and a one-activity plan with an empty exception.
- [x] **Run red.** `uv run pytest -q tests/synthetic_naics/test_scale_design.py`. Expect missing scale interfaces.
- [x] **Implement the manifest.** Derive the code set from the pinned detailed definitions. Map only the three official ranged sectors explicitly, then sanity-check 20 sectors. Seed wave 1 with the pilot codes. Fill it by cycling through ascending canonical sector keys, taking the next code in each sector until wave 1 reaches 100. Within a sector prioritize definition-only codes, then codes with 1–2 eligible phrases, then other codes, using ascending code for ties. Continue round-robin over the remaining codes for subsequent waves. The manifest records the assigned wave and actual availability of eligible index phrases.
- [x] **Implement activity-design validation and prepare.** Ask design workers for at least two substantive activities per code, with three preferred where supported, and exactly three close-code contrasts with an eligible alternative definition and an explicit distinguishing fact. Activities need a code-matching definition or permitted index locator. Contrast evidence must cover the intended activity and the alternative definition. Require a cited reason for a single-activity exception, then require independent semantic verification in Task 3. Carry forward the final pilot's scope and contrasts after validating their locators. Retain the activity improvements for 327320, 484110 and 484121. Require an explicit trucking cue for local freight and enough context for a non-lawyer notarial office in short phrases. Prepare verifies the final pilot receipt before reusing its design.
- [x] **Run green.** `uv run pytest -q tests/synthetic_naics/test_scale_design.py tests/synthetic_naics/test_inputs.py`. Expect all tests to pass.
- [x] **Commit.** Stage the four task paths and commit `feat: freeze all-code synthetic NAICS scale design`.

### Task 2 — Generate in resumable batches and screen globally

**Files**

- Create: `src/labor_market_embeddings/synthetic_naics/scale_ledger.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_cli.py`
- Test: `tests/synthetic_naics/test_scale_ledger.py`

**Interfaces**

- Consumes Task 1's manifest and validated cohort, `generate.build_requests`, `generate.import_responses` and `screen.screen_candidates`.
- Produces `freeze_requests(references: pl.DataFrame, cohort: dict, slots: pl.DataFrame, *, run_id: str) -> pl.DataFrame`. Slots have `code, format, slot, attempt` plus the designated activity or contrast. Produces `screen_snapshot(candidates: pl.DataFrame, references: pl.DataFrame, *, confirmed_ids: set[str]) -> pl.DataFrame`. The screened history retains every attempted row, parent digests, active status and all reasons. Use the pilot `example_id` column name for each unique attempted candidate. Tie it to run ID, code, quota slot and attempt.
- CLI `requests --wave N --round N --design PATH [--tranche ID]` freezes initial or replacement requests. CLI `ingest --batch-id ID --responses PATH --model-version VERSION --generation-config PATH` imports one immutable code batch identified by the request receipt. CLI `screen --wave N --round N [--tranche ID]` publishes the globally screened snapshot after that full tranche has responses. Use tranche ID `initial` by default and grant a fresh ID to each later dispatch against the same wave and round.

- [x] **Write failing tests.** In `test_ingest_is_atomic_and_replay_does_not_inflate_yield`, assert a partial or foreign-ID response leaves no receipt, an identical replay preserves hashes and counts, and a conflicting concurrent replay yields a conflict without changing the frozen response. In `test_late_cross_code_collision_reopens_an_earlier_slot`, use the same normalized text in two waves with different labels and assert neither canonical candidate is eligible. In `test_late_same_code_duplicate_preserves_reviewed_incumbent`, assert the already reviewed exact row survives and the newcomer receives a duplicate reason. In `test_replacements_preserve_quota_and_count_generation_errors`, assert round 1 requests 25 slots and rounds 2 and 3 schedule at most five unresolved slots each, including slots with generation errors. Assert a fourth round, an unexpected code or a changed format is rejected.
- [x] **Run red.** `uv run pytest -q tests/synthetic_naics/test_scale_ledger.py`. Expect missing scale interfaces.
- [x] **Implement request and receipt logic.** Use the pilot's prompt semantics, optional index evidence, contrast rules and response validation. Reuse the prompt builder via extraction only if needed to specify a replacement activity and preserve pilot behavior. Retain stable quota slots and unique attempt IDs. Schedule up to five slots per code in each replacement round from the latest verified state. Give priority to unresolved confusion, then diversity, then remaining quota deficits. Within a priority group use ascending slot order. A diversity or confusion repair may request a new candidate for an occupied slot of the same format, preserving the incumbent until selection can verify that the replacement meets the gate. Reopen an existing quota after later invalidation and use any unspent rounds for that code. Each round is frozen once per code and may be issued later in a repair tranche for the code's original wave. When a cap is exhausted or prior-wave replacement is pending, show the code and format deficit. Persist locked payloads by batch, with an explicit error row for unsuccessful requests, and publish atomically. Keep the original screening snapshot and denominator for each wave. Make all steps local and replayable, with manual file handoff to the runner.
  > Deviation: The shared pilot prompt builder gained optional slot assignments and the original pilot behavior remained covered by its existing tests.
- [x] **Implement global screening.** Reuse pilot normalization and the 0.90 eligible-reference near-copy rule. Compare normalized generated text across all waves and attempts, including superseded rows for conflicting labels. Keep at most one active candidate per normalized text and quarantine all contenders when that text carries multiple codes. For same-code duplicates prefer a still-eligible exact-reviewed incumbent, then assign priority by wave, round and stable candidate ID. Recompute current eligibility after later waves without rewriting old receipts. Return structured counts by wave, code, sector, format and reason. Profile screening on an offline 25,300-row fixture and record elapsed time for the complete snapshot rather than repeatedly screening per worker.
- [x] **Run green.** `uv run pytest -q tests/synthetic_naics/test_scale_ledger.py tests/synthetic_naics/test_generate.py tests/synthetic_naics/test_screen.py`. Expect all tests to pass.
- [x] **Commit.** Stage the three task paths and commit `feat: add resumable scale batches and global screening`.

### Task 3 — Lock exact-label judgments and qualify waves

**Files**

- Create: `src/labor_market_embeddings/synthetic_naics/scale_review.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_cli.py`
- Test: `tests/synthetic_naics/test_scale_review.py`

**Interfaces**

- Consumes Task 2's screened snapshot, the Task 1 design, and pilot `review.packets` and `review.reconcile`.
- Produces `build_review_key(screened: pl.DataFrame, prior_ids: set[str], *, seed: int) -> pl.DataFrame` in the pilot key schema. Produces `qualify_wave(screened: pl.DataFrame, judged: pl.DataFrame, activities: pl.DataFrame, *, wave: int) -> dict`. Judged rows retain `example_id, review_id, assigned_code, outcome` and a digest-bound description and judgment receipt. Activity rows retain the pilot's per-code evidence fields, confirmed activity IDs and supporting exact review IDs. The wave receipt contains original slot and eligibility counts, per-format and overall first-round rates, recurring pairs, activity coverage, and `pass`, `needs_repair` or `stop`.
- CLI `review --wave N --round N [--tranche ID]` exports separate packets and a private key. CLI `qualify --wave N --round N [--tranche ID] --judgments PATH --resolutions PATH --activities PATH` records the locked judgments, independent adjudication and post-label activity audit.

- [x] **Write failing tests.** In `test_packets_cover_all_new_eligible_ids_and_hide_assignments`, assert both packets expose only opaque ID and description, every eligible candidate receives a primary ID, and all close descriptions plus one deterministically selected non-close row per code receive secondary IDs. Assert missing primary or mandated secondary rows, shared reviewer identities, missing disagreement resolutions, or changed description digests prevent qualification. In `test_wave_gates_use_frozen_denominators`, assert `2000/2500` mechanical passes and `1999/2500` stops an opening wave, `90/100` overall passes and `89/100` stops, and `8/10` passes a format while `7/10` stops even if the overall threshold passes. In `test_activity_claims_and_recurring_confusions_hold_wave`, assert an audit rejecting package- or destination-only variants prevents a pass and two independent wrong assignments for one unordered code pair trigger repair. Assert a later third wave that repeats a previously observed unordered pair also triggers repair.
- [x] **Run red.** `uv run pytest -q tests/synthetic_naics/test_scale_review.py`. Expect missing scale interfaces.
- [x] **Implement review.** Freeze seeded, separately ordered packets from eligible rows without intended labels, rationale from generation, contrast metadata or source hints. Give both pass teams the eligible codebook with the full six-digit candidate universe. Lock each pass before joining the private key, use distinct reviewers across passes and independent adjudication for disagreements. Reuse judgments only for unchanged candidate IDs and description digests. Join after adjudication, keeping exact, ambiguous/broader and different-code outcomes. Record first-round rates by wave and report them also by sector and code. A late collision affects current inventory and preserves the historical rate with its original denominator.
  > Deviation: The CLI publishes independent pass locks, the disagreement handoff and the post-label activity packet in separate steps before final qualification.
- [x] **Implement activity and wave gates.** After label review, verify each code's activity design independently of generation. Require examples supporting at least two genuinely distinct activities, or a cited scope exception with evidence for the supported activity. At row level require audit confirmation that the described activity matches the assignment for every admitted row, and record a code-level diversity decision backed by exact review IDs. Use included, audit-confirmed rows for the final diversity check. Resolve recurring unordered pairs across the global review history once at least two distinct normalized descriptions produce the same pair of intended and assigned codes. Exclude the implicated mislabels, record the boundary and corrective action, and verify a fresh exact-reviewed and independently second-reviewed close-code row per affected intended code that distinguishes the pair. Reopen the issue if another distinct mislabel repeats the same pair after resolution. Leave it open if the replacement cannot demonstrate the distinction. Screen every snapshot globally, review new eligible rows, and retain first-round metrics. Stop later-wave dispatch when an immutable rate gate fails or a diversity or confusion repair remains unresolved after its attempt budget. Quota-only deficits are reported and may carry forward for later repair within their cap.
- [x] **Run green.** `uv run pytest -q tests/synthetic_naics/test_scale_review.py tests/synthetic_naics/test_review_sample.py tests/synthetic_naics/test_report.py`. Expect all tests to pass.
- [x] **Commit.** Stage the three task paths and commit `feat: qualify scale waves with blind exact-label review`.

### Task 4 — Publish a local, digest-bound corpus and coverage report

**Files**

- Create: `src/labor_market_embeddings/synthetic_naics/scale_release.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_cli.py`
- Test: `tests/synthetic_naics/test_scale_release.py`
- Test: `tests/synthetic_naics/test_scale_cli.py`

**Interfaces**

- Consumes the verified manifest, global screen, locked judgment and activity evidence, and the pinned `screen.comparison_receipt` contract.
- Produces `select_corpus(screened: pl.DataFrame, judged: pl.DataFrame, activities: pl.DataFrame, manifest: pl.DataFrame) -> pl.DataFrame` and `coverage_report(corpus: pl.DataFrame, manifest: pl.DataFrame, wave_receipts: list[dict], comparison: dict) -> dict`. Corpus columns are `example_id, code, description, format, slot, activity_id, source_locators, alternative_code, distinguishing_fact, prompt_revision, model_version, generation_config, batch_sha256, judgment_sha256, activity_sha256, provenance`, with `provenance = "synthetic"`. CLI `assemble` freezes the canonical candidate snapshot for the Census comparison. CLI `report --comparison PATH` verifies the comparison and publishes the versioned local dataset and aggregate report. Omit `--comparison` to record an unavailable check and withhold a complete receipt.

- [x] **Write failing tests.** In `test_full_inventory_needs_every_code_and_format`, assert 25,300 rows, exactly 25 per code and format counts `[8096, 9108, 5060, 3036]`. Delete one close slot and add one surplus short slot, then assert one explicit close deficit and a partial status. In `test_review_and_comparison_must_bind_final_snapshot`, assert ambiguity, missing activity evidence and changed descriptions cannot be admitted and that a stale comparison, missing role, nonzero match or failed baseline withholds a complete receipt. In `test_scale_cli_replays_offline`, drive miniature two-wave data from pinned fictional inputs through stub generation and review, a collision and scoped retry, then comparison and reporting. Assert identical replay preserves the corpus and receipt hashes and a tampered artifact causes a verification error with no publication.
- [x] **Run red.** `uv run pytest -q tests/synthetic_naics/test_scale_release.py tests/synthetic_naics/test_scale_cli.py`. Expect missing scale interfaces.
- [x] **Implement selection.** Join by candidate ID, verify current text and evidence digests, require exact reviewed labels and confirmed row activity, and admit at most one candidate for each quota slot. Choose live confusion-resolution evidence first, then reserve compatible slots for at least two confirmed activities or the approved single-activity exception. Fill other slots in stable candidate ID order. If required evidence competes for the same slots and no eligible assignment satisfies it, report the resulting gate failure and the affected code. Report coverage for every intended code and format, including zeros. Keep failures, disagreements, retry counts and rejection reasons in the aggregate ledgers. Export only `description` as query text. Keep the full provenance columns as metadata.
- [x] **Implement the comparison and completion gate.** Reuse the pinned `naics_embedder.panels.index_roles.verify_role_leakage` at commit `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9` in the authorized, isolated process from the pilot. Check the incumbent baseline and incumbent plus all proposed final descriptions, against 4,042 validation and 3,013 test rows. Import only counts and the verified method, input, baseline and candidate digests. Keep match samples and protected text inside the isolated process. Use `comparison_status` values `clear`, `pending` and `issue`. A new corpus snapshot requires a fresh comparison. Mark `status = "complete"` only when the 25,300-row allocation, global uniqueness, row evidence, activity checks, wave gates, resolved confusion and Census audit all pass. Otherwise use `status = "partial"` and record each blocking gate, including a pending or failed comparison. Carry `fitting_status = "out_of_scope"` in every report.
  > Deviation: The isolated runner matches the pinned upstream method against digest-verified local incumbent Parquets and emits a counts-only envelope.
- [x] **Run green.** `uv run pytest -q`. Expect all scale, pilot and existing growth tests to pass.
- [x] **Commit.** Stage the four task paths and commit `feat: assemble and verify the local synthetic NAICS corpus`.

### Task 5 — Run the opening wave, scale in waves and record findings

**Files**

- Create: `specs/synthetic-naics-2022-scale-findings.md`
- Write local artifacts: `artifacts/synthetic-naics/scale-2022/`

**Interfaces**

- Consumes the scale CLI from Tasks 1–4. In the commands below use `uv run python -m labor_market_embeddings.synthetic_naics.scale_cli` followed by the listed arguments. Resolve all paths against the main checkout when running from an isolated worktree. Use the cached Census workbooks and exact roles paths from the final pilot prepare receipt and verify their hashes again.
- Produces versioned local `corpus.parquet`, `report.json`, receipts and an aggregate findings document. A partial snapshot retains the counts and exact deficits so a later run can resume.

- [x] **Prepare.** Run `prepare --descriptions PATH --index PATH --roles PATH --pilot-run-dir PATH --run-dir PATH` with the final pilot's `attempt-2` directory. Check 1,012 code strings, 20 sectors, 13,318 eligible index phrases and the locked wave counts. Freeze the approved activity and contrast designs from the eligible projection before each wave's request export.
- [x] **Run wave 1.** Run `requests --wave 1 --round 1 --design PATH --run-dir PATH`, ingest every batch, then run `screen`, `review` and `qualify` with `--wave 1 --round 1` and the required paths. Check 2,500 frozen slots, an exact response or explicit error for each slot, at least 2,000 mechanically eligible first-round rows, and the 90% overall and 80% per-format reviewed thresholds. Record throughput, retry count, reviewer agreement, elapsed time and actual runner settings. Estimate the remaining worker and review workload from the opening wave and record the basis and units. Apply only the two bounded replacement rounds for slot, activity and confusion deficits. Before wave 2, record the quality result, activity and confusion clearance and any outstanding quota-only deficit.
- [x] **Scale through wave 11.** Use the same commands and checks in manifest order. Parallelize independent code batches and blind review packets within a wave while keeping immutable tranche and wave checkpoints. If a rate gate fails, suspend later dispatch under that design and record the stop. Recheck prior-wave inventory when new candidates introduce collisions. Queue affected earlier slots in their original wave for eligible replacement rounds. Preserve all earlier evidence and initial denominators.
  > The initial run stopped in wave 1 after both diversity repair rounds for 312112 and 561520. The approved continuations reached Wave 11, which passed qualification and filled all 300 Wave 11 slots. The cumulative local corpus contains 25,016 descriptions and remains partial with 284 earlier-wave quota gaps. See [the final findings](../../synthetic-naics-2022-scale-findings.md#wave-11-generation-and-qualification).
- [x] **Run the Census comparison and replay.** Run `assemble --run-dir PATH`, send only the proposed snapshot to the isolated comparison process and run `report --comparison PATH --run-dir PATH` with the counts-only receipt. Re-run report with identical inputs and check byte-identical corpus and report hashes. Confirm the persisted corpus and report agree on totals, code and format counts, normalized uniqueness and exact review lineage. Read any pending or issue statuses and record their coverage in findings.
- [x] **Record results and commit.** In the findings document, report attempted, generated, mechanically eligible, reviewed and admitted counts, first-pass yield, label rates by wave and format, agreement and adjudications, diversity exceptions, recurring confusions and quota shortfalls. Include provenance digests and artifact paths. Explain that review was model-assisted and record the scope of the measured accuracy. Run `uv run pytest -q` and `git diff --check`. Stage only findings and commit `docs: record full-scale synthetic NAICS corpus findings`. Record the final corpus and comparison statuses. The fitting status remains out of scope.

## Execution handoff

Use subagent-driven-development with separate implementation and review ownership per task. The scale run starts in Task 5 after the offline path and source boundaries have been verified.
