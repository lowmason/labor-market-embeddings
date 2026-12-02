# First-pass methodological review: the NAICS economic-coordinates artifact (S6, S7, S10)

**Verdict (first pass, confidence: high on direction, medium on magnitudes).** The negative is real but tells you little. The seen-regime loss is close to tautological. With one fit year, the ancestor-indicator reference is in effect a hierarchically shrunk version of each code's own lagged growth: 522 five-digit nodes have a single child, so the level-5 column identifies the code. No 8- to 32-dimensional linear coordinate can carry code-specific persistence, so "replace the indicators" was bound to fail there. The held-out regime is the only one where coordinates could add information. There the test was a statistical tie with little power. Your shared ridge penalty is not what produced the negative; if anything it works against the high-dimensional reference. What does undermine the test as evidence about "economic coordinates" is the design: replacement only, no persistence or naive benchmark, two transitions with uncertainty taken only over four-digit groups, and a composite rule whose seen-regime non-inferiority leg amounts to requiring a gain of about 3.5 margins. A later round should keep the indicators, test coordinates beside them under block-specific penalties, add lagged growth and year effects, lengthen the panel by back-casting through the NAICS 2017→2022 crosswalk, and move the judge to uses where dense codes have a structural advantage: suppressed sub-national cells, rare cells and cold-start codes.

## TL;DR

- The negative is substantive for *replacing* indicators in the seen regime, but only because that regime rewards code-specific persistence, which low-dimensional coordinates cannot encode. Arithmetically, the seen-regime non-inferiority test required a candidate to beat the reference by about 17% of its MSE. It says nothing about coordinates as complements or as priors.
- The design gap that matters most is not the shared penalty. It is the missing time dimension: two transitions, no lagged-growth or year-effect benchmark, and a bootstrap over four-digit groups that conditions on the two years observed. Back-casting QCEW through BLS's NAICS 2017→2022 change file would give a panel long enough for inference across years.
- Round two: indicators plus coordinates in a multi-penalty or hierarchical model with level-specific variances, coordinates entering as a prior covariance (tree kernel plus text kernel), supervised reductions fitted within folds, and judges where dense codes have a structural edge (suppressed QCEW county-by-industry cells, rare or new codes). Drop the tree-scaling candidate: its correct version is the principal components of the reference's own design matrix.

## Positioning against the state of the art

**There is little direct precedent for the question.** The finance literature evaluates *alternative groupings*, not low-dimensional coordinates for a fixed official code. Bhojraj, Lee and Oler (2003) compare SIC, NAICS, GICS and Fama–French, finding that GICS is "significantly better at explaining stock return co-movements, as well as cross-sectional variations in valuation-multiples, forecasted and realized growth rates", while "the other three methods differ little from each other".\[1\] The metric there is the explanatory power of industry-peer means, which is an in-sample grouping test. Hoberg and Phillips (2016, JPE 124(5)) build firm-level, time-varying text-based network industries from 10-K product descriptions. Their data library now also distributes Doc2Vec-embedding classifications (Hoberg and Phillips 2025, JF).\[2\] In both cases the unit is the firm and the text is firm-written. Neither replaces a code's indicators with a code-level vector learned from the codebook's own text. Your design is closer to two other literatures, and neither has been engaged.

1. **High-cardinality categorical encoding.** Pargent et al. (2022, Computational Statistics) benchmark encoders on 24 datasets with five learners and report that GLMM encoding with 5-fold CV "ranked first place for all ML algorithms except SVM"; for LASSO, the learner closest to ridge, "the indicator encoders achieved the next best ranking". Ridge on ancestor indicators is a close cousin of hierarchical GLMM encoding. Cerda and Varoquaux (2020/2022, IEEE TKDE) show min-hash and Gamma–Poisson string encoders beat one-hot for *dirty* high-cardinality categories, and offer as "a possible rule" to apply min-hash or Gamma–Poisson encoders "for string categorical columns with a cardinality above 30". Grinsztajn et al. (2023, arXiv:2312.09634) find that "for dirty categories, pretrained language models bring little-to-no benefit compared to simpler string models", and that any language-model advantage depends on how diverse the string entries are.\[3\]\[4\] Read together, dense or text encodings win when categories are unseen, rare or noisily written. They do not win when every category is clean, known and already given a shrunk effect. Your seen regime is the second case, so the result matches the literature.
2. **Hierarchical shrinkage and phylogenetic comparative methods.** Ridge on ancestor indicators is a Gaussian random-effects model whose implied covariance between industry effects is proportional to shared path length. That is the tree covariance used in phylogenetic GLS. Freckleton, Cooper and Jetz (2011, Am. Nat. 178:E10–E17) find that GLS "more efficient at estimating model parameters" with "lower Type I error rates" than phylogenetic eigenvector regression (PVR).\[5\] Your reference is the GLS analogue and your tree candidate is the PVR analogue (C104). The ranking you observed is the one that literature predicts.

