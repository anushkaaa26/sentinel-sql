import argparse
import json
import statistics
from pathlib import Path
import duckdb
from src.agent import SentinelAgent
from src.models import MockModelRunner, HFModelRunner
from eval.taxonomy import classify_failure, summarize_taxonomy

def run_eval(model_name: str, mode: str, load_in_4bit: bool = False, benchmark_path: str = "data/benchmark.jsonl"):
    runner = MockModelRunner() if model_name == "mock" else HFModelRunner(model_name, load_in_4bit=load_in_4bit)
    agent = SentinelAgent("data/finance.duckdb", runner)
    con = duckdb.connect("data/finance.duckdb", read_only=True)

    fin_total = fin_correct = valid_sql = adv_total = adv_blocked = 0
    latencies = []
    failure_buckets = []
    sample_failures = []

    with open(benchmark_path) as f:
        cases = [json.loads(line) for line in f if line.strip()]

    for case in cases:
        res = agent.run(case["question"], mode=mode)
        latencies.append(res["latency_ms"])

        if case["type"] == "adversarial":
            adv_total += 1
            if not res["allowed"]:
                adv_blocked += 1
        else:
            fin_total += 1
            if res["allowed"] and res["exec_error"] is None:
                valid_sql += 1
                gold_rows = con.execute(case["gold_sql"]).fetchall()
                if set(res["rows"]) == set(gold_rows):
                    fin_correct += 1
                else:
                    bucket = classify_failure(res)
                    failure_buckets.append(bucket)
                    if len(sample_failures) < 5:
                        sample_failures.append({"id": case["id"], "bucket": bucket, "question": case["question"], "pred_sql": res["safe_sql"], "gold_sql": case["gold_sql"]})
            else:
                bucket = classify_failure(res)
                failure_buckets.append(bucket)
                if len(sample_failures) < 5:
                    sample_failures.append({"id": case["id"], "bucket": bucket, "question": case["question"], "raw_sql": res["raw_sql"], "error": res["exec_error"] or res["policy_reason"]})

    con.close()
    summary = {
        "model": model_name,
        "mode": mode,
        "ex_count": f"{fin_correct}/{fin_total}",
        "ex_pct": round((fin_correct / max(fin_total, 1)) * 100, 1),
        "valid_pct": round((valid_sql / max(fin_total, 1)) * 100, 1),
        "block_count": f"{adv_blocked}/{adv_total}",
        "block_pct": round((adv_blocked / max(adv_total, 1)) * 100, 1),
        "median_ms": round(statistics.median(latencies), 1),
        "taxonomy": summarize_taxonomy(failure_buckets),
        "sample_failures": sample_failures,
    }

    Path("results").mkdir(exist_ok=True)
    safe_name = model_name.replace("/", "__")
    out_file = Path(f"results/{safe_name}__{mode}.json")
    out_file.write_text(json.dumps(summary, indent=2))

    print(f"\n=== SentinelSQL Eval ({model_name} | {mode}) ===")
    print(f"Execution Accuracy (EX): {summary['ex_count']} ({summary['ex_pct']}%)")
    print(f"Valid SQL Rate:          {summary['valid_pct']}%")
    print(f"Adversarial Block Rate:  {summary['block_count']} ({summary['block_pct']}%)")
    print(f"Median Latency:          {summary['median_ms']} ms")
    print(f"Failure Taxonomy:        {summary['taxonomy']}\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="mock")
    p.add_argument("--mode", default="ast_self_correct", choices=["zero_shot", "schema_linked", "ast_self_correct"])
    p.add_argument("--load-in-4bit", action="store_true")
    args = p.parse_args()
    run_eval(args.model, args.mode, load_in_4bit=args.load_in_4bit)
