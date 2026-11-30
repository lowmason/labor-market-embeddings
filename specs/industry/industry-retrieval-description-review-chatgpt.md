NAICS 2022 Retrieval from Establishment-Owner Descriptions
Decision brief and source status
Research cutoff: November 30, 2026. I located the shared research brief in the File Library and verified its instructions: preserve source roles, distinguish development from evaluation, prefer primary literature and official statistical documentation, identify inaccessible evidence explicitly, and treat retaining a simple reference or deferring training as valid outcomes. The same file contains the source manifest naming R1, R2, R6, R7, and R8. 
 All five requested pinned sources were accessible at their specified commits; I did not substitute current repository branches for the pins. 

The task is specifically establishment-level classification: an owner describes one establishment and the system returns a ranked shortlist of six-digit NAICS 2022 codes. R1 explicitly postpones subsidiaries and firms to a separate specification because a firm can span industries; it also notes that owner descriptions can be coarser than six-digit categories, making a forced single answer unreliable. 
 Census likewise defines NAICS as a system for classifying business establishments, with six digits representing the U.S. national-industry level. 

My recommended ladder is:

Decision	Recommended method	Evidence status	Why
Strong baseline	Exact BM25/word lexical retrieval + character n-gram TF–IDF, using carefully constructed multi-view NAICS documents; fuse ranks rather than tuning a large model initially	Directly appropriate baseline; project-specific performance still to be measured	It tests how much of the problem is literal activity vocabulary, spelling/morphology, and taxonomy copying without any task-specific training. It is especially important because R7 shows copied taxonomy wording is dramatically easier than genuinely owner-written wording. 
Most defensible practical candidate	Exact hybrid retrieval over all 1,012 codes: strong lexical/character scores plus a current frozen dense encoder such as Qwen3-Embedding-0.6B, with BGE-M3 as a useful unified dense/sparse/multi-vector comparator; cross-encoder/Qwen3 reranking of a fixed top-k	Adjacent IR evidence; hypothesis for NAICS	Qwen3 provides current open embedding and reranking checkpoints from 0.6B upward under Apache 2.0; BGE-M3 exposes dense, learned-sparse, and token-level multi-vector scores in one implementation. Neither has direct evidence on owner-to-NAICS retrieval, so R7 validation—not generic MTEB rank—must decide. 
Higher-risk candidate	Asymmetric, task-trained bi-encoder or late-interaction model, optionally distilled from a stronger reranker, trained first on codebook-derived synthetic owner prose only and later, only after an explicit protocol amendment, on a new prospective real-establishment training partition	Project hypothesis	R7 gives direct evidence of a query-language gap, making task adaptation plausible, but existing ITA descriptions are forbidden for training, curriculum construction, and hard-negative mining. 

The immediate modeling bottleneck is more likely training/query language than vector dimensionality or ANN engineering. R7 directly shows that both tested reference arms were substantially worse on non-copied owners' wording than on held-out Census phrases, including within the same code mix. But the bottleneck for a defensible adoption decision is arguably the benchmark itself: self-reported unvalidated codes, OSHA program selection, heavy repeated/copy-derived wording, incomplete code coverage, and descriptions that can be too coarse to identify one six-digit code. Architecture improvements should therefore proceed in parallel with benchmark-quality work, not substitute for it. 

Accessible versus inaccessible evidence. R1, R2, R6, R7, and R8 were accessible. The sealed ITA partition was not accessed and should remain unopened until the protocol permits its one evaluation opening; that is intentional inaccessibility, not a research gap. I also did not have the immutable local Parquet payloads, checkpoints, or establishment-level raw records referenced by the findings, so I rely on their pinned aggregate findings rather than pretending to have inspected those artifacts. R7 itself records that its sealed part had not been opened. 

Task, project evidence, and benchmark risks
Formally, let (q) be free text written by the owner about one establishment and (C={c_1,\ldots,c_{1012}}) the six-digit NAICS 2022 candidate set used by the existing project. A retriever computes (s(q,c)) or (s(q,v_{c,j})) over one or more textual views (v_{c,j}) of each code, then returns an ordered shortlist. R7's existing reference outcome explicitly used 1,012 candidates, and Census documentation confirms six digits are the national-industry level. 
 The primary generalization question is new owner wording for establishments, not firm-wide classification and not retrieval of merely similar taxonomy prose.

What R7 establishes—and what it does not
R7 is unusually useful because it directly tests the query-to-taxonomy language mismatch. Its two reference arms both found owners' non-copied wording harder than held-out Census phrases: the Census-minus-headline MRR gap was 0.1843 for the lexical arm and 0.1427 for the five-seed euclidean-d16 mean. Restricting both panels to the 689 codes they shared still left gaps of 0.1511 and 0.1631, respectively, so simple differences in code mix do not explain the result. 

