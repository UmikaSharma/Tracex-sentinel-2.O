"""
Unified Data Loader for TraceX-Sentinel 2.0.

Provides memory-efficient access to processed Parquet datasets across all 6 variants:
- HI-Small, LI-Small
- HI-Medium, LI-Medium
- HI-Large, LI-Large

Supports:
1. DuckDB SQL queries over parquet files directly
2. Polars LazyFrames for ultra-fast streaming analytics and feature engineering
3. Balanced sampling utilities for model training (handling AML class imbalance)
"""

from pathlib import Path
from typing import Optional, List, Dict, Any, Union
import duckdb
import polars as pl

from configs.settings import PARQUET_DATA_DIR, VARIANTS


class AMLDataLoader:
    """Memory-efficient loader for all AML dataset variants."""

    def __init__(self, parquet_dir: Path = PARQUET_DATA_DIR):
        self.parquet_dir = parquet_dir

    def get_trans_path(self, variant: str) -> Path:
        """Returns the file path for transactions parquet file."""
        if variant not in VARIANTS:
            raise ValueError(f"Unknown variant '{variant}'. Allowed: {VARIANTS}")
        path = self.parquet_dir / f"{variant}_Trans.parquet"
        if not path.exists():
            raise FileNotFoundError(f"Parquet file not found: {path}. Run converter.py first.")
        return path

    def get_acct_path(self, variant: str) -> Path:
        """Returns the file path for accounts parquet file."""
        if variant not in VARIANTS:
            raise ValueError(f"Unknown variant '{variant}'. Allowed: {VARIANTS}")
        path = self.parquet_dir / f"{variant}_accounts.parquet"
        if not path.exists():
            raise FileNotFoundError(f"Parquet file not found: {path}. Run converter.py first.")
        return path

    def scan_transactions(self, variant: str) -> pl.LazyFrame:
        """
        Returns a Polars LazyFrame for transactions.
        Does not read the file into memory until collected.
        """
        path = self.get_trans_path(variant)
        return pl.scan_parquet(str(path))

    def scan_accounts(self, variant: str) -> pl.LazyFrame:
        """Returns a Polars LazyFrame for accounts."""
        path = self.get_acct_path(variant)
        return pl.scan_parquet(str(path))

    def query(self, sql: str, con: Optional[duckdb.DuckDBPyConnection] = None) -> duckdb.DuckDBPyRelation:
        """
        Executes a SQL query via DuckDB across parquet files.
        Use {variant}_trans and {variant}_accounts as view templates.
        """
        if con is None:
            con = duckdb.connect()
        return con.execute(sql)

    def get_sample(
        self,
        variant: str,
        n_samples: int = 100_000,
        balanced: bool = True,
        positive_ratio: float = 0.2,
        seed: int = 42
    ) -> pl.DataFrame:
        """
        Extracts a memory-safe sample for model prototyping and evaluation.
        
        Args:
            variant: Dataset variant (e.g. 'HI-Small')
            n_samples: Total number of rows to sample
            balanced: If True, downsamples the negative class to create a 
                      balanced training set according to positive_ratio
            positive_ratio: Target proportion of illicit transactions (default: 0.20)
            seed: Random seed for reproducibility
        """
        lf = self.scan_transactions(variant)

        if not balanced:
            # Simple random sample
            return (
                lf.select(pl.all())
                .collect(streaming=True)
                .sample(n=n_samples, seed=seed)
            )

        # Separate positive (laundering) and negative classes
        pos_lf = lf.filter(pl.col("is_laundering") == 1)
        neg_lf = lf.filter(pl.col("is_laundering") == 0)

        n_pos_target = int(n_samples * positive_ratio)
        n_neg_target = n_samples - n_pos_target

        pos_df = pos_lf.collect()
        actual_pos = len(pos_df)

        if actual_pos < n_pos_target:
            n_pos_target = actual_pos
            n_neg_target = int(n_pos_target / positive_ratio) - n_pos_target

        sampled_pos = pos_df.sample(n=n_pos_target, seed=seed)
        sampled_neg = neg_lf.collect(streaming=True).sample(n=n_neg_target, seed=seed)

        combined = pl.concat([sampled_pos, sampled_neg]).sample(fraction=1.0, shuffle=True, seed=seed)
        return combined

    def get_summary(self, variant: str) -> Dict[str, Any]:
        """Returns summary statistics for a given variant."""
        trans_path = str(self.get_trans_path(variant)).replace("\\", "/")
        acct_path = str(self.get_acct_path(variant)).replace("\\", "/")
        
        con = duckdb.connect()
        trans_stats = con.execute(f"""
            SELECT 
                COUNT(*) as total_transactions,
                SUM(is_laundering) as illicit_transactions,
                ROUND(AVG(is_laundering) * 100, 4) as illicit_pct,
                MIN(timestamp) as min_timestamp,
                MAX(timestamp) as max_timestamp,
                ROUND(AVG(amount_paid), 2) as avg_amount,
                ROUND(MAX(amount_paid), 2) as max_amount,
                COUNT(DISTINCT payment_currency) as unique_currencies,
                COUNT(DISTINCT payment_format) as unique_formats
            FROM '{trans_path}'
        """).fetchdf().to_dict(orient="records")[0]

        acct_stats = con.execute(f"""
            SELECT 
                COUNT(*) as total_accounts,
                COUNT(DISTINCT bank_id) as total_banks,
                COUNT(DISTINCT entity_name) as unique_entity_types
            FROM '{acct_path}'
        """).fetchdf().to_dict(orient="records")[0]

        return {
            "variant": variant,
            "transactions": trans_stats,
            "accounts": acct_stats
        }

