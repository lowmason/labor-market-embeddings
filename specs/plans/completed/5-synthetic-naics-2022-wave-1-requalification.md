# Targeted Synthetic 2022 NAICS Wave 1 Requalification Implementation Plan

**Status: COMPLETE (2026-12-06)** — executed via subagent-driven-development. Deferred items in specs/deferred_items.md.

The independent audit held the 50-slot cohort before request export. [Requalification findings](../../synthetic-naics-2022-wave-1-requalification-findings.md)

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Run one 50-request continuation and establish whether the opening wave qualifies to resume.

**Architecture:** Open the stopped parent read-only and bind a separate continuation to it. Reuse scale batch, review, selection, and comparison logic, then verify a continuation-specific qualification receipt against the full Wave 1 evidence.

**Tech Stack:** Python, Polars, pytest, local JSONL and Parquet artifacts, and the existing Codex worker handoff.

**Spec:** [Targeted wave 1 requalification](../../completed/synthetic-naics-2022-wave-1-requalification.md). Read the [parent plan](4-synthetic-naics-2022-pairs.md) and [scale findings](../../synthetic-naics-2022-scale-findings.md) for unchanged rules and artifact pins.

## Global Constraints

- Run exactly one cohort. Request 25 slots for each of `312112` and `561520`, with 8 `short_phrase`, 9 `compact_description`, 5 `owner_style`, and 3 `close_code` per code. Record one response or explicit error per request. Preserve the existing 25,300-slot manifest and the two spent parent repair rounds.
- Use the audited 13 still and 12 naturally carbonated water assignments, and the cited tour-assembly scope exception. Bind an independent pre-generation audit to the exact canonical design and eligible Census projection. A water exception requires a separate user decision and a new independent audit before generation. Keep that fallback outside the automatic path.
- Reuse eligible 2022 definitions and index entries, the parent style guidance and normalization, the 0.90 near-copy threshold, and review seed `20221205`. Keep all protected Census text, benchmarks, firm text, and private labels out of worker packets that may not receive them.
- Require 20 of 25 mechanically eligible per code, 90% exact overall, and 80% exact in each format. All reconciled outcomes enter the label denominators. Missing required judgments and zero denominators fail. Require at least two selected, exact-reviewed and activity-confirmed rows for each water activity, affirmative tour-assembly evidence, and clearance of every recurring pair.
- Preserve the historical 2,499/2,500 mechanical result and 2,390/2,499 exact result. Re-screen global history, retain identical evidence for the other 98 codes, and admit only fresh rows for the two targets. A passing receipt may supersede the named stop only in this continuation.
- Use the pinned Census comparison method and incumbent with 4,042 validation and 3,013 test entries per arm and zero exact and near matches in both arms. Keep protected inputs in the isolated process and export counts and digests.
- Model fitting, embedding generation, ITA evaluation, dataset publication, and generation for waves 2–11 are out of scope. Report `fitting_status = "out_of_scope"`.

## Review Focus

1. A continuation built from inputs that agree with one another but differ from the frozen parent must fail before any request files appear. Task 1.
2. An inactive historical row can disqualify a fresh row or quarantine a current row under a different code. Reviewer packets and revised membership must reflect both effects. Task 2.
3. Passing label rates can conceal the loss of a required activity or conflict witness in the actual selection. Qualification must report the failed evidence gate. Task 3.
4. A new distinct mislabel after a pair was resolved cannot use a witness generated before that mislabel to clear the pair. Task 3.
5. A valid counts receipt for an earlier assembly, or a pass receipt copied from a sibling continuation, cannot authorize resume. Task 4.

## Decisions

- **D1** (owner, plan review, 2026-12-06). Execute the approved 50-request plan using `subagent-driven-development`. Obtain independent auditor sign-off before generation and keep model fitting and wave 2 out of scope. Applies to Global Constraints and Task 5.

---

## File Structure

