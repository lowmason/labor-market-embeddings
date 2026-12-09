# Stage 9 occupation identity and evidence

The verified catalog contains 1,447 SOC 2018 hierarchy nodes and all 867 detailed occupations. The two CLI processes (8 and 14 Polars workers) produced identical manifests covering seven Parquet tables and two JSON documents. Schema version 1 uses 65,536-row Parquet groups. The manifest SHA-256 is `24002214e2222b6517c7a8a26f0f6292dc430fd83013386ba5cc635691646738`. The exact config-file SHA-256 is `4654cb9df723b122965d294bfe0cb5cabf08764779bb6ed69837350c2b5df22b`. The input-lock digest is `70b8019f56f3c677bb21802d67af791dfa09cd8f4571c1d5edae93a8dbb52958` using compact sorted-key ASCII JSON with finite numbers only.

## Coverage and handoff

**Stage 10, retrieval.** Use the catalog for identity and ancestry. Of 10,057 BLS content records, 867 are definitions, 6,520 direct-match titles, 2,408 examples and 262 exclusions. Respectively 0, 3, 5 and 607 detailed codes lack each field. All records match a detailed SOC. The Stage 35 OFLC pilot supplies possible titles only, with workbook retention and blinded annotation awaiting a decision. Retrieval needs independent real jobs with duties, acceptable-code judgments, partitions and a consumer-specific exposure audit.

**Stage 11, relatedness.** The 25.1 O*NET database contributes 97,909 native content rows and 281,106 profile rows for 873 native occupations. The publisher crosswalk maps 1,016 O*NET-SOC codes to 867 SOCs, with zero unresolved codes. The 296,621 aggregate rows comprise 244,506 equal-weight rows and 52,115 leave-one-child-out rows. There are 108 SOCs without profile rows. Keep field, element and scale separate and use observed weight and suppression flags. O*NET 26.3 Related Occupations shares upstream O*NET inputs. Its study assignment remains open. The May 2025 Stage 38 three-digit panel covers 82 industries, 848 in-scope occupations and 16,118 numeric cells across 809 occupations. Reserve it for evaluation. The four-digit panel supports coverage diagnostics. Before opening an evaluation partition, assign independent development data and freeze common support, eligibility, normalization, similarity, scoring, practical margins, uncertainty, candidate and reference with owner sign-off.

**Stage 12, worker prediction.** The 570 Census OCC 2018 categories include 431 exact, 137 ambiguous, two special categories (9830 and 9920), and zero unmatched categories. Candidate lists cover all 867 SOCs. Keep weight at native survey grain. Observation counts and weights remain unavailable until a survey-specific assignment verifies coding edition, collapses and weights. The 549,515 Stage 11 linked pairs span a broader population than employed origins. Ten published CPS flow groups have descriptive scope. Person-level prediction requires a separate assignment, one-month employed-origin population, observable outcome, validated weights, independent person partitions and exposure review. ACS staffing, workplace mixes and wage partitions retain their original consumer scope.

Across 67 role rows the verified dispositions are 41 unresolved, 20 blocked, four reference-only, one descriptive-only and one diagnostic-only. All sealed gates are closed. See `source_roles.json` for each consumer, source, release, partition, lineage, exposure and assignment. The report lists downstream blockers at that same grain.

## Replay

Stage the eight public files below under `artifacts/occupation/reference-inputs`. Classification CSV paths are relative to the installed classification-codes skill. The producer checkout supplies the Stage 4 nodes and hierarchy edges, detached manifests, and Git objects for authority documents. Run from the project root with an unused output directory.

```sh
POLARS_MAX_THREADS=8 .venv/bin/python -m labor_market_embeddings.occupation.run --config config/occupation_stage9.json --producer-root ../embedding-data --reference-root artifacts/occupation/reference-inputs --out artifacts/occupation/stage9-v1-verified
```

In the attached worktree use `/Users/lowell/Projects/embedding-data` for the producer root. Repeat with 14 workers and `stage9-v1-verified-replay`, then byte-compare the two `outputs.json` files.

