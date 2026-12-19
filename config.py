"""Configuration: disease scope, scoring weights, API endpoints, HTTP and cache settings."""

from __future__ import annotations

import os
from pathlib import Path

# --- HTTP -------------------------------------------------------------------
HTTP_TIMEOUT_SECONDS = 20.0
HTTP_RETRIES = 2
HTTP_BACKOFF_SECONDS = 1.0
USER_AGENT = (
    "neuro-biomarker-mcp/0.1 (research evidence profiler; "
    "+https://github.com/modelcontextprotocol)"
)
NCBI_API_KEY = os.environ.get("NCBI_API_KEY") or None

# --- Cache ------------------------------------------------------------------
CACHE_DIR = Path(os.environ.get("NEURO_BIOMARKER_CACHE", Path(__file__).parent / ".cache"))
CACHE_TTL_SECONDS = 7 * 24 * 3600
CACHE_ENABLED = os.environ.get("NEURO_BIOMARKER_NO_CACHE") is None

# --- API base URLs ----------------------------------------------------------
UNIPROT_SEARCH_URL = "https://rest.uniprot.org/uniprotkb/search"
UNIPROT_ENTRY_URL = "https://www.uniprot.org/uniprotkb/{accession}/entry"
HPA_GENE_JSON_URL = "https://www.proteinatlas.org/{ensg}.json"
HPA_SEARCH_URL = "https://www.proteinatlas.org/api/search_download.php"
HPA_GENE_PAGE_URL = "https://www.proteinatlas.org/{ensg}-{symbol}"
OPENTARGETS_GRAPHQL_URL = "https://api.platform.opentargets.org/api/v4/graphql"
OPENTARGETS_ASSOC_PAGE_URL = "https://platform.opentargets.org/evidence/{ensg}/{disease_id}"
PRIDE_BASE_URL = "https://www.ebi.ac.uk/pride/ws/archive/v3"
PRIDE_PROJECT_PAGE_URL = "https://www.ebi.ac.uk/pride/archive/projects/{accession}"
PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
PUBMED_ARTICLE_URL = "https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
PUBMED_SEARCH_PAGE_URL = "https://pubmed.ncbi.nlm.nih.gov/?term={term}"
TRIALS_STUDIES_URL = "https://clinicaltrials.gov/api/v2/studies"
TRIALS_STUDY_PAGE_URL = "https://clinicaltrials.gov/study/{nct_id}"

# --- Disease scope ----------------------------------------------------------
# IDs were looked up live in the Open Targets Platform (search, mapIds and
# disease(efoId) queries, 2026-12-19), not typed from memory. ``ot_name`` is the
# label Open Targets gives the term. Two entries are the closest available match:
#  - Multiple sclerosis: Open Targets has no plain "multiple sclerosis" term; it
#    uses EFO_0803536, labelled "multiple sclerosis symptom measurement", as the
#    parent of every MS subtype (relapsing-remitting, progressive, ...).
#  - Traumatic brain injury: no TBI-specific term exists; MONDO_0043510 "brain
#    injury" is used, which also covers vascular brain injury and concussion.
DISEASES: dict[str, dict[str, str]] = {
    "Alzheimer's disease": {"id": "MONDO_0004975", "ot_name": "Alzheimer disease"},
    "Parkinson's disease": {"id": "MONDO_0005180", "ot_name": "Parkinson disease"},
    "amyotrophic lateral sclerosis": {
        "id": "MONDO_0004976",
        "ot_name": "amyotrophic lateral sclerosis",
    },
    "multiple sclerosis": {
        "id": "EFO_0803536",
        "ot_name": "multiple sclerosis symptom measurement",
    },
    "frontotemporal dementia": {"id": "MONDO_0017276", "ot_name": "frontotemporal dementia"},
    "traumatic brain injury": {"id": "MONDO_0043510", "ot_name": "brain injury"},
    "Huntington's disease": {"id": "MONDO_0007739", "ot_name": "Huntington disease"},
}

# PubMed query term for each disease (used when find_evidence is given a disease).
DISEASE_PUBMED_TERMS: dict[str, str] = {
    "Alzheimer's disease": '"Alzheimer Disease"[MeSH] OR alzheimer*[tiab]',
    "Parkinson's disease": '"Parkinson Disease"[MeSH] OR parkinson*[tiab]',
    "amyotrophic lateral sclerosis": (
        '"Amyotrophic Lateral Sclerosis"[MeSH] OR "amyotrophic lateral sclerosis"[tiab]'
    ),
    "multiple sclerosis": '"Multiple Sclerosis"[MeSH] OR "multiple sclerosis"[tiab]',
    "frontotemporal dementia": (
        '"Frontotemporal Dementia"[MeSH] OR "frontotemporal dementia"[tiab]'
    ),
    "traumatic brain injury": (
        '"Brain Injuries, Traumatic"[MeSH] OR "traumatic brain injury"[tiab]'
    ),
    "Huntington's disease": '"Huntington Disease"[MeSH] OR huntington*[tiab]',
}

# --- Scoring ----------------------------------------------------------------
SCORING_WEIGHTS: dict[str, float] = {
    "brain_specificity": 0.30,
    "fluid_detectability": 0.25,
    "disease_association": 0.25,
    "literature_trials": 0.20,
}
LABEL_THRESHOLDS = {"strong candidate": 60.0, "possible candidate": 40.0}
PUBMED_COUNT_FOR_FULL_SCORE = 1000  # log-scaled; this many papers = full literature sub-score
TRIALS_COUNT_FOR_FULL_SCORE = 10

DISCLAIMER = "Research evidence summary only; not for diagnosis or clinical decisions."
