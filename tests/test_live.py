"""Live validation against the real APIs. Skipped by default; run with ``pytest -m live``.

Expectation from the task: NEFL, GFAP and MAPT score >= 60; ALB and HBB score < 40.
If this fails, the test output explains which components drove the result. Weights
must not be tuned just to make it pass.
"""

import pytest

import server

pytestmark = pytest.mark.live


def explain(p) -> str:
    parts = [f"{c.name}={c.weighted_points if c.data_available else 'n/a'} ({c.reason})"
             for c in p.score.components]
    return f"{p.identity.gene_symbol}: total {p.score.total}; " + "; ".join(parts)


@pytest.mark.parametrize("gene", ["NEFL", "GFAP", "MAPT"])
async def test_known_markers_score_high(gene):
    p = await server.biomarker_profile(gene)
    assert p.score is not None, p.summary_markdown
    assert p.score.total >= 60, explain(p)


@pytest.mark.parametrize("gene", ["ALB", "HBB"])
async def test_non_neural_proteins_score_low(gene):
    p = await server.biomarker_profile(gene)
    assert p.score is not None, p.summary_markdown
    assert p.score.total < 40, explain(p)
