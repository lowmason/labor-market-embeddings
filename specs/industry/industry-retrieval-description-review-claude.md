# Text-to-code retrieval (S1–S5, S10): first-pass methodological review

**Verdict (first pass, confidence high).** The text-to-code artifact is a sound but outdated bi-encoder recipe. It is trained only on the classification's own text, uses a 2020-era 22M-parameter encoder squeezed to 16 dimensions, and is judged by a carefully built but under-powered and partly leaky owner-text panel. The largest gains will not come from changing the geometry or the tree loss. They will come from three things that production industry and occupation coders already do: train on target-domain write-ins, retrieve at full width (lexical plus dense), and rerank or select over a shortlist. The decision protocol has three problems that will decide outcomes more than model choice does: validation–sealed leakage through near-duplicate descriptions, a test that needs a true gain of about 0.04–0.05 MRR to have reasonable power, and a seed stage that tests a recipe rather than the artifact you would ship.

## TL;DR

- **Where it stands:** behind the production state of the art in methods, not in rigour. BLS, Statistics Canada, the Census Bureau's ACS and the ONS all code against large in-domain coded write-ins, with transformer, fastText or LLM classifiers or retrieve-then-select pipelines. This system trains on index and cross-reference phrases only. Its own gap reads (0.14–0.18 MRR lost on owner words) are the expected result.
- **What is wrong:** the S4 split hashes descriptions normalized with punctuation kept, so near-duplicates and shared employers straddle the validation and sealed parts. The copy filter is exact-only. The Euclidean reference is handicapped by having its checkpoints selected on S3. The Rule 2 test (lower 95% bound > δ ≈ 0.022) is under-powered for realistic gains. The seed bootstrap under-states variance and targets the wrong estimand. Exclusion text pooled into code vectors works against the task term.
- **What to do, in order:** (1) carve a grouped training sub-part from validation-side owner text and from older-vintage ITA records; (2) fix the split grouping and add fuzzy copy filtering; (3) commission a gold-coded audit sample to measure label noise; (4) decide on Hit@k for the shipped checkpoint, with a power analysis based on effective cluster counts; (5) run full-width hybrid retrieval with a cross-encoder or LLM reranker. Drop hyperbolic heads and the 16-dimension bottleneck for this artifact.

## Positioning against the state of the art

**Published production designs and accuracies on short respondent text.** All figures below are as published. None is on ITA text, so none is directly comparable.

