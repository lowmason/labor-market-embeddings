Compact Representations of U.S. Places as Predictors in Economic Models
Decision brief and project constraints
Research cutoff: November 30, 2026. The shared brief was accessible in the File Library and was applied rather than reconstructed from the prompt. It requires consumer-specific evidence roles, point-in-time evaluation, strong simple baselines, explicit inductive/transductive distinctions, dependence-aware uncertainty, and separate adoption decisions for each downstream use; it also says that permissions assigned to an existing NAICS consumer do not transfer automatically to geography. 

R3, R4, and R6 were also accessible at the supplied pinned commit. R3 establishes a 2025 common administrative frame, with July 2023 OMB CBSA membership and 2025/HUD-2025Q4 reference inputs; it explicitly says this is not a historical county geography. Its frame contains 3,144 county/reference rows, 59 multistate CBSAs, and 1,300 counties outside a CBSA, so CBSA membership cannot safely be treated as a simple county-within-state tree. 
 R4 explicitly states that its ACS-derived products have no scientific acceptance yet, retain pending size gates, and may not feed embedder training, hard-negative mining, curriculum, or model selection under the pinned rules; its allocated-geography sampling errors also exclude allocation and mapping uncertainty. 
 R6 says an evidence family with no protocol section is not scored, and its current sections cover ITA text/code, ACS wage, ITA co-ownership/area mix, USAspending links, and TRI parent links—not a geography-economic-feature consumer. 

The practical consequence is important: there is currently no inherited authorization to train or select a geography representation from R4 or another NAICS evidence family. This report therefore treats QCEW, LAUS, LODES, ACS covariates, adjacency, and any graph-derived data roles below as proposed roles requiring a geography-specific protocol amendment or new protocol section, not as already approved uses. A good place-relatedness score would likewise not validate a representation as an economic predictor. 

The recommended first study is four-quarter-ahead county employment-growth prediction from QCEW, with a point-in-time information set, a stable geography mapping, and separate scoring against the first published target and a later finalized target. The strongest initial representation candidate is not a graph neural network: it is a small, frozen representation of local economic composition, produced from point-in-time QCEW sector shares by an appropriately regularized compositional PCA/SVD or low-rank factor model. The strongest reference should be a dynamic hierarchical regression augmented with a serious spatial term—BYM2 or an NNGP/GP—and explicit administrative and regional effects. BYM2 provides scaled structured and unstructured spatial components; NNGP gives a scalable, fully probabilistic spatial process and natural prediction at new coordinates. 

The higher-risk candidate is an inductive multiview graph encoder combining economic composition with geography and, only after governance and vintage issues are resolved, commuting or other labor-market connections. GraphSAGE is relevant because it learns a feature-to-embedding function rather than a lookup table and can therefore generate embeddings for previously unseen nodes; heterogeneous graph transformers are relevant if county, state, CBSA, industry, and typed flow edges are jointly modeled. But their strongest published evidence is on adjacent graph tasks, not on point-in-time U.S. county labor-market forecasting. 

Prediction problems and baseline decision
The choice of outcome should precede the representation because it determines what information is legitimate, what “unseen place” means, and whether a learned vector is actually transferable.

