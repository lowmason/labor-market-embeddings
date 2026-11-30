
NAICS 2022 Industry Embeddings for Practical Economic Relatedness
Research cutoff: November 30, 2026.

Decision brief and project constraints
The shared brief is accessible in the uploaded prompt pack, and the requested pinned sources R1, R2, R4, R5, and R6 are also accessible at their specified commits. The brief requires source-role separation, current literature review, explicit uncertainty and mapping treatment, development/final-evaluation separation, and a willingness to retain the reference encoding when the evidence does not justify a learned replacement. 
 The most important project constraint is therefore not model architecture but evidence governance: co-ownership may select and judge the relatedness artifact but may not train it; the 2023 ITA area mix may train only after the separate R8.4 amendment; held-out area-mix counties or cells may not select a model; ACS relationship products and CPS job flows currently lack the role/count-gate protocol needed for relatedness scoring or training. 

My recommended baseline ladder is correspondingly conservative. The strong reference should remain exact NAICS-tree distance and frozen-text cosine, with both plain and codebook-centered text scoring and, if desired, a predeclared codebook-only whitening variant; the winning reference must be fixed using development evidence before the sealed evaluation. The most defensible practical candidate is a small, strongly regularized relation-aware low-rank model with text and taxonomy side information, fitted to the permitted co-location relation once that training role is legally opened. It directly uses the observed relation weights, is easy to inspect, has little variance relative to a neural GNN on roughly two thousand nodes, and can be extended to typed or directional decoders without requiring a large encoder. Probabilistic and regularized matrix-factorization methods are specifically designed for sparse, imbalanced matrices, and Poisson factorization avoids inventing artificial negatives for positive count data. 

The higher-risk candidate is a typed message-passing model—preferably R-GCN or a similarly small relational GNN, with relation-specific decoders rather than a universal cosine. GraphSAGE remains a reasonable challenger because it can generate embeddings from node attributes and local neighborhoods, including for unseen nodes, but its original empirical case is inductive node classification on much larger citation, Reddit, and protein graphs, not a 2,125-code economic relation graph. 
 R-GCN is more naturally matched to genuinely different edge types because it was designed for multi-relational graphs and separates relation-specific transformations. 
 A graph transformer such as GraphGPS should be a later experiment, not a first-line model: its main rationale is combining local message passing, structural encodings, and global attention across complex graph benchmarks, whereas this project has a small code universe, few authorized relation families, and no evidence that global attention is the bottleneck. 

The current artifact design asks for one flat embedding over 2,125 NAICS 2022 codes and explicitly chooses flat geometry because cosine similarity and subsidiary averaging are intended operations. It is supposed to add information beyond both tree distance and the frozen text table and is allowed not to ship if it fails that bar. The same design acknowledges that supply-chain dependency, parent-subsidiary ownership, customer links, and other deferred uses require data that are not currently present. 
 That flat artifact is adequate for a single symmetric notion of practical association, particularly if its intended use is peer discovery or portfolio/co-location similarity. It is not a sufficient representation of all the economic relationships named in the prompt.

A precise task definition should therefore be:

[ e_i=f(x_i,T,G_{\mathrm{train}})\in\mathbb{R}^{d}, ]

where (i) is a NAICS 2022 code, (x_i) is frozen classification text, (T) is the NAICS hierarchy, and (G_{\mathrm{train}}) contains only relation families explicitly permitted for training. The primary delivered-neighbor score under the existing artifact contract is

[ s(i,j)=\cos(e_i,e_j). ]

For relation (r), however, evaluation should also admit

[ s_r(i,j)=e_i^\top R_r e_j+b_{r,i}^{\rm out}+b_{r,j}^{\rm in}, ]

or separate source/destination factors (u_i^\top v_j), whenever the target itself is asymmetric. A model should be called successful only when it improves a prespecified held-out practical-relation criterion over the strongest allowed tree/text reference by the fixed practical margin, with uncertainty clearing that margin—not merely when it reconstructs the training graph. This is consistent with the artifact's existing requirement to beat the better tree/text reference rather than simply produce visually plausible neighbors. 

What the relationships actually measure
“Industry relatedness” is not one statistical construct. The four requested families correspond to different kinds of evidence and should not be converted into interchangeable positive edges without an explicit scientific argument.

