# Labor market embeddings

This repository succeeds `naics-embedder` as the home for modeling U.S. industries, occupations
and places. Implementation starts from scratch here. PyTorch use is limited to Hugging Face
integration. The earlier NAICS project supplies historical results and design references and is
slated for archival. Each embedding space belongs to one domain.
[Project specification][spec] · [NAICS predecessor][predecessor]

## Scope

| Domain | Relatedness | Text-to-code retrieval | Economic features |
| --- | --- | --- | --- |
| Industry | Find industries related to a given industry in practice. | Rank six-digit NAICS codes for an establishment described in its owner's words. | Represent an industry with a compact vector in an economic model. |
| Occupation | Find occupations related to a given occupation in practice. | Rank detailed SOC codes from job text supplied as a description or a list of duties. | Represent an occupation with a compact vector in an economic model. |
| U.S. geography | Find places related to a given place in practice. | — | Represent a place with a compact vector in an economic model. |

A relatedness result is judged by the relationships it recovers. Retrieval is judged by the rank of
a reference code for a labeled description. Economic features are judged by how well a downstream
model predicts its outcome relative to a reference encoding. A model can serve more than one use
when it meets the evaluation for each.
[Decision on embedding spaces][domain-adr] · [NAICS artifact definitions][uses]

The first study tests NAICS embeddings for national employment-growth forecasts. A second study
asks whether one vector per industry–place pair improves local industry forecasts.
[Research roadmap][research-roadmap]

## Data for development and evaluation

- **Reference data.** The sibling project `embedding-data` supplies NAICS 2022 and SOC 2018 titles
  and hierarchies. Its geography graph records both a county's state and its metropolitan or
  micropolitan membership where applicable. The administrative frame is 2025 and the area
  delineations are from July 2023. [Classification build][codes] · [Geography build][geo]
- **Relatedness.** OSHA establishment co-ownership has an industry evaluation protocol. Built
  American Community Survey (ACS) products include industry–occupation staffing patterns, area
  mixes, commuting and migration. The Current Population Survey (CPS) supplies industry and
  occupation job-change flows at the survey category level. The ACS relationship products and
  CPS flows still need scoring protocols. [ACS build][acs] · [CPS build][cps] · [Evidence roles][roles]
- **Text retrieval.** The predecessor scored reference models on employer-written
  OSHA descriptions. SOC retrieval uses one ranking and evaluation protocol for job descriptions
  and duty lists. SeasonalJobs and O*NET Occupational Code Assignment cases are potential sources
  of labeled job text. [NAICS reference results][ita] · [Occupation retrieval review][soc-review]
- **Economic features.** The recorded NAICS employment-growth comparison retained covariates and
  ancestor indicators after evaluating 18 candidates. That finding is specific to its outcome.
  The downstream outcomes and reference encodings for occupation and place features remain open.
  [NAICS economic decision][growth]

The upstream evaluation protocol names the consumer and permitted role for each assigned family.
For example, the OSHA text retrieval and co-ownership assignments name `naics-embedder`.
Obtain an assignment to this repository before using either panel for a new comparison.
Training on the 2023 OSHA area mix requires a separate upstream amendment.
[Evaluation protocol][roles]

[spec]: specs/labor-market-embeddings.md
[research-roadmap]: specs/labor-market-embeddings-roadmap.md
[predecessor]: https://github.com/lowmason/naics-embedder
[domain-adr]: specs/adr/0001-keep-embedding-spaces-separate-by-domain.md
[uses]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/naics-artifact-redesign.md
[codes]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/v11-ita-naics-mapping.md
[geo]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/stage-5-geography-reference-build.md
[acs]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-9-findings.md
[cps]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-11-findings.md
[roles]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/evaluation-protocol.md
[ita]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
[soc-review]: specs/occupation/occupation-retrieval-review-chatgpt.md
[growth]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md

## National NAICS employment growth study

Run the four stages from the repository root with Python 3.12 and uv. Qualification
records the retrospective common NAICS 2022 panel, release dates, coverage,
reconciliation and pre-fit resolution. Review `qualification.json` before forecasting.

