import httpx
import pytest
import respx

import config
from http_client import SourceError, get_json
from sources import hpa, opentargets, pride, pubmed, trials, uniprot
from tests import fixtures as fx


# --- http_client -------------------------------------------------------------
@respx.mock
async def test_retries_then_succeeds():
    route = respx.get("https://example.org/x").mock(side_effect=[
        httpx.Response(503), httpx.ConnectError("boom"), httpx.Response(200, json={"ok": 1})])
    assert await get_json("https://example.org/x") == {"ok": 1}
    assert route.call_count == 3


@respx.mock
async def test_gives_up_after_retries():
    respx.get("https://example.org/x").mock(return_value=httpx.Response(503))
    with pytest.raises(SourceError, match="after 3 attempt"):
        await get_json("https://example.org/x")


@respx.mock
async def test_user_agent_sent():
    route = respx.get("https://example.org/x").mock(return_value=httpx.Response(200, json={}))
    await get_json("https://example.org/x")
    assert route.calls[0].request.headers["User-Agent"] == config.USER_AGENT


# --- UniProt -----------------------------------------------------------------
@respx.mock
async def test_uniprot_resolves_gfap():
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.UNIPROT_GFAP))
    r = await uniprot.resolve("GFAP")
    assert r.status == "ok"
    assert (r.accession, r.gene_symbol, r.ensembl_gene_id) == ("P14136", "GFAP",
                                                               "ENSG00000131095")
    assert r.secreted == "no" and r.subcellular_locations == ["Cytoplasm"]
    assert r.source_urls == ["https://www.uniprot.org/uniprotkb/P14136/entry"]


@respx.mock
async def test_uniprot_primary_symbol_beats_synonym():
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.UNIPROT_ALB_EXACT))
    r = await uniprot.resolve("ALB")
    assert r.accession == "P02768" and r.secreted == "yes"


@respx.mock
async def test_uniprot_ambiguous_returns_candidates():
    respx.get(config.UNIPROT_SEARCH_URL).mock(side_effect=[
        httpx.Response(200, json={"results": []}),
        httpx.Response(200, json=fx.UNIPROT_TAU_TEXT)])
    r = await uniprot.resolve("tau")
    assert r.status == "ambiguous"
    assert [c.gene_symbol for c in r.candidates] == ["TTBK1", "TTBK2"]


@respx.mock
async def test_uniprot_not_found():
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json={"results": []}))
    r = await uniprot.resolve("xyzzy123")
    assert r.status == "not_found"


# --- HPA ---------------------------------------------------------------------
@respx.mock
async def test_hpa_filters_fuzzy_hits_and_parses():
    respx.get(config.HPA_SEARCH_URL).mock(return_value=httpx.Response(200, json=fx.HPA_GFAP))
    row = await hpa.fetch_row("ENSG00000131095")
    b = hpa.brain_expression("ENSG00000131095", row)
    assert b.gene == "GFAP" and b.brain_enriched is True
    assert {c.name: c.value for c in b.brain_cell_types}["Astrocytes"] == 800.6
    assert {r.name for r in b.brain_regions} == {"cerebral cortex", "cerebellum"}
    plasma = hpa.plasma_measurements("ENSG00000131095", row)
    assert [(p.method, p.value) for p in plasma] == [("mass spectrometry", 67000000.0)]
    assert plasma[0].source_url.endswith("ENSG00000131095-GFAP/blood")


@respx.mock
async def test_hpa_not_brain_enriched():
    respx.get(config.HPA_SEARCH_URL).mock(return_value=httpx.Response(200, json=fx.HPA_ALB))
    row = await hpa.fetch_row("ENSG00000163631")
    assert hpa.brain_expression("ENSG00000163631", row).brain_enriched is False


@respx.mock
async def test_hpa_missing_gene_raises():
    respx.get(config.HPA_SEARCH_URL).mock(return_value=httpx.Response(200, json=fx.HPA_ALB))
    with pytest.raises(SourceError, match="no entry"):
        await hpa.fetch_row("ENSG00000000000")


# --- Open Targets --------------------------------------------------------------
@respx.mock
async def test_opentargets_associations():
    route = respx.post(config.OPENTARGETS_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, json=fx.OT_GFAP))
    r = await opentargets.associations("GFAP", "ENSG00000131095")
    assert r.max_score_disease == "Alzheimer's disease"
    assert r.max_score == pytest.approx(0.1241, abs=1e-4)
    assert len(r.associations) == len(config.DISEASES)
    missing = [a for a in r.associations if a.overall_score is None]
    assert len(missing) == len(config.DISEASES) - 2
    sent = route.calls[0].request.read().decode()
    assert "MONDO_0004975" in sent


def test_opentargets_rejects_out_of_scope():
    with pytest.raises(ValueError, match="not in scope"):
        opentargets.resolve_diseases(["glioblastoma"])