Relationship	What the observed quantity can establish	Natural mathematical form	What it does not establish
Common ownership	Industries occurring within the same observed EIN's multi-industry footprint; the current target is the share of employers in (a) also operating in (b), with a relevance normalization based on partner prevalence. 
Association; underlying overlap (J(a,b)) is symmetric, conditional shares and relevance gains can be directional	Competition, substitutability, supply-chain dependence, or whole-firm ownership structure
Co-location	Industries jointly represented in the same counties more often than a chosen null predicts; current area mix is county × industry share of submitted 2023 records. 
Usually symmetric association after marginal normalization	Buyer–supplier dependence, causal agglomeration, common technology, or competition
Similar staffing	Similar industry distributions over occupations, once an industry–occupation profile is defined and survey uncertainty/mapping are respected. The ACS build contains staffing-pattern products, but it has not received scientific acceptance or a headline count gate and cannot currently train or select an embedder. 
Symmetric compositional similarity	Worker substitutability, observed mobility, wage equivalence, or competition
Worker movements	Workers actually observed moving from one industry category to another, conditional on the survey design and eligibility rules. CPS currently has 266 industry categories, not a six-digit NAICS universe, and the built flow targets are explicitly not validated for any use. 
Directed dependence (a\rightarrow b)	Pure skill similarity or transferable-skill causation; flows also reflect vacancies, pay, geography, labor demand, worker selection, and coding

The conceptual distinction is similarity versus complementarity versus directional dependence. Similar staffing is most naturally a similarity relation: two industries can need similar occupational bundles even if they never transact or co-locate. Common ownership and co-location can indicate complementarity, shared administration, diversification, shared customers, labor pooling, local demand, zoning, or many other mechanisms; neither has the sign semantics needed to label a pair “competitors.” Co-ownership is particularly unsuitable as a direct competitor label: a diversified company can combine vertically linked activities, complementary services, or entirely unrelated businesses. The current R1 design itself lists competitor discovery as an intended use but separately identifies true supply-chain and parent-subsidiary relations as data gaps, which is a strong reason to call the learned quantity “practical association” rather than “competitive proximity.” 

Worker flows are different again. Economic research using matched employer–employee records has shown that inter-industry labor-flow networks can contain persistent information about common human-capital requirements, but that is an interpretation of a behavioral network, not an identity between flows and skills; the German evidence also explicitly compares labor-flow relatedness with co-location and value-chain relatedness rather than treating them as the same construct. 
 For this project, CPS flows should therefore be called observed mobility until a validation protocol demonstrates that a particular transformation is a reliable skill-relatedness measure.

A symmetric cosine score is fundamentally incapable of representing arbitrary directional dependence because (s(a,b)=s(b,a)). It can still produce different rank lists around (a) and (b), and it can correlate with an asymmetric target whose asymmetry is mild, but it cannot encode two different pair values for (a\rightarrow b) and (b\rightarrow a). That matters even for the existing co-ownership evidence: the raw overlap (J(a,b)) is symmetric, but the protocol's target (J(a,b)/n(a)) and its partner-prevalence-normalized gain are anchor-dependent. 
 It matters much more for worker mobility and buyer–supplier relations. For those, a source/destination representation, a nonsymmetric bilinear decoder, or a relational factorization such as ComplEx is appropriate; ComplEx was designed specifically to represent both symmetric and antisymmetric binary relations. 

The evidence-role ledger is consequently:

Source	Unit / resolution / vintage	Existing role for NAICS relatedness	Scientific limitation
NAICS 2022 tree and code text	2,125 artifact codes	Train/reference inputs	Taxonomy and semantics, not behavioral evidence. 
ITA co-ownership	EIN × native six-digit NAICS, 2023–2025; 39,152 directed cells, 991 marginal industries	Validation selects; sealed partition judges; never trains	Program-selected filings, partial EIN/firm coverage, self-reported codes; same relation cannot train. 
ITA area mix	county × native NAICS, 2023; 324,191 eligible records, 3,065 counties, 978 industries; median cell one record	Conditional training only after R8.4 amendment; no selection or judging, including on held-out counties	Program-selected filings; sparse cells; duplicate submitted records. 
ACS staffing patterns	survey industry-category × occupation-category products	No current relatedness role	Build verification is not scientific acceptance; size gate pending; mapping/allocation uncertainty exceeds reported sampling SE. 
CPS job-change flows	266 industry categories; 2025–2026 monthly/ASEC products	No current relatedness role	Targets explicitly unvalidated; very sparse eligible transitions; not six-digit NAICS. 
Proposed vendor, I–O, linked-employer or administrative mobility sources	Depends on source	Proposal only unless R6 is amended	Requires explicit consumer, vintage, training/selection/judging assignment, count gate, mapping model and leakage rule. 

