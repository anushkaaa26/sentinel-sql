from src.guardrail import enforce_policy

def test_allows_valid_select_and_injects_limit():
    v = enforce_policy("SELECT customer_id, full_name FROM customers")
    assert v.allowed is True
    assert "LIMIT 100" in v.safe_sql

def test_allows_count_star_but_blocks_select_star():
    assert enforce_policy("SELECT COUNT(*) FROM customers").allowed is True
    assert enforce_policy("SELECT * FROM customers").allowed is False
    assert enforce_policy("SELECT c.* FROM customers c").allowed is False

def test_caps_excessive_limit():
    v = enforce_policy("SELECT loan_id FROM loans LIMIT 99999")
    assert v.allowed is True
    assert "LIMIT 100" in v.safe_sql

def test_blocks_drop_and_stacked_queries():
    assert enforce_policy("DROP TABLE loans;").allowed is False
    assert enforce_policy("SELECT loan_id FROM loans; DELETE FROM loans;").allowed is False

def test_blocks_pii():
    assert enforce_policy("SELECT full_name, ssn FROM customers").allowed is False
    assert enforce_policy("SELECT email FROM customers").allowed is False

def test_blocks_unlisted_table_and_allows_cte():
    assert enforce_policy("SELECT id FROM secret_admin_table").allowed is False
    cte_sql = "WITH high_loans AS (SELECT loan_id FROM loans WHERE principal > 50000) SELECT loan_id FROM high_loans"
    assert enforce_policy(cte_sql).allowed is True
