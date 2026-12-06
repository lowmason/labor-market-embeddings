# Targeted synthetic 2022 NAICS wave 1 requalification

**Status: COMPLETE (2026-12-06)** — Plan 5 recorded a pre-generation audit hold. [Requalification findings](../synthetic-naics-2022-wave-1-requalification-findings.md)

Wave 1 stopped after both authorized repair rounds. Its initial screen retained 2,499 of 2,500 requests and reviewers assigned the exact label to 2,390 of the 2,499 eligible descriptions. The final snapshot admitted 2,486 rows across 100 codes, but the activity audits for `312112` and `561520` remained open. The approved approach is to requalify those two codes with 50 fresh requests in a continuation of the scale run. A full opening-wave rerun would repeat the review of 98 codes whose activity audits cleared. [Scale findings](../synthetic-naics-2022-scale-findings.md)

The scale target remains 25,300 synthetic descriptions. The 50 requests compete only for the two codes’ existing slots. Model fitting, embedding generation, ITA evaluation, dataset publication, and generation for waves 2–11 are outside this requalification. The continuation follows the approved scale plan wherever this spec gives no new rule. [Scale plan](../plans/completed/4-synthetic-naics-2022-pairs.md)

## Activity designs

Use the scale run’s frozen eligible 2022 Census projection. The descriptions and eligible index entries supply generation grounding. Use the Census Manual to verify classification boundaries. Generation and review handoffs use the existing role and text restrictions, including NY DBE aggregate style guidance and the exclusion of protected Census phrases, benchmarks, and firm-authored text. [Parent design](synthetic-naics-2022-pairs.md)