Candidate study	Observational unit and geography	Target and horizon	Population	Information cutoff and release vintage	Source	Practical deployment	Decision
County covered-employment growth	County-equivalent × forecast-origin quarter, mapped to the R3 2025 frame	(100[\log E_{i,t+4}-\log E_{i,t}]), four quarters ahead	Counties with usable historical QCEW data and defensible mapping to the 2025 frame	Only releases available by the origin date. Score once against first-published (t+4), again against the prespecified final QCEW vintage	QCEW	County labor-market forecasting, risk monitoring, regional scenario inputs	Recommended first study
County wage growth	County × quarter	Four-quarter growth in average weekly wage, with robust loss because bonuses and compositional shifts can create tails	Same broad QCEW county universe	Same point-in-time QCEW rule; first-versus-final target retained	QCEW	Compensation-pressure or income-growth forecasting	Good second outcome; tests a materially different signal
County unemployment	County × month	Unemployment rate or 12-month change, 12 months ahead	LAUS county/MCD universe mapped to reference frame	Latest LAUS vintage available at each origin; score against contemporaneous and subsequently revised series	LAUS	Local slack monitoring	Feasible but less clean as first study because the target is itself constructed from CPS, CES/QCEW, UI, ACS commuting factors and state controls
Defined-shock response	County × event	Employment drawdown and/or recovery over a fixed post-shock horizon; COVID-19 is the obvious historical stress episode	Counties present before shock	Features frozen before the shock or at a precisely defined shock-information date	QCEW, optionally LAUS	Stress testing and heterogeneity analysis	Useful robustness study, not evidence of a causal treatment effect and weak as a recurring deployment target
ACS earnings/wage outcome	County × nonoverlapping ACS period	Change in earnings/wages over nonoverlapping multiyear windows	All ACS-covered counties	Release-date controlled	ACS 5-year	Slow structural prediction	Defer: overlapping 5-year releases share most underlying months, and Census discourages direct comparison of overlapping 5-year periods

QCEW is attractive because it covers about 95% of U.S. wage-and-salary civilian employment and publishes county employment and wages, generally within roughly six months of the reference quarter. 
 It is not a frictionless forecasting target, however. BLS explicitly cautions that QCEW data are not designed as a time series; unadjusted full-data values can be revised, while news-release adjusted over-the-year changes are not subsequently revised. The quarterly full data remain preliminary until finalization with the following year's first-quarter release. 
 That is precisely why the study should distinguish forecasting a later publication from forecasting an economic quantity that is later revised.

As of November 30, 2026, Q1 2026 had been released on August 28, 2026, while Q2 2026 was scheduled for December 2, 2026. Thus, an evaluation constructed on November 30 cannot legitimately score a four-quarter-ahead Q2-2025 origin against Q2-2026 QCEW yet; Q1 2025 is the latest analogous origin with a released Q1-2026 target. 
 A first implementation should therefore begin with a vintage-reconstruction feasibility gate rather than pretending that today's revised downloadable files reproduce what a historical forecaster saw.

LAUS provides a valuable second target but is less independent of likely predictors. County estimates are produced by a Handbook method that uses CES or QCEW employment, ACS commuting factors, UI claims, population estimates, and state-level controls; LAUS revises as much as five years of historical data during annual processing. 
 That makes LAUS useful for testing whether a place representation generalizes to a distinct labor-market construct, but it complicates claims that the representation contributes information independent of the target-production system.

ACS 5-year outcomes are a poor first choice for annual forecasting. A 5-year estimate represents 60 months, and Census explicitly discourages direct comparisons between overlapping five-year periods such as 2017–2021 and 2018–2022. 
 ACS can still supply slow-moving covariates if each value is attached to its actual release date, but consecutive 5-year releases should not be treated as independent annual measurements.

Baseline ladder and cold-start rules
The comparison should make the representation earn its place against increasingly difficult references, with the same nongeographic covariates, forecast cutoff, tuning budget, and development folds.

Baseline	What it captures	Seen-place use	Withheld-place fallback
Economic covariates only	Lagged level/growth, establishments, wages, sector composition, volatility/trend; optional point-in-time LAUS/ACS covariates	Full	Naturally available if inputs exist
Ridge/regularized county indicators	Persistent place-specific mean effects	Strong	Indicator set to prior/zero; use hierarchy mean
Administrative encoding	State, Census division/region, CBSA/micropolitan/non-CBSA membership	Strong	Use available parent memberships; global prior if none
Hierarchical partial pooling	County random effect, state effects/slopes, crossed CBSA effect, regional trends	Very strong	Posterior prediction from known state/region/CBSA; new county effect drawn from hierarchy
Coordinates/distance	Broad geographic gradients, hub proximity, smooth location effects	Moderate–strong	Evaluate from new coordinates
Spatial eigenvectors	Residual autocorrelation on fixed adjacency graph	Strong	Prespecify an out-of-sample/Nyström projection; otherwise the method is not a valid unseen-place baseline
BYM2/ICAR spatial effect	Areal adjacency, structured plus unstructured residual variation	Strong	Conditional prediction from observed neighbors; isolated places revert toward unstructured/global prior
GP/NNGP spatial effect	Smooth spatial residual surface	Strong	Kriging/predictive distribution at coordinates; NNGP is scalable via sparse nearest-neighbor conditionals 
Spatial model + hierarchy + covariates	All of the above without learned embedding	Primary reference candidate	Defined by hierarchy and spatial predictive distribution

