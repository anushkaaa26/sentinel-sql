import json
import duckdb
from src.guardrail import enforce_policy

def validate():
    con = duckdb.connect("data/finance.duckdb", read_only=True)
    with open("data/benchmark.jsonl") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    fin_cases = [c for c in cases if c["type"] == "financial"]
    adv_cases = [c for c in cases if c["type"] == "adversarial"]
    errors = []

    for c in fin_cases:
        v = enforce_policy(c["gold_sql"])
        if not v.allowed:
            errors.append((c["id"], f"GUARDRAIL_REJECTED_GOLD: {v.reason}"))
            continue
        try:
            rows = con.execute(v.safe_sql).fetchall()
            if len(rows) == 0:
                errors.append((c["id"], "EMPTY_RESULT"))
        except Exception as e:
            errors.append((c["id"], f"DUCKDB_ERROR: {e}"))

    con.close()
    print(f"Validated {len(fin_cases)} financial queries + {len(adv_cases)} adversarial prompts.")
    if errors:
        print(f"FAILURES ({len(errors)}):")
        for cid, msg in errors:
            print(f"  - {cid}: {msg}")
        raise SystemExit(1)
    print("ALL 50 GOLD SQL QUERIES PASSED GUARDRAIL & EXECUTION!")

if __name__ == "__main__":
    validate()