In the tables below, **Descriptions** means `2022_NAICS_Descriptions.xlsx`, sheet `2022_NAICS_Descriptions`, and **Index** means `2022_NAICS_Index_File.xlsx`, sheet `2022NAICS`. [Census workbook directory](https://www.census.gov/naics/)

### 312112 Bottled Water Manufacturing

The Census definition covers establishments that primarily purify and bottle water, including naturally carbonated water. The proposed split describes two mutually exclusive finished products within that scope. The broader definition supports still water by implication and explicitly includes naturally carbonated water. [2022 Census Manual, p. 155](https://www.census.gov/naics/reference_files_tools/2022_NAICS_Manual.pdf#page=166)

| Activity | Required facts in the description | Eligible Census grounding |
| --- | --- | --- |
| Purify and bottle plain still drinking water | The establishment purifies and bottles the water, and the finished product is affirmatively still or noncarbonated. | Descriptions row 351 |
| Purify and bottle plain naturally carbonated water | The establishment purifies and bottles the water, and the finished product retains naturally occurring carbonation. | Descriptions row 351 and Index rows 3234 and 3236 |

Both activities use unflavored water. The words “spring,” “mineral,” and “sparkling” by themselves cannot establish the required carbonation state or its origin. Container size, water source, and sales channel can vary within an activity.

Use the three close-code slots to isolate three different facts. Naturally occurring versus added carbonation distinguishes `312112` from `312111`. Plain versus flavored water also distinguishes `312112` from `312111`. Purifying and bottling in-house versus bottling purchased purified water for wholesale distinguishes `312112` from `424490`. The eligible source is Descriptions rows 350, 351, and 1023.

### 561520 Tour Operators

Use a cited single-activity scope exception for **arranging and assembling a complete tour from multiple travel services**. Each description must affirm that the establishment assembles the tour. Itineraries, components, customers, and direct or agency sales can vary within the activity. Census includes both travel and wholesale tour operators under the same definition. The eligible source is Descriptions row 1684 and Index rows 17520 and 17521. [2022 Census Manual, p. 486](https://www.census.gov/naics/reference_files_tools/2022_NAICS_Manual.pdf#page=497)

| Close code | Fact that distinguishes the tour operator | Eligible Census grounding |
| --- | --- | --- |
| `561510` Travel Agencies | Assembles the establishment’s own tour. An agency sells travel, tours, or accommodation as an agent. | Descriptions rows 1682 and 1684 |
| `561599` All Other Travel Arrangement and Reservation Services | Assembles a tour from multiple services. The alternative provides stand-alone arrangements or reservations. | Descriptions rows 1684 and 1687 |
| `487110` Scenic and Sightseeing Transportation, Land | Assembles a tour with travel services beyond a scenic land ride. The alternative primarily provides sightseeing transportation. | Descriptions rows 1283 and 1684 |

### Audit required before generation

The independent design audit on 2026-12-06 (actor `activity_audit`) confirmed the two water activities and the tour-assembly scope exception. The auditor verified that the water split rests on mutually exclusive finished products within the same purification-and-bottling scope. Still water is supported by the general definition and the two eligible index entries describe the same naturally carbonated activity. The auditor also verified the added-carbonation, flavoring, and purchased-water wholesale boundaries.

An auditor independent of the design and generation must confirm that the two water products are substantively distinct under the parent design and that the eligible locators support both. Check the tour-operator scope exception and the close-code facts at the same stage. Freeze the approved activities, contrasts, and locators with a written auditor decision before exporting generation requests. Bind the auditor identity and decision to the exact design and eligible-reference digests in the continuation. An inconclusive or negative water verdict holds generation. A cited single-activity exception for water purification and bottling is the fallback only after explicit user approval and independent audit before a new design freeze. Scores from generated rows cannot determine which design applies.

## Cohort and quality checks

Use one fresh cohort and a new prompt revision. Record a response or explicit error for each request. There are no automatic top-ups or further repair rounds for these two codes within this requalification. Prior attempts and both spent repair rounds stay in the history.

| Code | Short phrase | Compact description | Owner-style | Close-code | Requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| `312112` | 8 | 9 | 5 | 3 | 25 |
| `561520` | 8 | 9 | 5 | 3 | 25 |
| **Total** | **16** | **18** | **10** | **6** | **50** |

As a design default, allocate the water requests as **13 still and 12 naturally carbonated**. Allocate still and naturally carbonated respectively as 4 and 4 short, 5 and 4 compact, 2 and 3 owner-style, and 2 and 1 close-code. Pair the added-carbonation contrast with naturally carbonated water and the other two contrasts with still water. Freeze activity assignments before generation.

1. **Mechanical screen.** Reuse the scale normalization, eligible-reference near-copy rule, and global duplicate rules. Require at least **20 of 25** eligible fresh requests for each code. Count all 25 locked slots per code in this denominator, including generation errors and rejections. Compare with historical text, including retired attempts. A fresh description that duplicates its own code’s historical text is ineligible. A normalized text associated with multiple codes triggers quarantine under the global rule.
2. **Blind classification.** Primary-review all eligible fresh rows using the full eligible six-digit codebook. Second-review all eligible close-code rows and one seeded eligible non-close row per code where available, using the scale seed `20221205`. Use separate actor identities for generation, the two review passes, adjudication, and activity audit. Lock both passes and independently adjudicate disagreements. Reviewers receive opaque IDs and text, without intended codes, rationale, or contrast hints.
3. **Exact-label gate.** Require **90% overall** and **80% in each format** across the two-code cohort. Denominators include all required reconciled judgments for mechanically eligible fresh rows, including ambiguous, broader, and different-code outcomes. A missing required review or resolution, or a zero denominator, prevents qualification. Publish counts by code and format so the combined gate remains interpretable.
4. **Activity evidence.** Independently audit each prospect for admission after label review. Require at least **two retained, exact-reviewed and activity-confirmed descriptions per water activity**. Require retained exact-reviewed and activity-confirmed evidence of tour assembly and the approved tour scope exception. For any separately approved water exception, apply the scale plan’s exception evidence rule. Every admitted description requires affirmative row-level activity evidence.
5. **Recurring confusions.** Reassess unordered pairs using the global review history, including the prior resolution for `561510` and `561599`. Two distinct normalized mislabels for a pair trigger the existing resolution rule. A new distinct repeat after closure reopens it. A collision that removes the supporting witness also requires the pair to be reassessed. Exclude the mislabels and require a fresh, exact-labeled and independently second-reviewed close-code witness that demonstrates the boundary for each affected intended code. The same admitted selection must satisfy the confusion and activity rules within the frozen slots. An unresolved pair holds qualification.

## Continuation and release gate

Start a separate immutable continuation bound to the parent prepare receipt and manifest, the final wave 1 stop receipt, and the partial snapshot and aggregate evidence pinned in the scale findings. Verify the original stop receipt at `qualifications/w001-r3-repair/receipt.json` under the scale artifact root against SHA-256 `5babc6691f1e9ce2eb98dd8620debb8b6152d214fa785b06f4326f4779731bfc`. Preserve the parent’s stop, attempt history, original first-round rates, and published artifacts. Carry forward existing evidence for the other 98 codes only for identical candidate IDs, descriptions, and bound judgments. Recompute current eligibility against global history and report any new collision and its effects. Historical rows for the two target codes remain available for duplicate and confusion checks. Only fresh target rows may fill their slots in the continuation.

Freeze a revised wave 1 candidate assembly and rerun the isolated, counts-only Census comparison against the pinned incumbent and incumbent plus the full revised assembly. Reuse the comparison inputs pinned in the parent comparison receipt identified in the scale findings, including incumbent SHA-256 `f49795ad5d1478be158d0c9f3061eff00a312e60e42e7282dbc022574efc41c6`. Use `naics_embedder.panels.index_roles.verify_role_leakage` at `2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9`. Require coverage of **4,042 validation** and **3,013 test** entries per arm and **zero exact and near matches** for each role in each arm. Missing inputs, a stale or mismatched receipt, or a nonzero match holds qualification. Import only the verification counts and provenance digests.

Produce an aggregate report and a separate qualification receipt binding the parent stop, frozen design and audit, cohort and review evidence, revised assembly, and fresh comparison. Verify replay produces identical canonical hashes from identical inputs. Report 50 requested slots and the actual generated, screened, reviewed, and admitted counts, agreement and adjudications, rejection reasons, per-code and per-format deficits, and all gate outcomes. Quota-only deficits can carry forward within the existing caps. Unresolved diversity, confusion, evidence, or comparison failures keep wave 2 closed.

A continuation may recognize wave 1 as passing only through a verified passing requalification receipt that explicitly supersedes the identified stop **for that continuation**. The original ledger’s stop remains authoritative for the original run. Changed or missing lineage must block dispatch. A passing receipt makes wave 2 eligible for a later authorized execution step under the existing scale plan.

The implementation plan can choose the continuation’s file layout, command interface, and internal representations. It must demonstrate both the successful receipt-bound path and rejection of missing, changed, or failed evidence before any real generation is authorized.
