When Compact Occupation Representations Improve Out-of-Sample Economic Prediction
Research cutoff: November 30, 2026. I recovered the shared research brief and the requested R4/R5/R6/R8 source manifest from the project prompt pack in the File Library. The brief explicitly requires consumer-specific evidence roles, forbids silently inheriting NAICS permissions, and treats retention of a simple reference encoding as a valid outcome. 
 I then read the pinned R4, R5, R6, and R8 files at the supplied commits rather than substituting their current branches. 

The central conclusion is that a compact occupation representation is most likely to improve prediction when it contributes structured shrinkage or transferable occupational information that a strong categorical model cannot already infer, especially for sparse or withheld occupations. It is much less compelling when all occupations are well observed, the outcome model already has regularized occupation effects and hierarchy, or the purported advantage comes from giving the embedding model a richer head, extra behavioral data, or target leakage. Entity embeddings can help sparse categorical prediction, but generic evidence does not establish an advantage over strong tree-based models or careful target statistics on ordinary tabular problems. 

My recommended first study is therefore a person-level, one-month-ahead CPS transition prediction experiment, initially comparing frozen static occupation representations against strong occupation-category baselines. It has a genuine temporal outcome, provides a clean separation between person-level prediction and occupation-level representation learning, and directly exposes the regime where compact representations should be useful: sparse and withheld occupations. The project already has a technically successful CPS flow build, including linked observations and occupation categories, but R6 says every CPS family remains unscored until it receives its own protocol section. The experiment is consequently feasible but not presently authorized as project evidence. 

Decision brief and outcome portfolio
The portfolio should contain three deliberately different prediction problems rather than three variations of the same panel. The first asks whether an occupation representation helps predict a subsequent individual labor-market event; the second asks whether it improves cross-sectional earnings prediction under forward-release transfer; the third asks whether it helps forecast occupation-level aggregate employment change. These distinguish person-level predictive usefulness from occupation-level forecasting.

Priority	Candidate	Unit and target	Horizon and population	Occupation granularity	Information set	Source and release vintage	Scientific role
First	CPS labor-market transition	Linked employed person-month; predict {same occupation, different occupation, not employed} at the next interview	One month; civilian employed CPS respondents linkable to next month	Native Census/CPS occupation category, connected probabilistically to SOC 2018	Demographics, current employment status, occupation, industry, geography and calendar information known at origin month	Public CPS Basic Monthly; project R5 currently covers 2025–Sep. 2026 links; IPUMS CPS documentation supports validated longitudinal linking and longitudinal weights	True future outcome; strongest first test of sparse/unseen-occupation generalization
Second	ACS earnings	Person-year; log wage-and-salary income or an explicitly defined earnings transformation	Same survey observation, but evaluated on a later release/year, not as individual longitudinal forecasting	Census occupation category; mapping to SOC 2018	Identical nonoccupation demographics, hours/weeks worked if declared ex ante, geography, industry, occupation	2024 ACS 1-year PUMS is the latest PUMS release available as of this cutoff; the 2025 PUMS release was still listed as TBD	High-power test of compression/shrinkage, but weaker temporal interpretation
Third	OEWS occupational employment change	Occupation × state or occupation × area; predict log employment change	Prefer three-year-spaced endpoints to reduce panel overlap	Approximately 830 published SOC-2018 occupational categories	Lagged employment, area/industry covariates fixed before forecast origin, occupation representation	May 2025 OEWS, with six panels from Nov. 2022–May 2025	Occupation-level forecasting; useful but methodologically harder because successive releases share survey panels

The first choice is supported by unusually good feasibility evidence. R5 contains 549,515 linked pairs; among its current products, 14,964 employed-to-employed occupation-change links pass the stated eligibility funnel, while most occupation flow cells themselves are thin—the median cell has one unweighted record. That argues for beginning with the individual linked records rather than a flow-cell regression, subject to a new consumer-specific protocol and access rule. 
 IPUMS documents CPSIDP/CPSIDV longitudinal linking and purpose-built longitudinal weights, so the basic design is statistically implementable without inventing a linkage scheme. 

