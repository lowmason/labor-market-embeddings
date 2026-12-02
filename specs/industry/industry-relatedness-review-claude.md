# First-pass methodological review: the NAICS relatedness artifact (S8, S9, S10 as applied to relatedness, S11)

**Verdict (first pass, confidence medium-high):** As specified, the relatedness chain cannot support the claim it is built to support. Its judge has the right lineage, firm-level co-occurrence in the tradition of Teece et al. (1994) and Bryce and Winter (2009). But its graded gain rewards one-off links to rare industries. Its training signal shares employers with the judge through a channel that can be removed exactly. Its split and bootstrap ignore dyadic and employer dependence. And its candidate model, GraphSAGE, is being compared with references too weak to show whether the network adds anything beyond the co-location matrix it is trained on. Each of these is fixable without new permissions except one, and the fixes are cheaper than building S9. The most consequential single change is to stop scoring "peer and competitor discovery" against co-ownership. Co-ownership measures scope and complementarity, not substitution. Add a product-similarity or skill judge, or narrow the stated use.

## TL;DR

- The S8 gain $J(a,a')/J_{\bullet}(a')$ is algebraically a correct reduction of lift within an anchor, but it is an unshrunk conditional probability that gives the maximum gain of 1 to any partner with a single multi-industry employer. With 13,060 of the 19,576 published pairs at $J = 1$, this contradicts the field's own lessons (Li and Neffke 2024: transform skewed RCA, keep $\kappa \le 0.3$) and the hypergeometric standardisation of Teece et al. (1994). Replace it with a shrunk or significance-based gain, and keep the binary-relevance NDCG as a co-headline.
- The train–judge leak is real but can be removed exactly. The leak path exists only through employers with records in two or more industries, so build co-location from records of single-industry employers only, or from County Business Patterns. Also replace the anchor split with a pair-level or employer-level split: contrary to the description, it costs no data relative to the anchor split.
- S9 should not be the only candidate. Run, as deterministic arms or candidates: raw co-location lift, a truncated SVD of shifted PPMI (the matrix that negative-sampling objectives implicitly factorise; Levy and Goldberg 2014; Qiu et al. 2018), a popularity arm and tree-with-text tie-breaking. Move checkpoint selection off co-ownership onto held-out co-location edges. Retire S11.

## Positioning against the state of the art