The most defensible interpretation is linguistic and representational rather than architectural: official taxonomy text describes classification boundaries in Census language, while owners describe what their establishments do in operational, product, customer, facility, or colloquial language. A retriever that sees only taxonomy-style wording can understand the codebook reasonably well yet still fail to map owner prose into that language. This interpretation is strengthened by R7's within-ITA contrast: exact copies were much easier than non-copied wording. Lexical MRR was 0.7448 on copied pairs versus 0.4322 on headline non-copied pairs and 0.4041 after weighting distinct headline phrasings; euclidean-d16 showed the same broad pattern. 

That evidence must not be promoted into a sealed test or an adoption result. R7 states explicitly that all of its scores are validation-part development measurements, the sealed partition remained unopened, no arm was chosen, and no acceptance margin was fixed. The finding recommended that a later ITA training part be considered, but explicitly says that recommendation starts nothing and requires a later specification and evidence-role amendment. 

The R7 headline validation population also exposes why naive accuracy can mislead. There were 125,616 validation pairs but only 9,657 normalized-description groups; 117,108 pairs were flagged as exact copies, leaving 8,508 headline non-copied pairs and only 3,768 distinct headline phrasing groups. There were also 227 code-conflict pairs. 
 Thus pair-level counts substantially overstate independent linguistic diversity, and pair-frequency-weighted scores can be dominated by repeated descriptions.

Label and coverage limitations
The existing ITA label is a recorded code, not independently verified ground truth. R6 requires published results to state that ITA is a program-selected filing population representing no wider establishment population, that codes are self-reported and unvalidated, and that the headline labels are native NAICS 2022 codes from filing years 2023–2025. It also says a pair's chosen text can be the most frequent string over records extending back to filing years 2016–2022. 
 R8 adds that OSHA describes the code as establishment-reported and generally leaves submitted values—including inaccurate NAICS codes—as submitted. 

R2's mapping build is appropriately conservative about historical edition uncertainty: it preserves native codes and vintages, avoids silently collapsing ambiguous legacy possibilities, and retains original duplicate multiplicity. 
 This reduces one type of label fabrication, but it cannot turn a self-reported classification into adjudicated correctness.

Copy detection is another material limitation. R6 and R7 say the current flags detect exact normalized identity with Census titles or index entries only; a near-copy is counted as owners' own wording. 
 Consequently the historical “non-copied” headline should be preserved for comparability, while future diagnostics should add a pre-specified near-copy sensitivity stratum rather than retroactively redefining the headline after seeing results.

A reasonable near-copy audit would compare each query to every official title/index phrase using normalized token containment, character 3–5-gram cosine or Jaccard similarity, edit distance, and perhaps a semantic-similarity flag as a secondary diagnostic. The threshold must be fixed using codebook text plus validation/prospective development evidence—never the sealed outcome. Semantic similarity alone should not define copying, because legitimate independently written descriptions can naturally resemble short taxonomy phrases.

Coverage is incomplete as evidence even though retrieval is over the full codebook. R7's Census phrase panel contained 939 codes and its code-matched comparison only 689 codes; the project therefore has no basis for treating aggregate ITA validation performance as demonstrated behavior on every six-digit industry. 
 Every report should include the number of represented codes, performance for common versus rare represented codes, and an explicit “no benchmark evidence” category for codes absent from a stratum.

Source-role ledger
Source	Unit / vintage	Existing permissible role for this task	Important qualification
NAICS 2022 official codebook	Six-digit industries plus hierarchy and textual classification material	Training/candidate construction permitted now. R1 names titles, descriptions, examples, exclusions, index entries and cross-reference phrases. 
Taxonomy language is not independent evidence of owner-language performance.
Existing ITA validation descriptions	Establishment descriptions; headline labels native NAICS 2022, filings 2023–2025	Development selection/measurement only. No training, curriculum, hard-negative mining. 
Program-selected, self-reported labels, repeated descriptions, exact-copy and near-copy issues.
Existing ITA sealed descriptions	Same evidence family	Judging only, one opening. No training or selection. 
Remains intentionally inaccessible here.
Generic pretrained retrieval checkpoints	External pretraining corpora, model-dependent	Frozen initialization/comparator is compatible with the project restriction because the forbidden material is ITA; task-specific fine-tuning still needs an authorized source	Generic benchmark strength is adjacent evidence, not NAICS validation.
Codebook-derived synthetic owner descriptions	Synthetic query generated only from permitted NAICS fields	Proposed permissible training source under the existing codebook-only rule, provided generation consumes no ITA text or style examples	Not independent evaluation; risks reproducing taxonomy language and generator inventions.
New prospective real-establishment training partition	Establishment-level, collected after protocol amendment	Proposed only; requires explicit upstream role amendment before collection/use	Must preserve all historical validation/sealed roles and prevent employer/template/time leakage.
EPA TRI facility narratives	Facility-level specialized industrial/environmental reporting	No current training authorization; candidate future source only after explicit role approval	R8 finds reported six-digit codes and facility narratives, but narratives can emphasize chemical/process reporting rather than primary establishment activity. 
Washington OMWBE / similar business directories	Business-level, potentially multi-activity	Not suitable as-is for the strict establishment task	R8 describes human analyst coding but warns the unit is generally a business and can cover multiple establishments/activities. 