| Path | Responsibility |
| --- | --- |
| `config/synthetic_naics_wave1_requalification.json` | Parent pins, new prompt revision, and the approved two-code activity and contrast plans |
| `src/labor_market_embeddings/synthetic_naics/scale_requalification.py` | Parent binding, fixed cohort, global reconciliation, and continuation qualification |
| `src/labor_market_embeddings/synthetic_naics/requalification_cli.py` | File-based operator commands with the cohort and resume gates |
| `src/labor_market_embeddings/synthetic_naics/scale_ledger.py` and `scale_cli.py` in the same package | Minimal seams for a scoped screen and for rejecting the continuation root through the ordinary scale CLI |
| `tests/synthetic_naics/test_scale_requalification.py` | Offline contract and end-to-end tests |
| `specs/synthetic-naics-2022-wave-1-requalification-findings.md` | Aggregate execution results and digest-bound handoff |

Use the existing scale execution worktree at the spec commit or a descendant, and the main checkout’s ignored artifact directory. The parent is `artifacts/synthetic-naics/scale-2022/`. Put the continuation at sibling `artifacts/synthetic-naics/scale-2022-wave1-requalification/`. Use a distinct run ID `synthetic-naics-scale-2022-wave1-requalification` and prompt revision `scale-w1-requal-v1`. Commands below use `uv run python -m labor_market_embeddings.synthetic_naics.requalification_cli` with `--parent-run-dir "$naics_parent"` and `--run-dir "$naics_continuation"` on every command. Resolve both as absolute paths from the main checkout. Keep absolute machine paths out of canonical receipts and tracked findings.

Plan 4 is retired in this execution worktree. The branch checker still lists its shared scale files because the retirement has yet to reach the default branch. Execute Plan 5 on top of that retirement in sequence.

## Task 1 — Verify the parent and freeze the audited cohort

**Files**

- Create: `config/synthetic_naics_wave1_requalification.json`
- Create: `src/labor_market_embeddings/synthetic_naics/scale_requalification.py`
- Create: `src/labor_market_embeddings/synthetic_naics/requalification_cli.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_cli.py:129`
- Test: `tests/synthetic_naics/test_scale_requalification.py`

**Interfaces**

- `prepare_continuation(parent_run: Path, run: Path, *, policy: dict) -> Path` publishes the verified prepare receipt and `audit-packet.json`. The CLI always loads the tracked policy. Small fictional tests may inject their own parent pins.
- `open_continuation(parent_run: Path, run: Path, *, policy: dict) -> ScaleLedger` revalidates the bound parent and child prepare inputs. The scoped ledger exposes only the two-code initial cohort to its scheduling path.
- `freeze_cohort(parent_run: Path, run: Path, audit_path: Path, *, policy: dict) -> dict` locks the audit and requests. Commands are `prepare` and `requests --audit PATH`.

- [x] Write failing tests `test_prepare_refuses_consistent_but_unpinned_parent`, `test_audit_is_required_and_bound_before_requests`, and `test_fixed_cohort_replays_without_extra_requests`. Assert a changed prepare, manifest, stop, or snapshot pin leaves no requests. Assert negative, incomplete, or stale reviews leave no requests, including when only a contrast locator changes. With a valid audit, assert the two 25-slot batches, exact per-format activity allocation, distinct run identity, and byte-identical request receipts on retry. Assert ordinary scale CLI dispatch from the child and extra cohort dispatch fail.

  ```python
  assert receipt["attempted"] == 50
  assert set(receipt["batches"].values()) == {"312112", "561520"}
  assert receipt["audit_sha256"] == sha256(audit_bytes).hexdigest()
  ```
