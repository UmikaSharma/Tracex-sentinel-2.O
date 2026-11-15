"""
TraceX Sentinel 2.0 — Full Dataset Audit
=========================================
Read-only DuckDB audit of all 6 dataset variants.
No files modified. No data loaded into memory.
No models trained. No DB tables touched.
"""

import os
import sys
import duckdb

RAW = r"c:\Users\LOQ\OneDrive\Desktop\TraceX-Senitel\data\raw"

VARIANTS  = ["HI-Small", "HI-Medium", "HI-Large", "LI-Small", "LI-Medium", "LI-Large"]
TRANS_FMT = "{v}_Trans.csv"
ACCT_FMT  = "{v}_accounts.csv"
PAT_FMT   = "{v}_Patterns.txt"

con = duckdb.connect()   # in-memory, read-only workload

SEP = "=" * 72

def p(s=""): print(s)
def h(s): p(); p(SEP); p(f"  {s}"); p(SEP)
def sh(s): p(); p(f"  ── {s} ──")

# ─── helper: run query, pretty-print ─────────────────────────────────────────
def q(sql, label=""):
    if label: p(f"    [{label}]")
    try:
        result = con.execute(sql).fetchdf()
        lines = result.to_string(index=False).split("\n")
        for ln in lines:
            p("    " + ln)
    except Exception as e:
        p(f"    ERROR: {e}")
    p()

def q_val(sql):
    return con.execute(sql).fetchone()[0]

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1 — TRANSACTION CSV AUDIT
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 1 — TRANSACTION FILES SCHEMA & ROW COUNTS")

trans_schemas = {}
trans_row_counts = {}

for v in VARIANTS:
    path = os.path.join(RAW, TRANS_FMT.format(v=v)).replace("\\", "/")
    size_gb = os.path.getsize(path) / 1_073_741_824
    sh(f"{v}_Trans.csv  ({size_gb:.2f} GB)")

    # Schema
    schema_sql = f"DESCRIBE SELECT * FROM read_csv_auto('{path}', sample_size=50000)"
    p(f"    Schema:")
    try:
        schema_df = con.execute(schema_sql).fetchdf()
        trans_schemas[v] = list(schema_df["column_name"])
        for _, row in schema_df.iterrows():
            p(f"      {row['column_name']:<35} {row['column_type']}")
    except Exception as e:
        p(f"    Schema error: {e}")
    p()

    # Row count
    count_sql = f"SELECT COUNT(*) FROM read_csv_auto('{path}', sample_size=50000)"
    try:
        cnt = q_val(count_sql)
        trans_row_counts[v] = cnt
        p(f"    Row count: {cnt:,}")
    except Exception as e:
        p(f"    Count error: {e}")

    # Sample rows
    sample_sql = f"SELECT * FROM read_csv_auto('{path}', sample_size=50000) LIMIT 3"
    q(sample_sql, "Sample rows (3)")

    # Null counts per column
    null_sql = f"""
        SELECT * FROM (
            UNPIVOT (
                SELECT {', '.join([
                    f"COUNT(*) FILTER (WHERE \"{c}\" IS NULL OR CAST(\"{c}\" AS VARCHAR) = '') AS \"{c}\""
                    for c in trans_schemas.get(v, [])
                ])}
                FROM read_csv_auto('{path}', sample_size=50000)
            ) ON COLUMNS(*)
            USING SUM(value) AS null_count
            INTO NAME column_name VALUE null_count
        ) WHERE null_count > 0
    """
    try:
        nulls = con.execute(null_sql).fetchdf()
        if len(nulls) == 0:
            p("    Nulls/blanks: none found ✓")
        else:
            p("    Nulls/blanks found:")
            for _, row in nulls.iterrows():
                p(f"      {row['column_name']}: {int(row['null_count']):,}")
    except Exception as e:
        p(f"    Null check error: {e}")
    p()


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2 — ACCOUNTS CSV AUDIT
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 2 — ACCOUNTS FILES SCHEMA & ROW COUNTS")

acct_schemas = {}
acct_row_counts = {}

