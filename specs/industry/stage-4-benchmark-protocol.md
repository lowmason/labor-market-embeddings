# Owner-text benchmark development protocol

The producer has yet to assign either development track to this study. The filed track estimates agreement with the eligible observed filed code set. The adjudicated track estimates what independent coders can defend from the description. Each can proceed when its own authority, projection and applicable study freeze clear. The predecessor's release pins document a historical read. [Stage 3 retrieval dispositions](../findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions)

## Request to the filed-data producer

Please issue a dated **R-FILED-DEV** decision naming `specs/industry-owner-text-retrieval-benchmark.md`, the admitting revision, the release, the validation partition, eligible case keys or selection rule, and the exact per-member fields. Please identify who may read the files, where they may process and audit them, retention, permissible aggregates, suppression and publication terms. Supply the release manifest SHA-256 and both member SHA-256 values, for the pair and pair-code tables. Name the source year, edition and eligibility fields needed to derive the native NAICS 2022 headline code set, with conflict, company-fallback and other eligibility flags. Specify the unit for each code, text and weight, the representative-text rule, actual record weights, distinct phrasing key and producer's normalized exact-copy flags. Distinguish eligibility criteria from descriptive flags.

Please supply a dependence receipt describing available near-copy, template, employer and time relationships, unit, coverage and unknown shares. Specify any group-safe partition and the sensitivity or uncertainty summaries that the evidence supports. If grouping or linkage is unavailable, identify the missing relationships, the allowed descriptive use, and limits on inference. We will report the exact-copy split under its historical definition and a separate near-copy analysis only where supported. Shared phrasing alone cannot establish independent employers. File-level access does not grant a linked adjudication view.

## Request to the adjudication producer and custodian

Please issue separate written decisions naming this consumer, role, release, recipients, partitions, exact fields, hashes, retention and approved locations and outputs for each step.

1. Under **R-ADJ-SAMPLE**, define the custodian's eligible establishment-description frame, denominator, eligible partition, coding unit, sampling rule, description field, time coverage and approved coder packet. Record each inclusion probability, design stratum and weight, realized coverage, nonresponse, missing or unusable packets and unresolved linkage. If support permits, oversample rare leaves, near-copies or potentially ambiguous descriptions with known probabilities. Keep a crosswalk with the custodian. Before designing or drawing a sample to resolve the practical margin, obtain the owner's target referral workload and minimum useful gain, the paired-discordance basis, group dependence and required precision. An independently cleared feasibility draw estimates design inputs descriptively.
2. Under **R-ADJ-JUDGMENTS**, authorize two coders to work independently using only a study case ID, the admitted description and a common codebook. Mask filed codes, model rankings, employer IDs, partition and stratum. Each coder records one or more defensible leaves, the most specific defensible ancestor, or insufficient information. Designate a reconciler to settle disagreements on the same evidence. Freeze primary opinions, disagreements, reconciled labels, rubric revision and digest. The custodian retains the crosswalk and original opinions within the authorized retention and access scope. A secondary context-assisted view requires explicit separate field and use authority. Open it only after the primary freeze, log availability and report changed resolution separately.
3. Under **R-ADJ-LINK**, when needed, identify authorized source pairs, unit, eligible keys, link quality, relationship type, time and retention. Return approved group keys or aggregate dependence summaries and counts of unmatched and uncertain links. A filed comparison additionally requires **R-FILED-DEV**, an eligible common-case denominator and a comparison with the full adjudicated frame.
4. Under **R-ADJ-DEV**, assign the pinned reconciled description-only judgments, eligible development keys, thresholds and approved calibration and estimation purpose. Use a single description as the query, with absent text retained in coverage and separate ancestor-only and insufficient outcomes. Request approval of actual design and dependence fields, including weights or a replicate-weight design if supplied. Record which cluster or population uncertainty estimates the available design supports. Keep both coders' raw opinions, case predictions and identifiers private.
5. For disclosure, obtain **R-ADJ-PUBLISH** with approved statistics, minimum cell sizes, label wording, permitted destinations and sign-off from the producer and study owner. An internal, authorized scorecard can proceed on its own authority. Any externally released linked summary needs all applicable roles and disclosure terms.

