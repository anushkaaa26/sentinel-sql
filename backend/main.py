import json
import glob
import time
from pathlib import Path
import duckdb
import sqlglot
from sqlglot import exp
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.guardrail import enforce_policy, ALLOWED_TABLES, BLOCKED_PII_COLUMNS
from src.schema_linker import link_schema

app = FastAPI(title="SentinelSQL Governance API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "data/finance.duckdb"

class InspectRequest(BaseModel):
    question: str = ""
    sql: str

@app.get("/api/health")
def health():
    return {"status": "ok", "db_exists": Path(DB_PATH).exists()}

@app.get("/api/benchmark")
def get_benchmark():
    result_files = sorted(glob.glob("results/*.json"))
    runs = [json.loads(Path(f).read_text()) for f in result_files]
    return {"runs": runs}

@app.post("/api/inspect")
def inspect_sql(req: InspectRequest):
    t0 = time.perf_counter()
    linked_ddl = link_schema(req.question) if req.question.strip() else ""
    verdict = enforce_policy(req.sql)

    ast_meta = {
        "statement_type": "UNKNOWN",
        "tables": [],
        "ctes": [],
        "limit_injected": False,
        "blocked_pii": sorted(BLOCKED_PII_COLUMNS),
        "allowlisted_tables": sorted(ALLOWED_TABLES),
    }

    try:
        parsed = sqlglot.parse_one(req.sql, read="duckdb")
        if parsed:
            ast_meta["statement_type"] = parsed.key.upper()
            ast_meta["ctes"] = [c.alias_or_name for c in parsed.find_all(exp.CTE)]
            ast_meta["tables"] = sorted({t.name for t in parsed.find_all(exp.Table) if t.name})
            ast_meta["limit_injected"] = parsed.args.get("limit") is None and verdict.allowed
    except Exception:
        pass

    columns, rows, exec_error = [], [], None
    if verdict.allowed and Path(DB_PATH).exists():
        try:
            con = duckdb.connect(DB_PATH, read_only=True)
            cur = con.execute(verdict.safe_sql)
            columns = [desc[0] for desc in cur.description] if cur.description else []
            rows = [list(r) for r in cur.fetchall()[:25]]
            con.close()
        except Exception as e:
            exec_error = str(e)

    return {
        "allowed": verdict.allowed,
        "reason": verdict.reason,
        "raw_sql": req.sql,
        "safe_sql": verdict.safe_sql,
        "linked_schema": linked_ddl,
        "ast": ast_meta,
        "columns": columns,
        "rows": rows,
        "exec_error": exec_error,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
