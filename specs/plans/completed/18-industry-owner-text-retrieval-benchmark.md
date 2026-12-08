# Stage 4 Owner-Text Benchmark and Retrieval References Implementation Plan

**Status: COMPLETE (2026-12-08)** — executed via subagent-driven-development; deferred items in specs/deferred_items.md, or specs/completed/deferred_items.md once archived

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [x]`) syntax for tracking.
>
> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 4

**Goal:** Establish four exhaustive NAICS retrieval references and measure two distinct owner-text outcomes as their development evidence becomes eligible.

**Architecture:** Authenticate one field-level candidate manifest, build four rankings on its common leaf universe, and reuse a paired scorecard for independently admitted filed-code and adjudicated panels. Public preflight and both admission preparations can proceed in parallel. Protected work runs through a per-track gate and writes only to its authorized destinations.

**Tech Stack:** Python 3.12, uv, fastexcel, Polars, NumPy, SciPy, scikit-learn, optional pinned Hugging Face inference, pytest.

**Spec:** [Stage 4 owner-text benchmark and retrieval references](../../completed/industry-owner-text-retrieval-benchmark.md), approved by the owner on December 8, 2026, at `b6b0e2c`.

## Global Constraints

- Rank all 1,012 six-digit national NAICS 2022 leaves on the same fields for every scorable query. Use official hierarchy links and string keys. Keep reserved Census validation/test phrases and write-ins outside candidate fields and selection.
- Filed agreement and independently judged acceptable-code performance are different outcomes. Keep the development partitions, admissible fields, case universes, outputs and reliance on linkage explicit.
- Start public-input and fixture work immediately. The producer assigns the exact successor use, release, role, partition, projection and outputs. Authenticate and log each authorized read against the applicable study freeze. A historical pin supports documentary reconciliation.
- Use one establishment description as model input. Preserve uncodable text and missingness in coverage. Keep ancestor-only and insufficient outcomes distinct. Exclude protected evidence from fitting, generation seeds, curricula and hard-negative mining.
- Stage 4 covers development references and benchmark preparation. Adaptation, reranking, sealed openings, deployment and corpus release are outside scope. Restrict PyTorch to Hugging Face integration.
- Ask the study owner for the two depths, referral workload, minimum useful gain and accepted-case error limit before freezing an affected comparison. Obtain the workload and practical margin before designing or drawing a sample meant to resolve that margin. Fixture settings are test values.
- Current authority comes from the [Stage 3 dispositions](../../findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions). Keep raw text, identifiers, judgments, linkage and row-level predictions within the approved workspace. Publish only permitted aggregates.

## Review Focus

1. A leaf with no index entries remains in all rankings. Count the leaves separately from the index and test the public workbook invariant in Tasks 1–2.
2. A reserved entry or a mismatched role mapping never appears in scorer fields. Test the assembled output and the rejected load in Task 1.
3. Identical scores and empty descriptions produce replayable results and preserve eligibility and referral coverage. Test Tasks 2, 4 and 6.
4. Filed permission cannot open an adjudication panel. An unauthorized partition, incomplete freeze or altered member cannot be parsed or scored. Test Task 3.
5. Shared employers/templates, absent linkage, leaf misses, and accepted ancestor-only or insufficient cases cannot inflate the advancement estimate. Test Tasks 4–5.

## Decisions

- **D1 (owner, 2026-12-08).** Plan 18 is approved for subagent-driven development.
- **D2 (owner, 2026-12-08).** The design uses 20 candidates at reranker input and five at display. The target workload is 30 referrals per 100 eligible cases. The minimum useful gain is 3 percentage points and the maximum accepted-case error is 10%. The powered draw and comparison still require admitted evidence and a prospective paired precision check.
- **D3 (owner, 2026-12-08).** Keep the filed-code and adjudicated producer requests ready for private routing.

---

## File map and milestones

| Milestone | Production surface | Verification |
| --- | --- | --- |
| Public candidate manifest and reference ranking | `retrieval/candidates.py`, `retrieval/references.py`, `config/naics_retrieval_2022.json` | Tasks 1–2, public codebook and deterministic scorer fixtures |
| Independent authority and benchmark protocols | `retrieval/admission.py`, `specs/industry/stage-4-benchmark-protocol.md` | Task 3, admission rejection, documentary reconciliation and parallel producer requests |
| Shared development scorecard and decision rule | `retrieval/scorecard.py`, `retrieval/decision.py` | Tasks 4–5, fixture metrics, dependence and freeze checks |
| Usable workflow and Stage 5 handoff | `retrieval/run.py`, `retrieval/cli.py`, `README.md`, Stage 4 findings | Tasks 6–7, CLI replay and independently gated operational reads |

Python paths in the table are under `src/labor_market_embeddings/`. Use `using-git-worktrees` at execution entry to protect the existing edits on `main`. Tasks 1–2 and Task 3 have independent files and inputs. Start them in parallel if using delegated execution, with Tasks 4–7 following their declared dependencies.

### Task 1: Assemble and authenticate the candidate universe

**Files**

- Create: `src/labor_market_embeddings/retrieval/__init__.py`, `src/labor_market_embeddings/retrieval/candidates.py`, `config/naics_retrieval_2022.json`
- Test: `tests/retrieval/test_candidates.py`

**Interfaces**

- `load_candidates(structure: Path, descriptions: Path, index: Path, roles: Path, config: dict) -> CandidateManifest`.
- `CandidateManifest` contains `nodes: pl.DataFrame` (unique `code`, `parent_code`, `level`), `fields: pl.DataFrame` (`code`, `field`, `text`, `locator`, nullable `entry_id`, nullable `role`), `exclusions: pl.DataFrame` (`source_code`, nullable `destination_code`, `destination_literal`, `text`, `locator`), and `digest: str`. `leaf_codes: tuple[str, ...]` comes from level 6 nodes in ascending code order. `write_candidate_manifest(manifest: CandidateManifest, out: Path) -> Path` returns the public receipt path.

- [x] **Write failing fixture tests.** Use two fixture leaves, three index roles and a directional exclusion. Assert `manifest.leaf_codes == ("111110", "111120")` even when the second leaf has no eligible index entries. Assert the visible index rows contain only the authorized entry and locator. Assert the exclusion endpoints are `("111110", "111120")` and exclusion text is absent from scored fields. Test a mismatched role/code row and mismatched input digest raising `ValueError` before a receipt is written.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_candidates.py`. Expect import failure for the new module.
- [x] **Implement the manifest.** Use the 2022 structure reader and the authenticated index-role semantics in `synthetic_naics/inputs.py`. Reuse source verification, role checks and workbook parsing where they preserve lineage. Keep the growth and synthetic callers’ existing behavior. Verify the workbook before loading it and parse the same verified bytes. Parse examples as first-class fields and record named cross-references with official node endpoints where directly resolvable. Keep compound or unresolved destinations verbatim and report their counts. The four initial scorers use exclusions as audit metadata, with no exclusion-text boost or penalty. Strip inline index sections from the descriptions workbook and admit index phrases only by the pinned row ID, code and role.
  > Deviation: The pinned descriptions workbook had 932 cross-reference headings without destination clauses. The receipt records the coverage gap. Fixture clauses verified the directional parser.