The ACS alternative is highly feasible computationally but answers a different question. The ACS PUMS exposes individual occupation and earnings variables and supplies person weights and replicate-weight machinery, yet as of November 30 the Census Bureau still listed the 2025 1-year PUMS release date as TBD; 2024 is therefore the last fully documented 1-year PUMS vintage for an executable study. 
 The 2025 published ACS also has a documented occupation-coding error affecting some manually coded occupations after an educational-attainment questionnaire change, another reason not to casually treat a future 2025 PUMS release as interchangeable with 2024. 

OEWS is attractive because its native published categories are close to the desired SOC unit, but adjacent annual estimates are not independent snapshots. May 2025 estimates combine six semiannual panels over three years and use model-based estimation; BLS reports about 830 SOC-2018 occupational categories. 
 A one-year “employment-growth” benchmark would consequently confound real change with shared input panels and estimation machinery. Three-year-spaced endpoints reduce that overlap, but leave relatively few comparable historical origins, making this a useful second-stage occupation-level study rather than the best first experiment. 

What kind of occupation representation is being tested
A static reusable occupation vector is a function (e_o=g(X_o)) of occupation information not specific to the downstream outcome: SOC hierarchy and definitions, ONET task/skill/knowledge/ability/work-context profiles, permitted occupational text, or a permitted occupation graph. Such a vector can be frozen and reused across earnings, transitions, and employment forecasting. Its strongest scientific claim is transfer: if it helps multiple independently held-out outcomes without outcome-specific retraining, it contains predictive occupational structure. ONET-SOC 2019 is aligned with SOC 2018 but is finer than SOC: its taxonomy contains 1,016 O*NET-SOC occupations while SOC 2018 has 867 detailed occupations, so the two are not interchangeable lookup keys. 

An outcome-supervised categorical embedding is instead a learned parameter (e_o) optimized jointly with a particular prediction loss. Guo and Berkhahn's entity-embedding construction is the canonical example: a categorical level gets a learned dense vector because doing so helps the supervised task. 
 Such an embedding naturally generalizes to new rows belonging to occupations seen during training, but not to a wholly unseen occupation; its category table has no parameter for a code that never appeared. It should therefore be interpreted as a low-rank/shrunken form of outcome-specific occupation effects, not as a reusable occupational ontology.

A context-varying representation has the form (e_{o,c,t}=g(o,\text{industry},\text{geography},t,\ldots)). It can capture facts that are implausible for a static vector—for example, that the same occupation has different wage or transition implications in different industries, regions, or periods. Its generalization depends on the encoder: a pure occupation×state embedding table only transfers to observed combinations, whereas a feature-based encoder can be inductive. GraphSAGE is relevant precisely because it learns an aggregation function capable of producing representations for previously unseen nodes from their attributes and neighborhoods; node2vec, by contrast, learns embeddings for the nodes present in its training graph and is fundamentally transductive absent an added cold-start rule. 

These distinctions matter because the downstream claim changes with the object. A static O*NET/text vector can plausibly be called a reusable economic feature; an earnings-supervised embedding is evidence only for earnings prediction under comparable populations; and a dynamic occupation×location representation is really part of a spatiotemporal predictor. None should be promoted to the others' role merely because its coordinates have the same dimensionality.

Person-level and occupation-level prediction must also remain separate. In the CPS and ACS studies the observation is a person, and occupation is one predictor among demographics, industry, geography, and time. In OEWS the observation is an occupation-area-period, so the vector itself is attached to the predictive unit. A gain in the first setting can arise because the representation regularizes person-level occupation effects; that does not imply improved aggregate occupational forecasting.

Baselines, candidate methods, and the identifying comparisons
The baseline ladder needs to be strong enough that an embedding cannot win merely by being the first model allowed to shrink categories or fit nonlinearities. This is especially important because broad tabular benchmarks have repeatedly found tree ensembles highly competitive with neural architectures, while CatBoost was specifically designed to handle high-cardinality categorical variables using ordered target statistics that avoid the direct target leakage of naive mean encoding. 

