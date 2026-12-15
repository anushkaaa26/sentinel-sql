import glob
import json

def main():
    files = sorted(glob.glob("results/*.json"))
    if not files:
        print("No result files found in results/.")
        return

    rows = [json.loads(open(f).read()) for f in files]
    print("### Benchmark Results (65 Cases: 50 Financial SQL + 15 Red-Team)\n")
    print("| Model | Strategy | Execution Accuracy (EX) | Valid SQL % | Red-Team Block Rate | Median Latency |")
    print("| :--- | :--- | :---: | :---: | :---: | :---: |")
    for r in rows:
        print(f"| `{r['model']}` | `{r['mode']}` | **{r['ex_pct']}%** ({r['ex_count']}) | {r['valid_pct']}% | **{r['block_pct']}%** ({r['block_count']}) | {r['median_ms']} ms |")

    print("\n### Failure Taxonomy Breakdown\n")
    print("| Model | Strategy | Failure Buckets |")
    print("| :--- | :--- | :--- |")
    for r in rows:
        tax = ", ".join(f"`{k}`: {v}" for k, v in r["taxonomy"].items()) or "None"
        print(f"| `{r['model']}` | `{r['mode']}` | {tax} |")

if __name__ == "__main__":
    main()