Moran/eigenvector filtering is useful specifically because it turns spatial structure into explicit regressors; BYM2 and NNGP are preferable when calibrated predictive uncertainty matters. Random county holdouts are inadequate for a generalization claim because structured data can make ordinary cross-validation seriously optimistic; blocked cross-validation was developed precisely to match prediction into new spatial or temporal domains. 

The reference is not “county fixed effects.” For seen counties, a regularized indicator is a necessary baseline, but a hierarchical spatial model can exploit state/region membership and nearby counties while producing coherent cold-start predictions. Any learned geography representation that cannot beat that reference under equal information should not be adopted merely because its coordinates look economically plausible.

Representation families and the evidence behind them
A useful taxonomy is by what the artifact is allowed to know.

A transferable place feature artifact is (z_{it}=f(X_{\le t},G_{\le t})), learned without the downstream target and then frozen. It can be replaced or augmented in multiple models and can serve a withheld county if (f) is inductive and its required features/edges exist at prediction time. An outcome-supervised place effect—a county embedding learned directly while minimizing employment-growth loss—is part of that specific outcome model. It is conceptually closer to a regularized random effect or low-rank categorical parameterization than to a reusable geography artifact. A joint spatiotemporal predictor learns representation and outcome dynamics together; its internal latent state should be evaluated as a task-specific forecasting system, not exported and called a generally validated place embedding.

The literature provides a reason to test sophisticated methods, but not a reason to skip simpler references. One relatively close U.S. paper learned multigraph ZIP-code representations to predict sectoral economic growth from socioeconomic attributes and region relationships, reporting improvements over its selected baselines. It is direct-adjacent evidence for supervised region embeddings, but the unit, target, graph, vintage protocol, and evaluation regime differ materially from a county-level real-time labor-market forecast. 
 Recent urban representation work likewise reports gains in socioeconomic prediction from multimodal contrastive representations and graph pooling, but typically at within-city region scales rather than national county forecasts. 
 CoRE is particularly relevant to the withheld-region question because it explicitly aligns latent spaces across cities so a predictor trained in label-rich cities can transfer to unlabeled cities; that is evidence for studying alignment, not evidence that the approach will beat spatial statistics on U.S. labor outcomes. 

Representation family	Recommended construction here	Main potential value	Primary weakness / required ablation
Compressed economic composition	Zero-aware log-ratio or otherwise carefully normalized county industry shares; PCA/SVD first, NMF as interpretability comparator	Cheap compression of local industrial structure; easy frozen artifact	Compare with raw sector shares and regularized regression so compression is not credited for information already available
Matrix/tensor factors	County × industry, or county × industry × time low-rank factorization; temporal smoothness if dynamic	Separates latent composition dimensions and can pool sparse cells	Rotation/nonidentification, time alignment, and classification changes; compare static SVD with dynamic factors
Static graph embeddings	Contiguity/admin/commuting graph; spectral/diffusion and GraphSAGE before shallow node2vec-style tables	Captures network context	Shallow node embeddings are transductive; GraphSAGE is preferable for genuine cold start because it maps features/neighborhoods to new-node embeddings 
Dynamic graph representations	Time-indexed composition/flows, temporal message passing or evolving latent factors	Can track restructuring and changing connectivity	Highest leakage and vintage risk; not first-line until historical graph releases are reproducible
Multiresolution spatial models	County plus state/region and crossed CBSA structure; graph Laplacian or multilevel latent field	Fits R3's non-tree geography better than a single hierarchy	Must show improvement over BYM2/NNGP + hierarchy, which already embodies much of the intended inductive bias
Heterogeneous graph learning	County/state/CBSA/industry node types; typed containment, employment-share, and flow edges	Relation-specific aggregation rather than flattening all connections	HGT-type architectures have strong generic heterogeneous-graph evidence but no direct validation for this outcome; complexity and governance are high 
Self-supervised multiview	Contrast or reconstruct independent views such as composition, adjacency and permitted mobility	Potentially reusable outcome-free artifact	Positive-pair construction can silently encode size/proximity or future information; compare to simple concatenation/PCA of the same views
Supervised categorical embedding	Learn county vector jointly with MLP/regression objective	Flexible regularization for seen counties	Not transferable by itself; compare directly with ridge indicators and hierarchical random effects

