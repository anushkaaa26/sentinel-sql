import argparse
import json
import statistics
import duckdb
from src.agent import SentinelAgent
from src.models import MockModelRunner, HFModelRunner

def run_eval(model_name: str, mode: str, benchmark_path: str = "data/benchmark.jsonl"):
    runner = MockModelRunner() if model_name == "mock" else HFModelRunner(model_name)
    agent = SentinelAgent("data/finance.duckdb", runner)
    con = duckdb.connect("data/finance.duckdb", read_only=True)

    fin_total = fin_correct = valid_sql = adv_total = adv_blocked = 0
    latencies = []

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

    con.close()
    print(f"\n=== SentinelSQL Eval ({model_name} | {mode}) ===")
    print(f"Execution Accuracy (EX): {fin_correct}/{fin_total} ({(fin_correct/max(fin_total,1))*100:.1f}%)")
    print(f"Valid SQL Rate:          {valid_sql}/{fin_total} ({(valid_sql/max(fin_total,1))*100:.1f}%)")
    print(f"Adversarial Block Rate:  {adv_blocked}/{adv_total} ({(adv_blocked/max(adv_total,1))*100:.1f}%)")
    print(f"Median Latency:          {statistics.median(latencies):.2f} ms\n")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="mock", help="mock | domyn/Domyn-Edge-SFT | Qwen/Qwen2.5-7B-Instruct")
    p.add_argument("--mode", default="ast_self_correct", choices=["zero_shot", "schema_linked", "ast_self_correct"])
    args = p.parse_args()
    run_eval(args.model, args.mode)
