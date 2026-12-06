# Synthetic 2022 NAICS wave 1 requalification findings

**Held before request export.** Independent auditor `rq_design_auditor` approved the tour-operator design and held the bottled-water design because one contrast lacked support in the frozen eligible Census projection. The hold applies to the full 50-slot cohort. The original wave 1 stop remains authoritative, and wave 2 remains closed. [Requalification spec](completed/synthetic-naics-2022-wave-1-requalification.md)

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
