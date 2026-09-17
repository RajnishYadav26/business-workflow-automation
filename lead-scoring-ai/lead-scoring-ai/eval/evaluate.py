"""
Evaluation for a ranking/scoring problem — deliberately different tools
than support-triage-ai's classification eval (F1/confusion matrix).

Reports:
  - precision@k: of the top-k scored leads, how many actually converted?
  - AUC (rank-based): probability a random converted lead outscores a
    random non-converted lead. Computed via the Mann-Whitney U
    statistic — no numpy/sklearn needed.
  - Calibration check: average score for converted vs non-converted leads

Run:
    python -m eval.evaluate
"""

import json
import os
from pathlib import Path

from src.extraction import call_llm_extraction, mock_extraction
from src.schema import LeadInput
from src.scoring_logic import score_lead

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "sample_leads.json"

USE_LIVE_LLM = bool(os.environ.get("ANTHROPIC_API_KEY"))


def precision_at_k(ranked, k):
    top_k = ranked[:k]
    hits = sum(1 for lead in top_k if lead["converted"])
    return hits / k


def rank_auc(ranked):
    """Mann-Whitney U-based AUC: for every (converted, not-converted) pair,
    what fraction of the time does the converted lead score higher?"""
    positives = [r["score"] for r in ranked if r["converted"]]
    negatives = [r["score"] for r in ranked if not r["converted"]]
    if not positives or not negatives:
        return None

    wins = 0.0
    for p in positives:
        for n in negatives:
            if p > n:
                wins += 1
            elif p == n:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


def evaluate():
    with open(DATA_PATH) as f:
        raw_leads = json.load(f)

    backend = "LIVE (Claude API)" if USE_LIVE_LLM else "MOCK (offline)"
    print(f"Evaluating on {len(raw_leads)} labeled leads — backend: {backend}\n")

    results = []
    for r in raw_leads:
        lead = LeadInput(
            lead_id=r["lead_id"], company_name=r["company_name"], industry=r["industry"],
            company_size=r["company_size"], days_since_last_contact=r["days_since_last_contact"],
            notes_text=r["notes_text"],
        )
        extraction = call_llm_extraction(lead.notes_text) if USE_LIVE_LLM else mock_extraction(lead.notes_text)
        scoring = score_lead(lead, extraction)
        results.append({
            "lead_id": r["lead_id"], "company_name": r["company_name"],
            "score": scoring.score, "tier": scoring.tier.value, "converted": r["converted"],
        })

    ranked = sorted(results, key=lambda r: r["score"], reverse=True)

    print(f"{'Rank':<6}{'Lead':<8}{'Company':<24}{'Score':<8}{'Tier':<8}Converted?")
    print("-" * 66)
    for i, r in enumerate(ranked, 1):
        marker = "YES" if r["converted"] else "no"
        print(f"{i:<6}{r['lead_id']:<8}{r['company_name']:<24}{r['score']:<8}{r['tier']:<8}{marker}")

    print("-" * 66)
    for k in (3, 5, 10):
        if k <= len(ranked):
            print(f"Precision@{k}: {precision_at_k(ranked, k):.2f}")

    auc = rank_auc(ranked)
    print(f"\nRank AUC: {auc:.2f}" if auc is not None else "\nRank AUC: undefined (need both classes)")

    converted_scores = [r["score"] for r in ranked if r["converted"]]
    not_converted_scores = [r["score"] for r in ranked if not r["converted"]]
    print(f"\nAvg score — converted leads:     {sum(converted_scores) / len(converted_scores):.1f}")
    print(f"Avg score — non-converted leads:  {sum(not_converted_scores) / len(not_converted_scores):.1f}")


if __name__ == "__main__":
    evaluate()