Family	What it tests	Cold start	Required comparison
No occupation	Incremental value of any occupation signal	N/A	Base nonoccupation covariates
Ridge/elastic-net occupation indicators	Direct regularized category effects	Global/parent fallback only	Primary simple reference
SOC ancestor indicators	Hierarchical broad/minor/major effects	Native ancestor fallback	Tests whether hierarchy alone is enough
Hierarchical partial pooling	Statistically principled shrinkage across occupation hierarchy	Parent/global posterior	Primary statistical reference for sparse codes
Raw O*NET attributes	Added occupational information without compression	Map/aggregate attributes	Tests richer information
PCA/SVD or autoencoder-compressed O*NET profiles	Dimension reduction	Encoder applied to attributes	Tests compression separately
Cross-fitted/ordered target encoding	Outcome-specific category shrinkage	Prior/parent target mean	Strong supervised encoding reference
Frozen text embedding	Semantic category information	Yes, via text encoder	Tests reusable semantic transfer
Low-rank occupation effects	Parameter compression of category effects/interactions	No unless coupled to features	Tests rank restriction
Graph representation	Behavioral/taxonomy neighborhoods	Depends: node2vec no; feature encoder such as GraphSAGE yes	Tests relational information
Supervised occupation embedding	Outcome-specific dense category table	No by itself	Must use same neural head as one-hot/category reference
Multitask/contextual embedding	Shared structure across outcomes/contexts	Only if feature-conditioned	Higher-risk candidate

ONET deserves two distinct arms. Raw attributes ask whether occupation-specific task/skill/knowledge information itself helps; **compressed ONET profiles** ask whether the same information is better after regularization or dimension reduction. ONET 31.0, released in August 2026, is the current production database, and its release documentation shows that many occupational fields are periodically updated rather than immutable characteristics. Any experiment therefore needs to pin the exact database release; using “current ONET” without a release identifier would break reproducibility. 
 Earlier labor-economics evidence already shows ONET job requirements can predict occupational wages, so raw ONET is a meaningful baseline rather than a straw man. 

Graph and mobility representations are scientifically interesting but particularly dangerous here. Observed worker transitions contain information about occupation relationships beyond task profiles, and recent labor-market studies have found that skill-space measures and observed mobility can both be informative about occupation-to-occupation transitions. 
 But an embedding trained on the same CPS transitions later used as “independent” transition evidence simply recycles the target. For the first CPS experiment I would therefore exclude R5 mobility edges from static-vector training. A later graph arm must either use an earlier, nonoverlapping period or an explicitly separate family and then face a later forward-time test.

The identifying experiment is a two-by-two comparison. First, keep the downstream head fixed and evaluate reference occupation encoding versus embedding replacement. Second, hold the reference encoding in place and test reference plus embedding augmentation. If replacement helps but augmentation does not, the likely mechanism is compression or shrinkage. If augmentation helps, the vector contributes information not already represented by the category encoding. If only an MLP with embeddings beats a linear reference, repeat the comparison with one-hot/category inputs through the same MLP; otherwise head capacity is being attributed to the embedding. For the flexible-head check, a tuned CatBoost/GBDT reference should be included because ordered categorical processing and tree interactions are already strong competitors. 

Classification mismatch, observation model, and cold start
The mapping problem should be explicit in the statistical model rather than hidden in a crosswalk join. SOC 2018 has four hierarchy levels—major, minor, broad, and detailed—and 867 detailed occupations. 
 ONET-SOC 2019 refines some detailed SOC occupations into multiple data-level occupations, while ACS and CPS use Census occupation classifications whose categories and aggregation rules need not be one-to-one with SOC. ONET explicitly publishes crosswalks between O*NET-SOC 2019 and SOC 2018, while Census documents separate occupation code lists and historical crosswalks. 

