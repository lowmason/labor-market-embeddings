
Detailed SOC 2018 Embeddings for Practical Occupational Relatedness
Research cutoff: November 30, 2026.

Decision brief and status of the project evidence
The shared labor-market embedding brief and the requested R4, R5, R6, and R8 sources are accessible. The brief defines SOC 2018 as the occupation reference classification, requires versioned evidence roles, warns against manufacturing detailed-code evidence from coarse survey categories, and explicitly says that permissions granted to the existing NAICS consumer do not transfer automatically to occupation models. It also requires development selection to remain distinct from final judging and asks for a source-role ledger rather than informal reuse of available data. 

The most important project-level finding is that the occupation-relatedness benchmark is not yet protocol-complete. R6 says that an evidence family without its own section is not scored, and explicitly leaves “every other ACS family” and “every CPS family” unscored. The only area-mix training assignment currently written in R6 is for the NAICS relatedness embedder, conditional on an amendment; it is not authority to train an occupation model. 
 R5 is even more restrictive: its CPS job-flow outputs are a successful data build, not validated targets, and the pinned finding says that no output may enter embedder training, curricula, hard-negative mining, or model selection. 

That changes the appropriate recommendation. The project should not yet train a behavioral occupation embedding and call it validated practical relatedness. The immediate defensible program is:

Role	Recommendation	Why
Strong baseline	Separate SOC-tree, SOC-definition/text, and normalized O*NET-profile similarities	They are transparent, auditable, cheap to reproduce, and expose how much “relatedness” is already supplied by taxonomy or occupational content.
Preferred practical candidate	Uncertainty-aware multiview latent occupation representation, trained only from approved SOC/O*NET content initially, with a separate relation-specific decoder when behavioral data are eventually authorized	The universe is only 867 detailed SOC occupations; structured O*NET profiles are rich, while measurement error, heterogeneous scales, O*NET-SOC-to-SOC aggregation, and missingness are more important problems than raw neural capacity.
Higher-risk candidate	Heterogeneous relational graph encoder over occupation–task/activity–skill–knowledge–ability–context–taxonomy nodes, with typed decoders rather than one universal cosine	It can exploit set structure and heterogeneous relations, but the current benchmark and data permissions are not mature enough to justify its complexity. R-GCN-style and heterogeneous contrastive methods are technically suitable for multirelational graphs, but their published evidence is on other domains, not SOC relatedness. 

The primary construct I recommend is functional occupational relatedness: similarity in the work performed and the worker/job requirements needed to perform it, defined independently of whether workers are empirically observed to move between the occupations. It is primarily symmetric. Worker mobility should be treated as a separate, directional relationship that can test or complement functional relatedness, not define it by fiat.

The strongest eventual independent test would use a different relationship family—for example, shared staffing-industry patterns as a primary external judge and CPS occupation transitions as a directional secondary panel—only after an occupation-specific R6 protocol assigns their roles, candidate universes, gates, relevance functions, and scoring. R4 has already produced ACS occupation and industry–occupation products, including staffing-pattern and occupation area-mix tables, but a completed build is not itself permission or validation. 

What “occupations related in practice” can mean
The central modeling mistake to avoid is collapsing several substantively different relationships into a single unlabeled notion of similarity.

Relationship	What it means	Best available evidence	What that evidence does not establish
Tasks / work performed	Occupations require similar activities or duties	O*NET task statements, task ratings, DWAs/generalized work activities; SOC definitions	That a particular worker can transfer without retraining
Skills	Similar learned capabilities are important or required	O*NET Essential/Transferable Skills, importance and level ratings	Credentials, licensing, employer screening, local opportunity
Knowledge	Similar subject-matter knowledge is required	O*NET Knowledge ratings	Actual knowledge possessed by individual workers
Abilities	Similar underlying capabilities are useful	O*NET Abilities ratings	Trainability, worker preferences, accommodations
Work context	Work occurs under similar physical/social/organizational conditions	O*NET Work Context	Similar duties or wages
Shared staffing industries	The occupations tend to be employed by similar industries	ACS R4 products if authorized; preferably OEWS/National Employment Matrix as a proposed independent source	Skill transferability; industries can co-employ very different occupations
Observed transitions	Workers are observed moving from one coded occupation to another	CPS R5 products if a future protocol authorizes scoring	A pure transferability measure: flows reflect wages, search, geography, openings, credentials, worker composition, miscoding, and selection
Plausible career change	A move is reasonably attainable for a person under stated constraints	Requires a decision model combining occupation relatedness with worker-specific and market-specific evidence	It cannot be inferred from occupation similarity alone