- [x] Run `uv run pytest -q tests/synthetic_naics/test_scale_requalification.py -k 'prepare or audit or fixed_cohort'`. Expect failures because the continuation entry points do not exist.
- [x] Implement parent verification and preparation. Pin the prepare, manifest, partial release ID, corpus, report and snapshot receipt to the findings. Pin the final stop receipt to `5babc6691f1e9ce2eb98dd8620debb8b6152d214fa785b06f4326f4779731bfc` and require the verified final view to be a wave 1 stop for just the two target diversity failures. Use `load_prepared`, `read_review_history(..., require_latest=True)`, and verified request, screen and release lineage. Reject a missing parent, a child inside the parent, or a parent advanced beyond the pinned stop. Prepare the child with full eligible references and manifest, a continuation marker, the verified bindings and no carried pilot overrides. Teach ordinary `open_ledger` to refuse that marker. Stage writes atomically in the child.
- [x] Implement the audit packet and freeze. Normalize the two approved plans using `validate_design` on the two-code manifest slice and full references. The packet contains `design_sha256`, `references_sha256`, the canonical designs and their eligible source evidence. Accept JSON with both digests, `auditor_id`, `decisions` keyed by the two codes, and concise `rationale` for each decision. Require a positive decision covering activities, exceptions where applicable, and all contrast facts for each code. Separate the auditor from design and generation actors. Lock the audit before publishing requests and bind its digest to the request receipt. Use the scale request renderer with explicit slots and a fixed `w001-r1-initial` child batch name for each code. For non-close water rows assign the lower slots within each format to still water (4 short, 5 compact, 2 owner). Assign slots 23–25 to added carbonation, flavor, and purchased-water wholesaling respectively. Tours use the single activity and the spec’s listed contrast order. These are the only two batches. Continuation quota identity stays `(code, slot)` and the new run identity disambiguates attempts.
- [x] Rerun the focused test command and expect all selected tests to pass. Run `git diff --check`.
- [x] Commit the task files with `feat: bind audited NAICS requalification cohort`.

## Task 2 — Screen the full history and lock the fresh reviews

**Files**

- Modify: `src/labor_market_embeddings/synthetic_naics/scale_requalification.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/requalification_cli.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_ledger.py:204` and `scale_ledger.py:707`
- Test: `tests/synthetic_naics/test_scale_requalification.py`

**Interfaces**

- `screen_requalification(historical: pl.DataFrame, fresh: pl.DataFrame, references: pl.DataFrame, *, confirmed_ids: set[str]) -> pl.DataFrame` returns the full computed screen. The child screen receipt stores the fresh projection and binds the parent screen digest and the full screen’s canonical digest.
- The continuation CLI provides `ingest --batch-id ID --responses PATH --model-version VERSION --generation-config PATH`, `screen`, `review`, `lock-pass --pass primary|secondary --judgments PATH`, and `qualify` with the same sequential `--resolutions` and `--activities` imports as the scale CLI. These commands address the single fixed child tranche. The resulting child qualification locks evidence for Task 3.

- [x] Write failing tests `test_history_blocks_same_code_repeat_and_quarantines_cross_code`, `test_review_only_fresh_with_full_codebook`, and `test_incomplete_or_nonindependent_reviews_are_rejected`. Include an inactive historical duplicate and a late collision against the only usable current row for another code. Assert both collision contenders are ineligible globally, no historical row is reviewed, and the fresh same-code copy is absent from packets. Assert response omissions, extras and mismatched identities fail. Assert an explicit error remains in the 25-request denominator. Check private packet fields, seeded coverage, missing pass or adjudication, shared actor IDs, and changed description digests.

  ```python
  assert set(primary_ids) == eligible_fresh_review_ids
  assert set(secondary_ids) == close_review_ids | seeded_nonclose_review_ids
  assert all(set(row) == {"review_id", "description"} for row in primary_packet)
  ```