```sh
base=artifacts/naics-growth
uv run --locked naics-growth fetch --catalog config/naics_growth_sources.toml --out "$base/inputs"
uv run --locked naics-growth qualify --inputs "$base/inputs/inputs.json" --out "$base/qualified"
uv run --locked --extra hf naics-growth forecast --qualification "$base/qualified/qualification.json" --out "$base/forecast" --device cpu
uv run --locked naics-growth score --qualification "$base/qualified/qualification.json" --forecasts "$base/forecast/forecasts.json" --out "$base/scored"
```

Each command prints its artifact paths and finishes with its receipt path. Forecasting uses CPU by default and keeps
checkpoints beside the forecast directory. Scoring checks the qualification and
forecast identities before joining outcomes. The results receipt indexes paired
contrasts, standalone coverage, origin losses, strata and sensitivity tables.
Choose a fresh qualification, forecast or score directory for each new run.

## Statewide NAICS employment growth

The statewide pilot backtests annual state–industry employment growth on the common 2022 NAICS classification. It uses archived 2012–2025 QCEW files, the Stage 1 qualification receipt and its adjacent bridge and codebook tables, the pinned state reference CSV, and the frozen Stage 1 industry vectors. Historical archive bytes and codebook availability at every origin would be needed to establish real-time performance.

Set `archive_dir` to the directory containing `2012.zip` through `2025.zip` from the pinned catalog, `state_ref` to the qualified `states.csv`, and `frozen` to the qualified Stage 1 checkpoint's `frozen.parquet`. Use a fresh directory for each output. Keep thread settings fixed for both fit stages.

```sh
base=artifacts/state-naics-growth
export POLARS_MAX_THREADS=4 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
uv run --locked state-naics-growth qualify \
  --catalog config/state_naics_sources.json --archives "$archive_dir" \
  --stage1 artifacts/naics-growth/qualified/qualification.json \
  --state-reference "$state_ref" --out "$base/qualified"
uv run --locked state-naics-growth references \
  --qualification "$base/qualified/qualification.json" --frozen "$frozen" --out "$base/references"
uv run --locked state-naics-growth forecast \
  --qualification "$base/qualified/qualification.json" --frozen "$frozen" \
  --references "$base/references/references.json" --out "$base/forecast"
uv run --locked state-naics-growth score \
  --qualification "$base/qualified/qualification.json" \
  --forecasts "$base/forecast/forecasts.json" --out "$base/scored"
```

Fitting runs one partition at a time by default. Set `STATE_NAICS_GROWTH_WORKERS` to 2–6 to use isolated worker processes when memory permits. Each stage publishes a JSON receipt with relative paths and SHA-256 digests. Qualification saves coverage by scope and separate dated keys and labels by split. Forecast partitions contain predictions, selected families, trials, support, failures, pair vectors and portable model arrays. The scored directory contains `coverage.parquet`, `failures.parquet` and `decisions.parquet`, with the remaining paired errors and sensitivity tables indexed by `results.json`. The recent full-codebook window reports descriptive simple forecasts.

## NAICS 2022 owner-text retrieval benchmark

The public preflight ranks authored queries with BM25, character trigrams, a frozen 384-dimensional encoder and rank fusion. Supply the pinned public workbooks and the role CSV named in `config/naics_retrieval_2022.json`. The optional `hf` group supplies the encoder. For an already-qualified offline cache, set `HF_HOME` to that cache and `HF_HUB_OFFLINE=1`.

```sh
git -C ../naics-embedder show 2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9:conf/data/index_roles.csv > "$STAGE4_ROLES"
uv run --locked --extra hf python -m labor_market_embeddings.retrieval.cli preflight \
  --config config/naics_retrieval_2022.json --structure "$STAGE4_STRUCTURE" \
  --descriptions "$STAGE4_DESCRIPTIONS" --index "$STAGE4_INDEX" \
  --roles "$STAGE4_ROLES" --device cpu --out "$STAGE4_PREFLIGHT"
```

Use a fresh output directory for replay. `preflight.json` records the candidate and scorer identities, field counts, authored-case status, ordered leaf codes by arm and aggregate truncation and timing. Compare `semantic_digest` between runs. The public benchmark expects 1,012 leaves per scorable query and arm, 13,318 eligible index entries and zero reserved entries used. These are fixture results.

