# Stage 3 Industry Evidence Assignments Implementation Plan

**Status: COMPLETE (2026-12-08)** — executed via executing-plans; nothing deferred

> **For agentic workers:** REQUIRED SUB-SKILL: implement this plan task-by-task via subagent-driven-development (the default) — or executing-plans when your human partner chose inline execution at the handoff. Steps use checkbox (`- [x]`) syntax for tracking.
>
> Roadmap: specs/labor-market-embeddings-roadmap.md, Stage 3

**Goal:** Record which evidence uses support the successor retrieval and shared-employer studies and the next permitted action for each use.

**Architecture:** Review existing authority and receipts, then publish one Markdown finding with stable disposition IDs and shared supporting evidence. Evaluate each role and partition independently, and use those decisions to route Stages 4–7.

**Tech Stack:** Markdown, Git, `rg` and `shasum` for authorized file verification.

**Spec:** [Stage 3 evidence assignment design](../../completed/industry-successor-evidence-assignments.md), revision `b79afb5`, approved December 8, 2026.

## Global Constraints

- `embedding-data` owns source rights, provenance, mappings and consumer-specific assignments. `labor-market-embeddings` records the evidence for its named uses.
- Stage 3 closes when every proposed use has a documented disposition and a permitted next action. A pending disposition can close Stage 3 while leaving the affected comparison pending.
- Limit evidence to the current producer protocol and roadmap, cited project findings, and accessible authorized receipts. Obtaining new producer approvals, acquiring new data, adjudicating labels, fitting models, scoring references and opening sealed partitions belong to subsequent work.
- Use record-level evidence only within an existing authorization that covers the specific check. Keep identifiable text, employer identifiers and sealed values out of the finding.
- Benchmark observations are excluded from fitting, generation seeds, curricula and hard-negative mining. Held-out ITA area mix is excluded from selection. Apply R8.4 and AM2–AM4 as documented for each requested role.
- A new runtime, data pipeline or access mechanism is outside the stage scope. Keep Stage 3 checks in the plan and record their results in the finding.

## Review Focus

1. A predecessor ITA validation or sealed assignment leaves the corresponding successor use pending without a successor assignment. Check both partitions for both ITA judges in Task 3.
2. A manifest hash quoted from a protocol establishes a documented pin. A successful authorized byte check establishes a verified pin. An absent required pin or mismatch holds the affected use. Reconcile the three cases in Task 3.
3. A different publisher can still share employers, template text or geographic construction with a judge. Check the denominator behind quantified overlap and require a named follow-up for material unknowns in Task 3.
4. A DBE text-only exact judgment and a held synthetic corpus establish different evidence from verified training eligibility. Check the two fitting decisions independently in Task 3.
5. An R8.4 amendment and successor assignment may clear an ITA area-mix training request. AM4 still excludes ACS workplace area mix as its judge. Check both decisions and each affected downstream path in Task 3.

## Decisions

None.

---

## File structure and evidence inputs

The finding is the sole Stage 3 research deliverable. Its supporting sections are **Evidence reviewed**, **Retrieval dispositions**, **Shared-employer dispositions** and **Downstream actions**. Normal roadmap and plan completion records follow the writing-plans completion protocol.

Use the read-only `embedding-data` and `naics-embedder` checkouts when available. In an isolated execution checkout these may be outside the immediate parent directory. Record the actual checkout paths and commit IDs in the execution review, and cite stable revisions or repository-relative findings in the published document.

