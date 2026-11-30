
Ranking Detailed SOC 2018 Codes from Role Overviews: Research Design for 05A
Decision brief and project context
The shared project brief, R6, and R8 were all located in the available project context. The shared brief explicitly distinguishes 05A role overviews from 05B duties, requires SOC 2018 as the occupation reference classification, calls for a source-role ledger and sealed evaluation, and says a benchmark gap is a valid reason to postpone model training rather than substitute synthetic evidence. 
 R6 is the pinned evaluation protocol at commit a86eaf0...; its governing pattern is “no section, no score,” verified pinned evidence, explicit role assignment, development/final separation, and no silent reuse of data permissions across consumers. 
 R8 is the pinned source survey at the same commit; for occupations it identifies SeasonalJobs as the strongest public duties-plus-SOC source, O*NET Occupational Code Assignment cases as a particularly promising acquisition target, and full ETA-9141/PWD records as a potentially broader source available through records requests. 

The central finding is that I did not find an adequate, public, ready-to-use 05A benchmark covering employer-style role overviews with independently defensible detailed SOC 2018 labels across the SOC universe. The closest sources each miss an essential property. SeasonalJobs and ETA-9141 are primarily detailed-duty records and therefore fit 05B better than 05A. 
 O*NET OCA is almost exactly the desired human coding process, including a submitted occupation summary reviewed by an occupational analyst, but no public bulk archive of paired requests and assignments was located. 
 USAJOBS has real role summaries and long-form announcement text at scale, but its native label is a federal occupational series rather than SOC; converting that series to SOC creates a crosswalk-derived label rather than an independent SOC judgment. 
 The ACS public write-in sample contains real job-name and task text with Census-coded occupations, but its classification is the 2018 Census occupation system, which has 569 substantive categories rather than the 867 detailed SOC 2018 occupations, so it cannot serve as exact detailed-SOC ground truth without ambiguous expansion. 

That implies the following decision:

Role	Recommendation	Evidence status
Strong baseline	BM25/TF-IDF plus character n-grams over carefully constructed SOC documents	Directly testable once a real benchmark exists; strong lexical baselines remain necessary because titles and diagnostic terms matter
Most defensible practical candidate	A modern pretrained bi-encoder, followed by sparse+dense fusion and a cross-encoder reranker, trained only after a clean 05A training source exists	Strong adjacent-task evidence from modern IR; not yet validated on 05A
Higher-risk candidate	Multi-vector/late-interaction retrieval over multiple code views, with hierarchy-aware contrastive adaptation	Strong generic retrieval evidence, but added complexity is not justified until the benchmark shows single-vector failure
Immediate project priority	Acquire or construct a real, independently labeled 05A benchmark before optimizing learned models	Directly supported by the source audit

This recommendation is deliberately benchmark-first. The 2018 SOC has 867 detailed occupations, and classification is based principally on work performed rather than job title; “all other” categories are real residual classes rather than ordinary semantic categories. 
 A model comparison conducted only on taxonomy definitions, O*NET task text, synthetic prose, or LLM summaries of 05B records would therefore establish taxonomy reconstruction or synthetic-language performance, not performance on independently authored 05A role descriptions.

Formal definition of the 05A task
I recommend defining the production query as a role overview, not a task inventory:

[ q=(t,s,c) ]

where (t) is an optional employer job title, (s) is a short prose overview describing the role’s purpose, scope, and principal function, and (c) contains only context naturally present in the overview. The scoring system ranks every eligible detailed SOC 2018 code (o):

[ r(q)=\operatorname{argsort}_{o\in\mathcal O}^{\downarrow} S(q,D_o), ]

with (\mathcal O) defaulting to all 867 detailed SOC 2018 occupations unless the deployment population has an explicit, prospectively fixed exclusion. The SOC is hierarchical, but the final candidate is always a detailed occupation. 

The primary benchmark input should include the employer-written job title and overview text but should not append employer name, SOC/O*NET titles, explicit code strings, qualifications, compensation, benefits, geography, or a separately extracted duties list. This produces a realistic “what is this role?” query while preventing a qualifications classifier or employer memorizer from masquerading as occupation retrieval. SOC classification rules emphasize work performed and only secondarily skills, education, or training. 
 Qualifications may occur incidentally in an authentic overview, but a qualification section should not be concatenated into the primary input.