for v in VARIANTS:
    path = os.path.join(RAW, ACCT_FMT.format(v=v)).replace("\\", "/")
    size_mb = os.path.getsize(path) / 1_048_576
    sh(f"{v}_accounts.csv  ({size_mb:.1f} MB)")

    schema_sql = f"DESCRIBE SELECT * FROM read_csv_auto('{path}', sample_size=10000)"
    try:
        schema_df = con.execute(schema_sql).fetchdf()
        acct_schemas[v] = list(schema_df["column_name"])
        for _, row in schema_df.iterrows():
            p(f"      {row['column_name']:<35} {row['column_type']}")
    except Exception as e:
        p(f"    Schema error: {e}")

    count_sql = f"SELECT COUNT(*) FROM read_csv_auto('{path}', sample_size=10000)"
    try:
        cnt = q_val(count_sql)
        acct_row_counts[v] = cnt
        p(f"    Row count: {cnt:,}")
    except Exception as e:
        p(f"    Count error: {e}")

    sample_sql = f"SELECT * FROM read_csv_auto('{path}', sample_size=10000) LIMIT 3"
    q(sample_sql, "Sample rows (3)")

    # Null check
    cols = acct_schemas.get(v, [])
    if cols:
        null_sql = f"""
            SELECT * FROM (
                UNPIVOT (
                    SELECT {', '.join([
                        f"COUNT(*) FILTER (WHERE \"{c}\" IS NULL OR CAST(\"{c}\" AS VARCHAR) = '') AS \"{c}\""
                        for c in cols
                    ])}
                    FROM read_csv_auto('{path}', sample_size=10000)
                ) ON COLUMNS(*)
                USING SUM(value) AS null_count
                INTO NAME column_name VALUE null_count
            ) WHERE null_count > 0
        """
        try:
            nulls = con.execute(null_sql).fetchdf()
            if len(nulls) == 0:
                p("    Nulls/blanks: none found ✓")
            else:
                p("    Nulls/blanks:")
                for _, row in nulls.iterrows():
                    p(f"      {row['column_name']}: {int(row['null_count']):,}")
        except Exception as e:
            p(f"    Null check error: {e}")
    p()


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3 — PATTERNS.TXT AUDIT
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 3 — PATTERNS.TXT AUDIT")

for v in VARIANTS:
    path = os.path.join(RAW, PAT_FMT.format(v=v))
    size_kb = os.path.getsize(path) / 1024
    sh(f"{v}_Patterns.txt  ({size_kb:.1f} KB)")

    with open(path, encoding="utf-8") as f:
        lines = f.readlines()

    # strip blanks
    lines = [l.rstrip() for l in lines if l.strip()]
    p(f"    Total non-empty lines: {len(lines):,}")
    p(f"    First 6 lines:")
    for ln in lines[:6]:
        p(f"      {ln}")

    # Try to detect delimiter / structure
    if lines:
        sample = lines[0]
        for delim in [",", "\t", " ", "|"]:
            parts = sample.split(delim)
            if len(parts) >= 3:
                p(f"    Detected delimiter: '{delim}'  →  {len(parts)} fields")
                p(f"    Fields: {parts}")
                break

    # Unique pattern types (column 0 or similar)
    try:
        field_path = path.replace("\\", "/")
        pat_sql = f"""
            SELECT column0 AS pattern_type, COUNT(*) AS count
            FROM read_csv_auto('{field_path}', header=false, sample_size=5000)
            GROUP BY 1
            ORDER BY count DESC
        """
        pat_df = con.execute(pat_sql).fetchdf()
        p(f"    Pattern types ({len(pat_df)} unique):")
        for _, row in pat_df.iterrows():
            p(f"      {str(row['pattern_type']):<30} {int(row['count']):>6,} occurrences")
    except Exception as e:
        p(f"    Pattern type parse error: {e}")
    p()


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4 — CROSS-VARIANT COMPARISON
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 4 — CROSS-VARIANT COMPARISON")

sh("Transaction row counts")
for v in VARIANTS:
    cnt = trans_row_counts.get(v, "N/A")
    acnt = acct_row_counts.get(v, "N/A")
    cnt_s = f"{cnt:,}" if isinstance(cnt, int) else cnt
    acnt_s = f"{acnt:,}" if isinstance(acnt, int) else acnt
    p(f"    {v:<12}  trans={cnt_s:<14} accounts={acnt_s}")

sh("Transaction column consistency across variants")
all_cols = set()
for v, cols in trans_schemas.items():
    all_cols |= set(cols)