For either comparison, the owner supplies the input and display depths, referrals per 100, minimum useful gain and accepted-case error limit, plus any allowed workload tolerance. Record these values before freezing the affected comparison. Fixture values serve software tests. Independently permitted fixed-depth descriptions can proceed while operating-point comparisons remain pending. Use the same 1,012 national leaves and scorer fields for every scorable query. Freeze official candidate lineage, scorer identities, score/tie rules, case universe, strata, thresholds, design and uncertainty, output terms and the affected decision. Exclude reserved Census validation/test phrases and write-ins from selection and candidate fields. Protected observations may only serve their admitted study purpose. This protocol provides no fitting, generation, curriculum, hard-negative, sealed-opening or deployment role.

## Operator and runner contract

The consumer identifier is the original study path `specs/industry-owner-text-retrieval-benchmark.md` at approved spec commit `b6b0e2c`. Use that identifier in producer assignments. The design is available in the [archived Stage 4 spec](../completed/industry-owner-text-retrieval-benchmark.md).

A local verifier checks the producer's original decision, release inventory and scope against the study, records their identity and timezone-aware verification time, and protects the resulting admission and study freeze against edits. A self-generated JSON receipt cannot substitute for the producer's decision. The gate verifies this trusted record and frozen metadata before reading bytes.

| Admission key | Required value |
| --- | --- |
| `status`, `consumer`, `revision`, `receipt`, `verified_by`, `verified_at` | `admitted`, the exact study spec path above, admitting revision, authoritative decision reference, local verifier and ISO 8601 time with offset |
| `track`, `role`, `partition`, `release`, `scopes` | Filed requires `filed`, R-FILED-DEV and `validation`. Adjudicated admits R-ADJ-SAMPLE, R-ADJ-JUDGMENTS or R-ADJ-DEV in `development` or `validation`. List every verified supporting role. Custodian linkage authority applies only to the recorded source/unit. |
| `manifest`, `manifest_digest`, `members` | Exact manifest filename and SHA-256, and a filename-to-SHA-256 object for every required member. The verifier reconciles member names and pins with the original manifest, whose native layout can vary by release. Filed requires the two named ITA members. Use lowercase hexadecimal digests. |
| `eligible_keys_digest` or `sampling_rule_digest` | Pin of the verified producer-assigned case set, or of the authorized draw instruction for R-ADJ-SAMPLE. The freeze repeats the applicable pin exactly. |
| `projection`, `grouping` | For each member filename list the exact authorized column names in frozen order. Record the dependence disposition, including approved descriptive use when grouping is unavailable. Include field definitions and unit/weight mappings with the producer decision. |
| `source_root`, `audit_root`, `output_root` | Absolute approved paths. Use separately provisioned locations, with private audit and scratch space and an access-controlled output destination appropriate to the receipt. |
| `allowed_outputs`, `public_outputs` | Exact destination filenames for permitted outputs, and the expressly publishable subset. Empty lists express zero permitted artifacts or zero public disclosure. Store approved statistic, subgroup, suppression and disclosure rules with the assignment and freeze. |

Use `metadata_digest(admission)` as `freeze.admission_digest`. The helper hashes UTF-8 sorted-key compact JSON with ASCII escaping and finite numbers. The freeze must name the independently constructed `reference_digest`, `candidate_digest`, identical `projection`, and the `eligible_keys_digest` for the exact admitted cases. A custodian sample instead requires a `sampling_rule_digest`. Scoring adjudicated data or opening a secondary context view additionally requires the primary `judgments_digest`. Bind the actual scoring procedure in `purpose`, `scoring`, `tie_rule`, `strata`, `thresholds`, `uncertainty`, `output_terms` and `decision`. A frozen diagnostic may document an inapplicable threshold and pending operating-point decision. The optional-use list `uses` is explicit even when empty. A linked filed view uses `linked_filed`, other custodian linkage uses `linkage`, and extra context uses `secondary_context` plus an identically named explicit scope in the producer receipt. The freeze records `public_outputs` separately. An empty list requests a private run even when the producer allows some publication. A requested nonempty subset of the producer’s publishable filenames requires `publication` and, on the adjudicated track, R-ADJ-PUBLISH. For example, a producer may allow `["scorecard.json", "coverage.json"]` for disclosure while the run requests only `["coverage.json"]`. The permit carries only the frozen public subset. All these permissions bind this release and projection.

The runner obtains a fresh permit with the actual reference digest and checks its requested fields against the exact frozen projection before processing. It passes the **approved source root** and audit root to `run_admitted_read`. The gate reserves a fresh run ID by exclusive creation of a private audit log, syncs the opening record and its parent directory before any source access, verifies the manifest then each member, and supplies authenticated, rewound member handles. Its temporary member snapshots reside in the approved audit workspace and protect against later in-place changes. Only the trusted in-process consumer may use these handles. Read only the permitted fields, restricted partition and eligible keys. Verify actual normalized case membership against the frozen key digest before scoring. Preserve uncertainties in eligibility or linkage and record realized denominators. The gate authenticates bytes. The track-specific consumer enforces the named columns, field meanings, eligibility semantics, authorized statistics and disclosure rules.