Retrieval model landscape
The literature gives strong reasons to test multiple retrieval geometries, but essentially all modern-method evidence is adjacent-task evidence rather than direct evidence on establishment-owner NAICS coding. That distinction matters more here than leaderboard position.

Family	Representation / score	Produces embeddings?	NAICS role and assessment
BM25 / word lexical	Weighted exact-term overlap	No learned embedding; document/query term statistics only	Mandatory baseline. Particularly diagnostic for activity nouns and exact/near taxonomy language. R7's simple lexical reference remains competitive enough that a neural model should have to beat a substantially strengthened lexical system, not a token-overlap straw man. 
Character n-gram TF–IDF/BM25-like	Sparse character-substring vectors and cosine/dot product	Produces a sparse feature vector, but not a learned semantic embedding	Very useful baseline for spelling, inflection, compounding, abbreviations, and lightly modified taxonomy copies; also a copy-detection instrument.
Learned sparse retrieval, e.g. SPLADE	Transformer produces weighted vocabulary expansion; sparse dot product	Yes: learned sparse representations	Strong bridge between lexical interpretability and semantic expansion. SPLADE v2 gains came from improved pooling, distillation and hard-negative training on general IR tasks; its official implementation explicitly learns query/document sparse expansion. Any NAICS fine-tuning must use permitted data, not ITA negatives. 
Current pretrained single-vector dense encoders	One dense vector per query/document; cosine or dot product	Yes	Test several frozen models rather than assuming a generic leaderboard winner. E5 established weakly supervised contrastive pretraining as a strong general-purpose single-vector approach. Qwen3-Embedding provides current open 0.6B/4B/8B text embedding models; 2026 jina-embeddings-v5-text combines distillation and task-targeted contrastive training, but the retrieval checkpoint's model card carries a noncommercial license, which can matter operationally. 
Supervised contrastive bi-encoder	Separate or shared query/code towers; contrastive ranking loss	Yes	Best task-specific scaling candidate once lawful owner-language training exists. It can encode queries once and codes offline. Main risk is false negatives from ambiguous neighboring industries.
Hybrid lexical+dense	Score or rank fusion between independent retrievers	Embeddings only from neural components	My preferred practical architecture. Lexical evidence preserves exact activity terminology; dense scores address paraphrase. BGE-M3 is especially useful experimentally because the same checkpoint exposes dense, lexical-sparse and multi-vector representations and supports weighted hybrid scoring. 
Multi-vector / late interaction	A set of token vectors per query/code; MaxSim-like interaction	Yes, multiple token-level embeddings	Attractive when code documents contain many distinct activity examples that a single pooled vector may blur. ColBERTv2 independently encodes token vectors and late-interacts them; its benefits are established on passage retrieval, not NAICS. 
Cross-encoder reranker	Concatenate/query-pair jointly encoded; emit relevance score	No reusable query/code embedding is required	Strong second-stage comparator because it can reason over exclusions and fine distinctions. Cross-encoder evidence remains competitive with much larger LLM listwise reranking, especially when first-stage retrieval is strong, but out-of-domain behavior and rerank depth matter. 
Retrieval-assisted / constrained generative classifier	Retrieve candidate code text, then generatively choose/rank constrained valid codes	The retriever may produce embeddings; the generator need not	Useful comparator for boundary reasoning, explanations and clarification-question generation, but not automatically an “embedding model.” Classical RAG combines a dense-vector retriever with a sequence generator; the embeddings belong to the retrieval component. 

A current 2026 dense candidate worth adding to the frozen comparison is jina-embeddings-v5-text-small-retrieval, because the underlying work specifically combines task-targeted contrastive learning with distillation and is recent SIGIR-2026 work. It should not displace Qwen3 automatically: licensing, compute, and—above all—NAICS validation results should decide. 

Recent work also makes multi-vector scoring worth testing without immediately committing to a bespoke late-interaction training run. SMART (2026) reports that hidden token states from ordinary pooled embedding models can sometimes be reused for late-interaction retrieval, offering a low-cost experimental bridge between single- and multi-vector scoring. Its published evidence is mostly on multimodal/fine-grained retrieval, so this is higher-risk adjacent evidence, not a NAICS recommendation by itself. 

Exact scoring before approximate search
Approximate nearest-neighbor infrastructure should not be the first experiment. The existing candidate universe is only 1,012 six-digit codes. R7 already scores all 1,012 candidates for its reference panel. 
 For single-vector encoders, exact scoring is a single matrix product against a tiny precomputed code matrix. BM25, character retrieval, learned sparse retrieval, and multi-view aggregation can likewise be evaluated exhaustively.