Let (C_i) be the observed survey occupation category and (Z_i) the latent detailed-SOC occupation. Define a vintage-specific mapping matrix [ M^{(v)}{cz}=P(Z_i=z\mid C_i=c,v). ] For a static detailed-SOC vector (e_z), the downstream occupation feature is [ \tilde e_i=E[e{Z_i}\mid C_i=c,v] =\sum_zM^{(v)}_{cz}e_z. ] A deterministic one-to-one mapping is simply a row of (M) with probability one. An ambiguous or coarsened survey code gets multiple nonzero entries. The correct sensitivity analysis draws mappings from an admissible distribution over (M), refits/evaluates the model, and includes between-mapping variation in the uncertainty statement. It must not duplicate one survey record into five detailed-SOC records and then count those copies as independent observations; that would manufacture sample size rather than resolve classification uncertainty. This formalizes the project brief's explicit requirement to respect observed survey granularity. 

For ONET features the direction is often reversed: several ONET-SOC profiles may correspond to one detailed SOC. Aggregation should therefore be a declared measurement model—e.g. an employment-weighted mixture where legitimate weights exist, or equal-weight and alternative-weight sensitivity analyses—not a silent “take first match.” ONET's taxonomy documentation confirms that some SOC occupations are represented by multiple finer ONET-SOC occupations. 

Classification changes enter through the vintage index (v). A category valid in one CPS or ACS period may be split, merged, renamed, or newly introduced later. A forward-time evaluation must reconstruct the mapping using only documentation and codebooks available at the prediction origin, then report separately: stable categories, mapped changes, ambiguous mappings, specials/unmapped codes, and genuine new occupations. R5 itself records several CPS special categories and cross-check exceptions, demonstrating that these are not theoretical edge cases. 

Cold start must be operational, not rhetorical. A lookup table (o\mapsto e_o) cannot encode an unseen occupation. For each method the study must declare one of four mechanisms: generate the vector from frozen SOC/O*NET text; generate it from an attribute encoder; infer it from an admissible graph neighborhood via an inductive model such as GraphSAGE; or fall back to the nearest hierarchy parent/global prior. 
 Results for the fallback must be reported as a separate “unseen occupation” regime, not pooled with ordinary rows. A supervised category embedding with no encoder is therefore not eligible to claim unseen-occupation generalization.

Evaluation design, leakage control, and uncertainty
For the CPS first experiment, use three distinct generalization regimes. Forward-time evaluation trains on earlier month pairs and tests on later contiguous blocks; occupation-group holdout withholds entire broad-SOC groups or carefully constructed sibling groups from representation fitting and outcome fitting; and an optional geography-blocked regime withholds states or state groups if sample support is adequate. IPUMS's longitudinal structure means the same respondent may contribute multiple linked observations, so person IDs must be grouped within split construction whenever the scientific question is generalization to new people rather than continued prediction for already-observed panel members. 

All outcome-supervised preprocessing belongs inside the permitted training fold: target encoding, PCA dimension selection, supervised embeddings, graph-edge construction from outcome-like relations, calibration, hyperparameter tuning, and representation selection. The final test block cannot choose vector dimension, O*NET view, graph relation weights, or neural architecture. CatBoost's ordered target-statistic work is a useful warning: category summaries using the target can create prediction shift or direct leakage unless each observation's encoding is constructed without its own target information. 

The recommended CPS primary score is survey-weighted multiclass log loss, because it evaluates the full predictive distribution and is strictly proper. Secondary scores are weighted Brier score, expected calibration error/calibration plots, class-specific recall, and weighted 0–1 error. The transition classes should be declared before examining performance. For an earnings regression, primary scores should be weighted MAE or RMSE on a declared earnings transformation, with quantile loss or CRPS if a predictive distribution is fitted; for OEWS employment change, report both macro occupation loss and employment-weighted loss so a method cannot win only on the largest occupations.

Sampling and dependence require more than row-wise standard errors. CPS comparisons should use survey/longitudinal weights and resampling units that preserve people and time blocks; ACS analyses should use the supplied survey weights and replicate-weight machinery where applicable; OEWS comparisons should acknowledge that published estimates are model-based and that nearby releases may share underlying panels. 
 For mapping uncertainty, rerun scoring over sampled or alternative mapping matrices. For repeated candidates, report a simultaneous or selection-aware uncertainty statement over the prespecified candidate family rather than treating the winner of many trials as though it had been chosen in advance.

