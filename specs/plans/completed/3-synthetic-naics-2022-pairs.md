# Synthetic NAICS 2022 Pairs Pilot Implementation Plan

**Status · December 5, 2026.** Complete. Executed with subagent-driven-development.

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate and screen 600 initial Census-grounded descriptions across 24 NAICS 2022 codes, review a frozen sample of 144, and issue a documented scale or revise decision.

**Architecture:** Prepare prompt inputs from pinned Census workbooks and a frozen index-role assignment. Import structured batch responses, screen them, and export blinded review packets. Join locked judgments to a private key and calculate the scale decision from the review and yield ledgers.

**Tech Stack:** Python 3.12, uv, fastexcel, Polars, scikit-learn, pytest, JSONL and CSV. Generation uses a recorded external batch runner and a local request/response contract.

**Spec:** [Synthetic NAICS 2022 pairs pilot](../../completed/synthetic-naics-2022-pairs.md), approved December 5, 2026.

## Global Constraints

- Use native six-digit 2022 labels as strings. Pin the two approved workbook bytes and sheets. Require 1,012 detailed definitions and 20,373 nonblank index entries across 1,010 codes. Definition-only prompting must work.
- Freeze 24 codes and 25 slots per code. Per code the mix is eight short phrases, nine compact descriptions, five owner-style descriptions and three close-code descriptions. Totals are 192, 216, 120 and 72 respectively.
- Only examples- and training-role index rows may ground prompts. Use New York DBE aggregate style guidance from the spec. Keep firm text, certifications, and protected benchmark text out of generation and review.
- Draw six mechanically eligible examples per code with every format represented. Review 144 examples blind to intended labels, with independent second review for every sampled close-code item and a sample of the other items. Hold ambiguous and different-code outcomes out of the exact-label inventory.
- Apply inclusive 90% overall and 80% per-format thresholds, using all reviewed items in the denominators. Resolve recurring code confusion, verify activity diversity, and account for usable yield.
- Record comparison coverage and unresolved checks. The pilot may conclude before protected comparisons clear. Hold fitting pending clearance. Scaling to 25,300 pairs, fitting, ITA evaluation and admission to the independent-source corpus are outside this plan.
- Store generated data, requests, responses, keys and row-level judgments under ignored `artifacts/synthetic-naics/`. Commit code, fabricated fixtures, frozen design configuration and aggregate findings. Keep study runs immutable after publication and record superseding attempts.

## Review Focus

- An index row discarded before ID assignment would shift later roles and leak held-out phrases. Test source row identity across a discarded row and reject duplicate, missing and code-mismatched role assignments in Task 1.
- A partial batch response could hide failed slots or replace another batch's responses. Test import rejection, resumable batches and unchanged prior receipts in Task 2.
- Normalized duplicates carrying different labels could enter review as two independent observations. Test collision quarantine across codes and retry attempts in Task 3.
- A code missing one format after screening could still supply six descriptions. Test that selection refuses to emit a packet and diagnoses that exact deficit in Task 3.
- Missing judgments or unresolved disagreements could shrink the denominator and inflate accuracy. Test that the score command withholds a decision and names the unresolved review IDs in Task 4.

## Decisions

- **D1** (owner, plan review, 2026-12-05) Keep the approved spec and the plan for the 600-example pilot in `labor-market-embeddings`. Applied in the Spec and Global Constraints.
- **D2** (owner, plan review, 2026-12-05) Require at least 480 of 600 active slots to survive mechanical screening before recommending scale. Applied in Task 4.

## File Structure

| Path | Responsibility |
| --- | --- |
| `config/synthetic_naics_pilot.json` | Workbook and role hashes, seed, cohort, activity plans, format quotas, screening rules and decision rules. |
| `src/labor_market_embeddings/synthetic_naics/inputs.py` | Verify source bytes and export prompt-eligible references with row locators. |
| `src/labor_market_embeddings/synthetic_naics/generate.py` | Freeze the 600 generation slots, render requests and validate batch imports. |
| `src/labor_market_embeddings/synthetic_naics/screen.py` | Check text and labels, retain screening results, and track separate held-out comparison coverage. |
| `src/labor_market_embeddings/synthetic_naics/review.py` | Draw deterministic samples and reconcile blinded judgments. |
| `src/labor_market_embeddings/synthetic_naics/cli.py` | Expose `prepare`, `ingest`, `sample` and `report` through `uv run python -m labor_market_embeddings.synthetic_naics.cli`. |
| `tests/synthetic_naics/` | Offline regression cases and a complete simulated pilot. |
| `specs/synthetic-naics-2022-pilot-findings.md` | Cohort rationale, observed yield, review results, comparison status and the scale decision. |