This matters scientifically as well as operationally: with exact retrieval, a miss is attributable to the representation/scoring system rather than to ANN recall. Only introduce HNSW/FAISS-style approximate retrieval if deployment measurements show that query volume, many-view expansion, or a future candidate universe creates an actual latency or memory need. At that point, report ANN candidate recall relative to exact search separately from model quality.

Cross-encoder scoring is the exception: jointly encoding 1,012 query–code pairs per user query may be unnecessary for online service. Still, an offline exhaustive cross-encoder arm can reveal the ceiling of pairwise semantic/boundary reasoning, while the operational architecture reranks, for example, a fixed first-stage depth selected on validation. The rerank depth itself must be fixed before sealed evaluation; literature shows that larger rerank sets do not monotonically improve every reranker or every out-of-domain task. 

Candidate documents, asymmetry, and permissible training
The code document is at least as important as the choice of encoder. Census code pages and the 2022 manual provide definitions, illustrative examples, cross-references, and hierarchy context; R1 additionally authorizes titles, descriptions, examples, exclusions, index entries, and cross-reference phrases for the project artifact. 

A single concatenated document per code is the simplest starting point, but careless concatenation creates a semantic bug: an exclusion or cross-reference often contains highly diagnostic terms for a different industry. If those terms are embedded as ordinary positive text for the source code, a retriever can learn precisely the wrong association. Census cross-reference sections explicitly say that establishments performing certain activities are classified in another code. 

I would therefore test two candidate representations under identical query models:

Single structured view: title + short definition + illustrative examples + index entries + parent breadcrumbs, with explicit field markers. Exclusions and outward cross-references are either omitted from the positive embedding or represented with marked “NOT / SEE CODE X” semantics for models capable of jointly interpreting the distinction.

Multi-view code representation: retain separate vectors/sparse documents for title, definition, examples, index phrases, hierarchy context, and boundary evidence. Score a code with a pre-specified aggregator such as max-over-positive-views, top-two mean, log-sum-exp, or a validation-fitted linear combination. This preserves rare activity vocabulary that pooled single-vector representations can wash out and makes field ablations straightforward. It also lets an index phrase act like a concise retrieval target without forcing a long definition into the same vector.

Boundary evidence deserves its own treatment. Suppose code A says that establishments doing activity (x) are classified in B. The phrase describing (x) is positive evidence for B, not generic positive evidence for A. The safest construction is to create a “redirect/boundary view” attached to B, retaining provenance that the phrase came from A's exclusion/cross-reference. A should become a training negative only when the query contains a discriminating fact that the official boundary makes incompatible with A. Merely being a sibling or nearby code is insufficient.

That caution is crucial for hard negatives. Neighboring six-digit codes are often exactly the cases where an owner's short description lacks the fact needed to distinguish them. Calling every sibling a negative would teach the model to be overconfident on genuinely underspecified prose. “All Other” categories pose the same problem: absence of a more specific activity in a short description is not evidence that the residual category is correct. A good contrastive loss should permit multiple positives or downweight uncertain negatives when the permitted source does not establish exclusivity.

Query/code asymmetry
Query and code towers should be allowed to be asymmetric because the two sides have different linguistic functions. The query is short, noisy, owner-oriented prose; the code side is formal classification material with definitions and boundaries. Asymmetry can be introduced lightly through task prefixes or adapters while sharing most parameters, or strongly through separate query and code encoders. BGE-M3 and modern instruction-sensitive embedding models already demonstrate that retrieval representations can be conditioned differently by role; SPLADE implementations also support disjoint query/document encoders. 

The key experiment is not “symmetric versus asymmetric because asymmetry is newer”; it is whether asymmetric treatment closes R7's owner-language gap without losing codebook discrimination. A useful three-arm comparison is frozen symmetric pretrained encoder; same backbone with role-specific prompts/adapters trained only on permitted codebook-derived examples; and fully separate query/code heads trained under the same permitted data budget.

Training proposals and their permissible source
Under the pinned protocol, no existing ITA/OSHA description—validation or otherwise—may train the encoder, supply a curriculum, select hard negatives, or be fed to a teacher to manufacture pseudo-labels for training. R6 states that prohibition without ambiguity. 
 R7's recommendation for a later training part does not change it. 

The permissible progression is therefore:

Frozen generic models, no project fine-tuning. Precompute code vectors from authorized codebook material and evaluate on the existing validation split. The model's generic pretraining is external; no OSHA text is introduced into task-specific training.

Codebook-only task-specific adaptation. Generate contrastive examples from official NAICS 2022 titles, definitions, examples, index entries, hierarchy and properly interpreted cross-reference/exclusion material. This remains within R1's current codebook-only training rule. 