Employer industry should be a pre-specified secondary arm, not part of the headline input. Industry can genuinely disambiguate titles, and older occupational coders have used industry information, but including it changes the task from text-to-SOC retrieval to text-plus-structured-context classification. SOCcer’s original design, for example, combined title, tasks, and industry-derived signals, while later versions reduced reliance on industry. 
 Report 05A-text and 05A-text+industry separately.

Seniority, supervisory scope, and reporting relationships should be retained only when they are part of the role overview itself; they should not be independently appended in the primary benchmark. They are substantively relevant because SOC coding treats supervisors differently across occupational groups. 
 USAJOBS exposes supervisory status and grade, making it useful for studying this question, but those fields should be experimental context features rather than silent additions to the primary query. 

A duties list remains a separate 05B object. This distinction matters empirically as well as conceptually: ACS asks separately for the respondent’s main occupation and most important activities or duties, and the Census research using those responses finds substantially different within-occupation lexical behavior for job names versus duty descriptions. 
 DOL’s ETA-9141 process likewise explicitly requests detailed duties sufficient for SOC classification, making it a natural 05B source rather than an independently authored role-overview benchmark. 

For candidate documents (D_o), use versioned multi-view SOC evidence, not one concatenated blob. A defensible initial set is: BLS SOC title and definition; Direct Match Titles and illustrative examples; “includes,” “excludes,” and cross-references; parent hierarchy names; ONET alternate/reported titles; and, where available, ONET task statements mapped back from ONET-SOC to detailed SOC. BLS documents the definitional elements and exclusion/cross-reference structure, while the current ONET database exposes occupation descriptions, more than 50,000 job/alternate titles, task statements, and the 2019 ONET-SOC taxonomy under CC BY 4.0. 
 ONET-SOC is finer than detailed SOC, so its views must be aggregated with the documented O*NET-SOC-to-SOC crosswalk rather than treated as if the code systems were identical. 

Benchmark-source audit and ranked acquisition plan
The source-selection problem is more important here than another round of model architecture search. The following audit distinguishes who authored the query text from who assigned the label and whether the resulting detailed SOC label is native, expert/agency-assigned, automated, or crosswalk-derived.

Candidate	Text author / unit	Label process and native edition	Assignment date and fields actually available	Access / historical coverage / license	05A suitability and expected coverage
O*NET Occupational Code Assignment cases	Requester supplies occupational information; one occupation/request is the natural unit	Occupational analyst reviews Part A and returns Part B explaining the O*NET-SOC assignment; current system is based on SOC 2018. 
Part A explicitly contains an “overall purpose or summary of occupation,” plus richer occupational information; Part B contains the analyst’s assignment. 
 Exact historical assignment date should be preserved from the case record.	Process is active and OMB approval was extended in 2026, but no public bulk paired archive was located. 
 License/release conditions for historical cases remain unresolved.	Best acquisition target. Closest match to 05A and strongest label provenance. Coverage and volume unknown until agency inquiry.
USAJOBS current + Historic JOA / Announcement Text	Federal hiring agency/HR announcement; position/vacancy	Native label is OPM occupational series associated with the position description, not SOC. OPM maintains series-to-SOC crosswalks for statistical reporting. 
 Thus any SOC is crosswalk-derived.	API supplies position title, series, agency, grade, supervisory flag, dates; long-text endpoint supplies summary and announcement text. 
Historic and current endpoints are publicly consumable; USAJOBS calls these API data “Public Data” supplied under an open license. 
Best public 05A-like text corpus, but not a clean SOC benchmark. Federal-only and crosswalk ambiguity must be preserved. Good training/domain-adaptation source if permitted; weaker judge.
ACS public-use occupation write-ins	Worker or household proxy; person-job	Census autocoder plus clerical coders assign Census occupation codes; from 2018 the code list is based on SOC 2018, but it is a 569-category Census system rather than the 867 detailed SOC universe. 
Public 2019 sample contains occupation code, job-name write-in, and task-description write-in; real responses were disclosure-reviewed. 
Public-use sample is downloadable; full write-ins are confidential rather than ordinary PUMS fields. Historical internal write-ins used in Census research span multiple years, but those are not a public bulk corpus. 
Excellent natural-language evidence but wrong label resolution. Use for auxiliary adaptation, robustness analysis, or adjudication sampling—not exact detailed-SOC evaluation.
DOL SeasonalJobs H-2B	Employer supplies detailed duties for a job opportunity	NPWC reviews duties and issues SOC/O*NET classification; agency-assigned. 
 SOC 2018 applies to PWDs issued from July 1, 2022; older linked determinations can still carry SOC 2010. 
