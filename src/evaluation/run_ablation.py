from __future__ import annotations

import json
from pathlib import Path
from src.config.settings import settings
from src.evaluation.metrics import evaluate_experiment_results, load_json


def main() -> None:
    eval_dir = settings.evaluation_dir
    q_path = eval_dir / "final_100_questions.json"
    if not q_path.exists():
        print(f"Missing evaluation dataset: {q_path}")
        return

    questions = load_json(q_path)
    experiments = {
        "E1_BM25": eval_dir / "E1_BM25_100_results.json",
        "E2_Dense": eval_dir / "E2_Dense_100_results.json",
        "E3_RRF": eval_dir / "E3_RRF_100_results.json",
        "E4_FusionRAG": eval_dir / "E4_v5_100_FusionRAG_results.json",
    }

    summary = {}
    print(f"\nLoaded {len(questions)} questions from {q_path.name}")
    print("-" * 105)
    print(
        f"{'Experiment':<16}{'HitRate%':>11}{'Prec@5%':>11}{'PageHit%':>11}"
        f"{'MRR':>10}{'NDCG@5':>10}{'Retr(s)':>11}{'Total(s)':>11}"
    )
    print("-" * 105)

    for name, path in experiments.items():
        if not path.exists():
            print(f"{name:<16} MISSING ({path.name})")
            continue
        results = load_json(path)
        metrics = evaluate_experiment_results(questions, results, k=5)
        summary[name] = metrics
        retr = f"{metrics['avg_retrieval_seconds']:.2f}" if metrics["avg_retrieval_seconds"] is not None else "N/A"
        tot = f"{metrics['avg_total_seconds']:.2f}" if metrics["avg_total_seconds"] is not None else "N/A"
        print(
            f"{name:<16}"
            f"{metrics['document_hit_rate']:>10.2f}%"
            f"{metrics['document_precision_at_k']:>10.2f}%"
            f"{metrics['page_hit_rate']:>10.2f}%"
            f"{metrics['mrr']:>10.4f}"
            f"{metrics['ndcg_at_k']:>10.4f}"
            f"{retr:>11}"
            f"{tot:>11}"
        )

    out_path = eval_dir / "corrected_ablation_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("-" * 105)
    print(f"Saved corrected metrics to: {out_path}")


if __name__ == "__main__":
    main()
