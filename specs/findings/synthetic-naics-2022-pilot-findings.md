# Synthetic NAICS 2022 pilot findings

**Decision · December 5, 2026.** Scale synthetic generation using the revised activity plans. The second attempt met the 480-of-600 screening floor, 90% overall and 80% per-format exact-label thresholds, and the activity-diversity requirement. Fitting remains pending. [Approved pilot design](../completed/synthetic-naics-2022-pairs.md)

## Cohort and methods

| Group | Six-digit codes | Boundary tested |
| --- | --- | --- |
| Baking and retail | 311811, 311812, 311813, 445291 | Bake on premises, manufacture for resale, manufacture frozen products, and retail goods baked elsewhere |
| Freight | 484110, 484121, 484122, 484220, 484230 | Metropolitan radius, load consolidation, and ordinary versus specialized cargo |
| Design and site services | 541320, 541330, 541360, 541370, 561730 | Professional design, geophysical measurement, land surveying, and landscaping work |
| Computing | 541511, 541512, 541513 | Custom software, integrated systems design, and operation at the client site |
| Infrastructure and construction materials | 237310, 238210, 238310, 327320, 423320 | Civil construction, trade work, ready-mix manufacturing, and wholesaling |
| Definition-only | 112130, 541120 | Scope supported by the Census definition without eligible index phrases |

The generator was `gpt-6.2-sol` through Codex collaboration, with the default low reasoning effort and prompt revisions `v1` and `v2`. The runner does not expose a sampling seed or temperature. The frozen mix was 192 short phrases, 216 compact descriptions, 120 owner-style descriptions, and 72 close-code descriptions. New York DBE aggregate wording patterns informed the formats. Generation and review used the eligible Census projection only. The projection retained 629 cross-reference section introductions containing only boilerplate. It excluded cross-reference entries and illustrative examples from the definition channel.

For each attempt, the seed `20221205` selected six eligible candidates per code with all formats represented. Separate Codex reviewers using `gpt-6.2-astra` and `gpt-6.1-sol` saw their own packet of descriptions and the eligible 2022 Census codebook. The second pass covered every sampled close-code item and one other item per code. The two passes agreed on all 49 overlap items in attempt 1 and all 48 in attempt 2. The second attempt contained 144 normalized descriptions absent from the first packet.

## Observed results

| Measure | Attempt 1 | Attempt 2 |
| --- | ---: | ---: |
| Attempted active slots | 600 | 600 |
| Generated active descriptions | 600 | 600 |
| Mechanically eligible | 600 of 600 | 600 of 600 |
| Overall exact | 142 of 144 (98.6%) | 144 of 144 (100%) |
| Short phrase exact | 34 of 36 (94.4%) | 37 of 37 (100%) |
| Compact description exact | 43 of 43 (100%) | 49 of 49 (100%) |
| Owner-style exact | 40 of 40 (100%) | 34 of 34 (100%) |
| Close-code exact | 25 of 25 (100%) | 24 of 24 (100%) |
| Codes with two or more distinct activities | 20 | 23 |
| Codes meeting a definition-limited exception | 1 | 1 |
| Decision | Revise | Scale |

Both attempts had zero mechanical rejections, generation errors, and recurring code-pair confusions. The two initial non-exact items were broader or ambiguous short phrases. One described local freight without identifying transport by truck (484110). The other named non-lawyer real estate signings without establishing a notarial office (541120). The exact-label inventory excludes both outcomes. Of the 456 eligible candidates outside the final sample, 126 carried an earlier judgment (125 exact, one ambiguous) and 330 had mechanical clearance only. The final accuracy denominator remains its 144 fresh judgments.

The first activity audit found that changing a job destination or freight packaging did not establish a distinct activity for 327320, 484110, and 484121. The second attempt generated 75 replacement descriptions for those three codes and carried 525 active slots forward. The resulting evidence distinguished steel-fiber, air-entrained and pervious concrete mixes for 327320. For 484110 it distinguished dock transfers, liftgate deliveries and local trailer shuttles. For 484121 it distinguished forklift-handled pallets, hand-unloaded cartons and sealed-trailer drop-and-hook service. Code 112130 met its frozen exception with one composite activity, raising cattle for both milk and meat production.

All 24 codes had 25 eligible active candidates in the final attempt and six exact judgments on their six sampled descriptions. Combining screening yield with reviewed exact-label rates projects 25 candidate slots per code for 25 accepted examples. The first attempt projected 30 for 484110 and 541120 and 25 for the other codes. These are point estimates based on six judgments per code. Review was model-assisted in both passes, and agreement may reflect shared model errors. The results support scaling within the tested design. Accuracy on independently sourced business descriptions remains unmeasured.

## Source and receipt checks

| Pinned input | SHA-256 |
| --- | --- |
| [2022 Census descriptions](https://www.census.gov/naics/2022NAICS/2022_NAICS_Descriptions.xlsx), sheet `2022_NAICS_Descriptions` | `6222c4d87dcf984970e0ff8a49862ed54b546b089d03956be3f285900cd3d66c` |
| [2022 Census index](https://www.census.gov/naics/2022NAICS/2022_NAICS_Index_File.xlsx), sheet `2022NAICS` | `6506b37b9546dd9cec1f8b79e0b38b68e547a5cce5fd6f8332d35024dbd6cd63` |
| [Frozen index roles](https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/conf/data/index_roles.csv) | `05099381db725244b54ee263222933568f82fd5b212064697e8c7b2cfa6e8a3a` |

The source projection authenticated 1,012 detailed definitions and 20,373 index entries across 1,010 codes. Of these index entries, 13,318 were in the examples or training roles. The separate integrity audit used the pinned upstream `verify_role_leakage` method with the eligible active descriptions appended to the incumbent text. It found zero exact and zero near matches among 4,042 validation and 3,013 test entries in both attempts. The incumbent baseline also returned zero. Protected phrases stayed within the audit process.

| Artifact digest | Attempt 1 | Attempt 2 |
| --- | --- | --- |
| Prepare receipt | `9a6eb105cb25ac47109c2307d9bcd809b045555190d604ad55f9e8da3dbf0eb7` | `88bbff9aea9a2f4a553afb8882f5dbf6ccc12ca39e4ae6dc2f330081d8b4143c` |
| Blind review receipt | `122a844393ace7bdccabac6f65d8159c15100e06677a3fbdac2680d220ebef45` | `cb892a0286752961e89e4f712aae978bea643271c53ecb9d21a8565ec3c937ca` |
| Census comparison receipt | `05997040f1a1bca5673bd91705dce8f73f0cc3bddc49a301eee2e4094be70613` | `b921c31102dcb41bef1a8b8559b97d2c2b70aaa2095de74f641dbeb44d39eec2` |
| Report JSON | `a091544dbfb5a58485b438f9ecf5075f72da20f5fb4b44fd13d481ca310306bb` | `6a595ac6e09092b9f030e6fc01c8c9a175206c7ed754005cb9a714cd315927dc` |

Local study records are under `artifacts/synthetic-naics/pilot-2022/`. Each attempt contains its frozen requests, ingestion receipts, candidate history, blinded packets, locked judgments, activity checks, digest-bound comparison, and versioned report. Replaying the final report with the same evidence returned the same immutable report. The Census comparison is clear. The applicable fitting checks and ITA model comparison remain separate from this data decision.