jobDuties, SOC, title, job title, case/PWD identifiers and employment dates are documented. 
Public daily feed, but only recent approximately 20-day windows are guaranteed in current feeds; OFLC disclosure extracts can omit large text fields. 
Strong 05B, weak 05A. Seasonal nonagricultural selection; not broad SOC coverage. Do not summarize into 05A and call it independent evidence.
DOL SeasonalJobs H-2A	Employer supplies agricultural job material; clearance-order/job record	State Workforce Agency enters the SOC best describing the agricultural work; agency-assigned. 
Feed includes duties, SOC, clearance order, issue date and employment dates. 
Same current-feed limitation as above. 
Useful 05B specialized corpus, highly selected toward agricultural work.
Full ETA-9141 Prevailing Wage cases	Employer supplies job title, duties and other job information	Employer may suggest SOC; OFLC/NPWC issues the classification, which can differ. 
Public PW layouts contain issued SOC and extensive structured context, but OFLC warns that very large text fields such as duties can be omitted from disclosure files. 
Final-determination public disclosure exists through FY2026; full underlying records are an acquisition/FOIA route rather than a verified bulk text archive. 
High-value acquisition for 05B and perhaps source material for human-created 05A, but native text is duties-oriented.
SOCcer/NCI research corpora	Study respondents/interviewers provide title/task descriptions	Expert coders supplied SOC 2010 labels in the published training/validation studies. 
SOCcer accepts job title and task text, and SOCcerNET invites owners of expert-coded datasets to contribute data. 
Published applications are available, but the underlying expert-coded research corpora are not presented as an unrestricted downloadable benchmark.	Methodologically valuable precedent, not a ready SOC-2018 05A benchmark.
NIOCCS / BRFSS-type records	Survey respondent supplies occupation/industry prose	NIOCCS uses automated coding; some public-health programs combine it with human coding. 
NIOCCS accepts narrative occupation text and can return SOC-family codes. 
NIOCCS does not retain API requests; BRFSS occupation/industry source data require restricted-access procedures rather than ordinary public download. 
Useful system comparator, not independent public labeled evidence.

Ranked acquisition plan
First priority: request O*NET OCA Part A/Part B case records. They have the cleanest match to the conceptual 05A input: the official OCA form asks for a summary of the occupation, and an occupational analyst reviews the submission and explains the assigned code. 
 The request should ask for the original Part A summary, other submitted fields separately, Part B code/explanation, submission and assignment dates, ONET-SOC release/version, case identifier, whether the case was revised, and any disclosure or reuse constraints. Do not collapse historical ONET-SOC labels directly to SOC 2018 without storing the native taxonomy and mapping version.

Second priority: build a USAJOBS 05A candidate corpus, but explicitly label its SOC as crosswalk-derived. The Historic JOA endpoint supports bulk current/past metadata and the Announcement Text endpoint supports the long prose fields, while USAJOBS data have explicit open-license terms. 
 This corpus is valuable immediately for text preprocessing, duplicate/template detection, pretrained-domain adaptation, and a pilot annotation exercise. It is not sufficient as the final judge because the OPM-series→SOC conversion is not an independent SOC assignment and OPM warns that some crosswalk entries apply only to non-supervisory positions. 

Third priority: request full ETA-9141/PWD records. This is the best way to broaden beyond seasonal occupations while retaining an OFLC-issued occupational label. The public FY2026 prevailing-wage disclosure already verifies issued SOC fields, supervisor information and other structured fields, but the public disclosure process can omit large narrative fields. 
 If full records are acquired, keep the employer-suggested code, agency-issued code, determination date, job title, duties, supervisory context and requirements as distinct fields.

Fourth priority: use ACS public write-ins as an auxiliary natural-language stress test, never as expanded detailed-SOC ground truth. The public sample has exactly the useful distinction between a job-name response and duties response, but its Census labels are coarser. 
 It can answer whether a model trained on employer prose transfers to worker/proxy wording without manufacturing detailed-SOC labels.

