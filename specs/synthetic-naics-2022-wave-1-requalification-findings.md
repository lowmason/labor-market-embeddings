# Synthetic 2022 NAICS wave 1 requalification findings

## Revised packet with the ice-manufacturing contrast

**Pass on 2026-12-06.** This decision applies to the continuation under
`artifacts/synthetic-naics/scale-2022-wave1-requalification-ice/`. The original
wave 1 stop remains in the parent ledger. The earlier continuation's audit hold
is recorded below. Wave 2 and model fitting were outside this run.

The revised packet used `312113` Ice Manufacturing to distinguish making ice
from purifying and bottling still drinking water. Descriptions rows 351 and
352 support the distinction. An independent auditor signed off on the revised
packet before request export.

| Intended code | Generated | Mechanically eligible | Exact label | Activity confirmed and admitted |
| --- | ---: | ---: | ---: | ---: |
| `312112` Bottled Water Manufacturing | 25 | 25 | 25 | 21 |
| `561520` Tour Operators | 25 | 25 | 25 | 24 |
| **Total** | **50** | **50** | **50** | **45** |

The model-assisted blind review yielded 16 of 16 exact short phrases, 18 of
18 compact descriptions, 10 of 10 owner-style descriptions, and 6 of 6
close-code descriptions. The independent secondary review agreed on all
eight sampled rows. There were zero adjudications and zero cross-code
quarantines. The historical `561510`–`561599` confusion remained resolved
with its supporting description retained.

The separate activity audit confirmed all six close-code witnesses. It
confirmed 11 still-water and 10 naturally carbonated-water descriptions
and retained 24 tour-assembly descriptions under the approved scope
exception. Four water short phrases left the party responsible for
purification unclear. One tour short phrase left the operator's assembly of
a second travel service unclear. Those five slots reopened when the fresh
cohort replaced the two codes' historical rows.

The revised opening-wave assembly admits **2,481 of 2,500** rows across
100 codes. Nineteen quota slots remain open, including the 14 historical
gaps carried forward. The counts-only Census comparison covered 4,042
validation and 3,013 test entries in each arm. The incumbent and augmented
arms each had zero exact and zero near-duplicate matches.

| Frozen evidence | SHA-256 |
| --- | --- |
| Revised audit packet | `0a57df73d2b31ab2e7e531777175c7f4e9b39ccfb7245119fd3666cf5dbd7a2d` |
| Locked design decision | `7ce7d82ae5ae5f112b2e1ef304f5c8d50cf2a1782e9d23cd844ca1d89157a13c` |
| Qualification receipt | `0733539d9e0ee58181dbee48ce3b76e72af7d0b938c6ddeedd959826cfa84eee` |
| Qualification report | `1032dd8f5faed8d9feba1c329c1820afa7f03dc143202ff3a9ee2aaa25073818` |
| Counts-only comparison | `175c3505e89dc910195d793cfb8caa026d797c145bc0832fed1e708394445aa8` |

The receipt, report, and comparison are in
`requalifications/f15f0ae389dc08ff80bc399feafe4fc92ec30da423e151c9964099a8a3738330/`
under the revised continuation. The isolated comparison used the pinned
upstream Git revision and the existing audit dependency environment because
the worktree test environment lacks PyArrow.

Replaying assembly and qualification reproduced all output bytes. The
read-only verifier rebuilt the pass against the recorded receipt hash and
original parent stop hash. All 390 repository tests passed.

## Original packet with the flavored-water contrast

**Held before request export.** Independent auditor `rq_design_auditor` approved the tour-operator design and held the bottled-water design because one contrast lacked support in the frozen eligible Census projection. The hold covered all 50 slots in that continuation. The original wave 1 stop governed that run. [Requalification spec](completed/synthetic-naics-2022-wave-1-requalification.md)

## Design audit

For `312112`, the auditor confirmed that plain still water and plain naturally carbonated water are distinct finished products within the same purification and bottling scope. Descriptions row 351 supports both activities, and Index rows 3234 and 3236 both ground the naturally carbonated activity.