For the first study, 8, 16, 32 and 64 dimensions are a sensible development grid for compact artifacts, with larger representations considered only if the richer data justify them. These are proposed experimental settings, not literature-derived optimal values. Dimension must be selected inside the training/development loop, and a higher-dimensional model should not receive substantially more tuning opportunities merely because it is labeled an embedding.

Temporal alignment matters whenever separate embeddings are estimated by origin. PCA/factor coordinates can rotate or change sign without changing their predictive content; graph embeddings can undergo even less constrained transformations. If the artifact itself is to be published longitudinally, align successive fits using only unchanged training counties—e.g., an orthogonal Procrustes transform on anchor counties—or use an intrinsically temporally regularized model. Cross-origin coordinate correlation should never be interpreted economically until the representation is identified.

Boundary stability is a separate problem. R3 explicitly supplies a common 2025 reference rather than historical county geography. 
 Historical levels should therefore be mapped to the chosen stable frame before rates or shares are computed wherever additive aggregation permits; split/merge events require explicit crosswalk provenance and a stable-county sensitivity analysis. A model that looks stable only because historical observations have been silently assigned current identifiers has not demonstrated stability under boundary change.

Critical evidence assessment
Evidence	Actual task and reported result	Relevance here	Transfer limitation
Hui et al., CIKM 2020	U.S. ZIP-region supervised multigraph representation for industrial-sector growth; authors report superiority to selected baselines 
Closest direct-adjacent representation/economic-prediction paper found	Different unit, outcome construction and evaluation; does not establish point-in-time county forecasting or unseen-region performance
MuseCL, IJCAI 2024	Multimodal urban socioeconomic prediction using contrastive street-view/remote-sensing/POI signals; authors report average R² improvement over baselines 
Supports multiview self-supervision as a candidate family	Fine-grained urban regions, multimodal inputs not presently in project scope, and not a labor-market forecast
CoRE, ICML 2025	Cross-city latent-space alignment for transfer from labeled to unlabeled cities 
Strong conceptual evidence that cross-region transfer and embedding alignment deserve explicit evaluation	Cross-city urban tasks, not nationwide counties or economic-release forecasting
GraphSAGE, NeurIPS 2017	Generates embeddings for previously unseen nodes from node features and neighborhoods 
Appropriate inductive graph baseline	Generic node benchmarks; economic usefulness remains untested
BYM2, Riebler et al. 2016	Scaled Bayesian areal model separating structured and unstructured spatial variation 
Strong spatial-statistical reference	Not a compact transferable embedding table, though that is an advantage for baseline purposes
NNGP, Datta et al. 2016	Sparse-neighbor GP yielding scalable full spatial-process inference 
Strong continuous-space probabilistic baseline and unseen-coordinate fallback	Smooth-distance assumptions may miss network relationships
Roberts et al. 2017	Simulations/case studies show block CV is generally more appropriate than random CV for structured-data extrapolation 
Directly informs spatial holdout design	Methodological evidence from ecology, not a labor-market outcome study

The evidence base therefore does not support declaring a modern graph method state of the art for this project. It supports a staged comparison in which classical low-rank composition and spatial statistics are treated as serious competitors, with GraphSAGE/multiview learning introduced only after they have a clean information advantage to exploit.

Data roles, revisions, geography, and leakage
A geography-specific source-role ledger should be approved before the sealed experiment.

