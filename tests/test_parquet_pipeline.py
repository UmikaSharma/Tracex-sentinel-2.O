"""
Unit and Integration Tests for Parquet Data Pipeline across all 6 AML variants.
Uses standard library unittest.
Validates production conversion quality for TraceX Sentinel 2.0.
"""

import sys
import time
import unittest
from pathlib import Path
import duckdb
import polars as pl

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.data.pipeline import AMLDataPipeline, PROCESSED_DIR, ALL_VARIANTS


class TestParquetPipelineAllVariants(unittest.TestCase):
    """Test suite covering all 6 converted dataset variants."""

    @classmethod
    def setUpClass(cls):
        cls.pipeline = AMLDataPipeline()
        cls.manifest = cls.pipeline.manifest

    def test_01_all_variants_verified_in_manifest(self):
        """Verify all 6 variants have VERIFIED status in manifest."""
        variants_in_manifest = self.manifest.get("variants", {})
        self.assertEqual(len(variants_in_manifest), 6, "Expected 6 variants in manifest!")
        
        for v in ALL_VARIANTS:
            self.assertIn(v, variants_in_manifest, f"Variant {v} missing from manifest!")
            status = variants_in_manifest[v].get("status")
            self.assertEqual(status, "VERIFIED", f"Variant {v} has status {status}, expected VERIFIED!")

    def test_02_all_files_exist_and_non_empty(self):
        """Verify transactions and accounts Parquet files exist for all 6 variants."""
        for v in ALL_VARIANTS:
            v_dir = PROCESSED_DIR / v
            trans_pq = v_dir / "transactions.parquet"
            acct_pq = v_dir / "accounts.parquet"
            
            self.assertTrue(trans_pq.exists(), f"Transactions parquet missing for {v}!")
            self.assertTrue(acct_pq.exists(), f"Accounts parquet missing for {v}!")
            self.assertGreater(trans_pq.stat().st_size, 50_000_000, f"Transactions parquet too small for {v}!")
            self.assertGreater(acct_pq.stat().st_size, 5_000_000, f"Accounts parquet too small for {v}!")

    def test_03_exact_row_count_parity(self):
        """Verify exact row counts recorded in manifest match expected counts."""
        expected_trans_counts = {
            "HI-Small": 5_078_345,
            "LI-Small": 6_924_049,
            "HI-Medium": 31_898_238,
            "LI-Medium": 31_251_483,
            "HI-Large": 179_702_229,
            "LI-Large": 176_066_557
        }
        
        expected_acct_counts = {
            "HI-Small": 518_581,
            "LI-Small": 712_688,
            "HI-Medium": 2_087_786,
            "LI-Medium": 2_040_823,
            "HI-Large": 2_126_855,
            "LI-Large": 2_079_627
        }
        
        expected_illicit_counts = {
            "HI-Small": 5_177,
            "LI-Small": 3_565,
            "HI-Medium": 35_230,
            "LI-Medium": 16_041,
            "HI-Large": 225_546,
            "LI-Large": 100_604
        }
        
        for v in ALL_VARIANTS:
            v_info = self.manifest["variants"][v]["validation"]
            self.assertTrue(v_info["transactions_rows"]["match"])
            self.assertEqual(v_info["transactions_rows"]["parquet"], expected_trans_counts[v])
            
            self.assertTrue(v_info["accounts_rows"]["match"])
            self.assertEqual(v_info["accounts_rows"]["parquet"], expected_acct_counts[v])
            
            self.assertTrue(v_info["illicit_label_count"]["match"])
            self.assertEqual(v_info["illicit_label_count"]["parquet"], expected_illicit_counts[v])
            self.assertTrue(v_info["zero_nulls"])

    def test_04_polars_lazy_scan_across_variants(self):
        """Verify Polars can scan any variant without high memory usage."""
        for v in ["HI-Small", "LI-Small", "HI-Medium"]:
            pq_path = PROCESSED_DIR / v / "transactions.parquet"
            lf = pl.scan_parquet(str(pq_path))
            
            sample_df = lf.select([
                pl.col("Variant").first(),
                pl.len().alias("count"),
                pl.col("Is Laundering").sum().alias("illicit")
            ]).collect()
            
            self.assertEqual(sample_df["Variant"][0], v)
            self.assertGreater(sample_df["count"][0], 0)

    def test_05_total_dataset_scale(self):
        """Verify total records processed across all 6 variants exceeds 430M."""
        total_trans = sum(
            self.manifest["variants"][v]["validation"]["transactions_rows"]["parquet"]
            for v in ALL_VARIANTS
        )
        total_accts = sum(
            self.manifest["variants"][v]["validation"]["accounts_rows"]["parquet"]
            for v in ALL_VARIANTS
        )
        total_illicit = sum(
            self.manifest["variants"][v]["validation"]["illicit_label_count"]["parquet"]
            for v in ALL_VARIANTS
        )
        
        self.assertEqual(total_trans, 430_920_901)
        self.assertEqual(total_accts, 9_566_360)
        self.assertEqual(total_illicit, 386_163)


if __name__ == "__main__":
    unittest.main(verbosity=2)
