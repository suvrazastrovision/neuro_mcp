"""PubMed E-utilities client: count and most recent articles for a biomarker query.

Fields checked against a live response (2026-12-19): esearch
``esearchresult.{count, idlist}``; esummary ``result.uids`` and
``result[<uid>].{title, pubdate, sortpubdate}``.
NCBI allows 3 requests/s without an API key and 10/s with one (``NCBI_API_KEY``).
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from urllib.parse import quote_plus

import config
from cache import cached
from http_client import get_json
from models import LiteratureEvidence, Publication

_lock = asyncio.Lock()
_last_call = 0.0


async def _throttle() -> None:
    """Space E-utilities calls to stay within NCBI's rate limit."""
    global _last_call
    interval = 0.11 if config.NCBI_API_KEY else 0.34
    async with _lock:
        wait = _last_call + interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call = time.monotonic()


async def _eutils(url: str, params: dict[str, Any]) -> Any:
    params = {**params, "retmode": "json", "tool": "neuro-biomarker-mcp"}
    if config.NCBI_API_KEY:
        params["api_key"] = config.NCBI_API_KEY
    await _throttle()
    return await get_json(url, params)


MIN_SYNONYM_LENGTH = 3


def gene_terms(gene: str, synonyms: list[str] | None = None) -> list[str]:
    """Return the gene symbol plus usable synonyms (deduplicated, case-insensitive).

    Synonyms of fewer than ``MIN_SYNONYM_LENGTH`` characters, or purely numeric, are
    dropped because they match unrelated text.
    """
    out: list[str] = []
    seen: set[str] = set()
    for i, term in enumerate([gene, *(synonyms or [])]):
        clean = term.replace('"', "").strip()
        key = clean.lower()
        too_weak = len(clean) < MIN_SYNONYM_LENGTH or clean.isdigit()
        if key in seen or (i > 0 and too_weak):
            continue
        seen.add(key)
        out.append(clean)
    return out


def build_query(gene: str, disease: str | None = None,
                synonyms: list[str] | None = None) -> str:
    """Build ``(<GENE>[tiab] OR <synonym>[tiab] ...) AND biomarker AND (CSF OR plasma OR serum)``.

    With no synonyms this is exactly ``<GENE>[tiab] AND biomarker AND (CSF OR plasma OR serum)``.
    """
    terms = gene_terms(gene, synonyms)
    if len(terms) == 1:
        gene_part = f"{terms[0]}[tiab]"
    else:
        gene_part = "(" + " OR ".join(
            f'"{t}"[tiab]' if " " in t or "-" in t else f"{t}[tiab]" for t in terms) + ")"
    query = f"{gene_part} AND biomarker AND (CSF OR plasma OR serum)"
    if disease:
        term = config.DISEASE_PUBMED_TERMS.get(disease, f'"{disease}"')
        query += f" AND ({term})"
    return query


def _year(summary: dict[str, Any]) -> int | None:
    m = re.match(r"(\d{4})", summary.get("sortpubdate") or summary.get("pubdate") or "")
    return int(m.group(1)) if m else None


async def search(gene: str, disease: str | None = None, top: int = 5,
                 synonyms: list[str] | None = None) -> LiteratureEvidence:
    """Return the hit count and the ``top`` most recent PMIDs for the biomarker query."""
    query = build_query(gene, disease, synonyms)
    search_url = config.PUBMED_SEARCH_PAGE_URL.format(term=quote_plus(query))

    async def fetch() -> dict[str, Any]:
        es = await _eutils(config.PUBMED_ESEARCH_URL, {
            "db": "pubmed", "term": query, "retmax": top, "sort": "pub_date"})
        result = es.get("esearchresult", {})
        ids = result.get("idlist", [])
        summaries: dict[str, Any] = {}
        if ids:
            sm = await _eutils(config.PUBMED_ESUMMARY_URL, {"db": "pubmed", "id": ",".join(ids)})
            summaries = sm.get("result", {})
        return {"count": int(result.get("count", 0)), "ids": ids, "summaries": summaries}

    data = await cached("pubmed", {"q": query, "top": top}, fetch)
    pubs = []
    for pmid in data["ids"]:
        s = data["summaries"].get(pmid)
        if not s:
            continue
        pubs.append(Publication(pmid=pmid, title=s.get("title", "").strip(), year=_year(s),
                                source_url=config.PUBMED_ARTICLE_URL.format(pmid=pmid)))
    return LiteratureEvidence(query=query, count=data["count"], top_recent=pubs,
                              source_urls=[search_url])