There is an additional mapping constraint from R2 that should influence every model choice. The ITA mapping preserves ambiguous candidate sets rather than forcing every legacy record to a unique NAICS 2022 code; across the full 3.2 million-row mapping, there are unresolved and multi-candidate cases, with ambiguity varying by filing year. 
 A model must not turn an ambiguous mapping ({i,j}) into two independent positive observations. Unless the upstream source provides defensible probabilities, the safest options are to fit at the observed coarse category, exclude the ambiguous row from the primary fine-code target, or conduct a sensitivity analysis over admissible mappings.

Model families, objectives, and geometry
The current flat design has a sound engineering instinct—keep the deliverable simple—but it should not make GraphSAGE the de facto baseline merely because it fits the graph vocabulary. The most informative comparison is a ladder from exact, low-variance methods to increasingly expressive relation-aware methods.

Family	How taxonomy, text and observed relations enter	Main advantage here	Main failure mode here	Recommendation
Tree distance	Exact path/LCA-derived distance on NAICS	Deterministic, interpretable, no estimation	Cannot learn cross-branch economic affinity	Mandatory reference
Frozen text	Frozen code descriptions/titles → vector; centered/plain cosine	Strong semantic reference and cold-start mechanism	Semantic similarity need not equal behavioral association	Mandatory reference
Regularized matrix factorization	Factorize shrunk co-location/association matrix; taxonomy Laplacian and text-regression terms can regularize factors	Directly fits relation weights; few parameters; easy ablation	Transductive unless side-info mapping is added	Preferred first learned model
Spectral / diffusion	Eigenvectors of normalized relation graph; tree/text can be separate features or diffusion priors	Stable, deterministic, well suited to a small symmetric graph	Assumes smoothness/homophily and is naturally transductive	Strong challenger
Random-walk embeddings	node2vec-like walks over a merged or multiplex graph	Learns higher-order neighborhoods	Walks blur relation semantics and edge-generating mechanisms	Secondary
Feature propagation / PPR	Diffuse frozen text features over permitted graph, often with restart	Extremely cheap, good sanity check for “does propagation help?”	No relation-specific decoder; can oversmooth	Strong simple challenger
GAE / VGAE	GNN encodes text+graph; inner-product or typed decoder reconstructs edges	Integrates attributes and structure	Standard inner-product VGAE is symmetric and was designed for undirected graphs	Only with appropriate decoder
GraphSAGE / MPNN	Frozen text as node attributes; hierarchy and relation graph in neighborhood aggregation	Inductive cold-start capability	Edge-type collapse, negative-sampling sensitivity, unnecessary capacity	Useful challenger
Graph transformer	Structural encodings + local MPNN + global attention	Can model global structure and complex interactions	Model complexity is hard to justify on ~2k nodes	Higher-risk only
Multiview contrastive	Separate tree/text/behavior views; align representations using contrastive objective	Can learn common signal across views	Forces agreement when disagreement is economically meaningful	Use only with view-specific heads
Relational graph model	Typed edges and typed decoders, e.g. R-GCN plus bilinear/ComplEx scoring	Preserves relation identity and direction	Changes “one cosine space” semantics	Best architecture if multiple behavioral families become trainable
Hyperbolic / mixed geometry	Hyperbolic component for hierarchy; Euclidean or typed component for cross-branch behavior	Fits tree growth more naturally	One hyperbolic distance does not solve typed/directional economics	Artifact-revision candidate

Node2vec deliberately optimizes preservation of random-walk neighborhoods, so it is a sensible graph-topology baseline but gives no principled distinction between “parent of,” “co-locates with,” and “workers move to” unless the walk itself becomes relation-aware. 
 Diffusion methods are more attractive for the current small graph because personalized-PageRank or heat-kernel diffusion can smooth noisy direct edges without a large learned parameterization; Graph Diffusion Convolution was explicitly motivated as a way to reduce sensitivity to noisy or arbitrarily defined local graph edges. 