For `561520`, the auditor approved a single-activity exception for assembling complete tours from multiple travel services. The same assembly work applies across sales channels. The evidence was Descriptions row 1684 and Index rows 17520 and 17521.

| Intended code | Close code | Proposed distinction | Eligible Descriptions rows | Audit result |
| --- | --- | --- | --- | --- |
| `312112` | `312111` | Natural versus added carbonation | 350, 351 | Supported |
| `312112` | `312111` | Plain versus flavored still water | 350, 351 | Held. The eligible excerpts do not establish that flavoring alone places still water in `312111`. |
| `312112` | `424490` | In-house purification and bottling versus bottling purchased purified water for wholesale | 351, 1023 | Supported for the cited example |
| `561520` | `561510` | Assembling a tour versus selling travel as an agent | 1682, 1684 | Supported |
| `561520` | `561599` | Assembling a tour versus providing stand-alone arrangements or reservations | 1684, 1687 | Supported |
| `561520` | `487110` | Assembling a tour with additional travel services versus providing a scenic land ride | 1283, 1684 | Supported |

Descriptions and Index refer to the eligible excerpts from the two 2022 Census workbooks identified in the spec. A water single-activity exception would require explicit user approval and a new independent audit. [Activity design and audit rule](completed/synthetic-naics-2022-wave-1-requalification.md#activity-designs)

## Cohort and release disposition

| Code | Short phrase | Compact description | Owner-style | Close-code | Planned slots |
| --- | ---: | ---: | ---: | ---: | ---: |
| `312112` | 8 | 9 | 5 | 3 | 25 |
| `561520` | 8 | 9 | 5 | 3 | 25 |
| **Total** | **16** | **18** | **10** | **6** | **50** |

The water plan allocated 13 slots to still water and 12 to naturally carbonated water. The hold left zero requests exported or attempted and zero rows generated, screened, reviewed or admitted, for each code and each format. Generation errors, screening rejections, primary and secondary judgments, adjudications and row-level activity confirmations each totaled zero. Agreement and exact-label rates are undefined without reviewed rows.

The design audit hold came before mechanical screening, model-assisted row review, activity and confusion evaluation, revised assembly, the isolated Census comparison, and qualification. Global collision effects and revised quota deficits are unmeasured for this continuation. The original assembly's comparison returned zero exact and near matches across 4,042 validation and 3,013 test entries per arm. Model fitting was out of scope (`fitting_status = "out_of_scope"`). [Original Census comparison](synthetic-naics-2022-scale-findings.md#held-out-comparison-and-provenance)

The original wave 1 first round had 2,499 mechanically eligible rows from 2,500 requests and 2,390 exact judgments from model-assisted blind review among those 2,499 eligible rows. The original partial snapshot admitted 2,486 descriptions across 100 codes after both repair rounds. Two unresolved activity audits triggered its stop. [Original scale findings](synthetic-naics-2022-scale-findings.md)

## Provenance

The continuation artifacts are under `artifacts/synthetic-naics/scale-2022-wave1-requalification/` in the main checkout. The digest-bound written audit records the hold at `operator/design-audit.json`. The original stop receipt is under `artifacts/synthetic-naics/scale-2022/qualifications/w001-r3-repair/receipt.json`.

| Artifact or input | SHA-256 |
| --- | --- |
| Continuation prepare receipt (`receipt.json`) | `214dce2c137b887c717ace1ec25683b5409dc7b7ca3b026bf1676fd8045b7ab5` |
| Audit packet (`audit-packet.json`) | `0ccbb24e9619b121ae872e68c8930e36121ea492fa3aaeaef639a80200f86f55` |
| Canonical design in the audit packet | `760f132801842bba967d56b9a0cb73408a089ffb0623595103db1139b75900f1` |
| Frozen eligible references (`references.parquet`) | `e4997187443018601cfecc80c4f3af6f1b6dcd8f012da8f8bb16a04e91b76125` |
| Written design audit (`operator/design-audit.json`) | `4bde11989a50a98b2be80d9d3b7c34252364c0bce1163d3b37ee746c0d9590fa` |
| Original wave 1 stop receipt | `5babc6691f1e9ce2eb98dd8620debb8b6152d214fa785b06f4326f4779731bfc` |
