# Synthetic 2022 NAICS Wave 5 Requalification Implementation Plan

> **For agentic workers.** Use subagent-driven-development. Execute the tasks in order and record the evidence for each checkpoint before proceeding.

**Goal.** Resolve the 28 Wave 5 activity holds and allow only the initial Wave 6 request export after a verified qualification and a replayed zero-match Census comparison.

**Architecture.** Bind a new, bounded continuation to the immutable Wave 5 stop. Use an independent source audit to decide whether each code can substantiate distinct work or qualifies for the existing single-activity exception. Use fresh requests for the distinct-work tests and the existing office-retail quota gaps. Reuse independently confirmed incumbents for the other scope exceptions.

**Tech stack.** Python, Polars, pytest and the pinned Census role verifier.

**Spec.** [Plan 4 scale requirements](completed/4-synthetic-naics-2022-pairs.md), [Wave 5 findings](../synthetic-naics-2022-scale-findings.md#wave-5-qualification), and [Plan 7 continuation precedent](completed/7-synthetic-naics-2022-wave-4-requalification.md).

## Global constraints

- Use the retained `naics-scale` worktree at `0a2412a` or a descendant. Store new local evidence under `artifacts/synthetic-naics/scale-2022-wave5-requalification/` in the main checkout. Verify the parent in place and preserve its bytes, the 1,012-code manifest, the prior first-round denominators, the two spent Wave 5 repair rounds, all attempts and all review history.
- Use one fixed cohort of **36 requests**, with zero top-ups and no ordinary Wave 5 repair rounds. Target only the slots stated below. Hold if the design, fresh cohort, final selection or replay fails a gate.
- Expose Census evidence only as aggregate role and arm counts and artifact-level digests. Keep held-out text, match identities, similarity, row hashes, match attribution, per-code match counts and match-derived reviewer or generation guidance inside the isolated verifier. Suppress protected failure details.
- Keep fitting and embedding generation out of scope. The execution boundary is initial Wave 6 request export. Later Wave 6 work requires its own continuation.

## Review focus

- An independent preflight must refuse unsupported or unsigned activity designs, including an exception asserted solely because two repair rounds failed.
- A row mentioning repair work or seed as a crop destination can fail the activity test despite an exact code label.
- An approved exception can fail when its selected supporting rows are missing, mislabeled or rejected. Repeated labels from a superseded design cannot substitute for row evidence.
- A clean aggregate comparison cannot override lost witnesses, carried-history changes or an incomplete role comparison.
- A cached Wave 6 export must replay the current ancestry and refuse stale or altered receipts just as a fresh export does.

## Decisions

- The owner approved moving forward with a targeted design following the Wave 5 stop. The proposed execution scope below uses the existing single-activity exception rule code by code, bounds fresh generation to 36 requests and uses a hold on any Census match.
- The design adds two selected witness rows per approved family as a minimum. For distinct-work codes and `459410`, the required witnesses must come from the new cohort.

## Task 1. Bind the Wave 5 stop and independently audit the redesign

- [ ] Reopen the Plan 7 dispatch through its verified context. Match `dispatch/qualifications/w005-r3-repair/receipt.json` to `51a65549d8d4cc6d6f7239eae1a47ee54eaf77d49734878b6fbc6009b2fc9a5b` and verify all four files under `operator/wave-5/cumulative/493120166b716479a906d2fc62c43ec81e7fdc6120225684b3f9ee3a0b757fad/` against the findings. Verify 12,433 selected rows, 500 opened codes, 67 opened gaps, exactly the 28 exhausted codes listed in this plan, no failed rate wave and no open recurring pair. Verify the held comparison digest `a36696270c7d0d59e9500b7f54d91ed74e303ca1b7513dd0456e7f5edbf4b30b`. Confirm the original next-wave inventory is 100 codes and 2,500 slots.
- [ ] Verify `scale-2022/references.parquet` in the main artifact root against SHA-256 `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125`. Use only the eligible projection for design and contrast reviews. Read the final Wave 5 activity decisions by code. Commission an independent preflight from a reviewer who did not draft the design and will not generate descriptions. Bind the preflight to the stop, reference and design digests. Require affirmative review of all 28 decisions, including source locators, work boundaries and contrast facts for the three dual-family codes. Hold before packet export on any unsupported decision. Record the specific blocker for review.
- [ ] Audit the following distinct-work hypotheses. For `111199`, require the second family to show production of viable planting seed through explicit seed-stock management and germination or varietal-purity controls. A row that merely sells or designates the same grain for planting fails. For the dealers, require new-vehicle sales and delivery of substantive in-house mechanical diagnosis or repair. A parts counter, incidental prep or referral alone fails. Use `115113` for the establishment growing its own seed crop versus a contractor mechanically harvesting another grower's crop. Use `811490` for new-vehicle sales with a repair operation versus repair-only work. Independently verify definition locators 123 and 1987 for those contrasts.

| Code | Family A | Family B | Eligible support |
| --- | --- | --- | --- |
| `111199` | Grow and harvest grain for commodity sale | Produce planting stock with distinct seed-lot controls | Definition 19 and Index 26–29 |
| `441222` | Retail boats as the establishment's primary activity | Sell new boats and operate a shop performing marine repair | Definition 1074 |
| `441227` | Retail motorcycles or ATVs as the establishment's primary activity | Sell new motorcycles or ATVs and operate a shop performing mechanical repair | Definition 1075 |

- [ ] Audit the 25 possible scope exceptions below individually. Each row proposes one core activity and names the distinction that failed in Wave 5. The number in the last column is a row in `2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions`. Check all eligible index entries for corroboration and counterexamples. Record which alternatives were considered, why they describe the same work or fall outside supported scope, and the eligible locators for the signed exception. For `459410`, audit office retail as a single activity under the eligible definition. Require affirmative eligible support before using any proposed independent service, including ticket selling. A failed exception review holds the design. No other code inherits an exception.

| Code | Proposed core activity | Distinction assessed | Definition row |
| --- | --- | --- | ---: |
| `111130` | Grow dry peas, beans or lentils | Crop type and intended use of harvested seed | 10 |
| `111320` | Grow fruit in producing non-orange citrus groves | Fruit species | 28 |
| `111334` | Grow non-strawberry berries for fruit | Species and plant form | 33 |
| `423690` | Merchant wholesale of eligible electronic parts or equipment | Components and finished electronic equipment as inventory | 953 |
| `423710` | Merchant wholesale of hardware and tools | Fasteners, cabinet hardware and handtools as inventory | 956 |
| `423720` | Merchant wholesale of plumbing or hydronic supplies | Plumbing stock, heating equipment and fixtures as inventory | 958 |
| `423730` | Merchant wholesale of warm-air and air-conditioning supplies | Heating and cooling equipment as inventory | 960 |
| `423740` | Merchant wholesale of commercial refrigeration equipment | Refrigerated cases, freezers and ice machines as inventory | 962 |
| `423810` | Merchant wholesale of machinery for eligible construction, mining or logging uses | Machine types and buyer industries | 965 |
| `423820` | Merchant wholesale of farm or garden machinery | Farm, lawn and garden uses | 967 |
| `459410` | Retail new office supplies, stationery and qualifying office assortments | Inventory mix within the retail establishment | 1186 |
| `459910` | Retail pets, pet foods or pet supplies | Live animals and packaged goods as inventory | 1194 |
| `485111` | Run one scheduled local passenger system with multiple modes | Mode combinations and service territories | 1246 |
| `485119` | Run scheduled local transit in an eligible single mode | Propulsion, guideway and equipment type | 1249 |
| `517121` | Buy network access or capacity and resell telecommunications | Wired and wireless transmission, with no facility operation | 1395 |
| `524128` | Initially underwrite eligible direct insurance policies | Risks insured and terms of coverage | 1467 |
| `524130` | Assume risks initially underwritten by another carrier | Mortality and marine loss exposure | 1469 |
| `524210` | Arrange sales of carrier-issued insurance or annuities as an agency or brokerage | Contract types and sales roles within the agency function | 1472 |
| `532412` | Rent or lease eligible heavy equipment without operators | Machines and end uses | 1536 |
| `532420` | Rent or lease office equipment | Machinery and furniture as leased assets | 1538 |
| `532490` | Rent or lease eligible nonconsumer equipment | Agricultural, manufacturing and theater inventories | 1540 |
| `533110` | License use of eligible intangible assets for a fee or royalty | Patents, marks and franchise rights as licensed assets | 1544 |
| `622210` | Provide licensed inpatient hospital diagnosis, treatment and monitoring | Diagnoses and patient populations within the same inpatient service | 1822 |
| `713950` | Operate bowling facilities | Bowling formats and lane configurations | 1922 |
| `812331` | Supply laundered textiles under rental or service contracts | Linens, gowns and diapers as supplied stock | 2008 |

## Task 2. Freeze and qualify one bounded cohort

- [ ] Add a Wave 5 continuation in `src/labor_market_embeddings/synthetic_naics/scale_wave5.py`, using `scale_wave4.py` as the custody precedent. Register the cohort stage through `scale_cli.open_ledger`. In `tests/synthetic_naics/test_scale_requalification.py`, first prove the command refuses an unsigned, incomplete or changed design, any extra slot, and reuse of a prior request ID. Require a valid fixture to export precisely the slot table below and idempotently reread that same receipt. Bind the new revision and new request and candidate IDs to the signed preflight. Run the focused tests red before implementation and green before live export.
- [ ] Export the following fixed slots. Slots 14–17 and 18–22 for `459410` are the nine target quota gaps from the stop. Keep the other 58 opened gaps outside this cohort.

| Codes | Activity | Slots | Short | Compact | Owner | Close | Total |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Each of `111199`, `441222`, `441227` | A | 1, 2, 9, 18 | 2 | 1 | 1 | 0 | 4 |
| Each of `111199`, `441222`, `441227` | B | 3, 10, 11, 19, 23 | 1 | 2 | 1 | 1 | 5 |
| `459410` | Audited office retail | 14–22 | 0 | 4 | 5 | 0 | 9 |
| **Total** | | | **9** | **13** | **11** | **3** | **36** |

- [ ] Record a response or explicit failure for every request. Screen against eligible references and the full prior attempt history, including rejected and superseded attempts. Require at least 29 of 36 mechanically eligible. Blind primary-review every eligible response with the full eligible 2022 codebook. Independently second-review all eligible close-code rows plus one seeded eligible non-close row per code using the existing rule and seed `20221205`. Lock both passes and adjudicate all disagreements independently. Require at least 90% exact overall and 80% in each format on reconciled eligible denominators. Hold on an empty format, missing review or unresolved disagreement. Preserve historical first-round rate records.
- [ ] Independently audit the new exact-reviewed rows against the work shown and the signed design. Require at least two fresh selected rows per family for each distinct-work code, including its independently second-reviewed exact slot 23 boundary witness. Require at least two fresh selected office-retail rows for `459410`. Require at least two independently reconfirmed, exact-reviewed selected incumbents per other signed exception, using their frozen labels and row-level audit evidence. Use the two lowest occupied slots with qualifying evidence for each of those exceptions. Bind new witness decisions to the original row lineage. Preserve the prior activity audit and record a separate requalification decision.
- [ ] Assemble the proposed snapshot using fresh eligible, exact-reviewed, activity-confirmed rows in their own slots. Allow replacements only in the specified occupied slots for the three distinct-work codes and additions only in the nine `459410` gaps. Preserve an incumbent wherever no qualifying fresh row takes its slot. Verify byte-equivalent row values outside that delta, normalized uniqueness and every selected witness. Record lawful quota gaps explicitly. Re-evaluate confusion across the full historical and fresh judgment chain. Require zero open pairs under Plan 4's witness rule. Hold if a new collision would change an unauthorized slot or a pair cannot close within the fixed cohort.

## Task 3. Reproduce the counts-only comparison and verify the opening gate

- [ ] Reproduce the Wave 5 held comparison using the verified parent and replay the proposed snapshot with `scale_release.run_comparison(candidates_path, template_path, data_dir, roles_csv, upstream_repo)` in fresh isolated processes. Use the pinned verifier at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9` and the original role inputs and threshold. Require 4,042 validation and 3,013 test queries per arm. For both arms and both roles require zero exact and zero near matches. Any positive count or incomplete evidence holds the candidate. This plan authorizes a single cohort and no Census-guided regeneration or contributor-exclusion cycle.
- [ ] Cold-replay the proposed assembly, report and comparison independently. Require byte-identical artifacts, matching aggregate digests, exact historical row and rate custody, 28 current activity passes with all witnesses still selected, zero open recurring pairs and a complete quota accounting. Publish a new digest-bound pass receipt only after independent verification. Record a hold otherwise and leave the parent qualification intact.
- [ ] Register the verified continuation dispatcher through `scale_resume.py` and `scale_cli.open_ledger`. Bind request access to the pass, its exact parent and all new verified dependencies. In `tests/synthetic_naics/test_scale_requalification.py`, `tests/synthetic_naics/test_scale_release.py` and `tests/synthetic_naics/test_scale_cli.py`, prove refusal on unsupported rows or lost witnesses, changed carryforward, positive or incomplete Census counts, wrong wave or round, and missing, stale, swapped or altered evidence on fresh and cached export. Prove the valid fixture opens only `w006-r1-initial`. Use fictional strings for comparison tests.
- [ ] Run `POLARS_MAX_THREADS=4 .venv/bin/pytest -q tests/synthetic_naics/test_scale_requalification.py tests/synthetic_naics/test_scale_release.py tests/synthetic_naics/test_scale_cli.py`, `NAICS_EMBEDDER_REPO=/Users/lowell/Projects/naics-embedder PYTHONPATH=src:/private/tmp/synthetic-naics-upstream-audit-deps POLARS_MAX_THREADS=4 .venv/bin/pytest -q` with the pinned verifier dependencies available, and `git diff --check`. Require all green and a separate whole-change review. On verified pass, export only initial Wave 6 requests in manifest order. Verify 100 batches and 2,500 slots and read back the receipt in a new process. On hold, verify that no Wave 6 request directory exists. Record the disposition, aggregate evidence and `fitting_status = "out_of_scope"` in the [findings](../synthetic-naics-2022-scale-findings.md) and update the [existing deferred item](../deferred_items.md).