A standard VGAE uses a GCN encoder and an inner-product decoder for an undirected graph. That makes it a poor default for worker flows and only a modestly more complicated alternative to low-rank factorization for symmetric co-location. 
 GraphSAGE has a clearer cold-start rationale: its learned aggregation function can produce embeddings for previously unseen nodes from their attributes and neighborhoods. 
 But “unseen NAICS industry” must be defined carefully here: a new or withheld six-digit code can still have its text and parent path, while all its behavioral edges must be hidden if the evaluation is meant to test true inductive placement.

Multiview contrastive learning is interesting only after this distinction is respected. MVGRL shows that contrasting first-order and graph-diffusion views can produce useful node representations on standard graph benchmarks. 
 For industry data, however, tree, text, ownership, staffing, co-location and mobility are not noisy copies of one latent truth. A strong contrastive penalty can erase precisely the view-specific differences the project wants to discover. If used, the objective should consist of a modest shared component (z_i^{(0)}) plus relation/view-specific residuals (z_i^{(r)}), not a forced single-vector identity.

Hyperbolic geometry is technically plausible for the taxonomy because Poincaré embeddings can represent hierarchical growth compactly. 
 It is not automatically superior for cross-branch practical economic relations, which frequently create shortcuts that violate tree geometry. A product representation—hyperbolic component for taxonomy, Euclidean component for semantic/behavioral similarity, typed decoder for direction—has better structural logic, but it would no longer be the current “flat vector + cosine + averaging” artifact and therefore requires an explicit artifact decision rather than a silent implementation change. 

For the first serious low-rank candidate, a defensible symmetric objective is:

[ \mathcal L = \sum_{(i,j)\in G_{\rm coloc}} w_{ij}\rho!\left(y_{ij}-z_i^\top z_j\right) +\lambda_T\sum_{(i,p)\in T}|z_i-z_p|_2^2 +\lambda_X\sum_i|z_i-Wx_i|_2^2 +\lambda_Z|Z|_F^2. ]

Here (y_{ij}) is a shrunk co-location association such as log lift, (w_{ij}) reflects support and measurement precision, the taxonomy term is a soft regularizer rather than a declaration that parent/child and co-location edges are identical, and the text term makes cold-start placement possible. The text matrix should be centered/standardized before fitting (W), and relation scales should be normalized so that one large numerical range does not dominate merely because of units. A robust (\rho), capped precision weights, or an explicit count likelihood is preferable to unweighted least squares when sparse cells are heterogeneous.

For directed mobility or vendor dependence, use a count model instead:

[ F_{ij,t}\sim\operatorname{Poisson} \left[ E_{i,t}\exp\left( \alpha_i^{\rm out}+\beta_j^{\rm in} +u_i^\top R_{\rm flow}v_j+\gamma_t \right) \right], ]

with exposure (E_{i,t}), source and destination effects, and shrinkage on rare cells. Poisson factorization is attractive because positive count matrices are long-tailed and because it can avoid arbitrary “zero = negative” assumptions. 
 If CPS remains observed only at 266 Census industry categories, the likelihood must operate at that observed category level through an aggregation/mapping operator; it is invalid to replicate a coarse (A\rightarrow B) flow across every six-digit pair nested beneath (A) and (B) and then count those copies as independent evidence. The CPS build itself documents the coarse 266-category industry registry. 

Several implementation details are consequential enough to pre-specify. Negative sampling: with roughly one thousand six-digit candidates, exhaustive scoring of all eligible pairs is cheap enough that many experiments need no sampled negatives at all. If sampled negatives are retained, sample by degree/prevalence strata or use positive-unlabeled objectives; random nonedges will contain false negatives because absence can mean sparse support rather than economic unrelatedness. Degree effects: include industry prevalence/source-destination intercepts or residualize against an independence/configuration null before embedding, otherwise large industries become universal neighbors. Sparse cells: use empirical-Bayes, beta-binomial/Dirichlet or gamma-Poisson shrinkage, reporting both posterior/shrunk and raw-support sensitivity results. Survey uncertainty: when ACS relations are eventually authorized, sampling variance can inform capped inverse-variance weights, but R4 explicitly states that its standard errors exclude mapping and allocation uncertainty, so they cannot be treated as total uncertainty. 
 Ambiguous crosswalks: marginalize over known alternatives or aggregate upward; never duplicate the evidence across candidate descendants. R2's multi-candidate mappings make this an actual, not hypothetical, issue. 