Fifth priority: maintain SeasonalJobs as a 05B transfer source only. Its value is high because the code is agency-assigned from real employer duties, but the population and text genre are wrong for the headline 05A question. 
 Transfer experiments from 05B→05A are useful precisely because they may fail.

If OCA acquisition fails, the smallest credible real-data collection is a prospectively adjudicated sample of real job announcements, initially harvested from openly licensed USAJOBS and, if licensing permits, other employer postings. I would target enough examples to put multiple independent descriptions behind every occupation represented in the benchmark and explicitly designate uncovered detailed occupations rather than pretending synthetic examples fill them. For a final benchmark intended to support macro-by-code claims over all 867 SOCs, a practical design target is roughly five independently sourced, adjudicated examples per code as a minimum floor, with additional sampling for ambiguous and “all other” occupations; that implies a lower bound on the order of 4,000–5,000 examples. This is a proposed research-design threshold, not an empirically established sample-size rule. If real postings cannot be obtained for some rare codes, the benchmark should report incomplete coverage rather than generate substitutes.

Retrieval methods and what the evidence actually supports
The closest direct occupational-coding evidence predates current dense retrieval. SOCcer v1 compared each job against all 840 SOC 2010 detailed codes using title, task and industry-derived classifiers, then combined them in a fitted scoring model; on one expert-coded case-control dataset it achieved 44.5% exact six-digit agreement and 76.3% two-digit agreement, with agreement increasing with model confidence. 
 SOCcer v2 and SOCcerNET continue to frame automated coding as assistance rather than a replacement for expert review. 
 These results are useful precedent for exhaustive full-code scoring, confidence-based review and the value of task text, but they concern SOC 2010 and epidemiologic job descriptions, not employer 05A prose.

The 2021 immigration-petition work is closer in genre: it directly studies prediction of SOC codes from job descriptions in immigration petitions. 
 It supports treating immigration administrative records as a relevant adjacent task, but it is not evidence that any one modern encoder is best under this project’s full-universe, grouped, SOC-2018 evaluation.

For 05A, the appropriate model ladder is:

Lexical and character references first. Fit word TF-IDF/BM25 against each code view and a character 3–5-gram cosine/logistic retrieval baseline. Character models deserve an explicit place because occupation prose contains spelling variation, abbreviations, compounds and near-title matches. These systems should score all 867 candidates exhaustively; approximate nearest-neighbor search has no meaningful necessity at this codebook size.

Pretrained single-vector retrieval next. E5 is a strong general-purpose contrastively trained text-embedding family with documented zero-shot and fine-tuned retrieval performance across broad benchmarks. 
 BGE-M3 is especially interesting for this project because a single model exposes dense, learned-sparse and multi-vector retrieval modes and supports long inputs; its paper reports these as separate retrieval functionalities rather than one opaque score. 
 Neither paper is occupational evidence, so these are adjacent-task candidates, not claimed 05A winners.

A useful initial dense score is

[ s_d(q,o)=\max_{v\in V_o}\cos(f_q(q),f_d(v)), ]

where (V_o) contains separate title, definition, task, and exclusion-aware views. Max or learned aggregation preserves diagnostic views better than concatenating an occupation’s entire taxonomy record into one document.

Hybrid sparse+dense retrieval should precede task-specific fine-tuning. Occupational language contains both exact high-information strings—“phlebotomy,” “actuarial,” “CNC,” “radiologic”—and paraphrastic role descriptions. A rank fusion or normalized-score blend gives a clean test of whether dense semantics add information beyond the lexical baseline. BGE-M3 is one implementation route; a BM25+E5 combination is another. 

Task-specific contrastive adaptation comes only after a clean training partition exists. Positive pairs are real 05A descriptions with adjudicated detailed SOC labels. A supervised contrastive objective can use in-batch negatives, but “nearby code” does not automatically mean “negative.” A sibling SOC can be a plausible alternative label when the overview lacks discriminating duties. Hard-negative mining should therefore draw only from cases adjudicators have declared nonacceptable, or from code pairs separated by a known exclusion rule.

Hierarchy-aware negatives are best treated as a curriculum or weight, not a blanket assumption. One option is:

[ L_i=-\log \frac{e^{s(q_i,o_i)/\tau}} {e^{s(q_i,o_i)/\tau}+\sum_{j\ne i}w_{ij}e^{s(q_i,o_j)/\tau}}, ]

where (w_{ij}) is increased for adjudicated confusing siblings and decreased or set to zero for explicitly acceptable alternatives. This avoids training the model to repel legitimate co-gold occupations.

Late interaction is the next escalation. ColBERTv2 represents documents at token granularity and uses late query-document interaction, giving richer matching than a single dot product while retaining retrieval-style indexing; the published work reports strong out-of-domain retrieval and substantial compression relative to earlier late-interaction systems. 
 With only 867 candidates, storage and index complexity are immaterial; the real question is whether token-level matching improves difficult sibling distinctions. Therefore test it only after a dense/hybrid baseline establishes an error pattern that plausibly benefits from localized matching.

Cross-encoder reranking is the preferred precision layer. Retrieve the top 20–50 candidates with the cheap retriever, then jointly encode the role and each SOC candidate document. At only 867 codes, a full cross-encoder is also computationally conceivable for benchmarking, but a two-stage design better matches deployment and exposes whether gains come from retrieval or reranking. The reranker should have access to definition, inclusion/exclusion text and competing sibling definitions, because SOC coding itself requires comparative interpretation of duties and residual categories. 

Official SOC and ONET material may train or define code-side representations, but it is not independent evidence of success on employer prose. ONET currently supplies definitions, alternate titles and task statements under CC BY 4.0, making it excellent code-side material. 
 A test made by converting those same materials into synthetic “job descriptions” would primarily measure reconstruction of the source taxonomy.

Executable benchmark and adjudication specification
The benchmark should be frozen as a versioned bundle with one row per real role description and separate one-to-many gold-label rows. R6’s design pattern should be carried forward: a named run and pin, explicit source roles, a selecting partition, and a sealed judging partition opened only after modeling choices are fixed. 
 Because R6 currently governs named existing families rather than this new 05A family, 05A needs its own protocol section and explicit source-role amendment before scoring; permissions from the NAICS ITA panel do not transfer automatically. 

A minimal row schema is:

text
Copy
example_id
source
source_record_id
text_author_type
employer_group_id
template_cluster_id
near_duplicate_cluster_id
posting_or_assignment_date
native_classification
native_code
native_label_provenance
soc2018_primary
soc2018_acceptable_alternatives[]
adjudication_status
role_title_raw
role_overview_raw
industry_context
seniority_context
supervisory_context
qualifications_raw
duties_raw
query_05a
target_leakage_flags[]
taxonomy_copy_flags[]
split
query_05a should be produced by a deterministic, versioned extraction rule, not by an LLM in the evaluation path. LLMs may assist annotation or generate development hypotheses, but an LLM summary of duties must remain marked as derived text rather than a new independent observation.

Annotation and adjudication
Each example should first be independently coded by two occupational coders who see the same inference fields the model sees. They should return: primary detailed SOC; zero or more acceptable alternatives; whether the text is insufficient to resolve a detailed code; whether an “all other” category is substantively warranted; and a short evidence note identifying the differentiating part of the description. Disagreements, multiple-plausible cases, “all other” labels, and a random quality-control sample should go to a senior adjudicator.

The adjudicator should use the SOC classification principles rather than ordinary semantic similarity. BLS states that workers are classified on work performed rather than title, and when a job could fall in multiple occupations the coding guidelines use skill and then time spent as tie-breaking principles. 
 “All other” is appropriate when a worker does not fit a distinct detailed occupation inside the relevant group, so it should not be treated as simply the least-similar sibling. 

For genuinely broad descriptions, label the case insufficient_detail=true and preserve the set of detailed occupations that remain defensible. Do not force a pseudo-precise gold label merely because the administrative source recorded one. This permits two parallel measurements: agreement with the recorded administrative code and agreement with independently adjudicated occupational plausibility.

Splits and leakage control
Use several evaluations rather than one random split:

Wording generalization: group exact and near-duplicate text/templates but allow employers to overlap.
Employer generalization: hold out employer or agency groups entirely.
Source transfer: train/select on one source family and test on another independently labeled source.
Temporal generalization: train on earlier assignment/posting dates and test forward.
Occupation cold start: only as a separate experiment, because a retriever built from SOC code documents can represent an unseen code, whereas a conventional closed-set classifier cannot.
Employer, template, source and near-duplicate grouping should be nested conservatively. USAJOBS is particularly likely to contain repeated announcement language across agencies and years, and SeasonalJobs contains recurring employers and applications; therefore row-random splitting would overstate generalization. The Historic JOA APIs provide identifiers, agencies, dates and series that make these grouping checks feasible. 

Target-code leakage audits should remove explicit SOC codes, ONET codes, and mechanically appended official occupation names. Separately flag title/overview strings that exactly or nearly reproduce BLS Direct Match Titles, SOC definitions, ONET alternate titles or task text. BLS publishes a Direct Match Title File precisely because some titles map uniquely to detailed SOC occupations. 
 These cases are real and should not necessarily be discarded, but copied/taxonomic wording must be reported separately so the headline result cannot be driven by lookup behavior.

Metrics
Report, over the complete eligible candidate universe, at minimum:

[ \mathrm{Recall@k} =\frac1N\sum_i \mathbf 1[\min_{g\in G_i}r_i(g)\le k], ]

[ \mathrm{MRR} =\frac1N\sum_i \frac{1}{\min_{g\in G_i}r_i(g)}, ]

where (G_i) is the adjudicated acceptable-label set. Top-1 is the fraction whose first-ranked code is in (G_i). This makes multiple defensible occupations scoreable without inventing fractional labels.

Also report macro-by-primary-code Recall@k/Top-1, frequency-weighted results, and a pre-specified rare-code stratum. Macro metrics should use the adjudicated primary code for grouping to avoid counting one ambiguous example in several code denominators.

Error severity needs two dimensions. First, report structural distance—same broad occupation, same minor group, same major group, or cross-major-group—because SOC is hierarchical. Second, report an adjudicated severity class distinguishing “plausible sibling,” “wrong specialized occupation,” “incorrect all-other assignment,” and “fundamentally wrong family.” A one-step hierarchy error can be more consequential than a longer tree error when exclusions are explicit, so tree distance alone is inadequate.

For calibration, calibrate the final top-1 confidence on development data only, then report Brier/log loss where a probabilistic head exists, expected calibration error, and most importantly selective risk versus coverage: accuracy among cases accepted above confidence threshold (c), with the remainder referred to a human coder. SOCcer’s published work provides direct precedent for confidence-based triage: lower-scoring assignments were less reliable and were proposed for expert review. 
 The abstention rule should be frozen before the sealed set is opened.

Baseline-first experiment sequence and implementation
The recommended sequence deliberately separates benchmark uncertainty from modeling uncertainty.

Experiment A — benchmark pilot and annotation reliability. Draw a source-diverse pilot dominated by OCA cases if obtainable and otherwise by USAJOBS announcements with independent SOC adjudication. Measure coder agreement, fraction adjudicated as insufficient, frequency of multiple acceptable codes, taxonomy-copy rate, code coverage, and duplicate/template structure. The next experiment should not proceed if the pilot shows that the “role overview” field routinely lacks enough information for detailed SOC coding; in that event the project needs either richer inference fields or an abstaining system.

Experiment B — lexical/code-document factorial. Compare title-only, definition-only, definition+titles, and full multi-view code documents under BM25, word TF-IDF and character n-grams. This resolves whether the dominant problem is candidate-document construction rather than encoder choice. SOC documents have explicit definitions, examples, inclusions and exclusions, so these ablations are interpretable. 

Experiment C — pretrained dense and hybrid retrieval. Run at least one strong E5-family bi-encoder and BGE-M3 dense mode with no 05A fine-tuning, then fuse each with the best lexical reference. 
 Fix the code-document representation from Experiment B before comparing encoders. If the hybrid does not improve meaningful hard cases, do not add task-specific neural complexity merely to raise a generic benchmark score.

Experiment D — supervised contrastive adaptation. Only after sufficient training examples exist, fine-tune the best bi-encoder using adjudicated positives and protected alternatives. Compare random/in-batch negatives, hierarchy-neighbor negatives, and adjudicated hard negatives. The key result is not merely average MRR; it is whether adaptation improves new-employer and future-period performance without degrading rare codes or ambiguity calibration.

