"""UniProt REST client: resolve a gene/protein name to a reviewed human entry.

Response fields checked against a live response (2026-12-19): ``primaryAccession``,
``genes[].geneName.value``, ``genes[].synonyms[].value``,
``proteinDescription.recommendedName.fullName.value``,
``comments[commentType="SUBCELLULAR LOCATION"].subcellularLocations[].location.value``,
``uniProtKBCrossReferences[database="Ensembl"].properties[key="GeneId"]``, ``keywords[].name``.
"""

from __future__ import annotations

import re
from typing import Any

import config
from cache import cached
from http_client import get_json
from models import ProteinCandidate, ProteinIdentity

FIELDS = (
    "accession,gene_names,protein_name,cc_subcellular_location,xref_ensembl,keyword"
)
HUMAN_REVIEWED = "organism_id:9606 AND reviewed:true"
_SAFE_QUERY = re.compile(r"[^A-Za-z0-9 \-_.']")


def _entry_url(accession: str) -> str:
    return config.UNIPROT_ENTRY_URL.format(accession=accession)


async def search(query: str, size: int = 10) -> list[dict[str, Any]]:
    """Run a UniProtKB search for reviewed human entries and return the raw results."""
    params = {"query": f"({query}) AND {HUMAN_REVIEWED}", "fields": FIELDS,
              "format": "json", "size": size}

    async def fetch() -> list[dict[str, Any]]:
        data = await get_json(config.UNIPROT_SEARCH_URL, params)
        return data.get("results", [])

    return await cached("uniprot", params, fetch)


def primary_gene(entry: dict[str, Any]) -> str | None:
    """Return the entry's primary gene symbol."""
    for gene in entry.get("genes", []):
        name = gene.get("geneName", {}).get("value")
        if name:
            return name
    return None


def synonyms(entry: dict[str, Any]) -> list[str]:
    """Return gene synonyms and alternative protein names."""
    out: list[str] = []
    for gene in entry.get("genes", []):
        out += [s["value"] for s in gene.get("synonyms", []) if s.get("value")]
    desc = entry.get("proteinDescription", {})
    for alt in desc.get("alternativeNames", []):
        if v := alt.get("fullName", {}).get("value"):
            out.append(v)
    for short in desc.get("recommendedName", {}).get("shortNames", []):
        if (v := short.get("value")) and v not in out:
            out.append(v)
    return out


def full_name(entry: dict[str, Any]) -> str | None:
    """Return the recommended (or first submitted) protein name."""
    desc = entry.get("proteinDescription", {})
    name = desc.get("recommendedName", {}).get("fullName", {}).get("value")
    if not name and desc.get("submissionNames"):
        name = desc["submissionNames"][0].get("fullName", {}).get("value")
    return name


def subcellular_locations(entry: dict[str, Any]) -> list[str]:
    """Return the UniProt subcellular location terms."""
    locs: list[str] = []
    for c in entry.get("comments", []):
        if c.get("commentType") != "SUBCELLULAR LOCATION":
            continue
        for sl in c.get("subcellularLocations", []):
            v = sl.get("location", {}).get("value")
            if v and v not in locs:
                locs.append(v)
    return locs


def ensembl_gene_id(entry: dict[str, Any]) -> str | None:
    """Return the Ensembl gene ID (without version suffix)."""
    for xref in entry.get("uniProtKBCrossReferences", []):
        if xref.get("database") != "Ensembl":
            continue
        for p in xref.get("properties", []):
            if p.get("key") == "GeneId" and p.get("value"):
                return p["value"].split(".")[0]
    return None


def to_candidate(entry: dict[str, Any]) -> ProteinCandidate:
    """Summarise an entry as a candidate for disambiguation."""
    acc = entry["primaryAccession"]
    return ProteinCandidate(accession=acc, gene_symbol=primary_gene(entry),
                            protein_name=full_name(entry), source_url=_entry_url(acc))


def to_identity(query: str, entry: dict[str, Any]) -> ProteinIdentity:
    """Build a resolved ProteinIdentity from one UniProt entry."""
    acc = entry["primaryAccession"]
    locs = subcellular_locations(entry)
    keywords = {k.get("name") for k in entry.get("keywords", [])}
    if "Secreted" in keywords or "Secreted" in locs:
        secreted, why = "yes", "UniProt keyword or subcellular location 'Secreted'."
    elif locs:
        secreted, why = "no", "UniProt lists subcellular locations but not 'Secreted'."
    else:
        secreted, why = "unknown", "UniProt has no subcellular location annotation."
    return ProteinIdentity(
        query=query, accession=acc, ensembl_gene_id=ensembl_gene_id(entry),
        gene_symbol=primary_gene(entry), full_name=full_name(entry),
        synonyms=synonyms(entry), subcellular_locations=locs, secreted=secreted,
        secreted_reason=why, source_urls=[_entry_url(acc)],
    )


async def resolve(name: str) -> ProteinIdentity:
    """Resolve a gene symbol, synonym or protein name to one reviewed human UniProt entry.

    Order: exact gene-name match (primary symbol wins over synonyms); otherwise a
    free-text search. If more than one entry remains, return candidates with
    status "ambiguous" so the caller can choose.
    """
    clean = _SAFE_QUERY.sub(" ", name).strip()
    if not clean:
        return ProteinIdentity(query=name, status="not_found", message="Empty query.")

    exact = await search(f'gene_exact:"{clean}"') if " " not in clean else []
    primary = [e for e in exact if (primary_gene(e) or "").upper() == clean.upper()]
    if len(primary) == 1:
        return to_identity(name, primary[0])
    if len(exact) == 1:
        return to_identity(name, exact[0])

    pool = primary or exact
    if not pool:
        pool = await search(f'"{clean}"' if " " in clean else clean)
        named = [e for e in pool if (full_name(e) or "").lower() == clean.lower()]
        if len(named) == 1:
            return to_identity(name, named[0])
        if len(pool) == 1:
            return to_identity(name, pool[0])
    if not pool:
        return ProteinIdentity(
            query=name, status="not_found",
            message=f"No reviewed human UniProt entry matches '{name}'.",
            source_urls=[f"https://www.uniprot.org/uniprotkb?query={clean}"],
        )
    return ProteinIdentity(
        query=name, status="ambiguous",
        candidates=[to_candidate(e) for e in pool[:10]],
        message="Several UniProt entries match; call again with one gene symbol or accession.",
        source_urls=[f"https://www.uniprot.org/uniprotkb?query={clean}"],
    )
