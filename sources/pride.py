"""PRIDE Archive v3 client: human CSF proteomics projects that mention a protein.

Checked against live responses (2026-12-19):
  * ``/search/projects?keyword=...`` searches project *metadata* (title, description,
    keywords); PRIDE v3 offers no search by identified protein;
  * the ``filter=organisms_part==...`` parameter is silently ignored, so organism part
    and species are filtered here from ``organismsPart`` and ``organisms``;
  * the total hit count is in the ``total_records`` response header;
  * the service is slow: 110-184 s per call in testing. Per the project decision, PRIDE
    gets one page under the normal 20 s deadline with no timeout retries; a timeout
    marks CSF as unavailable rather than slowing the whole profile.
A match therefore means "a human CSF project names the protein", not "the protein was
identified in CSF"; no match is reported as unknown, never as "no".
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

import config
from cache import cached
from http_client import request
from models import CsfProject

PAGE_SIZE = 25
MAX_PAGES = 1


def search_page(gene: str) -> str:
    """Return the PRIDE web search page for a gene."""
    return f"https://www.ebi.ac.uk/pride/archive?keyword={quote_plus(gene)}"


def is_human_csf(project: dict[str, Any]) -> bool:
    """Return True if the project's organism part is CSF and its organism is human."""
    parts = " ".join(p or "" for p in project.get("organismsPart") or []).lower()
    organisms = " ".join(o or "" for o in project.get("organisms") or []).lower()
    return "cerebrospinal" in parts and ("homo sapiens" in organisms or "human" in organisms)


async def _search(keyword: str) -> list[dict[str, Any]]:
    """Fetch up to MAX_PAGES pages of project-search hits, keeping only needed fields."""
    out: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        resp = await request("GET", f"{config.PRIDE_BASE_URL}/search/projects",
                             params={"keyword": keyword, "pageSize": PAGE_SIZE, "page": page},
                             retry_timeouts=False)
        rows = resp.json() or []
        out += [{k: r.get(k) for k in ("accession", "title", "organismsPart", "organisms")}
                for r in rows]
        if len(rows) < PAGE_SIZE:
            break
    return out


async def csf_projects(gene: str) -> tuple[list[CsfProject], int]:
    """Return human CSF projects whose metadata mentions ``gene``, and their count."""
    hits = await cached("pride", {"keyword": gene, "pages": MAX_PAGES},
                        lambda: _search(gene))
    projects = [
        CsfProject(accession=p["accession"], title=p.get("title"),
                   source_url=config.PRIDE_PROJECT_PAGE_URL.format(accession=p["accession"]))
        for p in hits if p.get("accession") and is_human_csf(p)
    ]
    return projects, len(projects)