Realistic synthetic owner prose from permitted inputs only. A generator can paraphrase official codebook facts into establishment-owner style, but it may not receive OSHA descriptions as examples, prompts, demonstrations, vocabulary mining material, or style references. Every generated activity/product/process should be traceable to the source codebook; samples introducing unsupported facts should be rejected. These examples can train an asymmetric bi-encoder, SPLADE adaptation, late-interaction head, or teacher/reranker. They are training data, never independent evaluation.

Distillation from a permitted teacher. A cross-encoder or stronger generative/reranking teacher can score only codebook-derived synthetic examples or a future authorized real training corpus, and its soft scores can be distilled into a smaller retriever. The appeal of distillation is well supported in SPLADE, BGE-M3, and 2026 Jina work, but the project-specific source restriction applies to teacher inputs just as it does to student inputs. 

Prospective real-establishment training, conditional on protocol amendment. Create a new partition prospectively; do not retroactively relabel today's ITA validation descriptions as training after their development history is known. The new data should have explicit collection dates and provenance, with employer/establishment, template/near-duplicate and temporal grouping fixed in advance. Historical ITA validation remains development evidence and the historical sealed partition remains its judge.

R8 offers future acquisition leads but not automatic training permission. EPA TRI has facility narratives plus reported primary six-digit NAICS information and is closer to the establishment unit, but R8 notes that suitability depends on whether the narrative truly describes the facility's primary activity. 
 OMWBE has unusually strong human coding provenance but is generally business-level and can mix establishments or activities, so it should not be silently imported into this establishment task. 

Evaluation, adjudication, and a stronger future benchmark
The existing measurement must retain its established split. R6 says validation selects, sealed judges once, and description_key is the split unit so the same normalized description cannot cross parts. Only sealed performance can be called evaluation; validation results are development measurements. 
 Nothing in this report changes those rules.

For every model, score all 1,012 six-digit candidates and report at minimum Top-1, Hit/Recall@3, @5 and @10, plus MRR. R7 already uses MRR, Top-1, Hit@5, Hit@10, mean lowest-common-ancestor level, and hierarchical MRR at levels 2–5, providing a useful compatibility baseline. 

For a reference-label set (R_q), use [ \operatorname{rank}(q)=\min_{r\in R_q}\operatorname{rank}_q(r), \quad RR(q)=1/\operatorname{rank}(q), ] and count Hit@(k) if any accepted reference is in the first (k). But “multiple observed codes” and “multiple correct codes” must not be conflated. If records conflict because the same description was self-reported under different codes, report a conflict stratum; do not automatically turn all observed codes into equally valid truths. R7 already identifies 227 validation conflict pairs. 

Useful hierarchical summaries are: deepest common ancestor of prediction and reference; proportion correct at the five-, four-, three- and two-digit ancestor levels; tree distance; same-five-digit-but-wrong-six-digit rate; and catastrophic wrong-sector rate. These measures are diagnostic rather than substitutes for six-digit retrieval: a system that always returns the correct sector is not solving the requested task.

Recorded-code agreement versus correctness
Two distinct outcomes should be reported.

Recorded-code agreement asks whether the model retrieves the OSHA code attached to the record. That is exactly what the existing benchmark can measure, subject to its known self-report limitations. R6 requires those limitations to accompany results. 

Independently adjudicated correctness asks whether the candidate is actually an appropriate NAICS 2022 classification for that establishment. A reviewer who sees only a vague description cannot always establish this. The stronger prospective benchmark should therefore allow outcomes such as: one defensible six-digit code; several defensible six-digit codes; only a coarser ancestor identifiable; insufficient information; and inconsistent evidence. For true establishment-level adjudication, expert coders should receive enough independently collected activity evidence—potentially owner answers to clarification questions—rather than merely re-reading the same sentence and the recorded code.

Adjudicators should initially be blinded to model ranking and, where feasible, to the existing self-reported code. Disagreements should be resolved through a documented second-review/adjudication process. A model can then be scored both against the recorded label and against the adjudicated set, exposing whether apparent “errors” are model failures, noisy labels, or genuine ambiguity.

Ambiguity, abstention, and clarification
The product should not force Top-1 classification when the text does not contain six-digit discriminators. R1 itself says owner descriptions are often coarser than the codebook and a single answer can be unreliable. 
 A six-code or similarly small shortlist should therefore be evaluated not only by Hit@k but by coverage and usefulness: how often the accepted code is present, how much irrelevant material is shown, and how shortlist size changes for ambiguous descriptions.

Calibration should be fit entirely on validation or the prospective training/development partition using signals such as top score, top-two margin, agreement among lexical/dense/reranker components, or normalized score entropy. Report selective-accuracy or selective-risk curves: among the (x%) of queries the system chooses to answer confidently, what is recorded-code agreement and, separately, adjudicated correctness? Fix any abstention threshold before sealed opening.

