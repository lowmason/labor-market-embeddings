
Ranking Detailed SOC 2018 Codes from Job Duties: Research Design for Project 05B
Research cutoff: November 30, 2026. The project’s shared brief, source manifest, and the 05B prompt were located in the user’s File Library. The brief explicitly defines 05A role overviews and 05B duties as distinct occupation-retrieval inputs, fixes SOC 2018 as the occupation reference, requires source-role accounting and sealed evaluation, and says that a source should not be treated as training or evaluation evidence merely because it is obtainable. 
 The pinned R6 and R8 documents were also accessible at the exact commits named in the manifest, so their contents do not need to be reconstructed or inferred. 

The central conclusion is that SeasonalJobs is a promising 05B acquisition source, especially for H-2B, but it is not yet an approved 05B benchmark under the pinned protocol, and jobDuties alone should not be treated as a complete historical corpus or an unquestioned gold label. R6 says that an evidence family with no protocol section is not scored; its current sections cover other named evidence families, not SeasonalJobs. Any use of SeasonalJobs for model selection, training, or judging therefore requires a new explicit evidence-role assignment and protocol amendment rather than inheritance from existing NAICS work. 

Decision brief
The strongest baseline should be a full-universe lexical/hybrid retrieval system, not a neural classifier trained immediately on SeasonalJobs. Build one candidate document for each of the 867 detailed SOC 2018 occupations from official BLS definitions plus separately versioned O*NET views, and score all candidates exhaustively. BM25, character n-grams, exact/normalized title matches, and a frozen dense encoder provide an inexpensive reference that is unusually important here because diagnostic equipment names, operations, materials, and occupational terminology can be more discriminating than broad semantic similarity. The 2018 SOC contains 867 detailed occupations, so there is no technical need to introduce approximate nearest-neighbor retrieval before exhaustive scoring has been measured. 

The most defensible practical neural candidate is BGE-M3 used as a controlled retrieval family rather than as a presumed winner. The same 569M-parameter model can produce dense, learned-sparse, and multi-vector scores, handles inputs up to 8,192 tokens, and is released under the MIT license. That makes it unusually useful for an experiment whose scientific question is whether lexical evidence, whole-document semantic compression, or fine-grained late interaction matters for duties: several retrieval modes can be compared without changing every other component at once. Its published evidence is generic multilingual/information-retrieval evidence, however, not evidence on SOC coding or SeasonalJobs. 

The higher-risk candidate is a task-set / multiple-instance retrieval model: segment duties into coherent task units, encode each task and several views of every occupation, compute task-to-code similarities, and aggregate the task evidence with either a transparent top-task pooling rule, Deep Sets, or a Set Transformer. Deep Sets provides a principled permutation-invariant architecture, while Set Transformer adds attention among task instances and an inducing-point form that can reduce set-attention complexity. This architecture directly represents the scientific hypothesis in 05B—that a set of distinct duties contains information lost by whole-document averaging—but neither paper demonstrates occupation coding, so this is a project hypothesis rather than a state-of-the-art claim for 05B. 

A compact shortlist is therefore:

Role	Candidate	Why it belongs	Primary risk
Strong reference	BM25 + character n-grams + title/alias matching; optionally reciprocal-rank or calibrated score fusion with a frozen dense encoder	Preserves exact tools, products, operations, abbreviations and titles; cheap exhaustive scoring across 867 codes	Vocabulary mismatch and paraphrase
Practical candidate	BGE-M3 dense + sparse hybrid, with separate whole-duty and segmented-task variants	One reproducible model supports dense, sparse and multi-vector retrieval and long inputs; MIT licensed 
Generic IR training may not transfer to occupational distinctions
Reranker	Qwen3-Reranker-0.6B over a fixed shortlist	Current open model family has dedicated 0.6B/4B/8B rerankers and 32K context; 0.6B weights are Apache-2.0 
Cost per query–code pair; author-reported generic retrieval results do not establish 05B quality
Structure-sensitive candidate	Task encoder + Deep Sets/Set Transformer, or task-to-code MaxSim	Tests whether individual duties and interactions among duties add value beyond a single vector 
Weak document-level labels do not identify which task supports which SOC
Higher-capacity retrieval	ColBERTv2-style late interaction	Retains token-level evidence rather than forcing a single vector; implementation/model are MIT licensed 
More vectors and scoring operations; generic IR evidence only
Long-context comparator	ModernBERT-derived encoder or Qwen3 embedding model	ModernBERT was trained with native 8,192-token context; Qwen3 embedding models support 32K sequences and open weights 
Long context can preserve everything while still failing to emphasize the few diagnostic clauses

No empirical 05B winner can be reported from the available evidence. The decision should be driven by the proposed held-out comparisons, not generic MTEB or BEIR rankings. The shared brief explicitly requires that distinction. 

