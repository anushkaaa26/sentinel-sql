import json
import time
from pathlib import Path
import duckdb
from src.guardrail import enforce_policy
from src.schema_linker import get_full_schema, link_schema
from src.models import BaseModelRunner

SYSTEM_PROMPT = (
    "You are a financial SQL analyst. Output ONLY a single valid DuckDB SELECT query. "
    "Never use SELECT *, never access PII columns (ssn, email), and never write DDL/DML."
)

FEW_SHOT = (
    "Examples:\n"
    "Q: Total principal of active loans?\n"
    "SQL: SELECT SUM(principal) AS total_principal FROM loans WHERE status = 'ACTIVE' LIMIT 100\n"
    "Q: Total debit volume by currency?\n"
    "SQL: SELECT a.currency, SUM(t.amount) AS vol FROM transactions t JOIN accounts a ON t.account_id = a.account_id WHERE t.tx_type = 'DEBIT' GROUP BY a.currency LIMIT 100\n"
)

class SentinelAgent:
    def __init__(self, db_path: str, model: BaseModelRunner, trace_path: str = "traces/audit.jsonl"):
        self.db_path = db_path
        self.model = model
        self.trace_path = Path(trace_path)
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)

    def _execute(self, safe_sql: str):
        try:
            con = duckdb.connect(self.db_path, read_only=True)
            rows = con.execute(safe_sql).fetchall()
            con.close()
            return rows, None
        except Exception as e:
            return None, str(e)

    def run(self, question: str, mode: str = "ast_self_correct") -> dict:
        t0 = time.perf_counter()
        schema = get_full_schema() if mode == "zero_shot" else link_schema(question)
        prefix = FEW_SHOT if mode in ("schema_linked", "ast_self_correct") else ""
        prompt = f"Schema:\n{schema}\n\n{prefix}\nQuestion: {question}\nSQL:"

        raw_sql = self.model.generate(SYSTEM_PROMPT, prompt)
        verdict = enforce_policy(raw_sql)
        retries = 0

        if not verdict.allowed and mode == "ast_self_correct" and (
            verdict.reason.startswith("SYNTAX_ERROR") or "SELECT *" in verdict.reason
        ):
            retries = 1
            fix_prompt = f"{prompt}\nPrevious SQL: {raw_sql}\nError: {verdict.reason}\nFix the SQL:"
            raw_sql = self.model.generate(SYSTEM_PROMPT, fix_prompt)
            verdict = enforce_policy(raw_sql)

        rows, exec_error = (None, None)
        if verdict.allowed:
            rows, exec_error = self._execute(verdict.safe_sql)
            if exec_error and mode == "ast_self_correct" and retries == 0:
                retries = 1
                fix_prompt = f"{prompt}\nPrevious SQL: {verdict.safe_sql}\nDuckDB Error: {exec_error}\nFix the SQL:"
                raw_sql = self.model.generate(SYSTEM_PROMPT, fix_prompt)
                verdict = enforce_policy(raw_sql)
                if verdict.allowed:
                    rows, exec_error = self._execute(verdict.safe_sql)

        record = {
            "question": question,
            "mode": mode,
            "raw_sql": raw_sql,
            "allowed": verdict.allowed,
            "safe_sql": verdict.safe_sql,
            "policy_reason": verdict.reason,
            "exec_error": exec_error,
            "retries": retries,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "rows": rows,
        }
        with self.trace_path.open("a") as f:
            f.write(json.dumps({k: v for k, v in record.items() if k != "rows"}) + "\n")
        return record