- [x] **Pin the production sources.** Record the four digests and sheet/row conventions from the Stage 3 E-CODEBOOK and E-CENSUS-INDEX records and `config/synthetic_naics_pilot.json`. Copy the structure pin `217c9e0d4d74e7517bc288f5f308b73aa0de5ee787976a6dd222412be28ada22`. Record 1,012 leaves, 20,373 coding index rows across 1,010 leaves, 13,318 eligible index rows and 7,055 reserved rows. Load the role inventory from the pinned predecessor revision `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9:conf/data/index_roles.csv`. Keep source bytes in the run input area.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval/test_candidates.py tests/growth/test_naics.py tests/synthetic_naics`. Expect all tests to pass. Commit the manifest implementation, config and tests.

### Task 2: Rank every leaf with four matched references

**Files**

- Create: `src/labor_market_embeddings/retrieval/references.py`
- Modify: `config/naics_retrieval_2022.json`
- Test: `tests/retrieval/test_references.py`

**Interfaces**

- `fit_references(manifest: CandidateManifest, config: dict, *, device: str = "cpu", encoder: Encoder | None = None) -> ReferenceSet` prepares deterministic indices from candidate evidence only. The injected `Encoder` is a callable `(Sequence[str]) -> tuple[np.ndarray, int]` returning normalized vectors and truncation count.
- `ReferenceSet.rank(queries: pl.DataFrame) -> RankBatch` accepts unique `case_id: str` and nullable `description: str`. `RankBatch.rankings` contains `case_id`, `arm`, `code`, `rank` (one-based) and `score`. `RankBatch.query_status` contains every `case_id` with status `ranked` or `unscorable`. `RankBatch.telemetry` carries hardware, elapsed time, batch size, latency and truncation counts. Arm IDs are `bm25`, `char_trigram`, `frozen_dense`, `fusion`.

- [x] **Write failing fixture tests.** Give two eligible leaves distinct titles with one leaf lacking index entries. Assert exact ranking membership and contiguous ranks for every arm and scorable query. For all-score ties assert ascending code order and equal replay. For `None` and whitespace assert both IDs have status `unscorable` and no rank rows. Check a known exact lexical match ranks first, fusion arithmetic on known component ranks, and malformed dense vectors raising before output.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_references.py`. Expect import failure for the new module.
- [x] **Implement the frozen recipes.** Use title, definition, examples and eligible index fields in that order. Normalize Unicode with NFKC, collapse whitespace, casefold for lexical arms and preserve case for dense. Aggregate snippets inside each field, then score fields separately and average the four field scores with equal weight. Missing fields contribute zero. Word BM25 uses Unicode alphanumeric tokens, `k1=1.2`, `b=0.75` and `log1p((N-df+0.5)/(df+0.5))` with `N=1012` for production. Character trigram retrieval uses boundary-padded within-word character trigrams with L2-normalized TF–IDF cosine, smoothed IDF and float64 accumulation. Frozen dense cosine uses the existing `growth/hf_text.py` SentenceBackend, its pinned all-MiniLM-L6-v2 revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, 384 dimensions, 256 tokens, attention-mask mean pooling and normalized vectors. Encode each available field, use the original dimensionality, and count truncation by field and query. Fuse all three complete rankings with equally weighted reciprocal rank fusion `sum(1/(60+rank))`. For every arm, sort descending score then ascending code. Use batch size 64 on CPU by default, and record any deployment-run overrides before reading protected inputs. Save the recipe, library versions, device and candidate digest in a scorer receipt. Keep only aggregate timing and truncation outside the approved workspace.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval/test_candidates.py tests/retrieval/test_references.py`. Expect all tests to pass with an injected encoder and no model downloads in the fixture suite. Commit the scorer, config and tests.

### Task 3: Prepare and gate both development tracks

**Files**

- Create: `src/labor_market_embeddings/retrieval/admission.py`, `specs/industry/stage-4-benchmark-protocol.md`
- Test: `tests/retrieval/test_admission.py`

**Interfaces**

- `authorize_read(admission: dict, freeze: dict, *, track: Literal["filed", "adjudicated"], reference_digest: str) -> ReadPermit`. A permit binds the named consumer, admitting revision/receipt, development role and partition, release, manifest and member SHA-256 map, admitted fields, eligible key digest, approved source/audit/output roots, public output policy, and freeze digest.
- `run_admitted_read(permit: ReadPermit, *, source: Path, audit_dir: Path, run_id: str, operator: str, consume: Callable[[Mapping[str, BinaryIO]], tuple[Path, ...]]) -> tuple[Path, ...]`. `source` is the approved root. Call `consume` with authenticated handles positioned at byte zero. Log the opening and its result at the authorized audit path. Never return a parsed payload from a failed gate.

- [x] **Write failing authorization tests.** Parameterize missing authority, predecessor consumer, wrong track, sealed partition, missing projection or grouping disposition, missing/stale freeze, path escape and altered member. For a metadata denial assert no source paths were opened. For a byte failure assert `consume` was never called. Allow one qualified development fixture, assert the audit records keys by digest with the documented metadata, and verify a duplicate run ID fails before a second read. Test that failure after authorized opening records a failed run without publishing aggregates.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_admission.py`. Expect import failure for the new module.
- [x] **Implement the read boundary.** Validate the producer’s documented assignment against the named study, role and frozen comparison. Accept only the exact listed artifacts under the admitted path, authenticate the manifest then all required members, and parse from the same authenticated file handles within the authorized workspace. Freeze eligible keys or the sampling instruction as appropriate to the role. For linkage, publications and secondary contexts require the corresponding separate scope only when used. The runner must reject a broader or different projection before processing data and preserve the permitted output scope on failure and retry. Treat missing grouping as a documented limitation when the admitted use allows it. An admission remains a verified producer decision, with a local record of who verified it and when.
- [x] **Document the two admissions and historical reconciliation.** In the protocol record separate request checklists and prepare their text for the producer. For R-FILED-DEV request the manifest and both member pins, native headline labels and actual weights, eligibility and exact-copy flags, near-copy/employer/template/time dependence and allowed outputs. For adjudication request R-ADJ-SAMPLE and R-ADJ-JUDGMENTS for each authorized step, R-ADJ-LINK when linkage is used, R-ADJ-DEV for scoring and R-ADJ-PUBLISH for outputs. Specify the custodian frame and sample, recorded probabilities and unresolved linkage, the description-only packet and blinding, the two independent coders and reconciler, and the freeze of primary judgments before any context-assisted view. Condition the powered draw on owner inputs; label an independently cleared feasibility sample as descriptive. Keep the crosswalk and original judgments within the custodian’s authorized scope.
- [x] **Reconcile historical figures in the protocol.** Use the pinned predecessor finding at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9:specs/findings/text-to-code-gap.md`. Verify `117108 + 8508 == 125616`, 3,768 headline phrasings, both arm identities and pins, and all reported aggregate score table cells and cohort definitions. Average the five published per-seed MRR values for each report and confirm rounding to 0.4498, 0.7223 and 0.3862. Mark the remaining metrics as reported when aggregate inputs cannot reproduce them, and name the missing role and artifacts for a row-level repeat.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval/test_admission.py`. Expect all tests to pass. Verify the document names both track gates and reports any unsupported dependence and replication claim, then commit the boundary, tests and protocol.