- [x] Run `uv run pytest -q tests/synthetic_naics/test_scale_requalification.py -k 'history_blocks or review_only or nonindependent'`. Expect failures for the missing screen and review wiring.
- [x] Implement the screen as a narrowly scoped strategy on the child ledger. Use `ScaleLedger.ingest` and the ordinary response schema. Re-screen all verified historical and fresh attempts with `screen_snapshot`, preserving exact-reviewed incumbent priority and global cross-code quarantine. Mark retired target rows ineligible for revised selection. Mark any fresh text that repeats historical text for its own code ineligible even if the old text was already retired. Keep those records visible to cross-code detection. Bind a deterministic full-screen digest and write only the fresh projection to the child screen used by the existing review pipeline. Recompute the full screen from the original parents during verification. Record a machine-readable collision and rejection ledger.
- [x] Wire the review stages to the frozen child screen, retaining the entire eligible six-digit codebook. Reuse the scale packet builder, independent pass locks, disagreement handoff, independent adjudication and post-label audit validation. At import and when restoring evidence, reject overlapping identities among the generation, primary, secondary, adjudication and activity audit roles. Also reject a generator who was the pre-generation auditor. Require positive or negative audit evidence for every exact candidate. A child-only decision is provisional and does not release any wave.
- [x] Rerun the focused test command and expect all selected tests to pass. Run `uv run pytest -q tests/synthetic_naics/test_scale_ledger.py tests/synthetic_naics/test_scale_review.py tests/synthetic_naics/test_scale_cli.py` and `git diff --check`.
- [x] Commit the task files with `feat: screen and blind-review the NAICS continuation`.

## Task 3 — Reconcile the opening-wave assembly and score qualification gates

**Files**

- Modify: `src/labor_market_embeddings/synthetic_naics/scale_requalification.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/requalification_cli.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/scale_review.py:186` if sharing the recurring-pair rule requires a named seam
- Test: `tests/synthetic_naics/test_scale_requalification.py`

**Interfaces**

- `assemble_requalification(parent_run: Path, run: Path, *, policy: dict) -> Path` verifies both histories and freezes `corpus.parquet`, `candidates.jsonl`, `comparison-template.json`, `summary.json` and their assembly receipt. `assemble` prints the content-addressed assembly directory.
- `score_cohort(fresh: pl.DataFrame, judged: pl.DataFrame) -> dict` returns per-code yield, per-code/format counts and combined rates with explicit gate outcomes.

- [x] Write failing tests `test_fresh_gates_use_fixed_and_reconciled_denominators`, `test_selected_evidence_can_fail_despite_passing_rates`, and `test_new_miss_or_lost_witness_reopens_pair`. Assert 20/25 passes and 19/25 fails even if the aggregate yield passes. Test exact boundaries with 45/50 and 44/50 overall, and 4/5 and 3/5 within a format while holding other gates clear. Assert ambiguous and different labels count, zero denominators fail, and missing evidence prevents assembly from qualifying. Assert one retained water witness fails despite two in the audit input. Include a compatible and incompatible activity/witness selection. Assert the intact historical `561510`–`561599` witness survives, a newly distinct miss or later quarantine can reopen its pair, and a witness generated before the relevant miss cannot resolve it.
- [x] Run `uv run pytest -q tests/synthetic_naics/test_scale_requalification.py -k 'gates or selected_evidence or lost_witness'`. Expect failures because revised scoring and selection do not exist.
- [x] Implement fixed-denominator scoring by exact integer comparisons. Require the eligible IDs to equal the reconciled review IDs, with no mismatched description digests. Report `mechanical_pass` and `exact_pass` with their numerators and denominators. Combine these results with selection and locked review metadata in the assembly summary. Report attempted, generated, screened, eligible, reviewed, exact, ambiguous/broader, different, and admitted counts with rejection reasons, secondary coverage, initial agreement, disagreement and adjudication totals. Preserve the parent first-round results as separate historical fields.

  ```python
  assert score_cohort(fresh_20_per_code, judged_20_per_code)["mechanical_pass"]
  assert not score_cohort(fresh_19_and_25, judged_19_and_25)["mechanical_pass"]
  assert score_cohort(fresh_all_eligible, judged_45_exact)["exact_pass"]
  assert not score_cohort(fresh_all_eligible, judged_44_exact)["exact_pass"]
  ```