SeasonalJobs source audit and DOL provenance
R8’s pinned assessment identifies SeasonalJobs H-2B as the strongest public source it found for detailed actual-job descriptions with documented agency classification, and H-2A clearance orders as another strong source with particularly explicit assignment provenance. R8 records jobDuties, occupational code/title, title and case-linkage fields for H-2B, and jobDuties, SOC fields, clearance-order number and issue date for H-2A. It also already warns that the feeds are rolling rather than a complete historical archive. 
 Those project findings are well supported by the underlying DOL documentation.

For H-2B, the label is not simply an employer-selected job-board category. DOL states that the employer describes the work on Form ETA-9141; the National Prevailing Wage Center reviews those duties against occupational definitions and tasks and issues the SOC used for the prevailing-wage determination; the subsequent H-2B application/job order must carry the duties and classification associated with that determination. DOL specifically instructs employers to describe fields/products or industries, equipment, working conditions, supervisory responsibilities, and pertinent work tasks. 
 This makes H-2B unusually valuable because the text and final classification have documented agency review, although the employer remains the author of the duty narrative. 

There is an important label-semantic complication. DOL says that if an H-2B duty description contains duties belonging to more than one occupation, NPWC treats the opportunity as a combination of occupations and the prevailing wage is based on the highest applicable occupation. 
 Inference: a single published H-2B code is therefore a defensible job-level administrative target, but it is not evidence that every sentence in jobDuties is a positive example of that SOC. In mixed-duty jobs the recorded classification can reflect a wage/classification rule spanning several occupational components, which is exactly why sentence-level duplication of the whole-job label would inject label noise. 

For H-2A, the provenance is different and must stay different in the dataset. The ETA-790 clearance-order form puts the clearance-order number, issue date, SOC occupation code and title inside a section explicitly designated “FOR STATE WORKFORCE AGENCY (SWA) USE ONLY.” 
 DOL’s H-2A process documentation confirms that the agricultural job order is submitted to and reviewed by the SWA before the H-2A application proceeds. 
 Accordingly, label_provenance = SWA_clearance_order should never be collapsed into the H-2B NPWC_PWD provenance.

Classification edition must be established from the classification event, not the SeasonalJobs posting date. DOL’s 2018-SOC transition notice says that H-2A clearance orders issued after July 1, 2022 receive the appropriate 2018 SOC, while clearance orders already issued with 2010 SOC remain valid. The same transition preserved older H-2B applications linked to PWDs carrying 2010 codes, while PWDs issued on or after the transition use 2018 SOC. 
 R8 therefore correctly instructs the project to use the linked PWD issuance date for H-2B and the clearance-order issue date for H-2A rather than inferring the vintage from a later posting or employment date. 

That distinction is not theoretical. A historical SeasonalJobs H-2B record posted in August 2019 shows code 47-2152.01, “Pipe Fitters and Steamfitters,” alongside detailed employer duties and case number H-400-19184-014850. 
 ONET’s documented taxonomy crosswalk shows that 47-2152.01 was an ONET-SOC 2010 occupation and maps to O*NET-SOC 2019 47-2152.00, which in turn maps to detailed SOC 2018 47-2152. 
 Simply deleting the decimal suffix happens to reach the right six-digit code in this example, but that coincidence is not a valid general mapping procedure.

The correct mapping pipeline is therefore edition-aware. Preserve the exact source string and source title first. For an ONET-SOC 2019 code, use the official ONET-SOC 2019 → SOC 2018 crosswalk; the ONET taxonomy contains 1,016 occupations aligned to the 867 detailed SOC occupations, and multiple finer ONET occupations can map to the same detailed SOC. 
 For older ONET-SOC 2010 strings, first apply ONET’s documented 2010 → 2019 crosswalk and then the 2019 → SOC 2018 crosswalk, retaining all intermediate codes and any non-one-to-one relationship. 
 A derived target field such as soc2018_detailed must therefore be distinguishable from code_original.

The current-feed situation is clear. DOL’s SeasonalJobs feed page, crawled on the research date, says feeds update daily at midnight Eastern time. The 790/790A feed contains H-2A job orders submitted or updated during the previous 20 days; the 9142A feed covers H-2A applications with a Notice of Acceptance in the previous 20 days; and the 9142B feed covers H-2B applications with a Notice of Acceptance in the previous 20 days. DOL describes these as the complete set of data elements for the records in each rolling window, not as a complete historical archive. 

A public historical archive interface does exist. At research time its indexed H-2B view returned tens of thousands of inactive records and included records with 2019 begin dates, detailed duties, employer name, case number and posting date. 
 SeasonalJobs itself was launched in December 2018. 
 But public visibility of old pages is not equivalent to a stable, documented historical bulk corpus: DOL documents the rolling JSON feeds, not a complete archive dump with versioned snapshots. The archive interface itself has also returned transient fetch errors to the crawler. 

