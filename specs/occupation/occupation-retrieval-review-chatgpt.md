# Ranking detailed SOC 2018 occupations from job text

*Research review, December 2, 2026. The source reviews cover evidence through November 30, 2026.*

Given text describing the work of one job, return a ranked shortlist from all **867 detailed
occupations** in the 2018 U.S. Standard Occupational Classification (SOC). A job description and
a list of duties are two ways to supply the same query. Both use the same text preparation,
candidate documents, retriever, reranker, confidence threshold and evaluation protocol.

**Recommendation.** Build a real, independently coded benchmark and an exhaustive lexical
baseline. Department of Labor SeasonalJobs records provide employer text paired with agency
decisions for particular seasonal jobs. O*NET Occupational Code Assignment cases could broaden
that evidence if paired case records can be obtained. The source audit identified no public,
ready-to-use benchmark with independent detailed SOC labels across the full range of U.S. jobs.
A benchmark can cover a subset and disclose that coverage while still ranking all 867 codes.
The model comparisons below are proposals. [BLS SOC 2018][bls] · [Project source audit][sources]

## One job, one query

The required input is the text of the work. An employer-supplied job title is optional under the
same rule for every query. Preserve the original text and its source fields. For scoring, read
list items in their supplied order, strip list markers and normalize whitespace just as for
paragraphs. Preserve words, qualifiers, negation and the relationship between an action and its
object. The model receives the same fields for every job.

| Supplied input | Text scored by the retriever |
| --- | --- |
| A paragraph reading “Check time sheets. Calculate deductions. Issue paychecks.” | Check time sheets. Calculate deductions. Issue paychecks. |
| Three list items reading “Check time sheets.”, “Calculate deductions.” and “Issue paychecks.” | Check time sheets. Calculate deductions. Issue paychecks. |

With the same optional title and model version, this pair must produce identical scores and
rankings. Genuine differences in what the writer says can affect the result. “Supervises cooks”
and “works under the supervision of a cook” convey different work. Qualifications and working
conditions that occur naturally in the supplied text remain traceable. Exclude separately supplied
employer identity, wages, benefits, required qualifications, industry, administrative code and
code-derived title from the primary query. A title-only run, a text-only run and a run with
explicit industry context can quantify what those fields add on the same jobs.

Build versioned documents for each candidate. Keep the BLS title, definition, Direct Match
Titles, illustrative examples, exclusions, cross-references and hierarchy as identifiable
fields. Add O*NET alternate titles and task statements as separately versioned fields mapped
to detailed SOC. An exclusion identifies a competing occupation and must retain that meaning
when scored. These sources describe the candidates. Evaluation requires independently authored
text about actual jobs. [BLS definitions and title files][bls] · [O\*NET crosswalks][onet]

## What the available sources can establish

Assign a role to each source or partition before using it. The following are proposed roles.
The pinned `embedding-data` protocol (R6) ties a score to a named consumer, evidence family,
run and permitted use. Its existing NAICS assignments grant no occupational evaluation or
training role. R8 is the companion survey of sources for job text and codes.
[R6 evaluation protocol][roles] · [R8 source survey][sources]