- [x] Reconstitute the revised assembly from the verified full screen, parent review history and child judgments and audits. Reuse the scale join, row admission, selection and recurring-pair rules. Preserve the ordering of historical misses and review dispatch, then place the continuation after the last verified parent stage. Treat a close-code row from the continuation as fresh boundary evidence only when it meets the existing chronology, independent exact reviews and audit requirements. Rows retired from target admission still contribute historical mislabels. A new distinct miss inside this one cohort cannot be cleared by a parallel row requested in the same cohort. Evaluate coverage and pair witnesses against the same final slot selection, including all 98 carried codes. Drop invalidated incumbents, report reopened slots, and carry only quota deficits when every activity and confusion gate still clears. An earlier witness remains usable if it is admitted and its receipt chain remains valid. Keep the parent and child provenance attached to every selected row. Report per-code and format deficits and the unchanged full manifest.
- [x] Freeze the assembly under `assemblies/<assembly_sha256>/`, with the parent stop, audit, screen, locked review evidence and selection bound in its receipt. Form the comparison handoff with `candidate_bytes` and `comparison_template` from `scale_release.py`. Missing or malformed evidence must fail closed. A validly measured cohort that misses a threshold still yields a diagnostic assembly.
- [x] Rerun the focused test command and expect all selected tests to pass. Run `uv run pytest -q tests/synthetic_naics/test_scale_review.py tests/synthetic_naics/test_scale_release.py` and `git diff --check`.
- [x] Commit the task files with `feat: reconcile and score revised NAICS wave one`.

## Task 4 — Bind the Census comparison and verify eligibility to resume

**Files**

- Modify: `src/labor_market_embeddings/synthetic_naics/scale_requalification.py`
- Modify: `src/labor_market_embeddings/synthetic_naics/requalification_cli.py`
- Test: `tests/synthetic_naics/test_scale_requalification.py`

**Interfaces**

- `publish_qualification(parent_run: Path, run: Path, *, comparison_path: Path | None, policy: dict) -> Path` verifies the rebuilt assembly and publishes an immutable aggregate report and distinct qualification receipt. CLI `report [--comparison PATH]`.
- `verify_resume(parent_run: Path, run: Path, qualification: Path, *, expected_sha256: str, policy: dict) -> dict` is the read-only resume contract. CLI `verify-resume --qualification PATH --sha256 DIGEST`. On pass it returns the continuation and parent stop digests and `next_eligible_wave: 2`. On failure it exits nonzero with no eligible wave.

- [x] Write failing tests `test_resume_rejects_stale_comparison_and_sibling_receipt` and `test_complete_offline_replay_is_stable_and_parent_stays_stopped`. Exercise a passing offline flow with fixture comparison counts and verify byte-identical replay. Reject missing comparison, wrong candidate digest, wrong baseline or role counts, a nonzero match in either arm, altered child or parent evidence, a receipt under another child root, and a failed diversity or confusion gate with a clear comparison. Assert ordinary parent wave 2 still refuses dispatch. Assert a passing receipt with only quota gaps returns eligibility for wave 2 from the new verifier.

  ```python
  result = verify_resume(parent, run, passing_receipt, expected_sha256=digest, policy=policy)
  assert result["next_eligible_wave"] == 2
  assert result["parent_stop_sha256"] == pinned_parent_stop
  assert replayed_hashes == first_run_hashes
  ```