**What is ignored.** You compare encodings without the standard forecasting benchmarks of persistence, trend and year effects. BLS judges its own industry projections against exactly such a naive model: least squares on the 10 years of industry employment before the base year (BLS, *Methods of Projections Evaluation*); even so, in the 2014–24 evaluation the naive model matched or beat BLS in utilities, educational services, leisure and hospitality, and federal government (BLS, *Industry Projections Evaluation: 2014–24*). You also omit multi-penalty and empirical-Bayes ridge (van de Wiel et al. 2016, Stat. Med. 35:368–381), tree-structured penalties (Kim and Xing 2010, ICML), supervised reductions (Bair et al. 2006, JASA 101:119–137),\[6\] nested-model forecast tests (Clark and West 2007, J. Econometrics 138:291–311), and inference with few time clusters (Ibragimov and Müller 2010, JBES 28:453–468).\[7\]

## Critique points

**C101 — S6 seen regime, S7 "every candidate is worse … by 10.3% to 16.0%".**
*Finding.* The seen regime measures code-level persistence of growth, not the value of a representation. Fitting on 2022→2023 rows and scoring 2023→2024 rows means the indicator coefficients are shrunk estimates of each node's 2022→2023 growth deviation. The reference therefore predicts "last year's growth, pooled up the tree". For the 522 single-child five-digit nodes, the level-5 column is a one-hot for the code itself. A d ≤ 32 linear map from text cannot reproduce about 777 idiosyncratic lagged deviations, so a 10–16% loss is the expected price of discarding persistence.
*Evidence.* Detailed-industry employment changes are largely permanent. In about 450 four-digit SIC manufacturing industries over 1973–93, between-industry job-creation persistence is 68.2% at one year and 50.1% at two; destruction persistence is 82.3% and 74.0% (Haltiwanger and Schuh 1999, Boston Fed NEER). The authors conclude that "employment changes in detailed industries, like employment changes in plants, tend to be primarily permanent".\[8\] I found no published year-to-year autocorrelation of 4–6-digit growth rates; that number needs computing from QCEW (evidence thin, my inference).
*Category.* Fix an error (estimand mismatch: the panel credits persistence to whichever arm can encode identity).
*Expected value.* High: it changes how the headline negative should be read.
*Confidence.* High.

**C102 — S6 comparators.**
*Finding.* No naive or persistence benchmark appears: no lagged growth, no code trend, no sector-by-year effect, no current size. Without them, nothing shows whether *any* industry encoding adds information beyond persistence. In growth mode the two covariates (log establishments and log wages, both levels) are nearly irrelevant to growth, so "covariates plus X" is in effect "X alone".
*Evidence.* BLS's own standard is to compare projections with a naive trend model. In the 2014–24 evaluation the BLS model's absolute percent error for total nonagricultural wage and salary employment was 6.0% against 13.0% for the naive model (BLS, *Industry Projections Evaluation: 2014–24*).\[9\] Your reference RMSE of about 5.6 log points has no benchmark to be read against.
*Category.* Fix an error.
*Expected value.* High: lagged growth is likely to absorb most of the seen-regime gap between indicators and coordinates (my inference), which would reframe the decision.
*Confidence.* High that it is missing; medium on how large the effect would be.

**C103 — S6 "short window", S10 estimand and assumption 1.**
*Finding.* The S10 estimand is an expectation over seeds and units "drawn from a population like those in the panel". But the 980 codes are the population, and the downstream use is these same codes in future years. The relevant randomness is therefore across years, and with two validation transitions it cannot be estimated. The group bootstrap gives uncertainty conditional on 2022→2023 and 2023→2024. It is correct for "on these transitions" and silent on "on the next transition". Inference with T = 2 time clusters (Ibragimov and Müller 2010: estimate per cluster, then a t-test across q clusters) gives a t with 1 degree of freedom, which is useless.\[10\]
*Evidence.* Bates, Hastie and Tibshirani (2023, JASA) show that cross-validation estimates the average error of models fitted on other training sets from the same population, not the error of the model at hand, and that naive CV intervals can cover "far below the desired level".\[11\] With years as the dominant unobserved draw, the problem is worse here. Remedy: QCEW has used NAICS 2022 since the first quarter of 2022, while "data from 2017–2021 are classified under the NAICS 2017 system".\[12\]\[13\] BLS publishes a "BLS NAICS 2022 Changes" file linking the two vintages and a QCEW 2022 revision table with employment levels for each affected industry. Back-casting is therefore feasible: exact for one-to-one and consolidated codes, employment-weighted for the seven six-digit splits, which affect about 92,500 establishments and 1.1 million jobs on 2019 annual averages (BLS, *QCEW Introduces NAICS 2022 Industry Coding*). That gives 15–20 or more transitions, rolling-origin evaluation, and Fama–MacBeth-style or Ibragimov–Müller inference across years.
*Category.* Fix an error (wrong uncertainty for the stated use) plus extend scope (data).
*Expected value.* High: it is the only route to a conclusion that generalizes over time.
*Confidence.* High.

