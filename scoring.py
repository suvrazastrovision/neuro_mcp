"""Transparent biomarker score built from the evidence sections.

Each component yields a value in [0, 1] (or None when its data is missing), a reason and
its source URLs. The total is the weighted mean over the components that have data,
scaled to 0-100, so missing data is never counted as zero evidence; instead it lowers
``coverage`` and ``confidence`` and is listed as a limitation.
"""

from __future__ import annotations

import math

import config
from models import (
    BiomarkerScore,
    BrainExpression,
    DiseaseAssociations,
    Evidence,
    FluidDetectability,
    ScoreComponent,
)

# Value of HPA RNA tissue-specificity categories when brain is among the elevated tissues.
BRAIN_CATEGORY_VALUE = {"Tissue enriched": 1.0, "Group enriched": 0.85, "Tissue enhanced": 0.7}
# Value when brain is not among the elevated tissues.
NOT_BRAIN_SPECIFIC_VALUE = 0.1
CELL_TYPE_BONUS = 0.1  # added when one brain cell type clearly dominates
CELL_TYPE_DOMINANCE = 4.0  # top cell type nCPM >= this many times the median
LITERATURE_SHARE = 0.7  # share of the literature/trials component from PubMed


def _ok(section: object | None) -> bool:
    return section is not None and getattr(section, "status", "ok") == "ok"


