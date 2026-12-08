# Synthetic NAICS 2022 pairs pilot

**Status · December 5, 2026.** Complete. [Pilot findings](../findings/synthetic-naics-2022-pilot-findings.md)

Status — proposed specification following approval of the pilot approach in chat.

## Objective

Measure whether Census-grounded synthetic business descriptions can provide
varied, accurate six-digit NAICS 2022 training pairs for the text-to-code
embedder. Run a 600-example pilot before targeting 25 accepted examples for
each of 1,012 codes, or 25,300 pairs. Record synthetic provenance. The
independent-source corpus in `embedding-data` retains its separate admission
and release process.

## Approach

The owner approved generating descriptions of plausible establishments from
Census definitions and index phrases. Simple paraphrasing would be easy to
trace, but would tie variety to the number of index phrases and encourage
repeated activities. Establishment descriptions let the pilot vary real
classification details as well as wording.

Use the Census [2022 NAICS Descriptions workbook](https://www.census.gov/naics/2022NAICS/2022_NAICS_Descriptions.xlsx)
and [2022 NAICS Index File](https://www.census.gov/naics/2022NAICS/2022_NAICS_Index_File.xlsx).
Pin the source bytes, sheets, and codebook. Local workbook checks found
descriptions for all 1,012 six-digit codes, and 20,373 nonblank index entries
for 1,010 of those codes. Use the definition to ground codes with no index
entry. Preserve code strings and native 2022 labels throughout.

| Workbook | Sheet | SHA-256 of local copy |
| --- | --- | --- |
| Descriptions | `2022_NAICS_Descriptions` | `6222c4d87dcf984970e0ff8a49862ed54b546b089d03956be3f285900cd3d66c` |
| Index | `2022NAICS` | `6506b37b9546dd9cec1f8b79e0b38b68e547a5cce5fd6f8332d35024dbd6cd63` |

Use aggregate New York DBE wording patterns to choose formats. The local
profile found a median of eight words in 2,197 nonblank source descriptions,
with 734 at five words or fewer. Firm-authored DBE text and certifications
stay out of the prompts, labels, and training pairs. The format mix below is
an experimental choice informed by the profile.

## Pilot sample and generation

Freeze a 24-code sample before generation. Include groups of easily confused
industries, codes with little or no eligible index support, and goods and
service industries. Record the reasons for including each code. Aim for 25
candidates per code with the following primary format assignments.

| Format | Per code | Required property |
| --- | ---: | --- |
| Short activity phrase | 8 | A concise phrase that still supports the detailed label. |
| Compact service or product description | 9 | Directory-like wording naming concrete work or products. |
| Owner-style description | 5 | A natural sentence about the activity, output, or customer. |
| Close-code description | 3 | A natural description containing a fact that distinguishes the intended code from a named alternative. |

Plan several activities per code where the definition permits them. Vary
activities before rephrasing them. For close-code descriptions, record the
alternative and the distinguishing fact before generation. Keep genuinely
ambiguous text out of the exact-label training inventory. Retain its review
outcome for diagnosis.

Record stable example and activity identifiers, code, description, format,
source row locators, generation configuration, and review and screening
outcomes. For close-code examples also record the alternative code and the
distinguishing fact. Keep those fields out of the query text. Record the
model version and prompt revision used for each batch so rejected examples
and corrected prompts can be traced.

## Review and scale decision

Check every candidate for valid labels, empty text, duplicates within the
batch, and exact or near copies of eligible Census references. Freeze the
normalization and screening rule before review. Examples with the same
normalized text and different labels require adjudication. Record counts
before and after screening by code, format, and rejection reason. Check
activity coverage for every code using the candidate inventory and sampled
review evidence.

Draw six candidates per code from the mechanically eligible pool, with at
least one from each format, for 144 reviewed examples. Freeze the sample
before review. If a code cannot supply that sample, revise the affected
generation batch and retain the original yield. Keep screened-out candidates
visible in the yield counts. The reviewer sees the text and uses the 2022
references before seeing the intended label. Record exact intended, broader
or ambiguous, and different-code outcomes. A second reviewer independently
checks all reviewed close-code examples and a sample of the rest. Preserve
both judgments and record the resolution of disagreements.

Scale when at least 90% of reviewed examples support the intended exact
code and at least 80% do so in each format, using the reviewed examples as
the denominator. Resolve repeated confusion between the same codes, confirm
multiple distinct activities per code where supported, and check usable yield
before committing to the scale target. Revise affected formats or code groups
and review a fresh sample if the pilot misses these criteria. Treat 25 per
code as a target. Report any shortfalls instead of filling them with weak
examples.

## Existing splits and model comparison

Apply the [frozen index-role assignment](https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/conf/data/index_roles.csv) to
prompt sourcing. Use entries assigned to the examples or training roles.
Keep validation and test entries out of generation, and screen outputs against them
through the existing authorized comparison rules. Follow the applicable
benchmark exclusion and read policies for any protected checks. The Census
pilot and scale decision can proceed without protected benchmark reads or
model fitting. Keep the corpus and prompt development away from protected
benchmark text. Hold fitting until the applicable benchmark comparisons
clear. Record screening coverage and any unresolved comparison.

Once the corpus has cleared the applicable checks, compare the same embedder
and training configuration with and without synthetic pairs, under the
[ITA panel specification](https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/completed/text-to-code-ita-panel.md). Use the ITA
validation split for this development comparison and keep the sealed split
under its existing evaluation protocol. Report the change in the headline
metric and the observed failure patterns alongside the corpus quality results.
Apply the existing margin-first rule before any candidate selection read.
Passing the data pilot advances generation. ITA evidence informs whether to
adopt the generated pairs for training.