**C104 — S7 tree candidate, the classical-scaling formula and limitation 2.**
*Finding.* The mathematics is mis-specified, and the corrected version collapses onto the reference. A tree metric has negative type 1, so √D* embeds isometrically in Euclidean space while D* itself does not (D* fails negative type p > 1 once the tree is large enough). Classical scaling should therefore double-centre D*, not D*∘D*. The matrix −½ J D* J is positive semidefinite, with no negative eigenvalues. For a rooted tree with unit edges the √-embedding is explicit: D*(c, c′) is the number of edges in the symmetric difference of the two root paths, which equals ‖a_c − a_c′‖², where a_c is the 0/1 vector of edges on c's root path. That vector is the ancestor-indicator row, plus the code's own edge. So −½ J D* J = J A Aᵀ J, and the correct tree candidate is the top-d principal components of the (centred, unstandardized) ancestor-indicator design. In other words it is principal-components regression on the reference's own columns. It cannot beat ridge on those columns in the seen regime, and in the held-out regime its deep components are fitted on columns that are empty there. The 424 negative eigenvalues and the near-ties at d = 16 and 32 (gaps of 0.84% and 0.62%) are artefacts of squaring. The 1e-6 relative-gap guard only catches exact ties, not near-arbitrary truncation.
*Evidence.* Aksoy et al. ("Some results on metric trees", arXiv:1007.2207): "any metric tree has negative type 1", and trees fail negative type p > 1 for large n.\[14\] Layer and Rhodes (arXiv:1605.01039): a square-root transformation of tree distances gives an exact Euclidean embedding.\[15\] In the PVR literature, Freckleton et al. (2011) and Rohlf (2001; reported via Adams and Nason 2018, Evolution) note that eigenvector selection is arbitrary and that using all eigenvectors reproduces the ungrouped fit.\[16\]\[17\]
*Category.* Fix an error (mathematics), then drop or replace the candidate. If a tree basis is wanted, use a multiscale Haar-like basis on the tree (Gavish, Nadler and Coifman 2010, ICML), which is sparse and tied to levels.\[18\]\[19\]
*Expected value.* Medium: it does not change the decision, but it removes a candidate that could not inform it and corrects the stated mathematics.
*Confidence.* High.

**C105 — S6 ridge, limitation 4 "one penalty for all columns" (S6-Q4, S7-Q1).**
*Finding.* After standardization, an indicator with prevalence p is penalized on the raw scale by κ·p(1−p)·β². The implied prior variance of a node effect therefore scales roughly with 1/prevalence. Rare deep nodes (single-child five-digit codes, p ≈ 1/777) get a prior SD about six times that of a typical sector (p ≈ 1/20). That is an accident of standardization, not an estimated variance component. On the stated worry, the single κ is tuned separately for each representation. For the reference it is pulled toward the value suited to about 900 indicator columns, which also shrinks the two covariates. For a 16-column candidate it is not. So the shared penalty, if it biases anything, biases *against* the reference (my inference; the covariates matter little for growth anyway, see C102). The negative is not an artifact of this choice.
*Evidence.* Multi-penalty ridge with group-specific penalties estimated by empirical Bayes improves prediction over ordinary ridge (van de Wiel et al. 2016).\[7\] Tree-structured group penalties (Kim and Xing 2010) are the sparse analogue.\[20\]\[21\]
*Category.* Adopt a better method: unpenalized covariates, one penalty per block or per tree level, estimated by marginal likelihood or REML rather than by grid search.
*Expected value.* Medium.
*Confidence.* Medium on direction, high that the implied prior is uncontrolled.

**C106 — S6-Q4, the reference itself.**
*Finding.* The classical bar is partial pooling with one variance per level (Gelman and Hill 2007), equivalently a Gaussian process over the taxonomy with kernel K_tree = Σ_l σ_l² 1[anc_l(c) = anc_l(c′)]. Your reference is this model with the σ_l² fixed implicitly by prevalence (C105). A properly estimated multilevel reference will probably be *stronger*, especially in the held-out regime, where it shrinks level-4 and level-5 effects toward their level-3 parent instead of treating them as absent. A later round must therefore expect a harder bar, not an easier one. Hierarchical forecast reconciliation (Hyndman et al. 2011; Wickramasuriya et al. 2019) is relevant only if the target becomes the full hierarchy of levels 2–6 with coherence; for six-digit-only scoring it is secondary. I did not verify these two papers in this pass.
*Category.* Adopt a better method (stronger reference).
*Expected value.* Medium–high: without it, any future "win" by coordinates may only reflect a mis-tuned reference.
*Confidence.* High.