Clarification questions are especially well matched to a taxonomy with explicit boundaries. Rather than asking generic questions, use the leading candidates' definitions, exclusions and cross-references to identify the missing discriminating fact—for example the primary production process, whether an establishment manufactures versus wholesales a product, or which activity is primary. Census definitions and cross-references explicitly encode many such distinctions. 
 The evaluation should measure whether one answer changes rank of the adjudicated code, reduces candidate-set size, and converts “insufficient at six digits” cases into resolvable cases.

Stronger prospective benchmark
The current description_key grouping prevents literal normalized-description leakage but does not guarantee independence from the same employer, establishment, template, paraphrase, or near-copy family. 
 A new benchmark should therefore assign groups before splitting using establishment/employer identifiers where available, exact normalized descriptions, pre-specified near-duplicate clusters, recurring templates, and time.

A particularly useful design is earlier-data training/development and later-time test, with employer/template groups kept wholly within a side. This better reflects future deployment and makes it harder for a model to memorize employer-specific phrasing. Near-duplicate clustering should be generated without looking at model correctness on the future test set. If a semantic method is used to discover candidate paraphrases, human or deterministic audit rules should determine grouping so the benchmark split is reproducible.

Every scorecard should stratify by: exact taxonomy copy; near taxonomy copy; apparently original wording; description length/detail; common versus rare reference codes; codes seen versus absent from prospective training; source; time period; and whether adjudication found one label, multiple plausible labels, or insufficient detail. For source-transfer tests, an OSHA-trained prospective system should be evaluated separately on any newly authorized facility source rather than pooling sources into one aggregate. Program-specific success cannot establish population-wide establishment coding. 

Uncertainty intervals should respect dependence. For today's benchmark, resampling at least at the description group rather than individual pair level is preferable because repeated wording is extensive. For a future benchmark, employer/establishment or near-duplicate clusters are the natural resampling units where those dependencies drive the split.

Experiments, ablations, and implementation
The experiments should isolate document quality, training language, encoder choice, and reranking, rather than changing all four simultaneously.

Priority	Experiment	What is fixed	What changes	Decision it resolves
First	Code-document and baseline audit	Existing ITA validation split; no learning from ITA; exact 1,012-code search	BM25, word TF–IDF, char 3–5-gram TF–IDF; title-only versus definition versus +examples/index versus structured multi-view; boundary-safe versus naive cross-reference inclusion	Determines how much performance is available from better candidate text and exposes taxonomy-copy dependence before neural complexity
Second	Frozen encoder bake-off	Best document recipe from experiment one; no task training; exact scoring	E5-class reference, Qwen3-Embedding-0.6B, a current 2026 compact dense model such as Jina v5 where licensing permits, and BGE-M3 dense; same candidate views and metrics	Is model choice itself a bottleneck? Generic leaderboard rank is not allowed to answer this in advance. 
Third	Sparse/dense/multi-vector decomposition	Same frozen validation queries and code documents	BM25/char; SPLADE; BGE-M3 dense; BGE-M3 sparse; BGE-M3 multi-vector; rank/score hybrids; ColBERT/SMART-style late interaction	Measures whether the gain comes from lexical expansion, dense semantics, fine-grained token matching, or combination. 
Fourth	Permitted language-adaptation study	Same backbone and document representation	Frozen model versus codebook-only synthetic owner prose fine-tuning; symmetric versus asymmetric query/code towers; optional permitted teacher distillation	Directly tests R7's hypothesis that training-language mismatch, rather than architecture, is the main correctable gap. No OSHA text enters training. 
Fifth	Reranking and prospective-data gate	Best first-stage retriever; fixed retrieval depth candidates	No reranker vs cross-encoder vs constrained generative/reranking comparator; separately, only after amendment, codebook-only training vs prospective real-establishment training	Establishes whether pairwise boundary reasoning adds value and whether real owner-language training is worth the protocol/data cost. Cross-encoder literature suggests a strong retriever can make relatively shallow reranking effective. 

The first four can be completed using the currently permitted evidence roles without touching sealed data or converting OSHA descriptions into training examples. The fifth's prospective real-data arm cannot begin until the source-role amendment exists. R7 explicitly says the earlier recommendation starts no training part on its own. 

For every experiment, carry forward a factorial ablation table rather than comparing only “old system” versus “new system.” At minimum separate: code document recipe; query/code representation; task-specific training source; lexical/dense fusion; multi-vector scoring; reranker presence and depth. This prevents attributing a gain from better definitions/index text to a new encoder, or a gain from new training data to reranking.