- [x] Run `uv run pytest -q tests/synthetic_naics/test_scale_requalification.py -k 'resume or replay'`. Expect failures for the missing report and verifier.
- [x] Implement reporting and resume verification. Reuse the scale comparison validator and pinned isolated runner at revision `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. Require incumbent digest `f49795ad5d1478be158d0c9f3061eff00a312e60e42e7282dbc022574efc41c6` and the expected role counts, method and per-arm candidate digests. Publish a hold with `pending` or `issue` for missing or nonzero comparison evidence and reject stale or tampered evidence. The qualification includes the report digest, exact parent stop superseded in this continuation, continuation identity, all upstream digests and the decision. Write the report and receipt atomically under a content-addressed qualification directory. Compute a pass only when every required gate clears. Keep the target inventory status partial because waves 2–11 are unopened.
- [x] Implement `verify_resume` to verify the receipt’s expected digest, directory ownership, parent pins, child graph, rebuilt assembly, counts-only comparison and passing decision. A receipt’s own fields alone cannot prove a pass. Replay performs no new operations on protected data. This is the prerequisite a later authorized wave dispatcher must use. The requalification CLI exposes no wave 2 generation command.
- [x] Rerun the focused tests, then `uv run pytest -q` and `git diff --check`. Expect all tests to pass. Resolve the whole implementation review before Task 5 exposes real requests.
- [x] Commit the task files with `feat: verify the NAICS continuation resume receipt`.

## Task 5 — Execute the authorized cohort and record the disposition

**Files**

- Create: `specs/synthetic-naics-2022-wave-1-requalification-findings.md`

**Interfaces**

- Consumes the reviewed CLI and the existing stopped-run artifacts. Produces the immutable continuation under the ignored artifact root and a tracked, aggregate findings document. A hold is a valid recorded result.

- [x] Run `prepare` against the pinned parent. Verify the frozen water split and tour exception with an independent auditor against the exact audit packet and its eligible locators. Obtain the digest-bound written decision for all six contrasts and both plans. A negative or inconclusive decision ends generation eligibility and is recorded in the findings.
- [ ] Run `requests --audit PATH` after the audit clears. Verify 25 slots per code and the locked format and activity counts before sending the two batches. Generate exactly one response per request using separate generation actors and record actual runner/model/settings. Run `ingest` for each printed batch ID and then `screen`. Capture generated, error and mechanically eligible totals against all 50 attempts.
  > The pre-generation audit hold closed this execution path. → item: 4-synthetic-naics-2022-pairs
- [ ] Run `review` and dispatch independent primary and secondary review. Run `lock-pass` once for each pass and then `qualify` to obtain disagreement packets. Independently adjudicate each disagreement. Run `qualify --resolutions PATH` to get post-label activity packets, followed by `qualify --resolutions PATH --activities PATH` with the independent evidence. Use an explicit empty JSONL for a completed stage with no entries. Keep private keys and protected data out of worker handoffs.
  > The pre-generation audit hold closed this execution path. → item: 4-synthetic-naics-2022-pairs
- [ ] Run `assemble`. In the existing isolated comparison environment run `python -m labor_market_embeddings.synthetic_naics.scale_release --candidates ASSEMBLY/candidates.jsonl --template ASSEMBLY/comparison-template.json --data-dir DATA --roles-csv ROLES --upstream-repo UPSTREAM --output COUNTS`. Resolve `DATA`, `ROLES` and `UPSTREAM` from the parent comparison inputs and verify the pinned digests and commit before invoking the comparison. Use its counts-only JSON with `report --comparison COUNTS`. If the comparison is unavailable, run `report` and record the hold. Keep matching text inside the isolated process.
  > The pre-generation audit hold closed this execution path. → item: 4-synthetic-naics-2022-pairs
- [ ] Replay `assemble` and `report` with identical inputs. Compare corpus, report and qualification hashes. Verify parent hashes and the original stop again. Exercise `verify-resume` using the recorded digest and confirm its exit status agrees with the gate outcomes. Stop after recording the disposition even if the continuation passes.
  > The pre-generation audit hold closed this execution path. → item: 4-synthetic-naics-2022-pairs
- [x] Record cohort and revised wave counts and distinct historical metrics, primary and secondary review and agreement totals, activity evidence counts, confusion disposition, collision effects, quota deficits, comparison counts, relevant receipt and artifact digests, and the exact eligibility outcome. Note model-assisted review and fitting out of scope. Update the deferred backlog at plan retirement only for work actually disposed of.
- [x] Run `uv run pytest -q` and `git diff --check`. Verify artifact lineage and review the aggregate document for protected text. Commit only the findings with `docs: record targeted NAICS wave one requalification`.
  > Deviation: The controller ran the same pytest suite through the worktree's Python 3.12 virtual environment because the default uv cache was write-restricted.