**C107 — S6 limitation 9 "replacement, not complement" (S7-Q2, Top-Q4).**
*Finding.* Replacement is the wrong primary contest. In every applied setting I found where dense industry information pays off, it adds to known structure; it does not stand in for it. The natural model is y = w′β + (tree effects) + (text effects): ridge or GP with kernel K = K_tree + τ·K_text, where K_text = Z′Z′ᵀ, and τ is estimated. τ̂ = 0 is a clean, interpretable negative, and τ̂ > 0 with better held-out error is a positive that replacement can never show. Comparisons of this kind are nested, so the reference is expected to win in finite samples under the null. Use the Clark–West adjustment, not the raw MSE difference.
*Evidence.* Clark and West (2007): under the null, "the MSPE of the parsimonious model should be *smaller* than that of the alternative"; they adjust for this and recommend normal critical values.\[22\]
*Category.* Extend scope plus adopt a better method.
*Expected value.* High.
*Confidence.* High.

**C108 — S10 Rule 1 and the economic margins (S10-Q2, Top-Q6).**
*Finding.* (a) In the seen regime the non-inferiority leg is operationally a superiority test. Take frozen text at d = 8: Δ = −0.000488 with 95% lower bound −0.00121, a lower half-width of about 0.00072, or about 4.5δ. To clear −δ = −0.000159, the point estimate would need to be about +0.00056, roughly +3.5δ, or about 17.6% *better* than the reference. The 5% "tolerance" never operated. (b) The intersection–union logic of "non-inferior everywhere and superior somewhere" is sound (Röhmel et al. 2006; Tamhane and Logan 2004; Logan and Tamhane 2008), but the error statement is not quite right.\[23\]\[24\] Superiority tests only the lower bound at 0.025/n, so the familywise directional error is at most 2.5% one-sided, not "5% per superiority family". (c) 5% of an MSE is not anchored to the effect being preserved. MSE includes irreducible idiosyncratic noise and, in the seen regime, the squared common-shock bias (the intercept is the 2022→2023 mean). A margin defined as a fraction of the MSE gets looser the noisier the outcome.
*Recommendation.* Use a retention margin, as in active-control non-inferiority practice. Let G = MSE(covariates only) − MSE(reference), the information value of industry. Require the candidate to retain at least a fraction r of G (for example r = 0.8), declared in advance. That margin is in the units of what is being replaced, and it scales with the signal, not the noise. G was computed in your margin read and is not reported. (The FDA non-inferiority guidance M1/M2 logic is the template; I did not re-verify the guidance text in this pass.)
*Category.* Fix an error (power and error statement) plus adopt a better method (margin).
*Expected value.* Medium–high.
*Confidence.* High on the arithmetic, medium on the specific r.

**C109 — S6 held-out regime, limitation 3, and the S10 held-out results.**
*Finding.* (a) Power. The best gain (frozen text, d = 32: Δ = +0.000117, 3.6%) has a 97.5% interval [−0.000044, +0.000295]. Superiority would have needed Δ ≳ 0.00016, about 5% of MSE. True gains of 3–4% are detected with well under even odds (my inference from the interval half-widths). The held-out "tie" is a non-result, not evidence of no effect. (b) The stated mechanism in limitation 3 is wrong. With no year terms and an intercept equal to the pooled 2022/2023 mean, the model cannot "learn common year shocks" from same-year rows. What leaks is *sector-by-year* structure: level-2 and level-3 indicators, and any coordinate that encodes sector, are fitted on other groups' rows of the very years being scored. That leak is shared by all arms, so it inflates absolute accuracy more than it biases the comparison. (c) In this regime the reference is only sector plus three-digit ridge. Text coordinates matching or slightly beating it suggests text carries within-three-digit information. That is the hypothesis worth testing with power (C103, C107).
*Category.* Fix an error (limitation mis-assessed) plus extend scope (power).
*Expected value.* Medium.
*Confidence.* Medium–high.

**C110 — S6 seen-regime tuning.**
*Finding.* The seen penalty is tuned on other folds' 2023→2024 rows: the scoring year's cross-section. A real forecaster would not have these. The roughly 900-column reference is far more sensitive to κ than a 16-column model, so this quasi-oracle tuning favours the reference. It is the one design feature I found that biases *toward* indicators (my inference; the size is unknown and probably small next to C101).
*Category.* Fix an error. Tune κ on the fit year (grouped CV within 2022 rows) or by marginal likelihood.
*Expected value.* Low–medium.
*Confidence.* Medium.

**C111 — S10 resampling unit and assumption 1.**
*Finding.* Four-digit groups are not independent. Sector-by-year shocks are the obvious common component, and with two years they cannot be averaged out. A group bootstrap gives intervals that are too narrow for the level of each arm. For *paired differences* the sector component partly cancels, so the damage is smaller but not zero. The seen regime's intervals are about 3.6 times as wide as the held-out regime's, with half the rows. That points to a few heavy-tailed groups dominating squared-error differences (my inference).
*Category.* Fix an error. Report a sector-cluster bootstrap or sign-flip permutation alongside the group bootstrap. Report the difference in a robust loss (absolute error, or squared error winsorized at a pre-declared quantile) as a sensitivity check. When the panel is extended, use years as the primary cluster (C103).
*Expected value.* Medium.
*Confidence.* Medium.