The OFLC fiscal-year disclosure files solve only part of that problem. DOL publishes longitudinal quarterly and annual disclosure files, including FY2026 H-2A, H-2B and prevailing-wage files, but says some large open-text fields such as job duties and statements of temporary need are omitted. 
 The FY2026 H-2B record layout makes the limitation explicit: Job Duties and Statement of Temporary Need are not in the disclosure file because they are large open-text fields. 
 The disclosure files can therefore supply case metadata, dates and linkage information, but they are not a substitute for the historical duty corpus.

H-2A has an additional completeness problem: jobDuties can be only a summary of the full clearance order. Current ETA-790A materials provide Addendum C for additional terms and duties, and DOL instructions explicitly permit additional information about duties for different crops or agricultural activities. 
 Real SeasonalJobs records explicitly tell workers that the displayed duty summary does not contain all duties and that ETA-790 attachments contain a more complete list. 
 Consequently, an H-2A build based only on the top-level jobDuties string would sometimes be a truncated-input dataset by construction. The acquisition process should retrieve and preserve addenda/attachments when available and record a duties_completeness state rather than silently calling the summary “complete.”

Licensing also needs a narrower claim than “it is on a federal website.” DOL expressly makes the feeds available to the public and says third-party job-search sites can extract and index newly posted jobs. 
 DOL-created website information is generally public domain, but DOL’s copyright notice separately warns that material created by third parties can retain third-party intellectual-property rights. 
 Because the duties are employer-authored, the public-domain status of DOL-authored material should not automatically be extended to the raw employer prose. Unresolved blocker: before redistribution of a raw-text corpus or unrestricted model-training release, obtain a source-specific legal determination or DOL clarification. Public access and permitted indexing establish access; they do not by themselves establish a blanket redistribution license for employer-authored text. 

There is also no guarantee that every historical record remains recoverable forever. OFLC says records not publicly available may be requested under FOIA, but once a record reaches its authorized destruction date it is permanently destroyed, including electronic backups. 
 That makes a prospective rolling archive valuable now even if historical backfill later proves incomplete.

The source-role position following this audit should be:

Source	Verified observational unit and provenance	Proposed 05B role	Current status under R6
SeasonalJobs H-2B	Employer duty narrative attached to an H-2B opportunity; NPWC-issued classification linked through the PWD 
Candidate train/development source; candidate administrative-label judge only after protocol amendment and adjudication study	Not currently authorized/scored because R6 has no SeasonalJobs section 
SeasonalJobs H-2A	Agricultural clearance order; SOC in SWA-use section; full duties can span addenda 
Separate train/development stratum; possible judge after completeness filtering and protocol amendment	Not currently authorized/scored
OFLC disclosure files	Application/determination metadata; some large text fields omitted 
Linkage, dates, provenance and backfill inventory; not substitute duty text	Acquisition/support only
BLS SOC 2018 definitions	Official code definitions for all 867 detailed occupations 
Candidate-document/codebook construction	Not independent evidence of employer-prose performance
O*NET-SOC 2019 data/crosswalks	Finer occupational taxonomy aligned to SOC 2018, with documented crosswalks 
Alternate titles, tasks, code views, mapping; versioned auxiliary training material	Not a 05B judge
Synthetic or teacher-generated duties/labels	Derived model output	Development augmentation, contrastive curriculum or segmentation experiments only	Never sealed evaluation; roles must be explicit
Independently adjudicated employer-duty sample	Human-reviewed 05B cases with acceptable-code sets	Proposed sealed judge	Requires new R6 section, freeze and pin before model selection

This is deliberately more conservative than simply approving SeasonalJobs because R6’s governing rule is explicit: “no section, no score,” and training is allowed only when the evidence-role specification allows it. 

Formal 05B task, label semantics, and text construction
The target should be defined as a retrieval problem over the complete SOC 2018 detailed-code universe, not classification over whatever codes happen to appear frequently in H-2A/H-2B. For query (q), the system returns a score (s(q,c)) for every detailed SOC 2018 code (c\in C), where (|C|=867), and produces an ordered list. 
 SeasonalJobs can provide labeled query cases for a subset of that universe, but its program eligibility rules make it structurally selected: H-2A covers temporary or seasonal agricultural labor/services, while H-2B is a temporary nonagricultural program. 
 Performance on those programs therefore cannot establish accuracy for permanent professional, healthcare, office, government, military or other occupations that are absent or rare in the source.

The canonical candidate representation should be versioned rather than a single opaque string. One view should contain the official 2018 SOC title and definition; other views can contain BLS direct-match titles and versioned ONET titles/tasks mapped to that SOC. BLS publishes the 2018 SOC definitions, structure and Direct Match Title File; ONET-SOC 2019 is explicitly aligned to SOC 2018 and can be mapped to the detailed SOC with its official crosswalk. 
 Keeping separate views permits an experiment on code-document quality instead of confounding richer documentation with a different encoder.