| Source and unit | Who wrote the text and assigned the label | Appropriate use and limitation |
| --- | --- | --- |
| O*NET Occupational Code Assignment (OCA), one request | A requester describes the job in Part A. An occupational analyst returns the O*NET-SOC assignment and explanation in Part B. | Request linked forms, original fields, dates, revisions, taxonomy edition and release terms. A promising adjudication source. Historical volume, coverage and bulk availability remain open. [OCA process][oca] |
| SeasonalJobs H-2B, one nonagricultural opportunity | The employer supplies the work narrative. The National Prevailing Wage Center (NPWC) issues the occupational determination used for the prevailing wage. | Candidate for authorized training or development on a distinct partition, and for measuring agreement with an administrative decision. A job combining occupations can carry the code associated with the highest applicable wage. [DOL guidance][h2b] |
| SeasonalJobs H-2A, one agricultural clearance order | The employer describes the work. The State Workforce Agency enters the SOC in its portion of the clearance order. | Retain the distinct assigning authority, clearance-order issue date and any addenda. The displayed text can omit crop-specific activities in attachments. H-2A and H-2B cover selected labor markets. [DOL forms][forms] · [Source audit][sources] |
| Full ETA-9141 prevailing-wage cases and OFLC disclosures | The employer supplies the job information and may suggest a code. The Office of Foreign Labor Certification issues the determination. | Request the original text, determinations and redeterminations to extend coverage. Disclosure files supply case IDs, dates and issued codes, but can omit large narrative fields. Record suggested and issued codes separately. [OFLC disclosure files][oflc] |
| USAJOBS, one federal announcement | Federal agencies write the announcement. Its native classification is an Office of Personnel Management occupational series. | The Historic JOA and Announcement Text APIs supply real hiring language. A series-to-SOC crosswalk gives a derived label and can depend on supervisory status. Use for adaptation, template analysis or sampling for independent coding. Report federal coverage. [USAJOBS APIs][usajobs] |
| American Community Survey (ACS), one worker's job | Workers or household proxies supply job names and activities. Census assigns occupation categories through automated and clerical coding. | The public 2019 write-in sample supports a test of different authors and wording. Keep its Census label and candidate set. Ambiguous expansions need independent coding for exact detailed-SOC evaluation. [Public-use write-in sample][acs] |
| SOCcer study corpora and NIOCCS-coded records | SOCcer studies compare predictions with expert coding, generally to SOC 2010. NIOCCS produces automated codes from narratives. | The studies inform baselines and human referral. Underlying research corpora can have access restrictions. NIOCCS covers 808 SOC codes in its documented scheme and can serve as a partial-universe comparator. Its predictions are machine labels. [SOCcer][soccer] · [NIOCCS coding schemes][nioccs] |
| Official taxonomy, synthetic or teacher-generated text | BLS and O*NET document occupations. Generated texts and labels inherit information from their sources. | Use taxonomy for the candidate index and permitted code-side learning. Synthetic text can exercise the software or support an authorized training experiment. A paraphrase or summary of a job remains linked to that job and supplies no independent judging example. |

### Acquisition, edition and provenance

Preserve SeasonalJobs feed snapshots prospectively while seeking paired OCA cases and full
ETA-9141 records. DOL's feeds cover rolling 20-day windows, using update or acceptance events
depending on the feed. Record the retrieval time, feed, schema, row count and checksum. For
historical coverage, link archived case pages, forms and addenda to the disclosure inventory.
H-2A Addendum C can carry work omitted from the advertised summary. Request missing records
through the applicable agency process, including FOIA where appropriate and records still exist.
Report how many expected cases have recoverable text, a classification event and an interpretable
code. A public archive page establishes the existence of a case. Completeness requires reconciling
the inventory. Record source-specific rights for storage, training and redistribution of
employer-authored text.
[SeasonalJobs feeds][feeds] · [OFLC disclosures][oflc] · [Source survey][sources]

For H-2B, determine the original SOC edition from the linked prevailing-wage determination
(PWD) and its issuance date. DOL applied SOC 2018 to PWDs issued **on or after July 1, 2022**.
For H-2A, its notice specifies clearance orders issued **after July 1, 2022**. Later postings
can carry a still-valid earlier determination. Keep missing or conflicting edition evidence
unresolved. Preserve the source code and title, assigning authority, source edition, event date
and every crosswalk step. For legacy `O*NET-SOC 2010` records, follow the documented mapping to
`O*NET-SOC 2019` and then to detailed SOC 2018. A decimal suffix carries taxonomy information.
Stripping it cannot establish
the mapping. Retain the candidate set for a one-to-many mapping and flag it for review before
exact-code scoring. [DOL transition notice][transition] · [O*NET crosswalks][onet]