### Task 4: Score paired outcomes, denominators and uncertainty

**Files**

- Create: `src/labor_market_embeddings/retrieval/scorecard.py`
- Test: `tests/retrieval/test_scorecard.py`

**Interfaces**

- `score_panel(ranked: RankBatch, cases: pl.DataFrame, manifest: CandidateManifest, *, track: Literal["filed", "adjudicated"], input_depth: int, display_depth: int, actions: pl.DataFrame) -> PanelScores`.
- `cases` has unique `case_id`, `judgment` (`filed`, `leaf`, `ancestor`, `insufficient`), `leaves: list[str]`, nullable `ancestor`, `phrase_id`, stratum fields, optional `record_weight` and `inclusion_probability`, and the admitted dependence information. `actions` has one `case_id, arm, action` row per eligible case, with `action` one of `display`, `broader`, `clarify`, `refer`, plus nullable `broader_code`. `PanelScores` exposes `case_metrics: pl.DataFrame` for restricted use and `aggregates: pl.DataFrame` for scope-checked reporting. Aggregate rows carry metric, track, arm, group, weighting, estimate, numerator, denominator and eligible count.
- `paired_intervals(scores: PanelScores, *, comparator: str, cluster_by_case: pl.DataFrame, replicates: int, seed: int) -> pl.DataFrame`. Use `case_id`, nullable `cluster_id` and optional `design_stratum` in the approved grouping receipt. Report independent group counts and effective cluster counts for the matching weights and contrasts.