During processing the consumer stages any permitted artifacts privately; it returns a tuple of intended absolute destinations under `permit.output_root / run_id`, with filenames drawn from `permit.allowed_outputs`. It must keep the final destinations untouched during the callback. The gate validates every destination and logs the success or failure, including only safe error type on failure. After successful return the runner verifies staged contents and disclosure, atomically promotes a complete run, and records the promotion outcome. Clean private staging on failure. Keep an existing or interrupted run ID spent and preserve its audit log. Recover an interrupted promotion only from verified staging and the successful receipt. A new read needs a fresh ID under the applicable authorization. These controls rely on a trusted scorer and access-controlled, stable root directories. An arbitrary callback has normal Python process privileges.

## Historical documentary reconciliation

The predecessor repository’s published `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9:specs/findings/text-to-code-gap.md` identifies the development validation read at code revision `9475b43913dc69031d8979d3d2394c5c0318dac8`. The following inventories and score cells transcribe that Git object. They describe the program-selected ITA filing population, with self-reported native 2022-edition codes from 2023–2025 filings. Representative text is the most frequent string over the pair’s records and can come from 2016–2022. A normalized exact match to a Census title or index entry counts as copied. Near copies remain in the historical headline.

### Historical source and arm pins

| Input | Identity |
|---|---|
| embedding-data commit (EDATA_SHA) | 6be42f2373112a4f963f05036642eae7bb5f1f13 |
| `specs/evaluation-protocol.md`, last changed at | 63c06664bdcce3867e2ec76c2607683de1c4320d |
| Run | `stage10_ita_establishment_20261116_r1` (not its replay) |
| `outputs.json` | e19b0d58f61f106c3994aa6fe51f4fb71244188145dd90f8cccaa8dc8a8b09df |
| `ita_text_pairs.parquet`, 644,265 rows | 60aad7642961e70b987e9d3222d660147861458e12ac52d71d2739d2d21e1e1c |
| `ita_text_pair_codes.parquet`, 771,971 rows | c8084e4ad297e3f78391e035ebe51119b07982639ae4daf47f1d47caeb1f8916 |
| `conf/data/ita_evidence.yaml` | 3d513930ae23a222989c2bc26ff9fdc917dbadef32f64bba20b01032bb16e725 |
| `conf/data/ita_panel.yaml` | d97da34469f91ac6f861346a25c485174967c4618ecb909c0a2bb11a6a1f2433 |
| ITA split fingerprint | 8602ceb243722dc64e0a29a9ba444fe824baf209a848964d7ddf130a9db5cc7c |
| ITA validation data fingerprint (DATA_FP) | 8980e3586ec0a18d4623c3a4b3e81527f8c59e34a1f0b4b73d07b046ed86b1a3 |
| Outcome panel fingerprint | 05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a |
| Outcome validation data fingerprint | ca91f2e0e361515070fee53a909bbf51ecae6019995b85a8062745185982e81f |
| Bundle 301cce28 `manifest.json` | 68545c669c4fdbc0de9958df6270ec7426994159da0bc119a0f1fd49177ef40f |
| The stub's `data/naics_descriptions.parquet` | fe8c54e36efb7470e46122c0071e16c03c3dba1c909073c84c91ec998a0fdc36 |
| d16 seed 1 `epoch=039.ckpt` | 24171c64d390dc59cb8b298b1ee35b3c26cc4b5dd27e46bbf50742efba7efd50 |
| d16 seed 1 `arm_table_epoch=039.parquet` | b67f487ed4e5e337cfb1202a0230aaa62dd36d0ad2649b2d77f8bca3cb035fab |
| d16 seed 2 `epoch=039.ckpt` | 0f592e2ec514e2aad488d7b6a0668dda3a1868d40ef55a04a811ee626a36eb40 |
| d16 seed 2 `arm_table_epoch=039.parquet` | 3a88c77e08fe8eaa32959f61a25864e8d4fee57b44b3a795c9fb1ccdcc42345d |
| d16 seed 3 `epoch=039.ckpt` | 09692c6f82cadfe8d17dc8b849cd2479013bb1f74fbfa4d94a06578ac416203a |
| d16 seed 3 `arm_table_epoch=039.parquet` | 3054d864d9cf42562fe9781d8b513dfc81267096399daf4b399c8ae1f9682f48 |
| d16 seed 4 `epoch=038.ckpt` | 0d0317e723bc2cd4711abe088f671e97deadae94f5402ed7f10954ffceef1b43 |
| d16 seed 4 `arm_table_epoch=038.parquet` | 87b9200c3ef7ba9c697bcd319f37c26d75e063bfac4fe20023fc17ef0d88c6fd |
| d16 seed 5 `epoch=039.ckpt` | 68c07a914b65aa745a9e883062b371a57ac3a6d945993ba638abaab15782dc90 |
| d16 seed 5 `arm_table_epoch=039.parquet` | 107c85100fa5ba88bdf0bf7a37d5fe000c2f9a3aba0d57d2c162ffe25e12f75c |
| Stage 8 record `records/stage8/euclidean-d16.json` | 3d5a80d5a3ac5466e10b019773fa09a21e2ad0592af32d7b22273fea3e1bab2c |
| OUT `lexical-stub.json` | e200e50fd900a0075a4555f269d778de09d3dfe7e0a7cfe522216b1c0a2f2ee1 |
| OUT `euclidean-d16-s1.json` | 3c6c7d18c03908d7a5290af9e9f18dacc2668669b7f68fb0bc88264d11db45f2 |
| OUT `euclidean-d16-s2.json` | b8ceaabe247eef8cc1085647220c443f9515898d0d2176ee2f9ea51733528621 |
| OUT `euclidean-d16-s3.json` | 2a546f34560022423ac23ca432714ce8c9d57f847ebfb61310f9de2f1c589706 |
| OUT `euclidean-d16-s4.json` | 017ddb88d40e77cb6a47b2d89ab930433059795c3b11ff85ac4fd7d67c4f5eaa |
| OUT `euclidean-d16-s5.json` | 00e483277fd0eef60644f2a5f07ee8d8292db28446130f67a03ee2afc2700523 |
| OUT `gap.json` (GAP_SHA) | f126926250d84178636a6bc087b2f520fbea11de971feec62c22bbd71a256997 |
| `uv.lock` | 6de4fbdcde8a2e944c7a9daed21f09f8a01ed479052179994ba4b0d488fef948 |

