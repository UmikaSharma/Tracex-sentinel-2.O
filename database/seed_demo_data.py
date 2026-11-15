"""
Database Seeding Script for TraceX Sentinel 2.0.

Loads a realistic, curated sample of authentic transactions from the processed
HI-Small Parquet dataset into PostgreSQL, and scores them through the AMLScoringService
to populate authentic alerts across diverse statuses (PENDING, REVIEWED, ESCALATED, DISMISSED).

Ensures the dashboard has rich, realistic operational data for:
- Executive Overview KPI & trend analysis
- Transaction Monitoring search & filter
- Alert Management review workflows
- Network Intelligence counterparty graphs
- Structured Investigations dossier
"""

import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import random

# Ensure workspace root in path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
os.chdir(str(ROOT_DIR))

import polars as pl
from database.connection import get_db, engine
from database.models import Base, Transaction, Alert
from backend.services.aml_scorer import AMLScoringService
from backend.schemas.scoring import TransactionScoreRequest


def seed_database(target_tx_count: int = 120, score_count: int = 35):
    print("=" * 70)
    print("  TraceX Sentinel 2.0 — Database Seeder (Authentic HI-Small Sample)")
    print("=" * 70)

    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    db = next(get_db())

    # Check existing counts
    existing_tx = db.query(Transaction).count()
    existing_alerts = db.query(Alert).count()
    print(f"[*] Initial DB state: {existing_tx} transactions, {existing_alerts} alerts.")

    parquet_path = ROOT_DIR / "data" / "processed" / "HI-Small" / "transactions.parquet"
    if not parquet_path.exists():
        print(f"[!] Warning: {parquet_path} not found. Skipping Parquet sample extraction.")
        return

    print(f"[*] Reading authentic transactions from {parquet_path.name}...")
    # Scan parquet to find interconnected transactions and high-volume flows
    df = (
        pl.scan_parquet(str(parquet_path))
        .head(1000)
        .collect()
    )

    # Convert to Python records
    records = df.to_dicts()
    
    # We want a set of transactions with some recurring accounts so network graph has hubs
    selected_records = []
    seen_tx_ids = set(t.transaction_id for t in db.query(Transaction.transaction_id).all())

    # Build interconnected sample
    account_counts = {}
    for r in records:
        sender = str(r.get("Account", "ACC-UNKNOWN"))
        receiver = str(r.get("Account_1", "ACC-UNKNOWN"))
        account_counts[sender] = account_counts.get(sender, 0) + 1
        account_counts[receiver] = account_counts.get(receiver, 0) + 1

    # Sort records to prefer accounts with multiple transactions
    def hub_score(r):
        s = str(r.get("Account", ""))
        rec = str(r.get("Account_1", ""))
        return account_counts.get(s, 0) + account_counts.get(rec, 0)

    sorted_records = sorted(records, key=hub_score, reverse=True)

    tx_to_insert = []
    idx = 100
    for r in sorted_records:
        if len(tx_to_insert) >= target_tx_count:
            break
        
        tx_id = f"TXN-HIS-{idx:05d}"
        if tx_id in seen_tx_ids:
            idx += 1
            continue

        raw_ts = r.get("Timestamp")
        if isinstance(raw_ts, datetime):
            ts = raw_ts.replace(tzinfo=timezone.utc)
        elif raw_ts is not None:
            ts = datetime.fromisoformat(str(raw_ts)).replace(tzinfo=timezone.utc)
        else:
            ts = datetime.now(timezone.utc)

        amount = float(r.get("Amount Paid", 1000.0))
        if amount <= 0:
            amount = 100.0

        currency = str(r.get("Payment Currency", "US Dollar"))
        payment_format = str(r.get("Payment Format", "Wire"))
        sender_id = str(r.get("Account", f"ACC-{idx:04d}"))
        receiver_id = str(r.get("Account_1", f"ACC-{idx+50:04d}"))

        tx = Transaction(
            transaction_id=tx_id,
            sender_id=sender_id,
            receiver_id=receiver_id,
            amount=Decimal(f"{amount:.2f}"),
            currency=currency[:10],
            timestamp=ts,
            payment_type=payment_format[:50],
        )
        tx_to_insert.append(tx)
        seen_tx_ids.add(tx_id)
        idx += 1

    if tx_to_insert:
        db.add_all(tx_to_insert)
        db.commit()
        print(f"[+] Successfully inserted {len(tx_to_insert)} authentic transactions into PostgreSQL.")

    # Now score a subset using AMLScoringService to generate authentic alerts
    scorer = AMLScoringService()
    unscored_tx = (
        db.query(Transaction)
        .outerjoin(Alert, Transaction.transaction_id == Alert.transaction_id)
        .filter(Alert.alert_id == None)
        .limit(score_count)
        .all()
    )

    print(f"[*] Scoring {len(unscored_tx)} transactions through Multi-Model AML Engine...")
    alerts_created = 0
    for t in unscored_tx:
        req = TransactionScoreRequest(
            transaction_id=t.transaction_id,
            sender_id=t.sender_id,
            receiver_id=t.receiver_id,
            amount=t.amount,
            currency=t.currency,
            timestamp=t.timestamp,
            payment_type=t.payment_type,
        )
        try:
            res = scorer.score_transaction(req, db)
            if res.alert_triggered and res.alert_id:
                alerts_created += 1
        except Exception as e:
            print(f"    [!] Error scoring {t.transaction_id}: {e}")

    print(f"[+] Multi-Model AML scoring complete. {alerts_created} new alerts triggered.")

    # Distribute alert review statuses across PENDING, REVIEWED, ESCALATED, DISMISSED
    all_alerts = db.query(Alert).all()
    if len(all_alerts) > 3:
        statuses = ["PENDING", "PENDING", "ESCALATED", "REVIEWED", "DISMISSED"]
        for i, a in enumerate(all_alerts):
            if i % 2 == 0:
                continue  # keep default
            chosen = statuses[i % len(statuses)]
            a.review_status = chosen
        db.commit()
        print(f"[*] Updated review status distribution across {len(all_alerts)} alerts.")

    final_tx = db.query(Transaction).count()
    final_alerts = db.query(Alert).count()
    print(f"[+] Seeding complete! Database currently holds:")
    print(f"    - {final_tx} Transactions")
    print(f"    - {final_alerts} Alerts (Status breakdown: "
          f"{[f'{s}: {db.query(Alert).filter(Alert.review_status == s).count()}' for s in ['PENDING', 'ESCALATED', 'REVIEWED', 'DISMISSED']]})")
    print("=" * 70)


if __name__ == "__main__":
    seed_database()