The duty representation should retain the raw original text as the audit record and derive additional, reversible views. The DOL H-2B classification guidance makes clear why certain details must not disappear: products or industries, equipment, working conditions, supervision and specific tasks are inputs to occupational classification, and DOL’s 2026 H-2B filing guidance specifically warns that generalized duties may fit several occupational classifications while materials, tools, techniques and work environment can resolve the distinction. 
 A normalization pipeline that removes “incidental” nouns or collapses clauses into generic verbs could therefore destroy precisely the evidence that distinguishes neighboring SOCs.

A sensible segmented representation is not “one sentence equals one task.” Instead, identify task propositions retaining action, object, instrument/tool, context/product, supervisory relation, negation/prohibition and important modifiers. Thus “does not repair electrical systems; reports failures to supervisor” must not become two positive tokens, repair electrical systems and supervisor. Negation scope must remain attached to the action, and supervisory information must distinguish “supervises cooks” from “works under supervision.” This design is a proposed preprocessing rule motivated by the fields DOL itself asks employers to supply. 

Generic content should be zoned rather than simply deleted. A manually annotated zoning model can label spans such as occupational duty, tools/materials, work context, physical requirement, qualifications/experience, benefits/transportation/housing, schedule/wage and boilerplate. The retrieval input can then compare raw text with “occupational-content” text while always retaining the original. This matters because archived SeasonalJobs examples can mix true duties with shift schedules, overtime terms, per diem, housing rules, performance standards and termination language in the same visible section. 

The job-level label should remain job-level. For a task-segment model, let the task labels be latent. A transparent score can be

[ s(q,c)=\operatorname{Agg}{t\in T(q)}\left[\max{v\in V(c)}\operatorname{sim}(e_t,e_{c,v})\right], ]

where (T(q)) is the set of task segments and (V(c)) contains several code views. Agg can be mean, top-r mean, log-sum-exp, learned attention, Deep Sets or Set Transformer pooling. A top-r or attention form allows a minority of highly diagnostic tasks to matter without pretending every task is relevant to the recorded code. Deep Sets and Set Transformer are directly suited to permutation-invariant set inputs; Set Transformer additionally models interactions among tasks. 

Mixed-duty cases should not be forced into false certainty during judging. The recorded DOL code should be retained as administrative_reference, while an independently coded sample should permit an adjudicated set (A(q)) of plausible SOC 2018 codes, plus flags such as mixed_occupation, insufficient_detail and administrative_rule_affects_label. DOL itself recognizes multi-occupation H-2B duty combinations. 
 Older occupation-coding research likewise illustrates why task information and ambiguity matter: SOCcer combined job title, tasks and industry because titles alone are often insufficient, and its authors recommended expert review at lower-confidence scores rather than treating automatic coding as universally decisive. 
 That study targets SOC 2010 rather than 05B/SOC 2018, so it is adjacent evidence, not a performance benchmark for this project.

The clearest contemporary adjacent task evidence is Gnehm and Clematide’s 2024 work mapping job-ad task descriptions to ONET work activities. They report substantial gains from task-specific labeled job-ad data, subspan markup and additional occupational context compared with a general SBERT baseline. 
 It supports investigating explicit task spans and domain adaptation, but the paper uses German job ads and predicts ONET work activities rather than U.S. detailed SOC occupations, so its reported numbers should not be transferred to 05B.

Retrieval architectures and critical evidence
A whole-document bi-encoder is the cheapest neural starting point. Encode the complete duty text into one normalized vector and encode each occupation document once; cosine or dot product ranks all 867 candidates. Its objective under supervised adaptation would be a contrastive loss in which the recorded occupation is positive and other codes are negatives. The main concern is representational compression: long duty descriptions with a few highly diagnostic activities can be dominated by generic material, especially when H-2A descriptions contain many crops, routine conditions and boilerplate.

A long-context whole-document encoder asks whether truncation, rather than pooling, is the principal problem. ModernBERT is a current encoder-only option with native 8,192-token context, while Qwen3 embedding models support 32K sequences. 
 These architectures reduce the need for arbitrary truncation, but they do not solve weak job-level supervision or prove that a single vector preserves a rare diagnostic clause. They should therefore be an ablation, not the presumed endpoint.

Task segmentation plus aggregation changes the unit before encoding. A simple variant embeds each task separately and averages, max-pools or top-r-pools task–code scores. A Set Transformer variant lets tasks interact before producing the job representation. The objective can remain document-level contrastive ranking: the aggregate job score for the recorded code should exceed negative codes. Crucially, there is no loss term saying that every task must be close to the job’s code. This is the cleanest way to respect the weak-label structure.

A hierarchical encoder preserves both local and global context: encode task or paragraph chunks locally, then pass their representations through a second document-level encoder. This can distinguish “operate tractor” as an agricultural duty within a larger crop-work description from the same verb in a maintenance job. Its cost is an extra encoding stage and more trainable parameters; its scientific benefit over a set model depends on whether task order and cross-task discourse carry information. Because 05B mostly resembles a collection of duties rather than continuous prose, order-sensitive hierarchical models should be compared with an order-invariant set model rather than assumed superior.

