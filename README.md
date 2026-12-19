# neuro_mcp

[MCP](https://modelcontextprotocol.io) server that scores a human protein (e.g. GFAP, NEFL, MAPT) as a candidate **CSF/blood biomarker** for neurological diseases. Every claim links to its source.

> Research evidence summary only; not for diagnosis or clinical decisions.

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

## Score

| Component | Weight | Based on |
|---|---|---|
| Brain specificity | 30% | HPA tissue category, cell-type signal |
| Fluid detectability | 25% | Blood/CSF evidence × brain specificity |
| Disease association | 25% | Max Open Targets score |
| Literature & trials | 20% | Log PubMed count, trial count |

Labels: ≥ 60 strong · ≥ 40 possible · else weak. Missing data lowers confidence; it is never counted as zero. Details: [`scoring.py`](scoring.py).

Live check (`pytest -m live`): NEFL 75.8, GFAP 78.1, MAPT 78.2, ALB 28.4, HBB 17.4.

## Sources

[UniProt](https://www.uniprot.org) (CC BY 4.0) · [Human Protein Atlas](https://www.proteinatlas.org) (CC BY-SA 3.0) · [Open Targets](https://platform.opentargets.org) (CC0) · [PRIDE](https://www.ebi.ac.uk/pride) · [PubMed](https://pubmed.ncbi.nlm.nih.gov) · [ClinicalTrials.gov](https://clinicaltrials.gov)

Responses are cached for 7 days.

## Limitations

- **PRIDE** searches project text, not identified proteins, and often exceeds the 20 s limit, so CSF is often "unknown".
- **Open Targets** measures genetic links, not biomarker performance.
- **Name matching** in PubMed and ClinicalTrials.gov can miss papers or catch unrelated ones.
- **MS and TBI** use the closest Open Targets terms ([`config.py`](config.py)).

## Develop

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest           # mocked
.\.venv\Scripts\python.exe -m pytest -m live   # real APIs
```