- [x] **Write failing scorebook tests.** Use one leaf case with two acceptable leaves, best rank 2, input depth 3, display depth 1. Assert raw input coverage 1, raw display coverage 0 and reciprocal rank 0.5. With a displayed miss, displayed ancestor-only case and referred insufficient case, assert accepted error `(2, 2)` and referral count `(1, 3)`. Test broader agreement against the official path for an ancestor case. Assert a referred leaf case receives zero end-to-end credit even when an acceptable leaf was ranked; an all-referred cohort has undefined accepted-case error. Give two frequent phrases different record weights and assert pair-, phrase- and record-weighted results use different, hand-computed denominators. Reject missing arm keys, duplicate cases and unsupported candidate keys before comparing. Test two related observations resampling together and unavailable linkage yielding an explicit incomplete or unavailable interval, with no IID substitute.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_scorecard.py`. Expect import failure for the new module.
- [x] **Implement scores.** Use complete common-case rankings and labels. Report filed MRR/Hit@1/5/10 and both workload depths. On adjudicated leaves use best acceptable rank, raw input and display hits, all-case outcomes and an end-to-end display hit requiring action `display`. Include referred leaf cases in the leaf denominator. Reserve broader correctness for ancestor-coded cases, using an exact match to the most specific defensible ancestor. Report hierarchy error as deepest common ancestor level for the top-ranked leaf against the closest eligible label, with level zero when there is no common published node and a separate missing-rank count. Accepted-case error includes unsupported leaf displays on ancestor/insufficient cases. Count all non-display actions against referral workload and show separate action counts. Blank queries stay in known eligible denominators with no ranking credit. Keep undefined ratios null.
- [x] **Implement weights, strata and paired intervals.** Use unit pair weights, equal total weight per phrase, admitted record weights, and inverse inclusion probabilities for the sampled population where supported. Report effective clusters `(sum(cluster_weight)**2)/sum(cluster_weight**2)` and dependence coverage. Use connected dependence groups supplied or derived within the admitted scope from employer and near-duplicate/template edges and the time split. Resample paired groups within the preserved sampling design with 10,000 deterministic draws for the supported simple or stratified cluster design. Report percentile 95% intervals and the paired denominator, including defined subgroup and unlinked coverage. Use the producer’s approved replicate-weight design if one is supplied. Where neither a supported design nor sufficient grouping exists, report the point estimate and why a corresponding population or cluster interval remains unavailable. Include copy, rare-leaf, unseen-development-leaf and employer/template/time summaries only where supported.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval/test_scorecard.py`. Expect all tests to pass. Commit the scorecard and tests.