| Evidence | Starting point |
| --- | --- |
| Producer rules and provenance | `embedding-data/specs/evaluation-protocol.md` (general rules, ITA text, co-ownership, area mix and applicable ACS provisions), `specs/embedding-evaluation-data-spec.md` (R8.4), and `specs/findings/stage-10-ita-establishment-targets.md`. |
| Producer text-corpus history | `embedding-data/specs/naics-evaluation-data-roadmap.md`, `specs/completed/code-text-corpus.md`, and `specs/findings/stage-34-new-york-dbe-naics-description-pilot.md`. Check the roadmap for additional proposed releases, including Stage 34a, and cite their available dispositions. |
| Historical NAICS consumers | `naics-embedder/specs/findings/text-to-code-gap.md` and `specs/completed/relatedness-artifact.md` at the revision linked in the design. |
| Local codebook and synthetic receipts | `config/naics_growth_sources.toml`, `config/synthetic_naics_pilot.json`, `config/synthetic_naics_scale.json`, and the pilot and scale findings under `specs/findings/`. Use the receipts cited there for the exact snapshot under consideration. |
| Independent establishment counts | Industry spec §5 and the appendix decision R27 for 2023 County Business Patterns. Review any other proposed release documented in the approved evidence scope. |

Use `git -C "$producer" rev-parse HEAD` and `git -C "$producer" status --short -- specs` to identify the producer baseline and detect document edits. Here `producer` is the path to the available producer checkout. Cite decision-bearing tracked documents at a revision that contains them. If a current decision is unavailable or only available as an unconfirmed working draft, record the gap. For an authorized local input, run `shasum -a 256 "$authorized_input"` and compare the output with the named release's digest. Record `documented`, `verified`, `missing`, or `mismatch` as applicable, alongside the scope of the check. A digest check supplies provenance evidence within the assigned scope.

### Task 1 — Record retrieval assignments

**Files**

- Create: `specs/findings/labor-market-embeddings-stage-3-findings.md`

**Interface** — The evidence section records shared source entries by release and pin. Disposition rows link to those entries and describe the consumer, requested role and partition, status, prerequisites and next action. Use these ID prefixes, with suffixes where role, partition or release differs.

- [x] Record revisions and cited receipts for the retrieval sources in **Evidence reviewed**.
- [x] Write `R-CODEBOOK` rows for the full 1,012-leaf reference index. Resolve permissions for titles, definitions, examples, exclusions and index entries. Document the separate reserved Census evaluation phrase roles and restrictions.
- [x] Write `R-FILED` rows for the ITA filed-label and real-text development and sealed roles. Cite the known historical pins, partition key, label provenance and published predecessor validation results. Record successor authority per role and copy, employer, template and time dependence where measurable.
- [x] Write `R-ADJ` rows for sample access, fields visible to blinded coders, authority to create and retain judgments, downstream use and any distinct linkage or publication permissions. Give the permissible action for each missing item and keep the acceptable-code outcome distinct from filed-code agreement.
- [x] Write `R-SYN` and `R-INDEP` fitting rows. Bind the relevant synthetic snapshot, grounding, style inputs, exclusions and qualification receipts, including unresolved comparisons. For independent establishment text, record rights, authorship, authority, edition, firm and leaf coverage and overlap. Include the NY DBE hold, and any other documented candidate with its own disposition.
- [x] Run `rg -n 'R-(CODEBOOK|FILED|ADJ|SYN|INDEP)' specs/findings/labor-market-embeddings-stage-3-findings.md`. Confirm all five groups have rows and that a reviewer can trace development, sealed judgment, adjudication and fitting decisions independently to authority or a specific missing decision. Commit only the finding.

### Task 2 — Record shared-employer and training assignments

**Files**

- Modify: `specs/findings/labor-market-embeddings-stage-3-findings.md`

**Interface** — Extend Task 1's evidence entries and disposition rows. Use separate rows for judge aggregates, employer-level access and each training candidate.