def brain_specificity(brain: BrainExpression | None) -> ScoreComponent:
    """Score brain specificity from HPA tissue category and brain cell-type signal."""
    w = config.SCORING_WEIGHTS["brain_specificity"]
    if not _ok(brain) or brain is None or brain.tissue_specificity is None:
        reason = brain.error if brain and brain.error else "No HPA tissue specificity data."
        return ScoreComponent(name="brain_specificity", weight=w, value=None,
                              weighted_points=0.0, reason=reason, data_available=False)
    if brain.brain_enriched:
        value = BRAIN_CATEGORY_VALUE.get(brain.tissue_specificity, 0.7)
        reason = (f"HPA: '{brain.tissue_specificity}' with brain among elevated tissues "
                  f"({', '.join(brain.tissue_specificity_tissues)}).")
    else:
        value = NOT_BRAIN_SPECIFIC_VALUE
        tissues = ", ".join(brain.tissue_specificity_tissues) or "none"
        reason = (f"HPA: '{brain.tissue_specificity}'; brain is not an elevated tissue "
                  f"(elevated: {tissues}).")
    cells = sorted((c for c in brain.brain_cell_types if c.value is not None),
                   key=lambda c: -(c.value or 0.0))
    if len(cells) >= 3 and brain.brain_enriched:
        values = sorted(c.value or 0.0 for c in cells)
        median = values[len(values) // 2]
        top = cells[0]
        if (top.value or 0.0) >= CELL_TYPE_DOMINANCE * max(median, 1.0):
            value = min(1.0, value + CELL_TYPE_BONUS)
            reason += f" Strong cell-type signal: {top.name} ({top.value:g} nCPM)."
    return ScoreComponent(name="brain_specificity", weight=w, value=value,
                          weighted_points=round(w * value * 100, 2), reason=reason,
                          data_available=True, source_urls=brain.source_urls)


def fluid_detectability(fluid: FluidDetectability | None,
                        brain: ScoreComponent | None = None) -> ScoreComponent:
    """Score blood and CSF detectability; 'unknown' parts are left out, not scored as 0.

    For a brain biomarker, presence in a fluid only counts as much as the protein is of
    brain origin, so the value is multiplied by the brain-specificity value when that is
    known. Without brain data no gate is applied (that gap is reported as missing data).
    """
    w = config.SCORING_WEIGHTS["fluid_detectability"]
    if fluid is None or fluid.status != "ok":
        reason = fluid.error if fluid and fluid.error else "No fluid detectability data."
        return ScoreComponent(name="fluid_detectability", weight=w, value=None,
                              weighted_points=0.0, reason=reason, data_available=False)
    parts = {"blood": fluid.detectable_in_blood, "CSF": fluid.detectable_in_csf}
    known = {k: v for k, v in parts.items() if v != "unknown"}
    if not known:
        return ScoreComponent(name="fluid_detectability", weight=w, value=None,
                              weighted_points=0.0, data_available=False,
                              reason="Detectability unknown in both blood and CSF.",
                              source_urls=fluid.source_urls)
    value = sum(1.0 for v in known.values() if v == "yes") / len(known)
    reason = "; ".join(f"{k}: {v}" for k, v in parts.items())
    unknown = [k for k, v in parts.items() if v == "unknown"]
    if unknown:
        reason += f" (scored on {', '.join(known)} only)"
    if brain is not None and brain.data_available and brain.value is not None and value:
        value *= brain.value
        reason += (f"; weighted by brain specificity {brain.value:g}, since a brain-disease fluid "
                   "marker must come from the brain")
    return ScoreComponent(name="fluid_detectability", weight=w, value=value,
                          weighted_points=round(w * value * 100, 2), reason=reason + ".",
                          data_available=True, source_urls=fluid.source_urls)


def disease_association(assoc: DiseaseAssociations | None) -> ScoreComponent:
    """Score the maximum Open Targets association across in-scope diseases."""
    w = config.SCORING_WEIGHTS["disease_association"]
    if not _ok(assoc) or assoc is None:
        reason = assoc.error if assoc and assoc.error else "No Open Targets data."
        return ScoreComponent(name="disease_association", weight=w, value=None,
                              weighted_points=0.0, reason=reason, data_available=False)
    value = assoc.max_score or 0.0
    if assoc.max_score is None:
        reason = "Open Targets reports no association with any in-scope disease."
    else:
        reason = (f"Max Open Targets association {value:.3f} "
                  f"({assoc.max_score_disease}).")
    urls = [a.source_url for a in assoc.associations if a.overall_score is not None]
    return ScoreComponent(name="disease_association", weight=w, value=value,
                          weighted_points=round(w * value * 100, 2), reason=reason,
                          data_available=True, source_urls=urls or assoc.source_urls)


def literature_trials(evidence: Evidence | None) -> ScoreComponent:
    """Score log-scaled PubMed count and number of trials."""
    w = config.SCORING_WEIGHTS["literature_trials"]
    lit = evidence.literature if evidence else None
    tri = evidence.trials if evidence else None
    lit_ok = _ok(lit) and lit is not None and lit.count is not None
    tri_ok = _ok(tri) and tri is not None and tri.count is not None
    if not (lit_ok or tri_ok):
        return ScoreComponent(name="literature_trials", weight=w, value=None,
                              weighted_points=0.0, data_available=False,
                              reason="PubMed and ClinicalTrials.gov both unavailable.")
    parts: list[tuple[float, float]] = []
    reasons, urls = [], []
    if lit_ok and lit is not None:
        lv = min(1.0, math.log10((lit.count or 0) + 1)
                 / math.log10(config.PUBMED_COUNT_FOR_FULL_SCORE + 1))
        parts.append((LITERATURE_SHARE, lv))
        reasons.append(f"{lit.count} PubMed articles")
        urls += lit.source_urls
    if tri_ok and tri is not None:
        tv = min(1.0, (tri.count or 0) / config.TRIALS_COUNT_FOR_FULL_SCORE)
        parts.append((1 - LITERATURE_SHARE, tv))
        reasons.append(f"{tri.count} ClinicalTrials.gov studies")
        urls += tri.source_urls
    value = sum(s * v for s, v in parts) / sum(s for s, _ in parts)
    return ScoreComponent(name="literature_trials", weight=w, value=round(value, 4),
                          weighted_points=round(w * value * 100, 2),
                          reason=", ".join(reasons) + ".", data_available=True,
                          source_urls=urls)


def label_for(total: float) -> str:
    """Map a 0-100 total to the configured label."""
    if total >= config.LABEL_THRESHOLDS["strong candidate"]:
        return "strong candidate"
    if total >= config.LABEL_THRESHOLDS["possible candidate"]:
        return "possible candidate"
    return "weak/limited evidence"


def score(
    brain: BrainExpression | None,
    fluid: FluidDetectability | None,
    assoc: DiseaseAssociations | None,
    evidence: Evidence | None,
) -> tuple[BiomarkerScore, list[str]]:
    """Combine the four components into a score; return it with the scoring limitations."""
    brain_comp = brain_specificity(brain)
    comps = [brain_comp, fluid_detectability(fluid, brain_comp),
             disease_association(assoc), literature_trials(evidence)]
    available = [c for c in comps if c.data_available and c.value is not None]
    coverage = sum(c.weight for c in available)
    total = (sum(c.weight * (c.value or 0.0) for c in available) / coverage * 100
             if coverage else 0.0)
    limitations = [f"No data for {c.name}: {c.reason}" for c in comps if not c.data_available]
    if fluid is not None and fluid.status == "ok":
        for part, v in [("blood", fluid.detectable_in_blood), ("CSF", fluid.detectable_in_csf)]:
            if v == "unknown":
                limitations.append(f"Detectability in {part} is unknown, not scored.")
    partial = any("unknown" in c.reason for c in available)
    if coverage >= 0.99 and not partial:
        confidence = "high"
    elif coverage >= 0.7:
        confidence = "medium"
    else:
        confidence = "low"
    return BiomarkerScore(total=round(total, 1), label=label_for(total),  # type: ignore[arg-type]
                          confidence=confidence, coverage=round(coverage, 2),
                          components=comps), limitations