The core ablation grid should hold the nonoccupation covariates constant and vary only the occupation treatment. Within each representation family test frozen versus jointly trained coordinates, dimensions such as 8/16/32/64 where appropriate, source views such as text-only/tasks-only/skills-only/all O*NET, and fixed versus fold-refitted compression. Coordinate stability should be measured through prediction stability and pairwise geometry after Procrustes alignment rather than interpreting raw axes: dense embeddings are generally rotation-nonidentified. For estimated vectors, uncertainty can be propagated either by posterior draws in a hierarchical model or by repeated representation fits whose downstream predictions are combined.

A useful decomposition is: [ \Delta L_{\rm total}
\Delta L_{\rm info} +\Delta L_{\rm shrinkage/compression} +\Delta L_{\rm interactions} +\Delta L_{\rm head}, ] where the terms are diagnosed experimentally rather than assumed to be exactly additive. Raw ONET versus compressed ONET isolates much of compression; regularized indicators versus target encoding or partial pooling isolates shrinkage; additive versus interaction-capable heads isolates interactions; identical heads on embeddings and indicators isolate head capacity. This is the minimum design needed to say why a compact representation won.

Permissions, source-role ledger, and blockers
The project permissions are the largest immediate blocker, not data acquisition. The pinned evaluation protocol explicitly assigns the ACS wage microdata to a NAICS wage consumer, with a selecting portion and a sealed judging portion. It does not authorize occupation-feature research. 
 More decisively, R6 states that every other ACS family and every CPS family remains unscored until a section exists. 
 The instruction that the “NAICS ACS wage assignment is not a transferable authorization” is therefore supported both by the shared brief and by the pinned protocol structure. 

Source	Existing object	Existing role at supplied pin	Proposed occupation-feature role	Status / blocker
R4 ACS relationship products	Area-mix, staffing-pattern and related ACS products, including occupation-related tables	Built data; not automatically scored for this consumer	Potential independent auxiliary occupational structure or later external test	Not authorized; new section/role required
R5 CPS job-change flows	Monthly and ASEC industry/occupation flow products plus linked pairs	Successful build; CPS families remain unscored	Preferred source for first transition study, or older-period training relation in a later graph experiment	Not authorized for scoring; consumer-specific protocol needed
R6 ACS wage microdata	Person-level ACS wage file for NAICS evaluation	Selecting + sealed judging assignment to NAICS wage panel	Candidate occupation earnings study	No transferable permission
R8 occupation descriptions	SOC/O*NET descriptions and proposed real-job description sources	Source/acquisition analysis, not economic-outcome authorization	Static text/O*NET occupation features	Public category descriptions usable subject to pinned input rule; downstream role still needs approval
O*NET 31.0	Current occupational attributes/text	Public database, CC-licensed according to O*NET release archive	Frozen reusable features	Technically available; pin exact fields/release
Public CPS BMS/IPUMS	Person-month microdata and longitudinal links	External public source, outside current project role ledger	New independently specified transition panel	Public availability does not itself create project authorization
2024 ACS 1-year PUMS	Public person microdata	External public source	New earnings experiment	Same authorization issue; 2025 PUMS not yet released at cutoff
May 2025 OEWS	Occupation employment and wage estimates	External public source	Aggregate employment-change experiment	New role required; overlapping-panel design issue

R4's completed build includes occupation area-mix and staffing-pattern outputs, but existence of those tables is not evidence that they may train this consumer. 
 R5's current occupation flows are also extremely sparse at the cell level: of thousands of occupation flow cells, only a small minority meet even moderate unweighted-count thresholds. 
 That is another reason to resist turning the current flow matrix directly into a high-capacity graph embedding before proving that simpler individual-level prediction gains exist.

