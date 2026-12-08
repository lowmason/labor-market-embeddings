# Stage 3 design for industry evidence assignments

**Status · December 8, 2026.** Complete. Owner-approved design implemented by Plan 17. [Industry requirements][industry] · [Stage 3 roadmap][roadmap]

## Purpose

Determine which NAICS 2022 retrieval and shared-employer studies `labor-market-embeddings` can conduct and what remains pending. Establish the evidence assignment for each proposed use before fitting, model selection or judging. `embedding-data` owns source rights, provenance, mappings and consumer-specific assignments. This repository records those decisions and their consequences for its studies. [Project ownership][project] · [Producer protocol][protocol]

Stage 3 closes when every proposed use has a documented disposition and a permitted next action. A pending disposition can close Stage 3 while leaving the affected comparison pending. Obtaining new producer approvals, acquiring new data, adjudicating labels, fitting models, scoring references and opening sealed partitions belong to subsequent work.

## Approaches

| Approach | Trade-off |
| --- | --- |
| Decision record first | Review existing assignments, pins and permitted evidence. Record gaps as named producer decisions or checks. Retrieval and shared-employer work can proceed independently as evidence clears. |
| Coordinate approvals within Stage 3 | Seek priority upstream approvals during the review. This could clear more downstream work by closeout and would make Stage 3 completion depend on upstream decisions and access. |

The owner chose decision record first on December 8, 2026.

## Deliverable

Create one Markdown finding at `specs/findings/labor-market-embeddings-stage-3-findings.md`. Give each study, source release and requested role or partition a stable row identifier. Use a summary table for dispositions and supporting sections for evidence citations, overlap and opening conditions. A shared source description can supply the release fields for several rows. Keep different permissions explicit, including the permissions to inspect data, link records, assign labels, fit, select or calibrate, score a sealed comparison, and publish outputs.

Each row records the following:

- **Use and source.** Named successor consumer and study, downstream stage, source family, publisher, release and digest, artifact or field scope, observation unit, population, vintage, native classification, mapping and supported resolution. Record which hashes are documented and which were verified on authorized bytes. Identify any missing pin or mismatch.
- **Authority and exclusions.** Producer decision and revision or receipt, permitted role and partition, access and publication scope, excluded fields or groups, and any prior use that constrains independence. Preserve source definitions for suppression, missingness, weights, denominators, ambiguous mappings and unmapped mass where applicable.
- **Overlap evidence.** Name the source pair, dependency, evidence reviewed, comparison unit, denominator and result. Use permitted producer receipts or aggregates for quantified overlap. If coverage or overlap is unknown, record why, which claim it affects and the exact evidence needed. Keep identifiable text, employer identifiers and sealed values out of the finding.
- **Freeze and opening.** Record the authority, prerequisites and logging for each permitted read, and the required freeze for a later operational or sealed read. Bind the assigned release and partition to the inputs, eligible keys, candidate and reference scoring rules, and applicable stage decisions. A missing assignment, unmet freeze condition or hash mismatch keeps the affected use pending. Record which conditions belong to the producer and which belong to the downstream study.
- **Disposition and action.** Use **permitted** when the scope is documented and Stage 3 prerequisites are verified, **pending** when a decision, pin, access or independence check is missing, and **excluded** when the requested use is ruled out. For a permitted row, state the next action and its remaining downstream conditions. For a pending row, name the owner and the specific decision or evidence needed. For an excluded row, cite the governing rule and any eligible alternative already in scope.

## Required dispositions

The table is a minimum inventory. The finding supplies the verified decisions for each use.