| Local file | Canonical source | Acquired from | SHA-256 |
|---|---|---|---|
| `soc_2018_definitions.xlsx` | [Publisher](https://www.bls.gov/soc/2018/soc_2018_definitions.xlsx) | [Download](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/soc_2018_definitions.xlsx) | `7964149d42616b83b5712c8de01fac437dbc88c7372f5713881595ace4760a68` |
| `soc_2018_direct_match_title_file.xlsx` | [Publisher](https://www.bls.gov/soc/2018/soc_2018_direct_match_title_file.xlsx) | [Download](https://huggingface.co/spaces/butterswords/nlc-explorer/resolve/03287bcd0a8ccedf996aa5c475b66c9eec84ba07/Assets/Professions/soc_2018_direct_match_title_file.xlsx) | `3c31ae833aeb960dbe366c358fe57cf9b05cd5ca693dc89d5ba709ec4f42606d` |
| `soc_2018.csv` | [Publisher](https://www.bls.gov/soc/2018/soc_structure_2018.xlsx) | `classification-codes/data/soc_2018.csv` | `61b156bef08783f1bae6d9adaa3f2ad0fa7a3742c6685262ff34c5b2c85a9b39` |
| `db_25_1_text.zip` | [Publisher](https://www.onetcenter.org/dl_files/database/db_25_1_text.zip) | [Download](https://www.onetcenter.org/dl_files/database/db_25_1_text.zip) | `24c0097bc8eab49acc5e70863f65e81d36a582cfc40369a2587489912cc8c922` |
| `2019_to_SOC_Crosswalk.csv` | [Publisher](https://www.onetcenter.org/taxonomy/2019/soc.html) | [Download](https://www.onetcenter.org/taxonomy/2019/soc/2019_to_SOC_Crosswalk.csv?fmt=csv) | `506fff0a3ca0d26137b9389322413022a4348bead559c4dd24edeb2cea86aa89` |
| `census_occ_2018.csv` | [Publisher](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx) | `classification-codes/data/census_occ_2018.csv` | `a5a2c9b7958db114920068ef21aed205d5793c7cef99f012183c191eb813c2f7` |
| `census_occ_2018_to_soc_2018.csv` | [Publisher](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx) | `classification-codes/data/census_occ_2018_to_soc_2018.csv` | `a2355a4d470dfae408571d2a7c650558004c4193e9a73118ba54c57a164a3267` |
| `2018-occupation-code-list-and-crosswalk.xlsx` | [Publisher](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx) | [Download](https://www2.census.gov/programs-surveys/demo/guidance/industry-occupation/2018-occupation-code-list-and-crosswalk.xlsx) | `fca2818d691c32777a4cd733a9ab77c8c5bd47adcacd7ac3aa149bebd45b5f7f` |

Direct BLS workbook downloads returned HTTP 403. The replay uses the Census-hosted original definitions plus four replacements from the April 2020 BLS notice. SHA-256 of the normalized replacements object is `b67b9516dde83f76e0bfe8e0cfa2f7674c9207dd5cf293d1de600740bf27b08f`. The separately dated archived title workbook passed publisher-errata spot checks. Exact current canonical workbook byte equivalence remains unresolved. The bundle records source release and correction separately. [Publisher correction notice](https://www.bls.gov/soc/2018/soc_2018_chronological_list_of_changes_materials.pdf)

The O*NET 26.3 Related Occupations acquisition contained 18,460 data rows and 716,310 bytes with SHA-256 `5c64770f6c23b2f7fd6c779f042e2633a1bfabab741a8d7d974f346aafbceb43`. This records publisher reference provenance independently of the 25.1 profiles. [Publisher member](https://www.onetcenter.org/dl_files/database/db_26_3_text/Related%20Occupations.txt)

## Detached producer manifests

| Producer-relative path | SHA-256 |
|---|---|
| `data/derived/acs/targets/stage9_acs_targets_20261126_r5/outputs.json` | `674b8ab76a231d3c7751a7828df7554be5d3d62368b0b9e4ad37486db9484c26` |
| `data/derived/acs/wage-microdata/stage17_acs_wage_microdata_20261119_r1/outputs.json` | `6cb253e2e5c2e48a5b31d2790a0378636d3b6ef9197cfb2d33cca2813ac201d1` |
| `data/derived/codes/stage4_v11_20261013_r2/outputs.json` | `15b958467f22a06efcfa4fbd968e1e4c9a37ab490a3ec1d670709ca6fcfe9c3a` |
| `data/derived/cps/job-flows/stage11_cps_job_flows_20261124_r1/outputs.json` | `0c815cbeb701bceeb3e1b13dac3678c8142e89bda4c48aa26d4524e79b77e69e` |
| `data/derived/oews/soc-staffing/stage38_may2025_20261207_r1/outputs.json` | `4bf4195c9cfcd63fde25d382e06ef19c586b6ba320f3680cc1a2820adc176b9a` |