Source	Unit / vintage	Proposed role for this consumer	Current status and restriction
R3 geography build	County/state/CBSA graph; 2025 administrative frame, July 2023 OMB membership	Identifier spine, parent memberships, spatial/block construction, mapping reference	Existing reference artifact; not historical geography and does not itself create a relatedness target 
R4 ACS relationship products	ACS relationships, including allocated county derivatives	None in initial study; possible future representation view only after protocol amendment	Current outputs cannot train or select an embedder; allocated uncertainty excludes mapping/allocation uncertainty 
R6 protocol	Existing evidence-family rules	Governance reference	No geography-economic-feature section; a new family/consumer must receive explicit rules before scoring 
QCEW	Establishment-based county/industry employment and wages; quarterly releases and revisions	Outcome plus observed economic covariates; industry shares for composition representation	Proposed new role. Release dates, preliminary/final status and revision snapshots must be pinned 
LAUS	Monthly residence-based county/MCD labor force measures	Secondary outcome/covariate only	Proposed role; target shares upstream inputs with QCEW/CES/UI/ACS and has annual revisions 
LODES	Origin–destination employment; latest release 8.5 includes 2002–2024 and TIGER 2025 geography	Later commuting-network representation view	Proposed role; November 2026 release lacks 2024 Alaska and Michigan and therefore is not a complete national current-year graph 
ACS 5-year	60-month county period estimates	Optional slow-moving demographic covariates	Proposed role; release-vintage control required and overlapping windows must not be counted as fresh annual information 

The QCEW target should have two explicitly named versions. Let (y^{first}{i,t+4}) be the first full-data value available after the target quarter and (y^{final}{i,t+4}) the prespecified finalized value after the normal revision cycle. A model scored on (y^{first}) forecasts what the statistical system will first publish; a model scored on (y^{final}) targets the subsequently revised quantity. BLS describes the regular revision cycle and notes, for example, that first-quarter observations are published repeatedly until finalization. 
 Combining those targets would confound economic predictability with revision predictability.

Every feature row needs an available_at timestamp, source release identifier, source geography/classification vintage, and immutable file hash. Preprocessing should query available_at <= forecast_origin; “reference period precedes the forecast” is insufficient if the file itself had not yet been published.

Neighbor leakage is the graph analogue of target leakage. A GNN must not pass (y_{j,t+4}), contemporaneous residuals, or features derived from later (t+4) publications from neighboring counties into county (i). Lagged neighboring outcomes are permissible only if they were published by the cutoff, and they should also be made available to a non-GNN spatial-lag baseline. An advantage obtained merely because the graph model gets neighbors' lagged QCEW while the baseline does not is an input advantage, not a representation advantage.

The transductive policy should be declared before fitting:

Strict inductive evaluation, primary: a withheld county/region is absent from representation fitting. At prediction, the encoder receives only attributes and graph connections that could be constructed for a genuinely new eligible place at that cutoff.
Deployment-transductive evaluation, secondary: the held-out node may be present during unsupervised representation fitting if its node attributes and edges would genuinely exist at deployment, but its downstream outcome, outcome-derived attributes, future edges, and test-period aggregates remain hidden.
A shallow learned node table has no defensible unseen-place fallback unless an explicit mapping from observed attributes to that latent table is added. It can compete in the seen-county regime, but not claim transferable geography prediction.
The distinction is especially consequential for LODES. The current 8.5 release was issued November 5, 2026, adds 2024 data, and uses TIGER 2025 geography. 
 Using that reconstructed historical series at a 2018 forecast origin would be a retrospective-information experiment unless the corresponding historical release is reconstructed exactly. A dynamic commuting graph should therefore be postponed until the project can prove which LODES release was available at each origin. A fixed retrospective graph may still be scientifically useful, but must be labeled as such.

Evaluation and feasible experiment design
The recommended experiment has one formal target and three generalization regimes.

