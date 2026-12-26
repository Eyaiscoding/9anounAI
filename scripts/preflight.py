"""Exercise the configured local index and one real grounded inference without writing case data."""
import argparse
import json
from time import perf_counter

import requests

QUESTION = "En 2026, puis-je recruter un développeur en CDD uniquement pour le tester sur un poste permanent en Tunisie ?"


def run(base, count):
    http = requests.Session()
    health = http.get(base + "/api/health", timeout=12)
    health.raise_for_status()
    state = health.json()
    if state["status"] != "healthy" or not state["database_ready"] or not state["indexed_articles"]:
        raise SystemExit("Préparation incomplète : vérifiez l’index et Ollama.")
    print(json.dumps(state, ensure_ascii=False))
    for run_index in range(count):
        started = perf_counter()
        answer = http.post(base + "/api/chat", json={"question": QUESTION, "language": "fr"}, timeout=115)
        answer.raise_for_status()
        result = answer.json()
        evidence = [c for c in result["citations"] if c["source"] == "Code du travail" and c["article_number"] == "Article 6-4"]
        if not evidence:
            raise SystemExit(f"Inférence en {perf_counter() - started:.2f} s sans passage 6-4 validé.")
        print(f"Essai {run_index + 1} : {perf_counter() - started:.2f} s, article 6-4 présent dans les preuves.")
        print(result["answer"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--runs", type=int, choices=range(1, 4), default=2)
    args = parser.parse_args()
    run(args.url.rstrip("/"), args.runs)