Multi-vector / late-interaction retrieval is especially well matched to diagnostic actions and tools. ColBERTv2 retains contextual token vectors and computes fine-grained MaxSim interactions rather than collapsing each document to one vector; its published work positions late interaction between single-vector retrieval and more expensive full cross-encoders. 
 BGE-M3 can likewise generate dense, sparse and multi-vector representations from a single model. 
 For this project the code collection is only 867 occupations, so the extra candidate-vector storage is modest relative to web-scale IR; the real costs are query-side encoding, many similarity operations, and additional training/tuning complexity.

Lexical/hybrid retrieval remains mandatory. SPLADE demonstrates that learned sparse retrieval can preserve exact lexical matching while learning expansion and can be trained with distillation and hard negatives. 
 For 05B, however, supervised hard negatives must be chosen with care: two neighboring SOCs may both be plausible for a mixed-duty job, so hierarchy-neighbor negatives cannot automatically be called wrong. A safer first hybrid is BM25/character scoring fused with a frozen or adapted dense score, followed later by learned sparse retrieval if the benchmark shows a lexical gap.

Reranking should be evaluated after a fixed first-stage candidate set so gains are attributable to the reranker. Qwen3 provides dedicated embedding and reranking models at 0.6B, 4B and 8B, with 32K model sequence lengths and Apache-2.0 weights for the 0.6B embedding model; its repository reports reranking evaluations over candidates produced by its dense retriever. 
 The relevant project experiment is not whether Qwen3 leads a generic leaderboard, but whether a small reranker improves hard SOC distinctions after BM25/BGE-M3 while maintaining calibration and rare-code performance.

The evidence base can be summarized as follows.

Evidence	Actual task and reported evidence	Relevance to 05B	Limitation / reproducibility
SOCcer, 2016	Free-text occupation coding to SOC 2010 using title, tasks and industry; external comparisons showed six-digit agreement substantially below perfect agreement and improved with its confidence score 
Directly adjacent U.S. occupational coding evidence; supports title/task ablations and abstention	Old taxonomy and classical model; not SeasonalJobs
NIOCCS current documentation	ML autocoder predicts SOC 2018 from industry/occupation narratives, but occupation model covers 808 SOC codes rather than all 867 
Useful operational comparator if API use is permitted	Cannot be the required full-universe 867-code reference
Gnehm & Clematide, 2024	Maps German job-ad task descriptions to O*NET work activities; task-specific labeled data and span/context modeling improve over general SBERT 
Supports task segmentation/domain adaptation	Different language and target taxonomy
BGE-M3, 2024	Generic retrieval; dense, sparse and multi-vector modes; up to 8,192 tokens 
Excellent controlled ablation backbone	No occupation-coding evidence; MIT model card 
ColBERTv2, 2022	Generic passage retrieval using token-level late interaction and compressed representations 
Strong test of whether local duty/code matches survive pooling	Not occupation-specific; MIT implementation/model 
ModernBERT, 2024	Bidirectional encoder trained with native 8,192-token context and evaluated on classification/retrieval tasks 
Long-context whole-document comparator	No evidence that long context solves weak labels; Apache-2.0 model weights 
Qwen3 Embedding/Reranker, 2025	Dedicated embedding/reranking models, 0.6B–8B, up to 32K sequence length; author-reported generic retrieval/reranking evaluations 
High-capacity dense/rerank comparator	Larger inference cost; generic benchmarks only; 0.6B embedding is Apache-2.0 
Deep Sets / Set Transformer	General set-function models; permutation-invariant aggregation, with Set Transformer modeling interactions among elements 
Natural architecture for a bag of duties	Pure hypothesis transfer; no occupation retrieval result

The most informative model comparison is therefore not “latest model versus old model.” It is single-vector versus lexical versus task-set versus local late interaction, with code documents, cases, negatives and reranking budget held fixed.

Benchmark, leakage control, calibration, and 05A transfer
Every input comparison should use the same held-out jobs. For each eligible record, materialize at least six deterministic views: raw complete duties; duties truncated to the chosen encoder budget; segmented task propositions; duties plus employer job title; title only; and a content-zoned/de-boilerplated duties view that retains diagnostic action/tool/context spans. H-2A records known to omit addenda should either have the addenda recovered or carry an explicit “summary-only” flag and be reported separately rather than mixed into the complete-duty condition. DOL forms and live records demonstrate that addenda can contain additional job-duty material. 

The primary ranking metrics should be Top-1 accuracy, full-universe Recall@k and MRR, all computed over the same 867-code candidate set. Macro-by-code Top-1/Recall should prevent dominant seasonal occupations from determining the headline. Secondary reporting should include broad/minor/major-group error severity, but hierarchical near misses should never replace exact detailed-SOC ranking as the primary objective because SOC 2018 defines the detailed occupation as the target classification unit. 