If case records prove inaccessible or narrowly concentrated, sample real announcements from
multiple employers and have them independently coded. The original review proposed roughly
five independently sourced, adjudicated jobs per represented code as a *planning illustration*
for broad macro-by-code coverage. Across all 867 codes this is 4,335 jobs. Pilot agreement,
occupational coverage and uncertainty should determine the eventual sample size. Publish the
codes with little or no support. A mixed job and a job described too briefly are both legitimate
observations of where a coding service will need help.

## Benchmark and adjudication

Use one immutable bundle with one primary observation per job and a linked table of acceptable
labels. When several records describe the same job, link them through case lineage before
splitting. Freeze a deterministic rule for choosing the primary text. Preserve alternate wording
or renderings for paired checks. Each underlying job gets one vote in the primary score.

| Record | Fields to preserve |
| --- | --- |
| Source and case | Source, program, author, case and revision IDs, PWD or clearance-order ID, employer/agency group, template and near-duplicate group, relevant dates, rights and assigned evidence role. |
| Text | Raw text and title, original field names and order, attachments and completeness, canonical query, extraction version, explicit-label and taxonomy-copy flags. Keep public employer/preparer linkage fields in the audit data. |
| Classification | Native code, title, taxonomy, edition, assigning actor and event, suggested and issued codes, mapping path/version/cardinality, derived SOC 2018 candidate set. |
| Independent judgment | Primary detailed SOC when supported, acceptable-code set, independent coder decisions, adjudication status and rationale, mixed occupation, insufficient detail and residual “all other” judgment. |
| Reproduction | Source snapshot and detached hashes, codebook and crosswalk releases, split/grouping version, software revision, training seed where applicable, selection record and sealed-opening log. |

Give two independent occupational coders the same inference fields the model receives. For
independence, withhold source codes and model predictions from their initial coding. Ask each
coder for a primary code where supported, any defensible alternatives, and the phrase that
distinguishes the work. Where the text is insufficient, record what remains unresolved.
Send disagreements, mixed jobs, “all other” decisions and a random quality-control sample to a
senior adjudicator. Follow the SOC rules for work performed, including the skill and time-spent
rules where multiple occupations fit. An “all other” code requires evidence that the job belongs
in the group and fits no named detailed occupation there. [BLS classification principles][bls]

Preserve two distinct outcomes for every eligible case. **Administrative agreement** compares the
ranking with the recorded, defensibly mapped agency code. **Adjudicated acceptability** compares
it with the independent set of plausible codes. One administrative label belongs to the whole
job. Individual sentences or duties receive no automatic label. Record the fraction with
insufficient detail or an unresolved mapping. Such cases can assess referral behavior and enter
an exact-code denominator only when the relevant reference is resolved.

### Splits and leakage

Assign training, development/selection and sealed judging roles prospectively. Keep renderings
of the same job, case revisions, shared determination IDs, copied templates and near duplicates
together. Use exact hashes, high-overlap word shingles or MinHash, followed by review of probable
paraphrases. Document uncertainty in employer linkage and the distribution of cluster sizes.

Predefine which generalization claim each split tests. A wording test may include different
jobs from the same employer while keeping template clusters intact. A new-employer test also
groups employers and agencies, and groups common preparers where they induce shared templates.
A forward-time test uses later cases and keeps case lineages together across the cutoff. Use
a held-out source to measure population transfer when independent labels exist. A held-out
occupation is a separate diagnostic of how much the code documents enable generalization.

Remove explicit answer codes and mechanically appended official titles from the query. Keep
authentic employer titles, flag near-verbatim matches to definitions, Direct Match Titles and
O*NET task text, and report how much those matches contribute. Freeze split identities, minimum
support, evidence roles, metrics, adoption margins and referral threshold before the sealed
opening. Fit weights and mine negatives on the authorized training partition. Select models and
calibrate confidence on the development partition. A new occupational evidence family needs
its own section and verified pin under R6. [Evaluation protocol][roles]

## Retrieval methods and experiments

Start by scoring the entire catalog. At 867 candidates, exhaustive retrieval makes every rank
observable and permits exact comparison of shortlists. Cache candidate representations by
release. Use identical code documents, cases, title policy, split, seeds and tuning budget for
paired model comparisons. Choose a representation for the entire task. For example, an experiment
that segments text into work activities applies the same segmenter to every query.

