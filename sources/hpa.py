"""Human Protein Atlas client: brain expression, secretome class and blood concentration.

Uses ``/api/search_download.php`` with explicit column codes (documented at
https://www.proteinatlas.org/about/help/dataaccess). Field names checked against a live
response (2026-12-19). Notes from that check:
  * the search is fuzzy (``GFAP`` also returns ``HGFAC``), so rows are filtered by Ensembl ID;
  * numeric values arrive as strings or numbers; unknown column codes are silently dropped;
  * blood concentrations are in pg/L.
"""

from __future__ import annotations

from typing import Any

import config
from cache import cached
from http_client import SourceError, get_json
from models import BrainExpression, ExpressionValue, PlasmaMeasurement

BRAIN_REGIONS = [
    "amygdala", "basal_ganglia", "cerebellum", "cerebral_cortex", "hippocampal_formation",
    "hypothalamus", "medulla_oblongata", "midbrain", "pons", "spinal_cord", "thalamus",
]
BRAIN_CELL_TYPES = [
    "Brain_excitatory_neurons", "Brain_inhibitory_neurons", "Other_brain_neurons",
    "Astrocytes", "Oligodendrocytes", "Oligodendrocyte_progenitor_cells", "Microglia",
]
BASE_COLUMNS = ["g", "eg", "rnats", "rnatsm", "rnabrs", "rnasnbs", "rnasnbsm", "secl",
                "blconcia", "blconcms"]
COLUMNS = ",".join(
    BASE_COLUMNS
    + [f"brain_RNA_{r}" for r in BRAIN_REGIONS]
    + [f"sc_RNA_{c}" for c in BRAIN_CELL_TYPES]
)
# HPA tissue names (consolidated and brain sub-regions) that count as "brain".
BRAIN_TISSUES = {
    "brain", "cerebral cortex", "cerebellum", "basal ganglia", "hippocampal formation",
    "hypothalamus", "midbrain", "spinal cord", "amygdala", "thalamus", "pons",
    "medulla oblongata", "choroid plexus",
}
ELEVATED = {"Tissue enriched", "Group enriched", "Tissue enhanced"}


def gene_page(ensg: str, symbol: str | None) -> str:
    """Return the HPA web page for a gene."""
    if symbol:
        return config.HPA_GENE_PAGE_URL.format(ensg=ensg, symbol=symbol)
    return f"https://www.proteinatlas.org/{ensg}"


def to_float(value: Any) -> float | None:
    """Convert an HPA value (string, number or null) to float."""
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def fetch_row(ensg: str) -> dict[str, Any]:
    """Fetch the HPA row for one Ensembl gene ID.

    Raises:
        SourceError: if HPA has no row for this gene.

    """
    params = {"search": ensg, "format": "json", "columns": COLUMNS, "compress": "no"}

    async def fetch() -> dict[str, Any]:
        rows = await get_json(config.HPA_SEARCH_URL, params)
        for row in rows or []:
            if row.get("Ensembl") == ensg:
                return row
        raise SourceError(f"Human Protein Atlas has no entry for {ensg}")

    return await cached("hpa", params, fetch)


def brain_expression(ensg: str, row: dict[str, Any]) -> BrainExpression:
    """Build the brain-expression section from an HPA row."""
    symbol = row.get("Gene")
    url = gene_page(ensg, symbol)
    tissue_url = f"{url}/tissue"
    brain_url = f"{url}/brain"
    cell_url = f"{url}/single+cell"

    specific = row.get("RNA tissue specific nTPM") or {}
    tissues = sorted(specific)
    category = row.get("RNA tissue specificity")
    brain_in_specific = any(t.lower() in BRAIN_TISSUES for t in tissues)
    enriched = bool(category in ELEVATED and brain_in_specific) if category else None

    regions = []
    for r in BRAIN_REGIONS:
        key = f"Brain RNA - {r.replace('_', ' ')} [nTPM]"
        if key in row:
            regions.append(ExpressionValue(name=r.replace("_", " "), value=to_float(row[key]),
                                           unit="nTPM", source_url=brain_url))
    cells = []
    for c in BRAIN_CELL_TYPES:
        key = f"Single Cell Type RNA - {c.replace('_', ' ')} [nCPM]"
        if key in row:
            cells.append(ExpressionValue(name=c.replace("_", " "), value=to_float(row[key]),
                                         unit="nCPM", source_url=cell_url))

    return BrainExpression(
        gene=symbol or ensg, ensembl_gene_id=ensg, tissue_specificity=category,
        tissue_specificity_tissues=tissues,
        brain_specificity=row.get("RNA brain regional specificity"),
        brain_regions=regions, brain_cell_types=cells, brain_enriched=enriched,
        source_urls=[tissue_url, brain_url, cell_url],
    )


def plasma_measurements(ensg: str, row: dict[str, Any]) -> list[PlasmaMeasurement]:
    """Return HPA blood concentrations (immunoassay and mass spectrometry)."""
    url = f"{gene_page(ensg, row.get('Gene'))}/blood"
    out = []
    for method, key in [
        ("immunoassay", "Blood concentration - Conc. blood IM [pg/L]"),
        ("mass spectrometry", "Blood concentration - Conc. blood MS [pg/L]"),
    ]:
        value = to_float(row.get(key))
        if value is not None:
            out.append(PlasmaMeasurement(method=method, value=value, unit="pg/L",
                                         source_url=url))
    return out
