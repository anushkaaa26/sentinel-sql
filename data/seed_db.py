import random
from datetime import date, timedelta
import duckdb

DB_PATH = "data/finance.duckdb"
random.seed(42)

def seed():
    con = duckdb.connect(DB_PATH)
    con.execute("""
        DROP TABLE IF EXISTS risk_flags;
        DROP TABLE IF EXISTS transactions;
        DROP TABLE IF EXISTS repayments;
        DROP TABLE IF EXISTS loans;
        DROP TABLE IF EXISTS accounts;
        DROP TABLE IF EXISTS customers;

        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            full_name VARCHAR,
            segment VARCHAR,
            kyc_status VARCHAR,
            ssn VARCHAR,
            email VARCHAR
        );

        CREATE TABLE accounts (
            account_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            account_type VARCHAR,
            currency VARCHAR,
            balance DOUBLE,
            opened_at DATE
        );

        CREATE TABLE loans (
            loan_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            principal DOUBLE,
            interest_rate DOUBLE,
            status VARCHAR,
            maturity_date DATE
        );

        CREATE TABLE repayments (
            repayment_id INTEGER PRIMARY KEY,
            loan_id INTEGER,
            due_date DATE,
            paid_date DATE,
            amount_due DOUBLE,
            amount_paid DOUBLE
        );

        CREATE TABLE transactions (
            tx_id INTEGER PRIMARY KEY,
            account_id INTEGER,
            merchant_category VARCHAR,
            amount DOUBLE,
            tx_type VARCHAR,
            created_at DATE
        );

        CREATE TABLE risk_flags (
            flag_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            severity VARCHAR,
            reason VARCHAR,
            resolved BOOLEAN
        );
    """)

    segments = ["RETAIL", "SMB", "CORPORATE", "PRIVATE"]
    kyc = ["VERIFIED", "VERIFIED", "VERIFIED", "PENDING", "EXPIRED"]
    customers = [
        (
            cid,
            f"Customer_{cid:03d}",
            random.choice(segments),
            random.choice(kyc),
            f"{random.randint(100,999)}-{random.randint(10,99)}-{random.randint(1000,9999)}",
            f"user{cid}@finbank.example.com",
        )
        for cid in range(1, 201)
    ]
    con.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?)", customers)

    accounts = []
    aid = 1
    for cid in range(1, 201):
        for _ in range(random.randint(1, 2)):
            accounts.append((
                aid,
                cid,
                random.choice(["CHECKING", "SAVINGS", "TREASURY"]),
                random.choice(["USD", "USD", "EUR", "GBP"]),
                round(random.uniform(500.0, 250000.0), 2),
                date(2022, 1, 1) + timedelta(days=random.randint(0, 1400)),
            ))
            aid += 1
    con.executemany("INSERT INTO accounts VALUES (?, ?, ?, ?, ?, ?)", accounts)

    loans = []
    lid = 1
    for cid in range(1, 201):
        if random.random() < 0.65:
            status = random.choice(["ACTIVE", "ACTIVE", "PAID_OFF", "DEFAULTED"])
            mat = None if status == "DEFAULTED" and random.random() < 0.4 else date(2026, 1, 1) + timedelta(days=random.randint(-180, 720))
            loans.append((
                lid,
                cid,
                round(random.uniform(10000.0, 500000.0), 2),
                round(random.uniform(4.5, 14.5), 2),
                status,
                mat,
            ))
            lid += 1
    con.executemany("INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)", loans)

    repayments = []
    rid = 1
    for loan in loans:
        l_id = loan[0]
        for m in range(1, 7):
            due = date(2026, m, 15)
            overdue_roll = random.random()
            if overdue_roll < 0.2:
                paid, amt_paid = None, 0.0
            elif overdue_roll < 0.35:
                paid, amt_paid = due + timedelta(days=random.randint(5, 30)), round(loan[2] / 24, 2)
            else:
                paid, amt_paid = due - timedelta(days=random.randint(0, 5)), round(loan[2] / 24, 2)
            repayments.append((rid, l_id, due, paid, round(loan[2] / 24, 2), amt_paid))
            rid += 1
    con.executemany("INSERT INTO repayments VALUES (?, ?, ?, ?, ?, ?)", repayments)

    cats = ["WIRE", "PAYROLL", "CLOUD_INFRA", "TRAVEL", "FX_SWAP", "SETTLEMENT"]
    txs = [
        (
            tid,
            random.randint(1, len(accounts)),
            random.choice(cats),
            round(random.uniform(50.0, 45000.0), 2),
            random.choice(["DEBIT", "CREDIT"]),
            date(2026, 1, 1) + timedelta(days=random.randint(0, 330)),
        )
        for tid in range(1, 2001)
    ]
    con.executemany("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?)", txs)

    reasons = ["AML_VELOCITY", "SANCTIONS_MATCH", "KYC_MISMATCH", "HIGH_DTI"]
    flags = []
    fid = 1
    for cid in range(1, 201):
        if random.random() < 0.25:
            flags.append((
                fid,
                cid,
                random.choice(["LOW", "MEDIUM", "HIGH", "CRITICAL"]),
                random.choice(reasons),
                random.choice([True, False]),
            ))
            fid += 1
    con.executemany("INSERT INTO risk_flags VALUES (?, ?, ?, ?, ?)", flags)

    con.close()
    print(f"Seeded {DB_PATH}: {len(customers)} customers, {len(accounts)} accounts, {len(loans)} loans, {len(txs)} transactions.")

if __name__ == "__main__":
    seed()
