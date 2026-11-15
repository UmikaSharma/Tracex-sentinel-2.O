"""
Centralized Configuration for TraceX-Sentinel 2.0.
"""

from pathlib import Path
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base Project Directories
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
PARQUET_DATA_DIR = PROCESSED_DATA_DIR / "parquet"

# Ensure directories exist
PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
PARQUET_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Dataset Variants
VARIANTS = [
    "HI-Small",
    "LI-Small",
    "HI-Medium",
    "LI-Medium",
    "HI-Large",
    "LI-Large"
]

# Database Configuration
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://tracex_app:Password@localhost:5432/tracex_sentinel")