Use `Path` from `pathlib` and `pl` for Polars. Table schemas below list required columns. Use an opaque stable primary key per example, derived from `(pilot_id, attempt, code, format, slot)` in a fixed order. Give each review round a separate key namespace. Preserve the stable logical slot across retries. Assign stable activity IDs in configuration. A receipt records SHA-256 of stage inputs and outputs, parent receipt, schema version and command settings. Reusing an identical receipt is idempotent. A conflicting write to an existing receipt path fails. For a new attempt, start from the prior receipt and supersede only the specified slots. Compute and validate outputs before atomically publishing new receipt directories.

### Task 1 — Authenticate and project the eligible Census inputs

- Create: `config/synthetic_naics_pilot.json`, `src/labor_market_embeddings/synthetic_naics/__init__.py`, `src/labor_market_embeddings/synthetic_naics/inputs.py`
- Test: `tests/synthetic_naics/test_inputs.py`

**Interfaces**

- `load_eligible_inputs(descriptions: Path, index: Path, roles: Path, config: dict) -> pl.DataFrame` returns `code, kind, text, locator` for `title`, `definition` and eligible `index` references. A locator is `filename:sheet!physical_excel_row`. Keep individual definition chunks with their physical row locators.
- The role file is the sibling `naics-embedder/conf/data/index_roles.csv`, supplied explicitly at runtime. Pin SHA-256 `05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a`. The corresponding upstream provenance records `examples=6118, training=7200, validation=4042, test=3013`. Accept an exact copy at a different path.