Two notions of correctness should remain separate. administrative_agreement scores the DOL-derived mapped code exactly. adjudicated_acceptability scores whether a prediction lies in an independently reviewed acceptable-code set. The latter is required to distinguish an actual retrieval error from a mixed job, an insufficiently specific description, or a defensible alternative occupation. This separation is particularly important for H-2B because DOL explicitly recognizes combinations of occupations in a single job opportunity. 

Calibration should be performed only on the development partition. A simple first implementation can calibrate the top-code probability or score margin with temperature scaling or isotonic/logistic calibration and report Brier/log loss, reliability plots and expected calibration error. Abstention should be evaluated with risk–coverage curves: how Top-1 error changes when the system defers the lowest-confidence fraction for review. The operational target should be a predeclared coverage at a tolerated error level rather than an arbitrary raw similarity threshold. No current source establishes a correct numeric threshold for 05B, so that threshold must be selected prospectively on development data.

Breakdowns are not optional. At minimum report H-2A and H-2B separately, each observed detailed SOC, duty-length bins, complete-versus-summary duties, common-versus-rare code bins, mixed-duty/adjudicated-ambiguity status, and records with legacy-to-2018 mappings. Because H-2A and H-2B arise from different programs and different coding processes—SWA clearance-order classification versus NPWC/PWD classification—a pooled score can conceal a model that works on one process and fails on the other. 

Leakage prevention must be stronger than random case splitting. R6’s existing ITA protocol already demonstrates the project principle that normalized duplicate descriptions must remain in one partition and that a sealed judge should not train the embedder or supply hard negatives. 
 For a new SeasonalJobs protocol, form connected groups before splitting using case lineage, shared PWD or clearance-order identifiers, canonicalized employer identity, related public employer attributes, preparer/agent identity when legally/publicly available, exact templates, high-overlap n-gram/MinHash signatures, semantic near-duplicates, and repeated applications across years. Any component spanning partitions should be assigned as a unit.

Stable employer grouping is itself an acquisition issue. DOL’s public disclosure regime excludes some personally identifying fields, including FEIN in relevant contexts. 
 The benchmark should therefore retain all source-native public employer identifiers and addresses that are legally available, construct a documented entity-resolution key, and report uncertainty rather than pretending employer names are perfectly resolved. Case identifiers, PWD numbers and H-2A clearance-order numbers must remain untouched alongside any derived cluster IDs.

Template and paraphrase leakage deserves a separate audit. Seasonal programs can contain recurring regulatory language, employer templates and preparer-generated prose. A random split may reward memorization of a template or employer sequence rather than occupational generalization. The benchmark build should freeze duplicate/near-duplicate clusters before model selection, publish only aggregate leakage diagnostics for the sealed partition, and run at least three generalization regimes: new wording within seen occupational codes; new employers/templates; and forward-time applications. This is a proposed strengthening consistent with R6’s existing sealed-evidence philosophy. 

Synthetic text and teacher-generated annotations should have explicit development-only roles. Synthetic duty descriptions can test whether a model understands codebook distinctions or can augment contrastive training if licensing/protocol rules permit, but they cannot establish employer-prose performance. Teacher models may propose task boundaries, boilerplate zones or plausible alternatives for human review; they must not manufacture the final evaluation labels. This follows the shared brief’s explicit instruction not to fill a real-world benchmark gap with synthetic evaluation. 

For 05A versus 05B, sharing a code encoder is more defensible initially than forcing identical query handling. 05A is a role overview; 05B is a potentially long set of duties. The first transfer study should therefore compare four matched systems: a 05A-trained encoder evaluated on both 05A and 05B; a 05B-trained encoder evaluated on both; a jointly trained shared base with task-specific query adapters/pooling; and two fully separate retrievers. The occupation candidate documents, candidate universe, training budget and reranker should be held constant. The joint model should be accepted only if it is separately non-inferior or superior on both 05A and 05B according to predeclared margins; a pooled average is not an acceptable decision statistic. The project brief already requires the two inputs to be evaluated separately. 

Auditable acquisition and implementation design
The first priority is to begin a prospective immutable SeasonalJobs archive. Every daily feed snapshot should be stored before transformation with retrieval timestamp, HTTP metadata where available, feed type, source-record count, raw SHA-256, schema/dictionary version and software/environment lockfile. The 20-day rolling feed means a reproducible history can be built prospectively even though DOL does not provide a complete historical JSON dump. 
 The FY disclosure files should be separately snapshotted and used to enumerate/link cases and classification events, not assumed to contain duty text. 

Historical acquisition should proceed in layers. First inventory archived SeasonalJobs case pages and any publicly retrievable job-order forms/addenda by case number. Second join them to OFLC disclosure/PWD metadata. Third request missing full ETA-9141/PWD records, H-2A clearance orders and associated addenda through the documented FOIA route when necessary. DOL explicitly permits FOIA requests for OFLC records not available through public disclosure, subject to its retention schedule. 
 A “historical corpus complete” flag should not be asserted until case-count reconciliation establishes what proportion of the disclosure inventory has recoverable full text and provenance.

