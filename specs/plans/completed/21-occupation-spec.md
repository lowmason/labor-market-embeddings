# Stage 9 — Fix SOC Identity and Evidence Roles Implementation Plan

**Status: COMPLETE (2026-12-08)** — executed via subagent-driven-development. Evidence items are recorded in [the deferred backlog](../../deferred_items.md#21-occupation-spec--2026-12-08).

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [ ]`) syntax for tracking.
> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 9

**Goal:** Give each occupation study an immutable SOC 2018 catalog, versioned mapping records and an inventory of its verified and unresolved evidence assignments.

**Architecture:** Build reference tables from pinned public inputs and the producer's Stage 4 hierarchy. Keep the evidence-role inventory separate from the reference tables and compute readiness from producer decisions and transitive lineage. One offline command writes a versioned, verifiable bundle for Stages 10–12.

**Tech Stack:** Python 3.12, Polars, fastexcel, pytest, JSON and Parquet.

**Spec:** [Occupation specification §1](../../occupation/occupation-spec.md#1-freeze-the-occupation-universe-and-the-role-of-each-source) and [V1](../../occupation/occupation-spec.md#verification). [Roadmap Stage 9](../../labor-market-embeddings-roadmap.md#occupation-stages).

## Global Constraints

- Keep all native and target codes as strings. Use the complete **867** detailed SOC 2018 codes for shared identity and the published hierarchy for ancestry. Preserve the taxonomy, content release, effective dates, native codes, mapping path and eligible population separately.
- Pin each input by release and SHA-256. For each artifact record source ID, release, taxonomy edition where applicable, locator, eligible population, release date, effective start and end when documented, date precision, source authority and lineage IDs. Use null with a reason when dates are unavailable. Unknown dates or editions leave any use that depends on them unresolved.
- Keep ambiguity and missingness visible at the observed survey grain. Keep O*NET field, element and scale identities separate. Carry source and reliability metadata and record coverage and weight.
- Apply V1 by consumer, source, release and partition. Record training, development, calibration and sealed judging separately. Stage 9 records metadata and verifies public reference inputs. Sealed judging requires a later consumer-specific assignment and freeze.
- Use `src/labor_market_embeddings/occupation/` with matching `tests/occupation/`; keep external data and generated runs under ignored `artifacts/` or explicit input roots. Preserve dependency bounds in `pyproject.toml`.

## Review Focus

- Physician overflow codes must retain the published parent even when a digit-derived parent would be absent (Task 1).
- A missing child profile or entirely uncovered SOC must show reduced or zero coverage without creating a zero-valued profile (Task 2).
- Census special and unknown values must survive reporting with their weight counted once, and coarser categories must receive aggregate predictions (Task 3).
- Renaming a derivative of the adopted OEWS panel must leave it ineligible for development or calibration (Task 4).
- A matching manifest and an unfinished freeze must leave judging unavailable without touching protected data (Tasks 4–5).

## Decisions

- The owner selected subagent-driven-development to execute Plan 21.
- The catalog pins the available workbook releases and the published BLS corrections. The acquisition receipts identify which data the run used.

---

## Input pins and file boundaries

- `catalog.py` builds SOC nodes and typed content records. `onet.py` and `census.py` map native taxonomies using the detailed SOC universe. `evidence.py` resolves roles over release and partition metadata. `run.py` is the sole command and bundle writer.
- `config/occupation_stage9.json` is the run input lock. Tasks add distinct sections in order: `catalog`, `onet`, `census`, `evidence`. Each file record is keyed by source ID and names the caller-supplied root and relative file, SHA-256 and provenance. Add public input pins after verifying the cited authority and exact bytes. A configured reference file with missing or mismatched bytes fails the run. An unassigned future study source remains an inventory row with an explicit reason.
- Producer paths below are relative to `--producer-root`. Verify each detached `outputs.json` pin before reading its member inventory. Verify both size and digest of the Stage 4 members before parsing. For Stages 11 and 38 inspect producer inventory and decision metadata only.

| Producer directory under `data/derived/` | `outputs.json` SHA-256 | Scope |
| --- | --- | --- |
| `codes/stage4_v11_20261013_r2` | `15b958467f22a06efcfa4fbd968e1e4c9a37ab490a3ec1d670709ca6fcfe9c3a` | `soc_nodes.parquet`, `soc_edges.parquet` |
| `oews/soc-staffing/stage38_may2025_20261207_r1` | `4bf4195c9cfcd63fde25d382e06ef19c586b6ba320f3680cc1a2820adc176b9a` | Membership of `staffing_targets_naics3.parquet` and `staffing_targets_naics4.parquet` |
| `cps/job-flows/stage11_cps_job_flows_20261124_r1` | `0c815cbeb701bceeb3e1b13dac3678c8142e89bda4c48aa26d4524e79b77e69e` | Membership of `cps_linked_pairs.parquet` and released aggregate flow tables |

### Task 1 — Pin SOC identity and content

- Create: `src/labor_market_embeddings/occupation/catalog.py`, `config/occupation_stage9.json`
- Test: `tests/occupation/test_catalog.py`

**Interfaces**

- Produces `load_catalog(producer_root: Path, reference_root: Path, config: dict) -> tuple[pl.DataFrame, pl.DataFrame]`, taking the `catalog` section and returning nodes and content. Nodes have `soc_code`, `title`, `level`, `parent_code` and `soc_vintage`. Content rows have `soc_code`, `field`, `text`, `source_id`, `release`, `native_code` and `source_row`.

- [x] **Write the failing tests.** Use fixture tables in the producer's schema with the full published hierarchy and synthetic content rows. Mutate member bytes and the detached manifest independently. Pin these assertions in `test_catalog_preserves_ancestry_and_content_fields` and `test_catalog_rejects_mismatched_member`.

  ```python
  assert parent_by_code["29-1221"] == "29-1210"
  assert {"definition", "direct_match_title", "example", "exclusion"} <= set(content["field"])
  assert content.filter(pl.col("field") == "exclusion")["text"].to_list() == [exclusion_text]
  with pytest.raises(ValueError, match="soc_nodes.parquet"):
      load_catalog(producer_root, reference_root, config)
  ```

- [x] **Run red.** `.venv/bin/python -m pytest -q tests/occupation/test_catalog.py` fails until the catalog interface exists.
- [x] **Implement `load_catalog`.** In Stage 4, join `code` via `node_id` and hierarchy edges via `child_id` and `parent_id`. Validate one node per code, level counts 23/98/459/867 and exactly one one-level-up parent for each nonmajor node. Reconcile the detailed set against the official structure snapshot, using `soc_2018.csv` from the classification-codes reference as the normalized input (SHA-256 `61b156bef08783f1bae6d9adaa3f2ad0fa7a3742c6685262ff34c5b2c85a9b39`). Pin the official BLS definitions and Direct Match Title workbooks linked by the [2018 SOC reference](https://www.bls.gov/soc/2018/home.htm). Preserve separately identified examples and exclusions from the definitions, with the original definition retained and exclusion text never emitted as a positive title. Validate content joins by code, record unmatched source rows in provenance and have Task 5 report missing content by field across the catalog.
- [x] **Run green.** Repeat the red command. All catalog tests pass.
- [x] **Commit** the three listed paths as `Add pinned SOC 2018 catalog`.

> Deviation: Direct BLS workbook downloads returned HTTP 403. The catalog pins the Census-hosted definitions with the April 2020 BLS corrections and the April 15, 2020 archived Direct Match Title workbook. Current canonical workbook equivalence remains unresolved. → item: 21-occupation-spec.

### Task 2 — Map and aggregate O*NET child profiles

- Create: `src/labor_market_embeddings/occupation/onet.py`
- Modify: `config/occupation_stage9.json`
- Test: `tests/occupation/test_onet.py`

**Interfaces**

- Consumes Task 1 nodes.
- Produces `load_onet(reference_root: Path, config: dict, nodes: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]`, taking the `onet` section and returning native-to-SOC edges, native content and numeric child profiles. Edges carry full native code, target code (nullable), taxonomy edition, archive and crosswalk source IDs and releases, mapping path and status.
- Produces `aggregate_profiles(edges: pl.DataFrame, profiles: pl.DataFrame, detailed_codes: tuple[str, ...]) -> pl.DataFrame`. Summaries carry `soc_code`, `field`, `element_id`, `scale_id`, `weight_scheme`, `excluded_child`, `n_mapped`, `n_observed`, `observed_weight` and `value`. Coverage counts use the complete mapped-child set.

- [x] **Write the failing tests.** In `test_official_mapping_preserves_native_code` use a synthetic non-prefix edge, plus an unmapped child, to pin the publisher route. In `test_profile_weights_and_uncovered_codes` use three mapped children with values 2.0, 6.0 and null and a catalog code with zero children. Include a second scale with different scores and retain the native reliability and suppression fields.

  ```python
  assert edge["soc_code"] == published_target
  assert unresolved_edge["soc_code"] is None
  assert (primary["value"], primary["n_observed"], primary["n_mapped"]) == (4.0, 2, 3)
  assert primary["observed_weight"] == pytest.approx(2 / 3)
  assert sorted(leave_one_out.drop_nulls("value")["value"].unique()) == [2.0, 6.0]
  assert uncovered["value"] is None and uncovered["n_mapped"] == 0
  ```

- [x] **Run red.** `.venv/bin/python -m pytest -q tests/occupation/test_onet.py` fails until the O*NET interfaces exist.
- [x] **Implement both interfaces.** Use O*NET database **25.1** as the initial reproducible snapshot and pin its archive and [O*NET-SOC 2019 → SOC 2018 publisher crosswalk](https://www.onetcenter.org/taxonomy/2019/soc.html) separately. Check archive notices and use the [25.1 dictionary](https://www.onetcenter.org/dictionary/25.1/text/) for Occupation Data, Alternate Titles, Task Statements, Tasks to DWAs, DWA Reference, Work Activities, Skills, Knowledge and Abilities. Preserve source-row IDs and native profile precision, scale, date and suppression flags. Join the full native code via the publisher's crosswalk. Retain unmatched native codes and reject conflicting mappings in this release. For numeric profiles give each mapped child equal base weight and renormalize over observed, eligible values for each element and scale. Emit the equal-weight result and repeat with each observed child omitted where two or more are observed. Label these as sensitivity weights. Keep text and task/activity relationships as native records with source lineage. Keep the catalog denominator even where no profile exists.
- [x] **Run green.** Repeat the red command. All O*NET tests pass.
- [x] **Commit** the three listed paths as `Map O*NET releases to SOC and report profile coverage`.

### Task 3 — Preserve Census candidate sets and observed grain

- Create: `src/labor_market_embeddings/occupation/census.py`
- Modify: `config/occupation_stage9.json`
- Test: `tests/occupation/test_census.py`

**Interfaces**

- Consumes Task 1 nodes.
- Produces `load_census(reference_root: Path, config: dict, nodes: pl.DataFrame) -> pl.DataFrame`, taking the `census` section. One row per `native_edition, native_code` carries `candidate_soc_codes: list[str]`, `status` (`exact`, `ambiguous` or `special`), `mapping_path`, published SOC reference, source release and IDs.
- Produces `summarize_mapping_weight(observations: pl.DataFrame, mappings: pl.DataFrame) -> pl.DataFrame`. Inputs have unique `observation_id`, `native_edition`, `native_code` and `weight`. Output gives counts and weights by edition, code and status, with unmatched rows marked `unresolved`.
- Produces `aggregate_predictions(predictions: pl.DataFrame, mappings: pl.DataFrame, *, native_edition: str) -> pl.DataFrame`. Inputs have `observation_id`, `soc_code`, `probability`. Outputs have `observation_id`, `native_edition`, `native_code`, `probability`. This interface is for a verified partition of SOC with disjoint survey categories.

- [x] **Write the failing tests.** In `test_census_mapping_and_weight_at_observed_grain`, use a 7.0-weight observation for `0060`, a 2.0-weight special case and a 3.0-weight unknown code. Use distinct probabilities 0.1 and 0.2 for the two SOC children and allocate 0.7 elsewhere. Test same code under a different undocumented edition as unresolved. In `test_nonpartition_cannot_collapse_predictions`, give one detailed code two Census owners and assert `ValueError` naming the overlap.

  ```python
  assert by_code["0010"]["candidate_soc_codes"] == ["11-1011"]
  assert by_code["0060"]["candidate_soc_codes"] == ["11-2032", "11-2033"]
  assert by_code["9830"]["candidate_soc_codes"] == by_code["9920"]["candidate_soc_codes"] == []
  assert weight_by_status == {"ambiguous": 7.0, "special": 2.0, "unresolved": 3.0}
  assert probability_by_census["0060"] == pytest.approx(0.3)
  assert sum(probability_by_census.values()) == pytest.approx(1.0)
  ```

- [x] **Run red.** `.venv/bin/python -m pytest -q tests/occupation/test_census.py` fails until the Census interfaces exist.
- [x] **Implement the three interfaces.** Pin the official [2018 Census occupation workbook](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx) and use the classification-codes normalized `census_occ_2018.csv` (`a5a2c9b7958db114920068ef21aed205d5793c7cef99f012183c191eb813c2f7`) and `census_occ_2018_to_soc_2018.csv` (`a2355a4d470dfae408571d2a7c650558004c4193e9a73118ba54c57a164a3267`) with the workbook as upstream. Preserve all 570 published categories and the detailed/broad/minor/remainder route. Reconcile the 867 distinct targets. Keep 9830 and 9920 as empty special sets. Summarize one weight per observation before any candidate expansion. Sum prediction probabilities over the candidates of each category only when every predicted SOC key has exactly one owner and there are no duplicate prediction keys. Keep undocumented editions, survey-specific collapses and unresolved mappings visible for Stage 12. Report counts and weights as unavailable where observation access is unassigned.
- [x] **Run green.** Repeat the red command. All Census tests pass.
- [x] **Commit** the three listed paths as `Retain Census occupation candidate sets and survey grain`.

### Task 4 — Verify evidence roles and lineage from metadata

- Create: `src/labor_market_embeddings/occupation/evidence.py`
- Modify: `config/occupation_stage9.json`
- Test: `tests/occupation/test_evidence.py`

**Interfaces**

- Produces `inventory_evidence(producer_root: Path, config: dict) -> list[dict]`, taking the `evidence` section. Each row key is `consumer, source_id, release, partition, role`. Use study consumers `retrieval`, `relatedness` and `worker_prediction`, with explicit prospective roles `training`, `development`, `calibration` and `sealed_judge`. It returns disposition (`reference_only`, `diagnostic_only`, `descriptive_only`, `eligible`, `blocked` or `unresolved`), role basis, scope/population, manifest and artifact pins when available, upstream IDs, known overlapping cases, exposure status/receipt, blockers and associated independent-development and scoring-freeze states.

- [x] **Write the failing tests.** In `test_transitive_oews_exclusion` use an intermediate alias and final derived feature table with independent-looking filenames. In `test_signed_freeze_and_exposure_are_separate_from_manifest` give a matching manifest but omit the reference pin, overlap audit, independent development or signed decisions in turn. In `test_consumer_roles_are_scoped` include Stage 35 title-only evidence, a shared O*NET reference and CPS descriptive flows.

  ```python
  assert renamed_oews_dev["disposition"] == renamed_oews_calibration["disposition"] == "blocked"
  assert oews_four_digit["disposition"] == "diagnostic_only"
  assert oews_sealed["disposition"] == "blocked" and oews_sealed["blockers"]
  assert oews_sealed["independent_development_status"] == "unresolved"
  assert shared_onet_judge["disposition"] == "blocked"
  assert shared_onet_reference["disposition"] == "reference_only"
  assert cps_flows["disposition"] == "descriptive_only"
  assert cps_person_prediction["disposition"] == retrieval_job_judge["disposition"] == "unresolved"
  ```

- [x] **Run red.** `.venv/bin/python -m pytest -q tests/occupation/test_evidence.py` fails until the inventory interface exists.
- [x] **Implement `inventory_evidence` and populate the real rows.** Pin decision receipts to their producer authority and release. Use the producer [evaluation protocol §§8–10](https://github.com/lowmason/embedding-data/blob/997cd2e/specs/evaluation-protocol.md#section-8-cps-job-change-flows), the occupation spec's producer inventory and the Stage 35 finding. Record the public catalog as reference, Stage 35 as title-only within its assigned use, the independent duty-backed job judge as unresolved, O*NET Related Occupations as a shared-source reference, and independent work-content judgment and development for the OEWS comparison as unresolved until documented. Record three-digit OEWS as evaluation-only with consumer admission pending, four-digit as coverage diagnostic, and ACS staffing, workplace mixes and wage evidence with the existing purpose and separate occupation assignment unresolved. Keep CPS flows descriptive, and person-level CPS prediction unresolved. Use explicit pending partition IDs for unassigned train, development, calibration and sealed rows. Track direct upstream releases/partitions, derived fields and known overlap (cases, employers or templates where applicable). Walk transitive edges, reject cycles and block independent-use claims with incomplete lineage or unknown exposure. Apply exclusions to descendants even when their names or releases differ. For sealed readiness, require a release- and consumer-specific assignment, an independent development assignment for OEWS, exposure and split receipts, and signed pins for the candidate, strongest eligible reference, support rules, practical margins and uncertainty method. Record the sealed-read gate and later opening-log requirement as metadata. The interface handles metadata only.
- [x] **Run green.** Repeat the red command. All evidence tests pass.
- [x] **Commit** the three listed paths as `Verify occupation evidence roles and lineage`.

> Deviation: The pinned producer protocol at `bfc7fb1` supplies sections 8–10. The Related Occupations reference uses the publisher's 26.3 release metadata. The 25.1 archive supplies the separate O*NET profiles. Consumer assignments for Stages 10–12 remain open. → item: 21-occupation-spec.

### Task 5 — Publish and verify a Stage 9 bundle

- Create: `src/labor_market_embeddings/occupation/run.py`, `specs/findings/stage-9-occupation-identity-and-evidence.md`
- Test: `tests/occupation/test_run.py`

**Interfaces**

- Consumes Tasks 1–4.
- Produces `build_stage9(config_path: Path, producer_root: Path, reference_root: Path, out: Path) -> Path`, returning the completed bundle directory. The module command takes `--config`, `--producer-root`, `--reference-root` and `--out`.

- [x] **Write the failing tests.** In `test_stage9_bundle_replays_with_protected_payloads_absent`, run twice using verified producer manifests and no protected OEWS or CPS member files. Use a file-open spy that fails the test on any attempt to read a protected member. Assert stable per-member digests and exercise the same callable the CLI uses. In `test_bad_reference_leaves_no_bundle`, tamper with a required public input and assert failure and absence of the output directory.

  ```python
  assert report["detailed_soc_count"] == 867
  assert report["census_2018"] == {"codes": 570, "mapped_soc": 867, "special_codes": 2}
  assert first_manifest == second_manifest
  assert not any(row["role"] == "sealed_judge" and row["disposition"] == "eligible" for row in roles)
  ```

- [x] **Run red.** `.venv/bin/python -m pytest -q tests/occupation/test_run.py` fails until the bundle runner exists.
- [x] **Implement `build_stage9` and `main() -> None`.** Sort rows by their stable keys. Write `soc_catalog.parquet`, `occupation_content.parquet`, `onet_mappings.parquet`, `onet_content.parquet`, `onet_child_profiles.parquet`, `onet_soc_profiles.parquet`, `census_mappings.parquet`, `source_roles.json`, `report.json` and `outputs.json`. Put the schema version, input-lock digest, release metadata, coverage and disposition totals in the report. Include absent content by field, ambiguous/special/unmatched mapping counts and weight availability per use, shared inputs, missing exposure and assignments, and the exact downstream gate for each open item. Set schema version to 1 and hash sizes and bytes of every output member other than the manifest. Write to a temporary sibling directory and publish to an unused path after checks finish. Use the repo's JSON digest convention for canonical metadata (`retrieval.admission.metadata_digest`).
- [x] **Run green.** `.venv/bin/python -m pytest -q tests/occupation` passes. Run `.venv/bin/python -m pytest -q` and confirm exit 0.
- [x] **Verify real inputs and record the finding.** Run the command below twice with distinct output names. Confirm equal output manifests, all three detached producer pins, 867 detailed SOCs and 570 Census categories including the two special rows. Record content and O*NET coverage, unresolved uses and the bundle manifest digest in the finding. Give Stage 10 the catalog and retrieval inventory, Stage 11 the relatedness dispositions and Stage 38 pins, and Stage 12 the Census mappings and CPS assignment record. Document the public input locations and acquisition receipts so another checkout can replay the command.

  ```bash
  .venv/bin/python -m labor_market_embeddings.occupation.run \
    --config config/occupation_stage9.json \
    --producer-root ../embedding-data \
    --reference-root artifacts/occupation/reference-inputs \
    --out artifacts/occupation/stage9-v1
  ```

- [x] **Commit** the runner, test and finding as `Publish verified Stage 9 occupation references and evidence inventory`. Apply the writing-plans completion protocol before marking Stage 9 complete in the roadmap.

> Deviation: The attached worktree used an absolute producer root. The verified replay uses a fixed 65,536-row Parquet group size and dedicated output paths. The occupation test package gives its runner tests a distinct import name.

## Verification

The final repository run passed 1,669 tests with 35 skipped. All 142 occupation tests passed. Separate CLI processes at 8 and 14 Polars workers reproduced the nine-member manifest with SHA-256 `24002214e2222b6517c7a8a26f0f6292dc430fd83013386ba5cc635691646738`. The implementation passed final review after adding regressions for denied upstream assignments and null observation IDs. [Stage 9 findings](../../findings/stage-9-occupation-identity-and-evidence.md)

## Handoff to later stages

All file names below refer to schema version 1 in the [Stage 9 bundle](../../findings/stage-9-occupation-identity-and-evidence.md#replay). Verify each member against `outputs.json`. The [occupation specification](../../occupation/occupation-spec.md) still governs study admissions and releases.

- **Stage 10** consumes `soc_catalog.parquet`, `occupation_content.parquet` and the retrieval rows of `source_roles.json`. The catalog preserves published parent edges and types exclusions separately from direct-match titles. The Stage 35 OFLC title pilot awaits a retention and annotation decision. Independent jobs with duties and acceptable-code judgments remain unassigned.
- **Stage 11** consumes the relatedness rows of `source_roles.json`, the Stage 38 manifest and the public O*NET reference tables. The May 2025 three-digit OEWS panel is evaluation only and consumer admission is pending. The four-digit panel has diagnostic scope. O*NET 26.3 Related Occupations is a shared-source reference distinct from the 25.1 profiles. Independent development and independent work-content judgment remain open.
- **Stage 12** consumes the worker-prediction rows of `source_roles.json`, `census_mappings.parquet` and the Stage 11 producer documentation. The mapping helpers preserve ambiguous and special categories and aggregate predictions at the verified survey grain. A CPS person-level assignment, edition and collapse checks, outcome fields and longitudinal weight verification remain open.
- **Stage 13** consumes the Stage 9 catalog and typed content after Stage 10 provides an admitted benchmark and its partitions. Content coverage and workbook provenance are recorded in `report.json`.
- **Stage 14** consumes the catalog, native O*NET content and the child and SOC profile tables after Stage 11 qualifies each criterion. Use element and scale identifiers, observed coverage and the documented leave-one-child-out rows.
- **Stage 15** consumes the Census candidate sets and eligible reference features after Stage 12 supplies the assigned panel and split manifest. Use the native survey categories and carry mapping and profile coverage into the comparison.