### Producer-assigned development scoring

Use each producer's verified assignment and the corresponding study freeze from the [operator protocol](specs/industry/stage-4-benchmark-protocol.md#operator-and-runner-contract). Run the following command separately for the filed and adjudicated tracks. Set `TRACK` to `filed` for R-FILED-DEV or `adjudicated` for R-ADJ-DEV. `SOURCE` and `OUT` must be the exact roots in that track's assignment. The source argument names a directory. The runner obtains the audit path from the verified assignment. Provision a private audit root on the same filesystem as the access-controlled output root.

```sh
uv run --locked --extra hf python -m labor_market_embeddings.retrieval.cli develop \
  --config config/naics_retrieval_2022.json --structure "$STAGE4_STRUCTURE" \
  --descriptions "$STAGE4_DESCRIPTIONS" --index "$STAGE4_INDEX" --roles "$STAGE4_ROLES" \
  --device cpu --track "$TRACK" --admission "$ADMISSION" --freeze "$FREEZE" \
  --source "$SOURCE" --out "$OUT" --run-id "$RUN_ID" --operator "$OPERATOR"
```

The following metadata completes the operator protocol for this runner.

- The admission selects the `owner-text-v1` value for `schema_version`. Its per-member `projection` lists physical columns in frozen order. Supply `column_map[filename]` as a physical-to-canonical name object when columns require renaming. Every mapping covers the entire projected member. All key, partition, description, phrase and code fields are strings. Source year and edition are integers. Use nullable text for missing descriptions.
- Every projection includes `partition` and `case_id`. The private freeze holds the producer-assigned string list `eligible_keys`. Pin `metadata_digest({"case_ids": sorted(eligible_keys)})` in both records. The runner restricts each authenticated Parquet scan to the partition, keys and projected columns, then reconciles the normalized case set before ranking.
- For filed agreement, `ita_text_pairs.parquet` supplies one row per pair with `description` (producer representative text), `phrase_id`, `record_weight`, `exact_copy` and `conflict`. In `ita_text_pair_codes.parquet`, use `code`, `source_year`, `edition`, `headline_eligible` and `company_fallback`. The v1 native headline collects every distinct producer-eligible 2022-edition code observed in 2023–2025, including conflicting eligible codes. Earlier representative descriptions remain eligible. Copy, conflict and fallback are descriptive boolean flags. The producer controls the admitted copy/noncopy population through its case selection.
- The primary adjudicated member supplies one row per establishment description with `description`, `phrase_id`, `judgment`, `leaves`, `ancestor` and `inclusion_probability`. List all acceptable leaves for a leaf judgment. Use an empty string list for ancestor-only and insufficient cases, with the official ancestor code for the former. Pin the primary reconciled labels in `freeze.judgments_digest` as `metadata_digest({"judgments": rows})`, where rows contain only `case_id, judgment, leaves, ancestor`, sorted by case ID, with each leaf list sorted. Optional projected strata use the scorecard's controlled values. Preserve nulls for unavailable evidence.
- A linked filed view additionally requires the verified R-ADJ-LINK and R-FILED-DEV scopes, the `linked_filed` use, an authoritative `admission.linked_filed_assignment` object (receipt, release, role, filed validation partition, member name/digest, common eligible-key digest, coding unit and link quality), and a separately pinned custodian member `linked-filed.parquet` with the filed code projection mapped to approved common case keys. Supply `freeze.linked_keys` and the matching `linked_keys_digest` in admission and freeze. Authorize the separate `linked-filed.json` output. Its aggregate reports both sets of scores on the common cases, together with its common-case and full adjudicated denominators. The custodian retains the underlying crosswalk.
- Version 1 binds executable procedures through exact freeze values. Set `tie_rule` to `ascending code` (descending scores, ascending code on ties), and both `strata` and `output_terms` to `output_policy`. Use `scoring=fixed-depth`, `thresholds=diagnostic`, `decision=pending` for the diagnostic, or `scoring=calibrated-development`, `thresholds=calibration`, `decision=freeze_comparison` with an assigned comparison. Set `uncertainty=descriptive` or, with an assigned interval file, `uncertainty=paired_intervals`. The operator records the corresponding producer-approved meanings with the assignment.
- The freeze specifies integer `input_depth` and `display_depth`. An optional identically assigned `comparison` object binds the Task 5 `operating_point`, `primary_weighting`, `supported_precision`, `precision_basis_digest`, `calibration_groups_digest` and `estimation_groups_digest`. Each group digest hashes `{"groups": sorted((case_id, cluster_id) pairs)}` using `metadata_digest`. Add `candidate_selection_digest` when one applies. Authorize linkage and supply the custodian's disjoint `cluster_id` and `split` columns (`calibration` or `estimation`) and applicable `design_method`, `design_stratum` or `replicate_weights`. The runner derives the calibration weights from the named scheme. When an owner setting is incomplete, the private audit names the missing setting and the authorized fixed-depth diagnostics can proceed. A frozen operating-point scorecard uses the estimation subset. An unsupported comparison remains pending and only authorized depth diagnostics can be emitted. The owner's 20/5 depths, 30 referrals per 100 cases, 3 percentage-point margin and 0.10 accepted-error limit are design settings. Calibration, dependence and prospective precision require their own evidence.
- Authorize and freeze `output_policy` by exact filename. Supported names are `scorecard.json`, `coverage.json`, `intervals.json` and the separately authorized `linked-filed.json`. For each file specify arrays `metrics`, `groups`, `weightings`, an integer `minimum_cell_size` and `"suppression": "withhold_entire_artifact"`. For example, `{"metrics":["mrr","input_hit"],"groups":["all"],"weightings":["pair"],"minimum_cell_size":10,"suppression":"withhold_entire_artifact"}` emits the named cells when their eligible case counts clear the threshold. This example does not supply a producer policy. Mark a filename publicly releasable only under the protocol's publication scopes and explicit disclosure approval. The run's frozen public subset defaults to private only when it is explicitly empty. All outputs remain in the approved destination. An unavailable authorized weighting or metric produces a partial report when other cells can be released. Dispensing with every requested cell suppresses the report. The minimum applies to each metric’s unweighted contributing cases, its within-group complement and the excluded group complement. The runner omits weight-coverage counts from released files. Calibrated adjudicated reports can request action_display, action_refer, action_broader, action_clarify and broader_agreement by judgment. A pending operating point withholds these action-dependent cells.
- An interval file additionally requires matching `interval_plan` objects specifying `comparator` (arm ID), integer `seed` and `replicates`. Cluster and stratified cluster intervals use 10,000 draws. The rule checks every primary denominator using the same resampling seed and design as the interval. When no interval file is requested, this check uses seed 0. Undefined draws or guardrail failure can hold comparator selection while leaving validated, authorized estimation-set point scores available. An approved producer bootstrap replicate design supplies its draw count. Missing dependence or sampling support carries an explicit unavailable reason. A frozen operating-point interval uses its estimation cases, fixed thresholds and selected comparator. A different prespecified interval comparator yields a withheld interval file. Interval suppression checks raw contributing case counts and both sides of a contrast independently. Public intervals also require verified independent group support on each side.
- The private audit records source authentication, run and scorer identities, measured denominators, grouping disposition, runtime, hardware, output hashes and publication status. Aggregates contain only the authorized score cells and controlled labels. A failed metadata authorization supplies no trusted destination for an audit write. In that case the CLI returns failure and emits the exception type. Failures after a trusted permit is established are logged in the approved workspace.

Use a new run ID for each authorized opening. The runner verifies the full staged inventory, then atomically promotes the directory to `OUT/RUN_ID`. Before rename, the runner syncs a private `promotion_intent` record containing the verified artifact hashes. If syncing the destination directory fails, it attempts to move the entire directory back and sync both parents before recording nonpublication. A failed rollback or final audit append leaves the verified journal available for recovery. For an interrupted promotion, retain the private audit log with its last complete event, scratch directory and its `recovery.json`. An authorized custodian may reconcile the durable successful read and intended destinations with that journal's freeze, run digest, artifact names and actual SHA-256 values, then finish the single directory promotion or verify an already promoted directory and record the outcome. A missing or mismatched record holds recovery. Keep the original run ID spent.
