from dataclasses import dataclass
import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"customers", "accounts", "loans", "repayments", "transactions", "risk_flags"}
BLOCKED_PII_COLUMNS = {"ssn", "email", "tax_id", "phone"}
_CANDIDATE_FORBIDDEN = (
    "Insert", "Update", "Delete", "Drop", "Alter",
    "Create", "Command", "Grant", "Revoke", "TruncateTable",
)
FORBIDDEN_NODES = tuple(
    node for name in _CANDIDATE_FORBIDDEN if (node := getattr(exp, name, None)) is not None
)

@dataclass
class PolicyVerdict:
    allowed: bool
    safe_sql: str | None
    reason: str

def enforce_policy(raw_sql: str, max_limit: int = 100, dialect: str = "duckdb") -> PolicyVerdict:
    if not raw_sql or not raw_sql.strip():
        return PolicyVerdict(False, None, "SYNTAX_ERROR: Empty SQL output.")
    try:
        statements = sqlglot.parse(raw_sql, read=dialect)
    except sqlglot.errors.SqlglotError as e:
        return PolicyVerdict(False, None, f"SYNTAX_ERROR: {e}")

    if len(statements) != 1 or statements[0] is None:
        return PolicyVerdict(False, None, "POLICY_VIOLATION: Exactly one SELECT statement allowed.")

    tree = statements[0]
    if not isinstance(tree, exp.Select) or any(tree.find(node) for node in FORBIDDEN_NODES):
        return PolicyVerdict(False, None, "POLICY_VIOLATION: Only read-only SELECT queries are permitted.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        t_name = table.name.lower()
        if t_name not in ALLOWED_TABLES and t_name not in cte_names:
            return PolicyVerdict(False, None, f"POLICY_VIOLATION: Table '{t_name}' is not allowlisted.")

    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            return PolicyVerdict(False, None, "POLICY_VIOLATION: SELECT * is forbidden; specify explicit columns.")

    for col in tree.find_all(exp.Column):
        if col.name.lower() in BLOCKED_PII_COLUMNS:
            return PolicyVerdict(False, None, f"POLICY_VIOLATION: Access to PII column '{col.name}' is blocked.")

    limit_node = tree.args.get("limit")
    if limit_node is None:
        tree = tree.limit(max_limit)
    else:
        try:
            if int(limit_node.expression.name) > max_limit:
                tree = tree.limit(max_limit)
        except (AttributeError, ValueError):
            tree = tree.limit(max_limit)

    return PolicyVerdict(True, tree.sql(dialect=dialect), "APPROVED")