### Task 5: Freeze the workload and advancement rule

**Files**

- Create: `src/labor_market_embeddings/retrieval/decision.py`
- Test: `tests/retrieval/test_decision.py`

**Interfaces**

- `calibrate_actions(ranked: RankBatch, calibration: pl.DataFrame, target: OperatingPoint) -> Calibration`, then `apply_calibration(ranked: RankBatch, calibrated: Calibration) -> pl.DataFrame` with the Task 4 action schema. Calibration takes `case_id`, `cluster_id` and the frozen analysis `weight`. `OperatingPoint` records `input_depth: int`, `display_depth: int`, `referrals_per_100: float`, `minimum_gain_pp: float`, `max_accepted_error: float` (fraction), and a workload tolerance only if the owner approves one. `Calibration` retains the calibration group IDs privately for overlap checks and binds each arm’s threshold, weighting, calibration split digest and realized calibration workload.
- `freeze_comparison(scores: PanelScores, *, operating_point: OperatingPoint | None, supported_precision: bool, reference_digest: str, calibration: Calibration | None, estimate_groups: pl.DataFrame, primary_weighting: str) -> ComparisonRule` produces a frozen comparator/metric receipt or a pending record with exact unmet inputs. The estimation group table has `case_id` and `cluster_id`; require exact case coverage and check group disjointness before selecting from the prespecified weighting in the scorecard. Write only digests of the split keys in the rule receipt. `classify_comparison(rule: ComparisonRule, *, gain_interval_pp: tuple[float, float] | None, accepted_error: float | None, realized_referrals_per_100: float | None) -> str` is exercised on fixtures to pin the Stage 5 rule.

