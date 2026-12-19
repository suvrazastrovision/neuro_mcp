"""Open Targets Platform GraphQL client: gene-disease association scores.

Query and fields checked against a live response (2026-12-19):
``target(ensemblId).associatedDiseases(Bs: [ids]).rows[].{disease{id name}, score,
datatypeScores[]{id score}}``.
"""

from __future__ import annotations

from typing import Any

import config
from cache import cached
from http_client import SourceError, post_json
from models import DatatypeScore, DiseaseAssociation, DiseaseAssociations

ASSOCIATION_QUERY = """
query Associations($ensg: String!, $ids: [String!]) {
  target(ensemblId: $ensg) {
    id
    approvedSymbol
    associatedDiseases(Bs: $ids, page: {index: 0, size: 50}) {
      count
      rows {
        disease { id name }
        score
        datatypeScores { id score }
      }
    }
  }
}
"""


def resolve_diseases(diseases: list[str] | None) -> dict[str, dict[str, str]]:
    """Map user disease names (case-insensitive) to configured diseases.

    Raises:
        ValueError: if a name is not in the configured disease scope.

    """
    if not diseases:
        return dict(config.DISEASES)
    lookup = {k.lower(): k for k in config.DISEASES}
    lookup.update({v["ot_name"].lower(): k for k, v in config.DISEASES.items()})
    out: dict[str, dict[str, str]] = {}
    for d in diseases:
        key = lookup.get(d.strip().lower().replace("\u2019", "'"))
        if key is None:
            raise ValueError(
                f"'{d}' is not in scope. Choose from: {', '.join(config.DISEASES)}"
            )
        out[key] = config.DISEASES[key]
    return out


async def fetch(ensg: str, disease_ids: list[str]) -> dict[str, Any]:
    """Run the association query and return the ``target`` object."""
    body = {"query": ASSOCIATION_QUERY, "variables": {"ensg": ensg, "ids": disease_ids}}

    async def run() -> dict[str, Any]:
        data = await post_json(config.OPENTARGETS_GRAPHQL_URL, body)
        if data.get("errors"):
            raise SourceError(f"Open Targets error: {data['errors'][0].get('message')}")
        target = (data.get("data") or {}).get("target")
        if target is None:
            raise SourceError(f"Open Targets has no target {ensg}")
        return target

    return await cached("opentargets", body["variables"], run)


async def associations(
    gene_symbol: str, ensg: str, diseases: list[str] | None = None
) -> DiseaseAssociations:
    """Return association scores between a gene and the in-scope diseases.

    Diseases with no Open Targets association are listed with ``overall_score`` None.
    """
    scope = resolve_diseases(diseases)
    target = await fetch(ensg, [v["id"] for v in scope.values()])
    rows = {r["disease"]["id"]: r for r in target["associatedDiseases"]["rows"]}
    out = []
    for name, info in scope.items():
        row = rows.get(info["id"])
        out.append(DiseaseAssociation(
            disease=name, disease_id=info["id"], ot_disease_name=info["ot_name"],
            overall_score=row["score"] if row else None,
            datatype_scores=[DatatypeScore(datatype=d["id"], score=d["score"])
                             for d in (row or {}).get("datatypeScores", [])],
            source_url=config.OPENTARGETS_ASSOC_PAGE_URL.format(ensg=ensg,
                                                                disease_id=info["id"]),
        ))
    scored = [a for a in out if a.overall_score is not None]
    best = max(scored, key=lambda a: a.overall_score or 0.0) if scored else None
    return DiseaseAssociations(
        gene=gene_symbol, ensembl_gene_id=ensg,
        associations=sorted(out, key=lambda a: -(a.overall_score or -1)),
        max_score=best.overall_score if best else None,
        max_score_disease=best.disease if best else None,
        source_urls=[f"https://platform.opentargets.org/target/{ensg}/associations"],
    )