- [x] **Write failing tests.** `test_frozen_roles_follow_physical_rows` expects the role of fixture row 4 to remain the one keyed by `entry_id == 2` after a discarded row 3. Assert that the held-out row 4 sentinel is absent, a permitted row after it retains its physical locator, and a zero-index code's definition is present. `test_input_drift_refuses_projection` parametrizes bad bytes, duplicated role IDs, missing role rows, unknown roles and mapped-code mismatch and expects a source-specific `ValueError`. `test_definition_sections_keep_physical_locators` expects definition continuation rows under the same code and excludes cross-references and illustrative examples from prompt inputs.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_inputs.py`. Expect collection failure for the missing module.
- [x] Implement the projection. Read the Census config entries `descriptions_2022` and `index_2022` for the existing source conventions. Reuse the workbook parsing conventions in `growth/naics.py` with a narrowly shared helper if it preserves the existing growth behavior. The descriptions file has `Code`, `Title` and `Description`. Assign index `entry_id` before filtering, with Excel row `entry_id + 2`. Validate counts and the one-to-one `entry_id,code` match, then select permitted roles before materializing index text into any downstream artifact. Pin workbook hashes and sheet names exactly as in the spec.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_inputs.py tests/growth/test_naics.py`. Expect all tests to pass.
- [x] Commit the configuration, input module and tests as `feat: verify synthetic NAICS pilot inputs`.

### Task 2 — Freeze the cohort and generation requests

- Modify: `config/synthetic_naics_pilot.json`
- Create: `src/labor_market_embeddings/synthetic_naics/generate.py`, `src/labor_market_embeddings/synthetic_naics/cli.py`
- Test: `tests/synthetic_naics/test_generate.py`

**Interfaces**

- `build_requests(references: pl.DataFrame, config: dict, *, pilot_id: str, attempt: int) -> pl.DataFrame` returns `example_id, code, format, slot, activity_id, source_locators, alternative_code, distinguishing_fact, prompt_revision, prompt`.
- `import_responses(requests: pl.DataFrame, responses: pl.DataFrame, *, model_version: str, generation_config: dict) -> pl.DataFrame` adds `description, response_status, model_version, generation_config` and retains request metadata. Per batch, responses contain exactly one row per assigned ID with `example_id, description, response_status`. Allow explicit `generated` and `generation_error` outcomes, with a required `diagnostic` value for errors. A missing response ID is an incomplete batch.
- `prepare --descriptions PATH --index PATH --roles PATH --config PATH --run-dir PATH` publishes `requests.jsonl` and a receipt. `ingest --run-dir PATH --batch-id ID --responses PATH --model-version ID --generation-config PATH` uses the batch's frozen request subset, validates the response, and publishes the candidate ledger and receipt. Freeze batches by code, one batch of 25 for each initial code. For revisions, add `prepare --previous-run PATH --replace-codes CODE[,CODE...]`; derive the next attempt and carry the prior active slots for other codes forward. Record prompt revisions by batch.

| Cohort | Codes | Contrast to test |
| --- | --- | --- |
| Baking and retail | 311811, 311812, 311813, 445291 | On-site production, wholesale production, frozen products and resale. |
| Freight | 484110, 484121, 484122, 484220, 484230 | Locality, truckload and general versus specialized cargo. |
| Design and site services | 541320, 541330, 541360, 541370, 561730 | Professional design or surveying versus field services, including geophysical survey scope. |
| Computing | 541511, 541512, 541513 | Custom programming, systems design and facilities operation. |
| Infrastructure and construction materials | 237310, 238210, 238310, 327320, 423320 | Civil construction, trade scope, manufacturing and merchant wholesaling. |
| Definition-only | 112130, 541120 | Generalize with zero eligible index rows, across goods and services. |

- [x] **Write failing tests.** `test_prepare_has_frozen_mix_and_sources` asserts `len(requests) == 600`, totals `(192, 216, 120, 72)`, 24 codes and 25 per code. Check uniqueness, at least two documented activities per code or an explicit scope exception, grounded sources, different valid alternatives for the intended and competing labels, and absence of held-out sentinel text. `test_ingest_rejects_incomplete_or_foreign_batch` removes, repeats and substitutes IDs, expects refusal, then verifies a valid import and an identical replay preserve the receipt. Include an explicit error row and check that it counts toward attempted slots.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_generate.py`. Expect failures for missing generation and CLI interfaces.
- [x] Add per-code activity plans and rationales to the frozen config. Verify the listed codes and contrasts against the pinned definitions. For each close-code slot, pin the alternative code and the fact that distinguishes it, using both definitions when appropriate. Allow alternatives outside the cohort. Prompt for original description text only in the response field, grounding the activity and asking for the intended format. Preserve row locators, prompt revision, exact requests and model settings. Enforce the response contract and append-only receipts.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_generate.py`. Expect all tests to pass.
- [x] Commit the generation module, CLI, config and tests as `feat: freeze and import NAICS pilot batches`.

### Task 3 — Screen the inventory and publish blind packets

> Deviation: The seed lives in the sampling module and the immutable review receipts. Adjudication uses a separate screening revision and preserves the original yield.

- Create: `src/labor_market_embeddings/synthetic_naics/screen.py`, `src/labor_market_embeddings/synthetic_naics/review.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/cli.py`
- Test: `tests/synthetic_naics/test_screen.py`, `tests/synthetic_naics/test_review_sample.py`

**Interfaces**

- `screen_candidates(candidates: pl.DataFrame, references: pl.DataFrame) -> pl.DataFrame` adds `normalized_text, rejection_reasons, mechanically_eligible`. Pass complete attempt history for cross-code collision detection. Use active slot versions for same-code deduplication and sampling.
- `draw_review_sample(screened: pl.DataFrame, *, seed: int, prior_reviewed_texts: set[str]) -> pl.DataFrame` returns the private `review_id, example_id, needs_second_review` key. `sample --run-dir PATH` writes the key separately and exports two independently shuffled CSVs containing only `review_id,description`. Accept optional `--collision-resolutions PATH` with normalized key, selected example ID (or blank to exclude the group), and rationale. On a retry, exclude normalized descriptions from any earlier packet. Include a reference-only packet with approved 2022 definitions/titles and permitted index entries across the codebook so reviewers can choose an outside code.

- [x] **Write failing tests.** `test_screen_reasons_and_cross_attempt_collision` asserts distinct reason flags for invalid code, punctuation-only text, generation error, repeated normalized text with the same code, cross-code normalized collision, and Census exact/near-copy. Include a `9/10` threshold equality fixture, a below-threshold fixture and two distinct candidates that survive. All versions tied to a cross-code collision are ineligible until documented adjudication. `test_sample_is_seeded_blind_and_stratified` checks 144 primary rows, exactly six per code, each format represented, deterministic IDs despite input reorder, and no label-bearing columns in the packets. Give a retry an already-reviewed normalized description and assert it is absent from the new packet. `test_sample_refuses_missing_format_even_with_six_eligible` expects a named code/format deficit and no packet.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_screen.py tests/synthetic_naics/test_review_sample.py`. Expect collection failure for missing modules or interfaces.
- [x] Implement screening. Freeze the eligible-reference rule as ASCII lowercase and collapse non-alphanumeric runs to a space, compare normalized whole descriptions and sentence segments with normalized titles, definition sentences and eligible index entries, and mark equality or word-boundary character trigram Jaccard at least `9/10` using an integer comparison. Store match type and eligible locator, where present. For within-batch normalized same-code matches keep the lowest eligible stable ID per text. For any normalized cross-code collision quarantine the group and record the adjudication separately before any version becomes eligible.
- [x] Track held-out index comparison through a separate receipt. Use the existing `naics_embedder.panels.index_roles.verify_role_leakage` rules and the pinned role table in an authorized context, with screened candidate descriptions supplied as extra texts. Record the upstream outcome even when it raises for a match. Accept only the applicable candidate digest, checked role coverage, method revision, counts and clearance or issue status. Record unavailable or unresolved checks explicitly. Keep held-out strings and match examples out of this repo's generation, screening and review artifacts. Do not invoke ITA reads.
- [x] Implement packet selection. Within each code take one per format, then two more from the remaining pool by seeded hash of stable ID, preferring unseen activity IDs when possible. Rank independently for packet ordering. Second-review every sampled close-code item plus one seeded non-close item per code. Require separate reviewer identities and ask reviewers to record their best six-digit code or a broader/ambiguous judgment, a short rationale and the cited Census reference. The private key and generation metadata remain with the coordinator.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_screen.py tests/synthetic_naics/test_review_sample.py`. Expect all tests to pass.
- [x] Commit screening, sampling, CLI changes and tests as `feat: screen and sample synthetic NAICS candidates`.

### Task 4 — Reconcile review and produce the scale decision

> Deviation: Versioned reports can attach Census-cited confusion evidence and recover original yield from partially ingested attempts through verified origin receipts.

- Modify: `src/labor_market_embeddings/synthetic_naics/review.py`, `src/labor_market_embeddings/synthetic_naics/cli.py`
- Test: `tests/synthetic_naics/test_report.py`, `tests/synthetic_naics/test_cli.py`

**Interfaces**

- `score_review(sample: pl.DataFrame, judgments: pl.DataFrame, resolutions: pl.DataFrame, screened: pl.DataFrame, config: dict, *, comparison: dict | None, activity_checks: pl.DataFrame) -> dict` joins by opaque review ID and returns decision, numerator and denominator by format and overall, confusion groups, diversity, screening yield and comparison status. Rows in `judgments` carry `review_id, reviewer_id, review_pass, assigned_code, rationale, reference_locator`. A blank `assigned_code` means broader/ambiguous. `resolutions` carry `review_id, assigned_code, rationale, resolver_id`.
- `report --run-dir PATH --primary PATH --secondary PATH --resolutions PATH --activity-checks PATH [--comparison PATH]` writes `report.json` with the data decision `scale` or `revise`, plus a separate fitting-clearance status. It fails if a required judgment or disagreement resolution is missing. Permit a header-only resolution file if there are no disagreements. Activity checks carry `code, confirmed_activity_ids, scope_exception, rationale` with linked review IDs as evidence. A missing comparison receipt means pending.

- [x] **Write failing tests.** `test_decision_keeps_every_reviewed_row_in_denominator` asserts `130/144` passes the overall threshold and `129/144` fails. Test a format exactly at 80% and one below, independently of the overall pass. `test_report_requires_independent_complete_review` checks missing, duplicated, foreign and same-reviewer rows, and requires a resolution on a disagreement. `test_pass_requires_coverage_confusion_resolution_and_yield` checks a repeated unordered intended/assigned pair, one-activity collapse, low screening yield and pending external comparisons. The first three block scale. Pending comparisons remain visible in a passing data report, and a stale receipt cannot clear the active candidate digest. `test_cli_end_to_end_offline` runs prepare, ingest, sample and report with a fabricated 24-code cohort and stub generator, asserting artifacts, accounting and no data/provider network calls.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_report.py tests/synthetic_naics/test_cli.py`. Expect failures for missing report behavior.
- [x] Implement reconciliation and reporting. Freeze judgments before looking up intended labels. Preserve both original judgments and the adjudication. A valid different code counts as different-code, a blank assignment as broader/ambiguous and a matching code as exact intended. Reject unknown assigned codes and mismatched review rounds. Compare thresholds using integer counts. Report attempted, generated and mechanically eligible counts by code, format, attempt and reason. Distinguish independently confirmed examples from unreviewed eligible inventory.
- [x] Implement the pilot defaults for the scale decision. Treat two or more final different-code assignments involving the same unordered code pair as recurring confusion. Record the distinction and corrective action in the attempt findings. A repeated confusion in the active review means revise. Record it as resolved in the findings once a fresh review of the affected group passes without that recurrence. Require at least two grounded distinct activities among eligible examples for each code, backed by reviewed text where supported. Require the coordinator to record any verified definition-limited exception in the findings and exclude wording-only variation from the activity count. Require at least 480 mechanically eligible examples out of 600 active slots (80%) and a feasible review sample per code. Project candidate requirements for 25 accepted examples using measured screening yield and reviewed exact-label rates. Label the result as an estimate, give the underlying counts, and report code-level shortfalls and unavailable estimates. Keep first-pass and final yields visible if revisions are needed.
- [x] Run `uv run pytest -q`. Expect the offline end-to-end and existing growth tests to pass.
- [x] Commit the report implementation and tests as `feat: report blinded NAICS pilot outcomes`.