The lexical-stub uses cosine distance. The euclidean-d16 reference uses Euclidean distance, averaging five seed-specific checkpoints and arm tables. Seed 4 used epoch 38 and the others used epoch 39. The source identifies the supervision bundle as `stage3-supervision-v2/301cce28-539c-42ea-8781-496bbdcf511c`. Pins above are documentary identifiers.

### Cohorts and reported scores

| Count | Value |
|---|---|
| Pairs | 125,616 |
| Description groups | 9,657 |
| Copied pairs | 117,108 |
| Headline pairs (not copied) | 8,508 |
| Description groups of headline pairs (phrasing) | 3,768 |
| Conflict pairs (`flag_headline_codes_conflict`) | 227 |
| Pairs with a mojibake flag | 0 |
| Pairs with a company-fallback flag | 16,506 |

The independent count check gives 117,108 copied + 8,508 headline = 125,616 validation pairs. Each headline pair carries one unit of weight. The phrasing report gives each of the 3,768 distinct headline descriptions one weight. Conflict, mojibake and company-fallback counts describe flags and do not change historical headline eligibility. Level-L reciprocal rank accepts a code sharing the level-L ancestor of any reported code.

| Arm | Report | Pairs or groups | MRR | Top-1 | Hit@5 | Hit@10 | Mean LCA level | MRR L2 | MRR L3 | MRR L4 | MRR L5 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `lexical-stub` | headline | 8,508 | 0.4322 | 0.3606 | 0.4999 | 0.5549 | 3.2920 | 0.6957 | 0.5754 | 0.4915 | 0.4564 |
| `euclidean-d16` | headline | 8,508 | 0.4498 | 0.3377 | 0.5751 | 0.6660 | 3.5429 | 0.7958 | 0.6618 | 0.5336 | 0.4813 |
| `lexical-stub` | copied | 117,108 | 0.7448 | 0.6552 | 0.8490 | 0.8911 | 4.7833 | 0.9258 | 0.8610 | 0.8053 | 0.7622 |
| `euclidean-d16` | copied | 117,108 | 0.7223 | 0.5887 | 0.8950 | 0.9388 | 4.8635 | 0.9558 | 0.9207 | 0.8417 | 0.7644 |
| `lexical-stub` | phrasing | 3,768 | 0.4041 | 0.3240 | 0.4900 | 0.5448 | 3.2066 | 0.7059 | 0.5602 | 0.4762 | 0.4350 |
| `euclidean-d16` | phrasing | 3,768 | 0.3862 | 0.2813 | 0.5037 | 0.5837 | 3.2516 | 0.7324 | 0.5883 | 0.4900 | 0.4258 |