- [x] **Write failing rule tests.** Using fixture-only target gain 2 percentage points, assert interval `(2.1, 5.0)` with both guardrails met advances, `(1.0, 3.0)` is inconclusive and `(-1.0, 1.9)` retains the reference. Assert an unmet guardrail retains the reference. Assert a missing margin, unsupported precision, no eligible comparator or missing interval is pending. Test two arms that tie under the guardrails selecting by arm ID, tied calibration scores yielding the documented realized workload, and overlap between calibration and estimation groups holding reference selection.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_decision.py`. Expect import failure for the new module.
- [x] **Implement calibration and rule receipts.** Choose each arm’s top-score minus next-score confidence threshold on its authorized development calibration groups. Referrals from unscorable inputs count toward workload. Use a weighted empirical threshold at the nearest achievable target, keeping score ties together and choosing the higher referral rate on an exact calibration tie. The first reference route can emit a shortlist or refer. The scorecard also accepts a documented broader suggestion or clarification when provided, so the reference comparison can report their absence explicitly. Apply each fixed threshold to the disjoint estimation groups; report the achieved rates without choosing again. Use end-to-end acceptable-display coverage as the primary comparator measure at the owner’s workload, under the accepted-error guardrail. Bind the owner’s settings, sample precision basis, the design/weights, calibration and estimate keys, selected arm, scorer receipts, paired interval method and any candidate-selection rule in the frozen receipt. Document the calibration/estimation split at the dependence-group level. Select the best eligible Stage 4 arm by the primary metric, then ascending arm ID. Stage 5 advances only when the lower paired bound is strictly above the minimum gain and both guardrails hold; an interval containing the margin is inconclusive. Pending owner inputs, insufficient precision or unverifiable dependence leave advancement pending. Carry forward threshold deviation and its operational consequence.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval/test_decision.py tests/retrieval/test_scorecard.py`. Expect all tests to pass. Commit the rule and tests.

### Task 6: Connect public preflight and the two gated development runs

**Files**

- Create: `src/labor_market_embeddings/retrieval/run.py`, `src/labor_market_embeddings/retrieval/cli.py`
- Modify: `README.md`
- Test: `tests/retrieval/test_run.py`

**Interfaces**

- `run_preflight(manifest: CandidateManifest, references: ReferenceSet, *, out: Path) -> Path` writes a reproducible receipt for authored fixture queries and the official candidate universe.
- `run_development(references: ReferenceSet, *, track: Literal["filed", "adjudicated"], admission: dict, freeze: dict, source: Path, authorized_out: Path, run_id: str, operator: str) -> Path` runs one admitted track and returns a scope-checked receipt. Normalize only the permitted projections to the Task 4 schema. Keep any authorized cross-track view a separately named aggregate on its authorized linked case set.
- `python -m labor_market_embeddings.retrieval.cli preflight|develop`. Preflight requires `--config --structure --descriptions --index --roles --out` and accepts `--device`. Develop requires those reference inputs plus `--track --admission --freeze --source --run-id --operator`. For development, `--out` must match the permitted destination. `main(argv: list[str] | None = None) -> int`.

- [x] **Write failing integration tests.** Inject a deterministic encoder and tiny candidate universe. Assert public preflight receipts mark the results as fixtures and replay semantic digests and ranks across fresh directories. Assert each of the four arms appears. Route a filed fixture and an adjudicated fixture through separate permits. Assert outputs preserve both labels and denominators, and a missing permit for either track produces no score artifact. Assert public/aggregate receipts contain neither source wording nor protected case identifiers. Assert the authorized runner refuses an out-of-scope destination and a requested linked view without explicit linkage authorization.
- [x] **Verify red.** Run `uv run --locked pytest -q tests/retrieval/test_run.py`. Expect import failure for the new module.
- [x] **Implement the runner and document the exact commands.** Reuse Tasks 1–5. Bind source and scorer receipts in each run, normalize filed and adjudicated projections using their approved coding units and label scope, and keep protected working files separate from permissible aggregates. Derive filed labels only from eligible native headline rows and preserve conflicts and the producer’s exact-copy flag. For adjudication consume a pinned custodian projection with adjudicated sets, sampling weights and the relevant grouping disposition. Finish an authorized run with the emitted artifacts, timing, hardware, denominators, and source/run digests. Write durable receipts for success or refusal; publish results only after complete verification. Use fixed depth diagnostics on admitted data when authorized and tag absent operating-point results as pending.
- [x] **Run the public full-width preflight.** Obtain the three authenticated workbook files from the content-addressed growth input cache or the approved Census sources. Materialize the pinned role CSV using `git -C ../naics-embedder show 2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9:conf/data/index_roles.csv` in the preflight input directory. With environment variables `STAGE4_STRUCTURE`, `STAGE4_DESCRIPTIONS`, `STAGE4_INDEX`, `STAGE4_ROLES`, and `STAGE4_PREFLIGHT` pointing to these files and a fresh output directory, run:
  > Deviation: The attached worktree resolves the predecessor Git object through the original naics-embedder checkout. Two offline locked CPU replays used the cached pinned MiniLM and matched on semantic and ranking digests.

  ```sh
  uv run --locked --extra hf python -m labor_market_embeddings.retrieval.cli preflight \
    --config config/naics_retrieval_2022.json --structure "$STAGE4_STRUCTURE" \
    --descriptions "$STAGE4_DESCRIPTIONS" --index "$STAGE4_INDEX" \
    --roles "$STAGE4_ROLES" --out "$STAGE4_PREFLIGHT"
  ```

  Expect a public receipt with 1,012 unique ordered leaves per scorable query per arm, 13,318 eligible index entries, zero reserved entries used, and a 384-wide frozen dense reference. Rerun into a fresh directory and compare candidate digests and ranking outputs, with timing reported separately. Record any uncompleted public model or input qualification with the observed blocker and the exact acceptance check outstanding.
