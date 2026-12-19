import json

import httpx
import pytest
import respx

import config
import server
from tests import fixtures as fx


def mock_all(pride_status=200, hpa_status=200):
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.UNIPROT_GFAP))
    respx.get(config.HPA_SEARCH_URL).mock(return_value=httpx.Response(hpa_status,
                                                                      json=fx.HPA_GFAP))
    respx.post(config.OPENTARGETS_GRAPHQL_URL).mock(return_value=httpx.Response(200,
                                                                                json=fx.OT_GFAP))
    respx.get(f"{config.PRIDE_BASE_URL}/search/projects").mock(
        return_value=httpx.Response(pride_status, json=fx.PRIDE_GFAP))
    respx.get(config.PUBMED_ESEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.PUBMED_ESEARCH))
    respx.get(config.PUBMED_ESUMMARY_URL).mock(return_value=httpx.Response(
        200, json=fx.PUBMED_ESUMMARY))
    respx.get(config.TRIALS_STUDIES_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.TRIALS_GFAP))


@respx.mock
async def test_profile_complete():
    mock_all()
    p = await server.biomarker_profile("GFAP", "alzheimer's disease")
    assert p.disease == "Alzheimer's disease"
    assert p.disclaimer == (
        "Research evidence summary only; not for diagnosis or clinical decisions.")
    assert p.disclaimer in p.summary_markdown
    assert p.fluid_detectability.detectable_in_blood == "yes"
    assert p.fluid_detectability.detectable_in_csf == "yes"
    assert p.score.coverage == 1.0 and 0 < p.score.total <= 100
    assert "https://www.uniprot.org/uniprotkb/P14136/entry" in p.source_urls
    assert "https://pubmed.ncbi.nlm.nih.gov/42833333/" in p.source_urls
    assert all(u.startswith("https://") for u in p.source_urls)
    json.loads(p.model_dump_json())  # serialisable


@respx.mock
async def test_failing_source_does_not_break_profile():
    mock_all(pride_status=500, hpa_status=500)
    p = await server.biomarker_profile("GFAP")
    assert p.brain_expression.status == "unavailable" and "HTTP 500" in p.brain_expression.error
    assert p.fluid_detectability.status == "unavailable"
    assert p.score is not None and p.score.confidence == "low"
    assert p.score.components[0].data_available is False
    assert any("PRIDE unavailable" in x for x in p.limitations)
    assert p.evidence.literature.count == 2638  # other sections still present


@respx.mock
async def test_csf_unknown_when_pride_has_no_csf_project():
    mock_all()
    respx.get(f"{config.PRIDE_BASE_URL}/search/projects").mock(
        return_value=httpx.Response(200, json=fx.PRIDE_GFAP[:1]))
    f = await server.fluid_detectability("GFAP")
    assert f.detectable_in_csf == "unknown" and "not evidence of absence" in f.csf_reason


@respx.mock
async def test_unresolved_protein_short_circuits():
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json={"results": []}))
    p = await server.biomarker_profile("xyzzy123")
    assert p.identity.status == "not_found" and p.score is None
    assert p.disclaimer


async def test_out_of_scope_disease_rejected():
    with pytest.raises(ValueError, match="not in scope"):
        await server.disease_associations("GFAP", ["glioblastoma"])


async def test_tools_registered():
    names = {t.name for t in await server.mcp.list_tools()}
    assert names == {"resolve_protein", "brain_expression", "fluid_detectability",
                     "disease_associations", "find_evidence", "biomarker_profile"}
