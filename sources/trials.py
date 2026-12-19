"""ClinicalTrials.gov API v2 client: studies that mention a protein.

Fields checked against a live response (2026-12-19): ``totalCount`` (with
``countTotal=true``) and ``studies[].protocolSection.{identificationModule.{nctId,
briefTitle}, statusModule.overallStatus, designModule.phases}``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import config
from cache import cached
from http_client import get_json
from models import Trial, TrialEvidence

FIELDS = "NCTId,BriefTitle,OverallStatus,Phase"


def condition_query(disease: str | None) -> str:
    """Return the ``query.cond`` value: one disease, or all in-scope diseases joined by OR."""
    if disease:
        return disease
    return " OR ".join(config.DISEASES)


async def search(gene: str, disease: str | None = None, top: int = 10) -> TrialEvidence:
    """Return studies mentioning ``gene`` for one disease, or any in-scope disease if None."""
    cond = condition_query(disease)
    params: dict[str, Any] = {"query.term": gene, "query.cond": cond, "pageSize": top,
                              "countTotal": "true", "fields": FIELDS}
    page_params = {"term": gene, "cond": cond}
    page_url = f"https://clinicaltrials.gov/search?{urlencode(page_params)}"

    async def fetch() -> dict[str, Any]:
        return await get_json(config.TRIALS_STUDIES_URL, params)

    data = await cached("trials", params, fetch)
    trials = []
    for s in data.get("studies", []):
        ps = s.get("protocolSection", {})
        nct = ps.get("identificationModule", {}).get("nctId")
        if not nct:
            continue
        trials.append(Trial(
            nct_id=nct,
            title=ps.get("identificationModule", {}).get("briefTitle", ""),
            status=ps.get("statusModule", {}).get("overallStatus"),
            phases=ps.get("designModule", {}).get("phases", []),
            source_url=config.TRIALS_STUDY_PAGE_URL.format(nct_id=nct),
        ))
    query = f"{gene} (condition: {disease or 'any in-scope neurological disease'})"
    return TrialEvidence(query=query, count=data.get("totalCount", len(trials)),
                         trials=trials, source_urls=[page_url])
