# Stage 5 findings for the NAICS shortlist comparison

**December 8, 2026.** The exhaustive Stage 4 references replayed, and two Stage 5 public runs reproduced the same bounded candidate lists and reranker orders. The Stage 5 decision is to **withhold an advancement claim pending evidence**. The public evidence supports reproducibility on authored fixtures. Operational coverage, workload, error, paired gain, scorer selection and deployment remain pending. No Stage 5 protected fitting, development, final evaluation or filed diagnostic was authorized or run. [Stage 5 design][design] · [Industry requirements and verification][industry]

## Public replay and coverage

The documented CLI ran at `a4a2913` in the locked environment, using the three NAICS workbooks and the predecessor index-role CSV from `naics-embedder` revision `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. All four SHA-256 values matched the Stage 4 configuration. Both pinned model revisions loaded from the local cache. The Stage 4 replay reproduced the semantic and ordered-rank digests of both retained receipts under `artifacts/stage-4-owner-text/preflight/`. BM25, character trigram, full-width frozen dense and fusion each ranked the same 1,012 unique national six-digit NAICS 2022 leaves for each of two scored queries, for 8,096 ordered positions. A third authored description was blank and unscorable. The manifest used 13,318 eligible index entries and zero reserved entries. Fields were title, definition, illustrative example and eligible index. Inputs contained only the description. Reserved Census phrases and write-ins remained excluded. [Stage 4 inputs][config] · [Stage 4 replay command][stage4-command] · [Stage 4 receipt record][stage4]

Both Stage 5 runs used the same BM25 top 20 for each of the two scored descriptions. Original, cross-encoder and listwise outputs all contained exact 20-code permutations for each description, and the original arm preserved the order and scores. The blank query was unscorable in all three arms and produced no ranks. Across runs, the candidate-list and semantic hashes, input lists, output ranks and query statuses agreed. The public rerankers shared one pass over 40 pairs per run, with two batches at size 32, 21 truncated pairs and zero scoring failures. The public tuning budget was zero. [Public activation][preflight] · [First receipt][first] · [Second receipt][second]

| Identity | SHA-256 |
| --- | --- |
| Candidate manifest | `4b956625e00dd6797437d20f8564395b9dc225638ad52e28ffca2b460501a9ed` |
| Reference set | `d0dad64630c3e2ebece21c1cd126f31c15fcc78d3af81ace71abd474cf1c8a2d` |
| Authored queries | `f965e334fb9af861fbdc035d08fd9a794f14e3e1ed257597796d5ceeecc4828b` |
| Stage 4 ordered rankings | `593beb5e2e6e61a7d5a61cfaf0df49de08bd34b30c86a6a10a341b35d0e51e70` |
| Stage 4 semantics | `cc672701ab062996604655f69ca92c461e7440725d2d2826590f80af08015226` |
| Stage 5 ordered candidate lists | `6dc33880d1cf53d4cd0adacd857e03f22756ac506181d521284565089e4bcb3c` |
| Stage 5 semantics | `14fc23e9f83b542919f10cb888fdaabadd78c9fa179d9048185570eb9220fb25` |

The public reference pins `sentence-transformers/all-MiniLM-L6-v2` at `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The learned ranking arms pin `cross-encoder/ms-marco-MiniLM-L6-v2` at `233902d25c440f23af6f7d6e94d2946bac0bee0a` in float32 with a 256-token limit. The original order follows decreasing reference score. The cross-encoder sorts by decreasing sigmoid relevance. The listwise arm greedily subtracts 0.15 from relevance when a previously selected code shares the official four-digit group. Reference and learned scores break selection ties by ascending code. Null and blank inputs are unscorable, and recognized scoring failures refer the affected case. This receipt binds the public fixture scorer identities and supported use. Operational thresholds and a finalist receipt await admitted development evidence. [Reference configuration][config] · [Shortlist configuration][shortlist-config]

Timings below cover each whole fixture run on an arm64 CPU. Stage 4 recorded batch size 64, 99 truncated index fields and zero truncated queries. Its command took 17.93 seconds wall time. The Stage 5 reference timing recorded batch size 64. The shared pair scoring phase took 295.96 ms and 192.10 ms. Full-pipeline estimates include reference retrieval. The independent Stage 5 CLI commands took 18.25 seconds and 12.23 seconds wall time, including setup. [First timing log][first-log] · [Second timing log][second-log]

| Stage 5 timing for the fixture batch | First run | Second run |
| --- | ---: | ---: |
| Reference retrieval | 20.43 ms | 16.24 ms |
| Original full pipeline | 23.32 ms | 18.68 ms |
| Cross-encoder added reranking | 337.33 ms | 228.54 ms |
| Cross-encoder full pipeline | 360.65 ms | 247.22 ms |
| Listwise added reranking | 337.39 ms | 228.59 ms |
| Listwise full pipeline | 360.71 ms | 247.27 ms |

