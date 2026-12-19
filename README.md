# neuro_mcp

[![tests](https://github.com/suvrazastrovision/neuro_mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/suvrazastrovision/neuro_mcp/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![MCP](https://img.shields.io/badge/MCP-server-6E56CF)](https://modelcontextprotocol.io)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Eval AUROC 1.0](https://img.shields.io/badge/eval%20AUROC-1.0-2EA44F)](evals/results.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25417740.svg)](https://doi.org/10.5281/zenodo.25417740)
[![Paper: technical report](https://img.shields.io/badge/paper-technical%20report%20%28PDF%29-B31B1B?logo=adobeacrobatreader&logoColor=white)](docs/neuro_mcp_technical_report.pdf)

An [MCP](https://modelcontextprotocol.io) server for screening proteins as **CSF or blood biomarkers of neurological disease**. Give it a gene or protein name (e.g. `GFAP`, `tau`, `neurofilament light`). It queries six public databases for brain expression, blood/CSF detectability, disease associations, papers and clinical trials. It returns structured JSON and a 0–100 score in which every number has a reason and a source link.

Built for researchers and AI assistants triaging biomarker candidates in Alzheimer's, Parkinson's, ALS, MS, FTD, TBI and Huntington's disease.

Paper: [*neuro_mcp: A Model Context Protocol Server for Transparent, Source-Linked Screening of Fluid Biomarker Candidates in Neurological Disease*](docs/neuro_mcp_technical_report.pdf) (technical report, PDF).

> Research evidence summary only; not for diagnosis or clinical decisions.

## How it works

```mermaid
flowchart LR
    U["AI assistant"] -- MCP --> S["server.py<br/>6 tools"]
    S --> D["sources/<br/>6 databases"]
    D --> SC["scoring.py<br/>0–100 score"]
    SC --> O["JSON result<br/>+ source URLs"]
```

Databases: UniProt · Human Protein Atlas · PRIDE · Open Targets · PubMed · ClinicalTrials.gov (queried in parallel, cached 7 days).

| Path | Role |
|---|---|
| [`server.py`](server.py) | MCP server and the 6 tools |
| [`sources/`](sources) | One client per database |
| [`scoring.py`](scoring.py) | Biomarker score from the evidence |
| [`config.py`](config.py) | Diseases, weights, API URLs |
| [`evals/`](evals) | Benchmark of known biomarkers vs controls |
| [`tests/`](tests) | Unit tests (mocked) and live tests |

## Setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optional: `NCBI_API_KEY` raises the [PubMed rate limit](https://www.ncbi.nlm.nih.gov/books/NBK25497/).

## Run

- **Inspector:** `.\.venv\Scripts\mcp.exe dev server.py`
- **VS Code:** open the folder; [`.vscode/mcp.json`](.vscode/mcp.json) registers `neuro-biomarkers`.
- **Claude Desktop:** add to `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{ "mcpServers": { "neuro-biomarkers": {
    "command": "C:\\path\\to\\neuro_mcp\\.venv\\Scripts\\python.exe",
    "args": ["C:\\path\\to\\neuro_mcp\\server.py"] } } }
```

## Tools

| Tool | Returns |
|---|---|
| `resolve_protein(name)` | UniProt accession, Ensembl ID, synonyms, location, secreted |
| `brain_expression(gene)` | HPA tissue specificity, brain regions, brain cell types |
| `fluid_detectability(gene)` | Blood (HPA) and CSF (PRIDE): yes / no / unknown |
| `disease_associations(gene, diseases?)` | Open Targets scores for in-scope diseases |
| `find_evidence(gene, disease?)` | PubMed count + 5 recent papers; related trials |
| `biomarker_profile(name, disease?)` | All of the above, a 0–100 score and limitations |

Diseases: Alzheimer's, Parkinson's, ALS, multiple sclerosis, frontotemporal dementia, traumatic brain injury, Huntington's ([`config.py`](config.py)).

## Example

Ask your assistant *"Is GFAP a good blood biomarker for Alzheimer's disease?"* It calls `biomarker_profile("GFAP", "Alzheimer's disease")`, which returns this live output from 2026-12-19:

```
## GFAP (Glial fibrillary acidic protein), UniProt P14136
Score 77.9/100: strong candidate (confidence high, data coverage 100%)

- brain_specificity (30%): 30.0. HPA: 'Tissue enriched' with brain among elevated
  tissues (brain). Strong cell-type signal: Astrocytes (800.6 nCPM).
- fluid_detectability (25%): 25.0. blood: yes; CSF: yes.
- disease_association (25%): 3.1. Max Open Targets association 0.124 (Alzheimer's disease).
- literature_trials (20%): 19.83. 921 PubMed articles, 138 ClinicalTrials.gov studies.
```

Each claim in the JSON carries its source (trimmed; the full response has 31 source URLs):

```json
{
  "fluid_detectability": {
    "detectable_in_blood": "yes",
    "plasma_measurements": [{"method": "mass spectrometry", "value": 67000000.0, "unit": "pg/L",
      "source_url": "https://www.proteinatlas.org/ENSG00000131095-GFAP/blood"}]
  },
  "evidence": {
    "literature": {"count": 921, "top_recent": [{"pmid": "42668129", "year": 2027,
      "title": "Analytical validation and clinical performance of a chemiluminescence immunoassay panel for plasma biomarkers in Alzheimer's disease ...",
      "source_url": "https://pubmed.ncbi.nlm.nih.gov/42668129/"}]},
    "trials": {"count": 138, "trials": [{"nct_id": "NCT06304883", "status": "TERMINATED",
      "phases": ["PHASE3"], "source_url": "https://clinicaltrials.gov/study/NCT06304883"}]}
  },
  "disclaimer": "Research evidence summary only; not for diagnosis or clinical decisions."
}
```

## Score

| Component | Weight | Based on |
|---|---|---|
| Brain specificity | 30% | HPA tissue category, cell-type signal |
| Fluid detectability | 25% | Blood/CSF evidence × brain specificity |
| Disease association | 25% | Max Open Targets score |
| Literature & trials | 20% | Log PubMed count, trial count |

Labels: ≥ 60 strong · ≥ 40 possible · else weak. Missing data lowers confidence; it is never counted as zero. Details: [`scoring.py`](scoring.py).

## Evals

Benchmark of [10 established neuro fluid biomarkers and 10 non-neural controls](evals/benchmark.json), fixed before the first run:

| Method | AUROC | Accuracy |
|---|---|---|
| **neuro_mcp score** (cut-off 40) | **1.0** | **95%** |
| PubMed count only (best cut-off) | 0.61 | 65% |

Mean score: biomarkers 71.5, controls 21.7. All 20 profiles were fully sourced. Counting papers alone can't separate the groups, because albumin and haptoglobin are as heavily published as GFAP. Combining brain origin with fluid evidence does separate them.

The one miss is CHI3L1 (YKL-40, 28.5), which HPA does not class as brain-specific. The margin over the top control (ALB, 28.4) is thin. Per-gene results: [`evals/results.md`](evals/results.md). Re-run: `python evals/run_eval.py`.

## Sources

- **[UniProt](https://www.uniprot.org)**: protein identity, synonyms, subcellular location, secretion · CC BY 4.0 · [`sources/uniprot.py`](sources/uniprot.py)
- **[Human Protein Atlas](https://www.proteinatlas.org)**: brain expression, cell types, blood concentration · CC BY-SA 3.0 · [`sources/hpa.py`](sources/hpa.py)
- **[Open Targets](https://platform.opentargets.org)**: gene–disease association scores · CC0 · [`sources/opentargets.py`](sources/opentargets.py)
- **[PRIDE](https://www.ebi.ac.uk/pride)**: human CSF proteomics projects · EMBL-EBI terms · [`sources/pride.py`](sources/pride.py)
- **[PubMed](https://pubmed.ncbi.nlm.nih.gov)**: biomarker literature count and recent papers · NLM terms · [`sources/pubmed.py`](sources/pubmed.py)
- **[ClinicalTrials.gov](https://clinicaltrials.gov)**: trials in in-scope diseases · public domain · [`sources/trials.py`](sources/trials.py)

Responses are cached on disk for 7 days.

## Limitations

- **PRIDE** searches project text, not identified proteins, and often exceeds the 20 s limit, so CSF is often "unknown".
- **Open Targets** measures genetic links, not biomarker performance.
- **Name matching** in PubMed and ClinicalTrials.gov can miss papers or catch unrelated ones.
- **MS and TBI** use the closest Open Targets terms ([`config.py`](config.py)).

## Tests

```powershell
.\.venv\Scripts\ruff.exe check .                  # lint
.\.venv\Scripts\python.exe -m pytest              # unit tests (mocked, no network; runs in CI)
.\.venv\Scripts\python.exe -m pytest -m live      # live tests against the real APIs (slow)
.\.venv\Scripts\python.exe evals\run_eval.py      # benchmark eval, writes evals/results.md
```

## Contribution

- **Concept, scientific direction and design:** [Suvra Nath](https://github.com/suvrazastrovision), who conceived the project, defined the biomarker evaluation framework, and directed its design and validation.
- **Software development support:** [Claude Code](https://claude.com/claude-code) (Anthropic), used as an AI coding assistant for implementation, testing and documentation under the author's direction.

© 2026 Suvra Nath. Released under the [GPL-3.0 license](LICENSE).
