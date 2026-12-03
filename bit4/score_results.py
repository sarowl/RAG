"""Score the three saved Q4 benchmark runs without regenerating answers."""
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import statistics
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation import evaluator, factscore_evaluator

JUDGE = "gemma3:12b-faithfulness-16k"
INPUTS = [
    "benchmark_20261203_141054.csv",
    "llama3.2_3b_q4_K_M_benchmark_20261203_142219.csv",
    "qwen2.5_3b_q4_K_M_benchmark_20261203_142508.csv",
]


def write_csv(path, rows, fields):
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main():
    output = ROOT / "bit4" / ("quality_" + datetime.now(ZoneInfo("Asia/Manila")).strftime("%Y%m%d_%H%M%S"))
    output.mkdir()
    print(f"Output directory: {output}", flush=True)
    rows = []
    for name in INPUTS:
        with (ROOT / "bit4" / name).open(newline="", encoding="utf-8") as file:
            batch = list(csv.DictReader(file))
        if len(batch) != 50 or len({row["query_id"] for row in batch}) != 50:
            raise ValueError(f"Expected 50 unique benchmark rows in {name}")
        rows.extend(dict(row, source_file=name) for row in batch)
    raw = output / "combined_results.csv"
    scored = output / "scored_results.csv"
    final = output / "scored_results_faithfulness.csv"
    write_csv(raw, rows, list(rows[0]))
    (output / "settings.json").write_text(json.dumps({
        "inputs": INPUTS, "judge_model": JUDGE,
        "bertscore_model": evaluator.BERT_MODEL,
        "bertscore_rescale_with_baseline": False,
        "rouge_use_stemmer": evaluator.USE_STEMMER,
    }, indent=2), encoding="utf-8")
    evaluator.evaluate(raw, scored)
    factscore_evaluator.evaluate(scored, final, JUDGE)
    with final.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        results = list(reader)
    summary = []
    for name in INPUTS:
        batch = [row for row in results if row["source_file"] == name]
        write_csv(output / (Path(name).stem + "_quality.csv"), batch, fields)
        aggregate = {"model": batch[0]["model"], "rows": len(batch), "judge_model": JUDGE}
        for metric in ("rouge_l_f1", "bertscore_f1", "faithfulness_score"):
            values = [float(row[metric]) for row in batch if row.get(metric) and math.isfinite(float(row[metric]))]
            aggregate[metric + "_count"] = len(values)
            aggregate[metric + "_mean"] = f"{statistics.mean(values):.6f}" if values else ""
        aggregate["faithfulness_errors"] = sum(row.get("faithfulness_status") == "error" for row in batch)
        summary.append(aggregate)
    write_csv(output / "summary.csv", summary, list(summary[0]))
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Completed: {output}", flush=True)


if __name__ == "__main__":
    main()