Evaluation design that separates the generalization questions
The headline candidate universe should be six-digit NAICS 2022 national industries, because “nearest practical industries” is meaningful and comparable at one resolution and the existing co-ownership judge itself is six-digit. The 2–5 digit nodes should remain auxiliary hierarchy nodes in training and exported provenance unless a separate use case defines how broad-category neighbors are interpreted. The artifact can still store all 2,125 codes, as R1 currently requires, but a score that mixes sectors and six-digit industries answers a different question and should not be pooled with the detailed-industry headline. 

Four evaluation regimes answer different questions and should never be called interchangeable:

Regime	What is held out	What it tests	Critical leakage control
Held-out edges	Pair relations, with both industries otherwise observed	Completion of missing relations among known industries	Hold the unordered pair together for symmetric relations; both directions together when testing a directed decoder
Unseen industries	Every behavioral edge incident to selected six-digit industries	Cold-start placement from text + hierarchy	No child-derived aggregates, partner statistics or message paths containing the held-out industry's behavioral observations
Future periods	Entire later time periods	Stability and temporal deployment	Fit scaling, shrinkage, graph preprocessing and model selection using earlier periods only
Held-out relationship family	An entire construct, e.g. ownership while training on co-location	Transfer beyond reconstruction of the training relation	Ensure the judge is substantively different, not merely a new provider measuring the same relation

The last distinction is central. A different data provider does not create an independent relationship if both files measure co-location, ownership, or the same employers. R6 already codifies this principle: a family measuring the same relation cannot train what co-ownership judges, and a same-relation area-mix family cannot judge a model trained on area mix. 
 The same scientific rule should apply to proposed ACS/CPS evidence even before it becomes a protocol rule.

The existing co-ownership split deserves a specific caution. It splits on anchor industry and explicitly reports mirror pairs that span validation and sealed parts; R6 requires a sensitivity restricted to pairs whose two industries are both sealed. 
 Because co-ownership never enters training, this is not training leakage. It does create dependence between development and sealed evidence: the same unordered economic pair can inform development through one direction and appear in the sealed portion through the other. For the current approved benchmark, retain the required headline and mirror-pair sensitivity exactly as written; for a new benchmark, the stronger design is to assign each unordered pair to one partition, or, for a true cold-start test, block entire industries.

Dependence also runs below the pair level. Many co-ownership cells share the same EINs; many staffing cells derive from common ACS respondents and survey design; CPS flow cells can share linked persons and adjacent months. The current anchor-level paired bootstrap does not make those observations independent. A future raw-data-aware evaluation should resample at the employer, worker/household, or survey replicate level before re-forming pair targets where feasible; otherwise use multiway/block bootstrap over industries and time and explicitly label the residual dependence. R6's evidence description itself notes that an EIN is a tax entity rather than a whole firm and that the observed employer industry set can be partial. 

Metrics should be family-specific rather than averaged into a universal “relatedness” score. For ownership and other graded association targets, anchor-macro NDCG@10 is appropriate and is already the project's headline; report NDCG@20/AUC or MAP only as secondary diagnostics, together with support-weighted scores and low-support-anchor strata. 
 For staffing similarity, predefine a smoothed occupation-share profile and a distance such as Hellinger or Jensen–Shannon; then report rank correlation and NDCG/precision for the most similar industries, with survey-replicate uncertainty. For directional mobility, use source-conditioned NDCG/Recall@k together with conditional log loss or Poisson deviance so that a model is rewarded for both ranking and calibrated destination mass. For continuous pair associations, report Spearman correlation and a likelihood/deviance measure rather than only thresholded link prediction.

Rare-industry analysis should be mandatory, not a decorative subgroup. Report anchor-macro scores by marginal-support quartile, including the bottom quartile or decile; separate codes with no permitted behavioral neighbors; and report seen versus cold-start industries. This is especially important because the current co-ownership panel covers only 909 of 991 marginal industries in target rows, while the area-mix cells have median count one. 
 CPS is even more support-limited: its monthly industry employed-to-employed funnel yields only 8,717 eligible transitions across the coarse category system, despite more than half a million one-month person links. 

