# Synthetic 2022 NAICS scale findings

The approved stop rule fired after both replacement rounds for wave 1. The local snapshot is **partial**, with **2,486 admitted descriptions across 100 six-digit codes**. Wave 1 passed every frozen first-round quality gate. Two codes still failed the activity-diversity requirement after exhausting their repair budget, so waves 2–11 remained unopened. The held-out Census comparison is **clear**. Model fitting was out of scope.

## Opening-wave quality

The frozen manifest covers 1,012 six-digit codes across 20 sectors, with 25 slots per code and 25,300 slots overall. The Census index supplied 20,373 entries across 1,010 codes, of which 13,318 were eligible examples- or training-role entries. Definition-only grounding was allowed. Wave 1 included all 20 sectors and the 24 pilot codes, with new synthetic descriptions for every opening-wave code.

All 2,500 initial slots generated a response. The first screen retained 2,499 (99.96%), above the 2,000-row (80%) mechanical gate. The independent activity audit confirmed 2,309 of the 2,390 exact-labeled first-round rows, filling 92.36% of the opening-wave slots before replacements. The label-rate denominators below include all first-round reviewed outcomes, including broader or ambiguous labels and different-code labels. Both repairs preserved these metrics.

| Wave 1 format | Exact | Reviewed | Exact rate | Required rate |
| --- | ---: | ---: | ---: | ---: |
| Short activity phrase | 731 | 799 | 91.49% | 80% |
| Compact directory description | 881 | 900 | 97.89% | 80% |
| Owner-style description | 482 | 500 | 96.40% | 80% |
| Close-code description | 296 | 300 | 98.67% | 80% |
| **Overall** | **2,390** | **2,499** | **95.64%** | **90%** |

| Tranche | Attempted, generated and screened each | Eligible and primary-reviewed each | Secondary-reviewed | Initial agreement on paired reviews | Adjudications |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,499 | 400 | 396/400 (99.00%) | 4 |
| Replacement 1 | 175 | 174 | 77 | 74/77 (96.10%) | 3 |
| Replacement 2 | 33 | 33 | 21 | 21/21 (100.00%) | 0 |
| **Total** | **2,708** | **2,706** | **498** | **491/498 (98.59%)** | **7** |

The two replacements accounted for 208 retry attempts. Screening rejected one near-copy of an eligible Census reference and one same-code duplicate. All 2,706 mechanically eligible candidates had reconciled judgments, with 2,580 exact labels, 115 broader or ambiguous labels, and 11 different-code labels. No review remained pending. Admission required current mechanical eligibility, a reconciled exact label, and a confirmed activity. Normalized uniqueness and exact review lineage passed final validation.

## Activity diversity and remaining slots

The final audit cleared 98 of the 100 opened codes, including **13 independently verified, cited single-activity scope exceptions**. Those exceptions were for `112130`, `221113`, `221114`, `221115`, `311830`, `325193`, `424410`, `485510`, `486110`, `541213`, `551111`, `561613`, and `621492`.

- **312112, Bottled Water Manufacturing.** The audit found that the proposed naturally carbonated water activity overlapped with the general purification and bottling activity. The retained examples did not establish two distinct kinds of work or output.
- **561520, Tour Operators.** Both proposed activities assembled tours. The remaining distinction was the channel used to sell the tours, which did not establish different assembly work.
- **561510 and 561599, Travel Agencies and All Other Travel Arrangement and Reservation Services.** This was the only recurring label-confusion pair. The initial tranche contained eight distinct misses, and one new miss in replacement 1 kept the pair open. Replacement 2 supplied fresh exact-labeled and independently second-reviewed close-code evidence for the affected intended code, `561510`. The verified boundary was the agency’s role selling transportation on behalf of travel providers. The pair closed with no unresolved confusion.

The corpus retained all 25 slots for 96 opened codes, including the two with unresolved diversity. Four other codes account for the **14 opening-wave quota deficits**.

| Opened code | Short phrase | Compact description | Owner-style | Close-code | Total deficit |
| --- | ---: | ---: | ---: | ---: | ---: |
| `111160` | 1 | 0 | 0 | 0 | 1 |
| `522180` | 1 | 0 | 0 | 0 | 1 |
| `561510` | 0 | 3 | 1 | 0 | 4 |
| `721191` | 3 | 4 | 1 | 0 | 8 |
| **Opening-wave deficit** | **5** | **7** | **2** | **0** | **14** |
| **Admitted** | **795** | **893** | **498** | **300** | **2,486** |

Waves 2–11 account for another 912 codes and 22,800 unopened slots, bringing the full-target deficit to **22,814 slots**. The report records full inventory, quota slots, activity coverage and wave qualification as blocking gates. Of the 914 codes listed without cleared activity coverage, 912 were unopened and two exhausted the diversity repair budget.

## Runner settings and workload

The run used Codex collaboration, the `scale-v1` prompt revision and review seed `20221205`. The runner did not expose sampling settings. Design used three concurrent `gpt-6.2-astra` workers at high effort for the 76 new code designs and carried forward the 24 pilot designs. Generation used three concurrent `gpt-6.2-sol` workers at medium effort in each tranche. The initial primary review used three `gpt-6.2-astra` workers at high effort, each with 833 judgments. One `gpt-6.1-sol` worker at medium effort handled the secondary review and overlapped with the end of the primary pass. The repairs used two primary workers and one secondary worker at the same settings. Independent adjudication used a `gpt-6.2-astra` worker at high effort as needed. Three independent activity auditors used `gpt-6.2-astra` at high effort. Generation, primary review, secondary review, adjudication and activity audit used distinct actor IDs.

Blind reviewers had access to a deterministic text lookup over the full permitted codebook, with intended labels withheld. The secondary pass covered every eligible close-code candidate and one sampled non-close candidate per code per tranche when available. The exact-label rates and paired agreement describe model-assisted judgments on synthetic descriptions. The Census check measures exact and near-duplicate overlap with the two held-out groups.

| Measured phase | Opening first-round wall time | Projected wall time for unopened first rounds |
| --- | ---: | ---: |
| Generation | 5.46 min | 49.8 min |
| Primary review through lock | 8.19 min | 74.7 min |
| Both blind passes through lock, including primary | 11.90 min | 108.6 min |
| Adjudication | 1.35 min | 12.4 min |
| Activity audit | 3.84 min | 35.0 min |

Generation averaged 458 descriptions per wall-minute at three concurrent workers. Both blind passes averaged 244 judgments per wall-minute, including scheduling and lock time. At the same concurrency and per-code workload, scaling these measurements by 22,800 / 2,500 gives about **3.4 hours of first-round phase wall time** for the unopened waves, counting the combined review phase once. This scenario covers 912 generation batches, up to 22,800 primary judgments, up to 3,648 secondary judgments and 912 code-level activity audits. Design, screening, other between-stage overhead, replacement rounds and final comparison and reporting are beyond that projection. The observed interval from initial prepare through final qualification, including both replacement rounds, was 37.31 minutes.

## Held-out comparison and provenance

The isolated Census comparison used `naics_embedder.panels.index_roles.verify_role_leakage` at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. It returned counts for 4,042 validation entries and 3,013 test entries in each arm. The baseline included no synthetic candidates. The augmented arm added all 2,486 admitted descriptions.

| Arm | Validation exact | Validation near-duplicate | Test exact | Test near-duplicate |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 0 | 0 | 0 | 0 |
| Augmented | 0 | 0 | 0 | 0 |

| Input or artifact | SHA-256 |
| --- | --- |
| 2022 Census descriptions workbook | `6222c4d87dcf984970e0ff8a49862ed54b546b089d03956be3f285900cd3d66c` |
| 2022 Census index workbook | `6506b37b9546dd9cec1f8b79e0b38b68e547a5cce5fd6f8332d35024dbd6cd63` |
| Frozen index roles | `05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a` |
| Prepare receipt | `0f013224c58f57eb56b386ce678232185ae9aa48f991d6aa32e6afd3c0f98ed8` |
| Wave manifest | `baab91ca3dcfe053d6f40fefd58bd30f911a9fdcc14e1a13621711d37ce76195` |
| Candidate assembly | `771037f09b1aaf9d0ff96ebbb7e3e5f80266f3b6185909a7e786f32fe72596f1` |
| Assembly receipt | `91b3d986ba685134da4d1d3c15098f558187a4d7dda25e9692368fc2cc7c1dea` |
| Census comparison | `f4cca7ae388e159fb4a8d23fd6eb35bf9630539dbe0e4519aa16e52688f02e7f` |
| Corpus Parquet | `be724313796dfd0c934acbd93bf7270939046557f83620fa54f70ffc71dd7d8d` |
| Report JSON | `b4495be4be58b03bc64e3ab126a412e680918e5ed2f016f1c3115a8a5aa961b3` |
| Snapshot receipt | `a5f05ade258aa1681ced43bac0b3567f8c92dc1c5852fc7d77f6d84639246dfc` |

Local artifacts are under `artifacts/synthetic-naics/scale-2022/` in the main checkout. The versioned snapshot directory is `releases/437a5db8ff805fe1b473aecb8625703468804b336a6b8907ed6e10adcdcda2ae/` under that root. It contains `corpus.parquet`, `report.json` and `receipt.json`. Replay with identical inputs reproduced all three hashes.

- `operator/final-release-path.txt` points to the snapshot directory. `operator/final-validation.json` records aggregate integrity, comparison and timing results, along with all three qualification receipt digests.
- `qualifications/w001-r1-initial/`, `qualifications/w001-r2-repair/` and `qualifications/w001-r3-repair/` contain the immutable qualification summaries and receipts.
- `assemblies/771037f09b1aaf9d0ff96ebbb7e3e5f80266f3b6185909a7e786f32fe72596f1/` contains the frozen assembly. `operator/census-comparison-771037f09b1aaf9d0ff96ebbb7e3e5f80266f3b6185909a7e786f32fe72596f1.json` is the counts-only comparison receipt.

## Resumed run