Authored tests exercise exact candidate membership and ties, unequal input coverage for adapted endpoints, input, rank and action misses, accepted-case error, separation of filed labels from adjudicated outcomes, admission and group-overlap refusal, private phase timing, and the final decision paths. The locked suite at `a4a2913` ran with `uv run --locked --extra hf pytest -q` and recorded 1,396 passed and 35 skipped in 197.07 seconds. [Shortlist tests][shortlist-tests] · [Reranker tests][rerank-tests] · [Study tests][study-tests] · [Runner tests][runner-tests]

## Pending comparisons and evidence handoff

Both Stage 4 producer drafts remain ready for private routing, with adjudication first. Dispatch awaits the owner's authorization of recipient and channel. Neither draft was sent and no new producer decision or protected receipt was admitted. The Stage 4 study identifier remains `specs/industry-owner-text-retrieval-benchmark.md` for its own decisions. Any Stage 5 use requires a decision expressly naming `specs/industry-naics-shortlist-comparison.md` at its admitting revision, including the exact purpose and scope. Before opening evidence, verify the producer's decision against the assigned release and partition, source and model pins, keys and projection, group allocation, freeze, output terms and access roots. Keep benchmark material outside fitting, generation, curricula and hard-negative mining. [Adjudication request][adj-request] · [Filed request][filed-request] · [Stage 5 authority and activation][activate]

| Track | Evidence needed to activate | Pending result |
| --- | --- | --- |
| Synthetic fitting | R-SYN-FIT for the exact qualified Wave 11 lineage, eligible fields and fitting rights. The snapshot supplies 25,016 descriptions across 1,012 leaves with 284 unfilled slots across 108 codes. Obtain study-specific acceptance of the shortfall or a qualified replacement. Require query, ITA judge and applicable Census judge overlap dispositions for the precise fitting lineage and groups. Stage 3 found zero exact or near matches to the reserved Census validation/test entries it checked. ITA and applicable reserved Census write-in overlap clearance remain pending. | Synthetic endpoint and paired comparison with the same frozen encoder. [Stage 3 fitting assignments][sources] |
| Independent fitting | A source-specific R-INDEP assignment for the exact release and field. Verify independent authorship, code-assignment authority and edition, population and leaf coverage, firm concentration, rights and redistribution terms, and overlap with queries and the ITA and Census judges. New York DBE remains on producer hold pending explicit release, verified pairs, edition, field rights and judge-overlap clearance. Arizona needs the firm-editable description joined to certifier codes. North Dakota needs a description field separated from standardized work categories. Massachusetts needs the exact primary or all-code export and certifier edits. Maryland needs current-export authorship and terms. Ohio needs certification migration evidence and independently authored supplemental text. South Carolina needs confirmation of a firm-authored description in the intended export. | Independent establishment-text endpoint and its paired comparison with the frozen encoder and any admitted synthetic endpoint. [Source inventory and field requirements][independent] |
| Adjudicated development | R-ADJ-SAMPLE for the frame and draw, R-ADJ-JUDGMENTS for independent blinded double coding and reconciliation, and R-ADJ-DEV for the judgment digest, common case keys and authorized calibration and estimation scopes. Obtain inclusion probabilities, missing and unusable packets, realized weighted coverage, disjoint employer/template and supported near-copy/time groups, and custodian-reviewed prospective precision. Freeze scopes for each eligible arm. | Adjudicated scorecard, calibration thresholds, eligible reference and challenger selection. Even scoring an unadapted reference needs this judge admission. [Development freeze and precision][freeze] |
| Independent final | Explicit producer admission of a disjoint final allocation and the durable prior study selecting the eligible comparator and named challenger. Verify scorer, model, group, weight, judgment and threshold pins and independent exposure clearance before opening outcomes. A sealed panel additionally requires R-ADJ-SEALED, an assigned sole run ID and separately assigned release and output terms. | Paired final gain and 95% interval, guardrail results and advancement, retention or inconclusive decision. [Final activation and metadata][freeze] |
| Historical filed diagnostic | Separate R-FILED-DEV for the Stage 5 validation projection, authenticated member pins, pair and phrase keys, native eligible 2022 codes from 2023–2025, copy strata, weighting and dependence coverage, scorer scope and permitted outputs. | New filed-code agreement scorecard. The Stage 4 documentary reconciliation remains the published historical evidence. Filed agreement cannot establish adjudicated coverage or advancement. [Filed request][filed-request] · [Stage 4 historical findings][history] |
| Linkage or public adjudicated output | R-ADJ-LINK for any linkage with its exact units and uncertainty, plus R-FILED-DEV for a joint filed view. R-ADJ-PUBLISH must authorize exact metrics and release for public adjudicated aggregates. | Linked estimates and external adjudicated scorecard where supported and permitted. [Operator contract][freeze] |