### Check of five-seed MRR

| Seed | Headline | Copied | Phrasing |
|---|---|---|---|
| 1 | 0.4446 | 0.6987 | 0.3733 |
| 2 | 0.4422 | 0.6997 | 0.3812 |
| 3 | 0.4496 | 0.7526 | 0.3994 |
| 4 | 0.4578 | 0.7160 | 0.3800 |
| 5 | 0.4549 | 0.7446 | 0.3971 |

Averaging the five published values in each column yields 0.44982 for headline, 0.72232 for copied and 0.38620 for phrasing. Rounding to four places reproduces 0.4498, 0.7223 and 0.3862. All other score cells above are reported values transcribed from the pinned finding. Independent reconstruction requires finer-grained inputs.

### Historical gap and decision

| Arm | Estimate | Point | 95 % interval |
|---|---|---|---|
| `lexical-stub` | C, Census phrases | 0.6165 | [0.5905, 0.6416] |
| `lexical-stub` | K, copied pairs | 0.7448 | [0.6984, 0.7895] |
| `lexical-stub` | H, headline pairs | 0.4322 | [0.3675, 0.4990] |
| `lexical-stub` | C over the matched codes | 0.5681 | [0.5440, 0.5921] |
| `lexical-stub` | H over the matched codes | 0.4169 | [0.3930, 0.4416] |
| `lexical-stub` | C − H | 0.1843 | [0.1126, 0.2533] |
| `lexical-stub` | C − K | -0.1283 | [-0.1806, -0.0763] |
| `lexical-stub` | K − H | 0.3127 | [0.2305, 0.3923] |
| `lexical-stub` | C − H over the matched codes | 0.1511 | [0.1179, 0.1848] |
| `euclidean-d16` | C, Census phrases | 0.5925 | [0.5667, 0.6177] |
| `euclidean-d16` | K, copied pairs | 0.7223 | [0.6762, 0.7667] |
| `euclidean-d16` | H, headline pairs | 0.4498 | [0.3963, 0.5064] |
| `euclidean-d16` | C over the matched codes | 0.5704 | [0.5496, 0.5920] |
| `euclidean-d16` | H over the matched codes | 0.4073 | [0.3851, 0.4298] |
| `euclidean-d16` | C − H | 0.1427 | [0.0812, 0.2020] |
| `euclidean-d16` | C − K | -0.1299 | [-0.1802, -0.0791] |
| `euclidean-d16` | K − H | 0.2725 | [0.2005, 0.3435] |
| `euclidean-d16` | C − H over the matched codes | 0.1631 | [0.1363, 0.1909] |

C used held-out Census validation index queries. The lexical-stub outcome report covered 4,042 queries, 939 codes and 1,012 candidates, with MRR 0.6165, top-1 0.5163, hit@5 0.7333, hit@10 0.7971 and mean LCA level 4.3355. The d16 C values came from the stored Stage 8 outcome. H used headline pairs and K used copied pairs. Matched-code estimates weighted each of 689 shared codes equally and excluded 41 headline-only codes. The reported 95% percentile intervals used 10,000 bootstrap replicates and seed 20260924. A common seed draw per arm served all strata in each replicate.

| Arm | Lower bound of matched C − H | Threshold (r × C) | Large |
|---|---|---|---|
| `lexical-stub` | 0.1179 | 0.0308 | yes |
| `euclidean-d16` | 0.1363 | 0.0296 | yes |

These gap, interval and historical decision cells are reported. The predecessor’s threshold addressed a later training-part recommendation. A successor row-level repeat requires R-FILED-DEV, approved eligible keys, authentic manifest and both projected member files, native labels, weights and historical copy flags, both pinned scoring implementations, the lexical descriptions, all five checkpoints and tables, and eligible query-level ranks or sufficient inputs to regenerate them. A new Census comparison also requires R-CODEBOOK-DIAGNOSTIC-DEV and its own pins, freeze and log. Missing employer, near-copy, template or time linkage limits replication and cluster-uncertainty claims. Historical counts and means give no independent adjudicated benchmark or successor source access.
