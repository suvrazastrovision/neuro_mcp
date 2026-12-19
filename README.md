# Neuro Biomarker Profiler (MCP server)

An [MCP](https://modelcontextprotocol.io) server that takes a human gene or protein name
(GFAP, NEFL, MAPT, SNCA, ...) and returns an evidence profile of how good a candidate
**fluid biomarker** (CSF or blood) it is for neurological diseases. Every claim carries a
source URL.

> **Research evidence summary only; not for diagnosis or clinical decisions.**
> The server reports published evidence. It never gives a diagnosis or clinical advice.

## Setup (Windows)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Python 3.10+ is required. The MCP SDK is pinned to `mcp<2`: version 2 renamed
`mcp.server.fastmcp.FastMCP`, which this server uses.

Optional environment variables:

- `NCBI_API_KEY`: raises the PubMed rate limit from 3 to 10 requests per second.
- `NEURO_BIOMARKER_CACHE`: cache directory (default `.cache/` next to `server.py`).
- `NEURO_BIOMARKER_NO_CACHE`: set to any value to turn the 7-day disk cache off.

## Running

MCP Inspector (opens a browser UI where you can call each tool):

```powershell
.\.venv\Scripts\mcp.exe dev server.py
```

Direct (stdio, as clients run it): `.\.venv\Scripts\python.exe server.py`.
Logs go to stderr only; stdout carries the MCP protocol.

### VS Code

`.vscode/mcp.json` is included. Open this folder in VS Code, open **MCP: List Servers**
from the command palette, and start `neuro-biomarkers`. The tools then appear in Copilot
Chat agent mode.

### Claude Desktop

Add to `%APPDATA%\Claude\claude_desktop_config.json` (use your own absolute path):

```json
{
  "mcpServers": {
    "neuro-biomarkers": {
      "command": "C:\\path\\to\\mcp_server2\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\mcp_server2\\server.py"]
    }
  }
}
```

Restart Claude Desktop after editing.

## Tools

All tools return structured JSON (pydantic models in `models.py`). A section whose
source fails is returned with `"status": "unavailable"` and an `error`, and never breaks
the rest of the result.

### `resolve_protein(name)`

Name → UniProt accession, Ensembl gene ID, symbol, full name, synonyms, subcellular
location, secreted (yes/no/unknown). An exact gene symbol wins over synonyms (`ALB`
gives albumin, not FBF1, which lists ALB as a synonym). If a free-text name matches
several entries, `status` is `"ambiguous"` and `candidates` lists them.

```json
// resolve_protein("tau")
{"status": "ok", "accession": "P10636", "gene_symbol": "MAPT",
 "ensembl_gene_id": "ENSG00000186868", "secreted": "yes",
 "subcellular_locations": ["Cytoplasm, cytosol", "Cell membrane", "..."],
 "source_urls": ["https://www.uniprot.org/uniprotkb/P10636/entry"]}
```

### `brain_expression(gene)`

Human Protein Atlas: RNA tissue-specificity category, nTPM in 11 brain regions, nCPM in
brain cell types (excitatory/inhibitory/other neurons, astrocytes, oligodendrocytes,
OPCs, microglia), and `brain_enriched` (brain is among the tissues HPA lists as
enriched, group enriched or enhanced).

```json
// brain_expression("GFAP")
{"tissue_specificity": "Tissue enriched", "tissue_specificity_tissues": ["brain"],
 "brain_enriched": true,
 "brain_cell_types": [{"name": "Astrocytes", "value": 800.6, "unit": "nCPM",
   "source_url": "https://www.proteinatlas.org/ENSG00000131095-GFAP/single+cell"}, "..."]}
```

### `fluid_detectability(gene)`

- **Blood:** HPA blood concentration (immunoassay and/or mass spectrometry, pg/L) and
  HPA secretome class.
- **CSF:** human PRIDE proteomics projects whose sample is cerebrospinal fluid and whose
  metadata names the protein.

`detectable_in_blood` and `detectable_in_csf` are `"yes"`, `"no"` or `"unknown"`, each with
a reason. A missing entry is reported as `"unknown"`, never `"no"`.

```json
// fluid_detectability("GFAP")
{"detectable_in_blood": "yes", "blood_reason": "HPA reports a blood concentration (mass spectrometry).",
 "plasma_measurements": [{"method": "mass spectrometry", "value": 67000000.0, "unit": "pg/L",
   "source_url": "https://www.proteinatlas.org/ENSG00000131095-GFAP/blood"}],
 "detectable_in_csf": "yes", "csf_projects": [{"accession": "PXD057276", "...": "..."}]}
```

### `disease_associations(gene, diseases=None)`

Open Targets overall and per-data-type association scores for the in-scope diseases
(optionally a subset). Names outside the scope are rejected.

```json
// disease_associations("GFAP", ["Alzheimer's disease"])
{"associations": [{"disease": "Alzheimer's disease", "disease_id": "MONDO_0004975",
  "overall_score": 0.124, "datatype_scores": [{"datatype": "literature", "score": 0.992},
  {"datatype": "rna_expression", "score": 0.117}],
  "source_url": "https://platform.opentargets.org/evidence/ENSG00000131095/MONDO_0004975"}]}
```

### `find_evidence(gene, disease=None)`

PubMed count and the 5 most recent articles for
`(<GENE> OR <UniProt synonyms>)[tiab] AND biomarker AND (CSF OR plasma OR serum)` (plus the
disease MeSH term if given). Synonyms shorter than 3 characters or purely numeric are
dropped; for NEFL the query includes `NFL` and `"NF-L"`, which match "NfL". Also returns
ClinicalTrials.gov studies that mention the protein, limited to the given disease or,
without one, to any in-scope disease.

```json
// find_evidence("GFAP", "Alzheimer's disease")
{"literature": {"count": 921, "top_recent": [{"pmid": "42918589", "year": 2027,
   "title": "Plasma p-tau181, Aβ1-42, and GFAP across Alzheimer's disease ...",
   "source_url": "https://pubmed.ncbi.nlm.nih.gov/42918589/"}, "..."]},
 "trials": {"count": 138, "trials": [{"nct_id": "NCT06304883", "status": "TERMINATED",
   "phases": ["PHASE3"], "source_url": "https://clinicaltrials.gov/study/NCT06304883"}, "..."]}}
```

### `biomarker_profile(name, disease=None)`

Runs all of the above concurrently and returns one report: `summary_markdown`, every
section, the score breakdown, `limitations`, `source_urls` and the disclaimer. Real
output summary for `biomarker_profile("GFAP", "Alzheimer's disease")` (2026-12-19). PRIDE
timed out in this run, so CSF is unknown and confidence is medium; in an earlier run
PRIDE answered, CSF was "yes" (2 human CSF projects) and the score was the same:

```
## GFAP (Glial fibrillary acidic protein), UniProt P14136
**Score 77.9/100: strong candidate** (confidence medium, data coverage 100%)

- brain_specificity (30%): 30.0. HPA: 'Tissue enriched' with brain among elevated tissues
  (brain). Strong cell-type signal: Astrocytes (800.6 nCPM).
- fluid_detectability (25%): 25.0. blood: yes; CSF: unknown (scored on blood only);
  weighted by brain specificity 1, since a brain-disease fluid marker must come from the brain.
- disease_association (25%): 3.1. Max Open Targets association 0.124 (Alzheimer's disease).
- literature_trials (20%): 19.83. 921 PubMed articles, 138 ClinicalTrials.gov studies.

Research evidence summary only; not for diagnosis or clinical decisions.
```

## Scoring method

Defined in `scoring.py`; weights and thresholds are in `config.py`.

- **Brain specificity, 30%.** HPA category when brain is an elevated tissue: tissue
  enriched 1.0, group enriched 0.85, tissue enhanced 0.7; otherwise 0.1. Add 0.1 (capped
  at 1.0) when one brain cell type has at least 4× the median cell-type level.
- **Fluid detectability, 25%.** Share of the *known* fluids (blood, CSF) in which the
  protein is detectable, **multiplied by the brain-specificity value**. A brain-disease
  fluid marker has to come from the brain, so an abundant blood protein made in the
  liver or marrow gets little credit for being in blood. An "unknown" fluid is left out,
  not counted as "no"; without brain data the multiplier is not applied.
- **Disease association, 25%.** Maximum Open Targets overall score across in-scope
  diseases (0–1, used as is). No association counts as 0; an unavailable API counts as
  missing data.
- **Literature and trials, 20%.** 70% log-scaled PubMed count (1000 papers = full;
  symbol plus UniProt synonyms) and 30% number of trials in in-scope conditions (10 = full).

The total is the weighted mean over the components **that have data**, scaled to 0–100,
so missing data is never treated as zero evidence. It lowers `coverage` and `confidence`
instead (high: all data present; medium: ≥ 70% of the weight; low: less) and is listed under
`limitations`. Labels: ≥ 60 strong candidate, ≥ 40 possible candidate, else
weak/limited evidence.

### Validation (`pytest -m live`)

Expected: NEFL, GFAP and MAPT ≥ 60; ALB and HBB < 40. Result on 2026-12-19: **all five
pass.**

| Protein | Total | Brain | Fluid | Disease | Literature/trials |
|---|---|---|---|---|---|
| NEFL | 75.8 | 28.5 | 23.75 | 3.5 | 20.0 |
| GFAP | 78.1 | 30.0 | 25.0 | 3.1 | 20.0 |
| MAPT | 78.2 | 21.0 | 17.5 | 19.7 | 20.0 |
| ALB | 28.4 | 3.0 | 2.5 | 2.9 | 20.0 |
| HBB | 17.4 | 3.0 | 2.5 | 1.3 | 10.6 |

The first version, which followed the original specification, failed for ALB (50.9) and
HBB (43.4). The weights were **not** changed. Three changes to the method fixed it, each
for a reason other than the test:

1. **Fluid score multiplied by brain specificity.** Before, albumin and haemoglobin got the
   full 25 fluid points for being abundant in blood.
2. **PubMed query includes UniProt synonyms.** Before, NEFL found 88 papers because papers
   write "NfL"; now it finds 3,732.
3. **Trials limited to in-scope conditions.** GFAP went from 639 to 326 studies, HBB from
   91 to 1. ALB still matches 649, because albumin is a routine lab measurement, so trials
   alone do not separate it.

Open Targets still barely separates fluid markers (GFAP 0.124 vs ALB 0.116), because it
measures causal and genetic links. It is kept at 25% as specified; MAPT scores higher
there mainly because of its genetics.

## Data sources, licences and attribution

- **UniProt** (CC BY 4.0): https://www.uniprot.org. The UniProt Consortium, *Nucleic
  Acids Res.*
- **Human Protein Atlas** (CC BY-SA 3.0): https://www.proteinatlas.org. Uhlén M. et al.
- **Open Targets Platform** (CC0 1.0): https://platform.opentargets.org.
- **PRIDE Archive** (EMBL-EBI terms of use; datasets under their own licences):
  https://www.ebi.ac.uk/pride.
- **PubMed / NCBI E-utilities** (NLM terms; abstracts may be copyrighted):
  https://pubmed.ncbi.nlm.nih.gov. Uses `NCBI_API_KEY` if set and keeps to NCBI rate limits.
- **ClinicalTrials.gov API v2** (public domain, U.S. NLM): https://clinicaltrials.gov.

Responses are cached on disk for 7 days per (source, query). Errors are never cached.

## Limitations

- **PRIDE searches project metadata only.** It cannot search by identified protein, and
  its `organisms_part` filter is ignored, so filtering is done client-side.
  `detectable_in_csf = "yes"` means a human CSF project *names* the protein. PRIDE
  answered in 110–184 s in testing; by design it gets one page of 25 projects under the
  20 s deadline with no timeout retries, so CSF is often `unavailable`.
- **Not every disease has an exact Open Targets term.** Open Targets has no plain
  multiple sclerosis or traumatic brain injury term. MS uses `EFO_0803536`
  ("multiple sclerosis symptom measurement", the parent of all MS subtypes) and TBI uses
  `MONDO_0043510` ("brain injury", which includes vascular injury and concussion).
- **HPA blood levels are a single reference value.** HPA reports one concentration for
  healthy plasma, with no disease-state values.
- **Name matching.** PubMed uses the symbol plus UniProt synonyms; names UniProt does
  not list are missed, and short synonyms such as `NFL` can match unrelated text.
  ClinicalTrials.gov matches the symbol anywhere in a record of an in-scope condition,
  including routine lab measurements such as albumin.
- **Not a clinical tool.** Scores rank research evidence; they are not
  diagnostic-accuracy metrics.

## Development

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest            # unit tests, mocked HTTP
.\.venv\Scripts\python.exe -m pytest -m live    # live validation (slow, needs network)
```

Project layout: `server.py` (FastMCP app and tools), `config.py`, `models.py`,
`scoring.py`, `cache.py`, `http_client.py` (shared HTTP helper; not named `http.py`, which
would hide the standard library's `http`), `sources/` (one client per API), `tests/`.