| Comparison | What to hold fixed and what it tells us |
| --- | --- |
| **Lexical reference.** Exact/normalized title and alias matches, word TF-IDF or BM25, and character 3–5-grams. | Score all codes. Compare title-only code documents, definitions, definitions plus titles, and the full set of views. Tools, abbreviations, materials and spelling variants expose what a lexical baseline already solves. |
| **Frozen dense and hybrid retrieval.** Compare an E5 bi-encoder with BGE-M3 dense and sparse modes. Try reciprocal-rank fusion, or select a blend of lexical and dense scores on development data from a prespecified set of weights. | Keep the winning lexical document construction fixed. Compare whole-text embeddings and the best-matching candidate views. BGE-M3 also permits multi-vector comparisons within the same model family. [E5][e5] · [BGE-M3][bge] |
| **Evidence within long text.** Compare full text, a fixed truncation budget, spans with boilerplate marked, and deterministic segments that keep actions, objects, tools, modifiers and negation together. | Use paired views of the same jobs and the same inputs for all models in an arm. Compare mean, max or top-segment pooling with a hierarchical encoder, Deep Sets or Set Transformer. Long-context alternatives include ModernBERT and Qwen3. Distinguish the benefit of reading more text from that of pooling it differently. [Deep Sets][sets] · [Set Transformer][set-transformer] · [ModernBERT][modernbert] |
| **Adaptation and late interaction.** Train a contrastive bi-encoder only on an authorized partition. Compare sparse expansion (SPLADE) and token-level MaxSim (BGE-M3 or ColBERTv2) when dense pooling loses diagnostic terms. | Use job-level supervision. Protect all acceptable alternatives. Weight a close sibling as a hard negative only where adjudication or a documented exclusion rules it out. Keep negatives and compute comparable. [SPLADE][splade] · [ColBERTv2][colbert] |
| **Reranking and referral.** Apply a cross-encoder such as Qwen3-Reranker-0.6B to the same fixed top 20–50 candidates. | Keep the first-stage order below the shortlist so all 867 ranks remain defined. Report the shortlist recall ceiling, change after reranking, latency and calibration. Give each pair its candidate's definition and inclusion/exclusion fields. Full-catalog cross-encoding is a possible cost comparison. [Qwen3 embedding and reranking][qwen] |

For a segmented model, one interpretable score takes each segment's best similarity to any view
of a candidate and averages the top few segment scores. Compare that with whole-text scoring
before learning the pooling weights. Mark occupational content, tools, context, qualifications
and boilerplate in derived views. Keep the original so a reviewer can see whether a lost
qualifier explains an error. “Does not repair electrical systems” must retain its negation.
Apply the same logic to text of any length or original layout.

Keep the computational comparison reproducible. Polars and Parquet suffice for the examples,
labels and grouped splits. A lexical library and PyTorch/Transformers cover the main references.
Measure text lengths, encoding time, memory, shortlist recall and query latency before paying
for long context, a learned set model or a larger reranker. Pin weights, tokenizer, license and
software for each evaluated model.

### What prior modeling results support

SOCcer v1 used title, task and industry signals and scored the full SOC 2010 catalog. On 11,991
case-control study jobs it agreed with manual coding on 44.5% of detailed codes and 76.3% of
major groups. The v2 evaluation also found that confidence helped identify cases for expert
review. Those results motivate a lexical reference, exact-code evaluation and human referral.
The texts came from study participants' occupational histories and were coded under an older
classification. [SOCcer v1][soccer] · [SOCcer v2][soccer2]

The immigration-petition study directly examined SOC prediction from job descriptions.
Gnehm and Clematide mapped German job ads to O*NET work activities. Labeled job-ad examples,
marked task spans and occupational context improved their best-mapping precision from 33% for
general-purpose SBERT to 70% in the best configuration. That result motivates testing segments
on U.S. job text, where the target is an occupation. The choice among E5, BGE-M3, ColBERTv2 and
the rerankers remains an empirical question for this benchmark.
[Immigration-petition study][petition] · [Job-ad task study][tasks]