**Judge side.** Within-firm industry co-occurrence is an established relatedness signal.\[1\] Teece, Rumelt, Dosi and Winter (1994) count firms active in both industries and standardise by a hypergeometric null: $\mu_{ij} = n_i n_j / K$, $\sigma^2_{ij} = \mu_{ij}(1 - n_i/K)\,(K - n_j)/(K - 1)$, $\tau_{ij} = (J_{ij} - \mu_{ij})/\sigma_{ij}$.\[2\]\[3\] Here $K$ is the number of multi-industry firms, in the corrected form restated by Bryce and Winter (2006 working paper, https://www2.census.gov/ces/wp/2006/CES-WP-06-31.pdf; original article https://ideas.repec.org/a/eee/jeborg/v23y1994i1p1-30.html). \[4\]

Bryce and Winter (2009, Management Science 55(9):1570–1585, https://pubsonline.informs.org/doi/10.1287/mnsc.1090.1040) built a general index from 1987 Census of Manufactures multi-unit firms at four-digit SIC.\[4\] They weighted $\tau$ by value-added shares, ran all-pairs shortest paths so that pairs never combined in a firm still get graded relatedness, and expressed the result as percentiles.\[4\] They validated it by predicting build-versus-acquire entry mode, where the raw Teece $\tau$ and a two-digit dummy were not significant (working-paper version).\[4\] Lien and Klein (2009, https://journals.sagepub.com/doi/10.1177/0149206308328505) built a survivor-based measure and compared it with SIC distance, which is S8's $A^{\mathrm{tree}}$ question in its original form.\[5\]

S8 sits in this lineage. It uses an EIN instead of a Census firm, injury filings instead of a census, and NDCG instead of a regression-based validity test.

**Other relatedness channels.**
- *Labor flows.* Neffke and Henning (2013, SMJ 34(3):297–316, https://scholar.harvard.edu/neffke/publications/skill-relatedness-and-firm-diversification) find that "firms are far more likely to diversify into industries that have ties to the firms' core activities in terms of our skill-relatedness measure than into industries… linked by value chain linkages or by classification-based relatedness."\[6\] That is the most direct published evidence on which training signal predicts within-firm co-occurrence, and it points to skills, not co-location. Neffke, Otto and Weyh (2017, JEBO 142:275–292) extend this to inter-industry labor flows.\[7\]
- *Coagglomeration.* Ellison, Glaeser and Kerr (2010, AER 100(3):1195–1213, https://www.aeaweb.org/articles?id=10.1257%2Faer.100.3.1195) find coagglomeration driven by input–output links first and labor pooling second.\[8\]\[9\] Diodato, Neffke and O'Clery (2018, JUE 106:1–26, https://discovery.ucl.ac.uk/id/eprint/10087067/) show that skill sharing now dominates for services and value chains for manufacturing.\[10\]\[11\] Co-location is therefore a mixture of channels, only some of which drive co-ownership.
- *Clusters.* Delgado, Porter and Stern (2016, JEG 16(1):1–38, https://www.nber.org/system/files/working_papers/w20375/w20375.pdf) combine co-location, input–output and occupation similarity for six-digit NAICS (2007), and score candidate cluster sets by how well they capture several linkage types at once.\[12\]\[13\]
- *Text-based peers.* Hoberg and Phillips (2016, JPE 124(5):1423–1465; data at https://hobergphillips.tuck.dartmouth.edu/) is the reference for competitor discovery.\[14\]\[15\] Its firm-pair similarity measures product substitutability, not common ownership.\[14\]
- *Product space and predictive comparison.* The principle of relatedness goes back to Hidalgo et al. (2007, Science 317:482).\[16\] The closest published analogue to S8/S9's design question is Li and Neffke (2024, Research Policy 53(3):104952, https://arxiv.org/pdf/2205.02942). \[16\]\[17\] They score 32,480 relatedness specifications by out-of-sample R² over 100 train/test splits and find "about 10% - 20% of specifications failing to outperform benchmarks that use random relatedness matrices."\[16\]

**What I could not find.** I found no published work that judges an industry-similarity embedding against co-ownership with a ranking metric. The closest validity tests are regression-based: Bryce and Winter's entry mode, Neffke and Henning's diversification, and Li and Neffke's city-industry employment. S8's design is therefore novel in metric, not in construct. That makes calibration against a known benchmark more important, not less (see C211 and C215). Evidence here is thin; this is a negative search result, not proof of absence.

**Model side.** For a 2,125-node graph with frozen text features, the relevant state of the art is not deep link prediction but the matrix-factorisation view. Skip-gram with negative sampling implicitly factorises shifted PMI (Levy and Goldberg 2014, https://proceedings.neurips.cc/paper_files/paper/2014/file/feab05aa91085b7a8012516bc3533958-Paper.pdf), and DeepWalk, LINE and node2vec are implicit factorisations with closed forms (Qiu et al. 2018, https://arxiv.org/pdf/1710.02971). \[18\]\[19\]\[20\] Linear propagation, as in SGC (Wu et al. 2019, https://arxiv.org/abs/1902.07153), "corresponds to a fixed low-pass filter followed by a linear classifier."\[21\]

Li, Shomer, Mao, Zeng, Ma, Shah, Tang and Yin (NeurIPS 2023, https://arxiv.org/html/2306.10453v3) name two link-prediction benchmarking pitfalls: "Lower than actual performance on multiple baselines" and "an unrealistic evaluation setting that uses easy negative samples." They propose HeaRT, which "samples hard negative samples via multiple heuristics." In their results, the number of "simple" methods that rank best overall rises from one under the existing setting to three under HeaRT. Menand and Seshadhri (2024, PNAS 121(8):e2312527121, https://pmc.ncbi.nlm.nih.gov/articles/PMC10895345/) find that the common wisdom on link prediction "is based on faulty measurements (based on area under the curve)." Under vertex-centric measures, "existing low-dimensional embedding methods are shown to fail in link prediction"; GraphSAGE was among the 12 methods tested, according to UCSC's release. S9's rejection of the SVD alternative goes against this evidence.

## Critique points

**C201 — S8, "Gain … reduces to $J(a,a')/J_{\bullet}(a')$."** *Finding:* the reduction is correct. NDCG is invariant to a positive multiplicative constant in all gains, and $J_{\bullet}(a)$ and $J_{\bullet\bullet}$ are constant within an anchor. But the resulting gain is the conditional share $P(a \mid a')$ with no shrinkage. Any partner $a'$ with $J_{\bullet}(a') = 1$ whose sole multi-industry employer also operates in $a$ gets gain 1, the maximum possible, since $J \le J_{\bullet}(a')$ by the panel's own refusal rule. The 13,060 pairs at $J = 1$ (66.7% of 19,576) are where this bites: the ideal DCG of many anchors will be built from the most idiosyncratic industries in the data.

*Evidence:* This is the PMI rare-event bias in a different parametrisation. Levy and Goldberg (2014) motivate shifted and positive PMI to control it.\[18\] Li and Neffke (2024, App. C.2) list among the ways "how not to" build relatedness: "don't use prevalence variables with highly skewed distributions such as the RCA, but instead transform these variables" and "don't use values of κ over 0.3."\[16\] In their generalised conditional probability $\phi = c_{ij}/(\min^{\kappa}\max^{1-\kappa})$, dividing by the partner's marginal whatever its size amounts to $\kappa = 1$ whenever the partner is the rarer industry. Teece et al. standardise by the hypergeometric SD precisely so that small-marginal pairs are not over-credited.\[4\]

*Fix:* Use as gain one of three options, in order of preference:
1. an empirical-Bayes shrunk observed/expected ratio, a Gamma–Poisson posterior mean or lower quantile in the style of DuMouchel (1999, American Statistician 53:177; link not verified in this pass);
2. the Teece $\tau$ truncated at 0;
3. the Hidalgo-style $J/\max(J_{\bullet}(a), J_{\bullet}(a'))$.

Report binary-relevance NDCG alongside, so the headline does not hinge on the gain. *Category:* fix an error. *EV:* high, because the gain decides which arm wins. *Confidence:* high on the mechanics; medium on how much it changes rankings, which depends on the real distribution of $J_{\bullet}$.

**C202 — S8, Assumption 3, "A log-lift gain would need the total $J_{\bullet\bullet}$, which the builder does not publish."** *Finding:* this conflicts with the description's own text. The builder reports "8,110 employers span two or more industries in the same year," which is $J_{\bullet\bullet}$ or its employer-year analogue. The real issue is basis: $J$ is defined "in the same filing year" and "each employer once," but the text does not say whether an employer that co-owns $a$ and $a'$ in 2023, 2024 and 2025 counts once or three times. $J$, $J_{\bullet}$ and $J_{\bullet\bullet}$ must share one basis, employers or employer-years, or the lift is mis-scaled. Separately, log-lift is not needed to exclude below-chance pairs: any of the C201 gains does that. *Category:* fix an error, of internal consistency. *EV:* medium. *Confidence:* high that the text is inconsistent; the builder may hold an unpublished distinction.

**C203 — S8, null model.** *Finding:* the implied expectation $J_{\bullet}(a)J_{\bullet}(a')/J_{\bullet\bullet}$ conditions only on industry marginals. Employers with many industries, such as staffing firms, logistics conglomerates and national chains, contribute $\binom{n_k}{2}$ pairs each, so they inflate co-occurrence among everything they touch. Support activities (warehousing, trucking, headquarters where covered) co-occur with most industries for the same reason. *Evidence:* bipartite projection methods that condition on both layers' degrees, the BiCM and related ERG nulls (Saracco et al. 2017, NJP 19:053022, https://iopscience.iop.org/article/10.1088/1367-2630/aa6b38), and hypergeometric validation with FDR control (Tumminello et al. 2011, PLoS ONE 6:e17994, https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0017994), exist to remove exactly this degree artefact.\[22\]\[23\]\[24\] *Fix:* compute gains against a BiCM expectation, or at minimum down-weight each employer's pairs by $1/(n_k - 1)$, and report the headline with the 1% most diversified employers removed. *Category:* adopt a better method. *EV:* medium-high. *Confidence:* medium.

**C204 — S8, construct, "peer and competitor discovery."** *Finding:* co-ownership within an EIN measures *scope*: complementarity, vertical integration and shared capabilities. Competitors are product-market substitutes, which Hoberg and Phillips measure from product text precisely because classification and ownership miss them.\[25\] Judging a "peer and competitor" use on co-ownership will reward an embedding for placing a trucking industry next to the manufacturer that owns its fleet. That is a correct multi-industry profile but a wrong competitor. *Fix:* either restate the use as "scope relatedness and multi-industry profiles," or add a substitution judge. TNIC firm pairs mapped to firms' NAICS codes are public; mapping them to six-digit NAICS 2022 is non-trivial and is my inference, unverified. *Category:* extend scope, or narrow the claim. *EV:* high, because it decides what the artifact may be used for. *Confidence:* high on the construct mismatch.

**C205 — S8, Assumption 6 (filing rules shape coverage), sharpened.** *Finding:* the coverage rule makes co-ownership a product of two coverage events. OSHA collects Form 300A from "all establishments with 250 or more employees in industries required to keep… records" and from "establishments with 20-249 employees listed in" Appendix A to Subpart E (OSHA ITA Data Users Guide, Jan 2025, https://www.osha.gov/sites/default/files/ITA_data_users_guide.pdf). \[26\] A pair is observable only if both establishments are covered, so pairs of two designated industries are over-represented relative to pairs involving a non-designated industry, where only 250+ establishments appear. Partially exempt industries never appear. The gain's division by $J_{\bullet}(a')$ only partly offsets this, because the coverage probability enters the numerator for the specific pair.

Three further facts from the same Guide bear on label quality:
- "OSHA does not remove data submitted by establishments that were not required to submit."\[26\]
- "If an establishment submits an inaccurate NAICS code… OSHA does not edit the data."\[26\]
- The industry text is "often one of the NAICS index titles."\[26\]

*Fix:* stratify the headline by whether the anchor and partner are designated industries, and add a diagnostic: the share of co-owned pairs at $D^{\ast} = 2$ that share an address or near-identical descriptions. Inconsistent sibling coding by one employer would mechanically credit $A^{\mathrm{tree}}$. *Category:* extend scope, as a diagnostic. *EV:* medium. *Confidence:* high on the coverage rule; medium on the size of the effect. That multi-establishment employers mis-code siblings is my inference; I found no published audit of ITA NAICS accuracy.

**C206 — S8, Assumption 2, "94.84% of single-employer pairs recur from 2023 to 2024."** *Finding:* the description rightly says this "speaks to stability, not to relevance," but it understates the point. Recurrence within the same EIN is close to tautological, since the same firm files every year. The informative reliability statistic is cross-employer replication: the probability that a pair first seen with employer X is later seen with a different employer Y, against a degree-matched null. *Fix:* compute it, and use it to choose the minimum-support rule from data instead of guessing. *Category:* fix, as unsupported inference. *EV:* medium. *Confidence:* high.

**C207 — S8, "Anchors: the part's industries with at least one relevant partner. The others are counted, not scored."** *Finding:* as defined, the unscored set is empty. $\mathcal{C}^{\mathrm{co}}_{6}$ is the set of codes with a multi-industry count, and $J_{\bullet}(a) \ge 1$ implies some $a'$ with $J(a,a') \ge 1$. Relevance is evaluated over all of $\mathcal{C}^{\mathrm{co}}_{6}$, not within the part, and the refusal rules guarantee consistency. A non-zero unscored count would reveal a definitional mismatch between $J_{\bullet}$ and the pair table. *Category:* fix an error, of internal consistency; harmless, but make it an assertion. *EV:* low. *Confidence:* high.

**C208 — S8, Q4 and Assumption 4, the split.** *Finding:* the description frames a pair-level split as costing "half the data." Count incidences instead:
- Under the anchor split, each pair contributes two row-incidences. Each part holds about $N$ of the $2N$, and the ~$N/2$ crossing pairs appear in both parts.
- Under an unordered-pair split, each part holds $N/2$ pairs × 2 incidences = $N$ incidences, with no pair shared.

The data volume is the same. The pair split trades shared pairs for shared anchors, and shared anchors are harmless when the model never trains on co-ownership. The pair split does require filtered ranking: when scoring the sealed part, remove the other part's relevant partners from the candidate list, otherwise a correct prediction is counted as a false positive. The cleanest design is employer-level: hash EINs into two halves, build $J^{\mathrm{val}}$ and $J^{\mathrm{sea}}$ from disjoint employers, and score every anchor in both. That gives independent evidence for $J \ge 2$ pairs and removes employer-level dependence between parts, at the cost of lower counts per part. *Category:* fix an error, of framing, and adopt a better method. *EV:* high, because it removes the sealed-part optimism the description concedes. *Confidence:* high on the arithmetic; medium on preferring the employer-level split over the pair-level one.

**C209 — S10 applied to S8, bootstrap over anchors.** *Finding:* anchors are not independent units. Within a part, every pair with both endpoints in the part enters two anchors' NDCG, and one diversified employer generates pairs across dozens of anchors. Resampling anchors as iid therefore understates variance. The estimand also conditions on the realised co-ownership table, so judge sampling noise, mostly from the $J = 1$ pairs, is not in the interval at all. *Evidence:* dyadic dependence makes naive cluster SEs too small (Aronow, Samii and Assenova 2015, Political Analysis 23(4):564–577, https://arxiv.org/pdf/1312.3398, building on Fafchamps and Gubert 2007 and Cameron and Miller 2014).\[27\]\[28\] Snijders and Borgatti (1999) propose node-level jackknife and bootstrap for network statistics (link not verified in this pass). *Fix:* resample employers (EINs), rebuild $J$, recompute every arm's headline, and pair across arms within replicate. This puts the actual random input of the data-generating story into the interval. Keep the anchor bootstrap as a secondary report. *Category:* fix an error. *EV:* high, because the margin test's validity depends on it. *Confidence:* medium-high.

**C210 — S9, co-location definition.** *Finding:* the county co-presence lift $|\Gamma(a) \cap \Gamma(a')|\,n_{\Gamma}/(|\Gamma(a)||\Gamma(a')|)$ treats counties as exchangeable. Large counties contain nearly every industry, so any two urban-concentrated industries get lift > 1 for reasons unrelated to each other. Presence is defined from single ITA records whose existence depends on coverage rules (C205). *Evidence:* the coagglomeration literature conditions on the spatial distribution of activity: Ellison–Glaeser-type indices compare with location proportional to aggregate employment, and Duranton and Overman (2005) use distance-based counterfactuals (link not verified in this pass). Li and Neffke (2024) report that "city-level colocation-based relatedness matrices" perform best for city outcomes, and advise intermediate aggregation over establishment-level or country-level co-occurrence.\[16\]\[17\] *Fix:* use CBSA, or commuting zones, instead of county. Use a null that conditions on unit size, either a BiCM on the area × industry presence matrix or locational correlation of location quotients as in Delgado, Porter and Stern. Better still, see C212. *Category:* adopt a better method. *EV:* medium-high. *Confidence:* medium.

**C211 — S8/S10, reference arms.** *Finding:* three references are too few and omit the most diagnostic ones:
- **Raw co-location lift** (or its PPMI) as a deterministic arm. If S9 cannot beat ranking by its own training signal, the network adds nothing.
- **Truncated SVD of shifted PPMI** of co-location, with or without tree edges. This is the matrix that the S9 objective implicitly factorises (Levy and Goldberg 2014; Qiu et al. 2018).
- **Popularity**, ranking by $J_{\bullet}(a')$ or by county count. Under the current gain this arm is penalised, which is itself diagnostic. Under binary relevance it is the standard degree baseline whose omission Li et al. (2023) list among link-prediction benchmarking pitfalls.\[29\]
- **Tree with text tie-break**: lexicographic $(-D^{\ast}, \cos)$. The tie rule credits $A^{\mathrm{tree}}$ with random tie-breaking, but a two-line deterministic improvement exists.
- **The adopted S2 encoder** (Euclidean, $d = 16$), to show what S9 adds over the system's own tree-trained text vectors.

*Category:* adopt a better method. *EV:* high, cheap and decisive. *Confidence:* high.

**C212 — S9, source of the training signal.** *Finding:* even with the leak removed, ITA presence is a thin, coverage-shaped proxy for co-location. Public alternatives exist:
- County Business Patterns publishes county × six-digit establishment counts.
- The Eckert, Fort, Schott and Yang imputed files fill suppressed employment for 1975–2016 on NAICS 2012 (https://www.fpeckert.me/cbp/). \[30\]\[31\] Their page notes that since 2017 Census "perturbs cells with small employment counts" instead of suppressing them, so post-2016 CBP needs no imputation but carries noise.\[31\]
- QCEW county × industry has suppression.

An independent source removes the shared-filer coupling entirely and replaces presence-from-one-record with establishment counts. The Census Bureau's release CB24-TPS.46 (June 26, 2025) gives the 2023 CBP "for nearly 1,000 industries, as defined by the 2017 North American Industry Classification System (NAICS)," so using it needs a NAICS 2017-to-2022 concordance, which is a cost. *Category:* adopt a better method. *EV:* high. *Confidence:* medium-high.

**C213 — S9, leak bounding (Q4).** *Finding:* the mechanical path from co-location to co-ownership runs only through employers that hold records in at least two industries, and only through their same-county establishments. *Fix, from strongest to weakest:*
1. Build co-location excluding every record of every multi-industry employer. This is an exact removal at small cost: only 8,110 employers are multi-industry, against 823,481 headline records.
2. A leave-co-owners-out lift: for each pair, recompute lift without the records of employers with $J(a,a') \ge 1$.
3. A temporal design: train on 2023 co-location and judge only on 2024–2025 co-ownership by employers absent from the 2023 area mix.
4. Placebo: score S9 against co-ownership with employer labels permuted within industry.

Report the headline under (1) as primary. *Category:* fix an error. *EV:* high. *Confidence:* high.

**C214 — S9, architecture and objective.** *Findings:*
- (a) Mean aggregation over a union of tree and co-location neighbours with no edge typing reverts to the tree wherever co-location is sparse (acknowledged). Relation-typed aggregation (Schlichtkrull et al. 2018) or separate propagation operators fix this cheaply.
- (b) Random negatives over six-digit pairs are easy and teach degree. Li et al. (2023) show that easy random negatives inflate apparent performance and change rankings among methods.\[29\]\[32\]
- (c) Positives drawn in proportion to $\ln \operatorname{lift}$ reproduce the rare-industry bias of C201 on the training side, since rare pairs have the largest lifts.
- (d) A node-wise encoder with a cosine decoder cannot express pair-specific structure. Zhang and Chen (2018, SEAL, https://arxiv.org/abs/1802.09691) and Chamberlain et al. (2023) show pairwise architectures outperform node-wise GNNs on link prediction.\[33\] Here, though, the target is a different relation from the training edges, so this matters less than (b) and (c). That is my inference.
- (e) The objective should match the judge. Weighted regression on shifted PPMI in the GloVe style, or a listwise or BPR loss over each anchor's co-location ranking, is closer to a top-10 judge than binary edge classification.

*Category:* adopt a better method. *EV:* medium. Most of the gain comes from C211 and C212 first. *Confidence:* medium.

**C215 — S9/S10, selection on co-ownership.** *Finding:* each seed keeps "the earliest epoch with the highest S8 validation headline," over a grid. So even one configuration's five-seed mean is a mean of per-seed maxima, and the validation test of Rule 2 is a screen, not a test. *Evidence:* adaptive reuse of a holdout invalidates its estimates (Dwork et al. 2015, Science 349:636–638, "The reusable holdout").\[34\] Selection-induced optimism is often comparable to differences between methods (Cawley and Talbot 2010, JMLR; link not verified in this pass). *Fix:* select epochs and configurations on held-out co-location edges, a transductive edge holdout inside the training family, and touch co-ownership validation only to choose among at most a handful of pre-registered finalists. This also removes the need for the second permission. *Category:* fix an error. *EV:* high. *Confidence:* high.

**C216 — S10 Rule 2, multiplicity across families.** *Finding:* Rule 2 requires beating the reference on *every* family, which is an intersection–union test. An IUT at level α per family controls the overall level at α (Berger 1982, Technometrics; link not verified in this pass). Dividing by $n_{\mathcal{F}}$, as in 97.5% with two families, is unnecessary and costs power. Bonferroni belongs to Rule 1's "superior on at least one." *Category:* fix an error. *EV:* medium, once a second family exists. *Confidence:* high.

**C217 — S10/S9, estimand versus deployed artifact.** *Finding:* the decision statistic averages over seeds, but S9 exports "each seed's table," while the artifact is "one embedding." If one seed is deployed, the relevant uncertainty includes seed-to-seed variance of a single table, not of the mean. *Fix:* deploy a seed ensemble (average cosine similarities across seeds) so that the tested estimand is the deployed one, or test the single deployed seed. *Category:* fix an error. *EV:* medium. *Confidence:* high.

**C218 — S10, power and the 5% relative margin.** *Finding (my computation, under stated assumptions):* $\mathcal{C}^{\mathrm{co}}_{6}$ has at most 1,012 codes, so a part has at most about 500 anchors. With paired per-anchor NDCG differences of SD ≈ 0.15, the anchor-bootstrap SE is ≈ 0.007. Against a reference headline of 0.30, $\delta^{\mathrm{rel}} = 0.015$, so passing needs an observed gain of ≈ 0.029, about 10% relative, before the employer-level variance of C209 widens it. The design is powered only for large gains, and the margin is not anchored to any use. *Fix:* express the margin in use units, such as expected relevant partners in the top 10 per anchor, or as a fraction of headroom to a noise ceiling (see S10-Q2). *Category:* adopt a better method. *EV:* medium. *Confidence:* medium, since the SD is assumed.

**C219 — S8, candidate restriction and coverage of deployment.** *Finding:* candidates are restricted to codes with a multi-industry count, and anchors to the same set. The artifact is deployed on all 1,012 six-digit codes and on levels 2–5, while the judged population is a coverage-selected subset dominated by designated industries. That is defensible for scoring but not for the adoption claim. *Fix:* report judged coverage by sector next to the headline, and say explicitly that the claim does not cover non-designated industries. *Category:* extend scope, as reporting. *EV:* low-medium. *Confidence:* high.

**C220 — S11.** *Finding:* retire it. Hyperbolic graph convolution (Chami et al. 2019) earns its keep on graphs of low δ-hyperbolicity. The relatedness graph that matters, co-location plus co-ownership, is not tree-like, every adopted or reference arm is flat, and the stage cannot compose as configured. The only reusable part is message-passing machinery, which any library provides. *Category:* scope reduction. *EV:* low, but it removes maintenance. *Confidence:* high.

## Improvements ranked by expected value

1. **Remove the train–judge leak exactly** by building co-location without multi-industry employers' records (C213). Fix an error. Cheap, and decisive for any held-out claim.
2. **Add the diagnostic reference arms**: raw co-location lift, PPMI-SVD, popularity, tree with text tie-break, and the S2 encoder (C211). Adopt a better method. Without them a GraphSAGE win is uninterpretable.
3. **Replace the gain** with a shrunk observed/expected ratio or truncated $\tau$, and co-report binary NDCG (C201, C202, C203). Fix an error.
4. **Move selection to held-out co-location edges** (C215). Fix an error. This also dissolves one of the three outstanding permissions.
5. **Split by employer or by unordered pair with filtered ranking** (C208). Fix an error and adopt a better method.
6. **Resample employers in the bootstrap** (C209). Fix an error.
7. **Swap ITA presence for CBP at CBSA level with a size-conditioned null** (C210, C212). Adopt a better method.
8. **Add a substitution or skill judge**, or narrow the stated use (C204). Extend scope.
9. **Compute a noise ceiling and cross-employer replication** (C206; S10-Q2). Extend scope.
10. **Align S9's objective and negatives with the judge** (C214), **deploy a seed ensemble** (C217), **use the IUT level** (C216), and **retire S11** (C220).

## Direct answers to the open questions

**S8-Q1. Credible judge?** Credible for scope relatedness and multi-industry profiles, not for competitor discovery. Same-EIN co-occurrence is a weak version of the Teece and Bryce–Winter construct: the EIN is not the firm, coverage is industry-selected, and codes are unvalidated. It is still the right *kind* of evidence for "which industries one owner runs together." Against published measures, it is closest to survivor relatedness. Coagglomeration mixes input–output, labor and natural-advantage channels (Ellison, Glaeser and Kerr 2010; Diodato et al. 2018).\[10\]\[35\] Labor-flow skill relatedness is the measure Neffke and Henning (2013) found to predict diversification better than value-chain or classification links.\[6\] Input–output captures vertical links only. If one external judge could be added, a staffing-pattern (occupation) similarity is the best-supported proxy for what drives co-ownership. According to the BLS OEWS Handbook of Methods, OEWS has used 2022 NAICS since May 2022 and publishes national industry-specific data "to the 4-digit NAICS level of detail for most industries," with "5- and 6-digit NAICS level… available for selected industries only." A six-digit judge from OEWS would therefore be partial.

**S8-Q2. Relevance at one co-owner, gain $J/J_{\bullet}(a')$?** No. Keep binary relevance at $J \ge 1$ for the AUC report only. For the graded headline, use significance or shrinkage: a hypergeometric or BiCM p-value with FDR (Tumminello et al. 2011; Saracco et al. 2017), truncated $\tau$, or an empirical-Bayes observed/expected ratio.\[23\] Choose the minimum-support rule from the cross-employer replication rate (C206), not a priori.

**S8-Q3. NDCG@10 per anchor?** Keep a vertex-centric top-k headline. Menand and Seshadhri (2024) argue precisely for vertex-centric over global AUC-type metrics in sparse link prediction.\[36\]\[37\] But with many anchors holding only 1–3 partners, NDCG@10 behaves like reciprocal rank and is high-variance. Co-report per-anchor AUC (already present), binary NDCG@10, and Spearman correlation of similarity with shrunk lift over co-owned pairs. Decide on one statistic, but adopt only if the others do not reverse.

**S8-Q4. Mirror pairs?** Not acceptable as the sealed design, and the stated cost of fixing them is wrong. A pair-level split with filtered ranking costs no incidences relative to the anchor split, and an employer-level split is better still (C208).

**S9-Q1. GraphSAGE sound? Linear baseline?** Sound but unproven, and probably dominated at this scale. Run the PPMI-SVD and raw-lift arms, deterministic and cheap. "Twice the model work" overstates their cost, and the matrix-factorisation literature predicts they are hard to beat (Levy and Goldberg 2014; Qiu et al. 2018).\[38\] If GraphSAGE is kept, type the edges and test SGC-style linear propagation (Wu et al. 2019) as its ablation.\[21\]

**S9-Q2. Objective?** Not binary link prediction with random negatives. Prefer weighted regression on shifted PPMI, or a per-anchor listwise or BPR loss over co-location neighbours, with degree-matched or heuristic-hard negatives (Li et al. 2023).\[39\]

**S9-Q3. Co-location when cells hold one record?** Do not define it from ITA cells. Use CBP establishment counts at CBSA or commuting-zone level, with a null that conditions on area size. If ITA must be used, aggregate to CBSA and require presence across at least two of the years 2023–2025 to suppress one-record noise.

**S9-Q4. Bounding the leak?** Exclude all multi-industry employers' records from co-location (exact). Report the leave-co-owners-out lift and a temporal split as sensitivity checks, and a permutation placebo (C213).

**S10-Q1 (relatedness). Two-stage bootstrap?** Adequate in form, since the references are deterministic and the candidate's seed stage only adds its own seed spread. It is wrong in resampling unit: resample employers and rebuild $J$ (C209). With five seeds, use the seed ensemble as the tested object (C217) instead of a percentile bootstrap over five values. Paired-seed designs are irrelevant here because the references have no seeds.

**S10-Q2. Margins?** Set them from the use and from the judge's reliability, not as 5% of a statistic. Compute a noise ceiling: NDCG@10 of 2023 shrunk co-ownership lift, used as an arm, against 2024–2025 co-ownership from different employers. Set $\delta$ as a fraction of the headroom between the best reference and that ceiling, or in units of relevant partners in the top 10.

**S10-Q3. Removing selection bias short of a third split?** Select on the training family's own held-out edges (C215), cross-fit any residual co-ownership selection over folds of validation anchors (nested, per Cawley and Talbot 2010), and cap the number of finalists read on co-ownership. The single sealed read remains the only unbiased estimate.

**S10-Q4. One rule?** For relatedness, keep Rule 2's "beat by a margin." A new artifact should beat cheap deterministic references materially. Implement multi-family adoption as an IUT at α per family (C216). The economic rule is outside this review's scope.

**S10-Q5 (relatedness analogue). Right uncertainty?** No. The interval reflects anchor resampling only. It conditions on the realised co-ownership and co-location tables and covers only coverage-selected codes. Employer resampling and coverage reporting (C209, C219) close most of the gap.

**S11-Q1. Retire?** Yes (C220).

**Top-Q1 (relatedness). Split and judge?** A separate relatedness artifact is sound, because relatedness is observed relation structure that the tree does not encode. The judge suits scope relatedness and is wrong for competitor discovery (C204). What is lost by separating artifacts is the chance to borrow relatedness in the economic regressors, which an ex-post test can recover. Should the relatedness embedding compete as an economic candidate (the Top-Q4 aside)? Only by design amendment: it reads ITA-derived data, which the economic provenance rule forbids.

**Top-Q2 (relatedness). Independence conditions?**
1. Training features independent of judge labels given true relatedness. This is violated through shared employers and repaired by C213 or C212.
2. Judge units independent across anchors. This is violated through dyads and employers and repaired by C208 and C209.
3. Arm similarities independent of how filers chose labels. This is plausibly violated for the text arms and the tree arm, because filers often pick NAICS index titles (OSHA Users Guide).\[26\] Check it with the address and description diagnostic of C205.

**Top-Q5. Sound design? Comparators?** Not yet. With C201, C208, C209, C211, C213 and C215 it becomes sound. Benchmark against Delgado–Porter–Stern cluster co-membership (six-digit NAICS 2007, public), BEA input–output coefficients (public, BEA detail industries), Hoberg–Phillips TNIC aggregated to NAICS (public firm-level), and an occupation-similarity matrix.\[12\]\[40\] Compustat segments and SDC M&A pairs are proprietary. LEHD job-to-job flows are not usable at six digits: the production J2J files use NAICS sector (two-digit) detail, and a May 2024 Census story describes only an "experimental research release of job flow counts across industries… down to a more detailed subsector level (3-digit NAICS)." TRI parent companies are public but cover mostly the same manufacturing and extractive industries ITA over-represents.

**Top-Q6 (relatedness). Coherent margins?** Five percent relative is coherent only as a convention, and its meaning differs across MRR, MSE and NDCG. For relatedness, use the noise-ceiling headroom or top-10 partner units (S10-Q2).

**Top-Q7 (relatedness). Most decision-changing evidence?** In order:
1. The headline under leak-free co-location (C213).
2. The raw-lift and PPMI-SVD arms (C211).
3. An independent judge (occupation similarity or TNIC).
4. The noise ceiling.

Any one of these could reverse an S9 adoption.

## Checked and found sound

- The gain reduction is algebraically correct, as is the McSherry–Najork expected-DCG tie rule (a tied group's mean gain times the summed discounts over ranks $s$ to $\min(e, 10)$).
- Rule 2's one-sided 2.5% level is correct at $n = 1$.
- The refusals (mirror consistency, $J \le J_{\bullet}$) are correct.
- The centred-cosine arm is a good guard against anisotropy in the mean-pooled vectors.
- Separate reporting for anchors with no co-location edge is useful.
- The logging and seal discipline is sound.
- The description assesses its own limitations 3, 5, 6 and 7 correctly in kind. Limitation 4's remedy cost is mis-assessed (C208), and limitation 6 understates the case for the linear candidate (C211).

## Caveats

All positions are first-pass. Confidence is lowest where real-data magnitudes are unknown: the distribution of $J_{\bullet}$, the anchor count and per-anchor SDs. Several classical citations (DuMouchel 1999; Berger 1982; Snijders and Borgatti 1999; Cawley and Talbot 2010; Duranton and Overman 2005; Schlichtkrull et al. 2018; Chami et al. 2019) are given from domain knowledge without a link verified in this pass. The ITA coverage rules and data-quality statements are quoted from OSHA's own guide. Claims about mis-coding by multi-establishment employers are my inference, not documented findings.

## Sources

1. [Which will be your firm’s next technology? Comparison between machine learning](https://arxiv.org/pdf/2110.02004)
2. [Diversification –](https://opus4.kobv.de/opus4-whu/frontdoor/deliver/index/docId/635/file/WHU-FP_114.pdf)
3. [(PDF) Richard Rumelt Biography](https://www.researchgate.net/publication/303894247_Richard_Rumelt_Biography)
4. <https://www2.census.gov/ces/wp/2006/CES-WP-06-31.pdf>
5. [Using Competition to Measure Relatedness - Lasse B. Lien, Peter G. Klein, 2009](https://journals.sagepub.com/doi/10.1177/0149206308328505)
6. [Skill relatedness and firm diversification](https://scholar.harvard.edu/neffke/publications/skill-relatedness-and-firm-diversification)
7. [Frank Neffke - Google Scholar](https://scholar.google.com/citations?user=o6v9PmUAAAAJ&hl=it)
8. [What Causes Industry Agglomeration? Evidence from Coagglomeration Patterns by Glenn Ellison, Edward L. Glaeser, William R. Kerr :: SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=986918)
9. [What Causes Industry Agglomeration? Evidence from Coagglomeration Patterns - American Economic Association](https://www.aeaweb.org/articles?id=10.1257%2Faer.100.3.1195)
10. [Why do industries coagglomerate? How Marshallian externalities differ by industry and have evolved over time - UCL Discovery](https://discovery.ucl.ac.uk/id/eprint/10087067/)
11. [EconPapers: Why do industries coagglomerate? How Marshallian externalities differ by industry and have evolved over time](https://econpapers.repec.org/RePEc:eee:juecon:v:106:y:2018:i:c:p:1-26)
12. [Defining clusters of related industries](https://ideas.repec.org/a/oup/jecgeo/v16y2016i1p1-38..html)
13. [NBER WORKING PAPER SERIES DEFINING CLUSTERS OF RELATED INDUSTRIES](https://www.nber.org/system/files/working_papers/w20375/w20375.pdf)
14. [Hoberg and Phillips Data Library](http://hobergphillips.tuck.dartmouth.edu/)
15. [Hoberg and Phillips Data Library](https://hobergphillips.tuck.dartmouth.edu/tnic_advanced.html)
16. [Evaluating the principle of relatedness: Estimation, drivers and implications](https://arxiv.org/pdf/2205.02942)
17. [Evaluating the principle of relatedness: Estimation, drivers and implications for policy - ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0048733324000015)
18. [\[PDF\] Neural Word Embedding as Implicit Matrix Factorization](https://www.semanticscholar.org/paper/Neural-Word-Embedding-as-Implicit-Matrix-Levy-Goldberg/f4c018bcc8ea707b83247866bdc8ccb87cd9f5da)
19. [Word Embeddings as Statistical Estimators](https://arxiv.org/pdf/2301.06710)
20. [Network Embedding as Matrix Factorization: Unifying DeepWalk, LINE, PTE, and](https://arxiv.org/pdf/1710.02971v1)
21. [Simplifying Graph Convolutional Networks](https://arxiv.org/abs/1902.07153)
22. [Statistically Validated Networks in Bipartite Complex Systems](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0017994)
23. [Inferring monopartite projections of bipartite networks: an entropy-based approach - ADS](https://ui.adsabs.harvard.edu/abs/2017NJPh...19e3022S/abstract)
24. [Inferring monopartite projections of bipartite networks](https://iris.imtlucca.it/retrieve/handle/20.500.11771/6928/4024/Saracco_2017_New_J._Phys._19_053022.pdf)
25. [Using Computational Linguistics to Identify Competitors and Competitive Interactions](https://www.nber.org/reporter/2022number4/using-computational-linguistics-identify-competitors-and-competitive-interactions)
26. [Injury Tracking Application (ITA) Data Users Guide](https://www.osha.gov/sites/default/files/ITA_data_users_guide.pdf)
27. [Cluster-Robust Variance Estimation for Dyadic Data Peter M. Aronow, Cyrus Samii](https://arxiv.org/pdf/1312.3398)
28. [Dyadic Clustering in International Relations](https://www.cambridge.org/core/journals/political-analysis/article/dyadic-clustering-in-international-relations/521F1378ED4F8411B2A4AB0E8FA172A0)
29. [(PDF) Evaluating Graph Neural Networks for Link Prediction: Current Pitfalls and New Benchmarking](https://www.researchgate.net/publication/371728278_Evaluating_Graph_Neural_Networks_for_Link_Prediction_Current_Pitfalls_and_New_Benchmarking)
30. [Citations of Imputing Missing Values in the US Census Bureau's County Business Patterns](https://ideas.repec.org/r/nbr/nberwo/26632.html)
31. [County Business Patterns Database](https://www.fpeckert.me/cbp/)
32. [Evaluating Graph Neural Networks for Link Prediction: Current Pitfalls and New Benchmarking](https://arxiv.org/html/2306.10453v3)
33. [Link Prediction Based on Graph Neural Networks](https://arxiv.org/abs/1802.09691)
34. [\[PDF\] The reusable holdout: Preserving validity in adaptive data analysis](https://www.semanticscholar.org/paper/The-reusable-holdout:-Preserving-validity-in-data-Dwork-Feldman/edf27bb5272ea6fe244deb3bbc8da0429bfe3ac5)
35. [What Causes Industry Agglomeration? Evidence from Coagglomeration Patterns](https://www.researchgate.net/publication/5092413_What_Causes_Industry_Agglomeration_Evidence_from_Coagglomeration_Patterns)
36. [Embedding learning on multiplex networks for link prediction](https://link.springer.com/article/10.1007/s10462-026-11656-w)
37. [Causal lifting and link prediction](https://par.nsf.gov/biblio/10492285-causal-lifting-link-prediction)
38. [On the Dimensionality of Word Embedding](https://arxiv.org/pdf/1812.04224)
39. [\[PDF\] Evaluating Graph Neural Networks for Link Prediction: Current Pitfalls and New Benchmarking](https://www.semanticscholar.org/paper/Evaluating-Graph-Neural-Networks-for-Link-Current-Li-Shomer/f442378ead6282024cf5b9046daa10422fe9fc5f)
40. [Text-based Network Industry Classifications (TNIC) data](https://hobergphillips.tuck.dartmouth.edu/tnic_basedata.html)
