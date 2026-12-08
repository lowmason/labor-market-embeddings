# Revised Synthetic 2022 NAICS Wave 5 Requalification Implementation Plan

> **For agentic workers.** Use subagent-driven-development. Begin execution only after the owner approves this revised cohort and witness policy.

**Goal.** Qualify the 28 exhausted Wave 5 codes using one 36-request cohort and open only the initial Wave 6 request export if every gate passes.

**Architecture.** Use the frozen Plan 7 stop as the parent. Reuse the implementation and verification steps specified by Plan 8 with the source and slot changes below. Bind each new artifact to the approved revision and its independent preflight.

**Tech stack.** Python, Polars, pytest and the pinned Census role verifier.

**Spec.** [Plan 4 scale requirements](completed/4-synthetic-naics-2022-pairs.md), [Plan 8 implementation and custody requirements](8-synthetic-naics-2022-wave-5-requalification.md), and [Plan 8 preflight findings](../synthetic-naics-2022-scale-findings.md#plan-8-requalification-preflight).

## Global constraints

- Apply Plan 8's parent and history custody, counts-only Census disclosure, one-cohort limit, no top-ups, no ordinary repairs, and Wave 6 export boundary. Use the same unopened `artifacts/synthetic-naics/scale-2022-wave5-requalification/` continuation path. Fitting and embedding generation are out of scope.
- This plan replaces Plan 8's four held activity decisions and its slot and witness allocations, including the format totals and scoped write set. Follow all other Plan 8 Tasks 1–3 requirements. Preserve the original Plan 8 file and independent hold. Use the existing single-activity exception rule and all frozen historical rate and confusion decisions.
- Definitions (`D`) and index entries (`I`) refer to rows in the frozen eligible projection of `2022_NAICS_Descriptions.xlsx:2022_NAICS_Descriptions` and `2022_NAICS_Index_File.xlsx:2022NAICS`. Parent receipt, cumulative digests and references remain pinned as in Plan 8. Plan 8's source audit is pinned at `439167507f53b7451b8f0fdbc2470303d3ae441bbff671369bc759c2afb9c724`.

## Review focus

- Seed output or crop identity alone supplies one farming family. Require independently supported incumbent rows that actually show field cultivation or harvesting of the grower's own eligible crop.
- Require substantive work for the revised B families. Oil royalty trading needs the right being traded and the other party's account. Hospital outpatient service and bowling food service need the primary establishment and its actual second service to appear together.
- An incumbent may satisfy family A only after exact-judgment lineage, selection and a separate activity decision are verified. An A witness must survive the scoped replacements in the final selection.
- Cohort export must reject the superseded 36-slot schedule, unexpected replacements, and a preflight signed for a different revision. Each new B family must retain the mandatory close witness and at least one other fresh witness.
- Plan 8's frozen-history, recurring-confusion, counts-only replay and fresh and cached Wave 6 opening checks continue to apply.

## Decisions

- The owner approved revising the four Plan 8 holds on 2026-12-06. The revised allocation and incumbent witness policy require execution approval.

## Task 1. Sign the revised source and witness decisions

- [ ] Verify the Plan 8 parent, immutable evidence and next-wave inventory under Task 1 of Plan 8. Bind the prior 24 affirmative decisions to their original review and frozen source digests. Recheck every carried decision against this plan for source and scope drift. The revised approval must cover all 28 codes and explicitly supersede the four held decisions below.
- [ ] Have a reviewer independent of design and generation sign each revised activity decision. Bind the approval to the revised plan, original stop, eligible references and prior semantic preflight digests. Hold if the reviewer cannot affirm a source decision or either required family-A incumbent for a revised dual code. Independently reconfirm the required grain and other exception incumbents before opening the cohort. The reviewer must use the frozen exact labels and final row-level audits and verify occupancy, identity, description digest, judgment lineage and old activity audit. Record each new activity finding separately.

| Code | Revised decision and eligible evidence | Work required in the description |
| --- | --- | --- |
| `111199` | **Single-activity exception**. D19 and all eligible entries I24, I26–29 identify farming of eligible grains. The paired field and seed entries identify crop production. An intended seed destination or a separate seed-testing or processing business supplies no additional activity for this establishment under the eligible projection. Standalone testing is D1577/I16962 and standalone postharvest processing for propagation is D124/I571–572. | Field cultivation or harvest of the establishment's own eligible crop, including field-grown seed as a possible output. Exclude a description that only resells, tests or processes grain seed or mechanically harvests for other growers. D123/I532 supports the last boundary. Reconfirm incumbents only. |
| `533110` | **A**, assign use rights for royalties or license fees, D1544/I16764/I16769/I16772. **B**, handle trades in oil royalty interests for others, I16768. Oil royalty leasing I16767 illustrates the rights-grant side. | B must name the oil royalty interest and transaction work on another party's account. A generic oil royalty company (I16766) supplies neither fact. Use no inferred compensation, ownership, title transfer mechanics or oilfield operation. The slot 23 alternative is `523910`, D1453/I16221, principal dealing in oil royalties for its own account. `523999`, D1458/I16255, covers an oil lease broker where the object is an oil lease. |
| `622210` | **A**, licensed psychiatric or substance-abuse inpatient hospital providing treatment and monitoring. **B**, the same type of hospital operating outpatient treatment for people who return home between visits. Both use D1822. | B must show the establishment's primary staffed inpatient work and actual delivery of outpatient treatment by the same hospital. A referral, aftercare scheduling, or differences in diagnosis do not establish B. The slot 23 alternative is `621420`, D1797, a primarily outpatient operation. Clinical diagnostic services in D1822 corroborate that the original exception was too narrow. This cohort tests outpatient treatment as B. |
| `713950` | **A**, operate a bowling center. **B**, operate a bowling center and prepare and serve food on site. Both use D1922. | B must show substantive food service by the same establishment and actual lane operation as its primary business. Packaged concessions, vending and a separate tenant supplying meals do not establish B. The slot 23 alternative is `722513`, D1956, an establishment primarily providing limited-service meals. Use counter ordering and payment before eating for a close boundary example. |

- [ ] Record the `111199` crosswalk from qualifying rows historically assigned to either grain family into the one signed farming activity. Keep the original assignments and row provenance intact. The frozen `111120` pass used a similar seed-output distinction. Record that inconsistent precedent and preserve its historical decision. Apply the substantive-work requirement to the current held code based on D19 and I24, I26–29.

- [ ] Bind the Plan 8 boat and motorcycle/ATV family designs to their independent affirmations. Use three valid contrasts for every generation plan under `scale_design._validate_plan`. For the alternate codes below use their eligible definitions as required by the validator. Include the intended family's eligible source in each contrast payload. Use alternative index entries as review evidence, keeping the payload to locators accepted by the validator.

| Code | Slot 23 contrast, if requested | Other contrasts and intended family |
| --- | --- | --- |
| `441222` | B vs `811490` D1987, new sales and in-house repairs versus repair-only | A vs `423910` D978, retail to end users versus wholesale for resale. A vs `532284` D1528, purchase versus rental. |
| `441227` | B vs `811490` D1987, new sales and in-house repairs versus repair-only | A vs `532284` D1528, purchase versus rental. A vs `441222` D1074, motorcycle/ATV dealership versus boat dealership. |
| `459410` | No new close request | Remap the frozen `449110` D1120, `449210` D1127 and `459210` D1180 contrasts to the signed office-retail activity. |
| `533110` | B vs `523910` D1453, transacting for others versus principal trading | B vs `523999` D1458, oil royalty interest versus oil lease. A vs `541110` D1549, grant of patent-use rights versus legal representation. |
| `622210` | B vs `621420` D1797, hospital running an outpatient service versus an outpatient establishment | A vs `623220` D1834, inpatient medical hospital versus residential treatment facility. A vs `622110` D1819, specialty hospital versus general hospital. |
| `713950` | B vs `722513` D1956, bowling center with food service versus primary limited-service food establishment | A vs `713120` D1906, real bowling lanes versus arcade. A vs `713940` D1920, bowling center versus a general fitness or recreational sports center. |

## Task 2. Freeze and qualify the revised 36-request cohort

- [ ] Implement the continuation and fixture checks specified by Plan 8 Task 2 in `scale_wave5.py`, `scale_cli.py` and `tests/synthetic_naics/test_scale_requalification.py`. Assert the exact `(code, slot, family, format)` set below, including the five pinned boundary alternatives. Require an explicit refusal for the Plan 8 slot schedule, a substituted alternative, stale authorization and loss of a verified incumbent before export. Keep ID and immutable receipt checks from Plan 8.

| Codes | Family | Slots per code | Short total | Compact total | Owner total | Close total | Requests |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `441222`, `441227` | A | 1, 2, 9, 18 | 4 | 2 | 2 | 0 | 8 |
| `441222`, `441227` | B | 3, 10, 11, 19, 23 | 2 | 4 | 2 | 2 | 10 |
| `533110`, `622210`, `713950` | B | 10, 19, 23 | 0 | 3 | 3 | 3 | 9 |
| `459410` | Office retail | 14–22 | 0 | 4 | 5 | 0 | 9 |
| **Total** | | | **6** | **13** | **12** | **5** | **36** |

- [ ] Require 29 of 36 mechanically eligible, at least 90% exact overall and 80% per format using all reconciled eligible rows and no empty format denominators. Follow Plan 8's accounting, blind and independent review, adjudication and full-history screening requirements.
- [ ] Require two fresh selected rows per family for the two dealer codes. For each of `533110`, `622210`, `713950`, require two reconfirmed incumbent A rows and two fresh selected B rows. Each of the five dual codes requires its own fresh B slot 23 with exact independent second-review and a substantive boundary, plus another fresh selected B row. For `459410`, require two fresh selected office-retail rows. For each of the other 22 exceptions, require two independent reconfirmations of exact-selected incumbents. Choose the two lowest eligible, audited occupied slots outside the authorized write set for each required incumbent family. A dedicated independent activity reviewer must confirm fresh exact rows against the actual work described before they may displace an incumbent.
- [ ] Enforce the exact occupied-slot replacements and nine `459410` gap additions above. Preserve all other selected row values, qualifying incumbents, historical first-round rates and attempts. Recompute full-history recurring confusion with Plan 4's witness rule. Hold on any open pair, mandatory witness loss or unauthorized delta. Record quota-only gaps.

## Task 3. Verify counts-only comparison and gate Wave 6

- [ ] Execute Plan 8 Task 3 with the new signed revision, exact slot set and witness routes. Bind the pass and receipt chain to the revised plan, all five close witnesses, each verified incumbent and fresh family witness, and the independently reproduced Census counts. Extend the planned fixture tests to reject stale Plan 8 approval and loss of an incumbent A witness on both fresh and cached Wave 6 export.
- [ ] Require a cold independent replay, the full pinned suite, final whole-change review, 28 activity passes and zero unresolved recurring pairs. For each arm require 4,042 validation and 3,013 test queries with zero exact and near matches. Send only aggregate counts and artifact digests outside the isolated verifier. On pass open only `w006-r1-initial` and verify 100 batches and 2,500 request slots in manifest order. On hold verify no Wave 6 request export and record the disposition in findings and the existing deferred item.