p(f"    All unique columns seen: {sorted(all_cols)}")
for col in sorted(all_cols):
    present_in = [v for v, cols in trans_schemas.items() if col in cols]
    missing_in = [v for v in VARIANTS if v not in present_in]
    status = "ALL" if not missing_in else f"MISSING in {missing_in}"
    p(f"    {col:<35} {status}")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5 — LABEL DISTRIBUTION (Is_Laundering / target col)
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 5 — LABEL DISTRIBUTION (AML target column)")

label_col = None
for v in VARIANTS:
    cols = trans_schemas.get(v, [])
    for c in cols:
        if "launder" in c.lower() or "label" in c.lower() or "fraud" in c.lower() or "illicit" in c.lower():
            label_col = c
            break
    if label_col:
        break

if label_col:
    p(f"  Detected label column: '{label_col}'")
    for v in VARIANTS:
        path = os.path.join(RAW, TRANS_FMT.format(v=v)).replace("\\", "/")
        sh(f"{v}")
        try:
            dist_sql = f"""
                SELECT "{label_col}", COUNT(*) AS count,
                       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 4) AS pct
                FROM read_csv_auto('{path}', sample_size=200000)
                GROUP BY 1 ORDER BY 1
            """
            q(dist_sql, f"Label distribution (sampled)")
        except Exception as e:
            p(f"    Error: {e}")
else:
    p("  No obvious label column detected — check column names manually.")
    for v, cols in trans_schemas.items():
        p(f"    {v}: {cols}")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 6 — CURRENCY & PAYMENT TYPE DISTRIBUTIONS
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 6 — CURRENCY & PAYMENT TYPE DISTRIBUTIONS (HI-Small sample)")

sample_path = os.path.join(RAW, "HI-Small_Trans.csv").replace("\\", "/")

cols = trans_schemas.get("HI-Small", [])
currency_cols = [c for c in cols if "currency" in c.lower() or "curr" in c.lower()]
payment_cols  = [c for c in cols if "payment" in c.lower() or "type" in c.lower() or "format" in c.lower()]

for col in currency_cols[:2]:
    try:
        q(f'SELECT "{col}", COUNT(*) AS cnt FROM read_csv_auto(\'{sample_path}\', sample_size=200000) GROUP BY 1 ORDER BY cnt DESC', col)
    except Exception as e:
        p(f"    {col}: {e}")

for col in payment_cols[:2]:
    try:
        q(f'SELECT "{col}", COUNT(*) AS cnt FROM read_csv_auto(\'{sample_path}\', sample_size=200000) GROUP BY 1 ORDER BY cnt DESC', col)
    except Exception as e:
        p(f"    {col}: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 7 — DUPLICATE CHECK (HI-Small)
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 7 — DUPLICATE CHECK (HI-Small sample, 200k rows)")
try:
    id_col = next((c for c in trans_schemas.get("HI-Small", []) if "id" in c.lower() and "trans" in c.lower()), None)
    if id_col:
        dup_sql = f"""
            SELECT COUNT(*) AS total,
                   COUNT(DISTINCT "{id_col}") AS unique_ids,
                   COUNT(*) - COUNT(DISTINCT "{id_col}") AS duplicates
            FROM read_csv_auto('{sample_path}', sample_size=200000)
        """
        q(dup_sql, f"Duplicate check on '{id_col}'")
    else:
        p("  No transaction ID column found for dup check.")
        p(f"  Available: {trans_schemas.get('HI-Small', [])}")
except Exception as e:
    p(f"  Error: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 8 — AMOUNT STATISTICS
# ─────────────────────────────────────────────────────────────────────────────
h("SECTION 8 — AMOUNT STATISTICS (HI-Small sample, 200k rows)")
try:
    amt_col = next((c for c in trans_schemas.get("HI-Small", []) if "amount" in c.lower()), None)
    if amt_col:
        amt_sql = f"""
            SELECT
                MIN("{amt_col}") AS min_amount,
                MAX("{amt_col}") AS max_amount,
                ROUND(AVG("{amt_col}"), 2) AS avg_amount,
                ROUND(MEDIAN("{amt_col}"), 2) AS median_amount,
                ROUND(STDDEV("{amt_col}"), 2) AS std_amount,
                COUNT(*) FILTER (WHERE "{amt_col}" <= 0) AS zero_or_negative
            FROM read_csv_auto('{sample_path}', sample_size=200000)
        """
        q(amt_sql, f"Stats for '{amt_col}'")
except Exception as e:
    p(f"  Error: {e}")


p()
p(SEP)
p("  AUDIT COMPLETE — No files modified.")
p(SEP)