| Study | Source and use | Evidence to resolve |
| --- | --- | --- |
| Retrieval references, Stage 4 | Official NAICS 2022 titles, definitions, examples, exclusions and index entries for the candidate index | Pin authorized fields and the 1,012-leaf universe. Distinguish candidate documents from reserved Census evaluation phrases and cite the allowed use of each. |
| Filed-code retrieval, Stages 4–5 | ITA owner text and filed labels for development and any sealed judgment | Record the historical text and label pins, label provenance, partition rules and predecessor development results as context. Verify successor permission separately for development and sealed judging. Account for exact copies, near-copies and employer, template or time overlap where evidence permits. |
| Acceptable-code retrieval, Stages 4–5 | Real establishment descriptions for blinded adjudication and resulting judgments | Identify authorized sample access, fields visible to coders, permission to retain and use judgments, and grouping keys or privacy-preserving overlap receipts. Keep filed labels and adjudicated outcomes distinct. |
| Retrieval adaptation, Stage 5 | Codebook-derived synthetic text for fitting | Trace the permitted grounding and style inputs, exact corpus snapshot, qualification and comparison receipts, exclusions and any fitting decision. Carry forward unresolved scale or fitting gates. |
| Retrieval adaptation, Stage 5 | Independent establishment text for fitting, including New York DBE | Record authorship, assignment authority, code edition and scope, access and fitting rights, release, firm and leaf coverage, and phrase or employer overlap with judges. Carry forward the producer's DBE hold, including unresolved certification-code edition and fitting rights. |
| Shared-employer judgment, Stages 6–7 | ITA co-ownership cells and marginals for reference selection and any sealed judgment | Verify successor roles and table pins. Record the producer's count and denominator definitions alongside the historical scorer's gain. Identify evidence needed to reconcile employer and employer-year units, marginals, anchor support and mirrored pairs in Stage 6. |
| Shared-employer qualification, Stage 6 | Employer-level filing, linkage or support records | Record separate access for count reconciliation, concentration, cross-employer replication and employer-cluster uncertainty. State which checks are feasible on approved aggregates and which require employer-level evidence. |
| Learned peer rankings, Stage 7 | Independent establishment counts for co-location fitting, including the 2023 County Business Patterns candidate | For each documented candidate release, verify fitting approval, geographic construction, edition and mapping, suppression, support and independence from the judge. Record potential overlap from shared or diversified employers and the evidence needed to assess it. |
| Learned peer rankings, Stage 7 | 2023 ITA county area mix for conditional fitting and ACS workplace area mix as a proposed judge | Successor fitting requires an R8.4 amendment and a successor assignment under AM2–AM3. Exclude ACS workplace area mix as a judge of an embedding trained on ITA area mix under AM4. Keep any other ACS use subject to its own assignment and operational-read admission. |

Historical ITA validation and sealed permissions apply to the named predecessor studies. Use the published protocol and aggregate findings to document history. Benchmark observations are excluded from fitting, generation seeds, curricula and hard-negative mining. Held-out ITA area mix is excluded from selection. Shared employers, near-duplicate wording, common templates and overlapping geographic inputs can create dependence across different publishers. [Producer protocol][protocol] · [Historical retrieval finding][retrieval] · [Historical relatedness design][relatedness] · [Synthetic pilot receipts][synthetic] · [DBE pilot finding][dbe]

## Review and exit

1. Inventory the required uses from the current producer protocol and roadmap, cited project findings and accessible authorized receipts. Pin the protocol revision and receipts reviewed. Record a pending disposition where this evidence cannot support a decision. Resolve contradictions where the evidence permits and cite any remaining ambiguity.
2. Verify each permitted disposition against the named consumer, role, partition, release and read conditions. Use record-level evidence only within an existing authorization that covers the specific check. Reuse existing receipts and producer aggregates where they answer the question.
3. Trace the decision record to Stages 4–7. State separately whether filed-label retrieval, adjudicated retrieval, synthetic or independent-text adaptation, shared-employer judge qualification and independent behavioral training can advance. Explain which claims remain pending when fallback evidence has narrower scope.
4. Review the finding against all required dispositions and reconcile its citations and pins. Confirm that each pending or excluded use has a reason, and each next action fits the documented permission. This review covers V1 and the evidence prerequisites of V2–V3. The later studies establish benchmark performance and relatedness support.

The implementation planner chooses the table layout, row identifiers and how to reproduce the document checks. A new runtime, data pipeline or access mechanism is outside the stage scope.

## Rollout note

Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 3

Stages 4 and 6 can proceed independently once their respective source decisions allow the proposed work. Stage 5 consumes the applicable fitting and judging assignments. Stage 7 requires both a qualified judge and an independent training assignment.

[industry]: ../industry/industry-spec.md
[roadmap]: ../labor-market-embeddings-roadmap.md#industry-stages
[project]: ../labor-market-embeddings.md#data-supplied-by-embedding-data
[protocol]: https://github.com/lowmason/embedding-data/blob/f6a74753dc7408f633f53e4043082afe6de3f3ec/specs/evaluation-protocol.md
[retrieval]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/findings/text-to-code-gap.md
[relatedness]: https://github.com/lowmason/naics-embedder/blob/2b2029c9fb6c6a6b10b994ae9f1e99b2b6fc57e9/specs/completed/relatedness-artifact.md
[synthetic]: ../findings/synthetic-naics-2022-pilot-findings.md#source-and-receipt-checks
[dbe]: https://github.com/lowmason/embedding-data/blob/67ccf2e1f79fea21f2a50356ab64ec251860129e/specs/findings/stage-34-new-york-dbe-naics-description-pilot.md