## Evaluation and decision

Use one primary scoring protocol across eligible jobs, regardless of how their work text was
supplied. For job *i*, let *rᵢ* be the best rank of any member of its adjudicated acceptable-code
set in the full 867-code ranking. Top-1 is the share with *rᵢ* = 1, Recall@*k* is the share with
*rᵢ* ≤ *k*, and mean reciprocal rank (MRR) is the mean of 1/*rᵢ*. Fix *k*, tie handling and
eligibility in advance. Report exact agreement with eligible administrative references alongside
these scores, using the administrative code's own rank and denominator.

- **Coverage and errors.** Report pooled job-level performance and macro averages across observed
  primary codes. Give support per code, uncovered codes and the rare-code stratum. For ambiguous
  jobs, group by the adjudicated primary code when one exists. Report same-broad, same-minor,
  same-major and cross-major errors alongside plausible siblings, substantively wrong
  specializations and incorrect “all other” assignments.
- **Robustness.** Show results by source and assigning authority (including H-2A and H-2B),
  employer or template novelty, date, length, attachment completeness, mapping certainty,
  mixed-job status and copied wording. Use the same scoring rule in each breakdown. Record the
  population each source represents so seasonal or federal cases cannot stand in for all U.S.
  jobs. Bootstrap paired differences at the employer, case or template cluster used by the split.
- **Confidence and referral.** Fit a confidence mapping on development data. Compare temperature,
  isotonic or logistic calibration as appropriate. Report reliability, Brier or log loss when
  probabilities are defined, and error among accepted predictions as coverage increases. Choose
  one referral threshold for a predeclared error tolerance and report the fraction sent to a
  human coder, including jobs with insufficient evidence.

**Decision sequence.** First measure label completeness, coder agreement, duplicate structure,
population coverage and baseline retrieval on an authorized pilot. If labels or coverage limit
the claim, improve the corpus or narrow the claim. Next compare document construction, lexical,
frozen dense and hybrid retrieval. Add supervised learning, span pooling, late interaction or
reranking only where a paired development comparison addresses an observed failure and justifies
its cost. Freeze the candidate and decision rules, then make one logged opening of the sealed
benchmark. Apply the predeclared margins, rare-code and source checks, calibration and review
budget to that decision. The same job expressed with different formatting is one retrieval case
throughout.

## Selected bibliography

<details>
<summary>BibTeX for the occupational-coding and retrieval studies</summary>

```bibtex
@article{russ2016soccer,
  title   = {Computer-based coding of free-text job descriptions to efficiently identify occupations in epidemiological studies},
  author  = {Russ, Daniel E. and others},
  journal = {Occupational and Environmental Medicine},
  year    = {2016}
}

@article{friesen2023soccerv2,
  title   = {Evaluation of the updated SOCcer v2 algorithm for coding free-text job descriptions in three epidemiologic studies},
  author  = {Russ, Daniel E. and others},
  doi     = {10.1093/annweh/wxad020},
  journal = {Annals of Work Exposures and Health},
  year    = {2023},
  volume  = {67},
  number  = {6},
  pages   = {772--783}
}

@article{wang2022e5,
  title   = {Text Embeddings by Weakly-Supervised Contrastive Pre-training},
  author  = {Wang, Liang and Yang, Nan and Huang, Xiaolong and Jiao, Binxing
             and Yang, Linjun and Jiang, Daxin and Majumder, Rangan and Wei, Furu},
  journal = {arXiv preprint arXiv:2212.03533},
  year    = {2022}
}

@article{chen2024bgem3,
  title   = {M3-Embedding: Multi-Linguality, Multi-Functionality,
             Multi-Granularity Text Embeddings Through Self-Knowledge Distillation},
  author  = {Chen, Jianlv and Xiao, Shitao and Zhang, Peitian and Luo, Kun
             and Lian, Defu and Liu, Zheng},
  journal = {arXiv preprint arXiv:2402.03216},
  year    = {2024}
}

@inproceedings{santhanam2022colbertv2,
  title     = {ColBERTv2: Effective and Efficient Retrieval via Lightweight Late Interaction},
  author    = {Santhanam, Keshav and Khattab, Omar and Saad-Falcon, Jon
               and Potts, Christopher and Zaharia, Matei},
  booktitle = {Proceedings of NAACL-HLT},
  pages     = {3715--3734},
  year      = {2022},
  doi       = {10.18653/v1/2022.naacl-main.272}
}

@inproceedings{lee2019settransformer,
  title     = {Set Transformer: A Framework for Attention-based
               Permutation-Invariant Neural Networks},
  author    = {Lee, Juho and Lee, Yoonho and Kim, Jungtaek and Kosiorek, Adam
               and Choi, Seungjin and Teh, Yee Whye},
  booktitle = {Proceedings of the 36th International Conference on Machine Learning},
  volume    = {97},
  pages     = {3744--3753},
  year      = {2019}
}

@inproceedings{zaheer2017deepsets,
  title     = {Deep Sets},
  author    = {Zaheer, Manzil and Kottur, Satwik and Ravanbakhsh, Siamak and
               Poczos, Barnabas and Salakhutdinov, Ruslan and Smola, Alexander},
  booktitle = {Advances in Neural Information Processing Systems},
  volume    = {30},
  year      = {2017}
}

@article{warner2024modernbert,
  title   = {Smarter, Better, Faster, Longer: A Modern Bidirectional Encoder
             for Fast, Memory Efficient, and Long Context Finetuning and Inference},
  author  = {Warner, Benjamin and others},
  journal = {arXiv preprint arXiv:2412.13663},
  year    = {2024}
}

@article{zhang2025qwen3embedding,
  title   = {Qwen3 Embedding: Advancing Text Embedding and Reranking
             Through Foundation Models},
  author  = {Zhang, Yanzhao and Li, Mingxin and Long, Dingkun and others},
  journal = {arXiv preprint arXiv:2506.05176},
  year    = {2025}
}
```

</details>

[roles]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/evaluation-protocol.md
[sources]: https://github.com/lowmason/embedding-data/blob/a86eaf0b1a21e515236f61c14827c253919751aa/specs/naics-soc-descriptions-sources.md
[bls]: https://www.bls.gov/soc/2018/home.htm
[onet]: https://www.onetcenter.org/taxonomy.html
[oca]: https://www.onetcenter.org/coding.html
[h2b]: https://www.dol.gov/sites/dolgov/files/WHD/fab/2022-3.pdf
[forms]: https://www.dol.gov/agencies/eta/foreign-labor/forms
[oflc]: https://www.dol.gov/agencies/eta/foreign-labor/performance
[feeds]: https://seasonaljobs.dol.gov/feeds
[transition]: https://flag.dol.gov/index.php/node/23042
[usajobs]: https://developer.usajobs.gov/api-reference/job-apis
[acs]: https://www.census.gov/topics/employment/industry-occupation/guidance/indexes.html
[soccer]: https://pmc.ncbi.nlm.nih.gov/articles/PMC4871757/
[soccer2]: https://pmc.ncbi.nlm.nih.gov/articles/PMC10324641/
[nioccs]: https://csams.cdc.gov/nioccs/HelpCodingSchemes.aspx
[petition]: https://arxiv.org/abs/2110.00078
[tasks]: https://aclanthology.org/2024.lrec-main.963/
[e5]: https://arxiv.org/abs/2212.03533
[bge]: https://arxiv.org/abs/2402.03216
[colbert]: https://aclanthology.org/2022.naacl-main.272/
[splade]: https://arxiv.org/abs/2107.05720
[sets]: https://arxiv.org/abs/1703.06114
[set-transformer]: https://proceedings.mlr.press/v97/lee19d.html
[modernbert]: https://arxiv.org/abs/2412.13663
[qwen]: https://arxiv.org/abs/2506.05176
