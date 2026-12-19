"""Pydantic models for every tool's output. Every claim carries a source URL."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["ok", "unavailable", "not_found", "ambiguous"]
YesNoUnknown = Literal["yes", "no", "unknown"]


class Section(BaseModel):
    """Common fields for every evidence section."""

    status: Status = "ok"
    error: str | None = Field(None, description="Why the section is unavailable, if it is.")
    source_urls: list[str] = Field(default_factory=list)


# --- resolve_protein --------------------------------------------------------
class ProteinCandidate(BaseModel):
    """One UniProt entry that matches a query."""

    accession: str
    gene_symbol: str | None
    protein_name: str | None
    source_url: str


class ProteinIdentity(Section):
    """Resolved identity of a human protein."""

    query: str
    accession: str | None = None
    ensembl_gene_id: str | None = None
    gene_symbol: str | None = None
    full_name: str | None = None
    synonyms: list[str] = Field(default_factory=list)
    subcellular_locations: list[str] = Field(default_factory=list)
    secreted: YesNoUnknown = "unknown"
    secreted_reason: str | None = None
    candidates: list[ProteinCandidate] = Field(
        default_factory=list,
        description="Filled when the name is ambiguous; ask the user to choose one.",
    )
    message: str | None = None


# --- brain_expression -------------------------------------------------------
class ExpressionValue(BaseModel):
    """A named expression value (region or cell type) with its unit and source."""

    name: str
    value: float | None
    unit: str | None = None
    source_url: str


class BrainExpression(Section):
    """Brain expression evidence from the Human Protein Atlas."""

    gene: str
    ensembl_gene_id: str | None = None
    tissue_specificity: str | None = None
    tissue_specificity_tissues: list[str] = Field(default_factory=list)
    brain_specificity: str | None = None
    brain_regions: list[ExpressionValue] = Field(default_factory=list)
    brain_cell_types: list[ExpressionValue] = Field(default_factory=list)
    brain_enriched: bool | None = Field(
        None, description="True if HPA lists brain as enriched or enhanced tissue."
    )


# --- fluid_detectability ----------------------------------------------------
class PlasmaMeasurement(BaseModel):
    """A plasma concentration reported by HPA."""

    method: str
    value: float | None
    unit: str | None
    source_url: str


class CsfProject(BaseModel):
    """A PRIDE project with cerebrospinal fluid samples that reports the protein."""

    accession: str
    title: str | None
    source_url: str


class FluidDetectability(Section):
    """Evidence that the protein is measurable in blood and CSF."""

    gene: str
    secretome_location: str | None = None
    plasma_measurements: list[PlasmaMeasurement] = Field(default_factory=list)
    csf_projects: list[CsfProject] = Field(default_factory=list)
    csf_project_count: int | None = None
    detectable_in_blood: YesNoUnknown = "unknown"
    detectable_in_csf: YesNoUnknown = "unknown"
    blood_reason: str | None = None
    csf_reason: str | None = None
    csf_status: Status = "ok"
    csf_error: str | None = None


# --- disease_associations ---------------------------------------------------
class DatatypeScore(BaseModel):
    """Association score for one Open Targets evidence data type."""

    datatype: str
    score: float


class DiseaseAssociation(BaseModel):
    """Open Targets association between the gene and one disease."""

    disease: str
    disease_id: str
    ot_disease_name: str
    overall_score: float | None
    datatype_scores: list[DatatypeScore] = Field(default_factory=list)
    source_url: str


class DiseaseAssociations(Section):
    """Open Targets associations for the in-scope diseases."""

    gene: str
    ensembl_gene_id: str | None = None
    associations: list[DiseaseAssociation] = Field(default_factory=list)
    max_score: float | None = None
    max_score_disease: str | None = None


# --- find_evidence ----------------------------------------------------------
class Publication(BaseModel):
    """A PubMed article."""

    pmid: str
    title: str
    year: int | None
    source_url: str


class LiteratureEvidence(Section):
    """PubMed hits for the biomarker query."""

    query: str
    count: int | None = None
    top_recent: list[Publication] = Field(default_factory=list)


class Trial(BaseModel):
    """A ClinicalTrials.gov study."""

    nct_id: str
    title: str
    status: str | None
    phases: list[str] = Field(default_factory=list)
    source_url: str


class TrialEvidence(Section):
    """ClinicalTrials.gov studies that mention the protein."""

    query: str
    count: int | None = None
    trials: list[Trial] = Field(default_factory=list)


class Evidence(BaseModel):
    """Literature and trial evidence for a gene, optionally narrowed to a disease."""

    gene: str
    disease: str | None
    literature: LiteratureEvidence
    trials: TrialEvidence


# --- scoring and profile ----------------------------------------------------
class ScoreComponent(BaseModel):
    """One weighted part of the biomarker score."""

    name: str
    weight: float
    value: float | None = Field(None, description="0-1, or None when the data was missing.")
    weighted_points: float
    reason: str
    data_available: bool
    source_urls: list[str] = Field(default_factory=list)


class BiomarkerScore(BaseModel):
    """Transparent biomarker score built from the evidence sections."""

    total: float = Field(description="0-100, computed over the components with data.")
    label: Literal["strong candidate", "possible candidate", "weak/limited evidence"]
    confidence: Literal["high", "medium", "low"]
    coverage: float = Field(description="Share of total weight that had data (0-1).")
    components: list[ScoreComponent]


class BiomarkerProfile(BaseModel):
    """Combined evidence report for one protein."""

    query: str
    disease: str | None
    disclaimer: str
    summary_markdown: str
    identity: ProteinIdentity
    brain_expression: BrainExpression | None
    fluid_detectability: FluidDetectability | None
    disease_associations: DiseaseAssociations | None
    evidence: Evidence | None
    score: BiomarkerScore | None
    limitations: list[str]
    source_urls: list[str]
