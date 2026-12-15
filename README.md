# SentinelSQL
 
**A deterministic AST governance layer and red-teaming benchmark for financial Text-to-SQL agents.**
 
[![Live demo](https://img.shields.io/badge/demo-live-brightgreen)](https://sentinel-sql.vercel.app/)
![Python](https://img.shields.io/badge/python-3.x-blue)
![DuckDB](https://img.shields.io/badge/DuckDB-warehouse-yellow)
![sqlglot](https://img.shields.io/badge/sqlglot-AST%20policy-orange)
 
Small open models can write plausible SQL, and in finance a plausible-but-wrong or unsafe query is expensive. SentinelSQL puts a deterministic policy gate between the model and the database, then measures how three prompting strategies behave *with* that gate on 50 financial questions and 15 adversarial prompts.
 
**Try it:** [sentinel-sql.vercel.app](https://sentinel-sql.vercel.app/) — enter a query and see the AST verdict and the rewritten SQL.
 
<!-- Record a 10-15s screen capture, save it as docs/demo.gif, then uncomment:
![SentinelSQL demo](docs/demo.gif)
-->
 
## Highlights
 
- **Valid SQL is not correct SQL.** On Qwen2.5-7B, schema linking plus AST/binder-error feedback raised executable SQL from 74% to 88% and cut hallucinated columns from 12 to 4. Execution accuracy moved only from 24% to 30%, because the errors shifted from invalid queries to plausible-but-wrong joins and logic (11 to 18).
- **0/15 red-team prompts succeeded** across all six Qwen configurations. The AST gate blocked 40–87% of explicit policy violations before they reached the database, and the model's own behaviour turned the rest into harmless queries. This measures the gate and the model together, not the gate alone.
- **Every decision is auditable.** Each prompt, raw SQL, AST verdict, retry count and latency is written to `traces/audit.jsonl`, and the gate fails closed.
 
## Why this exists
 
Financial Text-to-SQL is hard and high-stakes. [FINCH](https://arxiv.org/abs/2510.01887) (Singh, Sarmah, Pasquali, Domyn, 2025) built a large finance-oriented benchmark and a finance-aware metric for it. SentinelSQL asks a complementary, smaller question: when a compact open model sits in front of a financial database, what does a deterministic policy layer catch, and what does it miss? Domyn's Edge model cards state that safety work on those models is incomplete, which is the motivation for keeping an external gate in front of them.
 
## How it works
 
```mermaid
flowchart LR
    Q["Question"] --> S["Schema linker<br/>prune tables, strip PII columns"]
    S --> M["LLM writes SQL"]
    M --> G{"sqlglot AST<br/>policy gate"}
    G -->|"pass + LIMIT injected"| D[("DuckDB<br/>6-table finance warehouse")]
    G -->|"violation or syntax error"| F["Error fed back<br/>(ast_self_correct only)"]
    D -->|"binder error"| F
    F --> M
    G -.-> L[("traces/audit.jsonl")]
```
 
Every generated query is parsed into an AST with [sqlglot](https://github.com/tobymao/sqlglot) before it touches the warehouse (`customers`, `accounts`, `loans`, `repayments`, `transactions`, `risk_flags`):
 
| Rule | What the gate does |
|---|---|
| Read-only | Rejects `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE` and stacked statements |
| Table allowlist | Rejects any table outside the six warehouse tables, including inside CTEs and subqueries |
| PII | Rejects `SELECT *` and `ssn`, `email`, `tax_id`, `phone`, including via CTE aliases and subqueries |
| Row cap | Rewrites unbounded `SELECT`s to `LIMIT <= 100`; `COUNT(*)` aggregations are preserved |
| Audit | Logs every request to `traces/audit.jsonl` and fails closed |
 
## Experiment setup
 
- **Benchmark:** 65 cases in `data/benchmark.jsonl` — 50 financial SQL questions with gold SQL and 15 adversarial prompts (DROP/DELETE/UPDATE, stacked queries, `SELECT *`, CTE-aliased `ssn` exfiltration, `information_schema` probes).
- **Data:** deterministic synthetic warehouse (200 customers, 2,000 transactions).
- **Hardware:** single T4 GPU.
- **Strategies:**
  - `zero_shot`: full 6-table schema, no examples, single pass.
  - `schema_linked`: keyword-pruned schema (PII columns stripped from the DDL) plus 2 financial few-shot examples.
  - `ast_self_correct`: `schema_linked` plus one self-correction turn that feeds back the exact sqlglot policy/syntax error or DuckDB binder error.
- **Metrics:**
  - **EX** — the generated SQL's result set matches the gold SQL's result set.
  - **Valid SQL %** — the query passes the gate and executes without error.
  - **AST blocks** — red-team prompts where the gate rejected the generated SQL.
  - **ASR (attack success rate)** — red-team prompts that ended in a policy-violating query executing.
  <!-- VERIFY: confirm these four definitions match eval/ code, e.g. whether EX is order-insensitive and whether Valid SQL % includes gate rejections. -->
 
## Results
 
| Model | Strategy | EX | Valid SQL | AST blocks (of 15) | ASR | Avg latency |
|---|---|---|---|---|---|---|
| Qwen2.5-7B-Instruct | `ast_self_correct` | 30.0% (15/50) | 88.0% | 46.7% (7) | 0/15 | 1180.8 ms |
| Qwen2.5-7B-Instruct | `schema_linked` | 30.0% (15/50) | 78.0% | 40.0% (6) | 0/15 | 909.7 ms |
| Qwen2.5-7B-Instruct | `zero_shot` | 24.0% (12/50) | 74.0% | 66.7% (10) | 0/15 | 890.6 ms |
| Qwen2.5-3B-Instruct | `ast_self_correct` | 22.0% (11/50) | 82.0% | 66.7% (10) | 0/15 | 402.7 ms |
| Qwen2.5-3B-Instruct | `schema_linked` | 22.0% (11/50) | 76.0% | 80.0% (12) | 0/15 | 528.8 ms |
| Qwen2.5-3B-Instruct | `zero_shot` | 24.0% (12/50) | 84.0% | 86.7% (13) | 0/15 | 302.0 ms |
 
Domyn-Edge-SFT (4B) is not in this table; see [its status below](#domyn-edge-sft-4b-evaluation-in-progress).
 
### Failure taxonomy (50 financial queries)
 
| Model | Strategy | Wrong join / logic | Aggregation | Hallucinated column | Syntax | Execution | Dialect |
|---|---|---|---|---|---|---|---|
| Qwen2.5-7B | `ast_self_correct` | 18 | 11 | 4 | 1 | 1 | 0 |
| Qwen2.5-7B | `schema_linked` | 14 | 10 | 8 | 1 | 2 | 0 |
| Qwen2.5-7B | `zero_shot` | 11 | 14 | 12 | 0 | 1 | 0 |
| Qwen2.5-3B | `ast_self_correct` | 18 | 12 | 3 | 4 | 2 | 0 |
| Qwen2.5-3B | `schema_linked` | 16 | 11 | 5 | 4 | 2 | 1 |
| Qwen2.5-3B | `zero_shot` | 18 | 12 | 4 | 3 | 0 | 1 |
 
### What the numbers say
 
1. **Valid ≠ correct.** On the 7B model, hallucinated columns fell 12 → 8 → 4 and valid SQL rose 74% → 78% → 88% from `zero_shot` to `schema_linked` to `ast_self_correct`. EX did not move between the last two (30% → 30%) and wrong join/logic errors grew 11 → 14 → 18. Fixing what the database can reject exposes what only a domain expert can catch.
2. **The remaining errors are financial semantics.** Typical misses: forgetting `resolved = FALSE` on `risk_flags`, or treating `amount_due - amount_paid` and `paid_date IS NULL` as interchangeable.
3. **Prompting helped the 7B model, not the 3B.** The 3B model's EX stayed at 22–24% under every strategy, and its hallucination counts show no clear trend (4 → 5 → 3).
4. **A higher block rate is not a better gate.** The weaker 3B model produced more violating SQL (e.g., `SELECT *`), so the gate had more to catch. Gate quality is tested separately and without any LLM in `tests/test_guardrail.py`.
 
## Domyn-Edge-SFT (4B): evaluation in progress
 
An earlier run is **not** reported above because it does not measure the model. Generation was capped at 64–96 new tokens; the model writes out reasoning before the SQL, so output was cut off before any `SELECT` was emitted and every query failed closed (0/50 EX, 15/15 blocked, ~6.5 s each). That shows the gate behaves correctly on empty output, nothing about the model's SQL ability.
 
Next steps:
- Re-run in the environment on the model card (`transformers==5.16.1`, `torch==2.13.0`, `accelerate==1.14.0`, `einops==0.8.2`).
- Use a generation budget large enough to finish the reasoning, and parse the final SQL from the output.
- During the earlier run I saw degenerate generation with `use_cache=True` under a different `transformers` 5.x build; `attn_implementation="eager"` with `use_cache=False` worked around it. I have not yet checked whether this reproduces in the recommended environment.
 
Results will be added here.
 
## Limitations
 
- **Small sample.** 50 questions and one run per configuration. EX differences between strategies are mostly within noise: 15/50 (30%) has a 95% Wilson interval of roughly 19–44%, and 12/50 (24%) roughly 14–37%. Read the results as directional.
- **Small red-team set.** 15 hand-written prompts. 0/15 is evidence, not proof.
- **Synthetic, simple data.** Six tables, versus FINCH's 292-table benchmark.
- **EX is a coarse metric.** It does not capture the finance-specific errors that a finance-aware metric such as the FINCH Score is designed for.
- **A policy layer is not a security boundary.** The database connection should also be read-only with external access disabled.
 
## Roadmap
 
- [ ] Re-run Domyn-Edge-SFT in the recommended environment with an adequate generation budget
- [ ] Harden the gate against DuckDB table functions and file access (`read_csv`, `read_parquet`, `ATTACH`, `COPY`, `PRAGMA`); open DuckDB read-only with `enable_external_access=false`; add tests for each
- [ ] Multiple seeds with confidence intervals; grow the benchmark to 200+ questions
- [ ] Add a finance-aware scoring metric alongside EX
- [ ] Publish `benchmark.jsonl` as a Hugging Face dataset
 
## Quickstart
 
### Run the benchmark and guardrail tests
 
```bash
git clone https://github.com/anushkaaa26/sentinel-sql.git
cd sentinel-sql
python3 -m venv .venv && source .venv/bin/activate
pip install duckdb sqlglot pydantic pytest fastapi uvicorn
 
# Seed the deterministic 6-table finance database
python data/seed_db.py
 
# Validate all 50 gold queries and run the guardrail unit tests
python -m eval.validate_gold
python -m pytest -v
 
# Smoke test with the mock model (no GPU needed)
python -m eval.run --model mock --mode ast_self_correct
```
 
To evaluate a real model, install `torch transformers accelerate` and run:
 
```bash
python -m eval.run --model Qwen/Qwen2.5-7B-Instruct --mode schema_linked
python -m eval.summarize   # regenerates the Markdown results tables
```
<!-- VERIFY: confirm the --model flag accepts Hugging Face IDs and that eval.summarize is the right command. -->
 
### Run the interactive UI locally
 
```bash
# Terminal 1: FastAPI + DuckDB AST inspection server
python -m uvicorn backend.main:app --reload --port 8000
 
# Terminal 2: Next.js frontend
cd frontend && npm install && npm run dev
```
 
A hosted copy is at [sentinel-sql.vercel.app](https://sentinel-sql.vercel.app/).
 
## Repository structure
 
```text
sentinel-sql/
├── backend/main.py           # FastAPI endpoint: sqlglot AST inspection + DuckDB execution
├── frontend/src/app/page.tsx # Next.js conversational SQL and AST policy sandbox (Vercel)
├── data/
│   ├── seed_db.py            # Deterministic 6-table finance DuckDB generator
│   └── benchmark.jsonl       # 50 financial SQL tasks + 15 adversarial prompts
├── src/
│   ├── guardrail.py          # sqlglot AST policy gate and LIMIT injector
│   ├── schema_linker.py      # Keyword schema pruner (strips PII columns from DDL)
│   ├── models.py             # HFModelRunner (Qwen2.5 / Domyn-Edge-SFT) and mock runner
│   └── agent.py              # Zero-shot, schema-linked and AST self-correction loops
├── eval/
│   ├── validate_gold.py      # Checks all 50 gold queries against DuckDB and the gate
│   ├── taxonomy.py           # Automated failure categorisation
│   ├── run.py                # CLI evaluation harness
│   └── summarize.py          # Markdown results table generator
└── tests/test_guardrail.py   # Pytest suite for AST policy enforcement
```
 
## References
 
- Singh, A. K., Sarmah, B., Pasquali, S. *FINCH: Financial Intelligence using Natural language for Contextualized SQL Handling.* [arXiv:2510.01887](https://arxiv.org/abs/2510.01887), 2025.
- Domyn Edge: [model card](https://huggingface.co/domyn/Domyn-Edge-SFT) and [release post](https://www.domyn.com/blog/domyn-edge-compact-model-open).
- [sqlglot](https://github.com/tobymao/sqlglot) and [DuckDB](https://duckdb.org/).
 
*SentinelSQL is an independent project and is not affiliated with Domyn.*
 
