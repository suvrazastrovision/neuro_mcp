"""Trimmed copies of live API responses captured on 2026-12-19."""

UNIPROT_GFAP = {"results": [{
    "primaryAccession": "P14136",
    "genes": [{"geneName": {"value": "GFAP"}}],
    "proteinDescription": {"recommendedName": {
        "fullName": {"value": "Glial fibrillary acidic protein"},
        "shortNames": [{"value": "GFAP"}]}},
    "comments": [{"commentType": "SUBCELLULAR LOCATION",
                  "subcellularLocations": [{"location": {"value": "Cytoplasm", "id": "SL-0086"}}]}],
    "keywords": [{"name": "Cytoplasm"}, {"name": "Intermediate filament"}],
    "uniProtKBCrossReferences": [{
        "database": "Ensembl", "id": "ENST00000435360.8",
        "properties": [{"key": "ProteinId", "value": "ENSP00000403962.1"},
                       {"key": "GeneId", "value": "ENSG00000131095.15"}]}],
}]}

UNIPROT_ALB_EXACT = {"results": [
    {"primaryAccession": "Q8TES7",
     "genes": [{"geneName": {"value": "FBF1"}, "synonyms": [{"value": "ALB"}]}],
     "proteinDescription": {"recommendedName": {"fullName": {"value": "Fas-binding factor 1"}}}},
    {"primaryAccession": "P02768",
     "genes": [{"geneName": {"value": "ALB"}}],
     "proteinDescription": {"recommendedName": {"fullName": {"value": "Albumin"}}},
     "comments": [{"commentType": "SUBCELLULAR LOCATION",
                   "subcellularLocations": [{"location": {"value": "Secreted"}}]}],
     "keywords": [{"name": "Secreted"}],
     "uniProtKBCrossReferences": [{"database": "Ensembl", "properties": [
         {"key": "GeneId", "value": "ENSG00000163631.18"}]}]},
]}

UNIPROT_TAU_TEXT = {"results": [
    {"primaryAccession": "Q5TCY1", "genes": [{"geneName": {"value": "TTBK1"}}],
     "proteinDescription": {"recommendedName": {"fullName": {"value": "Tau-tubulin kinase 1"}}}},
    {"primaryAccession": "Q6IQ55", "genes": [{"geneName": {"value": "TTBK2"}}],
     "proteinDescription": {"recommendedName": {"fullName": {"value": "Tau-tubulin kinase 2"}}}},
]}

HPA_GFAP = [
    {"Gene": "GFAP", "Ensembl": "ENSG00000131095", "RNA tissue specificity": "Tissue enriched",
     "RNA tissue specific nTPM": {"brain": "15929.3"},
     "RNA brain regional specificity": "Low region specificity",
     "Secretome location": None,
     "Blood concentration - Conc. blood IM [pg/L]": None,
     "Blood concentration - Conc. blood MS [pg/L]": "67000000",
     "Brain RNA - cerebral cortex [nTPM]": "8063.3",
     "Brain RNA - cerebellum [nTPM]": "9372.7",
     "Single Cell Type RNA - Brain excitatory neurons [nCPM]": "2.4",
     "Single Cell Type RNA - Brain inhibitory neurons [nCPM]": "1.9",
     "Single Cell Type RNA - Astrocytes [nCPM]": "800.6",
     "Single Cell Type RNA - Oligodendrocytes [nCPM]": "14.5",
     "Single Cell Type RNA - Microglia [nCPM]": "18.8"},
    {"Gene": "HGFAC", "Ensembl": "ENSG00000109758", "RNA tissue specificity": "Tissue enriched",
     "RNA tissue specific nTPM": {"liver": "223.6"}, "Secretome location": "Secreted to blood",
     "Blood concentration - Conc. blood IM [pg/L]": 8940000},
]

HPA_ALB = [
    {"Gene": "ALB", "Ensembl": "ENSG00000163631", "RNA tissue specificity": "Tissue enriched",
     "RNA tissue specific nTPM": {"liver": "30000"}, "Secretome location": "Secreted to blood",
     "Blood concentration - Conc. blood IM [pg/L]": 42500000000000,
     "Blood concentration - Conc. blood MS [pg/L]": None,
     "Single Cell Type RNA - Astrocytes [nCPM]": "1.6"},
]

OT_GFAP = {"data": {"target": {"id": "ENSG00000131095", "approvedSymbol": "GFAP",
    "associatedDiseases": {"count": 2, "rows": [
        {"disease": {"id": "MONDO_0004975", "name": "Alzheimer disease"},
         "score": 0.12412192012089675,
         "datatypeScores": [{"id": "literature", "score": 0.9917201719250173},
                            {"id": "rna_expression", "score": 0.11654198502961598}]},
        {"disease": {"id": "MONDO_0004976", "name": "amyotrophic lateral sclerosis"},
         "score": 0.12199528552079926,
         "datatypeScores": [{"id": "literature", "score": 0.9207775071508882}]},
    ]}}}}

PRIDE_GFAP = [
    {"accession": "PXD083664", "title": "Differentiation of human glioblastoma stem cells",
     "organismsPart": ["Stem cell"], "organisms": ["Homo sapiens (human)"]},
    {"accession": "PXD099001", "title": "CSF proteome in Alzheimer's disease",
     "organismsPart": ["Cerebrospinal fluid"], "organisms": ["Homo sapiens (human)"]},
    {"accession": "PXD081626", "title": "Adult zebrafish cerebrospinal fluid proteomics",
     "organismsPart": ["Cerebrospinal fluid"], "organisms": ["Danio rerio (zebrafish)"]},
]

PUBMED_ESEARCH = {"esearchresult": {"count": "2638", "retmax": "2", "retstart": "0",
                                    "idlist": ["42833333", "42668129"]}}
PUBMED_ESUMMARY = {"result": {
    "uids": ["42833333", "42668129"],
    "42833333": {"uid": "42833333", "title": "Comparative diagnostic utility of cerebrospinal "
                 "fluid biomarkers in multiple sclerosis.", "pubdate": "2027 Mar 15",
                 "sortpubdate": "2027/03/15 00:00"},
    "42668129": {"uid": "42668129", "title": "Plasma GFAP in Alzheimer's disease.",
                 "pubdate": "2027 Jan", "sortpubdate": "2027/01/01 00:00"},
}}

TRIALS_GFAP = {"totalCount": 639, "studies": [
    {"protocolSection": {"identificationModule": {"nctId": "NCT06460363",
        "briefTitle": "Transcranial Alternating Current Stimulation on Patients with Delirium"},
        "statusModule": {"overallStatus": "RECRUITING"},
        "designModule": {"phases": ["NA"]}}},
    {"protocolSection": {"identificationModule": {"nctId": "NCT03014804",
        "briefTitle": "Dendritic Cell Vaccine in Recurrent Glioblastoma"},
        "statusModule": {"overallStatus": "WITHDRAWN"},
        "designModule": {"phases": ["PHASE2"]}}},
]}