R8 provides defensible SOC/ONET category-description sources and notes that ONET-SOC 2019 aligns to SOC 2018 while retaining finer occupations; it also records promising actual-job sources such as SeasonalJobs but does not confer an economic-feature role on them. 
 For this study the safest first static vectors are therefore official SOC definitions and pinned O*NET task/skill/profile fields, not employer descriptions or CPS mobility relations.

A separate blocker is that I found no connected project-repository connector beyond the File Library source exposed in this session. The shared brief was retrieved from the File Library, and the four pinned references were independently accessible through their public GitHub commit URLs. I did not assume access to unpublished branches, restricted evidence, sealed panels, or project outputs not visible at those pins. 

Feasible experiment sequence and adoption rule
Experiment sequence. The smallest defensible program is:

Protocol and data freeze. Add an occupation-economic-feature consumer section to R6 or its successor. Name exactly which CPS linked records may select models and which later periods judge them; freeze SOC/Census mappings, O*NET release 31.0, the nonoccupation covariates, transition outcome definition, weights, candidate families and adoption margin before final evaluation. R6's existing rule—that unassigned CPS families are not scored—makes this a prerequisite, not paperwork after the fact. 
Baseline-first CPS transition study. Fit no-occupation, ridge indicators, SOC hierarchy indicators, hierarchical partial pooling, cross-fitted target encoding, and CatBoost categorical references. Then compare raw ONET, PCA-compressed ONET and frozen SOC/O*NET text vectors. Run both replacement and augmentation designs under the same heads.
Cold-start and stress study. Repeat with broad-occupation holdouts, rare-occupation strata, mapping draws and later-month temporal blocks. Any category-table method receives its prespecified parent/global fallback; text/profile encoders receive only inputs that would exist for the unseen occupation.
Only if static vectors show incremental value: add supervised and multitask embeddings, using the same downstream neural architecture for the indicator/category comparator. Train them only on permitted training-fold outcomes. This experiment asks whether outcome-specific low-rank structure adds value beyond generic occupation information.
Only if transition prediction suggests relational information remains valuable: test graph/contextual representations using earlier nonoverlapping transition or staffing evidence, and judge them on later independent outcome periods. Do not let an R5-derived graph train on observations that also appear in the transition test.
The strongest reference for the first experiment should be a pair rather than a single estimator: a hierarchical partial-pooling model as the interpretable statistical benchmark, and a tuned categorical GBDT/CatBoost as the flexible downstream benchmark. Hierarchical Bayesian modeling is particularly appropriate where detailed occupational domains are sparse; BLS-related compensation work has used hierarchical Bayes precisely for detailed occupation/geography/job-characteristic domains. 
 The flexible model prevents a neural embedding from being credited merely for adding interactions unavailable to a linear reference. General tabular benchmarking supports keeping boosted trees in that role. 

Proposed adoption criterion, not an existing project rule: adopt a compact static vector only if, on the predeclared final forward-time test, it improves primary weighted loss by at least 1% relative to the best reference with a dependence-aware 95% interval excluding zero improvement, is no worse than 0.5% relative in the unseen-occupation regime, does not materially worsen probabilistic calibration, and reproduces directionally across at least one secondary time block or outcome. If it improves only after being appended to the reference, retain both rather than claiming replacement. If it merely matches the reference within the noninferiority margin, retain the simpler reference unless the vector materially reduces storage, estimation variance, or cold-start failure. If candidate selection leaves the interval spanning both useful improvement and material harm, classify the result as inconclusive, not as a weak win.

The implementation is modest for the first three steps. Polars can perform panel construction, vintage-specific mappings and fold-local preprocessing; scikit-learn or an equivalent library can cover ridge/PCA; CatBoost supplies the flexible categorical reference; PyTorch can implement matched one-hot and embedding MLPs; and PyMC/Stan-style tooling can fit hierarchical partial pooling if computational cost is acceptable. A person-level CPS experiment with roughly the scale already visible in R5 is CPU-feasible for linear/tree baselines and single-GPU-feasible for small embedding networks; those are planning estimates, not measured project runtimes. R5 itself demonstrates that its current linked-flow build is small enough to verify in seconds on the project's data pipeline, although downstream Bayesian fits may be materially heavier. 