**C112 — S7 frozen-text and smoothed candidates, unsupervised PCA.**
*Finding.* PCA_d of mean-pooled sentence vectors keeps the directions of largest variance in text space. Those need not relate to growth, and in transformer embeddings they are partly shared "common directions" (Mu and Viswanath 2018, ICLR: eliminating "the common mean vector and a few top dominating directions" improves representations; Ethayarajh 2019 extends the anisotropy finding to contextual models).\[25\]\[26\] Fitting PCA on all 2,125 codes reads no outcome. That transduction is harmless, and I would not treat it as a limitation. The material omission is a *supervised* reduction fitted within the fit folds. Supervised principal components are consistent where ordinary principal-components regression is not (Bair et al. 2006).\[27\] Partial least squares and reduced-rank regression are the alternatives, as is ridge on all 384 dimensions, which makes d an outcome of the fit rather than a design choice.
*Evidence.* Bair et al. (2006); Pargent et al. (2022) for the GLMM or target-encoding baseline, which is the strongest "supervised compression of the code" and is cheap to run.
*Category.* Adopt a better method.
*Expected value.* Medium.
*Confidence.* Medium–high.

**C113 — Overview "meant to replace sparse industry indicators", and the judge's regime.**
*Finding.* By the encoding literature (positioning, item 1), dense codes win when categories are rare, unseen or poorly measured. National six-digit QCEW is complete for 980 codes, and every code is seen. The panel places the artifact where its comparative advantage is zero. The places where industry structure *has* paid off in official statistics are suppressed or sparse cells.\[28\] Eckert, Fort, Schott and Yang (2020, NBER WP 26632) report that 55 to 70 percent of county-industry cells are suppressed in the 1975–2016 County Business Patterns files. They impute it with a linear program using hierarchical adding-up constraints: tree structure, but no text. One caveat checked: for recent years the Census Bureau "now perturbs cells with small employment counts", so modern CBP has no missing cells (Eckert et al. data page).\[29\] The suppression target should therefore be QCEW county-by-six-digit files, not recent CBP.
*Category.* Extend scope.
*Expected value.* High for the artifact's purpose.
*Confidence.* High on facts; medium that coordinates would win there.

**C114 — S7 propagation, S11.**
*Finding.* Fixed halving weights averaged *before* an unsupervised PCA test only one point in a family of smoothers. The test cannot be done fairly without the outcome, because the right amount of shrinkage toward ancestors depends on how growth varies across levels. The fair test is empirical-Bayes shrinkage toward ancestors with estimated level weights. Equivalently, ridge or GP with K_tree + τK_text (C107), or a Laplacian penalty on the tree with a tuned strength. Your result ("non-inferior to its twin, superior on neither") is a correct report on one untuned smoother. It does not close the propagation question.
*Category.* Adopt a better method.
*Expected value.* Low–medium.
*Confidence.* High.

**C115 — S6 limitation 5, unweighted rows, and the outcome.**
*Finding.* Unweighted six-digit log growth is dominated by small industries' sampling-like noise. Any aggregate use (sector totals, shift-share exposure, nowcasts) weights by employment. Both weighted and unweighted losses should be pre-declared, with the weighted one primary for aggregate uses. Wages, establishment births and deaths, and QCEW over-the-year job changes are richer targets on which representations could plausibly differ.
*Category.* Extend scope.
*Expected value.* Medium.
*Confidence.* Medium.

**C116 — S7 trained candidates and S10 seed stage.**
*Finding.* For trained candidates the deliverable is unclear. S10 evaluates the seed-averaged *statistic*, but the artifact would be one 2,125-row table: which seed, or a seed average? Evaluate exactly what would be shipped, either a declared seed or the mean of the seed tables after Procrustes alignment (my suggestion). Checkpoints were also selected on retrieval MRR, so the trained family was never given a regression-relevant selection. That limitation is correctly assessed, but it means the trained half of the 18 is a weak test of trained geometry for this use.
*Category.* Fix an error (estimand of the deliverable).
*Expected value.* Low.
*Confidence.* Medium.

**C117 — Internal consistency.**
*Finding.* (a) The overview says "more than 1,000 indicator columns" while S6 says "several hundred". Levels 2–5 of the codebook have 1,113 nodes; the population-restricted count is lower. State the realized column count per regime. (b) The S10 "Error control: 5% per superiority family" should read at most 2.5% one-sided (C108b). (c) S6 limitation 3 misstates the mechanism (C109b). (d) The S7 percentages, the S10 Δ ranges, the margins (0.05 × 0.003187 = 0.0001593; 0.05 × 0.003239 = 0.0001620), and the 11,655 predictions (777 × 5 + 1,554 × 5) are all consistent; see "Checked and sound".
*Category.* Fix an error.
*Expected value.* Low.
*Confidence.* High.

