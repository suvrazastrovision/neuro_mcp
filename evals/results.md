# neuro_mcp benchmark

Run 2026-12-19 with `python evals/run_eval.py` on 10 established neuro fluid biomarkers and 10 non-neural controls ([`benchmark.json`](benchmark.json), fixed before the first run).

| Method | AUROC | Accuracy |
|---|---|---|
| neuro_mcp score (cut-off 40) | 1.0 | 95% |
| PubMed count only (best cut-off) | 0.61 | 65% |

Mean score: biomarkers 71.5, controls 21.7. Fully sourced profiles: 20/20. Mean data coverage 99%; PRIDE unavailable in 14/20; mean 15.3 s per profile.

| Gene | Group | Score | Label | Brain | Fluid | Disease | Lit/trials | PubMed (symbol) | Why |
|---|---|---|---|---|---|---|---|---|---|
| SNCA | biomarker | 80.1 | strong candidate | 25.5 | 21.25 | 18.95 | 14.4 | 60 | [Alpha-synuclein in CSF for Parkinson's and Lewy body disease](https://pubmed.ncbi.nlm.nih.gov/39620839/) |
| MAPT | biomarker | 78.2 | strong candidate | 21.0 | 17.5 | 19.71 | 20.0 | 158 | [Tau (total and phosphorylated) in CSF and plasma, Alzheimer's disease](https://pubmed.ncbi.nlm.nih.gov/38986861/) |
| GFAP | biomarker | 78.1 | strong candidate | 30.0 | 25.0 | 3.1 | 20.0 | 2653 | [Astrocyte marker; plasma GFAP in Alzheimer's disease and TBI](https://pubmed.ncbi.nlm.nih.gov/34838239/) |
| S100B | biomarker | 77.9 | strong candidate | 30.0 | 25.0 | 2.88 | 20.0 | 1410 | [Glial S100B in serum after brain injury](https://pubmed.ncbi.nlm.nih.gov/39419070/) |
| SNAP25 | biomarker | 76.0 | strong candidate | 30.0 | 25.0 | 3.47 | 17.53 | 156 | [SNAP-25 in CSF: synaptic degeneration](https://pubmed.ncbi.nlm.nih.gov/33803217/) |
| NEFL | biomarker | 75.8 | strong candidate | 28.5 | 23.75 | 3.53 | 20.0 | 88 | [Neurofilament light: axonal injury marker in CSF and blood](https://pubmed.ncbi.nlm.nih.gov/34838239/) |
| TREM2 | biomarker | 74.7 | strong candidate | 24.0 | None | 14.69 | 17.37 | 271 | [Soluble TREM2 in CSF: microglial activation](https://pubmed.ncbi.nlm.nih.gov/40247363/) |
| UCHL1 | biomarker | 73.9 | strong candidate | 28.5 | 23.75 | 3.13 | 18.53 | 462 | [Neuronal UCH-L1 in blood after brain injury and stroke](https://pubmed.ncbi.nlm.nih.gov/30276272/) |
| NRGN | biomarker | 71.8 | strong candidate | 30.0 | 25.0 | 2.99 | 13.8 | 43 | [Neurogranin in CSF: synaptic marker in Alzheimer's disease](https://pubmed.ncbi.nlm.nih.gov/35286590/) |
| CHI3L1 | biomarker | 28.5 | weak/limited evidence | 3.0 | 2.5 | 3.01 | 20.0 | 378 | [YKL-40 in CSF: glial inflammation marker](https://pubmed.ncbi.nlm.nih.gov/27068280/) |
| ALB | control | 28.4 | weak/limited evidence | 3.0 | 2.5 | 2.9 | 20.0 | 1117 | Albumin, liver, most abundant plasma protein |
| HP | control | 28.3 | weak/limited evidence | 3.0 | 2.5 | 2.84 | 20.0 | 1064 | Haptoglobin, liver |
| APOA1 | control | 27.2 | weak/limited evidence | 3.0 | 2.5 | 2.89 | 18.8 | 542 | Apolipoprotein A-I, liver and intestine |
| INS | control | 25.7 | weak/limited evidence | 3.0 | 2.5 | 3.01 | 17.17 | 247 | Insulin, pancreatic beta cells |
| FGA | control | 25.3 | weak/limited evidence | 3.0 | 2.5 | 4.72 | 15.12 | 89 | Fibrinogen alpha, liver |
| CKM | control | 22.1 | weak/limited evidence | 3.0 | 2.5 | 6.13 | 10.43 | 90 | Muscle creatine kinase |
| SERPINA1 | control | 20.5 | weak/limited evidence | 3.0 | 2.5 | 2.12 | 12.93 | 103 | Alpha-1 antitrypsin, liver |
| HBB | control | 17.4 | weak/limited evidence | 3.0 | 2.5 | 1.31 | 10.56 | 53 | Haemoglobin beta, red blood cells |
| PRSS1 | control | 12.7 | weak/limited evidence | 3.0 | 2.5 | 0.27 | 6.89 | 13 | Trypsin-1, pancreas |
| AMY2A | control | 9.8 | weak/limited evidence | 3.0 | 2.5 | 1.06 | 3.26 | 4 | Pancreatic amylase |

## Notes

- **Margin:** lowest biomarker CHI3L1 (28.5) vs highest control ALB (28.4).
- **Miss: CHI3L1** (biomarker, 28.5). Brain: HPA: 'Low tissue specificity'; brain is not an elevated tissue (elevated: none). Fluid: blood: yes; CSF: yes; weighted by brain specificity 0.1, since a brain-disease fluid marker must come from the brain.
- **TREM2: no fluid score.** Detectability unknown in both blood and CSF.
- **Baseline:** raw PubMed count for the gene symbol; controls such as albumin and haptoglobin are heavily published, so literature volume alone does not identify brain biomarkers.
- **Caveats:** 20 genes is a small set, and the biomarkers were chosen as well-known examples, so these numbers show the score behaves sensibly rather than how it performs on new candidates.
