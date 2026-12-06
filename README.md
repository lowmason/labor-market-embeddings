# Labor market embeddings

This repository succeeds `naics-embedder` as the home for modeling U.S. industries, occupations
and places. Implementation starts from scratch here. PyTorch use is limited to Hugging Face
integration. The earlier NAICS project supplies historical results and design references and is
slated for archival. Each embedding space belongs to one domain.
[Project specification][spec] · [NAICS predecessor][predecessor]

## Scope

| Domain | Relatedness | Text-to-code retrieval | Economic features |
| --- | --- | --- | --- |
| Industry | Find industries related to a given industry in practice. | Rank six-digit NAICS codes for an establishment described in its owner's words. | Represent an industry with a compact vector in an economic model. |
| Occupation | Find occupations related to a given occupation in practice. | Rank detailed SOC codes from job text supplied as a description or a list of duties. | Represent an occupation with a compact vector in an economic model. |
| U.S. geography | Find places related to a given place in practice. | — | Represent a place with a compact vector in an economic model. |

A relatedness result is judged by the relationships it recovers. Retrieval is judged by the rank of
a reference code for a labeled description. Economic features are judged by how well a downstream
model predicts its outcome relative to a reference encoding. A model can serve more than one use
when it meets the evaluation for each.
[Decision on embedding spaces][domain-adr] · [NAICS artifact definitions][uses]

The first study tests NAICS embeddings for national employment-growth forecasts. A second study
asks whether one vector per industry–place pair improves local industry forecasts.
[Research roadmap][research-roadmap]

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
- **Text retrieval.** The predecessor scored reference models on employer-written
  OSHA descriptions. SOC retrieval uses one ranking and evaluation protocol for job descriptions
  and duty lists. SeasonalJobs and O*NET Occupational Code Assignment cases are potential sources
  of labeled job text. [NAICS reference results][ita] · [Occupation retrieval review][soc-review]
- **Economic features.** The recorded NAICS employment-growth comparison retained covariates and
  ancestor indicators after evaluating 18 candidates. That finding is specific to its outcome.
  The downstream outcomes and reference encodings for occupation and place features remain open.
  [NAICS economic decision][growth]

The upstream evaluation protocol names the consumer and permitted role for each assigned family.
For example, the OSHA text retrieval and co-ownership assignments name `naics-embedder`.
Obtain an assignment to this repository before using either panel for a new comparison.
Training on the 2023 OSHA area mix requires a separate upstream amendment.
[Evaluation protocol][roles]

[spec]: specs/labor-market-embeddings.md
[research-roadmap]: specs/labor-market-embeddings-roadmap.md
[predecessor]: https://github.com/lowmason/naics-embedder
[domain-adr]: specs/adr/0001-keep-embedding-spaces-separate-by-domain.md
[uses]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/naics-artifact-redesign.md
[codes]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/v11-ita-naics-mapping.md
[geo]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/findings/stage-5-geography-reference-build.md
[acs]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-9-findings.md
[cps]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-evaluation-data-stage-11-findings.md
[roles]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/evaluation-protocol.md
[ita]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
[soc-review]: specs/occupation/occupation-retrieval-review-chatgpt.md
[growth]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/economic-decision.md

## National NAICS employment growth study

Run the four stages from the repository root with Python 3.12 and uv. Qualification
records the retrospective common NAICS 2022 panel, release dates, coverage,
reconciliation and pre-fit resolution. Review `qualification.json` before forecasting.

```sh
base=artifacts/naics-growth
uv run --locked naics-growth fetch --catalog config/naics_growth_sources.toml --out "$base/inputs"
uv run --locked naics-growth qualify --inputs "$base/inputs/inputs.json" --out "$base/qualified"
uv run --locked --extra hf naics-growth forecast --qualification "$base/qualified/qualification.json" --out "$base/forecast" --device cpu
uv run --locked naics-growth score --qualification "$base/qualified/qualification.json" --forecasts "$base/forecast/forecasts.json" --out "$base/scored"
```

Each command prints its artifact paths and finishes with its receipt path. Forecasting uses CPU by default and keeps
checkpoints beside the forecast directory. Scoring checks the qualification and
forecast identities before joining outcomes. The results receipt indexes paired
contrasts, standalone coverage, origin losses, strata and sensitivity tables.
Choose a fresh qualification, forecast or score directory for each new run.

## Statewide NAICS employment growth

The statewide pilot backtests annual state–industry employment growth on the common 2022 NAICS classification. It uses archived 2012–2025 QCEW files, the Stage 1 qualification receipt and its adjacent bridge and codebook tables, the pinned state reference CSV, and the frozen Stage 1 industry vectors. Historical archive bytes and codebook availability at every origin would be needed to establish real-time performance.

Set `archive_dir` to the directory containing `2012.zip` through `2025.zip` from the pinned catalog, `state_ref` to the qualified `states.csv`, and `frozen` to the qualified Stage 1 checkpoint's `frozen.parquet`. Use a fresh directory for each output. Keep thread settings fixed for both fit stages.

```sh
base=artifacts/state-naics-growth
export POLARS_MAX_THREADS=4 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
uv run --locked state-naics-growth qualify \
  --catalog config/state_naics_sources.json --archives "$archive_dir" \
  --stage1 artifacts/naics-growth/qualified/qualification.json \
  --state-reference "$state_ref" --out "$base/qualified"
uv run --locked state-naics-growth references \
  --qualification "$base/qualified/qualification.json" --frozen "$frozen" --out "$base/references"
uv run --locked state-naics-growth forecast \
  --qualification "$base/qualified/qualification.json" --frozen "$frozen" \
  --references "$base/references/references.json" --out "$base/forecast"
uv run --locked state-naics-growth score \
  --qualification "$base/qualified/qualification.json" \
  --forecasts "$base/forecast/forecasts.json" --out "$base/scored"
```

Fitting runs one partition at a time by default. Set `STATE_NAICS_GROWTH_WORKERS` to 2–6 to use isolated worker processes when memory permits. Each stage publishes a JSON receipt with relative paths and SHA-256 digests. Qualification saves coverage by scope and separate dated keys and labels by split. Forecast partitions contain predictions, selected families, trials, support, failures, pair vectors and portable model arrays. The scored directory contains `coverage.parquet`, `failures.parquet` and `decisions.parquet`, with the remaining paired errors and sensitivity tables indexed by `results.json`. The recent full-codebook window reports descriptive simple forecasts.