## Improvements ranked by expected value

1. **Lengthen the time dimension** (extend scope / fix, C103). Back-cast six-digit national QCEW through the BLS NAICS 2017→2022 change file. Evaluate on a rolling origin and make years the inferential unit.
2. **Add persistence and naive benchmarks** (fix, C101–C102). Lagged growth, code trend, sector-by-year effects and current size, all as covariates in every arm. Report G, the information value of industry over covariates.
3. **Complement, not replacement** (extend / adopt, C107). Indicators plus coordinates, or K_tree + τK_text with τ estimated. Use Clark–West inference for the nested comparison.
4. **Strengthen the reference** (adopt, C105–C106). Level-specific variances by REML or empirical Bayes, unpenalized covariates, block-specific penalties.
5. **Change the judge toward the use** (extend, C113, C115). Suppressed QCEW county-by-industry cells (mask known cells and score imputation), new or rare codes, employment-weighted loss, wages and establishment dynamics.
6. **Retention margin and an honest power statement** (fix, C108). δ = (1 − r)·G. Pre-compute the minimum detectable effect per regime before reading candidates.
7. **Supervised reductions within folds** (adopt, C112). SPC, PLS, ridge on 384 dimensions, and a GLMM or target-encoding baseline.
8. **Inference repairs** (fix, C110–C111). Tune κ on the fit year, use sector-cluster or permutation intervals, add a robust-loss sensitivity check.
9. **Retire the tree-scaling candidate** (fix, C104). Or replace it with a Haar-like tree basis.
10. **Tuned propagation** (adopt, C114). Folded into item 3.

## Direct answers to the open questions

**S6-Q1. Is ridge of next-year national growth on two covariates plus a code vector a credible test?** Not of "economic coordinates" in general; only of replacing indicators in a complete, fully observed national panel. Published work evaluates text-based industry measures by the in-sample explanatory power of peer groupings for returns, multiples, growth, profitability and R&D (Bhojraj et al. 2003; Hoberg and Phillips 2016), not by out-of-sample replacement. The encoding literature evaluates out-of-sample prediction across many datasets (Pargent et al. 2022; Cerda and Varoquaux 2020; Grinsztajn et al. 2023) and finds dense or string encodings help mainly for rare, unseen or dirty categories.

**S6-Q2. Weight rows, add year effects, add current size, move sub-national?** Yes to all four, in this order of importance: year (and sector-by-year) effects with lagged growth; current size; employment weighting as a co-primary loss; sub-national suppressed cells as a separate judge (C102, C113, C115).

**S6-Q3. Do two transitions separate candidates a few percent apart?** No. Conditional on the two years, the held-out intervals already span about 2δ, about 10% of MSE (C109). Across years nothing is estimable with T = 2 (C103).

**S6-Q4. Is ancestor ridge under one penalty the right bar?** It is a reasonable but mis-tuned bar. Its implied prior variances are set by indicator prevalence (C105). The right bar is partial pooling with level-specific variances, which will probably be harder to beat (C106). The single penalty does not explain the negative.

**S7-Q1. Substantive negative or design bias?** Substantive for replacement in the seen regime, but predictable from first principles (C101). The seen-regime NI test also required a gain of about 3.5δ (C108a). In the held-out regime it is an underpowered tie. Of the four features you list, two-transition data and replacement-only bias the test against coordinates as a concept; unweighted rows are neutral to ambiguous; the shared penalty, if anything, works against the reference.

**S7-Q2. Which candidates deserve a later round?** In order: (1) coordinates beside indicators, via a text kernel added to a tree kernel; (2) supervised reductions and a GLMM encoding fitted within folds;\[30\] (3) partial pooling over the tree, as the new *reference* rather than a candidate; (4) the relatedness embedding, only once a year outside its training window exists and only in the complement design. Drop tree scaling (C104).

**S7-Q3. Is fixed halving a fair test of propagation?** No. It tests one untuned smoother placed before an outcome-blind reduction. Close the question only after outcome-tuned shrinkage toward ancestors (C114).

**S10-Q1. Is the two-stage percentile bootstrap sound for five to ten seeds?** Adequate for deterministic candidates; weak for trained ones. A percentile bootstrap over five seeds understates seed variance, and unpaired seeds cannot remove shared variation. Better: evaluate the shipped table (C116); otherwise treat seed as a random effect in a simple hierarchical model of group-level differences. For a test, a sign-flip permutation over group- or sector-level paired differences is exact under exchangeability and needs no percentile approximation.

**S10-Q2. How to set margins?** From the downstream use and the reference's *signal*, not its noise or its total error. Use a retention margin on G, the reference's gain over covariates-only (C108).