Experiment E — late interaction and reranking. Compare ColBERT-style late interaction with a cross-encoder reranker over an identical retriever shortlist. ColBERTv2 supplies the main adjacent-task rationale for token-level late interaction. 
 Retain either only if it yields a pre-specified, practically meaningful improvement on the sealed benchmark or materially improves selective risk at a fixed human-review rate.

A practical implementation can remain simple. Use Polars for ingestion, normalization, grouping, and split construction; immutable Parquet tables for examples and gold labels; scikit-learn or a Lucene-style implementation for TF-IDF/BM25; Hugging Face/PyTorch for bi-encoders and cross-encoders; and a ColBERT implementation only at the final stage. Because the candidate universe is only 867 codes, all baseline and dense experiments should use exhaustive scoring rather than approximate nearest-neighbor indexing. The 867-code universe is fixed by the SOC 2018 manual. 

The source-role ledger should begin as follows:

Source	Training	Development selection	Final judging
SOC/BLS definitions, DMTF, O*NET code-side material	Yes, code side	Yes	Not independent evidence
OCA cases, if acquired	Only a prospectively separated training partition	Separate dev partition	Preferred sealed judge
USAJOBS raw text + OPM series	Domain adaptation / auxiliary only unless independently adjudicated	Yes after adjudication	Only independently adjudicated cases; never raw crosswalk label alone
ACS write-ins	Auxiliary/domain robustness	Optional	Coarse-transfer analysis only
SeasonalJobs / ETA-9141 duties	05B transfer experiments if protocol permits	05B dev	Not headline 05A judge
Synthetic or LLM-derived role overviews	Development engineering only	Optional	Never real-world validation

Before any 05A score is called an evaluation result, R6 should be amended with a 05A section that names the exact artifact pin, source partitions, count/coverage rules, permitted training roles, adjudication version and one-time sealed-opening rule. That follows R6’s existing evidence-governance architecture rather than borrowing the NAICS rules wholesale. 

Evidence limits and prioritized reading
The strongest same-task evidence remains older occupational autocoding work rather than current neural retrieval: SOCcer demonstrates full-code scoring, expert-coded validation and confidence-based expert triage; its 2023 update confirms that the problem remains one of assisted coding rather than reliable unattended substitution. 
 The immigration-petition SOC paper is the closest employer/administrative prose analogue I found, but it predates the strongest current retrieval families. 

The strongest adjacent-task methods to investigate are E5-style contrastive bi-encoders, BGE-M3’s dense/sparse/multi-vector variants, and ColBERTv2 late interaction. 
 None should be described as state of the art for 05A until tested under the proposed benchmark. The source audit is therefore not a prelude to the “real” modeling work; it is the critical unresolved research result.

Priority reading, in order, is: the pinned shared brief/R6/R8; BLS 2018 SOC classification principles and detailed definitions; the O*NET OCA process and Part A form; SOCcer v1/v2; the Census occupation-write-in/coding documentation; DOL’s prevailing-wage/SeasonalJobs documentation; E5; BGE-M3; and ColBERTv2. 
 

Selected BibTeX:

bibtex
Copy
@article{russ2016soccer,
  title   = {Computer-based coding of free-text job descriptions to efficiently identify occupations in epidemiological studies},
  author  = {Russ, Daniel E. and others},
  journal = {Occupational and Environmental Medicine},
  year    = {2016}
}

@article{friesen2023soccerv2,
  title   = {Evaluation of the updated SOCcer v2 algorithm for coding free-text job descriptions in three epidemiologic studies},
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
  title   = {BGE M3-Embedding: Multi-Lingual, Multi-Functionality,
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
As of November 30, 2026, the project should therefore treat 05A benchmark acquisition as a gating dependency. A good public corpus of independently authored role overviews paired natively with defensible detailed SOC 2018 judgments has not been established. The most promising path is to acquire O*NET OCA case records; the most useful immediately obtainable corpus is USAJOBS, but its SOC labels require crosswalking and therefore independent adjudication before it can judge 05A. SeasonalJobs, ETA-9141 duties, official taxonomy text, ACS coarse labels, and synthetic/LLM-derived prose all have legitimate supporting roles, but none closes that benchmark gap by itself. 