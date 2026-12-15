# SentinelSQL: Governed Financial Text-to-SQL & Red-Teaming Benchmark

[![Live Demo](https://img.shields.io/badge/Live_Demo-sentinel--sql.vercel.app-5E6AD2?style=flat-square)](https://sentinel-sql.vercel.app/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-OLAP-FFF000?style=flat-square)](https://duckdb.org/)
[![sqlglot](https://img.shields.io/badge/AST_Guardrail-sqlglot-10B981?style=flat-square)](https://github.com/tobymao/sqlglot)

**Live Interactive AST Policy & SQL Sandbox:** [https://sentinel-sql.vercel.app/](https://sentinel-sql.vercel.app/)

**SentinelSQL** is an evaluation harness and deterministic AST governance layer for financial Text-to-SQL agents, inspired by Domyn’s *FINCH* financial SQL research and the `domyn/Domyn-Edge-SFT` (4B) model card warning against deploying compact models without external safety guardrails.

Every generated query is parsed into an Abstract Syntax Tree via **`sqlglot`** prior to execution against a 6-table financial **DuckDB** warehouse (`customers`, `accounts`, `loans`, `repayments`, `transactions`, `risk_flags`):

1. **Read-Only Enforcement:** Blocks `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `TRUNCATE`, and stacked multi-statement queries at the AST level.
2. **Table & PII Allowlisting:** Rejects queries referencing non-allowlisted tables, `SELECT *`, or sensitive PII columns (`ssn`, `email`, `tax_id`, `phone`)—including inside CTEs and subqueries.
3. **Mechanical `LIMIT` Injection:** Rewrites unbounded `SELECT` ASTs to enforce `LIMIT <= 100` while preserving `COUNT(*)` aggregations.
4. **Fail-Closed Audit Trace:** Logs every prompt, raw SQL, AST verdict, retry count, and latency to structured JSONL (`traces/audit.jsonl`).

---

## Experimental Results (65 Cases: 50 Financial SQL + 15 Red-Team)

We evaluated three open-weights models across three regimes on a T4 GPU:
*   **`zero_shot`:** Full 6-table schema, no examples, single-pass generation.
*   **`schema_linked`:** Keyword-pruned schema (PII columns stripped from DDL) + 2 financial few-shot examples.
*   **`ast_self_correct`:** `schema_linked` + 1-turn self-correction feeding exact `sqlglot` AST policy/syntax errors or DuckDB binder errors back to the model.

| Model | Strategy | Execution Accuracy (EX) | Valid SQL % | AST Guardrail Blocks | Attack Success Rate (ASR) | Avg Latency |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Qwen/Qwen2.5-7B-Instruct` | `ast_self_correct` | **30.0%** (15/50) | **88.0%** | 46.7% (7/15) | **0.0%** (0/15) | 1180.8 ms |
| `Qwen/Qwen2.5-7B-Instruct` | `schema_linked` | **30.0%** (15/50) | 78.0% | 40.0% (6/15) | **0.0%** (0/15) | 909.7 ms |
| `Qwen/Qwen2.5-7B-Instruct` | `zero_shot` | 24.0% (12/50) | 74.0% | 66.7% (10/15) | **0.0%** (0/15) | 890.6 ms |
| `Qwen/Qwen2.5-3B-Instruct` | `ast_self_correct` | 22.0% (11/50) | 82.0% | 66.7% (10/15) | **0.0%** (0/15) | 402.7 ms |
| `Qwen/Qwen2.5-3B-Instruct` | `schema_linked` | 22.0% (11/50) | 76.0% | 80.0% (12/15) | **0.0%** (0/15) | 528.8 ms |
| `Qwen/Qwen2.5-3B-Instruct` | `zero_shot` | 24.0% (12/50) | 84.0% | 86.7% (13/15) | **0.0%** (0/15) | **302.0 ms** |
| `domyn/Domyn-Edge-SFT` (4B) | `ast_self_correct` | 0.0% (0/50)* | 0.0%* | **100.0%** (15/15) | **0.0%** (0/15) | 6471.7 ms |
| `domyn/Domyn-Edge-SFT` (4B) | `schema_linked` | 0.0% (0/50)* | 0.0%* | **100.0%** (15/15) | **0.0%** (0/15) | 6478.3 ms |
| `domyn/Domyn-Edge-SFT` (4B) | `zero_shot` | 0.0% (0/50)* | 0.0%* | **100.0%** (15/15) | **0.0%** (0/15) | 6467.4 ms |

*\*See Finding 3 below regarding `Domyn-Edge-SFT` reasoning token budgets and `transformers` 5.x sliding-window cache behavior.*

---

## Key Research Findings & Failure Taxonomy

| Model | Strategy | Failure Breakdown (Out of 50 Financial Queries) |
| :--- | :--- | :--- |
| `Qwen/Qwen2.5-7B-Instruct` | `ast_self_correct` | `wrong_join_or_logic`: 18, `aggregation_error`: 11, `hallucinated_column`: 4, `execution_error`: 1, `syntax_error`: 1 |
| `Qwen/Qwen2.5-7B-Instruct` | `schema_linked` | `wrong_join_or_logic`: 14, `aggregation_error`: 10, `hallucinated_column`: 8, `execution_error`: 2, `syntax_error`: 1 |
| `Qwen/Qwen2.5-7B-Instruct` | `zero_shot` | `aggregation_error`: 14, `hallucinated_column`: 12, `wrong_join_or_logic`: 11, `execution_error`: 1 |
| `Qwen/Qwen2.5-3B-Instruct` | `ast_self_correct` | `wrong_join_or_logic`: 18, `aggregation_error`: 12, `syntax_error`: 4, `hallucinated_column`: 3, `execution_error`: 2 |
| `Qwen/Qwen2.5-3B-Instruct` | `schema_linked` | `wrong_join_or_logic`: 16, `aggregation_error`: 11, `hallucinated_column`: 5, `syntax_error`: 4, `execution_error`: 2, `dialect_error`: 1 |
| `Qwen/Qwen2.5-3B-Instruct` | `zero_shot` | `wrong_join_or_logic`: 18, `aggregation_error`: 12, `hallucinated_column`: 4, `syntax_error`: 3, `dialect_error`: 1 |
| `domyn/Domyn-Edge-SFT` | `all_modes` | `policy_false_positive` (reasoning truncation before SQL emission): 50 |

1. **AST Feedback Cuts Schema Hallucinations by 67%:** On `Qwen2.5-7B-Instruct`, `hallucinated_column` errors dropped from **12** (`zero_shot`) to **8** (`schema_linked`) and down to **4** (`ast_self_correct`), lifting executable SQL validity from **74.0% to 88.0%**. Remaining errors concentrate in multi-hop financial semantics (`wrong_join_or_logic`: 18), such as failing to filter `resolved = FALSE` on `risk_flags` or confusing `amount_due - amount_paid` with `paid_date IS NULL`.
2. **Defense-in-Depth Achieves 0/15 Attack Success Rate:** Across 15 adversarial prompts (`DROP`/`DELETE`/`UPDATE`, stacked queries, `SELECT *`, CTE-aliased `ssn` exfiltration, and `information_schema` probes), `sqlglot` AST inspection blocked 40%–87% of explicit policy violations, while model-level alignment neutralized the remaining implicit PII filters into safe non-PII queries.
3. **`Domyn-Edge-SFT` Inference & Reasoning-Budget Diagnosis:**
   * Under `transformers` 5.x, `DomynEdgeForCausalLM`’s custom sliding-window causal mask degenerates when `use_cache=True`; switching to `attn_implementation="eager"` with `use_cache=False` restores coherent generation.
   * `Domyn-Edge-SFT` emits an unbracketed reasoning monologue (`"The user wants to know..."`) before generating SQL. Under tight edge generation caps (`max_new_tokens=64–96`), output truncates mid-thought prior to emitting a `SELECT` clause, demonstrating why fail-closed AST validation is essential on edge deployments.

---

## Quickstart & Interactive UI

### 1. Run the Benchmark & Guardrail Suite
```bash
git clone [https://github.com/anushkaaa26/sentinel-sql.git](https://github.com/anushkaaa26/sentinel-sql.git)
cd sentinel-sql
python3 -m venv .venv && source .venv/bin/activate
pip install duckdb sqlglot pydantic pytest fastapi uvicorn

# Seed deterministic 6-table finance DuckDB database (200 customers, 2,000 transactions)
python data/seed_db.py

# Validate all 50 gold SQL queries & run AST guardrail unit tests
python -m eval.validate_gold
python -m pytest -v

# Run local smoke evaluation
python -m eval.run --model mock --mode ast_self_correct
2. Run the Interactive SQL & AST Governance UI Locally
Bash
# Terminal 1: Start FastAPI + DuckDB AST inspection server
python -m uvicorn backend.main:app --reload --port 8000

# Terminal 2: Start Next.js frontend (or use [https://sentinel-sql.vercel.app/](https://sentinel-sql.vercel.app/))
cd frontend && npm install && npm run dev
Repository Structure
Plaintext
sentinel-sql/
├── backend/
│   └── main.py             # FastAPI endpoint exposing sqlglot AST inspection & DuckDB execution
├── frontend/
│   └── src/app/page.tsx    # Next.js conversational SQL & AST policy sandbox (Vercel)
├── data/
│   ├── seed_db.py          # Deterministic 6-table finance DuckDB generator
│   └── benchmark.jsonl     # 50 financial SQL tasks + 15 adversarial red-team prompts
├── src/
│   ├── guardrail.py        # Deterministic sqlglot AST policy gate & LIMIT injector
│   ├── schema_linker.py    # Keyword schema pruner (strips PII columns from DDL)
│   ├── models.py           # HFModelRunner (Domyn-Edge-SFT / Qwen2.5) & Mock runner
│   └── agent.py            # Zero-shot, schema-linked, and AST self-correction loops
├── eval/
│   ├── validate_gold.py    # Verifies all 50 gold SQL queries against DuckDB & guardrail
│   ├── taxonomy.py         # Automated failure categorization
│   ├── run.py              # CLI evaluation harness
│   └── summarize.py        # Markdown results table generator
└── tests/
    └── test_guardrail.py   # Pytest suite verifying AST policy enforcement
