"""
TraceX-Sentinel 2.0: AML Feature Engineering Engine.

Extracts transaction dynamics, entity metadata, and strictly backward-looking
historical behavioral aggregations using streaming DuckDB.
Guarantees zero future lookahead, zero pattern leakage, and strict chronological splitting.
"""

import json
from pathlib import Path
from typing import Dict, List, Tuple
import duckdb
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
ARTIFACTS_DIR = BASE_DIR / "artifacts"
FEATURE_SCHEMA_PATH = ARTIFACTS_DIR / "features" / "feature_schema.json"

PAYMENT_FORMAT_MAP = {
    "ACH": 1,
    "Cheque": 2,
    "Credit Card": 3,
    "Cash": 4,
    "Reinvestment": 5,
    "Wire": 6,
    "Bitcoin": 7
}

ENTITY_TYPE_MAP = {
    "UNKNOWN": 0,
    "Corporation": 1,
    "Partnership": 2,
    "Sole Proprietorship": 3
}

FEATURE_COLUMNS = [
    "log_amount_paid",
    "amount_diff",
    "is_cross_currency",
    "is_cross_bank",
    "is_self_transfer",
    "hour_of_day",
    "day_of_week",
    "is_night_tx",
    "payment_format_code",
    "is_bitcoin",
    "sender_entity_code",
    "receiver_entity_code",
    "entity_mismatch",
    "sender_tx_count_24h",
    "sender_vol_sum_24h",
    "receiver_tx_count_24h",
    "receiver_vol_sum_24h",
    "sender_tx_count_72h",
    "amount_to_avg_ratio",
    "flow_through_ratio"
]


