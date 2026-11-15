"""
DuckDB-powered CSV to Parquet converter for TraceX-Sentinel 2.0.

Streams data from raw CSV files into highly-compressed, columnar Parquet files
without loading datasets into Python RAM.
"""

import os
import sys
import time
from pathlib import Path
import duckdb

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

from configs.settings import RAW_DATA_DIR, PARQUET_DATA_DIR, VARIANTS


def convert_variant(variant: str, force: bool = False) -> dict:
    """
    Converts a single dataset variant (Trans and accounts) from CSV to Parquet.
    
    Args:
        variant: e.g. 'HI-Small', 'LI-Small', etc.
        force: Overwrite existing parquet files if True.
        
    Returns:
        dict with metadata on row counts, original sizes, and parquet sizes.
    """
    con = duckdb.connect()
    
    trans_csv = RAW_DATA_DIR / f"{variant}_Trans.csv"
    acct_csv = RAW_DATA_DIR / f"{variant}_accounts.csv"
    
    trans_parquet = PARQUET_DATA_DIR / f"{variant}_Trans.parquet"
    acct_parquet = PARQUET_DATA_DIR / f"{variant}_accounts.parquet"
    
    results = {"variant": variant, "files": {}}
    
    # 1. Convert Transactions
    if trans_csv.exists() and (force or not trans_parquet.exists()):
        print(f"[{variant}] Converting Transactions CSV -> Parquet...")
        t0 = time.time()
        csv_path_str = str(trans_csv).replace("\\", "/")
        out_path_str = str(trans_parquet).replace("\\", "/")
        
        query = f"""
        COPY (
            SELECT 
                "Timestamp" AS timestamp,
                "From Bank" AS from_bank,
                "Account" AS from_account,
                "To Bank" AS to_bank,
                "Account_1" AS to_account,
                "Amount Received" AS amount_received,
                "Receiving Currency" AS receiving_currency,
                "Amount Paid" AS amount_paid,
                "Payment Currency" AS payment_currency,
                "Payment Format" AS payment_format,
                "Is Laundering" AS is_laundering
            FROM read_csv_auto('{csv_path_str}', sample_size=50000)
        ) TO '{out_path_str}' (FORMAT PARQUET, COMPRESSION 'ZSTD');
        """
        con.execute(query)
        elapsed = time.time() - t0
        
        csv_size_mb = trans_csv.stat().st_size / (1024 * 1024)
        pq_size_mb = trans_parquet.stat().st_size / (1024 * 1024)
        row_count = con.execute(f"SELECT COUNT(*) FROM '{out_path_str}'").fetchone()[0]
        
        print(f"[{variant}] Transactions: {row_count:,} rows converted in {elapsed:.1f}s. "
              f"Size: {csv_size_mb:.1f} MB -> {pq_size_mb:.1f} MB ({(1 - pq_size_mb/csv_size_mb)*100:.1f}% reduction)")
        
        results["files"]["transactions"] = {
            "rows": row_count,
            "raw_mb": csv_size_mb,
            "parquet_mb": pq_size_mb,
            "elapsed_sec": elapsed
        }
    else:
        print(f"[{variant}] Transactions Parquet already exists (or CSV missing). Skipping.")

    # 2. Convert Accounts
    if acct_csv.exists() and (force or not acct_parquet.exists()):
        print(f"[{variant}] Converting Accounts CSV -> Parquet...")
        t0 = time.time()
        csv_path_str = str(acct_csv).replace("\\", "/")
        out_path_str = str(acct_parquet).replace("\\", "/")
        
        query = f"""
        COPY (
            SELECT 
                "Bank Name" AS bank_name,
                "Bank ID" AS bank_id,
                "Account Number" AS account_number,
                "Entity ID" AS entity_id,
                "Entity Name" AS entity_name
            FROM read_csv_auto('{csv_path_str}', sample_size=50000)
        ) TO '{out_path_str}' (FORMAT PARQUET, COMPRESSION 'ZSTD');
        """
        con.execute(query)
        elapsed = time.time() - t0
        
        csv_size_mb = acct_csv.stat().st_size / (1024 * 1024)
        pq_size_mb = acct_parquet.stat().st_size / (1024 * 1024)
        row_count = con.execute(f"SELECT COUNT(*) FROM '{out_path_str}'").fetchone()[0]
        
        print(f"[{variant}] Accounts: {row_count:,} rows converted in {elapsed:.1f}s. "
              f"Size: {csv_size_mb:.1f} MB -> {pq_size_mb:.1f} MB ({(1 - pq_size_mb/csv_size_mb)*100:.1f}% reduction)")
        
        results["files"]["accounts"] = {
            "rows": row_count,
            "raw_mb": csv_size_mb,
            "parquet_mb": pq_size_mb,
            "elapsed_sec": elapsed
        }
    else:
        print(f"[{variant}] Accounts Parquet already exists (or CSV missing). Skipping.")

    return results


def convert_all(variants=None, force=False):
    """Converts selected or all dataset variants to Parquet."""
    if variants is None:
        variants = VARIANTS
    
    print("=" * 70)
    print("  TraceX-Sentinel 2.0: CSV -> Parquet Pipeline")
    print(f"  Target variants: {variants}")
    print("=" * 70)
    
    total_start = time.time()
    summary = []
    for var in variants:
        res = convert_variant(var, force=force)
        summary.append(res)
        
    print("=" * 70)
    print(f"  All conversions completed in {time.time() - total_start:.1f}s.")
    print(f"  Output location: {PARQUET_DATA_DIR}")
    print("=" * 70)
    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Convert AML CSV datasets to Parquet")
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, default=None,
                        help="Specific variants to convert (default: all)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing parquet files")
    args = parser.parse_args()
    
    convert_all(variants=args.variants, force=args.force)