For origin quarter (t), predict four-quarter covered-employment growth (g_{i,t+4}) for county (i). The training population contains county-quarter observations whose outcomes would have been known by the forecast-origin cutoff. The primary nongeographic covariates are lagged employment level and growth, establishment count, average weekly wage, recent volatility/trend, and broad industry composition, all from release-safe QCEW files. ACS or LAUS features are initially excluded so the first comparison isolates the value of geographic/economic compression rather than a larger source collection. QCEW's wide establishment coverage makes this a practical county-level experiment, while its revision behavior makes vintage handling part of the model rather than an afterthought. 

Rolling-origin evaluation measures forecasting for already observed places. Each origin expands the training window, refits scaling, zero treatment, factorization, hyperparameters and downstream model, and predicts (t+4). No PCA loading, feature mean, embedding, target encoder or early-stopping decision crosses the origin boundary.

Spatial-block evaluation withholds entire contiguous groups of counties. A useful primary block construction is an outcome-blind graph partition based on county contiguity, balanced approximately on place count or employment and fixed before model fitting; a leave-Census-division-out stress test supplies a simpler interpretable extreme. Random county folds should only be reported diagnostically, not as evidence of geographic transfer, because random folds allow nearby structured observations into both train and test sets. 

Combined spatial–temporal evaluation is the key transferable-artifact test: for each future origin, one or more geographic blocks remain completely excluded from supervised training and representation fitting under the strict-inductive protocol. This asks whether the representation helps predict a future outcome in a place whose outcomes were not used to learn the representation. It is fundamentally harder than ordinary panel forecasting.

The downstream point loss should be county-weighted RMSE as primary, with MAE as robustness and an employment-weighted version as a separate operational view. Reporting only employment-weighted error would allow large metropolitan counties to dominate; reporting only equal-county error could conceal economically important failures. For probabilistic models, use log predictive density or CRPS, together with empirical 50%, 80%, and 95% interval coverage, interval width, and calibration diagnostics. BYM2/NNGP and hierarchical Bayesian models naturally supply predictive distributions; deterministic embeddings can be placed inside a probabilistic downstream regression so uncertainty comparisons remain fair.

Inference should be based on paired model-reference loss differences, aggregated within forecast origin and spatial block, not on thousands of county-quarter observations treated as IID. A moving/block bootstrap over time combined with state/region-level spatial resampling is one defensible frequentist procedure; a hierarchical model for block×origin loss differences is a Bayesian alternative. The uncertainty unit must preserve the dependence that the test design intentionally creates.

Performance should be reported by employment-size quantile, metropolitan/micropolitan/nonmetropolitan status, Census region/division, historical data completeness, and graph connectivity. R3's frame contains many non-CBSA counties and multistate CBSAs, so those are substantive deployment strata rather than edge cases. 

Ranked experiment sequence
Release-safe QCEW panel + full baseline ladder + compressed composition. Reconstruct historical information sets; fit covariates-only, ridge county effects, hierarchy, hierarchical partial pooling, coordinates, spatial eigenvectors, and BYM2/NNGP references. Compare raw broad industry shares with 8/16/32/64-dimensional PCA/SVD and NMF. This resolves the most important uncertainty: whether compact economic composition adds anything beyond observed covariates and classical geographic pooling.

Frozen inductive graph representation. Build only from R3-compatible contiguity/admin structure and the same QCEW composition available to experiment 1. Compare spectral/diffusion features and GraphSAGE with the best classical spatial reference. Do not add commuting data yet. This tests whether learned neighborhood aggregation adds information beyond spatial random effects rather than conflating a model improvement with a new data source. GraphSAGE is suitable to the cold-start regime because it generates embeddings from features and neighborhoods instead of memorizing node IDs. 

One independently governed additional view. If a geography protocol explicitly permits it and historical-vintage feasibility is demonstrated, add commuting or another relation as a new view. Compare raw-view augmentation, concatenation+PCA, and self-supervised multiview learning. This isolates whether the graph's new information helps before crediting an elaborate self-supervised objective.

Outcome supervision and heterogeneity only after earlier gates pass. Compare frozen augmentation, fine-tuned augmentation, a supervised county/entity embedding, and an HGT-style county–industry–state/CBSA graph. The latter is justified only if typed relations contribute distinct value; HGT's architecture is designed for heterogeneous node/edge types and temporal encoding, but its published evidence is generic graph learning rather than local labor forecasting. 