class AMLFeatureEngineer:
    """Builds leakage-safe feature matrices and chronological splits."""

    def __init__(self, variant: str = "HI-Small"):
        self.variant = variant
        self.variant_dir = PROCESSED_DIR / variant
        self.trans_parquet = self.variant_dir / "transactions.parquet"
        self.acct_parquet = self.variant_dir / "accounts.parquet"

        if not self.trans_parquet.exists():
            raise FileNotFoundError(f"Missing parquet: {self.trans_parquet}")
        if not self.acct_parquet.exists():
            raise FileNotFoundError(f"Missing parquet: {self.acct_parquet}")

    def save_feature_schema(self):
        """Saves feature schema metadata to artifacts."""
        FEATURE_SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
        schema_info = {
            "variant": self.variant,
            "schema_version": "2.1",
            "day_of_week_convention": "0=Monday..6=Sunday (ISO weekday - 1, matching Python datetime.weekday())",
            "receiver_vol_sum_24h_source": "amount_paid (matching PostgreSQL Transaction.amount)",
            "feature_count": len(FEATURE_COLUMNS),
            "features": FEATURE_COLUMNS,
            "payment_format_map": PAYMENT_FORMAT_MAP,
            "entity_type_map": ENTITY_TYPE_MAP,
            "target": "Is Laundering"
        }
        with open(FEATURE_SCHEMA_PATH, "w", encoding="utf-8") as f:
            json.dump(schema_info, f, indent=2)
        print(f"Feature schema saved to {FEATURE_SCHEMA_PATH}")

    def materialize_features(self, con: duckdb.DuckDBPyConnection) -> str:
        """
        Creates a temporary feature table in DuckDB in a single pass.
        Strictly enforces backward-looking windows (t' < t).
        """
        t_path = str(self.trans_parquet).replace("\\", "/")
        a_path = str(self.acct_parquet).replace("\\", "/")

        print(f"[{self.variant}] Computing windowed behavioral aggregations (single-pass)...")
        con.execute(f"""
        CREATE OR REPLACE TEMPORARY TABLE feat_tbl AS
        WITH parsed_accounts AS (
            SELECT 
                "Account Number" as account_number,
                CASE 
                    WHEN "Entity Name" LIKE 'Corporation%' THEN 1
                    WHEN "Entity Name" LIKE 'Partnership%' THEN 2
                    WHEN "Entity Name" LIKE 'Sole Proprietorship%' THEN 3
                    ELSE 0
                END as entity_code
            FROM '{a_path}'
        ),
        base_tx AS (
            SELECT 
                t."Timestamp" as timestamp,
                t."From Bank" as from_bank,
                t."Account" as from_account,
                t."To Bank" as to_bank,
                t."Account_1" as to_account,
                t."Amount Paid" as amount_paid,
                t."Amount Received" as amount_received,
                t."Payment Currency" as payment_currency,
                t."Receiving Currency" as receiving_currency,
                t."Payment Format" as payment_format,
                t."Is Laundering" as is_laundering,
                COALESCE(sa.entity_code, 0) as sender_entity_code,
                COALESCE(ra.entity_code, 0) as receiver_entity_code
            FROM '{t_path}' t
            LEFT JOIN parsed_accounts sa ON t."Account" = sa.account_number
            LEFT JOIN parsed_accounts ra ON t."Account_1" = ra.account_number
        ),
        windowed AS (
            SELECT 
                timestamp,
                is_laundering,
                
                -- Transaction Dynamics
                LN(amount_paid + 1.0) as log_amount_paid,
                ABS(amount_paid - amount_received) as amount_diff,
                CASE WHEN payment_currency != receiving_currency THEN 1 ELSE 0 END as is_cross_currency,
                CASE WHEN from_bank != to_bank THEN 1 ELSE 0 END as is_cross_bank,
                CASE WHEN from_account = to_account THEN 1 ELSE 0 END as is_self_transfer,
                EXTRACT(hour FROM timestamp) as hour_of_day,
                (EXTRACT(isodow FROM timestamp) - 1) as day_of_week,
                CASE WHEN EXTRACT(hour FROM timestamp) IN (23, 0, 1, 2, 3, 4) THEN 1 ELSE 0 END as is_night_tx,
                
                CASE 
                    WHEN payment_format = 'ACH' THEN 1
                    WHEN payment_format = 'Cheque' THEN 2
                    WHEN payment_format = 'Credit Card' THEN 3
                    WHEN payment_format = 'Cash' THEN 4
                    WHEN payment_format = 'Reinvestment' THEN 5
                    WHEN payment_format = 'Wire' THEN 6
                    WHEN payment_format = 'Bitcoin' THEN 7
                    ELSE 0
                END as payment_format_code,
                
                CASE WHEN payment_currency = 'Bitcoin' OR receiving_currency = 'Bitcoin' THEN 1 ELSE 0 END as is_bitcoin,
                
                sender_entity_code,
                receiver_entity_code,
                CASE WHEN sender_entity_code != receiver_entity_code THEN 1 ELSE 0 END as entity_mismatch,

                -- Backward-looking 24h windows
                COUNT(*) OVER (
                    PARTITION BY from_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ) as sender_tx_count_24h,
                
                COALESCE(SUM(amount_paid) OVER (
                    PARTITION BY from_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ), 0.0) as sender_vol_sum_24h,

                COUNT(*) OVER (
                    PARTITION BY to_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ) as receiver_tx_count_24h,

                COALESCE(SUM(amount_paid) OVER (
                    PARTITION BY to_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ), 0.0) as receiver_vol_sum_24h,

                -- Backward-looking 72h windows
                COUNT(*) OVER (
                    PARTITION BY from_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 72 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ) as sender_tx_count_72h,

                COALESCE(AVG(amount_paid) OVER (
                    PARTITION BY from_account 
                    ORDER BY timestamp 
                    RANGE BETWEEN INTERVAL 72 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
                ), 0.0) as sender_avg_amount_72h
            FROM base_tx
        )
        SELECT 
            timestamp,
            is_laundering,
            log_amount_paid,
            amount_diff,
            is_cross_currency,
            is_cross_bank,
            is_self_transfer,
            hour_of_day,
            day_of_week,
            is_night_tx,
            payment_format_code,
            is_bitcoin,
            sender_entity_code,
            receiver_entity_code,
            entity_mismatch,
            sender_tx_count_24h,
            sender_vol_sum_24h,
            receiver_tx_count_24h,
            receiver_vol_sum_24h,
            sender_tx_count_72h,
            (amount_diff / (sender_avg_amount_72h + 1.0)) as amount_to_avg_ratio,
            ((receiver_vol_sum_24h - sender_vol_sum_24h) / (receiver_vol_sum_24h + sender_vol_sum_24h + 1.0)) as flow_through_ratio
        FROM windowed;
        """)
        return "feat_tbl"

    def extract_splits(
        self,
        train_end: str = "2022-09-08 00:00:00",
        val_end: str = "2022-09-10 00:00:00",
        train_neg_downsample_ratio: float = 20.0,
        val_sample_size: int = 100_000,
        seed: int = 42
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Extracts chronological Train, Validation, and Test feature splits.
        
        Args:
            train_end: End of training period (Days 1–7)
            val_end: End of validation period (Days 8–9)
            train_neg_downsample_ratio: Ratio of clean transactions to illicit in training set (e.g. 20:1)
            val_sample_size: Sample size for fast validation evaluation (preserves natural ratio)
            seed: Random seed
            
        Returns:
            (X_train, y_train, X_val, y_val, X_test, y_test)
        """
        con = duckdb.connect()
        tbl = self.materialize_features(con)

        # 1. Train split: 100% of train positives + downsampled clean records
        print(f"[{self.variant}] Extracting Train Split (< {train_end})...")
        cols_str = ", ".join(FEATURE_COLUMNS)
        
        train_pos = con.execute(f"""
            SELECT {cols_str}, is_laundering
            FROM {tbl}
            WHERE timestamp < '{train_end}' AND is_laundering = 1
        """).fetchall()
        n_pos = len(train_pos)
        n_neg_sample = int(n_pos * train_neg_downsample_ratio)

        print(f"[{self.variant}] Train illicit count: {n_pos:,} | Clean sample target: {n_neg_sample:,} ({train_neg_downsample_ratio:.0f}:1)")

        train_neg = con.execute(f"""
            SELECT {cols_str}, is_laundering
            FROM {tbl}
            WHERE timestamp < '{train_end}' AND is_laundering = 0
            USING SAMPLE {n_neg_sample} (reservoir, {seed})
        """).fetchall()

        train_data = np.array(train_pos + train_neg, dtype=np.float32)
        np.random.seed(seed)
        np.random.shuffle(train_data)
        X_train = train_data[:, :-1]
        y_train = train_data[:, -1].astype(np.int32)
        print(f"[{self.variant}] Train set ready: {X_train.shape[0]:,} rows ({n_pos:,} positive, {y_train.mean()*100:.2f}% pos rate)")

        # 2. Validation split (Days 8–9, sampled for fast tuning while preserving exact natural ratio)
        print(f"[{self.variant}] Extracting Validation Split ({train_end} to {val_end})...")
        val_records = con.execute(f"""
            SELECT {cols_str}, is_laundering
            FROM {tbl}
            WHERE timestamp >= '{train_end}' AND timestamp < '{val_end}'
            USING SAMPLE {val_sample_size} (reservoir, {seed})
        """).fetchall()
        val_data = np.array(val_records, dtype=np.float32)
        X_val = val_data[:, :-1]
        y_val = val_data[:, -1].astype(np.int32)
        print(f"[{self.variant}] Val set ready: {len(y_val):,} rows | Illicit: {int(y_val.sum()):,} ({y_val.mean()*100:.3f}% natural rate)")

        # 3. Test split (Full untouched out-of-time evaluation: Day 10 onwards, all ~209k transactions)
        print(f"[{self.variant}] Extracting Full Out-of-Time Test Split (>= {val_end})...")
        test_records = con.execute(f"""
            SELECT {cols_str}, is_laundering
            FROM {tbl}
            WHERE timestamp >= '{val_end}'
        """).fetchall()
        test_data = np.array(test_records, dtype=np.float32)
        X_test = test_data[:, :-1]
        y_test = test_data[:, -1].astype(np.int32)
        print(f"[{self.variant}] Test set ready: {len(y_test):,} rows | Illicit: {int(y_test.sum()):,} ({y_test.mean()*100:.3f}% natural rate)")

        self.save_feature_schema()
        return X_train, y_train, X_val, y_val, X_test, y_test


if __name__ == "__main__":
    fe = AMLFeatureEngineer("HI-Small")
    X_tr, y_tr, X_va, y_va, X_te, y_te = fe.extract_splits()
    print(f"\nFeature extraction complete!")
    print(f"X_train shape: {X_tr.shape}, y_train pos rate: {y_tr.mean():.4f}")
    print(f"X_val shape:   {X_va.shape}, y_val pos rate:   {y_va.mean():.4f}")
    print(f"X_test shape:  {X_te.shape}, y_test pos rate:  {y_te.mean():.4f}")