- [x] **Verify green and commit.** Run `uv run --locked pytest -q tests/retrieval` and `uv run --locked python -m labor_market_embeddings.retrieval.cli --help`. Expect all tests to pass and the CLI to list both subcommands. Commit the runner, tests and README.

### Task 7: Produce the Stage 4 findings and handoff

**Files**

- Create: `specs/findings/labor-market-embeddings-stage-4-findings.md`

**Interfaces**

- Consume the Stage 4 protocol and run receipts, and producer and owner decisions where available. Produce one finding with four reference identities, separate filed and adjudicated scorecards or pending-claim records, and a Stage 5 comparison receipt or its proposed rule and explicit missing inputs.

- [x] **Check each evidence track at the closeout checkpoint.** Route the two admission requests to the producer using an authorized channel. Verify responses and request owners remain traceable. Check the owner’s operating inputs and the paired precision basis before a powered draw or comparison. Where a track is cleared, do the permitted custodian work, run the affected development path, and verify its output against the freeze. A cleared filed track runs independently of adjudication. Likewise, an admitted adjudicated scorecard can run without any filed linkage; report a linked view only when authorized. Record observed coverage, realized strata, role, latency and limits for each run.
  > Deviation: The owner kept both completed drafts ready for private routing. Successor admissions, operational scores and the adjudication precision and comparator freeze remain open. → item: 18-industry-owner-text-retrieval-benchmark
- [x] **Write the finding.** Summarize the public codebook and historical reconciliation, public preflight, scope and status of each development track, the workload and precision decision, and which Stage 5 claim each missing item holds. For cleared tracks report paired scores at matching keys and workload with appropriate denominators and uncertainty. Where approvals or power are unavailable, record the missing decision or evidence, its owner and the precise result or claim pending. Include the ready artifacts and allowed next action for Stage 5.
- [x] **Verify the handoff.** Run `uv run --locked pytest -q` and `git diff --check`. Expect a passing suite and no whitespace errors. Compare each measured result against its recorded receipt and verify the findings expose only permitted aggregates. Walk Sections 2–3 and V1–V2 of the industry spec, each Stage 4 exit criterion, and the two independent dispositions. Commit the finding. Run writing-plans’ Plan Completion Protocol after execution review and resolution of leftovers, including the Stage 4 stamp and Stage 5 handoff. Resume routing through the roadmap then.

## Handoff to later stages

- **Stage 5.** Use the [Stage 4 findings and decision rule](../../findings/labor-market-embeddings-stage-4-findings.md#stage-5-handoff), [benchmark protocol](../../industry/stage-4-benchmark-protocol.md), and [pinned retrieval configuration](../../../config/naics_retrieval_2022.json). The two public runs replayed all 1,012 leaves on each of the four matched references. The pinned workbook supplied 932 headings without destination clauses. The separate development paths and scorecards passed fixture verification. The owner approved input depth 20, display depth five, 30 referrals per 100 eligible cases, a useful gain of 3 percentage points, and maximum accepted-case error of 10%. Both operational scorecards, prospective paired precision and eligible comparator freeze remain pending. The [deferred items](../../deferred_items.md#18-industry-owner-text-retrieval-benchmark--2026-12-08) name the evidence that would clear them. Apply the existing fitting and judging assignments independently. A sealed evaluation needs its own approval and opening record.