**S10-Q3. Removing selection bias without a third split.** For the economic decision the candidate list was frozen and κ was tuned in inner folds, so selection bias enters only through picking the best of 18 candidates. Options: a nested CV with selection inside each outer fold (Bates et al. 2023); a bootstrap of the whole selection procedure; or, most naturally here, time as the third split.\[31\] Later transitions from the back-cast panel serve as a confirmation set, and the sealed 2024→2025 outer rows remain the final one.

**S10-Q4. One adoption rule for all three artifacts?** No, but one *principle*: the margin should be a pre-declared fraction of the reference's demonstrated value, tested at stated one-sided error. Rule 1 suits a multi-endpoint replacement decision; Rule 2 suits single-panel superiority. The incoherence is the margin scale, not having two rules.

**S10-Q5. Is the group-only interval the right uncertainty?** No for the stated use. Downstream models will be applied to all codes in future years, so the dominant uncertainty is across years and sector-year shocks. The four-digit-group bootstrap conditions those away (C103, C111). The 980 codes are a population, drawn from the 1,030 industries BLS codes in QCEW under NAICS 2022 (BLS, *QCEW Introduces NAICS 2022 Industry Coding*); the sample is the years.

**Top-Q1 (economic part).** Splitting the artifacts is sound. National employment growth is the wrong *sole* judge for coordinates meant to stand in for indicators in downstream models: it is the use where indicators are best placed. Little is lost for the economic use by dropping a single shared space. The shared-space decision's level-mode panels were dominated by persistence, as your own R² figures show.

**Top-Q4.** The conclusion is robust to the shared penalty and to unweighted rows. It is not robust to adding lagged growth, to a complement design or to a longer panel, and those are the changes most likely to alter it. Candidate families, outcomes and the relatedness embedding are as in S7-Q2 and C113.

**Top-Q6 (economic).** Three 5% margins are coherent only as a convention. For the economic artifact, use δ = (1 − r)·G with r fixed in advance, and publish the minimum detectable effect per regime before reading candidates.

**Top-Q7 (economic).** The checks that would most change these conclusions, in order: the back-cast multi-year panel with lagged-growth covariates; the complement design; a suppressed-cell imputation judge on QCEW county-by-industry files; employment-weighted errors.

## Checked and found sound

- **Arithmetic.** Seen gaps of 10.3%–16.0% (3.515/3.187, 3.696/3.187) and held-out gaps of +3.6% to −3.1% match the S7 table. The Δ ranges in S10 match. Margins are 5% of 0.003187 and 0.003239. 11,655 reference predictions = (777 + 1,554) × 5 repeats. The tolerance effect of about 7 × 10⁻¹¹ δ is consistent with 2·RMSE·10⁻¹³/δ. Row counts (980 × 3 = 2,940; 203 × 3 = 609; 777 × 2 = 1,554) are consistent. The shared-space margins equal three times the reported SDs (0.1187 ≈ 3 × 0.040, 29% of 0.413).
- **Rule 1's intersection–union structure** for non-inferiority, with Bonferroni on the superiority union, controls directional error at the level it claims once the statement is corrected to one-sided (C108b).
- **The rejection of repeat-SD margins** is correct: seen-regime repeats only redraw tuning folds.
- **Outcome-free PCA on all codes** is not leakage.
- **Margins fixed before candidate reads**, a frozen candidate list, provenance enforcement and hash-pinned inputs are good practice, and the pairing tolerance is more than adequate.
- **The author's limitations** on retrieval-selected checkpoints, one backbone, and the tree candidate re-encoding the reference are correctly assessed. C104 sharpens the last one into an identity.

## Caveats

These are first-pass positions. The persistence evidence I cite is from four-digit SIC manufacturing for 1973–93 (Haltiwanger and Schuh 1999).\[8\] I found no published autocorrelation of 4–6-digit growth rates, so C101's magnitude claim is inference that the QCEW panel can check directly. Several standard references named in your brief were not re-verified in this pass: Gelman and Hill 2007, Hyndman et al. 2011, Wickramasuriya et al. 2019, Hansen–Lunde–Nason 2011, Wellek 2010, Lakens 2017, Guo and Berkhahn 2016, treelets, and regulatory NI guidance. They are used only for framing, not as evidence. The power statements in C108 and C109 are back-of-envelope figures from the reported interval half-widths, assuming similar tail widths across candidates.

## Sources