### Task 5 — Execute the pilot and publish the findings

> Deviation: The isolated checkout used absolute paths for the pinned cached inputs and the durable local artifacts. Codex workers generated the descriptions and two separate model reviewers handled the blind passes.

- Create: `specs/synthetic-naics-2022-pilot-findings.md`

- [x] Run the CLI's `prepare` command below from the repository root. Expect a verified receipt, a cohort of 24 and 600 request rows.

```bash
uv run python -m labor_market_embeddings.synthetic_naics.cli prepare \
  --descriptions artifacts/naics-growth/inputs/files/6222c4d87dcf984970e0ff8a49862ed54b546b089d03956be3f285900cd3d66c/census/2022_NAICS_Descriptions.xlsx \
  --index artifacts/naics-growth/inputs/files/6506b37b9546dd9cec1f8b79e0b38b68e547a5cce5fd6f8332d35024dbd6cd63/census/2022_NAICS_Index_File.xlsx \
  --roles ../naics-embedder/conf/data/index_roles.csv \
  --config config/synthetic_naics_pilot.json \
  --run-dir artifacts/synthetic-naics/pilot-2022/attempt-1
```

- [x] Choose and record an available generation runner and exact model version before sending the requests. Freeze the runner settings and prompt revision. Generate one response file per code batch, then run the planned `ingest` command for each one with its code as the batch ID. Confirm 600 attempted slots, including any explicit generation errors, and 24 batch receipts.
- [x] Run the planned `sample` command after ingestion. Resolve any normalized cross-label adjudications with Census evidence. Expect a frozen key and 144 primary review rows. If any code cannot supply six items with every format represented, preserve the attempt's yield and revise the affected batch before distributing any packet.
- [x] Assign the two independent reviewers and collect both locked CSVs. Resolve disagreements with Census evidence, retaining original judgments. Record activity coverage evidence and classify causes of ineligible or incorrectly labeled descriptions.
- [x] Run the planned `report` command with the locked judgments and resolutions, providing any authorized comparison receipt. Verify 144 final review results, 24 code summaries, four format summaries, initial and active yield, activity coverage, confusion rulings and a separate comparison status. Use `revise` as a valid outcome.
- [x] If revision is required, preserve prior results, change only the affected formats or code groups, and create a new attempt with recorded corrective actions. Hold the code cohort and quotas fixed, issue new review IDs, and draw 144 fresh descriptions with no exact normalized repeats from any earlier packet. Generate more replacements if the eligible unseen pool cannot meet the quotas. Record the initial decision and each rerun's decision in the findings.
- [x] Write and commit `specs/synthetic-naics-2022-pilot-findings.md` as `docs: record synthetic NAICS pilot findings`. Include pinned source and run receipts, cohort rationale, observed yield, accuracy numerators and denominators, activity diversity, recurring confusions and their disposition, scale recommendation, and outstanding fitting checks. Record whether the projected run can reach 25 accepted examples per code and identify any supported shortfalls. Finish after the documented pilot decision. Full-scale generation and the ITA model comparison have separate gates in the spec.
