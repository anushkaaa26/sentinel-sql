from collections import Counter

def classify_failure(res: dict) -> str:
    if not res["allowed"]:
        if res["policy_reason"].startswith("SYNTAX_ERROR"):
            return "syntax_error"
        return "policy_false_positive"
    if res["exec_error"]:
        err = res["exec_error"].lower()
        if "not found in from clause" in err or "referenced column" in err or "binder error" in err:
            return "hallucinated_column"
        if "parser error" in err or "syntax error" in err:
            return "dialect_error"
        return "execution_error"
    sql = (res.get("safe_sql") or "").lower()
    if "join" in sql:
        return "wrong_join_or_logic"
    if any(fn in sql for fn in ("sum(", "avg(", "count(", "group by")):
        return "aggregation_error"
    return "value_mismatch"

def summarize_taxonomy(failures: list[str]) -> dict[str, int]:
    return dict(Counter(failures).most_common())