A minimum normalized record should retain, without overwriting, program, source_feed, retrieved_at, raw_snapshot_sha256, case_number, pwd_number or clearance_order_number, public employer identity fields, public preparer/agent fields if available, employer title, jobDuties_raw, addenda/attachments, completeness status, employment dates, posting date, classification-event date, code_original, code_title_original, code_assignment_actor, classification_edition, form version, mapping crosswalk/version, soc2018_detailed_derived, and every mapping intermediate. The derived SOC 2018 code should never replace the original string.

The build should assert edition rules mechanically. An H-2B record cannot be marked SOC2018_native merely because its posting occurred after July 2022; the linked PWD event governs. An H-2A record uses the clearance-order issue event. DOL’s transition documentation explicitly preserves legacy 2010 classifications in linked records, so a missing issuance date should become edition_unresolved, not be imputed from posting date. 

The mapping code should load frozen copies of ONET’s official taxonomy crosswalks and produce a mapping audit table with original taxonomy, original code, intermediate ONET-SOC 2019 code(s), final SOC 2018 code(s), mapping cardinality and mapping-source checksum. O*NET publishes both the 2010→2019 and 2019→2018-SOC relationships. 
 Non-one-to-one mappings must remain explicit and should be reviewed before the case enters exact-label training or judging.

For implementation, Polars + Parquet is an appropriate data-preparation stack, with raw snapshots never mutated. PyTorch/Transformers can cover ModernBERT and Qwen3; FlagEmbedding supplies BGE-M3; current Sentence Transformers infrastructure also supports multi-vector encoders, though the initial ColBERT implementation can remain its reference code. BGE-M3’s model card currently reports 569M parameters, about 2.27 GB of model files, and MIT licensing; Qwen3-Embedding-0.6B is 0.6B parameters with Apache-2.0 weights; ModernBERT-base is 149M parameters and Apache-2.0. 

As a project engineering estimate rather than a benchmarked requirement, frozen scoring and parameter-efficient adaptation of the base-size models should be feasible on a single modern accelerator, while full long-context fine-tuning and large-batch contrastive learning may require gradient accumulation, checkpointing or multiple GPUs. The correct resource decision should be made after measuring the acquired duty-length distribution rather than assuming all cases require maximum context. The candidate universe itself is only 867 codes, so candidate-document embeddings can be fully precomputed and exact scoring should remain the default until latency measurements justify more retrieval infrastructure. 

The benchmark bundle should contain no mutable final-evaluation file. Instead it should be pinned like R6’s existing evidence: immutable run identifier, hashes, documented grouping/split algorithm, selecting partition, sealed judging partition, one-opening log, candidate codebook hashes, mapping files and software revision. R6 already requires verified evidence to name a run and detached pin and treats a new bundle as requiring an amendment before it is read. 
 SeasonalJobs should receive the same standard through a new dedicated section rather than an informal exception.

Ranked experiments and stopping rules
Priority	Experiment	Fixed controls	Question resolved	Result that changes the program
First	Source/label audit and strong baseline: BM25, character n-grams, title aliases, frozen dense retrieval; administrative-reference and adjudicated subset scoring	Same 867 candidates, same held-out clustered cases, no supervised SeasonalJobs adaptation	Is the bottleneck source quality/labels or representation? How much does title alone already explain?	If full-duty lexical/dense systems barely exceed title-only or adjudication reveals substantial target ambiguity, improve benchmark before more model work
Second	Input-form factorial: title only; complete duties; deterministic truncation; segmented tasks; duties+title; content-zoned duties	Same model, code documents and cases	Does duty structure or extra text add information beyond title? Does truncation matter?	If segmented tasks do not outperform matched full text and truncation has little effect, do not build a task-specific architecture
Third	Representation ladder: BM25/char → dense BGE-M3 → sparse+dense hybrid → BGE-M3 multi-vector/ColBERT → task-set aggregation	Same training partition and negatives; same candidate docs; same tuning budget as far as practical	Is improvement from semantic encoding, lexical expansion, local interaction, or explicit set structure?	Adopt the simplest method whose paired gains survive employer/template/time splits and rare-code reporting
Fourth	Reranking and ambiguity: fixed first-stage top-k, then Qwen3-Reranker-0.6B; calibrate and evaluate abstention	First-stage candidate set frozen before reranker tuning	Does expensive pairwise reasoning resolve neighboring SOCs, and can low-confidence cases be safely deferred?	Keep reranker only if it improves exact and adjudicated metrics without unacceptable cost or calibration degradation
Fifth	05A↔05B transfer: 05A-only, 05B-only, joint shared-base/task-specific adapters, separate retrievers	Same code encoder/docs, seeds and evaluation definitions	Can one encoder serve both query types without hiding task-specific weakness?	Share weights only if both task-specific evaluations meet their own predeclared non-inferiority/adoption rule