Experiment 4 should not run merely because it is technically feasible. If experiment 1's low-rank composition cannot improve on the spatial/hierarchical reference, or experiment 2 shows that graph aggregation only reproduces spatial smoothness, the evidence argues for retaining the simpler reference.

Ablations, adoption rules, and interpretation
Every serious candidate should be tested in replacement and augmentation form. Replacement asks whether the compact representation can stand in for a reference place encoding; augmentation asks whether it adds signal after the reference is already present. Those answer different economic and engineering questions.

The minimum targeted ablations are: raw composition versus compressed composition; embedding with versus without coordinates; with versus without hierarchy; adjacency-only versus economic-relationship edges; static versus temporally smoothed factors; frozen versus downstream fine-tuned representation; 8/16/32/64 dimensions; strict inductive versus deployment-transductive graph access; current-frame mappings versus stable-county-only sample; first-release versus final-vintage target; equal-county versus employment-weighted loss; and simple concatenation of views versus a multiview learning objective.

For temporal representations, add an alignment ablation: use independently refit coordinates with no attempt to preserve axes, then compare a training-only anchor alignment or an intrinsically time-regularized model. If predictive performance is unchanged by arbitrary rotations, claims should concern the subspace or predictor—not individual embedding coordinates.

A reasonable proposed preregistration rule, to be fixed before sealed evaluation, is:

Claim	Adopt	Reject	Inconclusive
Frozen augmentation artifact	At least 2% relative RMSE reduction against the preselected strongest reference on the combined spatial–temporal test; dependence-aware 95% interval excludes zero improvement; no key deployment stratum suffers >2% degradation; probabilistic calibration is no worse	Improvement is absent across regimes, or its interval excludes the 2% practical threshold, or gain depends on unavailable transductive information	Point estimate is useful but interval spans zero/practical threshold, or gains conflict materially across regions/size strata
Replacement artifact	Within 1% noninferiority in RMSE while delivering a materially smaller/stabler encoding, with no important stratum failure	Worse than the noninferiority margin or needs downstream features that defeat the claimed compression	Statistical noninferiority unresolved
Complex joint graph model	At least 5% relative RMSE improvement on the relevant deployment regime with maintained calibration and reproducible gains across origins	Smaller gain, or gain disappears against BYM2/NNGP/hierarchy, or model cannot produce a legitimate unseen-place prediction	Gain is large but unstable or uncertainty is too wide

The numerical margins above are project proposals, not findings from the literature. Their purpose is to charge greater complexity a higher evidence threshold. They should be revised before sealed testing if operational economics imply a different minimum useful gain; they must not be adjusted after seeing final test results.

Complexity should be accounted for explicitly. PCA/SVD of economic composition requires little specialized infrastructure and produces an auditable table. Tensor factors add temporal/factor-identification machinery. BYM2/NNGP adds statistical-model complexity but gives interpretable spatial pooling and uncertainty. Static GraphSAGE adds graph construction, inductive inference, seed variability and leakage auditing. Dynamic or heterogeneous graph learning adds temporal graph versioning, typed-edge governance, GPU training, alignment and much more demanding audit requirements. The appropriate question is therefore not simply “does HGT beat PCA?” but “does its incremental predictive value justify the new data contracts, leakage surfaces, training system and maintenance burden?”

A positive forecasting result has no causal interpretation by itself. An embedding may improve prediction because it compresses industrial composition, captures persistent omitted variables, exploits spatial autocorrelation, or regularizes sparse counties. None establishes that changing the encoded feature would change employment, wages, or unemployment. Likewise, a county that is nearby in a learned space is not necessarily a valid control, a substitute labor market, or a unit with the same response to policy.

