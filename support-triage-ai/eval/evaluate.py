"""
Evaluation: runs extraction against the labeled sample set and reports
per-category precision/recall + a confusion matrix, not just accuracy.

Run:
    python -m eval.evaluate
"""

import json
import os
from collections import defaultdict
from pathlib import Path

from src.extraction import call_llm_extraction, mock_extraction
from src.schema import Intent

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "sample_tickets.json"

USE_LIVE_LLM = bool(os.environ.get("ANTHROPIC_API_KEY"))


def evaluate():
    with open(DATA_PATH) as f:
        tickets = json.load(f)

    labels = [i.value for i in Intent]
    confusion = defaultdict(lambda: defaultdict(int))  # confusion[true][predicted] = count

    backend = "LIVE (Claude API)" if USE_LIVE_LLM else "MOCK (offline)"
    print(f"Evaluating on {len(tickets)} labeled tickets — backend: {backend}\n")

    for t in tickets:
        extraction = call_llm_extraction(t["text"]) if USE_LIVE_LLM else mock_extraction(t["text"])
        confusion[t["true_intent"]][extraction.intent.value] += 1

    print(f"{'Category':<18}{'Precision':<12}{'Recall':<12}{'F1':<10}Support")
    print("-" * 62)

    macro_f1_total = 0.0
    for label in labels:
        tp = confusion[label][label]
        fn = sum(confusion[label][pred] for pred in labels if pred != label)
        fp = sum(confusion[true][label] for true in labels if true != label)
        support = sum(confusion[label].values())

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
        macro_f1_total += f1

        print(f"{label:<18}{precision:<12.2f}{recall:<12.2f}{f1:<10.2f}{support}")

    print("-" * 62)
    print(f"Macro F1: {macro_f1_total / len(labels):.2f}\n")

    print("Confusion matrix (rows = true, columns = predicted):")
    header = "true\\pred".ljust(18) + "".join(l[:8].ljust(10) for l in labels)
    print(header)
    for true_label in labels:
        row = true_label.ljust(18) + "".join(str(confusion[true_label][pred]).ljust(10) for pred in labels)
        print(row)


if __name__ == "__main__":
    evaluate()
