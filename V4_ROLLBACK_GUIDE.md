# TraceX Sentinel 2.0 — V4 to V3 Rollback Guide

**Purpose:** Step-by-step instructions to safely restore `clean_supervised_trio_v3` if `clean_supervised_trio_v4` must be rolled back.

---

## 1. Preserved V3 Backup Artifacts & SHA-256 Hashes

All `v3` artifacts are preserved in **both** `artifacts/models/` and `artifacts/models/rollback_v3/`:

| Artifact | Backup Path | SHA-256 |
| :--- | :--- | :--- |
| `random_forest_aml_v3.joblib` | `artifacts/models/rollback_v3/random_forest_aml_v3.joblib` | `f3daf369dc621a13253799685cccc6fe3a2f3740dd29271e9c397c83f44789ba` |
| `lightgbm_aml_v3.joblib` | `artifacts/models/rollback_v3/lightgbm_aml_v3.joblib` | `4edefd86635451d45b576bc11671ac5da0b3624c1377358605c42693a76abb07` |
| `lightgbm_aml_v3.txt` | `artifacts/models/rollback_v3/lightgbm_aml_v3.txt` | `47b1becad859303786c3e07f18db96cec010317df05bfa8f057ebaa907266395` |
| `logistic_baseline_v3.joblib` | `artifacts/models/rollback_v3/logistic_baseline_v3.joblib` | `2d9d4180bc9843ec90cffb9deef57168c3b454bbc7f412b743b4bebdc323d3` |

---

## 2. Step-by-Step Rollback Procedure

1. **Verify V3 Artifacts Exist in `artifacts/models/` (or restore from `rollback_v3/`):**
   ```powershell
   Copy-Item artifacts\models\rollback_v3\* artifacts\models\ -Force
   ```
2. **Restore Backend Scoring Configuration (`backend/services/aml_scorer.py`):**
   - Set `DEFAULT_ALERT_THRESHOLD = float(os.getenv("AML_ALERT_THRESHOLD", "0.8051"))`
   - Set `DEFAULT_SURVEILLANCE_THRESHOLD = float(os.getenv("AML_SURVEILLANCE_THRESHOLD", "0.4647"))`
   - Set `self.model_version = "clean_supervised_trio_v3"`
   - Point `_load_resources()` to `random_forest_aml_v3.joblib`, `lightgbm_aml_v3.joblib`, and `logistic_baseline_v3.joblib`.
   - Restore the `v3` severity bands (`< 0.25` LOW, `< 0.4647` MEDIUM, `< 0.8051` HIGH, `>= 0.8051` CRITICAL).
3. **Restore Frontend Metadata (`frontend/src/lib/utils.ts`, `DiagnosticsPage.tsx`, `MonitoringPage.tsx`):**
   - Update `CLEAN_TRIO_METADATA` in `frontend/src/lib/utils.ts` back to `clean_supervised_trio_v3`, thresholds `0.8051` / `0.4647`, and `v3` metrics.
   - Rebuild frontend: `Set-Location frontend; npx tsc --noEmit; npm run build`.
4. **Verify Rollback:**
   - Restart Uvicorn and run `pytest tests/test_v4_promotion.py -v` (or `tests/test_clean_trio_live.py`) to confirm `v3` loads and scores properly.

*Note: Isolated temporary-environment `v3` rollback loading and inference is verified automatically by `TestV4Promotion.test_06_isolated_v3_rollback_verification` in `tests/test_v4_promotion.py`.*