Every serious experiment should contain the following ablations, using identical splits and candidate sets: tree-only; text-only; observed-relation-only; tree + text; observed relation + text; observed relation + tree; all permitted inputs. For a message-passing model, additionally compare message passing with a simple decoder on the same frozen features so that gains are not misattributed to the neural architecture. For a relational model, compare a shared cosine with typed decoders. For directionality, compare a symmetric model against source/destination factors. Reference selection and every hyperparameter choice must stop before the sealed partition is opened.

The literature supports this hierarchy of skepticism. GraphSAGE demonstrates inductive aggregation, not economic relatedness; node2vec demonstrates graph-neighborhood preservation; VGAE demonstrates undirected link prediction; MVGRL demonstrates cross-view self-supervision; R-GCN demonstrates multi-relational inference; GraphGPS demonstrates a capable general graph-transformer recipe. None is direct evidence that a learned NAICS embedding beats a strong taxonomy/text reference on held-out economic relationships. 
 The economic labor-flow literature is the closest adjacent evidence that behavioral networks can reveal an economically useful relation distinct from co-location or value-chain relations, but it uses much richer administrative worker histories than the current CPS build and therefore cannot be treated as same-task validation. 

Smallest convincing experiment and implementation sequence
The smallest experiment that could establish practical value beyond taxonomy and semantic similarity is not a transformer bake-off. It is a controlled three-model contest on one permitted behavioral training family against one genuinely held-out behavioral judging family.

Priority	Experiment	What uncertainty it resolves	Decision-changing result
First	After the R8.4 amendment only, fit a deterministic shrunk low-rank co-location model, with tree/text regularization, to the 2023 ITA area mix; compare it with exact tree distance and frozen centered/plain text on co-ownership validation.	Whether observed co-location contains transferable signal beyond taxonomy/text at all	If no simple model clears the prespecified margin, stop; higher-capacity GNNs are poorly justified
Second	Same information and grid budget: feature propagation/diffusion versus GraphSAGE versus low-rank factorization; five fixed seeds only for stochastic models	Whether nonlinear message passing adds value rather than variance	Advance the simplest method within the practical margin
Third	Open the approved sealed co-ownership partition once, scoring the preselected candidate and fixed references under the existing headline plus mirror-pair sensitivity	Whether a behavior-trained embedding adds out-of-sample ownership association beyond tree/text	Passing supports a practical association embedding, not a universal economic space
Fourth	Prospective protocol amendment for ACS staffing similarity, then evaluate the already-frozen winner on that wholly held-out family	Whether the embedding transfers to a substantively different similarity relation	A second-family pass begins to support a broader blended space
Fifth	Prospective directional mobility study using CPS only at its observed category resolution, or a richer newly acquired mobility source	Whether one symmetric space can represent mobility	If typed/source–destination scoring wins materially, revise the artifact rather than forcing mobility into cosine

The first experiment is conditional because R6 currently says no training read of the area mix is allowed until R8.4 is amended. 
 It also forbids selecting a model from held-out area-mix counties, so cross-validation over counties must not be used to choose factor rank, shrinkage, diffusion parameter, GNN depth, or checkpoint. Those settings must come from predeclared structural considerations, codebook-only analyses, simulation, or co-ownership's permitted validation partition. The sealed co-ownership partition then remains a one-time judge. 

A practical Python implementation does not require a distributed graph stack. Use Polars for joins, crosswalk audits, pair construction and support summaries; store the 2,125-code universe and six-digit candidate mask explicitly; use SciPy/NumPy or PyTorch for dense/sparse factorization and spectral decompositions; and use PyTorch Geometric for GraphSAGE/R-GCN challengers. At this scale, exhaustive candidate scoring is preferable to approximate nearest-neighbor infrastructure. A complete six-digit pair matrix is small enough for deterministic rank evaluation, and even all 2,125 × 2,125 scores are trivial relative to the ACS source build. The expensive part of this project is evidence construction and uncertainty propagation, not embedding inference. The ACS Stage 9 build, for example, generated billions of replicate-estimate rows and required roughly day-scale build/verify runs, whereas the final graph itself contains only a few thousand nodes. 

