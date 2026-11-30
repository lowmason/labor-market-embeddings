# Labor market embeddings

This repository covers embeddings for U.S. industries, occupations and places. Each embedding
space belongs to one domain. Each use has its own evidence for deciding whether a model serves it.

## Scope

| Domain | Relatedness | Text-to-code retrieval | Economic features |
| --- | --- | --- | --- |
| Industry | Find industries related to a given industry in practice. | Rank six-digit NAICS codes for an establishment described in its owner's words. | Represent an industry with a compact vector in an economic model. |
| Occupation | Find occupations related to a given occupation in practice. | Rank detailed SOC codes from either **05A job description** (an overview of the role) or **05B job duties** (the tasks someone performs). | Represent an occupation with a compact vector in an economic model. |
| U.S. geography | Find places related to a given place in practice. | — | Represent a place with a compact vector in an economic model. |

A relatedness result is judged by the relationships it recovers. Retrieval is judged by the rank of
a reference code for a labeled description. Economic features are judged by how well a downstream
model predicts its outcome relative to a reference encoding. A model can serve more than one use
when it meets the evaluation for each.
[Decision on embedding spaces][domain-adr] · [NAICS artifact definitions][uses]

## Data for development and evaluation

- **Reference data.** The sibling project `embedding-data` supplies NAICS 2022 and SOC 2018 titles
  and hierarchies. Its geography graph records both a county's state and its metropolitan or
  micropolitan membership where applicable. The administrative frame is 2025 and the area
  delineations are from July 2023. [Classification build][codes] · [Geography build][geo]
- **Relatedness.** OSHA establishment co-ownership has an industry evaluation protocol. Built
  American Community Survey (ACS) products include industry–occupation staffing patterns, area
  mixes, commuting and migration. The Current Population Survey (CPS) supplies industry and
  occupation job-change flows at the survey category level. The ACS relationship products and
  CPS flows still need scoring protocols. [ACS build][acs] · [CPS build][cps] · [Evidence roles][roles]
- **Text retrieval.** The existing NAICS project has scored reference models on employer-written
  OSHA descriptions. For SOC, the benchmark should report retrieval quality separately on labeled
  job descriptions (05A) and labeled duties (05B). The upstream source note identifies the
  Department of Labor's SeasonalJobs `jobDuties` field as a potential source for 05B. A source of
  labeled role descriptions for 05A remains to be selected.
  [NAICS reference results][ita] · [SOC source note][duties]
- **Economic features.** The recorded NAICS employment-growth comparison retained covariates and
  ancestor indicators after evaluating 18 candidates. That finding is specific to its outcome.
  The downstream outcomes and reference encodings for occupation and place features remain open.
  [NAICS economic decision][growth]

The upstream evaluation protocol names the consumer and permitted role for each assigned family.
For example, training on the 2023 OSHA area mix still requires an upstream amendment. The protocol
also specifies which validation and sealed reads belong to the existing NAICS project.
[Evaluation protocol][roles]

[domain-adr]: specs/adr/0001-keep-embedding-spaces-separate-by-domain.md
[uses]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/naics-artifact-redesign.md
[codes]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/v11-ita-naics-mapping.md
[geo]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/stage-5-geography-reference-build.md
[acs]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-9-findings.md
[cps]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-11-findings.md
[roles]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/evaluation-protocol.md
[ita]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
[duties]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-soc-descriptions-sources.md
[growth]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md