The two Plan 18 deferred items remain open on their own terms. The filed-code development scorecard still needs a verified Stage 4 run and permitted scores, denominators and dependence limits. The adjudicated development scorecard and comparator freeze still need the authorized Stage 4 sample and judgments, design and precision evidence, and a frozen eligible comparator or a measured finding that support or guardrails preclude one. [Plan 18 deferred items][deferred]

## Decision contract for resuming Stage 5 evidence

The owner approved **20 inputs**, **five displayed codes**, **exactly 30 referrals per 100 eligible cases**, a **3-percentage-point** useful gain, and at most **10% accepted-case error**. The workload tolerance is unset. Calibrate on approved development calibration groups, apply the thresholds to disjoint development estimation groups and replay them on disjoint final groups. Report deviations from exact workload caused by ties, discrete weights or transfer. Choose the eligible reference with highest end-to-end acceptable-leaf coverage, using ascending arm ID on ties. Measure matched reranking on identical ordered candidates and evaluate adapted endpoints against the shared frozen encoder using their own first-stage orders. [Stage 5 design][design] · [Operating point and freeze][freeze]

Before selection, the custodian must verify the prospective paired precision receipt. It must support an **80% baseline chance** that the lower paired 95% bound clears the 3-point margin if the true gain is **6 percentage points**. Record both discordance directions, effective cluster counts, design and weight assumptions, the evidence cutoff, workload attainability and reduced-support scenarios. The current evidence supplies no operational cases, effective cluster counts, calibrated thresholds or eligible comparator. [Precision requirements][freeze]

Use a common case universe for each contrast. Compute the primary absolute paired gain among all leaf-resolvable cases, with credit only when the five-code display contains an acceptable leaf. Keep referred and unscorable leaf-resolvable cases in the denominator as misses. Count displayed ancestor-only and insufficient cases toward accepted-case error. Report input, rank and action miss counts, both arms' realized workload and error, supported weighting and overlap strata, rare and unseen leaves, hierarchy error and permitted phase-specific latency when evidence clears. Advance the named challenger only when both guardrails pass and its paired 95% lower bound exceeds 3 points. Retain the reference if a guardrail fails or the interval lies wholly below the margin. An interval containing the margin yields an inconclusive result when both guardrails pass. Missing admission, eligible comparator or valid precision leaves the decision pending. [Decision and scorecard requirements][design]

The public evidence meets the reproducibility portion of Industry §§1–3, V2 and V5. The evidence inventory and runner record the gates for fitting and judging. The exact public reference and matched-list replays establish the versioned input universe, ordering, ties and blank-input behavior. The operational comparison, coverage, intervals, guardrails and deployment receipt remain pending. Any evaluated finalist requires a versioned record binding the actual model, code and manifest pins, NAICS edition and unique universe, ordering, action thresholds, ties, fallback and supported use. Activate each eligible purpose independently when its verified assignment and freeze arrive. [Industry requirements][industry] · [Run an admitted operation][activate]

[design]: ../industry-naics-shortlist-comparison.md
[industry]: ../industry/industry-spec.md#requirements
[config]: ../../config/naics_retrieval_2022.json
[shortlist-config]: ../../config/naics_shortlist_2022.json
[stage4-command]: ../../README.md#naics-2022-owner-text-retrieval-benchmark
[stage4]: labor-market-embeddings-stage-4-findings.md#public-codebook-and-references
[preflight]: ../industry/stage-5-shortlist-protocol.md#public-activation
[first]: ../../artifacts/stage-5-naics-shortlist/preflight/first/shortlist-preflight.json
[second]: ../../artifacts/stage-5-naics-shortlist/preflight/second/shortlist-preflight.json
[first-log]: ../../artifacts/stage-5-naics-shortlist/preflight/first/runtime.log
[second-log]: ../../artifacts/stage-5-naics-shortlist/preflight/second/runtime.log
[shortlist-tests]: ../../tests/retrieval/test_shortlist.py
[rerank-tests]: ../../tests/retrieval/test_rerank.py
[study-tests]: ../../tests/retrieval/test_shortlist_study.py
[runner-tests]: ../../tests/retrieval/test_shortlist_run.py
[adj-request]: ../industry/stage-4-benchmark-protocol.md#request-to-the-adjudication-producer-and-custodian
[filed-request]: ../industry/stage-4-benchmark-protocol.md#request-to-the-filed-data-producer
[activate]: ../industry/stage-5-shortlist-protocol.md#activation-of-an-admitted-operation
[freeze]: ../industry/stage-5-shortlist-protocol.md#verified-metadata-contract
[independent]: ../industry/stage-5-shortlist-protocol.md#private-producer-decisions
[sources]: labor-market-embeddings-stage-3-findings.md#retrieval-dispositions
[history]: labor-market-embeddings-stage-4-findings.md#historical-filed-code-reconciliation
[deferred]: ../deferred_items.md#18-industry-owner-text-retrieval-benchmark--2026-12-08
