"""Benchmark: test whether the neuro_mcp score separates neuro fluid biomarkers from controls.

Runs ``biomarker_profile`` on every gene in ``evals/benchmark.json`` and compares the
score with a literature-only baseline (raw PubMed count for the gene symbol). Writes
``evals/results.json`` and ``evals/results.md``.

Usage: ``python evals/run_eval.py``
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import server  # noqa: E402
from sources import pubmed  # noqa: E402

HERE = Path(__file__).resolve().parent
CONCURRENCY = 3


def auroc(positives: list[float], negatives: list[float]) -> float:
    """Return the AUROC: chance a random positive outranks a random negative (ties = 0.5)."""
    if not positives or not negatives:
        raise ValueError("need at least one positive and one negative")
    wins = 0.0
    for p in positives:
        for n in negatives:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(positives) * len(negatives))


def accuracy(positives: list[float], negatives: list[float], threshold: float) -> float:
    """Return the share classified correctly: positives >= threshold, negatives below."""
    correct = sum(p >= threshold for p in positives) + sum(n < threshold for n in negatives)
    return correct / (len(positives) + len(negatives))


def best_threshold_accuracy(positives: list[float], negatives: list[float]) -> float:
    """Return the best accuracy any single threshold achieves (a fair baseline cut-off)."""
    candidates = sorted(set(positives + negatives)) + [float("inf")]
    return max(accuracy(positives, negatives, t) for t in candidates)


def all_sections_sourced(profile: Any) -> bool:
    """Return True if every evidence section and score component carries a source URL."""
    sections = [profile.identity, profile.brain_expression, profile.fluid_detectability,
                profile.disease_associations, profile.evidence.literature,
                profile.evidence.trials]
    comps = [c for c in profile.score.components if c.data_available]
    return all(s.source_urls for s in sections) and all(c.source_urls for c in comps)


async def evaluate(gene: str, group: str, sem: asyncio.Semaphore) -> dict[str, Any]:
    """Profile one gene and collect the fields the report needs."""
    async with sem:
        start = time.monotonic()
        profile = await server.biomarker_profile(gene)
        baseline = await pubmed.search(gene)  # symbol only, no synonyms
        elapsed = time.monotonic() - start
    unavailable = [name for name, s in [
        ("HPA", profile.brain_expression), ("Open Targets", profile.disease_associations),
        ("PubMed", profile.evidence.literature), ("ClinicalTrials.gov", profile.evidence.trials),
    ] if s.status != "ok"]
    if profile.fluid_detectability.csf_status != "ok":
        unavailable.append("PRIDE")
    return {
        "gene": gene, "group": group,
        "score": profile.score.total, "label": profile.score.label,
        "confidence": profile.score.confidence, "coverage": profile.score.coverage,
        "components": {c.name: c.weighted_points if c.data_available else None
                       for c in profile.score.components},
        "reasons": {c.name: c.reason for c in profile.score.components},
        "baseline_pubmed_count": baseline.count,
        "all_sections_sourced": all_sections_sourced(profile),
        "source_url_count": len(profile.source_urls),
        "unavailable_sources": unavailable,
        "seconds": round(elapsed, 1),
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute the separation and evidence-quality metrics."""
    pos = [r for r in rows if r["group"] == "biomarker"]
    neg = [r for r in rows if r["group"] == "control"]
    s_pos, s_neg = [r["score"] for r in pos], [r["score"] for r in neg]
    b_pos = [float(r["baseline_pubmed_count"]) for r in pos]
    b_neg = [float(r["baseline_pubmed_count"]) for r in neg]
    threshold = config.LABEL_THRESHOLDS["possible candidate"]
    return {
        "neuro_mcp": {
            "auroc": round(auroc(s_pos, s_neg), 3),
            "accuracy_at_40": round(accuracy(s_pos, s_neg, threshold), 3),
            "mean_biomarker": round(sum(s_pos) / len(s_pos), 1),
            "mean_control": round(sum(s_neg) / len(s_neg), 1),
        },
        "pubmed_count_baseline": {
            "auroc": round(auroc(b_pos, b_neg), 3),
            "best_threshold_accuracy": round(best_threshold_accuracy(b_pos, b_neg), 3),
        },
        "evidence": {
            "profiles_fully_sourced": sum(r["all_sections_sourced"] for r in rows),
            "profiles": len(rows),
            "mean_coverage": round(sum(r["coverage"] for r in rows) / len(rows), 2),
            "pride_unavailable": sum("PRIDE" in r["unavailable_sources"] for r in rows),
            "mean_seconds": round(sum(r["seconds"] for r in rows) / len(rows), 1),
        },
    }


