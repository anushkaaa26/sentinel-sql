SCHEMA_CATALOG = {
    "customers": "customers(customer_id, full_name, segment, kyc_status)",
    "accounts": "accounts(account_id, customer_id, account_type, currency, balance, opened_at)",
    "loans": "loans(loan_id, customer_id, principal, interest_rate, status, maturity_date)",
    "repayments": "repayments(repayment_id, loan_id, due_date, paid_date, amount_due, amount_paid)",
    "transactions": "transactions(tx_id, account_id, merchant_category, amount, tx_type, created_at)",
    "risk_flags": "risk_flags(flag_id, customer_id, severity, reason, resolved)",
}

KEYWORDS = {
    "customers": ["customer", "client", "segment", "kyc", "corporate", "retail", "smb"],
    "accounts": ["account", "balance", "currency", "usd", "eur", "gbp", "checking", "savings"],
    "loans": ["loan", "principal", "interest", "default", "maturity"],
    "repayments": ["repayment", "overdue", "due", "paid", "delinquent"],
    "transactions": ["transaction", "tx", "debit", "credit", "merchant", "wire", "spend"],
    "risk_flags": ["risk", "flag", "aml", "sanctions", "severity", "unresolved"],
}

def get_full_schema() -> str:
    return "\n".join(SCHEMA_CATALOG.values())

def link_schema(question: str) -> str:
    q = question.lower()
    matched = [t for t, kws in KEYWORDS.items() if any(k in q for k in kws)]
    if not matched:
        return get_full_schema()
    if any(t in matched for t in ["accounts", "loans", "risk_flags"]) and "customers" not in matched:
        matched.append("customers")
    if "repayments" in matched and "loans" not in matched:
        matched.append("loans")
    return "\n".join(SCHEMA_CATALOG[t] for t in matched)