- [x] Write `P-JUDGE` rows for ITA co-ownership cells and marginals, separating development selection and sealed judging. Record table pins, observed population, count unit, and the producer target's denominator alongside the predecessor scorer's gain. Identify what Stage 6 needs to reconcile marginals, anchor support, basis and mirrored pairs.
- [x] Write `P-RECORDS` rows for employer records, linkage and support. Distinguish authorized aggregate checks from employer-level checks for concentration, replication and employer-cluster uncertainty.
- [x] Write `P-COUNTS` rows for 2023 County Business Patterns and any other documented establishment-count release. Record population, edition, mapping, coverage, geographic construction, suppression and employer-overlap evidence separately. If the evidence is insufficient, specify the smallest producer receipt or permission that could settle the use.
- [x] Write `P-ITA-MIX` and `P-ACS-MIX` rows. Record the R8.4 amendment and successor assignment prerequisites for 2023 ITA county area-mix fitting, the selection exclusion, the AM4 exclusion for its proposed ACS judge and the separate admission condition for any other ACS operational read.
- [x] Run `rg -n 'P-(JUDGE|RECORDS|COUNTS|ITA-MIX|ACS-MIX)' specs/findings/labor-market-embeddings-stage-3-findings.md`. Confirm all five groups are present and that judge permissions, access, alternative count releases and the conditional pairing each have a distinct disposition. Commit only the finding.

### Task 3 — Reconcile the finding and hand off downstream actions

**Files**

- Modify: `specs/findings/labor-market-embeddings-stage-3-findings.md`

**Interface** — The final finding supplies a decision and a next action for each documented use. **Downstream actions** maps Stages 4–7 to supporting row IDs, conditions and affected claims.

- [x] Write the four downstream entries. Stage 4 consumes the codebook and separate filed-label and acceptable-label benchmark decisions. Stage 5 consumes the fitting decision per arm and applicable judge terms. Stage 6 consumes the co-ownership and employer-record decisions, independent of retrieval. Stage 7 requires both a qualified judge and an independent fitting assignment.
- [x] Cross-check each row against the design's five fields under **Deliverable** and all nine inventory groups under **Required dispositions**. Confirm every row has a reason and next action. Mark inapplicable source fields explicitly. For each authorized overlap measure, trace its numerator, denominator, grouping unit and source pair. For each material unknown, trace the required evidence and affected claim.
- [x] Apply the five checks in **Review Focus**. Inspect each permission against the combination of named consumer, release, role and partition. Check that each relevant freeze and opening entry identifies authority, prerequisites and logging and binds the release and partition to eligible keys, scoring rules and applicable downstream decisions.
- [x] Verify every cited tracked revision and path with `git -C "$evidence_repo" cat-file -e "$revision:$evidence_path"` and inspect cited headings or receipts. Verify that `git diff --check -- specs/findings/labor-market-embeddings-stage-3-findings.md` exits zero. Review the rendered table and check that the finding contains only permitted aggregate or documentary evidence. Record check results and any qualified exceptions in the finding, then commit only that file.
- [x] After final review resolves, run the writing-plans completion protocol. Carry the actual Stage 4–7 dispositions into the handoff. Use the Stage 3 completion stamp only when the verification and final review are complete.

## Handoff to later stages

- **Stage 4.** Use [retrieval dispositions](../../findings/labor-market-embeddings-stage-3-findings.md#retrieval-dispositions) to prepare the full 1,012-leaf codebook references. R-FILED and R-ADJ each require their own successor admission. Filed-code agreement and acceptable-code performance remain distinct claims.
- **Stage 5.** Use [fitting dispositions](../../findings/labor-market-embeddings-stage-3-findings.md#fitting-candidates-for-retrieval). The verified partial synthetic checkpoint awaits a fitting decision and judge-overlap checks. New York DBE remains on Hold and other DBE releases await qualification. Each comparison also needs an applicable judge.
- **Stage 6.** Use [shared-employer dispositions](../../findings/labor-market-embeddings-stage-3-findings.md#shared-employer-dispositions) for the historical count and scoring contract. The successor development and sealed roles remain pending separately. Concentration and employer-cluster uncertainty require additional authorized evidence.
- **Stage 7.** Use [downstream actions](../../findings/labor-market-embeddings-stage-3-findings.md#downstream-actions) with the Stage 6 qualified judge. 2023 CBP requires qualification before use. ITA area-mix fitting requires an R8.4 amendment and a successor assignment. AM4 excludes ACS workplace area mix from judging an ITA-area-mix-trained embedder.