def test_opentargets_accepts_curly_apostrophe_and_ot_name():
    assert list(opentargets.resolve_diseases(["Alzheimer\u2019s disease"])) == [
        "Alzheimer's disease"]
    assert list(opentargets.resolve_diseases(["brain injury"])) == ["traumatic brain injury"]


@respx.mock
async def test_opentargets_graphql_error():
    respx.post(config.OPENTARGETS_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, json={"errors": [{"message": "bad query"}]}))
    with pytest.raises(SourceError, match="bad query"):
        await opentargets.associations("GFAP", "ENSG00000131095")


# --- PRIDE -------------------------------------------------------------------
@respx.mock
async def test_pride_keeps_only_human_csf():
    respx.get(f"{config.PRIDE_BASE_URL}/search/projects").mock(
        return_value=httpx.Response(200, json=fx.PRIDE_GFAP))
    projects, n = await pride.csf_projects("GFAP")
    assert n == 1 and projects[0].accession == "PXD099001"
    assert projects[0].source_url.endswith("/projects/PXD099001")


# --- PubMed ------------------------------------------------------------------
def test_pubmed_query_format():
    assert pubmed.build_query("GFAP") == "GFAP[tiab] AND biomarker AND (CSF OR plasma OR serum)"
    assert "Alzheimer Disease" in pubmed.build_query("GFAP", "Alzheimer's disease")


@respx.mock
async def test_pubmed_search(monkeypatch):
    monkeypatch.setattr(config, "NCBI_API_KEY", "k")
    es = respx.get(config.PUBMED_ESEARCH_URL).mock(
        return_value=httpx.Response(200, json=fx.PUBMED_ESEARCH))
    respx.get(config.PUBMED_ESUMMARY_URL).mock(
        return_value=httpx.Response(200, json=fx.PUBMED_ESUMMARY))
    r = await pubmed.search("GFAP")
    assert r.count == 2638
    assert [(p.pmid, p.year) for p in r.top_recent] == [("42833333", 2027), ("42668129", 2027)]
    assert r.top_recent[0].source_url == "https://pubmed.ncbi.nlm.nih.gov/42833333/"
    assert es.calls[0].request.url.params["api_key"] == "k"


# --- ClinicalTrials.gov ------------------------------------------------------
@respx.mock
async def test_trials_search():
    route = respx.get(config.TRIALS_STUDIES_URL).mock(
        return_value=httpx.Response(200, json=fx.TRIALS_GFAP))
    r = await trials.search("GFAP", "Alzheimer's disease")
    assert r.count == 639
    assert r.trials[1].nct_id == "NCT03014804" and r.trials[1].phases == ["PHASE2"]
    assert r.trials[0].source_url == "https://clinicaltrials.gov/study/NCT06460363"
    assert route.calls[0].request.url.params["query.cond"] == "Alzheimer's disease"


@respx.mock
async def test_overall_deadline_without_timeout_retry(monkeypatch):
    import asyncio

    from http_client import request
    monkeypatch.setattr(config, "HTTP_TIMEOUT_SECONDS", 0.2)

    calls = []

    async def slow(_request):
        calls.append(1)
        await asyncio.sleep(5)
        return httpx.Response(200)

    respx.get("https://example.org/slow").mock(side_effect=slow)
    with pytest.raises(SourceError, match="timed out after 0.2 s"):
        await request("GET", "https://example.org/slow", retry_timeouts=False)
    assert len(calls) == 1


@respx.mock
async def test_pride_timeout_marks_csf_unavailable(monkeypatch):
    import server
    respx.get(f"{config.PRIDE_BASE_URL}/search/projects").mock(
        side_effect=httpx.ReadTimeout("slow"))
    respx.get(config.HPA_SEARCH_URL).mock(return_value=httpx.Response(200, json=fx.HPA_GFAP))
    respx.get(config.UNIPROT_SEARCH_URL).mock(return_value=httpx.Response(200,
                                                                          json=fx.UNIPROT_GFAP))
    f = await server.fluid_detectability("GFAP")
    assert f.csf_status == "unavailable" and "timed out" in f.csf_error
    assert f.detectable_in_csf == "unknown" and f.detectable_in_blood == "yes"


def test_pubmed_query_with_synonyms():
    q = pubmed.build_query("NEFL", synonyms=["NF68", "NFL", "NF-L", "NEFL", "L", "68",
                                             "68 kDa neurofilament protein"])
    assert q.startswith('(NEFL[tiab] OR NF68[tiab] OR NFL[tiab] OR "NF-L"[tiab] OR '
                        '"68 kDa neurofilament protein"[tiab]) AND biomarker')
    assert q.count("NEFL") == 1 and "OR L[tiab]" not in q and "OR 68[tiab]" not in q


@respx.mock
async def test_trials_default_to_in_scope_conditions():
    route = respx.get(config.TRIALS_STUDIES_URL).mock(
        return_value=httpx.Response(200, json=fx.TRIALS_GFAP))
    await trials.search("GFAP")
    cond = route.calls[0].request.url.params["query.cond"]
    assert cond == " OR ".join(config.DISEASES) and "Huntington's disease" in cond