| System | Design | Training data | Reported accuracy |
|---|---|---|---|
| BLS SOII autocoder (Measure 2017, https://www.bls.gov/iif/automated-coding/deep-neural-networks.pdf; Williams, FCSM 2024) | Fine-tuned transformer (DistilRoBERTa), human-in-the-loop above a confidence threshold;\[1\] per Williams (FCSM 2024) the SOII autocoders "automatically assign ~85% of all codes" | Previously coded SOII narratives | About 82% vs about 71% manual (OSHA proposed rule, FR doc 2022-06546: "When codes were assigned manually, overall accuracy was around 71%. Accuracy with neural network autocoding was around 82%."); Measure (BLS 2017) reports "an estimated 39% fewer errors than our manual coding process" and 24% fewer than logistic-regression autocoders; expert–expert agreement about 70%\[2\] |
| Census BEACON (Economic Census; Dumbacher et al., Journal of Data Science 2025, https://jds-online.org/journal/JDS/article/1423/file/pdf; ADEP WP 2024) | Lexical IR ensemble (words, word combinations, exact descriptions, purity weights) returning a ranked 6-digit list to the respondent\[3\] | Over 4.3 million observations (Dumbacher et al. 2025): Economic Census write-ins 2002–2022, IRS SS-4 forms 2002–2016, the Classification Assistance Tool, 2017 Economic Census exact-match autocoded write-ins, and the Harmonized System | On more than 50,000 held-out Economic Census observations (2002–2017): top-1 0.415, top-3 0.614, top-10 0.781 (JDS 2025, Table 4). In a separate comparison with the Census Autocoder: top-1 0.768, top-3 0.880, top-10 0.920, against the Autocoder's 0.803 top-1. In the 2021 field test it returned the true code 90.1% of the time; respondents then picked it 83.7% of the time; end-to-end success 75.5% |
| Census ACS LLM occupation coder (SEHSD WP 2024-26, https://www2.census.gov/library/working-papers/2024/demo/sehsd-wp2024-26.pdf) | Fine-tuned LLM classifier on write-in plus industry | ACS coded write-ins | 81% top-1, 96% top-5\[4\]\[5\] |
| Statistics Canada (Evans & Oyarzun, Symposium 2021, "Need for Speed: Using fastText (Machine Learning) to Code the Labour Force Survey") | fastText classifier\[6\] | Previously coded records; about 1.5 million for occupation coding according to an IJPDS article, a figure not confirmed in the Symposium paper | Production for LFS and Census\[6\] |
| ONS Survey Assist / ClassifAI (gov.uk ATRS; Weldon, UNECE 2025) | Cosine-similarity shortlist over SIC index, then LLM selection or follow-up question (RAG)\[7\] | SIC index | 5–11 pp better than existing coders at 2- and 5-digit SIC; no absolute figure published\[8\] |
| Schierholz & Schonlau 2021 (JSSAM, https://doi.org/10.1093/jssam/smaa023) | Seven algorithms compared across five datasets\[9\] | Coded survey answers | Differences between algorithms are small compared with differences across datasets\[10\] |

**What the evidence says wins.** In-domain supervision dominates. BLS, StatCan and the ACS all train on hundreds of thousands to millions of coded write-ins. Schierholz & Schonlau conclude that the data matter more than the algorithm.\[11\] Where labels are scarce, the frontier is retrieve-then-select: the ONS uses a cosine shortlist plus an LLM; IReRa (D'Oosterlinck et al. 2024, arXiv:2401.12178) reaches state of the art on extreme multi-label tasks with about 50 labeled examples and no fine-tuning;\[12\] ICXML (Zhu & Zamani 2023, arXiv:2311.09649) gains from LLM listwise reranking.\[13\] LLMs used alone, without retrieval, do poorly on NAICS. Dong & Quan (arXiv:2507.21112) find that "general-purpose LLMs, without task-specific fine-tuning or modification, struggle even to correctly interpret and execute the industry classification task". On 2,372 labelled businesses, six-digit top-1 was 0.035 for the LLM alone, 0.247 with RAG over NAICS documentation and 0.207 for their unsupervised MiniLM matcher. The LLM runs cost roughly 24 H200 GPU-hours per digit level, against about 1 CPU-hour for the matcher. A Census-contractor ensemble retrieval result of 86.87% (Reveal, JSM 2024) is on synthetic data\[14\] and should not be used as a benchmark.

**Where this system sits.** Your S4 headline (E16: MRR 0.450, Hit@10 0.666 on non-copied owner text) is below BEACON's top-10 of 0.781 on held-out Economic Census write-ins, and well below its 0.920 in the comparison with the Census Autocoder (Dumbacher et al., JDS 2025). But BEACON is trained on over 4.3 million in-domain observations and evaluated on Economic Census write-ins against Census-assigned codes. The gap therefore mixes training data, label quality and text population, and is not a like-for-like model gap. This is my inference; the magnitude of each component is unknown.

**What it ignores:** target-domain training (C2); full-width and late-interaction retrieval (C13, C24); reranking (C1); BM25 or purity-weighted lexical IR as the reference (C17); hierarchy-aware evaluation and set-valued labels (C19); label-noise estimation (C20); and power analysis (C5).

## Critique points

**C1 — S5 candidate family; S2 limitation 7 (bi-encoder only).**
- *Finding:* the outline varies only S2's bi-encoder. Every production or frontier design surveyed adds either supervised in-domain classification or a selection stage over a shortlist. With about 1,000 labels that each have rich text, a cross-encoder or LLM listwise reranker over the top 20–50 hybrid candidates is the standard way to recover distinctions a single vector cannot represent.
- *Evidence:* Nogueira & Cho 2019 (arXiv:1901.04085); Sun et al. 2023 RankGPT (arXiv:2304.09542); IReRa; ICXML; ONS Survey Assist; MRL's own adaptive retrieval runs a 16-d shortlist followed by a 2048-d rerank (Kusupati et al. 2022, arXiv:2205.13147).\[15\]
- *Category:* adopt a better method. *EV:* high, because it attacks the residual errors directly and works without owner labels (LLM) or with them (cross-encoder). *Confidence:* high on direction, low on magnitude for ITA text.

**C2 — S5 assumption 3 and S1 Q2 (no owner text in training).**
- *Finding:* this is the dominant methodological choice and it is wrong for the stated goal. The S4 gap is a covariate shift, and the cure the field uses is target-domain supervision.
- *Volume available:* the ITA holds 3.2M records with 49,575 distinct strings. Records carrying 2012 or 2017 codes (about 40% of 2024–2025 filings, all filings through 2022)\[16\] are unusable as evidence, but they are usable as training data through the Census concordances, provided their descriptions hash to the training side of the split (see Top-Q3).
- *Evidence:* BLS, StatCan, ACS (table above); Schierholz & Schonlau 2021.
- *Category:* extend scope. *EV:* high. *Confidence:* high.

**C3 — S4 split, $\operatorname{part}(i) = \mathfrak h(\operatorname{nd}(i)) \bmod 2$.**
- *Finding:* the normalization keeps punctuation, so "Hospital", "Hospital." and "Hospitals" can fall in different parts. Employers also straddle parts, which you acknowledge. Once S5 selects candidates, seeds and epochs on validation, any near-duplicate in the sealed part carries that selection forward. The sealed read then no longer removes the optimism fully. Its error control holds only if the parts are independent given the candidate.
- *Evidence:* train–test overlap inflates scores (Lewis et al. 2021, arXiv:2008.02637; Elangovan et al. 2021, arXiv:2102.01818). The magnitude here is unmeasured.
- *Fix:* group on a coarser key (punctuation-stripped, lemmatized, or trigram-Jaccard ≥ 0.9 clusters as in S3). Report the number of sealed pairs whose fuzzy cluster or employer appears in validation, and re-run the sealed statistic without them as a sensitivity check. Changing the salt is not needed; only the key changes, and this must happen before any opening.
- *Category:* fix an error. *EV:* high, because it protects the single sealed read. *Confidence:* medium-high on the mechanism, unknown magnitude.

**C4 — S4 $\operatorname{cp}(i)$ (exact copy indicator).**
- *Finding:* you list "exact copies only". Two points go beyond that. First, because punctuation is kept, trivial variants of titles count as owners' words. Second, S3 already applies a trigram-Jaccard ≥ 0.9 near-duplicate standard for leakage while S4 does not, so the two panels define "unseen text" differently, and the S3–S4 gap partly measures that difference.
- *Evidence:* OSHA's ITA Data Users Guide says the description is "often one of the NAICS index titles"\[17\] (https://www.osha.gov/sites/default/files/ITA_data_users_guide.pdf).
- *Category:* fix an error. *EV:* high, because the headline population and the reference choice both depend on it. *Confidence:* high.

**C5 — S10 Rule 2 at n = 1; S4 Q5 (power).**
- *Finding:* the rule requires $q_{0.025}(\Delta) > \delta$, which is a test against a shifted null. Worked example, with assumptions stated (my calculation; plug in measured values):
  - Paired per-description RR-difference SD of about 0.33.
  - Effective clusters either 3,768 (case A) or 1,000 (case B).
  - Seed SD of about 0.006 per arm (E16's seeds span 0.4422–0.4578), with 5 seeds each.
  - Then SE(Δ) ≈ 0.0066 in case A and 0.011 in case B.
  - 80% power needs a true Δ ≈ δ + 2.8·SE: **about 0.041 (A) or about 0.053 (B)**, i.e. 9–12% relative gain, not 5%.
  - Passing validation and sealed in sequence multiplies the pass probabilities, so about 0.64 at 80% each. The validation pass is optimistic, though, so the product is only roughly right.
- *Evidence:* Card et al. 2020 (https://aclanthology.org/2020.emnlp-main.745/) document that under-powered comparisons are common in NLP and give power-analysis practice.\[18\]
- *Category:* fix an error, since the stated "required gain" is not the gain the test can detect. *EV:* high. *Confidence:* medium, because it is assumption-dependent.

**C6 — S10 assumption 1; S4 units.**
- *Finding:* every pair in a description cluster shares the same query string, so the paired difference is nearly constant within the cluster (ICC ≈ 1). The informative sample size is Kish's $n_{\mathrm{eff}} = (\sum_g m_g)^2 / \sum_g m_g^2$, not 3,768. Under owner weighting this can be much smaller if a few descriptions hold many employers. Cross-cluster dependence through employers is ignored.
- *Category:* fix an error. Report $n_{\mathrm{eff}}$, and consider a two-way cluster bootstrap (description × employer) or dropping employers who appear in several clusters as a sensitivity check. *EV:* medium-high. *Confidence:* high on the mechanism.

**C7 — S10 seed stage and estimand.**
- *Finding (a):* a percentile bootstrap of the mean over K = 5 seeds has variance (K−1)/K = 0.8 of the plug-in variance, so it under-covers. You note the poor description; this is the direction and size.
- *Finding (b):* more fundamentally, $\mathbb E_{\text{seed}}[\Delta]$ asks whether the recipe is better. The artifact is one exported checkpoint, or an ensemble. For an adoption decision, test the shipped artifact, with the unit bootstrap only. Treat seed choice as part of the candidate selected on validation, or ship the seed ensemble and test that.
- *Evidence:* Bouthillier et al. 2021 (arXiv:2103.03098) separate variance sources and argue for paired, multi-source designs.
- *Category:* fix an error. *EV:* medium-high. *Confidence:* high.

**C8 — S4 limitation 7 (reference keeps S3-selected checkpoints).**
- *Finding:* you say the sealed read removes the optimism. It removes selection optimism but not the **handicap**: the reference was never selected for owner text. A candidate that is merely "E16 re-selected on S4" could clear δ without any methodological improvement. Your assessment of this limitation is incomplete.
- *Fix:* add "E16 recipe, checkpoint re-selected on S4 validation" as a mandatory control candidate, or re-define the reference that way before the margin record.
- *Category:* fix an error. *EV:* medium-high. *Confidence:* high.

**C9 — S2 objective: cache and live anchors.**
- *Finding:* the task softmax already covers the full six-digit candidate set, so negative mining (Xiong et al. 2021, arXiv:2007.00808) and in-batch negatives (Karpukhin et al. 2020, arXiv:2004.04906) would only approximate what you already have. The defect is staleness. Code text receives task gradient only when it happens to be one of the step's 24–25 anchors (about 1.2% of codes per step), while the shared encoder moves under it for up to 87 steps.
- *Fix:* MiniLM is small, so encode all 1,012 six-digit codes live every step. Use gradient caching if memory binds (Gao et al. 2021, arXiv:2101.06983). A momentum encoder (He et al. 2020, arXiv:1911.05722) or cross-batch memory (Wang et al. 2020, arXiv:1912.06798) are the fallbacks for larger backbones.
- *Category:* adopt a better method. *EV:* medium. *Confidence:* medium-high.

**C10 — S2 task term for queries at levels 2–5 (1,259 of 11,039).**
- *Finding:* these queries train toward level-2 to level-5 code points that are never retrieval candidates. Re-target them to the set of six-digit descendants under the existing multi-positive sum. This mirrors S4's $\mathcal T^{(l)}$ and answers S5's open "targets above six digits".
- *Category:* adopt. *EV:* low-medium. *Confidence:* medium.

**C11 — S1 exclusions field pooled into the code vector.**
- *Finding:* the exclusions field (present for 1,117 codes) is text about activities that are **not** in the code. The masked mean pulls each code toward the activities it redirects away. That directly opposes the task term, which pushes redirected phrases away from the referring code. The lexical baseline does not read exclusions, so the two references also differ in code text.
- *Fix:* remove exclusions from the code document. Their information already reaches training as phrase queries for the destination codes.
- *Category:* fix an error. *EV:* medium. *Confidence:* medium; it needs a one-line ablation.

**C12 — S2 code–code term (tree regularization).**
- *Finding:* hierarchy-aware losses trade top-1 accuracy for milder mistakes (Bertinetto et al. 2020, https://openaccess.thecvf.com/content_CVPR_2020/papers/Bertinetto_Making_Better_Mistakes_Leveraging_Class_Hierarchies_With_Deep_Networks_CVPR_2020_paper.pdf). \[19\] Karthik et al. 2021 (arXiv:2104.00795) find "no prior art significantly outperforms the cross-entropy baseline" on top-1 accuracy or top-1 mistake severity.\[20\] Worse, documented respondent confusions cross distant branches. The Census Bureau's NAICS action plan lists wholesale vs retail, retail vs warehousing, and Information vs Professional services (https://www.reginfo.gov/public/do/DownloadDocument?objectID=148773901). \[21\] A target built from edge counts therefore pushes apart exactly the pairs owners conflate.
- *Fix:* ablate $w_{\mathrm{code}} \in \{0, 0.1, 1\}$ on S4.
- *Category:* adopt. *EV:* medium. *Confidence:* medium.

**C13 — S2 backbone and $d \le 32$.**
- *Finding:* retrieval no longer needs low dimension. Weller et al. 2025 (arXiv:2508.21038) show that the number of realizable top-k sets is bounded by dimension,\[22\] and MRL uses 16-d only as a shortlist stage.\[15\] Note that top-1 nearest-neighbour cells are representable at any d, so the binding issue is generalization margin and top-k quality, not a hard impossibility.
- *Missing baselines:* frozen MiniLM at 384-d (zero-shot cosine), and one or two current embedders (MTEB, Muennighoff et al. 2022, arXiv:2210.07316; e.g. Qwen3-Embedding, arXiv:2506.05176). On short, domain-shifted business text, evidence for current embedders over MiniLM is thin; it is an empirical question this panel can answer cheaply.
- *Category:* adopt. *EV:* high. *Confidence:* high that it must be tested.

**C14 — S2 geometry × dimension table.**
- *Finding:* beyond your confound note: E32 (0.519, selected at epoch 1) scoring below E16 (0.592, epochs 38–39) cannot be a capacity effect, because a 32-d linear map nests the 16-d one. The table therefore reflects optimization or selection dynamics (warm-up ends at epoch 1; halving after 3 flat epochs; patience 5), not geometry or dimension. The shared-space ranking carries little information about which geometry or dimension retrieves better.
- *Evidence:* Dodge et al. 2019 (arXiv:1909.03004) and 2020 (arXiv:2002.06305); Mosbach et al. 2021 (arXiv:2006.04884) on fine-tuning instability and the need for longer training; Musgrave et al. 2020 (arXiv:2003.08505) on unequal tuning in metric learning.
- *Category:* fix an error in interpretation. *EV:* low for text-to-code now, medium for the record. *Confidence:* medium-high.

**C15 — S10 results on record (internal inconsistency).**
- *Finding:* "Across matched dimensions, five comparisons adopted a hyperbolic arm over a flat one and eleven the reverse." At each d there are two flat arms, so there are at most 3 × 2 = 6 ordered flat-over-hyperbolic comparisons. Eleven is impossible under that reading. Either the count or its definition is wrong.
- *Category:* fix an error. *EV:* low. *Confidence:* high, unless "matched" means something other than equal d.

**C16 — S2 hyperbolic arm.**
- *Finding:* the case for hyperbolic embeddings rests on low-distortion tree reconstruction (Nickel & Kiela 2017, arXiv:1705.08039; 2018, arXiv:1806.03417; Sala et al. 2018, arXiv:1804.03329, which embeds trees almost isometrically even in very low dimensions). Their gains are on hierarchy tasks: HiT (He et al. 2024, arXiv:2401.11374) wins on transitive inference and subsumption,\[23\] not on text-to-leaf retrieval. A depth-5, roughly 2,000-node tree does not stress Euclidean capacity, and text semantics are the bottleneck. I found no published evidence of hyperbolic heads helping text-conditioned leaf retrieval over a tree this shallow. Your 10-seed reference (0.413 ± 0.040) agrees.
- *Category:* adopt (drop it). *EV:* low. *Confidence:* medium-high.

**C17 — S3 and S4 lexical reference.**
- *Finding:* the lexical reference is an unweighted cosine over 4,096 hashed character trigrams of one concatenated code document. It has no IDF, collides heavily, and treats a code as a single bag rather than as a set of index entries. BEACON, a purity-weighted word and n-gram IR model, is the relevant official comparator.\[3\]\[24\] Because the reference sets δ and decides adoption, a weak reference makes the bar too low.
- *Fix:* add BM25 over words plus character n-grams, and k-NN over individual index entries with max-pooling per code.
- *Category:* fix and adopt. *EV:* medium-high. *Confidence:* medium.

**C18 — S2 selection moving to S4 validation.**
- *Finding:* your original reference alone made 226 monitor reads. Moving per-epoch selection for every candidate and seed onto the same 3,768 descriptions that also test the forward candidate is heavy adaptive reuse.
- *Evidence:* Dwork et al. 2015 (arXiv:1506.02629); Blum & Hardt 2015 (arXiv:1502.04585); Cawley & Talbot 2010 (JMLR 11) on over-fitting through model selection.
- *Fix:* split part 0 by a second salted hash into a *select* sub-part (epochs, seeds, configurations) and a *screen* sub-part read once per candidate.
- *Category:* fix an error. *EV:* medium. *Confidence:* high.

**C19 — S4 headline metric.**
- *Finding:* the two references change order depending on the metric. Lexical wins top-1 (0.361 vs 0.338). E16 wins Hit@5 (0.575 vs 0.500) and Hit@10 (0.666 vs 0.555). For a shortlist product, the operational estimand is recall at the displayed length; BEACON is evaluated as "returns the correct code" plus respondent selection.\[21\]\[25\] MRR blends top-1 and the tail.
- *Fix:* decide on Hit@k at the pre-registered display length. Report MRR and a hierarchical measure: LCA-based hierarchical precision and recall (Kiritchenko et al. 2006; Kosmopoulos et al. 2015, arXiv:1306.6802).
- *Category:* adopt. *EV:* medium-high. *Confidence:* medium-high.

**C20 — Assumption 6 (self-reported codes are truth).**
- *Finding:* you list it. What the literature adds is magnitude, and evidence that the noise is systematic:
  - OSHA does not validate or edit NAICS codes.\[17\]
  - The ITA requires a valid six-digit 2012, 2017 or 2022 code even when the establishment spans several (ITA FAQ, https://www.osha.gov/injuryreporting/faqs), \[26\] so coarse knowledge is forced into a six-digit label.
  - Census and BLS agree on the **sector** in about 86% of cases, BLS and SSA in about 70% (Cuffe et al. 2022, NBER c14278, https://www.nber.org/system/files/chapters/c14278/c14278.pdf). \[27\]
  - Of about 80% of Census single units linked to BLS, BLS is the code source for about 48% and the two codes match for another 31% (Census NAICS action plan 2024).\[21\]
  - The IRS SOI program finds self-reported codes "often unusable" (Oehlert, Schulz & Parker 2022, https://doi.org/10.1080/2330443X.2022.2033654). \[28\]
  - BLS expert coders agree about 70% on SOII.\[2\]
  - The NORC ITA-to-SOII-frame link uses a 95% two-digit NAICS agreement probability for true matches.\[29\] That is a model parameter, not a validated rate (https://www.bls.gov/iif/data-quality-research/norc-fy2019-data-matching-final-report.pdf).
  - Six-digit noise of 20–40% would not be surprising. That range is my inference; it is not measured for ITA.
- *Fix:* a gold-coded audit sample. Also a cheap consistency check: among copied pairs whose string is a unique 2022 six-digit title or index entry, report how often the reported code differs from that string's code. This directly estimates label error.
- *Category:* extend scope. *EV:* high. *Confidence:* high on existence, medium on magnitude.

**C21 — S10 error-control claims.**
- *Finding:* the validation-part Rule 2 after selection is a screen, not a test. Label it that way. The sealed test controls the one-sided 2.5% rate only conditionally, and it is anti-conservative under C3, C6 and C7(a).
- *Category:* fix an error. *EV:* medium. *Confidence:* high.

**C22 — S4 owners vs phrasing.**
- *Finding:* owner weighting is the right deployment estimand, because each future filing is a query. But the flip under phrasing weighting means E16's advantage sits on frequent descriptions. Those are exactly what an exact-match lookup learned from owner training data serves best: BEACON's "exact" sub-model, and the 2017 Economic Census exact-match autocoder.\[25\] A production artifact should include such a lookup, and the headline should then be computed on what remains.
- *Category:* adopt. *EV:* medium. *Confidence:* medium.

**C23 — S5 one-factor-at-a-time search.**
- *Finding:* backbone × window × learning rate × budget interact (C14). Running OFAT with ≥5 seeds per arm on one validation part maximizes reuse while missing the interactions.
- *Fix:* run a small pre-registered set of whole pipelines (C1, C13, C17), each tuned with an equal search budget, reporting expected validation performance (Dodge et al. 2019).
- *Category:* adopt. *EV:* medium. *Confidence:* medium.

**C24 — S1 centrality summaries.**
- *Finding:* summaries lose boundary sentences, as you say. The better fix is to stop summarizing: represent each code by multiple vectors (each index entry and each description sentence), scored by max-sim or late interaction (ColBERT, Khattab & Zaharia 2020, arXiv:2004.12832). The roughly 20k index entries are already the natural multi-vector label set. Owner queries fit the window easily, because the ITA description field is capped at 300 characters.\[30\]
- *Category:* adopt. *EV:* medium-low. *Confidence:* medium.

**C25 — Synthetic owner-style queries.**
- *Finding:* 517 codes are nobody's target. LLM-generated queries conditioned on code text and few-shot owner examples from the training sub-part are cheap (InPars, Bonifacio et al. 2022, arXiv:2202.05144; Promptagator, Dai et al. 2022, arXiv:2209.11755; GPL, Wang et al. 2022, arXiv:2112.07577). arXiv:2507.21112 generates synthetic NAICS business descriptions the same way.\[31\] Evidence for this domain is thin.
- *Category:* adopt. *EV:* medium. *Confidence:* medium-low.

## Improvements ranked by expected value

1. **Train on owner text** (extend scope; C2). Build a grouped training sub-part from part 0, plus older-vintage ITA records mapped through the concordances, excluding any description that hashes to part 1. Clean labels with confident learning (Northcutt et al. 2021, arXiv:1911.00068).
2. **Repair the split and the copy filter before any candidate read** (fix an error; C3, C4).
3. **Gold audit sample and copied-pair consistency check** (extend scope; C20). This gives the noise ceiling and makes every MRR interpretable.
4. **Decision redesign** (fix an error; C5–C7, C19, C21): Hit@k for the shipped artifact, $n_{\mathrm{eff}}$-based power, superiority plus a practical threshold on the point estimate, and a select/screen split of part 0.
5. **Reference parity** (fix an error; C8, C17): E16 re-selected on S4 as a control, BM25 and k-NN lexical references, and frozen full-width embedders.
6. **Full-width hybrid retrieval with live full softmax** (adopt; C9, C13); no projection.
7. **Rerank stage** (adopt; C1): a cross-encoder trained on the owner sub-part, or an LLM listwise reranker over the top 20–50.
8. **Ablations that remove harm** (fix or adopt; C11, C12, C16): drop exclusions from the code text, set $w_{\mathrm{code}} = 0$, drop hyperbolic.
9. **Exact-match lookup layer** (adopt; C22).
10. **Synthetic queries; multi-vector labels** (adopt; C24, C25).
11. **Whole-code held-out diagnostic** (extend scope; S3-Q3).
12. **Correct the hyperbolic-vs-flat count** (fix an error; C15).

## Answers to the open questions

**S1-Q1.** Neither target, for retrieval. Make the code–code term optional and ablate it (C12). An information-content target from the classification alone (Resnik 1995, arXiv:cmp-lg/9511007; Lin 1998; Jiang & Conrath 1997, arXiv:cmp-lg/9709008) is almost monotone in LCA depth on this near-uniform tree, so it mostly reweights the edge count. Low expected value. If you keep a structural target, derive it from owner confusions on the training sub-part.

**S1-Q2.** Cross-reference phrases are acceptable auxiliary queries, but they are not owner-like. Ranked sources:
1. ITA owner text (training sub-part plus older vintages).
2. LLM-synthesized owner-style queries.
3. Census concordances and prior-vintage index entries.
4. SAM.gov registrations: self-declared NAICS plus free text, noisy.
5. SEC filings: SIC with business descriptions, firm-level and multi-industry, so a domain mismatch.
6. PPP loans and EPA FRS: codes with almost no description text; low value.

Survey write-ins (Economic Census, ACS) are the best source but restricted. ACS has a public-use sample of occupation and industry write-ins, used by the occupational autocoding paper at https://occautocoder.com/static/paper/occupation_autocoding_May2024.pdf. \[32\] It carries Census industry codes, usable after crosswalk at coarse levels.

**S1-Q3.** Neither centrality summaries nor chunk averaging. Use multi-vector label representations with max-sim (C24), and drop exclusions from the code document (C11). A longer-window backbone matters only if you keep single-vector codes.

**S1-Q4.** No, for retrieval. Candidates are six-digit only, and masking affects only the code–code term, which should itself be ablated.

**S2-Q1.** In order: a full-width hybrid shortlist (BM25 plus a fine-tuned modern bi-encoder trained on owner text), then a cross-encoder or LLM listwise reranker over the top 20–50, emitting a calibrated shortlist with sector fallback. LLM classification without retrieval is dominated (arXiv:2507.21112). Hierarchical decoding gives about 1–2 points in occupation coding, according to a 2026 survey citing 2024 work (arXiv:2606.02004).\[11\] That is secondhand and low priority.

**S2-Q2.** At level 6 your softmax already is the full six-digit softmax, so it is sound. For coarse queries, use descendant sets (C10). A hierarchical softmax is a speed device; it is unnecessary at 1,012 labels.

**S2-Q3.** It is not the accepted approximation at this scale. Encode the codebook live every step (C9).

**S2-Q4.** Give each architecture its own small learning-rate × budget grid with equal search budget. Select on a sub-part. Report learning curves and expected maximum validation performance (Dodge et al. 2019). Lengthen patience. Compare at each arm's tuned optimum, never at a shared schedule.

**S2-Q5.** No published evidence that I could find. The theory concerns tree reconstruction, and the positive text results (HiT) are on hierarchy tasks. Your own data are negative. Drop it for text-to-code (C16).

**S3-Q1.** Keep S3 only as a cheap smoke test during training: report it, never select on it. As a diagnostic of the owner gap it is now superseded by S4's copied versus non-copied split.

**S3-Q2.** No. Since S3 decides nothing, the effort belongs in S4's near-copy filter (C4).

**S3-Q3.** Yes, as a separate diagnostic. Hold out whole codes together with their examples fields. Value rises with the coming vintage change, but this is low priority relative to items 1–5 above.

**S4-Q1.** No. Decide on six-digit Hit@k at the display length (C19). Report coarse-level matches and an LCA-based hierarchical F, but do not let them decide. Self-reported six-digit labels are forced (ITA requires six digits), so coarse credit mostly rewards matching noisy labels.

**S4-Q2.** Yes. Apply S3's trigram-Jaccard ≥ 0.9 rule against titles and index entries of all three vintages, plus an embedding-similarity screen with a manually audited threshold. Whether enough pairs remain is unknown. Compute the remaining $n_{\mathrm{eff}}$ before fixing δ (C5, C6).

**S4-Q3.** Owners, i.e. frequency weighting, because that is the deployment estimand. Pre-register it. Pair it with an exact-match lookup so that the frequent-description advantage is not credited to the encoder (C22).

**S4-Q4.** The published figures are in the positioning table. I found no public benchmark of owner-written NAICS text with codes. ITA is itself public, so publishing your split rule, hashes and filters would make S4 the benchmark. Nearest comparators: BEACON's top-10 of 0.781 on held-out Economic Census write-ins and 0.920 in its comparison with the Census Autocoder (Dumbacher et al., JDS 2025), and ACS LLM occupation coding at 81% top-1 and 96% top-5.\[5\]

**S4-Q5.** No. Under plausible variance, 80% power needs a true gain of about 0.04–0.05 MRR per stage, and less than that jointly across validation and sealed (C5).

**S5-Q1.** In order: (i) strengthened baselines (BM25, entry-level k-NN, frozen full-width modern embedders), (ii) a full-width fine-tuned bi-encoder with live softmax, (iii) rerankers. LLM-only classification and hierarchical decoding come last.

**S5-Q2.** OFAT is not defensible given the interactions (C14, C23). Use a few pre-registered whole pipelines with equal tuning budgets, then a confirmation on a held-back sub-part.

**S5-Q3.** Split part 0 into select and screen sub-parts (C18). Count and log every configuration read. Treat the screen as a filter and the sealed read as the only confirmatory test (C21). If a third partition is unacceptable, cross-fitting (K-fold over description groups inside part 0) bounds the optimism at K times the compute.

**S10-Q1.** The unit stage with shared draws is sound. The seed stage is not (C7). Test the shipped checkpoint or ensemble with the unit bootstrap only. If you must make recipe-level claims, use paired seeds with a random-effects model (seed as a random effect, description clusters as a random effect) or a paired permutation test over clusters.

**S10-Q2.** For text-to-code, derive the margin from operational value: for example, the Hit@10 gain that would cut manual review by a fixed share. Absent that, use superiority (lower bound > 0) plus a point-estimate threshold ≥ δ. Requiring the lower bound to exceed δ triples the sample-size burden for little benefit, because switching coders is cheap and reversible.

**S10-Q3.** Use the select/screen sub-part split. The reusable-holdout or Ladder mechanisms (Dwork et al. 2015; Blum & Hardt 2015) are suitable if reads must stay adaptive.

**S10-Q4.** No. The rules should reflect switching costs and downstream risk, which differ across artifacts. What must be shared is the inference core and its honesty: effective sample sizes, artifact-level tests, and declared screens.

**Top-Q1 (text-to-code part).** Separating the artifacts is sound, and retrieval loses nothing by abandoning the shared low-dimensional space. ITA owner text is the right judge population, but self-reported codes are not the right truth without a gold audit (C20).

**Top-Q2.** For text-to-code, three conditions matter: (a) training text independent of the judge; (b) validation independent of sealed, which C3 currently breaks; (c) no relatedness features (S8/S9, built from the same filings) entering a text-to-code candidate. Checks: fuzzy-duplicate and employer overlap counts across parts, the sealed statistic with overlapping units excluded, and a declared ban on S9 features in text-to-code candidates.

**Top-Q3.** The artifact should become a hybrid retrieve-then-rerank coder trained on owner text, with an exact-match layer and a calibrated shortlist. Yes, train on owner text. To coexist with the existing parts, sub-hash part 0 into train, select and screen sub-parts on the corrected grouping key. Leave part 1 untouched. Admit older-vintage records only when their description falls in the training sub-part.

**Top-Q6.** Three 5% margins are coherent only as labels. For text-to-code, a 5% relative MRR margin under a lower-bound-above-δ rule is an under-powered superiority test (C5). Principled alternative: superiority plus an operational threshold on Hit@k.

**Top-Q7.** The gold-coded audit sample of headline pairs. It sets the noise ceiling, validates the self-report assumption, and lets every arm be scored against truth. Second: near-copy filtering (C4). Third: codes held out of retrieval training.

## Checked and found sound

- The Euclidean and half-angle hyperbolic distance identities.
- $d r / d\nu = \operatorname{sech}^2(\nu/R) \approx 0.61$ at r = 5.
- $D^{\ast}$ values {2, 4, 6, 8, 10} for six-digit pairs, and 2,256,750 pairs.
- Entry roles summing to 20,373.
- 7,200 + 3,860 − 21 = 11,039, and 9,780 queries at level 6.
- 87 steps of 126–127 queries with 24–25 anchors.
- Summary shares: 7.7%, 9.9%, 43%.
- 1,449 + 662 + 14 = 2,125 descriptions; 1,075 examples fields present.
- 939 S3 units.
- The 6.8% headline share.
- Every entry in the gap table matches the component means, and the 0.031/0.030 thresholds.
- δ ≈ 0.0225.
- 72 ordered comparisons.
- The margin-before-candidate log rule.
- The ties-against-truth convention.
- Salt-invariant part assignment.

The task-term design (full six-digit candidates plus referring codes) is sound in principle.

## Caveats

- Production accuracies are on different populations and label standards; none is a like-for-like benchmark for ITA.
- I found no study that measures six-digit accuracy of ITA self-reported NAICS directly. The noise range in C20 is inference.
- An ONS business-register vs BRES SIC mismatch figure of 6.7% at the 4-digit level was seen only as a search snippet and is not used.
- The power numbers in C5 rest on stated assumptions; recompute them with your measured per-cluster SD and $n_{\mathrm{eff}}$.
- Some method citations (Karpukhin, Xiong, MoCo, cross-batch memory, GradCache, Dodge, Mosbach, Musgrave, Bouthillier, Dwork, Blum–Hardt, Cawley–Talbot, Kiritchenko, Kosmopoulos, Lewis, Elangovan, Northcutt, InPars, Promptagator, GPL, Resnik, Lin, Jiang–Conrath, Nickel–Kiela, Sala, ColBERT, RankGPT) are given from their standard arXiv identifiers and were not re-fetched in this pass.

## Sources

1. [Privacy Preserving Autocoders](https://statspolicy.gov/assets/fcsm/files/docs/2024-conference-docs/F/F2.4_Williams.pdf)
2. [1 — U.S. BUREAU OF LABOR STATISTICS • bls.gov NLP in Practice:](https://www.census.gov/fedcasic/fc2024/pdf/2cFedCASIC2024_Roundtable_Applying_NLP_to_Survey_Text_Data.pdf)
3. [GitHub - uscensusbureau/BEACON: Business Establishment Automated Classification of NAICS · GitHub](https://github.com/uscensusbureau/BEACON)
4. [Publication 1500 (Rev. 6-2025)](https://www.irs.gov/pub/irs-access/p1500_accessible.pdf)
5. [Results from Merged IRS and ACS Write-Ins - Census.gov](https://www2.census.gov/library/working-papers/2024/demo/sehsd-wp2024-26.pdf)
6. [Use of Large Language Models (LLM) for Occupational Classification: An example of Early Learning & Child Care (ELCC) Workers](https://ijpds.org/index.php/ijpds/article/view/3367)
7. [Office for National Statistics: Survey Assist - GOV.UK](https://www.gov.uk/algorithmic-transparency-records/office-for-national-statistics-survey-assist)
8. [classifAI: Embedding AI tools into survey operations and ...](https://unece.org/sites/default/files/2025-05/DC2025_S1_UK_Weldon_A_P.pdf)
9. [(PDF) Machine Learning for Occupation Coding—A Comparison Study](https://www.researchgate.net/publication/345773611_Machine_Learning_for_Occupation_Coding-a_Comparison_Study)
10. [Machine learning for occupation coding - a comparison study](https://iab.de/en/publications/publication/?id=10811563)
11. [Machine Learning for Coding Retail Product Names to Consumer-Price Categories: A Rule-plus-Bag-of-Words Pipeline with Reliability-Weighted Human-in-the-Loop Labeling](https://arxiv.org/pdf/2606.02004)
12. [In-Context Learning for Extreme Multi-Label Classification](https://arxiv.org/pdf/2401.12178v1)
13. [ICXML: An In-Context Learning Framework for Zero-Shot Extreme Multi-Label Classification](https://arxiv.org/pdf/2311.09649)
14. [Reveal Presents NAICS Search Research at JSM 2024 — Reveal Global Consulting](https://www.revealgc.com/news/jsm-2024)
15. [Matryoshka Representation Learning](https://arxiv.org/html/2205.13147v4)
16. [OSHA Injury Tracking Application 300A Data Dictionary](https://www.osha.gov/sites/default/files/ITA_Data_Dictionary.pdf)
17. [Injury Tracking Application (ITA) Data Users Guide](https://www.osha.gov/sites/default/files/ITA_data_users_guide.pdf)
18. [With Little Power Comes Great Responsibility - ACL Anthology](https://aclanthology.org/2020.emnlp-main.745/)
19. [Making Better Mistakes: Leveraging Class Hierarchies With Deep Networks \[Quick Review\]](https://liner.com/review/making-better-mistakes-leveraging-class-hierarchies-with-deep-networks)
20. [No Cost Likelihood Manipulation at Test Time for Making Better Mistakes in Deep Networks](https://arxiv.org/html/2104.00795)
21. [Attachment P Department of Commerce United States Census Bureau](https://www.reginfo.gov/public/do/DownloadDocument?objectID=148773901)
22. [On the Theoretical Limitations of Embedding-Based Retrieval](https://arxiv.org/pdf/2508.21038)
23. [Paper page - Language Models as Hierarchy Encoders](https://huggingface.co/papers/2401.11374)
24. [Ensemble Modeling Techniques for NAICS Classification in ...](https://www2.census.gov/library/working-papers/2024/econ/ensemble-modeling-techniques-for-naics-classification-economic-census.pdf)
25. [ADEP WORKING PAPER SERIES Industry Self-Classification in the Economic Census](https://www2.census.gov/library/working-papers/2024/econ/industry-self-classification-economic-census.pdf)
26. [Frequently Asked Questions](https://www.osha.gov/injuryreporting/faqs)
27. [This PDF is a selection from a published volume from the](https://www.nber.org/system/files/chapters/c14278/c14278.pdf)
28. [Statistics and Public Policy (Jan 2022)](https://doaj.org/article/2d0c69e7a11c4177bb95a5b87f661d6b)
29. [1 Matching Survey of Occupational Injuries and Illnesses Frame Data](https://www.bls.gov/iif/data-quality-research/norc-fy2019-data-matching-final-report.pdf)
30. [Injury Tracking Application CSV Documentation Page 1 of 8](https://www.osha.gov/sites/default/files/osha_ita-estab-and-summary-csv-documentation_revised.pdf)
31. [InsurTech innovation using natural language processing](https://arxiv.org/pdf/2507.21112)
32. [From Job Descriptions to Occupations: Using Neural Language Models to](https://occautocoder.com/static/paper/occupation_autocoding_May2024.pdf)
