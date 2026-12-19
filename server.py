"""Neuro Biomarker Profiler: MCP server profiling proteins as fluid biomarker candidates.

It covers neurological diseases and reports evidence only; it never gives a diagnosis
or clinical advice.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

import config
import scoring
from http_client import SourceError
from models import (
    BiomarkerProfile,
    BrainExpression,
    DiseaseAssociations,
    Evidence,
    FluidDetectability,
    LiteratureEvidence,
    ProteinIdentity,
    TrialEvidence,
)
from sources import hpa, opentargets, pride, pubmed, trials, uniprot

logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("neuro-biomarker-mcp")

mcp = FastMCP("neuro-biomarkers")


def _reason(exc: BaseException) -> str:
    """Short, user-facing error reason."""
    return str(exc) if isinstance(exc, (SourceError, ValueError)) else (
        f"{type(exc).__name__}: {exc}")


async def _identity(name: str) -> ProteinIdentity:
    try:
        return await uniprot.resolve(name)
    except Exception as exc:  # noqa: BLE001 - a failing source must not break the tool
        log.warning("UniProt failed for %s: %s", name, exc)
        return ProteinIdentity(query=name, status="unavailable", error=_reason(exc),
                               source_urls=[config.UNIPROT_SEARCH_URL])


async def _resolved(gene: str) -> ProteinIdentity:
    """Resolve and require exactly one entry with an Ensembl gene ID."""
    ident = await _identity(gene)
    if ident.status == "ok" and not ident.ensembl_gene_id:
        ident.status = "not_found"
        ident.message = f"UniProt entry {ident.accession} has no Ensembl gene ID."
    return ident


# --- section builders (shared by the single tools and biomarker_profile) -----
async def _brain(ident: ProteinIdentity) -> BrainExpression:
    ensg = ident.ensembl_gene_id or ""
    try:
        row = await hpa.fetch_row(ensg)
        return hpa.brain_expression(ensg, row)
    except Exception as exc:  # noqa: BLE001
        log.warning("HPA brain failed for %s: %s", ensg, exc)
        return BrainExpression(gene=ident.gene_symbol or ensg, ensembl_gene_id=ensg,
                               status="unavailable", error=_reason(exc),
                               source_urls=[hpa.gene_page(ensg, ident.gene_symbol)])


async def _fluid(ident: ProteinIdentity) -> FluidDetectability:
    ensg = ident.ensembl_gene_id or ""
    symbol = ident.gene_symbol or ensg
    row_task = asyncio.create_task(hpa.fetch_row(ensg))
    csf_task = asyncio.create_task(pride.csf_projects(symbol))
    row_res, csf_res = await asyncio.gather(row_task, csf_task, return_exceptions=True)

    out = FluidDetectability(gene=symbol)
    if isinstance(row_res, BaseException):
        out.blood_reason = f"Human Protein Atlas unavailable: {_reason(row_res)}"
        out.source_urls.append(hpa.gene_page(ensg, ident.gene_symbol))
    else:
        out.secretome_location = row_res.get("Secretome location")
        out.plasma_measurements = hpa.plasma_measurements(ensg, row_res)
        blood_url = f"{hpa.gene_page(ensg, row_res.get('Gene'))}/blood"
        out.source_urls.append(blood_url)
        if out.plasma_measurements:
            out.detectable_in_blood = "yes"
            methods = ", ".join(m.method for m in out.plasma_measurements)
            out.blood_reason = f"HPA reports a blood concentration ({methods})."
        elif out.secretome_location == "Secreted to blood":
            out.detectable_in_blood = "yes"
            out.blood_reason = "HPA secretome class 'Secreted to blood' (no measured level)."
        else:
            out.blood_reason = ("No HPA blood concentration and not classed 'Secreted to "
                                "blood'; absence from HPA is not proof of absence.")
    if isinstance(csf_res, BaseException):
        out.csf_status = "unavailable"
        out.csf_error = _reason(csf_res)
        out.csf_reason = f"PRIDE unavailable: {out.csf_error}"
    else:
        projects, total = csf_res
        out.csf_projects = projects
        out.csf_project_count = total
        out.source_urls.append(pride.search_page(symbol))
        if projects:
            out.detectable_in_csf = "yes"
            out.csf_reason = (f"{len(projects)} human CSF proteomics project(s) in PRIDE "
                              f"mention {symbol} in their metadata.")
        else:
            out.csf_reason = (f"No human CSF project in PRIDE mentions {symbol} in its "
                              "metadata; PRIDE does not index identified proteins, so "
                              "this is not evidence of absence.")
    if isinstance(row_res, BaseException) and isinstance(csf_res, BaseException):
        out.status, out.error = "unavailable", "HPA and PRIDE both unavailable."
    return out


async def _associations(ident: ProteinIdentity,
                        diseases: list[str] | None) -> DiseaseAssociations:
    ensg = ident.ensembl_gene_id or ""
    try:
        return await opentargets.associations(ident.gene_symbol or ensg, ensg, diseases)
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("Open Targets failed for %s: %s", ensg, exc)
        return DiseaseAssociations(gene=ident.gene_symbol or ensg, ensembl_gene_id=ensg,
                                   status="unavailable", error=_reason(exc),
                                   source_urls=[config.OPENTARGETS_GRAPHQL_URL])


async def _evidence(symbol: str, disease: str | None,
                    synonyms: list[str] | None = None) -> Evidence:
    lit_res, tri_res = await asyncio.gather(pubmed.search(symbol, disease, synonyms=synonyms),
                                            trials.search(symbol, disease),
                                            return_exceptions=True)
    if isinstance(lit_res, BaseException):
        lit = LiteratureEvidence(query=pubmed.build_query(symbol, disease, synonyms),
                                 status="unavailable", error=_reason(lit_res),
                                 source_urls=[config.PUBMED_ESEARCH_URL])
    else:
        lit = lit_res
    if isinstance(tri_res, BaseException):
        tri = TrialEvidence(query=symbol, status="unavailable", error=_reason(tri_res),
                            source_urls=[config.TRIALS_STUDIES_URL])
    else:
        tri = tri_res
    return Evidence(gene=symbol, disease=disease, literature=lit, trials=tri)


def _canonical_disease(disease: str | None) -> str | None:
    if disease is None:
        return None
    return next(iter(opentargets.resolve_diseases([disease])))


# --- tools ------------------------------------------------------------------
@mcp.tool()
async def resolve_protein(name: str) -> ProteinIdentity:
    """Resolve a human gene or protein name to its UniProt and Ensembl identifiers.

    Returns UniProt accession, Ensembl gene ID, gene symbol, full name, synonyms,
    subcellular location and whether it is secreted. If the name matches several
    entries, status is "ambiguous" and ``candidates`` lists them: ask the user to choose.

    Args:
        name: Gene symbol, synonym or protein name, e.g. "GFAP", "tau", "neurofilament light".

    """
    return await _identity(name)


@mcp.tool()
async def brain_expression(gene: str) -> BrainExpression | ProteinIdentity:
    """Brain expression of a gene from the Human Protein Atlas.

    Returns the HPA tissue-specificity category, RNA levels in 11 brain regions,
    levels in brain cell types (neurons, astrocytes, oligodendrocytes, microglia) and
    a ``brain_enriched`` flag. If the gene cannot be resolved, returns the resolution
    result instead.

    Args:
        gene: Gene symbol or protein name.

    """
    ident = await _resolved(gene)
    if ident.status != "ok":
        return ident
    return await _brain(ident)


@mcp.tool()
async def fluid_detectability(gene: str) -> FluidDetectability | ProteinIdentity:
    """Evidence that a protein is measurable in blood and cerebrospinal fluid (CSF).

    Blood: Human Protein Atlas plasma concentration (immunoassay or mass spectrometry)
    and secretome class. CSF: human PRIDE proteomics projects whose sample is CSF and
    whose metadata mentions the protein. ``detectable_in_blood`` and
    ``detectable_in_csf`` are "yes", "no" or "unknown", each with its evidence links.

    Args:
        gene: Gene symbol or protein name.

    """
    ident = await _resolved(gene)
    if ident.status != "ok":
        return ident
    return await _fluid(ident)


@mcp.tool()
async def disease_associations(
    gene: str, diseases: list[str] | None = None
) -> DiseaseAssociations | ProteinIdentity:
    """Open Targets association scores between a gene and in-scope neurological diseases.

    Returns the overall score and per-data-type scores for each disease. In scope:
    Alzheimer's disease, Parkinson's disease, amyotrophic lateral sclerosis, multiple
    sclerosis, frontotemporal dementia, traumatic brain injury, Huntington's disease.

    Args:
        gene: Gene symbol or protein name.
        diseases: Optional subset of the in-scope disease names; default is all.

    """
    opentargets.resolve_diseases(diseases)  # validate before any network call
    ident = await _resolved(gene)
    if ident.status != "ok":
        return ident
    return await _associations(ident, diseases)


@mcp.tool()
async def find_evidence(gene: str, disease: str | None = None) -> Evidence:
    """Literature and clinical-trial evidence for a protein as a fluid biomarker.

    PubMed: hit count and the 5 most recent articles for
    ``(<GENE> OR <UniProt synonyms>)[tiab] AND biomarker AND (CSF OR plasma OR serum)``,
    optionally AND the disease. ClinicalTrials.gov: studies that mention the protein,
    limited to the given disease or else to any in-scope disease (NCT ID, title,
    status, phase, link).

    Args:
        gene: Gene symbol (used as typed if it cannot be resolved).
        disease: Optional in-scope disease name to narrow the search.

    """
    disease = _canonical_disease(disease)
    ident = await _identity(gene)
    symbol = ident.gene_symbol if ident.status == "ok" and ident.gene_symbol else gene
    synonyms = ident.synonyms if ident.status == "ok" else None
    return await _evidence(symbol, disease, synonyms)


@mcp.tool()
async def biomarker_profile(name: str, disease: str | None = None) -> BiomarkerProfile:
    """Full evidence profile of a protein as a candidate CSF/blood biomarker.

    Resolves the protein, then gathers brain expression, fluid detectability, disease
    associations and literature/trial evidence concurrently, and returns one report
    with a transparent 0-100 score, its breakdown, limitations and every source URL.
    Research evidence summary only; not for diagnosis or clinical decisions.

    Args:
        name: Gene symbol or protein name, e.g. "GFAP".
        disease: Optional in-scope disease to focus the literature and trial search.

    """
    disease = _canonical_disease(disease)
    ident = await _resolved(name)
    if ident.status != "ok":
        msg = ident.message or ident.error or "Protein could not be resolved."
        return BiomarkerProfile(
            query=name, disease=disease, disclaimer=config.DISCLAIMER,
            summary_markdown=f"**{name}**: {msg}", identity=ident, brain_expression=None,
            fluid_detectability=None, disease_associations=None, evidence=None,
            score=None, limitations=[msg], source_urls=ident.source_urls)

    brain, fluid, assoc, evidence = await asyncio.gather(
        _brain(ident), _fluid(ident), _associations(ident, None),
        _evidence(ident.gene_symbol or name, disease, ident.synonyms))
    result, limitations = scoring.score(brain, fluid, assoc, evidence)
    limitations += _static_limitations(fluid, evidence)

    urls: list[str] = []
    for section in (ident, brain, fluid, assoc, evidence.literature, evidence.trials):
        urls += section.source_urls
    for comp in result.components:
        urls += comp.source_urls
    urls += [p.source_url for p in evidence.literature.top_recent]
    urls += [t.source_url for t in evidence.trials.trials]
    urls += [p.source_url for p in fluid.csf_projects]
    urls = list(dict.fromkeys(urls))

    return BiomarkerProfile(
        query=name, disease=disease, disclaimer=config.DISCLAIMER,
        summary_markdown=_summary(ident, brain, fluid, assoc, evidence, result),
        identity=ident, brain_expression=brain, fluid_detectability=fluid,
        disease_associations=assoc, evidence=evidence, score=result,
        limitations=limitations, source_urls=urls)


def _static_limitations(fluid: FluidDetectability, evidence: Evidence) -> list[str]:
    out = [
        "Open Targets scores weigh genetic and causal evidence; they do not measure "
        "biomarker performance, so a good fluid marker can still score low.",
        "PRIDE is searched by project metadata, not by identified proteins; a protein "
        "measured in CSF but not named in project text is reported as 'unknown'.",
        "ClinicalTrials.gov matches the symbol anywhere in a study record of an in-scope "
        "condition, including routine lab measurements and other meanings of the "
        "abbreviation.",
        "PubMed matches the symbol and UniProt synonyms in title/abstract; names not "
        "listed in UniProt are missed, and short synonyms can match unrelated text.",
    ]
    for section, label in [(evidence.literature, "PubMed"), (evidence.trials,
                                                             "ClinicalTrials.gov")]:
        if section.status != "ok":
            out.append(f"{label} unavailable: {section.error}")
    if fluid.csf_status != "ok":
        out.append(f"PRIDE unavailable: {fluid.csf_error}")
    return out


def _fmt(v: Any) -> str:
    return "n/a" if v is None else str(v)


def _summary(ident: ProteinIdentity, brain: BrainExpression, fluid: FluidDetectability,
             assoc: DiseaseAssociations, evidence: Evidence,
             result: scoring.BiomarkerScore) -> str:
    lines = [
        f"## {ident.gene_symbol} ({ident.full_name}), UniProt {ident.accession}",
        f"**Score {result.total}/100: {result.label}** (confidence {result.confidence}, "
        f"data coverage {int(result.coverage * 100)}%)",
        "",
    ]
    for c in result.components:
        pts = f"{c.weighted_points}" if c.data_available else "no data"
        lines.append(f"- **{c.name}** ({int(c.weight * 100)}%): {pts}. {c.reason}")
    lines += [
        "",
        f"- Brain: HPA '{_fmt(brain.tissue_specificity)}', brain_enriched="
        f"{_fmt(brain.brain_enriched)}" + (f" ({brain.error})" if brain.error else ""),
        f"- Blood: {fluid.detectable_in_blood}; CSF: {fluid.detectable_in_csf}",
        f"- Top Open Targets association: {_fmt(assoc.max_score_disease)} "
        f"({_fmt(round(assoc.max_score, 3) if assoc.max_score is not None else None)})",
        f"- PubMed: {_fmt(evidence.literature.count)} articles; "
        f"ClinicalTrials.gov: {_fmt(evidence.trials.count)} studies",
        "",
        f"_{config.DISCLAIMER}_",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