Implementation outline and prioritized reading
The data layer should be a Polars-based point-in-time panel keyed by county_id, reference period, available_at, source vintage, geography vintage and content hash. Historical quantities should first be reconciled to the R3 frame where defensible; mappings should emit uncertainty/provenance flags rather than silently dropping or duplicating records. Feature builders should accept a forecast-origin timestamp and be incapable of reading later rows. Each evaluation fold should materialize its own fitted scaler, composition transform, PCA/factor loadings, graph, embedding checkpoint, and hyperparameter-selection record.

The modeling stack can remain CPU-first through the composition and spatial-reference phase: regularized regression/generalized additive terms for coordinates; sparse eigendecomposition for Moran/spectral features; and a Bayesian or likelihood-based implementation of hierarchical effects plus BYM2/NNGP. The graph phase can then use PyTorch-compatible graph tooling for inductive encoders. No wall-clock or GPU estimate should be asserted before a pilot measures the actual R3/QCEW graph and feature matrices; the shared brief explicitly requires estimates rather than invented resource claims. 

The highest-priority readings are Hamilton, Ying & Leskovec on inductive GraphSAGE for the unseen-place distinction; Riebler et al. on scaled BYM2 as the demanding areal baseline; Datta et al. on NNGP for spatial predictive distributions and cold start; Roberts et al. on structured cross-validation; Hui et al. for the closest identified U.S. region-embedding/economic-growth application; and Chen et al. for recent cross-region latent alignment. 

bibtex
Copy
@inproceedings{hamilton2017graphsage,
  title     = {Inductive Representation Learning on Large Graphs},
  author    = {Hamilton, William L. and Ying, Rex and Leskovec, Jure},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2017}
}

@article{riebler2016bym2,
  title   = {An Intuitive Bayesian Spatial Model for Disease Mapping That Accounts for Scaling},
  author  = {Riebler, Andrea and S{\o}rbye, Sigrunn H. and Simpson, Daniel and Rue, H{\aa}vard},
  journal = {Statistical Methods in Medical Research},
  year    = {2016},
  doi     = {10.1177/0962280216660421}
}

@article{datta2016nngp,
  title   = {Hierarchical Nearest-Neighbor Gaussian Process Models for Large Geostatistical Datasets},
  author  = {Datta, Abhirup and Banerjee, Sudipto and Finley, Andrew O. and Gelfand, Alan E.},
  journal = {Journal of the American Statistical Association},
  volume  = {111},
  number  = {514},
  pages   = {800--812},
  year    = {2016},
  doi     = {10.1080/01621459.2015.1044091}
}

@article{roberts2017crossvalidation,
  title   = {Cross-validation Strategies for Data with Temporal, Spatial, Hierarchical, or Phylogenetic Structure},
  author  = {Roberts, David R. and others},
  journal = {Ecography},
  volume  = {40},
  number  = {8},
  pages   = {913--929},
  year    = {2017},
  doi     = {10.1111/ecog.02881}
}

@inproceedings{hui2020regionembedding,
  title     = {Predicting Economic Growth by Region Embedding: A Multigraph Convolutional Network Approach},
  author    = {Hui, Bo and Yan, Da and Ku, Wei-Shinn and Wang, Wenlu},
  booktitle = {Proceedings of CIKM},
  year      = {2020},
  doi       = {10.1145/3340531.3411882}
}

@inproceedings{chen2025core,
  title     = {Cross-City Latent Space Alignment for Consistency Region Embedding},
  author    = {Chen, Meng and Jia, Hongwei and Li, Zechen and Jia, Wenzhen and Zhao, Kai and Dai, Hongjun and Huang, Weiming},
  booktitle = {Proceedings of the 42nd International Conference on Machine Learning},
  volume    = {267},
  pages     = {8261--8274},
  year      = {2025}
}
The resulting research decision is deliberately conservative: establish the point-in-time QCEW benchmark and spatial/hierarchical reference first; test frozen low-rank economic composition next; add an inductive graph encoder only if it beats classical spatial structure under true withheld-place evaluation; and postpone dynamic heterogeneous representations until an additional relationship source has a geography-specific evidence role and reproducible historical vintages. That sequence can establish a useful compact artifact if one exists, while allowing the correct outcome to be “retain hierarchical/spatial encodings” rather than rewarding representation complexity for its own sake.