def markdown(rows: list[dict[str, Any]], summary: dict[str, Any],
             bench: dict[str, Any]) -> str:
    """Render the results as a Markdown report."""
    why = {b["gene"]: b for b in bench["biomarkers"] + bench["controls"]}
    m, b, e = summary["neuro_mcp"], summary["pubmed_count_baseline"], summary["evidence"]
    threshold = config.LABEL_THRESHOLDS["possible candidate"]
    pos = [r for r in rows if r["group"] == "biomarker"]
    neg = [r for r in rows if r["group"] == "control"]
    lowest_pos = min(pos, key=lambda r: r["score"])
    highest_neg = max(neg, key=lambda r: r["score"])
    misses = [r for r in pos if r["score"] < threshold] + [r for r in neg
                                                           if r["score"] >= threshold]
    notes = [
        "## Notes",
        "",
        f"- **Margin:** lowest biomarker {lowest_pos['gene']} ({lowest_pos['score']}) vs "
        f"highest control {highest_neg['gene']} ({highest_neg['score']}).",
    ]
    for r in misses:
        notes.append(f"- **Miss: {r['gene']}** ({r['group']}, {r['score']}). Brain: "
                     f"{r['reasons']['brain_specificity']} Fluid: "
                     f"{r['reasons']['fluid_detectability']}")
    for r in rows:
        if r["components"]["fluid_detectability"] is None:
            notes.append(f"- **{r['gene']}: no fluid score.** "
                         f"{r['reasons']['fluid_detectability']}")
    notes += [
        "- **Baseline:** raw PubMed count for the gene symbol; controls such as albumin and "
        "haptoglobin are heavily published, so literature volume alone does not identify "
        "brain biomarkers.",
        "- **Caveats:** 20 genes is a small set, and the biomarkers were chosen as "
        "well-known examples, so these numbers show the score behaves sensibly rather than "
        "how it performs on new candidates.",
    ]
    lines = [
        "# neuro_mcp benchmark",
        "",
        f"Run {date.today().isoformat()} with `python evals/run_eval.py` on "
        f"{len(bench['biomarkers'])} established neuro fluid biomarkers and "
        f"{len(bench['controls'])} non-neural controls ([`benchmark.json`](benchmark.json), "
        "fixed before the first run).",
        "",
        "| Method | AUROC | Accuracy |",
        "|---|---|---|",
        f"| neuro_mcp score (cut-off 40) | {m['auroc']} | {m['accuracy_at_40']:.0%} |",
        f"| PubMed count only (best cut-off) | {b['auroc']} | "
        f"{b['best_threshold_accuracy']:.0%} |",
        "",
        f"Mean score: biomarkers {m['mean_biomarker']}, controls {m['mean_control']}. "
        f"Fully sourced profiles: {e['profiles_fully_sourced']}/{e['profiles']}. "
        f"Mean data coverage {e['mean_coverage']:.0%}; PRIDE unavailable in "
        f"{e['pride_unavailable']}/{e['profiles']}; mean {e['mean_seconds']} s per profile.",
        "",
        "| Gene | Group | Score | Label | Brain | Fluid | Disease | Lit/trials "
        "| PubMed (symbol) | Why |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: -r["score"]):
        c = r["components"]
        info = why[r["gene"]]
        reason = f"[{info['why']}]({info['review']})" if "review" in info else info["why"]
        lines.append(
            f"| {r['gene']} | {r['group']} | {r['score']} | {r['label']} | "
            f"{c['brain_specificity']} | {c['fluid_detectability']} | "
            f"{c['disease_association']} | {c['literature_trials']} | "
            f"{r['baseline_pubmed_count']} | {reason} |")
    return "\n".join(lines + [""] + notes) + "\n"


async def main() -> None:
    """Run the benchmark and write the result files."""
    logging.getLogger().setLevel(logging.WARNING)
    bench = json.loads((HERE / "benchmark.json").read_text(encoding="utf-8"))
    sem = asyncio.Semaphore(CONCURRENCY)
    jobs = [evaluate(b["gene"], "biomarker", sem) for b in bench["biomarkers"]]
    jobs += [evaluate(c["gene"], "control", sem) for c in bench["controls"]]
    rows = await asyncio.gather(*jobs)
    summary = summarise(rows)
    (HERE / "results.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    (HERE / "results.md").write_text(markdown(rows, summary, bench), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