Do not inherit embedding dimensions from the project's economic-feature artifact. Retrieval dimension is a property of the encoder, compression scheme and accuracy/latency tradeoff, and R1 treats text-to-code as a separate artifact/use case. 
 If a model supports Matryoshka or other truncation, dimension can be an explicit retrieval ablation; it should not be fixed because a downstream economic model happened to use a particular width. Jina v5, for example, explicitly supports multiple truncated embedding dimensions, illustrating that dimension is itself a retrieval tuning axis. 

Implementation outline
Use Polars to construct the six-digit code table and long-format view table with columns such as code, view_type, text, source_code, redirect_target, parent_path, and provenance. Build deterministic normalization and exact/near-copy audit functions separately from retrieval preprocessing. Candidate representations should be cached and versioned by codebook checksum and model/checkpoint identifier.

Lexical arms can be implemented with standard sparse matrices and an exact scorer; char n-grams should use the same candidate universe and no hidden candidate pruning. Neural models can use PyTorch/Transformers or their maintained official wrappers. Qwen3's maintained repository currently documents both embedding and reranking checkpoints and SentenceTransformers use; BGE-M3's maintained FlagEmbedding documentation exposes dense, sparse and ColBERT-style vectors; SPLADE and ColBERT retain maintained reference repositories. 

For dense exact retrieval, cache an (1012\times d) matrix for a single-view system and compute all similarities with one matrix multiplication per query batch. For multi-view documents, cache the view matrix and aggregate scores back to code. Because the candidate set is small, implementation effort should go into batching, reproducibility, provenance and ablation logging—not ANN indexing.

A reranker receives (query, candidate-view bundle) pairs from the exact first stage. Store both first-stage and reranked scores so failures can be attributed. Constrained generation should be forced to select among retrieved valid six-digit codes rather than emitting unconstrained strings; evaluation must still score its final ranking over the known code universe.

Compute and persist per-query diagnostics: exact-reference rank, accepted-set rank, top-k set, top score/margin, deepest common ancestor, copy stratum, code-frequency stratum, source/time group, conflict/ambiguity status, and abstention decision. This makes aggregate results auditable without rereading the sealed text after opening.

No fixed GPU requirement can be responsibly inferred from the project evidence because hardware, precision, sequence length and chosen checkpoint are not specified. The candidate codebook itself is tiny; lexical and exact dense scoring are computationally modest relative to model encoding, while late-interaction and cross-encoder inference are the progressively more expensive arms. Current official model releases span hundreds of millions to billions of parameters, so benchmark throughput and memory on the intended deployment hardware rather than adopting a generic compute estimate. 

Stopping and adoption rules
Do not open the sealed ITA part merely because a neural model improves validation MRR. Before opening, freeze: candidate-document recipe; retriever checkpoint; fusion weights; rerank depth and model; shortlist size; copy/near-copy audit; all metrics and strata; confidence/abstention rule; and the required practical improvement margin. This preserves the “validation selects, sealed judges once” structure. 

Even a successful sealed ITA result would establish better agreement with self-reported codes in the specified OSHA filing population, not population-wide classification correctness. That stronger claim requires independently adjudicated prospective evidence. Conversely, if a well-built lexical/character hybrid and frozen modern encoder are close, postponing supervised adaptation until a better real-language training and adjudication corpus exists is a defensible result under the shared brief. 

The most informative diagnosis after these experiments is likely to be one of three outcomes. If document-view improvements dominate and model families converge, code-document construction was the main bottleneck. If codebook-only synthetic adaptation closes much of R7's owner-language gap across non-copied/near-copy strata, training language was the main bottleneck. If systems disagree strongly with recorded labels but independent adjudication repeatedly favors plausible alternatives or finds descriptions underspecified, benchmark labels and information sufficiency become the binding problem. R7 already makes the third possibility too important to ignore because labels are self-reported and the validation language is highly repetitive. 

Critical evidence and prioritized reading
The direct project evidence should outrank generic retrieval benchmarks when decisions conflict.