For the low-rank candidate, rank (d) should be deliberately small—e.g. a short predeclared grid such as 8, 16, 32, 64, not hundreds of dimensions—because the latent relation matrix has at most roughly a thousand detailed observed industries and because tuning capacity against one small validation family easily overfits. This dimensional grid is a proposal, not an estimate of intrinsic dimension. Use weight decay and a side-information regression (z_i\approx Wx_i); for unseen-industry tests, generate the factor from text/tree features without using its withheld behavioral edges. For the GNN, one or two message-passing layers and typed edges are sufficient to test whether local propagation helps; a large graph transformer should not be run until a simpler model demonstrates a remaining structural error that global attention plausibly addresses.

For survey-derived relations, uncertainty should enter before embedding rather than only as an error bar afterward. A useful Bayesian alternative is a hierarchical model that shrinks occupation shares or transition rates toward parent-industry or sector-level distributions, then propagates posterior draws through a small factor model. Hierarchical Poisson factorization provides a relevant precedent for long-tailed positive-count factorization without artificial negative construction. 
 This is especially attractive if later behavioral panels contain many one- and two-count cells. It should not, however, create synthetic six-digit evidence where the survey only identifies a coarse Census industry category.

The decisive stopping rule should be strict. If the regularized factor model cannot clear the fixed practical margin over the strongest tree/text reference on co-ownership validation, do not escalate architecture merely because a GNN is available. If it clears validation but fails the sealed judge, retain the existing references. If it passes co-ownership but not a prospective staffing-family judge, describe it as an ownership/co-location association representation, not a general economic-relatedness embedding. Only if a fixed representation transfers to at least two substantively different held-out families should the project begin making a broad “blended practical industry space” claim.

Artifact decision, evidence summary, and prioritized reading
The evidence currently supports one flat blended space only for a narrow product claim: a convenient symmetric ranking of industries by a latent practical-association notion. It does not yet support the stronger claim that one cosine space simultaneously represents common ownership, co-location, staffing similarity, worker mobility, competition, complementarity, and supply-chain dependence. R1 itself distinguishes the currently available relations from deferred supply-chain and parent-subsidiary evidence, while R6 preserves relation-specific role restrictions. 

The information lost by a single flat cosine is economically important. It loses relation identity—why two industries are close; sign/semantics—similar versus complementary versus competing; direction—source versus destination; prevalence/exposure effects that cannot be represented by angle alone; time variation; and uncertainty, because a point vector looks equally certain for a dense and a one-count industry. Subsidiary averaging additionally assumes that an arithmetic barycenter in the chosen coordinate geometry has a meaningful portfolio interpretation. That is acceptable as a convenient engineering operation only after portfolio-level validation, not as a geometric truth. The present artifact design explicitly adopts flatness for cosine and averaging, so changing these assumptions is an artifact-level decision. 

The alternatives that would require a revised artifact decision are therefore clear: relation-specific scoring heads exposed to users; separate source/destination embeddings; time-varying vectors; hyperbolic or product-manifold distances; multiple view-specific vectors rather than a single table; probabilistic embeddings with uncertainty; or a model whose principal product is a typed pair score rather than nearest neighbors in one cosine space. A relation-aware model can still maintain one base (z_i) table internally, but once different relations use different (R_r) decoders, there is no longer one unique nearest-neighbor list. That is a semantic change to the product, not merely a modeling improvement.

The critical external evidence is summarized below.

