import pytest

import scoring
from models import (
    BrainExpression,
    DiseaseAssociations,
    Evidence,
    ExpressionValue,
    FluidDetectability,
    LiteratureEvidence,
    TrialEvidence,
)


def brain(category="Tissue enriched", enriched=True, cells=None):
    cells = cells or {"Astrocytes": 800.0, "Neurons": 2.0, "Microglia": 18.0, "Oligos": 14.0}
    return BrainExpression(gene="X", tissue_specificity=category,
                           tissue_specificity_tissues=["brain"] if enriched else ["liver"],
                           brain_enriched=enriched,
                           brain_cell_types=[ExpressionValue(name=k, value=v, source_url="u")
                                             for k, v in cells.items()],
                           source_urls=["https://hpa/brain"])


def fluid(blood="yes", csf="yes"):
    return FluidDetectability(gene="X", detectable_in_blood=blood, detectable_in_csf=csf,
                              source_urls=["https://hpa/blood"])


def assoc(score=0.5):
    return DiseaseAssociations(gene="X", max_score=score, max_score_disease="AD",
                               source_urls=["https://ot"])


def evidence(papers=1000, n_trials=10, lit_status="ok"):
    return Evidence(gene="X", disease=None,
                    literature=LiteratureEvidence(query="q", count=papers, status=lit_status,
                                                  source_urls=["https://pubmed"]),
                    trials=TrialEvidence(query="q", count=n_trials,
                                         source_urls=["https://ctgov"]))


def test_weights_sum_to_one():
    import config
    assert sum(config.SCORING_WEIGHTS.values()) == pytest.approx(1.0)


def test_full_evidence_scores_high():
    s, lims = scoring.score(brain(), fluid(), assoc(1.0), evidence())
    assert s.total == 100.0 and s.label == "strong candidate"
    assert s.confidence == "high" and s.coverage == 1.0 and lims == []


def test_components_have_reasons_and_sources():
    s, _ = scoring.score(brain(), fluid(), assoc(0.5), evidence())
    for c in s.components:
        assert c.reason and c.source_urls


def test_brain_categories():
    assert scoring.brain_specificity(brain("Group enriched", cells={"a": 1, "b": 1, "c": 1})
                                     ).value == 0.85
    assert scoring.brain_specificity(brain("Tissue enhanced", cells={"a": 1, "b": 1, "c": 1})
                                     ).value == 0.7
    assert scoring.brain_specificity(brain("Tissue enriched", enriched=False)).value == 0.1


def test_cell_type_bonus_capped():
    c = scoring.brain_specificity(brain("Group enriched"))
    assert c.value == pytest.approx(0.95) and "Astrocytes" in c.reason
    assert scoring.brain_specificity(brain("Tissue enriched")).value == 1.0


def test_missing_section_is_not_zero():
    full, _ = scoring.score(brain(), fluid(), assoc(1.0), evidence())
    missing, lims = scoring.score(None, fluid(), assoc(1.0), evidence())
    assert missing.total == full.total == 100.0  # rescaled, not penalised as 0
    assert missing.coverage == pytest.approx(0.7) and missing.confidence == "medium"
    assert any("brain_specificity" in x for x in lims)
    assert missing.components[0].data_available is False


def test_unavailable_section_counts_as_missing():
    b = BrainExpression(gene="X", status="unavailable", error="HPA down")
    s, lims = scoring.score(b, fluid(), assoc(1.0), evidence())
    assert s.components[0].data_available is False and "HPA down" in lims[0]


def test_unknown_csf_scores_on_blood_only():
    c = scoring.fluid_detectability(fluid(blood="yes", csf="unknown"))
    assert c.value == 1.0 and "blood only" in c.reason
    s, lims = scoring.score(brain(), fluid("yes", "unknown"), assoc(1.0), evidence())
    assert s.confidence == "medium"
    assert any("CSF is unknown" in x for x in lims)


def test_fluid_all_unknown_is_missing():
    c = scoring.fluid_detectability(fluid("unknown", "unknown"))
    assert c.data_available is False and c.value is None


def test_no_disease_association_is_zero_not_missing():
    c = scoring.disease_association(DiseaseAssociations(gene="X", max_score=None))
    assert c.data_available is True and c.value == 0.0


def test_literature_log_scale_and_trials():
    assert scoring.literature_trials(evidence(0, 0)).value == 0.0
    mid = scoring.literature_trials(evidence(30, 5)).value
    assert 0.4 < mid < 0.7
    assert scoring.literature_trials(evidence(10**6, 100)).value == 1.0


def test_literature_unavailable_uses_trials_only():
    c = scoring.literature_trials(evidence(lit_status="unavailable", n_trials=5))
    assert c.value == pytest.approx(0.5)


def test_labels():
    assert scoring.label_for(60) == "strong candidate"
    assert scoring.label_for(59.9) == "possible candidate"
    assert scoring.label_for(39.9) == "weak/limited evidence"


def test_nothing_available():
    s, lims = scoring.score(None, None, None, None)
    assert s.total == 0.0 and s.coverage == 0 and s.confidence == "low" and len(lims) == 4


def test_fluid_weighted_by_brain_specificity():
    not_brain = scoring.brain_specificity(brain("Tissue enriched", enriched=False))
    c = scoring.fluid_detectability(fluid(), not_brain)
    assert c.value == pytest.approx(0.1) and "brain specificity 0.1" in c.reason
    brainy = scoring.brain_specificity(brain())
    assert scoring.fluid_detectability(fluid(), brainy).value == 1.0


def test_fluid_not_gated_without_brain_data():
    missing = scoring.brain_specificity(None)
    assert scoring.fluid_detectability(fluid(), missing).value == 1.0


def test_blood_only_non_brain_protein_scores_low():
    s, _ = scoring.score(brain("Tissue enriched", enriched=False), fluid("yes", "unknown"),
                         assoc(0.1), evidence(1000, 10))
    assert s.total < 40