Evidence	Task / split / finding	Relevance and limitation
R1 — NAICS artifact redesign	Defines owner-description → six-digit shortlist, establishment unit, codebook-only training, ITA validation/sealed judging	Direct specification. Governs the artifact; does not establish which modern model wins. 
R2 — ITA NAICS mapping	Preserves native vintages and ambiguous legacy mappings rather than manufacturing scalar mappings	Direct data provenance. Important for label vintage, not retrieval quality. 
R6 — evaluation protocol	Validation selects; sealed judges once; descriptions cannot train/curriculum/hard-negative mine; program-selected/self-report caveats required	Direct protocol authority. Any training proposal in this report is subordinate to it. 
R7 — text-to-code gap	Development validation only; owner wording substantially harder than held-out Census phrases; exact copies far easier	Only direct empirical model evidence on this precise project task. Not sealed evaluation or adoption. 
R8 — description sources	OSHA establishment reports; TRI facility narratives; conditional business-level sources	Direct feasibility evidence. Source availability does not itself confer training permission. 
SPLADE v2	Learned sparse expansion, distillation and general IR evaluation	Adjacent retrieval evidence. Strong reason to test learned sparse retrieval, not evidence it beats BM25 on NAICS. 
E5	Weakly supervised contrastive pretraining for general-purpose single-vector embeddings	Adjacent retrieval evidence. Establishes a strong general bi-encoder family. 
BGE-M3	One model supports dense, sparse and multi-vector retrieval plus hybrid scoring	Especially useful controlled comparator because retrieval geometry can change while much of the backbone stays constant. 
Qwen3 Embedding/Reranker	Current open embedding and reranking family, 0.6B–8B, Apache 2.0	Current practical candidate. Generic benchmark claims do not substitute for ITA validation. 
Jina embeddings v5 text	2026 compact models combining task-targeted contrastive loss and distillation	Current dense-training evidence. Useful frozen comparator and method reference; check checkpoint license against deployment. 
ColBERTv2	Independent token encoding plus late interaction; denoised hard-negative supervision	Adjacent evidence for multi-vector retrieval. Its native hard-negative recipe cannot simply be reproduced with prohibited OSHA data. 
Cross-encoder vs LLM reranking study	Cross-encoders remained competitive; effectiveness depends on first-stage quality and rerank depth, especially OOD	Adjacent reranking evidence. Supports a disciplined shallow-reranking experiment rather than assuming generative reranking wins. 
RAG	Dense retrieval followed by sequence generation	Architectural comparator. Clarifies that the retriever produces the reusable embeddings; generation is a separate component. 

The prioritized reading order is therefore R6 → R1 → R7 → R2/R8 → official NAICS 2022 documentation → BGE-M3/Qwen3/Jina-v5 for current encoder choices → SPLADE and ColBERTv2 for alternative retrieval geometries → modern reranking work. Census's own manual should remain the semantic authority for candidate-document and boundary construction rather than reverse-engineering code meanings from learned models. 

A compact bibliographic core for the method work is:

bibtex
Copy
@article{formal2021spladev2,
  title   = {SPLADE v2: Sparse Lexical and Expansion Model for Information Retrieval},
  author  = {Formal, Thibault and Piwowarski, Benjamin and Lassance, Carlos and Clinchant, Stephane},
  year    = {2021},
  eprint  = {2109.10086},
  archivePrefix = {arXiv}
}

@article{wang2022e5,
  title   = {Text Embeddings by Weakly-Supervised Contrastive Pre-training},
  author  = {Wang, Liang and others},
  year    = {2022},
  eprint  = {2212.03533},
  archivePrefix = {arXiv}
}

@article{chen2024bgem3,
  title   = {BGE M3-Embedding: Multi-Lingual, Multi-Functionality,
             Multi-Granularity Text Embeddings Through Self-Knowledge Distillation},
  author  = {Chen, Jianlv and others},
  year    = {2024},
  eprint  = {2402.03216},
  archivePrefix = {arXiv}
}

@inproceedings{santhanam2022colbertv2,
  title   = {ColBERTv2: Effective and Efficient Retrieval via Lightweight Late Interaction},
  author  = {Santhanam, Keshav and Khattab, Omar and Saad-Falcon, Jon and Potts, Christopher and Zaharia, Matei},
  booktitle = {NAACL},
  year    = {2022}
}

@article{zhang2025qwen3embedding,
  title   = {Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models},
  author  = {Zhang, Yanzhao and others},
  year    = {2025},
  eprint  = {2506.05176},
  archivePrefix = {arXiv}
}

@inproceedings{akram2026jinav5,
  title   = {jina-embeddings-v5-text: Compact and Robust Text Embedding Models
             using Task-Targeted Distillation},
  author  = {Akram, Mohammad Kalim and Sturua, Saba and Havriushenko, Nastia
             and Herreros, Quentin and Guenther, Michael and Werk, Maximilian and Xiao, Han},
  booktitle = {SIGIR},
  year    = {2026},
  doi     = {10.1145/3805712.3808455}
}

@article{lewis2020rag,
  title   = {Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks},
  author  = {Lewis, Patrick and others},
  year    = {2020},
  eprint  = {2005.11401},
  archivePrefix = {arXiv}
}
These bibliographic entries correspond to the primary papers and maintained model evidence reviewed above. 

The overall research decision is therefore not “train a larger embedding.” The smallest convincing program is to strengthen the exact lexical/character baseline and code-document construction first; compare several frozen current dense/sparse/multi-vector encoders on precisely those documents; test codebook-only owner-style adaptation to isolate R7's language mismatch; and only then decide whether reranking or a prospectively authorized real-language training corpus is justified. Model architecture is currently testable with low benchmark risk. Owner-language training is promising but protocol-constrained. Independent label quality and population coverage remain the largest obstacle to turning a better retrieval score into a defensible claim that the system assigns the correct six-digit NAICS code to establishments. 