This separation is consistent with labor-economics evidence. Research routinely finds a relationship between O*NET task/skill distance and observed occupational mobility, but mobility models also reveal substantial asymmetries and frictions not reducible to skills. Blair, Debroy, and Heck, for example, model transition rates as a function of skill distance yet find education-related upward-mobility friction that remains after skill requirements are considered. 
 CPS-based work likewise finds task distance predictive of unemployment-to-job transitions, while explicitly studying search institutions such as unemployment insurance. 
 Recent OECD work treats skills and geography as distinct constraints on job-to-job mobility. 

That distinction matters statistically. A large transition count from (i) to (j) could arise because (j) is common, growing, nearby, better paid, credential-accessible, or actively hiring—not simply because (i)'s skills transfer well. Conversely, a zero or unobserved transition can be a false negative caused by low exposure or sample size rather than true incompatibility.

A useful formalization is therefore to maintain two objects:

[ S_{ij}^{\text{functional}}
S_{ji}^{\text{functional}}, ]

for symmetric occupational-content relatedness, and

[ P(j\mid i,t,x)
f(z_i,z_j,t,x), ]

for directional mobility, where (z_i,z_j) may use the reusable occupation representation but (t,x) can include time, geography, wages, openings, licensing/education barriers, worker composition, and other opportunity variables. A single cosine distance should not be expected to represent both.

Classification, O*NET releases, and evidence roles
SOC and O*NET are not the same occupational resolution
The 2018 SOC is the federal statistical standard and contains 867 detailed occupations, nested in 459 broad occupations, 98 minor groups, and 23 major groups. BLS says detailed occupations are grouped partly by similar duties and, in some cases, skills, education, or training. Thus hierarchy distance is already an informative baseline—but also a source of leakage if the goal is to demonstrate relationships beyond the classification. 

O*NET-SOC 2019 is aligned with SOC 2018 but is deliberately finer. It contains 1,016 O*NET-SOC occupational titles, including the 867 SOC occupations plus finer O*NET subdivisions; O*NET reports 923 data-level occupations in that taxonomy. 
 Consequently, an O*NET row must never silently be treated as a detailed SOC row.

The artifact should record at least:

reference_soc_version = 2018
onet_taxonomy = O*NET-SOC 2019
onet_database_release = 31.0 — if the project chooses the current release at this research cutoff.

O*NET 31.0, released August 2026, is the current production database. The archive retains earlier releases, and O*NET explicitly provides longitudinal-release resources. Release 31.0 updated 208 occupations from incumbent/expert sources, while O*NET notes that some subsets can be updated from alternative sources. 
 The pinned R8 independently reaches the same version-control conclusion: preserve both O*NET database release and taxonomy edition, and do not assume all fields in a current release have homogeneous provenance. 

For a reusable detailed-SOC artifact, the clean solution is a measurement layer from O*NET-SOC children to detailed SOC parents rather than destructive preprocessing. If detailed SOC (s) has O*NET-SOC children (o\in C_s),

[ x_{s,d}
\sum_{o\in C_s} w_{so,d},x_{o,d}, \qquad \sum_{o\in C_s}w_{so,d}=1. ]

The child rows, release, measurement standard errors, and aggregation weights remain retained. If defensible employment weights at the matching O*NET-SOC level do not exist, equal-child weighting should be only a baseline; a hierarchical latent-parent model with sensitivity analysis is preferable. The weights are a missing project decision, not something to infer silently.

ACS and CPS observe coarser occupation categories
Census's 2018 occupation classification, used by ACS, contains 569 employed occupation categories plus one unemployed/no-recent-work category, and is based on SOC 2018. Census coding comes from respondents' occupational descriptions with automated and clerical coding. 
 CPS occupation variables likewise use Census occupation classifications based on SOC rather than native 867-way detailed SOC codes. 
 R5's own category registry contains 570 occupation categories and explicitly warns that a category is not itself a SOC code. 