The minimal data pipeline is conceptually:

python
Copy
# pseudocode
pairs = build_linked_cps(origin_month, destination_month)
pairs = attach_vintage_specific_occ_mapping(pairs, mapping_matrix)

for outer_fold in forward_time_and_group_splits(pairs):
    train, test = split(pairs, outer_fold)

    # fit only inside allowed training data
    mapper_draw = fit_or_select_mapping(train)
    preprocessor = fit_nonoccupation_preprocessor(train)
    representation = fit_representation(train, permitted_sources_only=True)
    head = tune_model_inner_cv(train, representation, fixed_covariate_set)

    pred = predict_distribution(test, representation, head)
    score_with_weights_mapping_draws_and_clustered_uncertainty(pred, test)
The main reading anchors are the project protocol and data findings, O*NET/SOC documentation, entity embeddings and ordered target statistics for supervised categorical representations, graph-inductive work for real cold start, and the tabular-model evidence requiring a strong flexible reference. 

bibtex
Copy
@article{guo2016entity,
  title   = {Entity Embeddings of Categorical Variables},
  author  = {Guo, Cheng and Berkhahn, Felix},
  year    = {2016},
  journal = {arXiv preprint arXiv:1604.06737}
}

@inproceedings{prokhorenkova2018catboost,
  title     = {CatBoost: Unbiased Boosting with Categorical Features},
  author    = {Prokhorenkova, Liudmila and Gusev, Gleb and Vorobev,
               Aleksandr and Dorogush, Anna Veronika and Gulin, Andrey},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2018}
}

@inproceedings{hamilton2017graphsage,
  title     = {Inductive Representation Learning on Large Graphs},
  author    = {Hamilton, William L. and Ying, Rex and Leskovec, Jure},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2017}
}

@inproceedings{grover2016node2vec,
  title     = {node2vec: Scalable Feature Learning for Networks},
  author    = {Grover, Aditya and Leskovec, Jure},
  booktitle = {Proceedings of the 22nd ACM SIGKDD International Conference
               on Knowledge Discovery and Data Mining},
  year      = {2016}
}

@inproceedings{grinsztajn2022tabular,
  title     = {Why Do Tree-Based Models Still Outperform Deep Learning
               on Typical Tabular Data?},
  author    = {Grinsztajn, Léo and Oyallon, Edouard and Varoquaux, Gaël},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2022}
}
Interpretation and decision boundary
A successful result would establish a narrow predictive proposition: under specified vintages, source roles, mappings, covariates and holdouts, a particular occupation representation improves prediction of a particular economic outcome relative to demanding categorical and hierarchical references. It would not establish that the vector captures a causal effect of occupation. Occupation is selected jointly with education, skills, employer, geography, wages, preferences and constraints; a predictive coefficient or embedding coordinate does not identify an intervention on occupation. Evidence that job tasks are associated with wages, for example, does not make an embedding-based predictive improvement a causal estimate of task returns. 

Nor would predictive usefulness validate the representation for occupational relatedness. A wage-supervised embedding can place two occupations together because they have similar conditional earnings while their tasks, knowledge, mobility pathways and career substitutability are entirely different. Conversely, an ONET skill representation can be useful for identifying plausible transitions without being the best feature for wages. Empirical work comparing ONET skill similarity and observed CPS mobility illustrates that different relationship measures can recover materially different notions of occupational proximity. 
 Relatedness therefore needs its own construct, candidate universe and independent evaluation; an economic-feature win is neither necessary nor sufficient validation.

The recommended decision is consequently conservative: authorize and run the CPS person-level transition experiment first; use hierarchical partial pooling plus a flexible categorical model as the reference; start with frozen SOC/O*NET representations; and permit the outcome to be “retain the reference.” Move to supervised, graph, or context-varying embeddings only when the simpler experiment identifies a real residual opportunity. The principal unresolved decision is not model architecture but consumer permission: at the supplied pins, the CPS and occupation-economics panels do not yet have the protocol assignment needed to turn a technically feasible study into authorized project evidence. 