Evidence	Actual task and result	Transfer to NAICS practical relatedness
GraphSAGE, Hamilton, Ying & Leskovec, NeurIPS 2017	Inductive representation generation from attributes + neighborhoods; evaluated on node classification and unseen graphs/nodes. 
Supports cold-start architecture, not NAICS superiority
node2vec, Grover & Leskovec, KDD 2016	Biased random walks preserve graph neighborhoods; classification/link-prediction benchmarks. 
Useful topology baseline; relation types need extra design
VGAE, Kipf & Welling, 2016	GCN encoder + inner-product decoder for undirected link prediction. 
Adjacent evidence only; symmetric decoder inadequate for flows
Graph Diffusion Convolution, Gasteiger et al., NeurIPS 2019	Diffusion/PPR/heat-kernel preprocessing improves several graph learners and reduces dependence on noisy one-hop edges. 
Strong simple challenger for noisy co-location graph
MVGRL, Hassani & Khasahmadi, ICML 2020	Contrast first-order and diffusion graph views for self-supervised node/graph representations. 
Supports multiview machinery, not forced economic-view equivalence
R-GCN, Schlichtkrull et al., ESWC 2018	Typed message passing for multi-relational knowledge graphs; link prediction/entity classification. 
Good architectural match if multiple relation families become trainable
ComplEx, Trouillon et al., ICML 2016	Factorization supporting symmetric and antisymmetric relations. 
Directly useful for relation-specific and directional decoders
Poincaré embeddings, Nickel & Kiela, NeurIPS 2017	Hyperbolic representation of hierarchical data. 
Relevant to taxonomy component; not evidence for behavioral space
GraphGPS, Rampášek et al., NeurIPS 2022	Modular local MPNN + global attention + structural encodings on graph benchmarks. 
Higher-capacity option; weak complexity case at this scale
Neffke, Otto & Weyh, JEBO 2017	Administrative inter-industry worker flows used as skill-relatedness network; empirically distinguished from co-location/value-chain relations. 
Strong adjacent economic evidence for behavioral relatedness, but richer data than CPS
Hierarchical Poisson factorization, Gopalan, Hofman & Blei, UAI 2015	Long-tailed implicit-count factorization using positive observations without artificial negative generation. 
Particularly relevant to sparse count relations

The most important readings for implementation are GraphSAGE for inductive side-information use, R-GCN/ComplEx for preserving typed and asymmetric relations, HPF for sparse positive-count behavior, and Neffke–Otto–Weyh for the economic interpretation and limitations of worker-flow relatedness. Their bibliographic records are verifiable from the original proceedings or publisher sources. 

bibtex
Copy
@inproceedings{hamilton2017graphsage,
  title     = {Inductive Representation Learning on Large Graphs},
  author    = {Hamilton, William L. and Ying, Rex and Leskovec, Jure},
  booktitle = {Advances in Neural Information Processing Systems},
  volume    = {30},
  year      = {2017}
}

@inproceedings{schlichtkrull2018rgcn,
  title     = {Modeling Relational Data with Graph Convolutional Networks},
  author    = {Schlichtkrull, Michael and Kipf, Thomas N. and Bloem, Peter
               and van den Berg, Rianne and Titov, Ivan and Welling, Max},
  booktitle = {The Semantic Web -- ESWC 2018},
  pages     = {593--607},
  year      = {2018},
  doi       = {10.1007/978-3-319-93417-4_38}
}

@inproceedings{trouillon2016complex,
  title     = {Complex Embeddings for Simple Link Prediction},
  author    = {Trouillon, Theo and Welbl, Johannes and Riedel, Sebastian
               and Gaussier, Eric and Bouchard, Guillaume},
  booktitle = {Proceedings of the 33rd International Conference on Machine Learning},
  volume    = {48},
  pages     = {2071--2080},
  year      = {2016}
}

@inproceedings{gopalan2015hpf,
  title     = {Scalable Recommendation with Hierarchical Poisson Factorization},
  author    = {Gopalan, Prem and Hofman, Jake and Blei, David},
  booktitle = {Proceedings of the 31st Conference on Uncertainty in Artificial Intelligence},
  pages     = {624--633},
  year      = {2015}
}

@article{neffke2017interindustry,
  title   = {Inter-industry Labor Flows},
  author  = {Neffke, Frank M. H. and Otto, Anne and Weyh, Antje},
  journal = {Journal of Economic Behavior \& Organization},
  volume  = {142},
  pages   = {275--292},
  year    = {2017},
  doi     = {10.1016/j.jebo.2017.07.003}
}
The resulting modeling decision is therefore conservative but testable: do not yet endorse a universal blended NAICS industry space. After the R8.4 gate is actually changed, run the smallest regularized co-location model first and ask whether it predicts sealed co-ownership better than exact tree and frozen semantic references. If it cannot, retaining tree/text is the correct result. If it can, that establishes a practically useful cross-family association signal. Only a later, protocol-complete transfer to a distinct staffing or mobility family can justify broadening the claim. If directional mobility or buyer–supplier dependence becomes a first-class product requirement, the correct response is not to force those relations into symmetric cosine—it is to revise the artifact to expose relation-specific or source/destination scoring.