The correct bridge is therefore an aggregation likelihood, not replicated labels. Let (M_{cs}) describe the uncertain relationship between Census category (c) and detailed SOC (s), with weights (\pi_{s\mid c}). For a latent detailed-SOC symmetric relation (K_{ss'}), a coarse relationship can be modeled as

[ \widehat K_{cc'}
\sum_{s,s'} \pi_{s\mid c}\pi_{s'\mid c'}K_{ss'}. ]

For directional transitions,

[ P(c'\mid c)
\sum_{s,s'} \pi_{s\mid c}, P(s'\mid s), M_{c's'}. ]

The exact link function should match the observed target—share, count, probability, log-rate, or other quantity—but the principle is invariant: one observed (c,c') survey relationship contributes one likelihood/evaluation unit. It must not be copied onto every compatible (s,s') combination and those copies counted as independent evidence.

Where the official crosswalk supplies only a candidate set rather than within-category probabilities, the weights are not identified. Options are to integrate over a prior or posterior on (\pi), estimate them from an independently permitted employment source, or report partial-identification/sensitivity bounds. A uniform crosswalk allocation is a sensitivity case, not ground truth.

Current source-role ledger
Source	Native unit / resolution	What exists	Permissible role at the pinned project state	Missing decision
BLS SOC 2018 definitions/titles	867 detailed SOC occupations	Titles, definitions, hierarchy, Direct Match titles	Proposed profile/text input and baseline; public classification source	Explicit occupation-model training role and text-field recipe
O*NET	O*NET-SOC 2019, finer than SOC	Tasks, activities, skills, knowledge, abilities, context, titles and metadata	Proposed profile source; retain release and provenance	Freeze release; aggregate O*NET-SOC→SOC; approve training role
ACS R4 relationship products	Census occupation categories; industry × occupation / occupation × area products	Built staffing-pattern and occupation-area products	Unscored under R6	Occupation consuming spec, relevance/gain, candidate universe, count gate, development/judging assignment
CPS R5 job-change flows	Census occupation categories	Monthly employed→employed, unemployment→employment, and ASEC retrospective products	No training/model-selection use; unscored	Scoring protocol, count gate, role, attrition/design treatment
OEWS / Employment Matrix	SOC-oriented occupation × industry employment	Strong proposed staffing-composition source	No current project role located	New-source approval, vintage, judging/training assignment
ESCO	ESCO occupation concepts under ISCO-08	Occupation–skill/knowledge relations, multilingual profiles	Auxiliary proposal only	Mapping to SOC, role, version, U.S.-relevance assessment

R4 does contain potentially useful occupation evidence: its guarded build reports industry–occupation staffing-pattern products and occupation area-mix products in observed and derived views. 
 But R6's rule is decisive: those families cannot simply become occupation judges because the data happen to exist. 

R5 is also much sparser than its headline number of linked people might suggest. Every product has a median of one unweighted record per occupied cell. In the strict monthly employed-to-employed occupation product, 5,492 cells exist, but only 422 have at least five observations, 198 have ten, and 56 have thirty; for strict unemployment-to-employment occupation flows, only 106, 42, and 10 cells cross those same thresholds. Every target remains size_gate_pending. 
 R5 further notes that its monthly bootstrap lacks strata and PSU information, potentially understating uncertainty, and that rotation-group/month-in-sample effects are not modeled. 

ESCO is useful only as an explicitly auxiliary view
ESCO v1.2.1 is organized under ISCO-08, not SOC. Each ESCO occupation maps to exactly one ISCO-08 unit group, while ESCO occupational profiles link occupations to knowledge, skills, and competences. 
 ESCO itself describes mappings between classifications as thesaurus alignments that can be “same,” “broader,” or “narrower,” rather than guaranteed one-to-one equivalences. 

I found no official lossless SOC-2018↔ESCO crosswalk in the authoritative sources searched. Therefore any ESCO contribution would require a SOC↔ISCO↔ESCO or semantic mapping whose many-to-many and granularity uncertainty must be retained. It is best treated as an auxiliary robustness or transfer view, not a source that silently augments O*NET's U.S. labels.

Representation and modeling alternatives
The baseline ladder matters more than model novelty
A convincing study needs to show where each increment of machinery pays for itself.

Method	Representation / score	Strength here	Principal weakness	Evidence status
SOC hierarchy distance	Tree/path/LCA distance between detailed SOCs	Stable, interpretable, zero learned parameters	By construction cannot show value beyond taxonomy	Directly applicable baseline
SOC definition/title embedding	Frozen text encoder; cosine or learned metric	Captures semantic similarity absent from code hierarchy	Can overvalue lexical overlap and taxonomy wording	Strong general NLP baseline; project-specific performance unknown
Normalized O*NET profile cosine	Common aligned skill/knowledge/ability/activity vectors	Transparent functional similarity	Heterogeneous scales, correlations, missingness, no task-set nuance	Strongest simple substantive baseline
PCA/SVD/factor analysis	Low-rank common occupational factors	Strong compression benchmark and common in labor economics	Point estimate unless extended probabilistically; linear	Directly plausible; recent occupational work still compares against factor methods. 
Probabilistic latent factor model	Noisy observed descriptors generated from lower-dimensional occupation factors	Natural shrinkage, missing-data handling, uncertainty	Still mostly linear unless enriched	PMF literature supports sparse factorization; task transfer is adjacent. 
Task-set encoder	Encode task statements, aggregate as a set; optionally align through DWAs	Preserves occupation-specific duties and partial overlap	Task statements lack a universal one-hot vocabulary; language-model choices can dominate	Hypothesis for project
Text + profile multiview encoder	View-specific encoders projected to common latent space	Can reconcile definitions, tasks, structured requirements	Contrastive negatives can be wrong; needs careful benchmark	Adjacent support from career-path models; CareerBERT found text and skill views complementary in a small ESCO-labelled dataset. 
GraphSAGE / GNN	Occupation graph plus node features	Inductive machinery can combine attributes and graph neighborhoods	“Edges” must be substantively defensible; only 867 target nodes	GraphSAGE is an established inductive encoder, but evidence is generic rather than occupational. 
R-GCN / heterogeneous graph	Typed occupation–task–skill–knowledge–taxonomy relations	Matches the heterogeneous ontology naturally	More parameters and many ways to leak the evaluation relation	Adjacent methodological support. 
Multiview contrastive hetero graph	Contrast occupation views or meta-path/schema views	Can align complementary views without one raw concatenation	Positive/negative definitions are consequential; false negatives likely	HeCo demonstrates the family on heterogeneous graphs, not occupations. 
Hyperbolic embedding/HGCN	Negative-curvature geometry	Appropriate if preserving hierarchy is the main goal	“Practical relatedness” is multi-relational, not a single tree; taxonomy reconstruction can masquerade as success	HGCN is designed for hierarchical/scale-free graphs. 
Dynamic/temporal factors or graphs	(z_{s,t}) varies by release/time	Can represent occupational evolution	Alignment/identification becomes a separate problem and requires sufficient repeated vintages	Valid method family, but premature unless temporal change itself is an objective. 

The practical default geometry should be Euclidean, not hyperbolic. SOC itself is hierarchical, but functional occupational similarity is generated by overlapping requirements and tasks, which create cross-cutting neighborhoods rather than a clean tree. Hyperbolic geometry becomes useful as a targeted hierarchy-preservation comparator, not as an automatic winner.

Combining O*NET's heterogeneous scales
O*NET's data are not a homogeneous matrix. Importance ratings generally use a 1–5 scale, Level uses 0–7, task data contain relevance and frequency measures, and Work Context uses multiple scale types. O*NET explicitly warns that identical numerical values on different scales do not have identical meanings. 

A defensible profile pipeline should therefore keep semantic channels separate before any fusion:

[ X_s = {X_s^{task},X_s^{activity},X_s^{skill}, X_s^{knowledge},X_s^{ability},X_s^{context}}. ]

Within a descriptor/scale family, transform values to their documented range and then consider robust cross-occupation centering/scaling. Importance and Level should remain separate features, because they answer different questions. A combined distance can then use pre-specified or learned view weights:

[ d(i,j)^2
\sum_v \alpha_v d_v(i,j)^2,\qquad \alpha_v\ge0. ]

Do not choose (\alpha_v) on a sealed behavioral judge. Initial alternatives should include equal-view weighting, development-tuned weights, and a learned probabilistic model.

O*NET task ratings are particularly useful because the database includes importance, relevance, frequency, and standard errors. 
 Measurement error can therefore enter explicitly. For a descriptor (d),

[ y_{sd}\sim \mathcal N(\theta_{sd}, \sigma_{sd}^2+\tau_d^2), ]

where (y_{sd}) is the published estimate, (\sigma_{sd}) its reported sampling uncertainty when available, and (\tau_d) a domain-specific residual component. A hierarchical prior on (\theta_{sd}) then shrinks thin/noisy occupations rather than treating every published mean as exact.

Missing, suppressed, “not relevant,” and structural absence must be distinct states. O*NET itself suppresses some ratings on precision grounds and distinguishes “not relevant” from an ordinary level score. 
 Zero-filling all of those cases would create artificial similarity.

Tasks require set methods, not naive one-hot matching
Occupation-specific task statements overlap semantically without necessarily having identical wording. O*NET also provides work-activity structures and relationships such as Tasks-to-DWAs, which can act as a shared concept layer. 
 Three credible representations should therefore be compared:

DWA/common-activity profile: map tasks to common activities and compute weighted occupation vectors.
Semantic task set: embed each task statement, then compare occupation sets by weighted centroid, optimal-transport-like matching, or a learned permutation-invariant set encoder.
Bipartite graph: tasks/DWAs and occupations are distinct nodes linked by typed, weighted edges.
Ubiquitous generic tasks should be downweighted with an entropy/IDF-like factor or learned specificity weight, while relevance and importance supply occupation-specific weighting. “No task edge” is not necessarily a negative relation, so contrastive models should not treat every unlinked occupation/task or occupation/occupation pair as a hard negative.

A single symmetric space should not carry directional mobility
A symmetric score such as cosine is appropriate for “how alike are these occupations?” It cannot express that (i\to j) is common but (j\to i) is rare. When mobility enters, use the common representation as an encoder input and a directional decoder such as

[ \eta_{ij,t}
z_i^\top W_{\text{move}}z_j + a_i+b_j+ \gamma^\top q_{ij,t}, ]

followed by a count/rate/conditional-probability likelihood. (a_i) and (b_j) absorb origin/destination prevalence; (q) can represent opportunity-side covariates. Alternatively, learn source and destination embeddings (z_i^{(o)},z_j^{(d)}).

That distinction is supported by occupational-mobility evidence: skill distances predict flows, but origin and destination effects explain substantial additional variation, and institutional or demographic frictions remain. 
 A mobility decoder is therefore a better scientific claim than asserting that a symmetric occupational vector is a career-transition probability.

Evaluation design and missing scoring protocol
Primary benchmark definition
The target artifact should answer:

For each detailed SOC 2018 occupation, rank the other eligible detailed SOC occupations by functional relatedness in work performed and worker/job requirements.

The candidate universe should initially be all eligible 867 detailed SOC 2018 occupations, minus self. “All Other” categories should not silently disappear; report them separately and pre-specify whether they remain candidates because their definitions are intentionally residual. 

The model should output a reusable vector (z_s) and a documented symmetric score (S(i,j)). If downstream mobility is also desired, that is a separate decoder and separately evaluated artifact.

The primary external relevance family should not be O*NET profile reconstruction, because those profiles are inputs. A good first choice, after authorization, is shared staffing-industry relatedness: occupations employed in similar industry mixtures receive graded relevance. OEWS explicitly produces industry-specific occupational employment patterns, making this relationship observable in principle, while noting that staffing patterns vary by industry. 
 R4's existing ACS staffing products could instead serve if an occupation protocol assigns them, but they are currently unscored. 

A second, different relationship-family panel can use directional CPS transition evidence, but only after protocol amendments. This panel should be interpreted as mobility compatibility, not transferable skills.

Graded relevance and metrics
For each origin occupation/category (i), define a development-approved continuous external target (r_{ij}). For staffing similarity, candidates include Jensen–Shannon similarity, cosine similarity of normalized industry-share profiles, or another pre-specified compositional distance. For transitions, the target should preferably be a smoothed or residualized directional rate rather than a raw count.

Convert (r_{ij}) to graded gain with a fixed transformation, for example quantile grades (g_{ij}\in{0,1,2,3}), or keep a continuous nonnegative gain if the NDCG implementation supports it. This transformation is currently not defined by R6 for occupation evidence and must be fixed before any sealed score.

Primary ranking reporting should include NDCG@k at several practically relevant (k), with Recall@k for a pre-specified high-relevance set and a rank-correlation measure over sufficiently supported pairs. MRR is useful only if there is a defensible binary or small relevant set; it should not be forced onto inherently graded relationships.

Report both:

[ \text{Macro}=\frac1N\sum_i m_i, ]

which gives every origin occupation equal weight, and

[ \text{Frequency-weighted}
\frac{\sum_i w_i m_i}{\sum_iw_i}, ]

which reflects common occupations. The latter must not replace macro reporting because an embedding that works only for high-employment occupations is not a generally useful detailed-SOC artifact.

For directional mobility, also report probabilistic scores such as held-out deviance/log score if a count/rate model is fitted. Ranking alone discards calibration and volume information.

Non-observed transitions are not ordinary negatives
R5's very sparse cell support makes this especially important. A zero or absent (i,j) pair can mean no sampled transitions, inadequate exposure, mapping restrictions, or a genuinely implausible transition. 
 Use one of the following, chosen in the protocol: model counts with exposure and shrinkage; treat unsampled pairs as missing/censored; or construct negatives only from well-defined exposure sets with case-control correction. Randomly labeling every absent pair as “unrelated” would overwhelmingly manufacture false negatives.

Person-level dependence should also be respected. Repeated linked CPS observations from the same person must remain in the same resampling unit; design weights must be propagated; and attrition/linkability should be examined as a selection mechanism. R5 already warns that linked evidence is limited to the delivered labor-force population and that its current bootstrap lacks strata/PSUs. 
 A final protocol should therefore use design-compatible replicate methods where available or a documented person/household/time block resampling scheme with a sensitivity analysis against the existing bootstrap.

Holdouts should test a new relationship, not merely new rows
Three evaluation axes answer different questions:

Temporal holdout asks whether an earlier representation predicts later staffing or mobility relationships. This is the most meaningful check if “related in practice” should remain useful as labor markets evolve.

Relationship-family holdout asks whether O*NET/profile-trained representations explain a family they never saw—for example staffing or mobility. This is the cleanest test that the artifact has learned something broader than input reconstruction.

Occupational holdout asks whether an inductive encoder can position a newly introduced or withheld occupation from text/profile inputs. For a static SOC-2018 lookup table this is secondary; for migration to future SOC versions it becomes important.

Changing from ACS to CPS is not automatically an independent relationship holdout if both are constructed to measure the same phenomenon. The shared brief explicitly warns against confusing source independence with relationship independence. 

Decisions missing before any sealed occupation evaluation
The project context does not currently supply an occupation-specific assignment for the primary judge; the exact relation being judged; candidate sets after mapping; graded relevance/gain; count/support thresholds; null/popularity model; macro versus weighted headline statistic; permitted development panels; temporal split; treatment of reciprocal pairs; mapping uncertainty; survey-design uncertainty; superiority/non-inferiority margin; adoption rule; or ownership of those decisions. R6 confirms that non-covered ACS and all CPS families remain unscored. 

Additional occupation-specific decisions still required are the O*NET release to freeze, O*NET-SOC-child aggregation rule, treatment of residual “All Other” occupations, whether SOC definitions and O*NET descriptions count as separate views, whether ESCO is allowed at all, and whether OEWS may enter as training, development, or judging evidence.

Those are not implementation details. They determine what scientific claim a score can support.

Recommended experiments, implementation, and stopping rule
The smallest convincing research program is a sequence in which each experiment eliminates one major ambiguity.

Priority	Experiment	Models / inputs	Independent evaluation	Question resolved
First	Freeze the occupation data model and benchmark protocol	SOC 2018; one frozen O*NET release; Census↔SOC candidate mapping; no behavioral training	None yet	Can the project define the construct and roles without leakage?
Second	Baseline decomposition	Tree distance; title/definition embeddings; O*NET domain cosines; concatenated normalized profile; PCA/factor model	Newly authorized staffing-family development panel	How much external relatedness comes from hierarchy, wording, and raw profiles separately?
Third	Uncertainty-aware multiview factor model	Structured O*NET domains + task-set/DWA view + optional definition text; no staffing/mobility inputs	Same development family, with temporal or blocked split	Does latent fusion improve beyond transparent profile similarity?
Fourth	Heterogeneous-graph candidate	Occupation, DWA/task, skill, knowledge, ability/context and taxonomy nodes; typed edges	Same frozen development panel	Does graph structure add value after equal tuning?
Fifth	Sealed cross-family test	Chosen configuration fixed before read	Different relationship family—preferably future CPS mobility if protocol permits	Did the learned representation generalize beyond the relationship used for selection?

The key discriminating experiment is the third/fourth-stage comparison on pairs designed to frustrate trivial reconstruction. Evaluate separately on occupation pairs that are:

in different SOC minor/broad groups yet highly related on the external judge;
within the same SOC branch but externally dissimilar;
matched or stratified on occupation prevalence;
lexically dissimilar in official definitions;
not unusually close merely because of near-identical O*NET profile rows.
Then include taxonomy-only, text-only, O*NET-only, and combined ablations. A popularity null should rank destinations using employment/prevalence alone; for directional flows, an origin/destination-prevalence or gravity-style null is stronger than zero prediction. Recent skill-embedding work provides a useful precedent: it evaluated worker mobility relative to an occupation-popularity baseline rather than treating raw transition counts as pure skill evidence. 

If the complex model's gains disappear after conditioning on hierarchy branch, input-profile similarity, or popularity, the conclusion should be that it reconstructed its inputs rather than discovered new practical occupational relationships. If it improves external-family rankings specifically among cross-hierarchy or lexically difficult pairs and survives a temporal or relationship-family holdout, that is substantially stronger evidence.

Preferred model specification
The preferred candidate would use view-specific latent factors:

[ z_s^{(v)}
f_v(X_s^{(v)}), ]

followed by a regularized shared representation

[ z_s = \sum_v \alpha_v z_s^{(v)}+\epsilon_s, ]

with uncertainty-aware reconstruction losses for structured domains and a semantic/set loss for tasks. A probabilistic version can partially pool sparse O*NET-SOC children into their detailed-SOC parent and carry posterior uncertainty into pairwise similarities. This is more appropriate to the data scale than beginning with a large transformer/GNN stack.

For mobility, keep (z_s) frozen initially and estimate the directional decoder separately. Only after that baseline should joint training be considered, because otherwise the representation will become a mobility-specific latent state and cease to be a clean measure of functional similarity.

Implementation outline
Use Polars for release-aware ingestion and crosswalk construction. Every row should carry source, release/vintage, native occupational code, target SOC candidate set, field/data-source provenance, and observed/derived status. Persist an immutable “native” table plus derived detailed-SOC views so later aggregation choices are auditable.

For baseline modeling, NumPy/SciPy/scikit-learn are sufficient for normalization, cosine distances, PCA/factor analysis, and ranking metrics. A Bayesian multiview factor model is straightforward in JAX/NumPyro if posterior uncertainty and hierarchical O*NET-SOC→SOC aggregation are desired. PyTorch/PyTorch Geometric is the pragmatic choice for the heterogeneous graph candidate because relational/heterogeneous layers and sparse graph tooling are mature. GraphSAGE supplies a standard inductive pattern and R-GCN supplies relation-specific propagation. 

Because only 867 detailed SOC targets exist, exhaustive all-pairs scoring is trivial in conceptual scale; approximate-nearest-neighbor infrastructure should not influence model choice at this stage. The computational bottleneck is more likely to be preparation of large survey replicate products than scoring occupation pairs—R4's generated ACS target ecosystem is orders of magnitude larger than the target node set. 
 I would benchmark actual memory/runtime from the frozen build rather than invent resource estimates.

The stopping rule should be pre-specified but not assigned a numerical margin here, because the project has not supplied one for occupation relatedness. A reasonable decision architecture is: the preferred candidate must be non-inferior to the strongest simple baseline on all required panels and materially superior on at least one primary external panel; otherwise retain the simpler representation. The owner must set the margins, interval procedure, and superiority rule before sealed evidence is read.

Evidence synthesis, reading list, and interpretation limits
The literature supports several components of this design, but it does not establish a current state-of-the-art winner for “SOC-2018 practical relatedness” under this project's exact inputs and evidence restrictions.

CareerBERT's 2023 career-path study is useful adjacent evidence: using 2,164 ESCO-labelled career histories, its text model achieved higher Recall@10 than its skill-only model, and the hybrid was stronger than either view alone. That supports testing multiview fusion, but it is a small European, ESCO-labelled career-prediction task rather than a complete U.S. detailed-SOC ranking benchmark. 

The 2025/2026 Nature Communications skill2vec work is closer conceptually: it learns continuous skill representations from large-scale U.S. job advertisements, compares them with factor-analysis distances, and validates occupational skill similarity against worker mobility while controlling an occupation-popularity baseline. It is valuable evidence that geometric skill representations can recover information associated with mobility beyond raw popularity. Its job-ad corpus and changing-skill objective, however, are materially different from a versioned SOC/O*NET artifact, and online advertisements have selection/coverage biases. 

Labor-economics work gives a stronger warning against interpreting transitions literally. Skill/task distance predicts worker flows, but mobility is shaped by search, education, institutional constraints, wages, technology, and other frictions. 
 Matched-CPS research also combines mobility-based and O*NET-based occupational links rather than treating them as interchangeable measurements. 

For modeling machinery, probabilistic factorization is a strong low-complexity reference for sparse/noisy matrices; GraphSAGE supplies inductive feature aggregation; R-GCN supplies typed relational message passing; and heterogeneous contrastive learning provides a plausible multiview extension. All are adjacent-method support, not direct evidence of superiority on this occupation task. 
 Hyperbolic GNNs are credible where hierarchy is the structure to preserve, but success there would be especially vulnerable to merely reconstructing SOC. 

The most important official reading remains the SOC and O*NET documentation: BLS fixes the 867-node SOC-2018 reference universe; O*NET documents its finer 1,016-occupation taxonomy and release archive; its content model separates skills, knowledge, abilities, work activities, and context; and its scale documentation makes clear why raw concatenation is statistically unsatisfactory. 

Selected bibliographic records for the modeling references are:

bibtex
Copy
@inproceedings{mnih2007pmf,
  title     = {Probabilistic Matrix Factorization},
  author    = {Mnih, Andriy and Salakhutdinov, Ruslan},
  booktitle = {Advances in Neural Information Processing Systems 20},
  year      = {2007}
}

@inproceedings{hamilton2017graphsage,
  title     = {Inductive Representation Learning on Large Graphs},
  author    = {Hamilton, William L. and Ying, Rex and Leskovec, Jure},
  booktitle = {Advances in Neural Information Processing Systems 30},
  year      = {2017}
}

@inproceedings{schlichtkrull2018rgcn,
  title     = {Modeling Relational Data with Graph Convolutional Networks},
  author    = {Schlichtkrull, Michael and Kipf, Thomas N. and Bloem, Peter
               and van den Berg, Rianne and Titov, Ivan and Welling, Max},
  booktitle = {European Semantic Web Conference},
  year      = {2018},
  doi       = {10.1007/978-3-319-93417-4_38}
}

@inproceedings{chai2021heco,
  title     = {Self-supervised Heterogeneous Graph Neural Network
               with Co-contrastive Learning},
  author    = {Wang, Xiao and others},
  booktitle = {Proceedings of the 27th ACM SIGKDD Conference on
               Knowledge Discovery and Data Mining},
  year      = {2021},
  doi       = {10.1145/3447548.3467415}
}

@article{blair2025skills,
  title   = {Skills, Degrees, and Labor Market Inequality},
  author  = {Blair, Peter Q. and Debroy, Papia and Heck, Justin},
  journal = {Economics of Education Review},
  volume  = {108},
  year    = {2025},
  note    = {Originally NBER Working Paper 28991},
  doi     = {10.3386/w28991}
}
The final artifact should therefore be described as an occupational relatedness representation, not a career recommendation engine. A nearby occupation in functional space may still be inaccessible to a particular worker because of licensing, education, experience, wages, geography, schedule, disability/accessibility, vacancies, discrimination or employer screening. An observed transition does not prove skills were transferable; an unobserved transition does not prove they were not. A career recommendation requires worker-specific qualifications and preferences plus current opportunity-side evidence and, ideally, calibrated estimates of retraining requirements and uncertainty.

The defensible near-term decision is consequently to freeze SOC/O*NET vintages, add an occupation-specific R6 scoring protocol, establish a coarse-to-detailed measurement model, and run the simple baseline ladder before any behavioral or graph-heavy training. If an uncertainty-aware multiview model cannot beat normalized O*NET profiles and definition/text baselines on a genuinely independent relationship family—especially on cross-hierarchy, prevalence-controlled pairs—the project should retain the simpler representation rather than interpreting model complexity as discovered labor-market structure.