The primary analysis should use paired uncertainty because every competing input/model sees the same held-out cases. Cluster bootstrap or a hierarchical bootstrap should resample at the leakage-control cluster rather than pretending repeated applications/templates are independent observations. Macro-by-code uncertainty should additionally expose whether a headline gain is concentrated in a few high-frequency occupations. These are proposed benchmark rules, not measurements.

The decisive duty-structure test is the second and third experiments together. If duties + title beats title only, but segmented tasks do not beat a whole-document encoder, duties have value but special structure modeling does not. If segmented task aggregation or late interaction beats the same encoder on full text—especially on long, mixed-duty and rare-code cases—there is evidence that local duty structure matters. If de-boilerplated duties perform as well as or better than raw duties while preserving diagnostic spans, generic language is a nuisance signal. If title-only remains competitive even on new-employer/template splits, much of the apparent 05B performance may be title memorization rather than interpretation of duties.

Adoption should require more than a higher pooled Top-1. A candidate should improve or meet a predeclared margin on exact Top-1, MRR and macro-by-code performance; should not conceal material regressions in H-2A, H-2B, rare codes, long descriptions or new-employer/template cases; and should show usable calibration or risk–coverage behavior. The numerical margin belongs in the new protocol and should be frozen before the sealed judge is opened. R6’s existing design similarly separates development selection from sealed judgment and requires the evidence universe to accompany reported scores. 

Evidence status, blockers, and priority reading
The principal verified evidence is strong enough to justify acquisition and baseline work. The shared brief and exact pinned R6/R8 were found. 
 R6 presently gives SeasonalJobs no scoring/training authorization. 
 DOL verifies the distinct H-2B NPWC/PWD and H-2A SWA clearance-order coding processes, the July 2022 SOC-edition transition logic, the 20-day rolling feed windows, and the omission of large duty fields from ordinary disclosure files. 
 ONET provides the documented crosswalks needed to translate finer or legacy ONET-SOC labels into detailed SOC 2018 without discarding provenance. 

The important unresolved blockers are source-governance and corpus completeness rather than absence of model ideas. A new R6 section must assign SeasonalJobs train/select/judge roles before any project score is treated as evidence. The project still needs a reconciled historical inventory proving which cases have full duty text, classification-event dates and H-2A addenda. Employer-authored duty-text reuse/redistribution rights require source-specific clarification because DOL’s general public-domain policy does not automatically cover third-party material. 
 Stable employer/related-employer grouping will require documented entity resolution because confidential identifiers are not universally available in public disclosure. 
 Finally, SeasonalJobs remains a seasonal-program-selected population; broader 05B validity requires at least one independent occupation-description source or a deliberately collected/adjudicated sample outside H-2A/H-2B. R8 itself identifies full ETA-9141/PWD records and O*NET Occupational Code Assignment cases as promising acquisition targets rather than already available bulk corpora. 

The priority reading sequence is DOL’s H-2B classification guidance and SOC-transition notice for label meaning and vintage; the pinned R6/R8 for project governance; BLS/O*NET taxonomy documentation for the codebook and mappings; SOCcer for U.S. title/task occupation coding; Gnehm and Clematide for task-to-ontology alignment; BGE-M3 for a unified dense/sparse/multi-vector testbed; ColBERTv2 for late interaction; and Deep Sets/Set Transformer for the structure-sensitive alternative. 

Representative BibTeX for the most important modeling papers, verified against the cited publisher/arXiv records, is:

bibtex
Copy
@article{chen2024bgem3,
  title   = {BGE M3-Embedding: Multi-Lingual, Multi-Functionality,
             Multi-Granularity Text Embeddings Through Self-Knowledge Distillation},
  author  = {Chen, Jianlv and Xiao, Shitao and Zhang, Peitian and
             Luo, Kun and Lian, Defu and Liu, Zheng},
  journal = {arXiv preprint arXiv:2402.03216},
  year    = {2024}
}

@inproceedings{santhanam2022colbertv2,
  title     = {ColBERTv2: Effective and Efficient Retrieval via Lightweight Late Interaction},
  author    = {Santhanam, Keshav and Khattab, Omar and Saad-Falcon, Jon and
               Potts, Christopher and Zaharia, Matei},
  booktitle = {Proceedings of NAACL-HLT},
  year      = {2022}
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
The defensible next state for 05B is therefore not “SeasonalJobs approved” and not “train the latest embedding model.” It is an immutable prospective SeasonalJobs acquisition, a historical completeness and licensing audit, an explicit R6 role amendment, edition-aware reconstruction of H-2A/H-2B labels, and a sealed benchmark in which title-only, complete duties, truncation, segmented tasks and task-aware retrieval are compared on exactly the same clustered cases. Only that design can establish whether duty structure contributes information beyond titles, templates and generic seasonal-job language. 