The verified ice-contrast requalification cleared the opening gate for the resumed ledger on 2026-12-06. The original stop is recorded in the parent ledger. The resumed ledger retains the earlier attempts, the original first-round review denominators, and the chronological record of the stop and the later pass. It uses the revised selection for the two requalified codes. [Wave 1 requalification findings](synthetic-naics-2022-wave-1-requalification-findings.md#revised-packet-with-the-ice-manufacturing-contrast)

### Verified opening checkpoint

The resumed opening checkpoint admits **2,481 descriptions across 100 codes**. Across the parent and revised cohort, 2,758 attempts generated 2,758 descriptions. The mechanical screen retained 2,756, all of which received a reconciled model-assisted judgment. Reviewers assigned 2,630 exact labels, 115 broader or ambiguous labels, and 11 different-code labels. The secondary pass covered 506 descriptions, with 499 initial agreements and seven adjudications. The parent used 208 repair attempts. The separate requalification used 50 attempts and retained 45 descriptions.

| Code | Short phrase gaps | Compact description gaps | Owner-style gaps | Close-code gaps | Total gaps |
| --- | ---: | ---: | ---: | ---: | ---: |
| `111160` | 1 | 0 | 0 | 0 | 1 |
| `312112` | 4 | 0 | 0 | 0 | 4 |
| `522180` | 1 | 0 | 0 | 0 | 1 |
| `561510` | 0 | 3 | 1 | 0 | 4 |
| `561520` | 1 | 0 | 0 | 0 | 1 |
| `721191` | 3 | 4 | 1 | 0 | 8 |
| **Opening-wave gaps** | **10** | **7** | **2** | **0** | **19** |
| **Opening-wave admissions** | **790** | **893** | **498** | **300** | **2,481** |

The resumed opening checkpoint is partial. The 19 gaps are within the opening wave, and the remaining waves account for 22,800 target slots. The isolated Census comparison was clear on 4,042 validation and 3,013 test entries per arm, with zero exact or near-duplicate matches. The checkpoint replay reproduced the corpus, report, and receipt byte for byte. Per-code and per-format quotas, normalized uniqueness, and exact review and activity lineage passed verification. Model fitting is out of scope.

| Opening checkpoint evidence | SHA-256 |
| --- | --- |
| Parent stop receipt | `5babc6691f1e9ce2eb98dd8620debb8b6152d214fa785b06f4326f4779731bfc` |
| Passing requalification receipt | `0733539d9e0ee58181dbee48ce3b76e72af7d0b938c6ddeedd959826cfa84eee` |
| Resume binding | `a40c576bc8cf0ee937659e834534abbcf35801478315be083f7de3169a8adb93` |
| Assembly receipt | `ccb27412cbf15eea14f8f0a559aab818b04a7a6d3de6048d402b3f8ae3366f8e` |
| Counts-only Census comparison | `7fd84d99f80f7adc28dad95cd59120f2e1b9367c5c3f04f066cbf20737479406` |
| Corpus Parquet | `2814838662d2b390b08804886220d49ef03eb25152c16f98a612cfa093fbe6ff` |
| Report JSON | `768243f0bd9c2a2f55755a3b934c262dc29ca34ca0cc17894717d6a425135086` |
| Snapshot receipt | `fa38e02927998e1604b44bbb21106ab09ebf7e34f60521367e413a8b99f58ced` |

The opening checkpoint is `releases/6b112b01b589b3075b5efeeeb7bea8413d8f61084025b82014f1cb476b18a456/` under `artifacts/synthetic-naics/scale-2022-resume-wave-2/` in the main checkout. The verified binding and dispatcher opened wave 2 with 100 code batches and 2,500 quota slots. The request receipt is `requests/w002-r1-initial/receipt.json` and has SHA-256 `95069dd6eaa3acae86f384873757c9a61270c467377a5be212266546d065d727`.

### Wave 2 first-round quality

All 2,500 requests returned a description. The combined screen retained **2,492 (99.68%)**. It rejected seven exact copies and one near copy of eligible Census references. No wave 2 row triggered a cross-code quarantine. All 2,492 eligible descriptions received a primary judgment. The secondary pass covered 299 close-code descriptions and 100 non-close descriptions sampled across the opened codes. The two reviewers initially agreed on 397 of 399 paired judgments (99.50%). Independent adjudication resolved both disagreements.

| Wave 2 format | Exact | Reviewed | Exact rate | Required rate |
| --- | ---: | ---: | ---: | ---: |
| Short activity phrase | 756 | 798 | 94.74% | 80% |
| Compact directory description | 892 | 897 | 99.44% | 80% |
| Owner-style description | 491 | 498 | 98.59% | 80% |
| Close-code description | 299 | 299 | 100.00% | 80% |
| **Overall** | **2,438** | **2,492** | **97.83%** | **90%** |

The reviewed denominator includes 52 broader or ambiguous judgments and two different-code judgments. The two different-code outcomes involved `111333` assigned to `111419` and `326291` assigned to `339991`. Neither pair recurred in this tranche. The rates describe the reconciled model-assisted labels on mechanically eligible synthetic descriptions. Admission also requires a confirmed activity and current mechanical eligibility.

The elapsed time from publication of the initial request receipt to the last response write was 330.3 seconds. The combined screen took 8.1 seconds after receipt-bound ingestion. Generation used three Codex collaboration workers with dispatch settings `gpt-6.2-sol` at medium effort. Three primary reviewers used `gpt-6.2-astra` at high effort. The independent secondary reviewer used `gpt-6.1-sol` at medium effort, and an independent adjudicator used `gpt-6.2-astra` at high effort. The runtime did not expose sampling settings.

| Wave 2 first-round evidence | SHA-256 |
| --- | --- |
| Request receipt | `95069dd6eaa3acae86f384873757c9a61270c467377a5be212266546d065d727` |
| Screen receipt | `9f8d7087b801fc215cdde2f18f12cc89cde3e664d1c036e36d3c802a45229b2a` |
| Locked primary receipt | `3e797bbb8eed8061c053ee954ccac7430b9c40eabfc3cb34b64a3955c6f4c072` |
| Locked secondary receipt | `349d8ac305717fd0cad8798f23bc0ac778128d2a7593d6c2f0069ec71db07378` |
| Reconciled labels receipt | `7dbf7616a3361e025c2b94dba93e8714d415b316c1dc5f1e3e24f3437f6d9e33` |

### Wave 2 repairs and checkpoint

| Tranche | Attempted and generated | Mechanically eligible and primary-reviewed | Exact labels | Secondary-reviewed | Initial agreements | Adjudications |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,492 | 2,438 | 399 | 397 | 2 |
| Replacement 1 | 106 | 102 | 100 | 54 | 53 | 1 |
| Replacement 2 | 13 | 8 | 8 | 5 | 5 | 0 |
| **Wave 2** | **2,619** | **2,602** | **2,546** | **458** | **455** | **3** |

An independent activity audit confirmed 2,388 first-round descriptions and rejected 50 exact-labeled rows that lacked the assigned activity detail. Twenty-one codes met cited scope exceptions. Biomass power generation (`221117`) and intercity express delivery (`492110`) needed diversity repair. The first replacement round confirmed all 100 new exact-labeled rows. It established both on-site conversion of food waste to biogas for power and direct firing of woody biomass for `221117`. The second round confirmed all eight eligible replacements. The selected `492110` description identifies separate road-only document runs and air-and-ground merchandise express. This establishes distinct transport work and clears the diversity gate. No new recurring confusion pair opened. The opening-wave `561510`–`561599` resolution remained in effect.

Wave 2 passed after both replacement rounds. The local checkpoint admits **4,976 descriptions across 200 codes**, including 2,495 from wave 2. Wave 2 retains five gaps for `522299`, comprising two compact descriptions, two owner-style descriptions, and one close-code description. The original 19 opening-wave gaps carry forward. No active prior row was deactivated during wave 2 screening. The unopened waves at this checkpoint account for 20,300 slots. Across the opening history, requalification, and wave 2, 5,377 requests produced 5,377 descriptions. Screening retained 5,358, all with reconciled judgments. There were 5,176 exact labels, 168 broader or ambiguous judgments, 14 different-code judgments, 964 secondary judgments, and 10 independent adjudications.

The checkpoint status is **partial**. The isolated Census comparison returned an **issue**. The baseline had zero matches. The augmented arm had two exact validation matches and zero near-duplicate matches. Both arms had zero test matches. Coverage was 4,042 validation entries and 3,013 test entries per arm. The comparison returned counts and digests. The checkpoint records the comparison under the corpus completion gate. The qualification evidence governs the subsequent wave dispatch.

| Wave 2 checkpoint evidence | SHA-256 |
| --- | --- |
| Final wave 2 qualification receipt | `e22a7917563d6fb28ae8389a0efdcaacc32ef860d33202fa25a9cd8376408d68` |
| Assembly receipt | `39b9caaf5bc78e085646a234fbe312e4a10094ae6cdcdfe1c787257e779c81e5` |
| Counts-only Census comparison | `d3d93739d7fda12c6955ce980324315183c275e29e6db1b72fae8ea07e86c333` |
| Corpus Parquet | `c256984dba2e482dc5bcde90b9c082bb16c6eb76572b03cb75350d7c6f20a4b2` |
| Report JSON | `5f81f4f922fde2bcad623e8f3faafffb7a9b42cfe7d754c1415dc229d6abb853` |
| Snapshot receipt | `67d04c9f21eaa58353fe1914723d5b0bfc484d65538119edcc311fc88ab53977` |

The checkpoint is `releases/022d53cbbd35ee9717c9b8d137c300e0d44ce77eb151f8777b6d07f33f9872f0/` under the bound resume root. The corpus, report, and receipt reproduced byte for byte on replay. Model fitting is out of scope.

### Wave 3 first-round quality

All 2,500 initial requests returned descriptions and passed the combined mechanical screen. The screen preserved every previously active row. Primary reviewers classified all 2,500 eligible descriptions. The independent secondary review covered 400 rows, with 396 initial agreements and four independently adjudicated disagreements.

| Wave 3 format | Exact | Reviewed | Exact rate | Required rate |
| --- | ---: | ---: | ---: | ---: |
| Short activity phrase | 733 | 800 | 91.63% | 80% |
| Compact directory description | 891 | 900 | 99.00% | 80% |
| Owner-style description | 491 | 500 | 98.20% | 80% |
| Close-code description | 298 | 300 | 99.33% | 80% |
| **Overall** | **2,413** | **2,500** | **96.52%** | **90%** |

The reviewed denominator includes 85 broader or ambiguous judgments and two different-code judgments. The two misses were `423390` assigned to `423310` and `423440` assigned to `423620`. Neither pair recurred. The activity audit confirmed 2,333 first-round descriptions and rejected 80 exact-labeled rows whose text lacked the assigned work or a required close-code distinction. Auditors supported ten cited single-activity exceptions.

The first-round qualification required repairs for `481212` and `561320`. The plan's `481212` exception covered nonscheduled aircraft freight, while the eligible Census index also lists spacecraft freight. The plan's `561320` exception covered temporary labor supplied by an employing agency, while eligible index entries also list intermediary staffing platforms and outplacement consulting. Auditors retained the supported activity judgments within each frozen plan and declined both exceptions.

The initial generation phase took 347.4 seconds from request receipt publication to the last response-file write. Two worker-side edits to drafts for `513120` and `541219` landed after ingestion started. The screen and both blind passes used the descriptions bound to the immutable response receipts. The secondary review file used a different key for its item rationale. The controller mapped that field name before locking the pass and preserved the original assignments, rationales and submission bytes.

### Wave 3 repairs and approved stop

| Tranche | Attempted and generated | Mechanically eligible and primary-reviewed | Exact labels | Secondary-reviewed | Initial agreements | Adjudications |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,500 | 2,413 | 400 | 396 | 4 |
| Replacement 1 | 141 | 141 | 136 | 67 | 66 | 1 |
| Replacement 2 | 38 | 38 | 37 | 17 | 17 | 0 |
| **Wave 3** | **2,679** | **2,679** | **2,586** | **484** | **479** | **5** |

The first replacement audit confirmed 126 new rows. The second confirmed 36. Both rounds preserved the initial rate denominators and all earlier active rows. The 179 replacements ran within the five-attempt per-code per-round limit. Generation used three independent Codex collaboration dispatches per tranche with `gpt-6.2-sol` at medium effort. Primary review, adjudication, and activity audit used distinct `gpt-6.2-astra` high-effort dispatches. Secondary review used independent `gpt-6.1-sol` medium-effort dispatches.

**Wave 3 stopped after the second replacement round.** Both `481212` and `561320` exhausted their repair budgets with unsupported single-activity exceptions. The `481212` repairs supported nonscheduled aircraft freight. The eligible index also covers spacecraft freight (Index row 15036). The `561320` repairs supported temporary labor supplied by the workers' employer. The eligible index also includes intermediary online staffing and outplacement consulting (rows 17419 and 17420). The frozen activities in each code covered a single operating model. Both codes filled their 25 quota slots with rows that met the individual admission requirements. The code-level diversity gate still failed. All first-round numerical gates cleared, and the previously resolved `561510`–`561599` pair stayed resolved. The manifest's waves 4–11 remain unopened.

The final selection retains 45 independently supported single-activity exceptions. Wave 1 has 14, comprising the 13 original exceptions and the approved tour-assembly exception for `561520`. Wave 2 has 21 (`111310`, `111331`, `111333`, `221111`, `221116`, `221118`, `325315`, `326160`, `326212`, `445131`, `445132`, `445250`, `486990`, `488111`, `512132`, `522210`, `522291`, `531312`, `531320`, `541830`, `711211`). Wave 3 has 10 (`111930`, `111991`, `237210`, `445292`, `455110`, `481112`, `482112`, `483111`, `532112`, `722410`).

### Final local snapshot and comparison

The resumed run ends with **7,470 admitted descriptions across 300 codes**. Across the historical opening wave, the separate 50-row requalification, and waves 2 and 3, all 8,056 requests produced a description, including 506 attempts from the original replacement budgets. The mechanical screen retained 8,037, all with reconciled judgments. It excluded 19. The resolved review totals are 7,762 exact, 259 broader or ambiguous, and 16 different-code judgments. Secondary reviewers issued 1,448 judgments, with 1,433 initial agreements and 15 independent adjudications. The reviewed rates reflect model-assisted 2022 NAICS classification on these mechanically eligible descriptions.

| Opened wave | Short phrase | Compact description | Owner-style | Close-code | Admitted | Open gaps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Revised opening wave | 790 | 893 | 498 | 300 | 2,481 | 19 |
| Wave 2 | 800 | 898 | 498 | 299 | 2,495 | 5 |
| Wave 3 | 799 | 896 | 500 | 299 | 2,494 | 6 |
| **Total** | **2,389** | **2,687** | **1,496** | **898** | **7,470** | **30** |

The 19 opening-wave shortages and five `522299` shortages remain as listed above. The wave 3 shortages are one short phrase (`423390`), one close-code description (`541219`), and four compact descriptions (`561421` one, `611630` one, and `621410` two). The unopened 712 codes account for another 17,800 quota slots, so the full report records 17,830 remaining targets. If those waves open in a later run, their initial passes would contain 17,800 requests and up to 2,848 secondary judgments under the same review policy, in addition to repairs and activity review.

The final corpus status is **partial** and the Census comparison status is **issue**. The final isolated run compared 4,042 validation and 3,013 test entries per arm. The baseline returned zero exact matches and zero near duplicates. The augmented arm returned two exact validation matches, zero validation near duplicates, and zero test matches. The isolated process ran the pinned upstream method against digest-verified inputs and exported counts and digests. Model fitting remains out of scope.

| Final evidence | SHA-256 |
| --- | --- |
| Wave 3 initial qualification receipt | `dfdc7f162fe5af402293b3ad60a5687a545ab8f15b049fbccfffefa14d40a487` |
| Wave 3 first replacement qualification receipt | `c5d4912159e8150f6d8588780f84e5f431a7c63cd509f2deb43989bbb9627f14` |
| Wave 3 stop receipt | `9d462534f382283e5c31614b753bbe180fc5bc3c0dda703b47dd535d98a7ebb5` |
| Final assembly receipt | `63269210343722ef36cf080244d9c4f687a7f3d12a424ab1d079b06ff7bb67da` |
| Final counts-only Census comparison | `d90770539c857d1eb29975061a8036b108dd40c75736c8e5c309b1c455deaceb` |
| Corpus Parquet | `9a4fc3509e5f5804e63f82b17fa19faff8df3eff5eb985d76c38103282e0131c` |
| Report JSON | `43e9637fc309e63eb9d99af3f70c9f1368221075fe8d1d0d1b16f35f057d5a9c` |
| Snapshot receipt | `23fbfc827a71a0da0c71a19add2f9c4fa500b547a5219edec98f5a8640d086cb` |

The final snapshot directory is `releases/ac8bde1c1b1f9990ffa59040b71aab3e0fd9525ca212e4e44a8dbbc72bb03483/` under `artifacts/synthetic-naics/scale-2022-resume-wave-2/`. The final comparison is `operator/comparison-final-wave-3.json`. Report replay with the same comparison receipt reproduced the corpus, report and receipt byte for byte. Independent verification checked normalized uniqueness, exact review and activity lineage, code and format totals, and the complete set of quota gaps. The stopped parent, historical held child, and passing child together retained all 1,417 file hashes checked before the resume. The repository suite passed 392 tests using the locked environment, and `git diff --check` passed.

## Wave 3 requalification

The independent design audit approved two activities and three close-code distinctions for each target. The bounded cohort used 25 requests per code, with eight short phrases, nine compact descriptions, five owner-style descriptions and three close-code descriptions. It generated all 50 responses. All 50 passed mechanical screening, received exact blind labels and passed the independent activity audit. The two blind passes agreed on all eight independently reviewed rows. There were no adjudications, top-ups or additional ordinary repair rounds.

| Code | Selected activities | Fresh admitted |
| --- | --- | ---: |
| `481212` | 13 aircraft cargo charters and 12 spacecraft freight descriptions | 25 |
| `561320` | 13 temporary worker supply and 12 employer-sponsored outplacement descriptions | 25 |

The stopped comparison replayed byte for byte with two exact validation hits in the augmented arm. The bounded isolated pass excluded two synthetic rows from the new proposal. The final comparison covered 4,042 validation and 3,013 test queries in each arm and returned zero exact and near-duplicate hits in both roles in both arms. The audit retained aggregate counts and artifact digests. The ordinary surviving selection preserves every required activity and the resolved recurring confusion witness.

The passing continuation is local and partial, with 7,468 admissions across 300 codes. That leaves 32 quota gaps across the first three waves and 17,800 slots for waves 4–11. Model fitting was out of scope. The closed wave 3 histories and first-round denominators remain in the original run roots.

| Requalification evidence | SHA-256 |
| --- | --- |
| Cohort request receipt | `5025099fef0faf4c699436a4724090fac8c06e39b2704d1420b97bb7d0f375bd` |
| Counts-only remediation | `00035019b9dab41644cfcb6954e88f954a4c11a00b0dd8178dba5de14689f8f1` |
| Final counts-only comparison | `e70a5b3590d510ee370e7660228d6f9658b4419eda9a8c09fd668c107953bd49` |
| Final assembly receipt | `4954d1e7cd549d275b015b041312f0b0af5ced96531e1c35d8b04342046650a1` |
| Corpus Parquet | `a11d47d681db04cedf34f7d63539e60123958b75faca8d4e9b1183e43454e49d` |
| Report JSON | `e4e91d6f0bee12670c024523aea79c43950ef2a3e1351f9721781a72778c2a01` |
| Qualification receipt | `3c434aea0131a1374c0ed61d48791ce8ecd271c5ddc83a6ced4db40a8cd639c7` |

The continuation root is `artifacts/synthetic-naics/scale-2022-wave3-requalification/` in the main checkout. The assembly ID is `c10d4c800c0505e8230b8236c6b026053db0dfbf0f9195e0ccdc154442086b3e`. The qualification directory is `cohort/requalifications/6c88ba9451010a68abae85cd5eb9160c3553d2e31bc201b73c703b343a290c32/`.

The standard resume command rebuilt the corpus, report and qualification receipt byte for byte. Independent readback verified normalized uniqueness, the exact judgment and activity lineage of all 7,468 admissions, the 32 quota gaps, all 3,436 historical files and four source files. The complete locked test suite passed 401 tests, and `git diff --check` passed before dispatch.

The standard request command consumed the verified qualification and opened wave 4. The request receipt at `dispatch/requests/w004-r1-initial/receipt.json` has SHA-256 `a977228e9c1ffa7af20906c668478051382e23a0710f2fdb76493cd43f1a15b4`. Readback verified 100 batches, 2,500 initial slots and all 102 request files in the frozen manifest order. The wave 4 checkpoint is at request export. [Plan 6](plans/completed/6-synthetic-naics-2022-wave-3-requalification.md)

## Wave 4 qualification

Wave 4 completed all three allowed tranches and stopped on the code-level activity gate for `561450` (Credit Bureaus). The frozen design covers compiling credit and employment histories and furnishing reports. The eligible 2022 NAICS index also lists credit rating services at row 17494. The independent audit declined the single-activity exception in each tranche. Both replacement rounds retained the original design and supplied additional credit-reporting descriptions. The stop requires a targeted design and requalification decision before wave 5 can open.

| Tranche | Attempted and generated | Mechanically eligible and primary-reviewed | Exact labels | Secondary-reviewed | Initial agreements | Adjudications |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,497 | 2,462 | 400 | 395 | 5 |
| Replacement 1 | 100 | 99 | 92 | 52 | 52 | 0 |
| Replacement 2 | 26 | 26 | 26 | 9 | 9 | 0 |
| **Wave 4** | **2,626** | **2,622** | **2,580** | **461** | **456** | **5** |

The first-round mechanical yield was 99.88% against the 80% floor. Blind exact-label accuracy was 98.60% overall against the 90% floor. Each format cleared its 80% floor. Short phrases scored 777/797, compact descriptions 896/900, owner-style descriptions 492/500, and close-code descriptions 297/300. The first-round denominator stayed fixed during repairs. The reviewed rates reflect model-assisted classification on mechanically eligible synthetic descriptions.

The first activity audit confirmed 2,375 descriptions and supported 14 single-activity exceptions. The first replacement audit confirmed 89 new exact rows, and the final audit confirmed 25. The recurring-confusion check retained one resolved historical pair. There were 44 empty slots through wave 4 before the isolated Census exclusion.

Generation used separate `gpt-6.2-sol` medium-effort collaboration workers. Primary review, resolution and activity audit used distinct `gpt-6.2-astra` high-effort workers. Secondary review used an independent `gpt-6.2-sol` high-effort worker. The bounded repair change passed independent spec and code review, a focused replay of both repair rounds, and the full repository suite (401 tests). Repair receipts preserve the initial request and bind each new tranche to the preceding screen and locked review.

| Qualification evidence | SHA-256 |
| --- | --- |
| Wave 4 initial qualification | `e440b411c5b27763b820d1ea1975f1a8154ff535513688566a249ad289eb6a62` |
| Wave 4 first replacement qualification | `87abeb164ef73c7edbf8322d06829693cb61b0a9bfbe5ab860724650222d5668` |
| Wave 4 stop qualification | `6bc04a6d38eebc1632ca3069d66c890c07591fdaed4bad0c0d5680cd7de818e4` |

### Held cumulative snapshot and Census comparison

The isolated exclusion reduced the 9,956-row proposal by two synthetic rows contributing exact validation matches. The held partial snapshot contains 9,954 rows across 400 codes. Waves 1–3 contribute all 7,468 previously admitted rows. Wave 4 contributes 2,486 rows, with 797 short phrases, 899 compact descriptions, 491 owner-style descriptions and 299 close-code descriptions. There are 46 quota gaps among the opened codes and 15,300 slots in unopened waves 5–11.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 1 |
| Augmented | Test | 3,013 | 0 | 0 |

The comparison status is `issue`. The outstanding near duplicate and the unresolved `561450` activity gate both hold the cumulative snapshot. Wave 5 remains unopened. Model fitting remains out of scope.

| Cumulative evidence | SHA-256 |
| --- | --- |
| Held checkpoint receipt | `e1afc4feb3b7f4715f1a5e6cc18f60ca32d238e42bf1d5400f060ebf21da06ac` |
| Counts-only Census comparison | `f2e6f7e897f140981f9402f1b46e4e682601c0bcefb96d35bc75a060ce0f6228` |
| Counts-only exclusion | `a748ca5cbdd5536750b094380e2fe6e26f475d2fca61a7bf6f070c0170c10fcc` |
| Corpus Parquet | `9d57aa2238a901ec6e3cd66a1b91c9d3389de9cd400b8954bb9f113d3feb53a1` |
| Report JSON | `43196ca91529f0f1c095190063e82fd00f3511d24defa84acf74404f70522ddb` |

The snapshot is under `operator/wave-4/cumulative/e1afc4feb3b7f4715f1a5e6cc18f60ca32d238e42bf1d5400f060ebf21da06ac/` in the Plan 6 continuation root.

A separate invocation rebuilt the isolated exclusion, comparison, corpus, report and receipt. Replay required the recorded receipt digest and verified every published file byte for byte.

Independent readback verified normalized uniqueness, exact review and activity lineage for all 9,954 rows, and exact preservation of all columns of the prior 7,468 rows. The report at `operator/wave-4/validation_report.md` also reconciles each opened code and format against the frozen quota slots and records the counts-only comparison.

## Wave 4 requalification

Plan 7 renewed the `561450` cohort after the frozen wave 4 stop. The eligible 2022 Index grounds credit rating services at row 17494. The independent design audit distinguished compiling and furnishing credit histories from evaluating creditworthiness and issuing a rating as the principal service. It approved three close-code contrasts and bound the 25 fresh requests to the frozen reference projection.

| Format | Attempted | Mechanically eligible | Exact blind label | Activity confirmed and admitted |
| --- | ---: | ---: | ---: | ---: |
| Short phrase | 8 | 8 | 8 | 5 |
| Compact description | 9 | 9 | 9 | 9 |
| Owner style | 5 | 5 | 5 | 5 |
| Close code | 3 | 3 | 3 | 3 |
| **Total** | **25** | **25** | **25** | **22** |

All 25 requests generated a response. All four independent secondary judgments agreed with the primary pass, including all three close-code rows and one seeded non-close row. The independent activity audit retained 12 credit-history reporting and 10 credit-rating descriptions. All 22 survived Census exclusion, and the previously resolved confusion pair retained its second-reviewed witness. Accuracy here is agreement with the intended code under model-assisted blind classification and independent activity review.

The isolated historical comparison reproduced the held augmented validation near-duplicate count of one. The pinned exact and near match rules excluded one synthetic row from the proposed assembly. Counts refer to held-out queries with hits, with the number of synthetic removals measured separately. Independent replay reproduced the exclusion and survivor bytes. The final standard comparison used the fixed incumbent and its union with all surviving synthetic descriptions.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The final local corpus is partial with 9,950 descriptions across 400 codes in waves 1–4. It preserves all 7,468 wave 1–3 admissions and leaves 50 quota gaps among the 10,000 opened slots. The format totals are 3,180 short phrases, 3,586 compact descriptions, 1,987 owner-style descriptions and 1,197 close-code descriptions. Model fitting is out of scope.

The continuation root is `artifacts/synthetic-naics/scale-2022-wave4-requalification/`. A fresh process reproduced the complete qualification checkpoint and the independent data QA verified the six artifact digests, exact and activity lineage, normalized uniqueness, quota gaps, and Census role totals. Its report is `operator/validation_report.md` in the continuation root.

| Evidence | SHA-256 |
| --- | --- |
| Fixed cohort request | `06c1d70f75bfb6c1ec339d8d3127ccef09837a1b8dad7d012fb15bbc223e9bc3` |
| Cohort qualification | `b96712dcb091f2c9fbfcca7bd5c38df82643e4dbc543a58e998c41296c67fba0` |
| Final checkpoint receipt | `4b061639e3fc3974d9c4110e955d4e6d8cd262120800681a75ea094071aab722` |
| Independent replay binding | `242e7ef5d0b24561a9a300b2123eb562f925f5ed9d6ed39be0a5b352bd8838c1` |
| Counts-only Census exclusion | `cc2d0fb0d82c42baff56dcb9b91e187c95ae1de7282c9fc5bdd195af534cc63f` |
| Counts-only Census comparison | `16a1c32ed7599ada551d9c443fcd609f754a375b6af23b8ea023d5ab942e0fa0` |
| Corpus Parquet | `66350878c576c7bbe104c6eee34fd1940493baff0e985b08cf586809d1ce55f8` |
| Report JSON | `5707fdd43d75b3f1dad6af2f58247bde1fcf34aa867e27908cab52185e78445a` |

The standard dispatcher verified the pass and its replay, then opened wave 5 in manifest order with 100 initial batches and 2,500 request slots. The wave 5 request receipt SHA-256 is `12276e6942e74e546d87a3cae87e29a7fdabf7b04913318eea4789d32f8561c6`. It is stored at `dispatch/requests/w005-r1-initial/receipt.json` in the continuation root. Initial request export is the Plan 7 endpoint. The final repository suite passed 426 tests. [Plan 7](plans/completed/7-synthetic-naics-2022-wave-4-requalification.md)

## Wave 5 qualification

### Initial generation and mechanical screening

Wave 5 consumed the original 100 request packets in the Plan 7 continuation root. The verified dispatcher matched the original request receipt, reloaded all 10,757 earlier attempts, and carried forward 9,950 admitted rows and the four historical first-round rate records. It limits replacements to the two scheduled rounds after a verified `needs_repair` qualification and retains the original wave's repair targets if an earlier code develops a semantic deficit. The continuation gate passed independent review and 429 repository tests, including the pinned Census verifier fixture.

| Format | Attempted | Generated | Mechanically eligible |
| --- | ---: | ---: | ---: |
| Short phrase | 800 | 800 | 798 |
| Compact description | 900 | 900 | 900 |
| Owner style | 500 | 500 | 500 |
| Close code | 300 | 300 | 300 |
| **Total** | **2,500** | **2,500** | **2,498** |

Mechanical yield was 99.92% against an 80% floor. The eligible-reference screen rejected one exact copy and one near copy. All 9,950 earlier admissions remained active. Separate GPT-6 Codex workers produced and checked 1,250 responses each. The runner recorded inherited model routing and effort, with the exact settings unavailable. The response files contain zero generation errors and zero within-wave duplicates under mechanical text normalization. The first-to-last response-file write interval was 300.155 seconds. Ingest receipts spanned 2.594 seconds, followed by 18.397 seconds to publication of the mechanical screen. These intervals come from artifact modification times.

| Wave 5 initial evidence | SHA-256 |
| --- | --- |
| Original request receipt | `12276e6942e74e546d87a3cae87e29a7fdabf7b04913318eea4789d32f8561c6` |
| Sealed generation manifest | `880fbb7a10c2027470fe340955b9a1d6098989acbefd6368bc82135ef988e05a` |
| Mechanical screen | `42abf8ab75c5b058c884f6af4f72dd581b2f576e264e99f52283b7207e521931` |
| Primary blind packet | `07d1e2510d076cc0269f14a2eee0bc0170ab3e707e7bd8318206ad99cbd050da` |
| Independent secondary blind packet | `bec22c14f7ecc1ec755c82b91a68fd623b89f2eb2b9b4a764ee894b6ffbae993` |

### Initial blind label review

Two primary reviewers classified all 2,498 eligible descriptions. The independent secondary pass classified 400 descriptions, including all 300 close-code rows. The passes agreed on 395 of those 400 descriptions (98.75%). A separate reviewer adjudicated the five disagreements. The reconciled results were 2,424 exact assignments, 71 broader or ambiguous assignments, and three different-code assignments.

| Format | Reviewed | Exact labels | Exact rate |
| --- | ---: | ---: | ---: |
| Short phrase | 798 | 742 | 92.98% |
| Compact description | 900 | 894 | 99.33% |
| Owner style | 500 | 494 | 98.80% |
| Close code | 300 | 294 | 98.00% |
| **Total** | **2,498** | **2,424** | **97.04%** |

The reconciled rates clear the 90% overall and 80% per-format floors. Exact rates measure agreement with the intended code under model-assisted blind classification. Activity confirmation and the separate Census comparison apply to candidate admission.

| Wave 5 initial review evidence | SHA-256 |
| --- | --- |
| Locked primary judgments | `f1ad5ecdce033fe881d4b2fee50a450278f3759ba3b4ca82001322d6225f893e` |
| Locked secondary judgments | `e7433f6e03858fca14b9f8e98622873df8b84f55cec8bb06f3f67cc32755e991` |
| Disagreement packet | `af71ac65e069f4da10077d2a5427a923509a2f78a550af240a4a79e9cf005738` |
| Reconciled labels | `eeb7ee43bb6d78cc8764870d7db982c61fb6b7c1bda2b924345bbd2bc62eaa9f` |

### Initial activity audit and first replacement request

Independent auditors evaluated all 2,424 exact labels for the activity assigned to the request. They confirmed 2,299 descriptions, rejected 125, and supported nine source-grounded single-activity exceptions. Twenty-eight codes lacked two substantively distinct activity families. The audit found zero open recurring confusion pairs. The initial qualification recorded `needs_repair` and 251 quota gaps across opened waves, including 50 inherited gaps.

The first bounded replacement round binds to that qualification and requests 185 descriptions across 87 batches, with 28 diversity repairs and 157 quota replacements. The initial rate denominators remain fixed.

| Wave 5 initial qualification and replacement evidence | SHA-256 |
| --- | --- |
| Initial qualification | `2dc72fc947845e82c70f86f73fe7bfa9a4292a2a89165a8c989a68910af937c8` |
| First replacement request | `7f626c4fb5f942e75885ecc65b7d00b3d5a95b6b30922f3a673b65b4c244f00c` |

### First replacement results and final bounded request

The first replacement round generated 185 responses and all passed mechanical screening. The primary pass covered 185 rows and the secondary pass covered 94. The passes agreed on 89 of the 94 overlapping judgments, and five required independent adjudication. The reconciled results were 178 exact labels, six broader or ambiguous labels, and one different-code label.

The activity re-audit confirmed 161 new rows and rejected 17. The same 28 diversity gaps remained, the nine scope exceptions continued to hold, and there were zero open recurring confusion pairs. The qualification recorded `needs_repair` with 98 quota gaps across opened waves. The final bounded replacement request contains 62 slots in 45 batches, including 28 diversity repairs and 34 quota replacements.

| First replacement and final bounded request evidence | SHA-256 |
| --- | --- |
| First replacement generation manifest | `345d46b18afc75231a21b61a367ce646ae0b04495a07c1a8bc318a44cb405b87` |
| First replacement screen | `ad3156b70612b492031057672473fbd5ca916c0cbfde39b025819c1314c8fb97` |
| First replacement labels | `22ad3c6f59cf8eafd42352ceac50ac5ccceef89e21ed0129090e4d4eafd1c62b` |
| First replacement qualification | `d64a65ea268910acf50f7e9829d285c4e7aad69d5cccf3190f97d840e40e0274` |
| Final replacement request | `a2cedffa090ccf562411a8df347a79b51b82f4563d28d7dbcbda951578e0ce06` |

### Final replacement results and approved stop

All 62 final replacements generated descriptions and passed mechanical screening. The primary pass covered 62 rows and the secondary pass covered 48. The passes agreed on 47 overlapping judgments, and one required independent adjudication. The reconciled results were 60 exact and two broader or ambiguous labels. The activity re-audit confirmed 52 new rows and rejected eight.

Across all three rounds, wave 5 generated 2,747 descriptions. Mechanical screening admitted 2,745 to review. The reconciled outcomes were 2,662 exact, 79 broader or ambiguous, and four different-code labels. The last activity decisions confirm 2,512 descriptions, including alternatives for the same quota slots. The nine wave 5 scope exceptions remained supported.

The final qualification recorded `stop` after both allowed replacement rounds. The 28 unresolved codes were `111130`, `111199`, `111320`, `111334`, `423690`, `423710`, `423720`, `423730`, `423740`, `423810`, `423820`, `441222`, `441227`, `459410`, `459910`, `485111`, `485119`, `517121`, `524128`, `524130`, `524210`, `532412`, `532420`, `532490`, `533110`, `622210`, `713950`, and `812331`.

The same 28 codes failed the substantive diversity requirement in each qualification. Individual rows often supported an assigned activity, while the combined descriptions still showed variations in products, settings, destinations, or process steps within one underlying activity. Examples include wholesale product assortments for `423710` and different inpatient populations within the psychiatric hospital function for `622210`. All first-round rate records passed and the audit recorded zero open recurring confusion pairs. The terminal qualification reports 67 quota gaps across opened waves. Wave 6 remains closed.

| Final replacement evidence | SHA-256 |
| --- | --- |
| Final generation manifest | `1e217a2bb4e1079dc5c870738b77629186f0bfa797f4e0b2f2f3c93ace82040c` |
| Final mechanical screen | `81d142646c0a6bd9dd8310c4164e1411edbc5e016f3a5c9a37623ab85eac541c` |
| Final reconciled labels | `8654577e39af71836fb2bceca51ee4a16c6ae1769ec0e10d7876c38b42bc528a` |
| Wave 5 stop qualification | `51a65549d8d4cc6d6f7239eae1a47ee54eaf77d49734878b6fbc6009b2fc9a5b` |

### Held cumulative snapshot and Census comparison

The cumulative partial snapshot has 12,433 descriptions across 500 opened codes. All 9,950 admissions from waves 1–4 are identical across every field. Wave 5 added 2,483 descriptions, including 793 short phrases, 896 compact descriptions, 495 owner-style descriptions, and 299 close-code descriptions. The 67 opened quota gaps include 17 in wave 5 and 50 inherited from earlier waves. Waves 6–11 account for 12,800 unopened slots.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The counts-only comparison is `clear`. The cumulative disposition is `hold` because 28 activity gaps exhausted their authorized repair rounds. A revised design and requalification require an explicit decision under Plan 4. Model fitting is out of scope.

| Cumulative evidence | SHA-256 |
| --- | --- |
| Cumulative checkpoint receipt | `493120166b716479a906d2fc62c43ec81e7fdc6120225684b3f9ee3a0b757fad` |
| Assembly identity | `dac05b5bb2c831c86ad066d138faf5b374f8c6b614248fa80a51ca5ee843e9d4` |
| Counts-only Census comparison | `a36696270c7d0d59e9500b7f54d91ed74e303ca1b7513dd0456e7f5edbf4b30b` |
| Corpus Parquet | `b4c120d9dc95f91b186ed9f8479bee522ff1982426bd3778244c0db99f4a2309` |
| Report JSON | `6d0dea4f5a85da0c73073e6c87a1e3a3774febdaaa4ce47126b3cb6978e1a718` |

The checkpoint lives at `operator/wave-5/cumulative/493120166b716479a906d2fc62c43ec81e7fdc6120225684b3f9ee3a0b757fad/` in the Plan 7 continuation root. Independent data QA verified every wave 5 admission against the frozen responses, eligible screen, exact blind label, and current independent activity audit. It also checked normalized uniqueness, occupied slots, complete role counts, and earlier-row equality.

A fresh source-verified process reproduced all four checkpoint files byte for byte, including the isolated counts-only comparison. The cold replay preserves the original serialized field order for every reconstructed screen. The pinned repository suite passed all 429 tests. The independent data validation report is `operator/wave-5/validation_report.md` in the continuation root.

### Plan 8 requalification preflight

The owner approved Plan 8 execution. The independent preflight reviewed all 28 proposed activity decisions against the frozen eligible sources and final Wave 5 activity audits. It affirmed 24 decisions and held four. Both dealer designs and both contrast codes were supported. Source rows below refer to the eligible 2022 NAICS definition or index workbooks.

| Code | Preflight finding |
| --- | --- |
| `111199` | Definition row 19 and index rows 26–29 support grain-seed production. They do not substantiate the proposed seed-stock management with germination or varietal-purity controls. The prior audit found that growing grain for a different destination did not establish distinct work. |
| `533110` | Index row 16768 includes oil royalty traders acting other than for their own account. The reviewer held the exception pending adjudication of whether trading for others is distinct from an asset holder licensing its own rights. |
| `622210` | Definition row 1822 includes outpatient and clinical diagnostic services alongside inpatient operations. These are source-supported counterexamples to the proposed single-activity exception. |
| `713950` | Definition row 1922 includes food and beverage service at bowling centers. This is a source-supported counterexample to the proposed single-activity exception. |

Plan 8 stopped at the design gate. Zero of 36 requalification requests were exported. No requalification comparison ran. The frozen Wave 5 counts above are the last Census evidence and remain counts-only. Wave 6 remains closed. Model fitting is recorded as `out_of_scope`.

The independent preflight report is retained in the local Plan 8 execution ledger with SHA-256 `439167507f53b7451b8f0fdbc2470303d3ae441bbff671369bc759c2afb9c724`. It binds the approved plan, the frozen eligible references, the terminal qualification and the final Wave 5 activity decision files. The next design needs to resolve the four held decisions and pass independent review before any cohort export. [Plan 8](plans/8-synthetic-naics-2022-wave-5-requalification.md)

## Plan 9 Wave 5 requalification and initial Wave 6 export

The owner approved the revised 36-request cohort and witness policy. The independent source review approved all 28 activity decisions and verified 50 incumbent witnesses across 25 routes. Each witness was checked against its originating exact judgment, the applicable raw activity audit shard, and the merged terminal activity audit. The reviewed design used one field-cultivation activity for `111199`. It tested trading oil royalty interests for others at `533110`, outpatient treatment run by an inpatient specialty hospital at `622210`, and food service at a bowling center at `713950`.

All 36 requests generated a description, passed mechanical screening, and received an exact reconciled label. The primary blind review covered 36 rows. The secondary review covered all five close rows and six seeded non-close rows. The two passes agreed on all 11 overlapping labels. Exact rates passed in every format, with 6 short, 13 compact, 12 owner-style, and five close descriptions.

The independent activity audit approved 26 rows, including all five required close witnesses. The resulting corpus made 17 occupied-slot replacements and filled nine office-retail gaps. The scoped assembly preserved all 50 required incumbents and every selected row outside the authorized slots. The historical qualification and first-round rates were preserved. All 28 activity decisions passed and there were zero open recurring pairs. The proposed corpus contains 12,442 descriptions across the first five waves and leaves 58 quota gaps.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The isolated Census comparison returned complete zero counts. A fresh comparison of the frozen parent reproduced its original bytes. An independent cold process rebuilt the scoped proposal, checked historical row custody and activity witnesses, and reproduced both counts-only comparisons byte for byte. Model fitting is recorded as `out_of_scope`.

The verified dispatcher published the Wave 5 pass and opened `w006-r1-initial` with 100 batches and 2,500 request slots in manifest order. A fresh process verified the pass and read the same receipt through both the standard read and cached export paths. The initial export is the Plan 9 endpoint. The pinned repository suite passed 484 tests at `25db319`.

| Evidence in `scale-2022-wave5-requalification` | SHA-256 |
| --- | --- |
| `cohort/requests/w005-r1-initial/receipt.json` | `b45ad39cd5b8a70e6010c08c42e9fffa333574c0a6fd941ddd898fb6b6c5be4e` |
| `operator/plan9/proposal/identity.json` | `5b12a95cf67d3eb6bb6faddd807ee22b6ca1db09b2c5a620ec1c2baa77e17263` |
| `operator/plan9/proposal/comparison.json` | `d4a35939e229944ce29ff36701278008d248743692c177d5ae962e89bf6d92a0` |
| `operator/plan9/cold-review.json` | `d55300eb6ec7231f2505f441dce517d3ba422de4ae678787d4347302592381cd` |
| `dispatch/opening/w005-requalified/receipt.json` | `e847ba2f4767ca3b58171034c234f3fc967ae0badb797bcb3bcf24e45b6d5daf` |
| `dispatch/requests/w006-r1-initial/receipt.json` | `a8ac95f849ce8f849e6a3d886c1b887138d33b9557caa6b855f7addddc35dfe3` |

The approved plan and local witness ledger are retained at their digest-bound paths for dispatcher replay. [Plan 9](plans/9-synthetic-naics-2022-wave-5-requalification-revised.md)

## Plan 10 Wave 6 qualification and stop

Wave 6 used the 2,500 frozen requests opened by Plan 9. All 2,500 generated descriptions passed mechanical screening. Independent blind review reconciled 2,465 exact labels (98.6%), 19 broader or ambiguous labels, and 16 different-code labels. The secondary review covered 400 descriptions. Six disagreements went to independent adjudication, which returned no exact label for those six descriptions.

| Initial format | Exact | Reviewed |
| --- | ---: | ---: |
| Short phrase | 779 | 800 |
| Compact description | 894 | 900 |
| Owner style | 492 | 500 |
| Close code | 300 | 300 |

All first-round rate gates passed and remained fixed through repair. The initial activity audit confirmed 2,367 descriptions. The two bounded repairs produced 123 and 21 descriptions. The first repair had 121 mechanical passes and 118 exact labels. The final repair had 21 mechanical passes and 21 exact labels. The primary and secondary reviewers agreed on all 61 overlapping first-repair judgments and all 15 overlapping final-repair judgments.

The repairs closed the three recurring confusion pairs opened in Wave 6. The final activity audit confirmed distinct activities for `311224` and `311313`. The terminal qualification recorded `stop` after both allowed repairs with two exhausted activity-diversity holds and zero open recurring confusion pairs.

| Code | Activity evidence at stop |
| --- | --- |
| `112210` | The accepted descriptions cover breeding, farrowing, nursery care and finishing as stages of hog production. The audit found one underlying activity. |
| `623990` | The foster-home and halfway-home descriptions cover staffed group housing and everyday support. The audit found no evidence of a distinct reentry operation. |

The held partial snapshot contains 14,937 descriptions across 600 opened codes. All 12,442 Plan 9 rows match across every field. Wave 6 added 2,495 descriptions, including 800 short phrases, 898 compact descriptions, 497 owner-style descriptions, and 300 close-code descriptions. There are 63 quota gaps in the opened waves, including 58 inherited gaps and five in Wave 6. Wave 7 remains closed. Resuming requires a source-grounded design and approved targeted requalification for the two exhausted codes.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The isolated counts-only Census comparison is `clear`. Model fitting is out of scope. The pinned repository suite passed 494 tests at `8e78e2b`. [Plan 10](plans/10-synthetic-naics-2022-wave-6-execution.md)

| Evidence | SHA-256 |
| --- | --- |
| Initial qualification receipt | `bfe21fb5210ec99ff3f5292221c899c69552b73e17ada6f27759c7cd5df20a81` |
| First repair qualification receipt | `438fcee41fae6a116ed98d5142a1bb0d7bb71f818ca4a61cd8b55639fd2348c9` |
| Terminal qualification receipt | `2950df9096d8152b306e7347286aecc056e733152a46476c655998d93964f8a1` |
| Assembly identity | `a25ce9bfce2e5dce325a81d8ce5a047e6c5031e1b4bcb5da288988212cd537da` |
| Counts-only Census comparison | `1265888d0cf7362347e8b5c420fed2b9de58f343b101869e09d6c4a7d43cafc9` |
| Partial checkpoint receipt | `48d17332250ef6942cf784e83f8df3d4730634d27debbe2a0e23991b08b3d499` |
| Corpus Parquet | `600e964bdeef283252558062a7b9a7e113ffd1b7f915ed6046251e776c1e37f5` |
| Report JSON | `f1cb0f67dcfd0912df94ed415d9a92400453aa9dcd11f9ad4ffd743a6b4807ce` |

The held checkpoint is in `scale-2022-wave6-execution/releases/664248e22c90b69ac5ae9e6b8e84a357576711a97dc6e8b4a328356beb3200d2/`. Independent whole-change review found no actionable issues before the checkpoint was written. The report retains the activity and wave qualification blockers.

A fresh source-verified process reproduced the assembly, counts-only comparison, corpus, report, and receipts byte for byte. It verified all 76 signed Plan 9 witness rows, the 58 inherited gaps and five Wave 6 gaps, and zero Wave 7 request directories. Waves 7–11 account for 10,300 unopened slots. The replay attestation is `operator/wave6/round-3/cold-review.json` in the Plan 9 continuation root, with SHA-256 `94e5f932c90a289e1e8cfc32f7e9d83b0e4e8ffb88653c762e494b17774394ea`.

## Plan 11 Wave 6 targeted requalification

The owner approved a single-activity exception for `112210` and a three-request test of a second activity for `623990`. The signed source preflight verified all 47 retained target rows against the frozen parent, exact-label receipts, and activity audits, including five independently exact close boundaries. The eligible references support treating breeding, farrowing, nursery care, and finishing as parts of raising live hogs. They also support testing a noncorrectional residential disciplinary camp as a distinct operation under `623990`.

The scoped cohort used three occupied slots for `623990`. No new hog descriptions were needed. All three descriptions generated and passed mechanical screening. The primary blind review covered all three and the secondary review covered the close description and one seeded non-close description. Both overlapping judgments agreed. The compact description in slot 16 received a broader or ambiguous label because the reviewer could not establish whether residential care or instruction was the primary activity. It was outside the secondary sample. The owner-style and close descriptions received exact reconciled labels.

| Cohort slot | Format | Mechanically eligible | Reconciled label |
| ---: | --- | --- | --- |
| 16 | Compact description | Yes | Broader or ambiguous |
| 22 | Owner style | Yes | Exact |
| 25 | Close code | Yes | Exact |

| Evidence | SHA-256 |
| --- | --- |
| Approved Plan 11 | `8f062218bb7b9ab640d4c10e694e3d1bc0bd682963a5c4fcb2d74fe6276ddc8d` |
| Signed source preflight | `236957c7bd4d05061f9c4973a916f2eb4038cafa3e86f77b2992c686db37de7e` |
| Frozen cohort request receipt | `662bfcd4f5c4edc02c38a4141586d7c30805e74408c9ea9a3e06ea5c3e271cce` |
| Mechanical screen receipt | `468af147be4b664eea273e7264ad6973a88333c10a6dcb973b957d32a7683903` |
| Reconciled label receipt | `7508ed594a2ca7a7c7445a08881038ef6688a620f16a73ef0b583a0bd61996dc` |

[Plan 11](plans/11-synthetic-naics-2022-wave-6-requalification.md)

The independent activity auditor confirmed that each description shows both staffed overnight residence and a structured disciplinary program. Slot 25 also demonstrated the intended boundary with a contracted correctional facility operator. Slot 16 retained its broader or ambiguous label. The plan requires an exact label and a confirmed activity for all three fresh replacements. The requalification recorded `hold` with two of three exact labels. The single-activity exception for `112210` passed its activity check.

The held selection used the two exact and activity-confirmed rows in slots 22 and 25. It retained the original slot 16 row and preserved 14,935 parent rows field for field. The diagnostic selection contains 14,937 descriptions, with 63 opened quota gaps and zero open recurring confusion pairs. The original Wave 6 checkpoint remains the parent of record. Wave 7 has zero requests. Model fitting is out of scope.

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The fresh pinned Census comparison was `clear` for the held diagnostic selection. The qualification remained `hold`.

| Diagnostic evidence | SHA-256 |
| --- | --- |
| Independent activity receipt | `259b44cbfd69f4c3b2c105ab0205f607a8af4aecb5bbc4cc5b15dff1b4b0a323` |
| Held assembly identity | `b54f4f5fdf000a27598ad07716bad153cd5065f79a7632ea46f8c645cd57e454` |
| Held report JSON | `2c77948045bb163b04e3fc5362131330cd87a10f65e3413956e73bc1d6d90a28` |
| Held corpus Parquet | `d72630be1b46621b4d1926e5fba20ee2a72e387ba62ff1c32427ee2543977264` |
| Counts-only Census comparison | `1458a2fec51ab022e1d699749af3e15d720ac637ecce322da03d5dbf6f8ece6d` |

An independent fresh process reproduced all six diagnostic files and the isolated counts-only comparison byte for byte. It verified the four resolved recurring pairs and their surviving witnesses, the historical rates, and zero Wave 7 request directories. The replay refused to issue a pass. Evidence is stored in `scale-2022-wave6-requalification/operator/`. The independent `hold-replay.json` has SHA-256 `c250175626b5ae40f29165defc1fd9f1b4e8ece2d0f3b668a471e03189c8fe2b`. The full pinned suite passed 536 tests at `f152ef3`.

## Plan 12 Wave 6 slot 16 requalification and initial Wave 7 export

The owner approved one fresh compact description for `623990` slot 16. The independent adoption review matched the Plan 11 rows in slots 22 and 25 to both original exact judgments, the reconciled labels, and the activity B evidence. It also confirmed the `561210` boundary for slot 25. Both selected witness rows carried forward field for field.

One response generated and passed mechanical screening against the verified Wave 6 history and all three Plan 11 attempts, including the superseded ambiguous slot 16 attempt. Both blinded reviewers independently assigned `623990`. The activity auditor confirmed that the establishment primarily provides staffed residential care for youth, with overnight supervision and daily personal care, and runs its own structured noncorrectional disciplinary program.

The selection changed slots 16, 22, and 25 of `623990` relative to the original Wave 6 checkpoint and only slot 16 relative to the Plan 11 diagnostic. It contains 14,937 descriptions across 600 opened codes, with 63 quota gaps and four resolved recurring pairs. The verified `112210` single-activity exception and all 25 hog rows carried forward. Historical qualification receipts, rate denominators and outcomes, and spent repair rounds remained intact. [Plan 12](plans/12-synthetic-naics-2022-wave-6-slot-16-requalification.md)

| Comparison arm | Held-out role | Queries | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

An independent fresh process reproduced all six proposal files and the counts-only comparison byte for byte. The verified pass checked the independent replay against its pinned approval. The pass then authorized Wave 7 design preparation against the frozen manifest and eligible references. The independent design audit approved 100 codes, 210 activities, 300 contrasts, and 11 cited single-activity exceptions.

| Evidence | SHA-256 |
| --- | --- |
| Approved Plan 12 | `36c9b3e1784658f67a578436c43bccb52825bc6175f1e5e357149ffb3cd43a2f` |
| Independent preflight and witness adoption | `88bd675c30df1a286d9b6b4c13266aedec2d7b1e98eda4711f9e699f6c75c203` |
| Slot 16 request receipt | `55fc13870be645f66fb2eb588afb4b34c364fa23ce67455c234e77f6fb9b1c3c` |
| Reconciled slot 16 labels | `e247aec50d7dcefb42101ecbba557f93730ebac4b863ffe4e96e4e0f474a9269` |
| Independent activity receipt | `d6b4c031eed6848a8c2195f29a56002299290a09c4f2a70810f7471e6ccf1eee` |
| Assembly identity | `9e379a435814f1393d9f5ec9fc11350c361e0201fba326d572ffd5f23ff9facf` |
| Selected corpus | `bca8a4a3e45554f33ec3f90ef29442e17289755120d3aa8a1c1e61da7e878f80` |
| Counts-only Census comparison | `8d65e1b218aeaa4e63f9254b3aa226b9d48719d19453792086d512da21c87dae` |
| Independent cold replay | `1e9a55143a15e68f96cbd1b18135585a88cd8f110a6818a265a6c93fa256de7e` |
| Verified Plan 12 pass | `2af336f15ba5318f9ef61368759174ad84c562ad286b04545c780e0bdf4ada51` |
| Wave 7 design | `ab2ac709d614cef1a238c6b3229a5506d87fb6ea9d6351bba5f8713afac7cbf7` |
| Independent Wave 7 design audit | `79354c5c544b210b2154d1e293b5bd8e3ffd134ae13318b8c75f6894c85f2e48` |
| Wave 7 dispatch binding | `e85b2c6677df6081ffbb5efbae547acb2ed5f0d50fc1020410af2614496cb559` |
| Initial Wave 7 request receipt | `feb74858f851fff5c9c05b6ea2fada14940f11c88179be4ecee3a0360ab91b1b` |

The verified dispatcher exported `w007-r1-initial` under `scale-2022-wave6-slot16-requalification/dispatch/requests/`. The export contains 100 batches and 2,500 slots in frozen manifest order, with 25 slots per code. A fresh process reverified the pass and design bindings, reproduced the request receipt, and verified every cached payload byte for byte. This reached the initial Wave 7 request export milestone.

The 410 synthetic NAICS tests and all 590 tests in the full pinned suite passed at `396e890`. The independent whole-change review and Git whitespace check passed before live export. Fitting status is `out_of_scope`.

## Wave 7 generation and qualification

Wave 7 ran the 100 signed Plan 12 batches in manifest order. The initial receipt and all 2,500 request IDs reverified in a fresh process. The execution ledger bound the signed opening and carried forward 16,188 historical attempts, including the superseded Plan 11 attempt. Two Codex generation workers produced all 2,500 responses with zero generation errors. All downstream stages used the response snapshot sealed before 11 later draft edits.

| Tranche | Attempted | Generated | Mechanically eligible | Exact blind labels | Opened quota gaps after qualification |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,500 | 2,495 | 2,447 | 226 |
| First repair | 163 | 163 | 163 | 160 | 92 |
| Second repair | 48 | 48 | 47 | 44 | 69 |

Initial mechanical yield was 99.8% against an 80% floor. The eligible-reference screen rejected one exact copy and four near copies. Model-assisted blind review gave 2,447 of 2,495 eligible descriptions exact labels (98.1%), with 27 broader or ambiguous labels and 21 different-code labels. The format rates were 761/795 short phrases (95.7%), 894/900 compact descriptions (99.3%), 496/500 owner-style descriptions (99.2%), and 296/300 close-code descriptions (98.7%). All initial rate gates passed. The independent second pass covered 400 descriptions. Four disagreements were adjudicated in the initial tranche, followed by zero in the first repair and one in the second repair.

The independent activity auditors confirmed 2,337 of 2,447 initial exact descriptions and accepted 11 cited single-activity exceptions. The first repair supplied independently exact close witnesses for all five new recurring pairs. The second repair produced a fresh distinct miss for `562219` against `325315`, which reopened that pair. Eight other recurring pairs remained resolved.

The terminal qualification records `stop` after both allowed repairs. For 24 codes the accepted descriptions still show one substantive work activity. The held diversity codes are `311613`, `424120`, `424130`, `424210`, `424310`, `424340`, `424350`, `424420`, `424430`, `424440`, `424450`, `424460`, `424480`, `424510`, `449110`, `449210`, `456199`, `457210`, `458210`, `459110`, `459120`, `459130`, `459210` and `459420`. The reopened pair adds `562219` to the exhausted semantic codes. [Plan 4](plans/completed/4-synthetic-naics-2022-pairs.md#task-5--run-the-opening-wave-scale-in-waves-and-record-findings)

The held local corpus contains 17,431 descriptions across 700 opened codes. It preserves all 14,937 Plan 12 rows field for field and adds 2,494 Wave 7 descriptions. Of the 69 opened quota gaps, 63 remain from earlier waves and six are in Wave 7. The counts-only Census comparison has status `issue`. The baseline and augmented arms checked the same role inventory. The augmented arm used the 17,431 held descriptions as queries.

| Comparison arm | Held-out role | Role rows | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 1 | 0 |
| Augmented | Test | 3,013 | 3 | 0 |

The execution ledger is under `artifacts/synthetic-naics/scale-2022-wave7-execution/`. The terminal qualification is `qualifications/w007-r3-repair/`. Counts-only comparison and replay evidence are under `artifacts/synthetic-naics/scale-2022-wave7-handoffs/round-3/`. Model fitting is `out_of_scope`.

A fresh process reconstructed the assembly, held corpus, report and isolated Census comparison byte for byte. It verified zero lost predecessor rows and 2,494 Wave 7 additions. A separate reviewer verified the three request and qualification receipts, the frozen rates and the reopened pair.

| Evidence | SHA-256 |
| --- | --- |
| Initial request receipt | `feb74858f851fff5c9c05b6ea2fada14940f11c88179be4ecee3a0360ab91b1b` |
| First repair request receipt | `8f608e9a9a9adde8337cea1e90dd18a1cb575a890a51efdaad8158af3f5dc989` |
| Second repair request receipt | `caf73d1013e1adeae0a7cf69b08d71bdfb7cd1af16f40afe6954ffe600faabb6` |
| Terminal qualification receipt | `3ff262c34d794f78b31d1a64714e2d42fe88046024993cdd35bc469f75adf775` |
| Held corpus | `c29bf8455a95713ce23ba39927bc32e5a6a482da3c6b5d8c9c10682b53e1eb8c` |
| Held report | `3f1b61ce695a427e840c3904f31e9d055683e47b347c39d7dd89f598276e683a` |
| Counts-only Census comparison | `c7de818fc2d1cc0682c0159b26616f97f2cc62811a65bb0f7fc1def2d53c8d3c` |
| Fresh-process replay | `f9ba05619fda7e29f598df3719acfcf07c472cda7860256dcd60b9f026c327af` |

All 602 tests in the full project suite passed on the implementation recorded at `5394105`. The independent source review and Git whitespace check passed.

## Plan 13 Wave 7 requalification and initial Wave 8 export

The independent source review confirmed 23 cited single-activity exceptions and approved two requests. Both generated responses passed mechanical screening against 18,899 frozen attempts and received their intended code from both blind reviewers. The activity audit confirmed that `449210` slot 9 describes new-computer sales with paid repair of customer-owned computers. It confirmed that `562219` slot 25 primarily treats discarded organics, with composting as the treatment process. This fresh close-code witness was generated at sequence 28 from a request anchored to the latest distinct miss at sequence 27. The substantive close contrast is with `325315`, which primarily manufactures compost.

Provisional qualification cleared all 24 diversity holds and resolved all nine recurring pairs. The isolated comparison reproduced one exact validation match and three exact test matches in the augmented arm. Five synthetic rows contributed to those four matches. One exclusion pass removed those rows. Survivor qualification preserved all 14,937 Plan 12 predecessors field for field, including `623990` slots 22 and 25, and reconfirmed all activity and pair decisions. The partial corpus now contains 17,427 rows across 700 qualified codes and has 73 open quota gaps, of which 10 are in Wave 7. Fitting status is `out_of_scope`.

| Final comparison arm | Held-out role | Role rows | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

An independent fresh process rebuilt the qualification, exclusion, survivor corpus, report and final comparison byte for byte. The dispatcher verified the separately pinned replay approval and the independent audit of the 100-code Wave 8 design. The design contains 156 activities, 44 cited single-activity exceptions and 300 close contrasts. The initial export contains 100 batches and 2,500 unique requests in manifest order, with eight short phrases, nine compact descriptions, five owner-style descriptions and three close-code descriptions per code.

| Evidence | SHA-256 |
| --- | --- |
| Survivor assembly | `db544f62d3d45ecc33519955e40ef66a2479d2b1d110db1aed03accebd36dd96` |
| Counts-only final Census comparison | `e737ed227ec7bb976b8ac7f706152dd490974f0a14f165980742e8f8dcf983ec` |
| Independent cold replay approval | `4fd567876013e3d6a803e41ac50430d5bc5453ab55befc79bd8f55019f257256` |
| Verified release pass | `74847b6b54e691f69dafacc04807bf85d28c14acfaaec3b3a661d18f96d0df74` |
| Independent Wave 8 design audit | `b5cc0ea8f5e405d0e60c3627355ee778ee06b85c2f2a4e5e32f00814e329e014` |
| Initial Wave 8 request receipt | `8a8279d3ee096c09d4cf6b5e473a39101a7b0fbadf2ecfb5f687e8f6fa4d8dea` |

The continuation ledger is under `artifacts/synthetic-naics/scale-2022-wave7-requalification/`. A fresh dispatcher process reopened the initial export, reconstructed the same receipt, and verified every cached payload byte for byte. This completed Plan 13 at the initial request milestone. The 504 synthetic NAICS tests, all 684 project tests, the independent whole-change review and Git whitespace checks passed on the dispatcher at `4d35e61` before the live export. The approved plan remains at its pinned path for future verification. [Plan 13](plans/13-synthetic-naics-2022-wave-7-requalification.md)

## Wave 8 generation and qualification

Wave 8 used the 100 signed Plan 13 batches in manifest order. The execution ledger verified the original request receipt and all 2,500 response IDs. It carried forward 18,901 historical synthetic attempts, including the two scoped Plan 13 attempts, for global mechanical screening. Two Codex generation workers produced every initial and repair response. The initial and repair responses were sealed before screening.

| Tranche | Attempted | Generated | Mechanically eligible | Reconciled exact labels | Opened quota gaps after qualification |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 2,500 | 2,500 | 2,496 | 2,451 | 351 |
| First repair | 236 | 236 | 236 | 227 | 163 |

Initial mechanical yield was 99.84% against an 80% floor. Model-assisted blind review gave 2,451 of 2,496 eligible descriptions an exact label (98.20%), with 32 broader or ambiguous and 13 different-code labels. The format rates were 763/796 short phrases (95.85%), 895/900 compact descriptions (99.44%), 497/500 owner-style descriptions (99.40%), and 296/300 close-code descriptions (98.67%). All initial rate gates passed and remained fixed through repair. The secondary pass reviewed 400 initial descriptions and 87 first-repair descriptions. A separate reviewer adjudicated five disagreements in the initial tranche and four in repair.

The activity audit confirmed 2,222 initial exact descriptions and accepted 44 cited single-activity exceptions. All 100 Wave 8 codes passed activity diversity. The first repair targeted 233 quota gaps and three recurring confusions. Independently exact, activity-confirmed close descriptions resolved the `311340`–`311919`, `321999`–`339920`, and `325211`–`325991` pairs. The nine predecessor pairs stayed resolved. The terminal Wave 8 qualification is `pass` with zero semantic holds. A second repair was unnecessary.

The held cumulative snapshot has 19,837 descriptions across 800 codes. It carries forward all 17,427 Plan 13 rows field for field and adds 2,410 Wave 8 descriptions, including 741 short phrases, 888 compact descriptions, 486 owner-style descriptions, and 295 close-code descriptions. The 163 opened quota gaps consist of 73 inherited gaps and 90 Wave 8 gaps. A further 5,300 slots remain in Waves 9–11. The overall scale corpus status is `partial`, and fitting status is `out_of_scope`.

The isolated counts-only Census comparison returned `issue` on the full held snapshot. Wave 9 remains closed.

| Comparison arm | Held-out role | Role rows | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 1 | 0 |
| Augmented | Test | 3,013 | 3 | 1 |

The execution ledger is under `artifacts/synthetic-naics/scale-2022-wave8-execution/`. The terminal qualification is `qualifications/w008-r2-repair/`. The counts-only comparison and replay are under `artifacts/synthetic-naics/scale-2022-wave8-handoffs/round-2/`.

| Evidence | SHA-256 |
| --- | --- |
| Initial requests | `8a8279d3ee096c09d4cf6b5e473a39101a7b0fbadf2ecfb5f687e8f6fa4d8dea` |
| First-repair requests | `adf4d222dd32d1f0c4462247b961e9e60683e987456e32ef9a6869b7ebd3e1bf` |
| Terminal qualification | `79e56814e7b43ade7e273a194778e2730dbff3acd58ce8dbb4a50d186d1f3903` |
| Held assembly | `0d7bd520724567cdf1f76e87c585411f214cd0f9cefbba5905f0c49817022311` |
| Held release receipt | `062bd05c18ae9296bed3a812c95ab6cf14efba86efbaa1021255ff0c0d4152b3` |
| Held corpus | `09cc49c93cf261991094f0b607a14a9f71185f916c0d98e3d0da4ca3bc21ec1f` |
| Held report | `bb0dea65dd022c27098b673d4e8bc49a14e5d3220fce29f1ca9af7163cb98b18` |
| Counts-only Census comparison | `831726b45944040f550b8bd310601b929053bb47f8a6be78618d52a2d1558bbe` |
| Fresh-process replay | `505d31d17884582e3fcc5c4efd7716db470b107505eb0fbe41182eb52aa12c3b` |

A fresh process reproduced the assembly, held report, corpus, and isolated counts-only comparison byte for byte. It verified all 17,427 predecessor rows, the 2,410 Wave 8 additions, and the two authorized request directories. The executed adapter corrected how it carries the two scoped Plan 13 activity records and preserves Plan 4's cross-code duplicate rule. Two corrective contrast submissions were revised to cite the intended activity and the alternative code's definition before qualification. The original submissions remain in the operator evidence.

At `d7ee0e6`, 687 project tests passed alongside a separate passing cold integration test for the signed predecessor. Ruff and Git whitespace checks passed.

## Plan 14 Wave 8 requalification and initial Wave 9 export

[Plan 14](plans/14-synthetic-naics-2022-wave-8-requalification.md) reproduced the held Wave 8 assembly, release and counts-only Census comparison before requalification. The held comparison had one exact validation match, three exact test matches and one test near duplicate in the augmented arm. The isolated comparator excluded four synthetic descriptions in a single pass. The resulting 19,833-row corpus spans 800 codes and preserves all 17,427 Plan 13 descriptions field for field, including the two protected `623990` witnesses. The historical attempt ledger still has 21,637 entries.

The survivor requalification passed all 100 Wave 8 activity decisions, including 44 cited scope exceptions, and preserved the evidence for 12 resolved recurring code pairs. There were zero semantic and fixed-rate failures. The corpus is `partial` with 167 opened quota gaps and 5,300 unopened slots. Fitting remains `out_of_scope`.

| Comparison arm | Held-out role | Role rows | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

An independent process rebuilt the held input, repeated the mixed exclusion and final Census comparison, and verified the survivor assembly, report and all replay-bound artifacts byte for byte. A separate source auditor independently verified the frozen Wave 9 design for 100 codes, 197 activities, three cited scope exceptions and 300 contrasts. Design authors revised the contrasts and activity descriptions flagged in that audit before the design was approved. The dispatcher independently pins the replay and design-audit approvals.

The continuation ledger is under `artifacts/synthetic-naics/scale-2022-wave8-requalification/`. Its sealed `wave9-initial/` export contains 100 manifest-ordered batches and 2,500 requests, with 800 short, 900 compact, 500 owner-style and 300 close-code descriptions requested. A separate dispatcher process reopened the same receipt and verified all 103 payload digests. Plan 14 reached initial request export. No Wave 9 responses were generated.

| Evidence | SHA-256 |
| --- | --- |
| Qualification receipt | `4433c4b501ec0d2a230a9b64c8ddb918fa17ecd1931e17e1ecbacb3fd2ca6d6e` |
| Final counts-only Census comparison | `bb801027b121c709dc3c7d9bf474275f5425a177e4573d63e948a710b005c170` |
| Independent replay approval | `dc97bcacb73b822a68814f9c7224c81c3e3bef0804ef5e806ffbcfa11657dcc2` |
| Scoped pass receipt | `9491d1b17a19ffcb4b971567e4309d8f7989f0921c02cbf4c09a0f0a52b53255` |
| Wave 9 design audit | `753fe7481ab60a7691a556234814ae7a2119bc0e36f372e3ae091d745fbda6eb` |
| Wave 9 initial receipt | `df2725016fca93ec4673fd63d1a71897119734feb5761db29d1e8771870d095c` |

The 756-test project run, separate cold integration test, two whole-change reviews, Ruff and Git whitespace checks passed before the live export. The final review added a regression for stale qualification retries after a sealed export so those retries cannot invalidate an otherwise verified reopen.

## Wave 9 generation and qualification

Wave 9 used all 2,500 signed initial requests in manifest order. A fresh dispatcher process reopened the sealed Plan 14 export and verified its receipt and all 103 payloads. The execution ledger used the 19,833 approved Plan 14 rows as the opening selection and carried all 21,637 historical attempts into global screening.

The initial tranche generated 2,500 descriptions. Mechanical screening passed 2,499, a 99.96% yield against the 80% floor. The independent blind passes covered 2,499 primary descriptions and 400 second-pass descriptions. Five disagreements went to a separate adjudicator. The reconciled results were 2,469 exact, 21 broader or ambiguous, and nine different-code labels. The exact rate was 98.80% overall. All initial format rates passed and stayed fixed through repair.

| Format | Exact | Mechanically eligible | Exact rate |
| --- | ---: | ---: | ---: |
| Short phrase | 777 | 799 | 97.25% |
| Compact description | 896 | 900 | 99.56% |
| Owner-style | 496 | 500 | 99.20% |
| Close-code | 300 | 300 | 100.00% |

The first bounded repair generated 242 descriptions across 78 codes. All passed mechanical screening. The second blind pass covered 80 repair descriptions. A separate adjudicator resolved one disagreement, and the repair finished with 239 exact labels and three broader or ambiguous labels. Fresh independently exact close-code evidence resolved `325611`–`325620` and `332618`–`332999`. The terminal qualification passed all 900 opened codes, including three Wave 9 foundry scope exceptions, with 14 resolved recurring pairs and zero pending semantic gates.

The held cumulative checkpoint contains 22,232 descriptions across 900 codes, retains all 19,833 Plan 14 rows, and adds 2,399 Wave 9 descriptions. The opened waves have 268 quota gaps. Waves 10 and 11 account for a further 2,800 unopened slots.

| Census comparison arm | Role | Records | Exact | Near duplicate |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 1 | 0 |
| Augmented | Test | 3,013 | 0 | 1 |

The Census comparison status is `issue`. Wave 10 remains closed pending Census requalification. Fitting status is `out_of_scope`.

| Checkpoint artifact | SHA-256 |
| --- | --- |
| Initial request receipt | `df2725016fca93ec4673fd63d1a71897119734feb5761db29d1e8771870d095c` |
| Repair request receipt | `4664b414cd78a52e1630acf0c5a1fd8f8b41ec7aeb28094344c2f95611cff5c4` |
| Terminal qualification receipt | `63563204033a52ec13bb64145f296517e222e2856405e1e7ca99fab21b570be3` |
| Counts-only Census comparison | `b94ed812e942e8c08bcbc49b72068d77aa5ac76d0eb0486dbd8fe5181b19ba51` |
| Held checkpoint receipt | `f9591f40f9e018ce5a63ef78bfead8fd33c0cb291b45ccff9a6c1d10e9fe2f07` |

The versioned checkpoint lives under `artifacts/synthetic-naics/scale-2022-wave9-execution/releases/262e13bf157dc5365bd48545cdadad90d6a7882403be6ae08912b64f5787769a/`. The counts-only comparison and replay evidence live under `artifacts/synthetic-naics/scale-2022-wave9-handoffs/round-2/`.

The verified-ledger replay reproduced the held assembly, corpus, report and receipts byte for byte. A fresh isolated comparator process reproduced the counts-only comparison. The replay also verified that all 19,833 opening rows retained their original fields and that the ledger contains only Wave 9 request tranches. The 763 tests in the current project run passed. The legacy cold opening integration test passed in the full run. Independent code review, Ruff and Git whitespace checks found no blocking issues.

## Plan 15 Wave 9 requalification and initial Wave 10 export

[Plan 15](plans/15-synthetic-naics-2022-wave-9-requalification.md) reproduced the held Wave 9 assembly, release and counts-only Census comparison. The augmented comparison had one exact validation match and one near-duplicate test match. The isolated comparator excluded two synthetic descriptions in a single pass and verified the protection inventory before returning the survivor selection.

The scoped qualification passed for 22,230 descriptions across 900 opened codes. It preserved all 19,833 Plan 14 rows field for field, including the two protected `623990` witnesses. All 24,379 historical attempts remain bound for subsequent collision screening. The survivor qualification retained the 100 Wave 9 activity decisions, three cited scope exceptions and all 14 resolved recurring pairs. It had zero semantic or fixed-rate failures. There are 270 quota gaps across qualified codes and 2,800 slots in Waves 10–11 awaiting qualification. Model fitting remains `out_of_scope`.

| Census comparison arm | Role | Records | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

An independent reviewer reproduced the held checkpoint, isolated exclusion, survivor qualification and final comparison. A supplemental fresh-process replay on the final reviewed code reproduced the same canonical approval byte for byte. An independent source auditor approved the Wave 10 design for 100 codes in frozen manifest order, with 200 cited activities, zero scope exceptions and 300 close-code contrasts. The dispatcher authenticates both approvals against independent pins.

The sealed `wave10-initial/` export in `artifacts/synthetic-naics/scale-2022-wave9-requalification/` contains 100 batches and 2,500 unique requests. The allocation is 800 short, 900 compact, 500 owner-style and 300 close-code requests. A separate dispatcher process reopened the same initial receipt and verified all 103 payloads byte for byte. Plan 15 ends at verified initial request export.

| Evidence | SHA-256 |
| --- | --- |
| Aggregate isolated exclusion receipt | `9b2ebb20a2766362c84a9b1aa5864908a950241af8dc473d66bcd55738930dfa` |
| Qualification receipt | `24b83517cb5582fedbc29950eb75aa6a96778dfda8ce2a565254986e8b63a1a1` |
| Final counts-only Census comparison | `68d39bbed8a759b034b56200be10e88458e79033994ef0ebc2d7d867201ee290` |
| Independent replay approval | `ed89cb5be19bb8f813c8aab76db2eb166c7200d08e639310878cfd33443689c2` |
| Scoped pass receipt | `caa8217ddc6510a1d64d4d48003cdb7d24243a2b83c7b3f8f318bdd720e36860` |
| Wave 10 source audit approval | `5bbe827a5a3d76f38da987845206ada7f92de8e806b6cbc8fb6cdb2e4d02855d` |
| Wave 10 initial request receipt | `b60099998781bb0209e1d04c69c54c56bf58322eb57baa09e7b5ff0d821dc4c6` |

The final reviewed code at `7d09183` passed 728 synthetic NAICS tests and 908 project tests. Both whole-change reviews, Ruff and Git whitespace checks passed before export. The final regression checks cover exclusion retries, stale replay custody and Wave 8 release compatibility.

## Wave 10 generation and qualification

Wave 10 used all 2,500 sealed Plan 15 requests across 100 manifest-ordered batches. The execution ledger verified the request bytes, the independently approved design and the scoped pass. The 22,230 approved predecessor descriptions formed the opening selection, and all 24,379 historical attempts went into global screening. The two excluded descriptions remained in the attempt history outside selection eligibility.

| Tranche | Attempted | Generated | Mechanically eligible | Reconciled exact | Opened quota gaps | Qualification |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Initial | 2,500 | 2,500 | 2,498 | 2,465 | 437 | `needs_repair` |
| First repair | 152 | 152 | 152 | 145 | 305 | `needs_repair` |
| Final repair | 26 | 26 | 26 | 26 | 284 | `stop` |

Initial mechanical yield was 99.92% and the exact-label rate was 98.68% of eligible descriptions. Exact counts by format were 783/798 short, 890/900 compact, 492/500 owner-style and 300/300 close-code. All fixed first-round rates passed. The independent blind secondary pass covered 400 initial, 77 first-repair and 18 final-repair descriptions. The independent adjudicator resolved seven initial and five first-repair disagreements. The final repair had no disagreements.

The final repair resolved both recurring pairs with fresh, independently exact, activity-confirmed witnesses. The `333242`–`333994` witness describes manufacture of complete electric furnaces for wafer batch annealing. The `335931`–`336320` witness describes manufacture of a discrete automotive disconnect switch. All 16 recurring pairs are resolved.

Code `334418` exhausted both authorized repair rounds. The memory and plotter controller descriptions establish component mounting on printed circuit boards. The new plotter descriptions establish that same assembly operation for different circuitry. The activity audit could confirm both assigned activity IDs while holding the distinct-activity gate. This is the only exhausted semantic hold. Wave 11 remains closed.

The held candidate snapshot contains 24,716 descriptions across 1,000 opened codes. It has 284 opened quota gaps, consisting of 270 inherited gaps and 14 from Wave 10. Wave 11 has 12 unopened codes and 300 further slots. The corpus remains partial, with 584 slots outstanding across the full 25,300-slot target.

| Census comparison arm | Role | Records | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The isolated comparison is clear. Wave 11 remains closed on the `334418` activity-diversity requirement. Model fitting remained out of scope.

The checkpoint retains all 22,230 Plan 15 descriptions field for field, including the two protected `623990` witnesses, and adds 2,486 Wave 10 descriptions. The attempt history contains 27,057 entries. The ledger contains the initial Wave 10 tranche and its two repairs.

| Evidence | SHA-256 |
| --- | --- |
| Initial request receipt | `b60099998781bb0209e1d04c69c54c56bf58322eb57baa09e7b5ff0d821dc4c6` |
| First repair request receipt | `c56ba1d81baf4536423a1b1bb27adda8dc16cfd5908078ae57e1316a7425c55c` |
| Final repair request receipt | `a8441dd7894294a6ab8d5a42a4f653d690ee488f0bb297fdf6be3522fa4535ae` |
| Terminal qualification receipt | `1dcf635f8601e07a193cb153c64850cfcd22e9532e71ebe18650601863ba3cd0` |
| Assembly receipt | `d2dc4cd475c5c8ad070795ccf4c09396233119cf83497a7c079e93917a55d190` |
| Held checkpoint receipt | `a0b8bce32dfd602851ff3497cc810c29881dd44c36eed0ca213d21fe1d3fb476` |
| Counts-only Census comparison | `b87d8a8eb3ae304a0713c3217a82c58e28b13b5e2d6a9539e3f81c38037bd244` |

The execution ledger is under `artifacts/synthetic-naics/scale-2022-wave10-execution/`. The terminal qualification is `qualifications/w010-r3-repair/`. The held checkpoint is at `releases/009ecdd7af16aca2597648103ddbe7a7d9ede180524498488e4b24d4cc0e7ce8/`. The counts-only comparison is under `artifacts/synthetic-naics/scale-2022-wave10-handoffs/round-3/`.

The project test suite passed 912 tests. The Wave 10 adapter passed independent whole-change review, Ruff and Git whitespace checks. The live opening verified the full signed history against the archived attempt frame.

The verified-ledger replay reproduced the assembly, held corpus, report and receipt bytes. A fresh isolated comparator process reproduced the counts-only comparison byte for byte. The replay confirmed all 22,230 predecessor rows and the 2,486 Wave 10 additions.

## Plan 16 Wave 10 requalification and initial Wave 11 export

[Plan 16](plans/16-synthetic-naics-2022-wave-10-requalification.md) cleared the sole Wave 10 activity hold for `334418` under Plan 4's single-activity exception. Independent source review found that the frozen definition and all five eligible index entries support populating prepared printed circuit boards with electronic components. The memory-board, plotter-controller and modem references concern the resulting products. The separate activity audit confirmed coverage for all 25 retained descriptions. Five incumbents had exact labels from both independent blind reviewers, and four directly described component loading.

The scope qualification used zero generation requests. All 24,716 descriptions across 1,000 codes and all 27,057 historical attempts were preserved, including all 22,230 predecessor rows, both protected `623990` witnesses, and all 18 accepted witnesses across 16 resolved recurring pairs. The scoped replay preserved the original rate denominators and signed pair annotations. There are 284 quota gaps in the qualified codes and 300 Wave 11 slots. Model fitting remains out of scope.

The independent reviewer rebuilt the held checkpoint in a fresh process and reproduced the scoped qualification, assembly, continuation, report and receipts. A fresh isolated Census comparison against the final authenticated selection reproduced the following counts byte for byte.

| Census comparison arm | Role | Records | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The Wave 11 design covers the 12 remaining codes in the frozen manifest. The independent design auditor verified 36 activities and 36 close-code contrasts against the frozen eligible references. The audit binds the exact design, run directory, independently replayed pass and frozen inputs.

Wave 11 opened at initial request export with 12 manifest-ordered batches and 300 unique requests. Each code has 8 short, 9 compact, 5 owner-style and 3 close-code requests. A fresh dispatcher process reopened the seal and verified its receipt and all 15 payloads byte for byte. Wave 11 response generation and qualification remain pending under Plan 4.

| Evidence under `artifacts/synthetic-naics/scale-2022-wave10-requalification/` | SHA-256 |
| --- | --- |
| `target-qualification/receipt.json` | `2076e8a4011c7aab2de8d0da01c6bf6d88b7765f759ca15c689e26943f01530f` |
| `assembly/receipt.json` | `4cb64342d966413a9bc5a4fc024fa5f9f7ebbf2275787274172825f0db0a96bc` |
| `qualification/receipt.json` | `b70258b255a0431aaee748ff09176c8ae45475db0ac825fe8041f15f09e3fce3` |
| `qualification/comparison.json` | `ab00742c9f6ce41a78eef108dd6ae3482d401bfb801e6ab81c7c96d7a13b39e5` |
| `replay-approval.json` | `b4926273de390d014d4dc3b5c3c0bdeb903aa9ab6ecd6aeecc97b93eb27fffbd` |
| `scoped-pass/receipt.json` | `75247fdd5935af2194fff10a1fa6bdd8ab3ec2a1711958660d0ee0e941ea1b28` |
| `operator/wave11-design-audit.json` | `26f4b4155de3528660c1a5dba1280b1b8dcaee6aee78a593e9495691689b5a88` |
| `wave11-initial/receipt.json` | `da0280bd4deeaa44ae8820b12a78bd5cf3c65052dd6f0e7235db05ad8252bef9` |

The full project suite passed 1,004 tests at the reviewed dispatch checkpoint. After the final custody safeguards and approval pins, all 166 tests for the affected qualification, release and CLI modules passed. Whole-change review and scoped re-review closed the custody findings before export.

## Wave 11 generation and qualification

Wave 11 passed Plan 4 and filled all 300 slots across its 12 codes. Three generation workers completed the 300 verified initial requests. All 300 descriptions passed mechanical screening. Independent blind teams reviewed all 300 primary descriptions and the 48-description overlap, with 47 agreements and one independently adjudicated disagreement.

| Initial review format | Exact labels | Reviewed | Exact rate |
| --- | ---: | ---: | ---: |
| Short phrase | 91 | 96 | 94.79% |
| Compact description | 108 | 108 | 100% |
| Owner style | 60 | 60 | 100% |
| Close code | 36 | 36 | 100% |
| All formats | 295 | 300 | 98.33% |

The five broader or ambiguous assignments were short phrases. The independent activity audit confirmed 293 of 295 exact-labeled rows and verified three distinct activities for every code. The seven remaining Wave 11 slots qualified for one bounded, quota-only repair tranche. Two independent blind reviewers agreed on all seven repair assignments, each exact. The activity auditor confirmed all seven repaired descriptions. Wave 11 used 307 attempts and 55 secondary reviews, with one adjudication and no third tranche. The first-round denominators and rates remain fixed.

The final qualification passed all 11 wave-rate gates and all 1,012 activity-coverage checks. All 16 recurring pairs remain resolved with 18 accepted witnesses. The cumulative selection contains 25,016 descriptions across all 1,012 codes, preserving the 24,716 Plan 16 rows. All 284 remaining quota gaps precede Wave 11, so the local corpus retains partial status under Plan 4's 25,300-slot criterion. The rates measure model-assisted label judgments on the generated descriptions. Model fitting remains out of scope.

| Cumulative inventory | Count |
| --- | ---: |
| Attempts and generated responses | 27,364 |
| Mechanically eligible and reconciled | 27,324 |
| Exact labels across the attempt history | 26,699 |
| Admitted descriptions | 25,016 |
| Short phrase | 7,929 |
| Compact description | 9,054 |
| Owner style | 5,009 |
| Close code | 3,024 |

| Census comparison arm | Role | Records | Exact matches | Near duplicates |
| --- | --- | ---: | ---: | ---: |
| Baseline | Validation | 4,042 | 0 | 0 |
| Baseline | Test | 3,013 | 0 | 0 |
| Augmented | Validation | 4,042 | 0 | 0 |
| Augmented | Test | 3,013 | 0 | 0 |

The isolated comparison was clear across both arms and roles. The evidence records counts only. The augmented arm checked the full 25,016-description selection.

| Evidence | SHA-256 |
| --- | --- |
| Initial request receipt | `da0280bd4deeaa44ae8820b12a78bd5cf3c65052dd6f0e7235db05ad8252bef9` |
| Initial qualification receipt | `6eb1d73bf184780b4cc8acca7b20144a35d9d0cfe9c11126e60f966e603b6063` |
| Repair request receipt | `38f9e05796468ad1b4e9c8be53afe01e7178790a774a8701d7b8f39f31188c22` |
| Terminal qualification receipt | `6990e17ab0ede78919a50913679d9506cc2832ed745828abc21274e24dc1a2cc` |
| Counts-only Census comparison | `eb4d56241d464f9df257e3a4404f659830bf3582e93362e24724b046f758e9cc` |
| Final local corpus | `0e365d941695d06d13c91f0e6e3910b3674321eab4de24a144f882c71f5e68b6` |
| Final local checkpoint receipt | `458cfa030090df7d0d0fef76a68087bde9b2e9ecd071e71a6ab4fb9c14deac2f` |

The Wave 11 ledger is under `artifacts/synthetic-naics/scale-2022-wave11-execution/`. Terminal qualification is under `qualifications/w011-r2-repair/`. The local report and corpus are at `releases/f19335b4cab788442ff1462b599615bfcddead31e4e1c8e8f0b59d0a50e90d13/`. The counts-only comparison and operator checkpoints are under `artifacts/synthetic-naics/scale-2022-wave11-handoffs/round-2/`. Generation and review receipts identify the separate Codex workers and record inherited model routing and effort. Exact model variants were unavailable.

A second build from the verified ledger reproduced the assembly, corpus, report and receipts byte for byte. A fresh isolated comparator process reproduced the counts-only comparison. The replay confirmed that all 24,716 predecessor rows were retained field for field and all 300 Wave 11 slots were filled.

Independent data validation reconciled the saved corpus to the manifest, terminal qualification and report. It checked normalized uniqueness, the required format allocation for each Wave 11 code, the 284 inherited gaps and the preserved evidence for `334418` and `623990`. The validation record is `artifacts/synthetic-naics/scale-2022-wave11-handoffs/validation_report.md`.

The full project suite passed 1,026 tests with the pinned comparator dependencies. The affected adapter tests, Ruff and Git whitespace checks also passed. Independent review cleared the historical scoped-custody fix.

## Plan 4 closeout

On 2026-12-08, the owner closed the scale run at **25,016 verified descriptions across all 1,012 detailed 2022 NAICS codes** and deferred the 25,300-description target. This is the final local snapshot for the run. Its release status is `partial`, with 284 unfilled slots across 108 codes. The counts-only Census comparison records zero exact matches and zero near duplicates in both validation and test for both arms. Model fitting remains out of scope.

The quota audit reconciled the missing slots to the sealed corpus, qualification and release report. At most 163 fit within unused original per-code repair caps at perfect admission yield. Filling the other 121 requires a new allowance covering 45 codes. The local audit is recorded in `artifacts/synthetic-naics/scale-2022-quota-audit/validation_report.md`. [Deferred target](deferred_items.md#4-synthetic-naics-2022-pairs--2026-12-06)