1. [What's My Line? A Comparison of Industry Classification Schemes for Capital Market Research by Sanjeev Bhojraj, Charles M.C. Lee, Derek Oler :: SSRN](https://dx.doi.org/10.2139/ssrn.356840)
2. [Hoberg and Phillips Data Library](http://hobergphillips.tuck.dartmouth.edu/)
3. [\[PDF\] Vectorizing string entries for data processing on tables: when are larger language models better?](https://www.semanticscholar.org/paper/Vectorizing-string-entries-for-data-processing-on-Grinsztajn-Oyallon/e49a005eed92bbb8b797fb1bdc056e431f60f337)
4. [Vectorizing string entries for data processing on tables: when are larger language models better? — Lacuna](https://lacuna.tiptreesystems.com/work/vectorizing-string-entries-for-data-processing-on-tables-when-are-larger/wrk_aaa7e7fbc39eef9e453d2e72ef9a4c16)
5. [Comparative Methods as a Statistical Fix: The Dangers of Ignoring an Evolutionary Model](https://jetzlab.yale.edu/publications/comparative-methods-statistical-fix-dangers-ignoring-evolutionary-model)
6. [dblp: Tree-Guided Group Lasso for Multi-Task Regression with Structured Sparsity.](https://dblp.org/rec/conf/icml/KimX10.html)
7. [Better prediction by use of co‐data: adaptive group‐regularized ridge regression - Wiel - 2016 - Statistics in Medicine - Wiley Online Library](https://onlinelibrary.wiley.com/doi/10.1002/sim.6732)
8. <https://www.bostonfed.org/-/media/Documents/neer/neer299c.pdf>
9. [Industry Projections Evaluation: 2014–24 : U.S. Bureau of Labor Statistics](https://www.bls.gov/emp/evaluations/2014-2024-industry.htm)
10. [T -statistic based correlation and heterogeneity robust inference - Princeton University](https://collaborate.princeton.edu/en/publications/t-statistic-based-correlation-and-heterogeneity-robust-inference/)
11. [Reprints & Permissions: Cross-Validation: What Does It Estimate and How Well Does It Do It?](https://www.tandfonline.com/doi/permissions/10.1080/01621459.2023.2197686?scroll=top)
12. [Questions and Answers (Q&A) : U.S. Bureau of Labor Statistics](https://www.bls.gov/cew/questions-and-answers.htm)
13. [QCEW Industry Codes and Titles (For NAICS Coded Data) : U.S. Bureau of Labor Statistics](https://www.bls.gov/cew/classifications/industry/industry-titles.htm)
14. [Some Results on Metric Trees](https://arxiv.org/pdf/1007.2207)
15. [PHYLOGENETIC TREES AND EUCLIDEAN EMBEDDINGS MARK LAYER AND JOHN A. RHODES](https://arxiv.org/pdf/1605.01039)
16. [phylogenetic comparative method for evaluating trait coevolution across two phylogenies for sets of interacting species](https://academic.oup.com/evolut/article/72/2/234/6882207)
17. [Comparative Methods as a Statistical Fix: The Dangers of Ignoring an Evolutionary Model](https://www.researchgate.net/publication/51216676_Comparative_Methods_as_a_Statistical_Fix_The_Dangers_of_Ignoring_an_Evolutionary_Model)
18. [Cubature formulas on combinatorial graphs](https://arxiv.org/pdf/1104.0963)
19. [Semi-Supervised Learning with Spectral Graph Wavelets](https://www.researchgate.net/publication/268181867_Semi-Supervised_Learning_with_Spectral_Graph_Wavelets)
20. [Tree-Guided Group Lasso for Multi-Task Regression with Structured Sparsity](https://arxiv.org/pdf/0909.1373v2)
21. [Tree-Guided Group Lasso for Multi-Task Regression with Structured Sparsity](https://icml.cc/Conferences/2010/papers/352.pdf)
22. [Approximately normal tests for equal predictive accuracy in nested models - ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S0304407606000960)
23. [A superiority-equivalence approach to one-sided tests on multiple endpoints in clinical trials](https://www.researchgate.net/publication/5207327_A_superiority-equivalence_approach_to_one-sided_tests_on_multiple_endpoints_in_clinical_trials)
24. [On Testing Simultaneously Non‐inferiority in Two Multiple Primary Endpoints and Superiority in at Least One of Them - Röhmel - 2006 - Biometrical Journal - Wiley Online Library](https://onlinelibrary.wiley.com/doi/10.1002/bimj.200510289)
25. [Published as a conference paper at ICLR 2018 ALL-BUT-THE-TOP:](https://arxiv.org/pdf/1702.01417)
26. [Kronecker Embeddings: Byte-Level Structured Token Representations for Parameter-Efficient Language Models](https://arxiv.org/pdf/2605.29459)
27. [The Annals of Statistics 2008, Vol. 36, No. 4, 1595–1618](https://hastie.su.domains/Papers/Preconditioning_Annals.pdf)
28. [County Business Patterns Dataset](https://macrofinance.princeton.edu/?p=1784)
29. [County Business Patterns Database](https://www.fpeckert.me/cbp/)
30. [README - Superpc](https://cran.r-project.org/web/packages/superpc/readme/README.html)
31. [\[PDF\] Cross-validation: what does it estimate and how well does it do it?](https://www.semanticscholar.org/paper/Cross-validation%3A-what-does-it-estimate-and-how-it-Bates-Hastie/0a76d083c69383b5725e731d4e7ca6b1d335da8c)
