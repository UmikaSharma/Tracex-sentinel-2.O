"""
TraceX Sentinel 2.0 — Phase 1.5 ML Validation & Controlled Imbalance Experiments.

Non-destructive:
- Never modifies or overwrites active v3 artifacts in artifacts/models/.
- Saves experimental models to artifacts/experiments/phase1_5/ (temporary/isolated).
- Saves machine-readable results to artifacts/metrics/phase1_5_validation_results.json.
- Uses strict chronological splits and validation-only threshold selection.
"""

import json
import sys
import time
import warnings
from pathlib import Path

import duckdb
import joblib
import lightgbm as lgb
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.features.engineer import AMLFeatureEngineer, FEATURE_COLUMNS
from src.models.rf_model import RandomForestAMLClassifier
from src.models.lgbm_model import LightGBMAMLClassifier
from src.models.baseline import WeightedLogisticBaseline

MODELS_DIR = BASE_DIR / "artifacts" / "models"
EXP_MODELS_DIR = BASE_DIR / "artifacts" / "experiments" / "phase1_5"
METRICS_DIR = BASE_DIR / "artifacts" / "metrics"
TRANS_PARQUET = BASE_DIR / "data" / "processed" / "HI-Small" / "transactions.parquet"
ACCTS_PARQUET = BASE_DIR / "data" / "processed" / "HI-Small" / "accounts.parquet"


def build_deduplicated_feature_table(con: duckdb.DuckDBPyConnection) -> str:
    """
    Materializes the exact 20 features in DuckDB with:
    1. Deduplicated parsed_accounts (eliminates +11 Val / +4 Test join duplicates).
    2. Corrected day_of_week (ISO 0=Mon..6=Sun) and receiver_vol_sum_24h (SUM(amount_paid)).
    3. Strictly backward-looking 24h/72h windows (INTERVAL 1 SECOND PRECEDING).
    """
    t_path = str(TRANS_PARQUET).replace("\\", "/")
    a_path = str(ACCTS_PARQUET).replace("\\", "/")

    con.execute(f"""
    CREATE OR REPLACE TEMPORARY TABLE feat_dedup AS
    WITH parsed_accounts AS (
        SELECT
            "Account Number" as account_number,
            MAX(CASE
                WHEN "Entity Name" LIKE 'Corporation%' THEN 1
                WHEN "Entity Name" LIKE 'Partnership%' THEN 2
                WHEN "Entity Name" LIKE 'Sole Proprietorship%' THEN 3
                ELSE 0
            END) as entity_code
        FROM '{a_path}'
        GROUP BY "Account Number"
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
            COUNT(*) OVER (
                PARTITION BY from_account ORDER BY timestamp
                RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
            ) as sender_tx_count_24h,
            COALESCE(SUM(amount_paid) OVER (
                PARTITION BY from_account ORDER BY timestamp
                RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
            ), 0.0) as sender_vol_sum_24h,
            COUNT(*) OVER (
                PARTITION BY to_account ORDER BY timestamp
                RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
            ) as receiver_tx_count_24h,
            COALESCE(SUM(amount_paid) OVER (
                PARTITION BY to_account ORDER BY timestamp
                RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
            ), 0.0) as receiver_vol_sum_24h,
            COUNT(*) OVER (
                PARTITION BY from_account ORDER BY timestamp
                RANGE BETWEEN INTERVAL 72 HOUR PRECEDING AND INTERVAL 1 SECOND PRECEDING
            ) as sender_tx_count_72h,
            COALESCE(AVG(amount_paid) OVER (
                PARTITION BY from_account ORDER BY timestamp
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
    return "feat_dedup"


def sample_exact_train(con: duckdb.DuckDBPyConnection, tbl: str, clean_ratio: int, seed: int = 42):
    """Materializes filtered clean training rows first so USING SAMPLE returns exact clean_count."""
    cols_str = ", ".join(FEATURE_COLUMNS)
    pos = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp < '2022-09-08' AND is_laundering = 1"
    ).fetchall()
    n_pos = len(pos)
    target_clean = n_pos * clean_ratio

    con.execute(
        f"CREATE OR REPLACE TEMPORARY TABLE train_clean_exact AS "
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp < '2022-09-08' AND is_laundering = 0"
    )
    neg = con.execute(
        f"SELECT * FROM train_clean_exact USING SAMPLE {target_clean} (reservoir, {seed})"
    ).fetchall()

    arr = np.array(pos + neg, dtype=np.float32)
    rng = np.random.default_rng(seed)
    rng.shuffle(arr)
    return arr[:, :-1], arr[:, -1].astype(np.int32), n_pos, len(neg)


def eval_scores(y_true: np.ndarray, y_scores: np.ndarray, threshold: float):
    y_pred = (y_scores >= threshold).astype(int)
    tn, fp, fn, tp = [int(x) for x in confusion_matrix(y_true, y_pred).ravel()]
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))
    acc = float(accuracy_score(y_true, y_pred))
    pr_auc = float(average_precision_score(y_true, y_scores))
    roc_auc = float(roc_auc_score(y_true, y_scores))
    fp_tp = round(fp / tp, 2) if tp > 0 else None

    order = np.argsort(-y_scores)
    y_sorted = y_true[order]
    p100 = float(y_sorted[:100].mean())
    p500 = float(y_sorted[:500].mean())

    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(acc, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
        "pr_auc": round(pr_auc, 4),
        "roc_auc": round(roc_auc, 4),
        "brier_score": round(float(brier_score_loss(y_true, y_scores)), 6),
        "alert_volume": int(tp + fp),
        "fp_to_tp_ratio": fp_tp,
        "precision_at_100": round(p100, 4),
        "precision_at_500": round(p500, 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "score_percentiles": {
            "p50": round(float(np.percentile(y_scores, 50)), 4),
            "p90": round(float(np.percentile(y_scores, 90)), 4),
            "p95": round(float(np.percentile(y_scores, 95)), 4),
            "p99": round(float(np.percentile(y_scores, 99)), 4),
        },
    }


def select_validation_thresholds(y_val: np.ndarray, val_scores: np.ndarray):
    prec_v, rec_v, thresh_v = precision_recall_curve(y_val, val_scores)
    f1_v = 2 * (prec_v * rec_v) / np.maximum(prec_v + rec_v, 1e-9)

    f1_opt_idx = int(np.argmax(f1_v[:-1]))
    th_f1_opt = float(thresh_v[f1_opt_idx])

    rec75_idx = np.where(rec_v[:-1] >= 0.75)[0]
    th_rec75 = float(thresh_v[rec75_idx[np.argmax(f1_v[rec75_idx])]]) if len(rec75_idx) > 0 else th_f1_opt

    # High-precision operating point (Val precision >= 0.12 if achievable, else max precision with rec >= 0.05)
    hp_idx = np.where((prec_v[:-1] >= 0.12) & (rec_v[:-1] >= 0.05))[0]
    if len(hp_idx) > 0:
        th_high_prec = float(thresh_v[hp_idx[np.argmax(rec_v[hp_idx])]])
    else:
        r05 = np.where(rec_v[:-1] >= 0.05)[0]
        th_high_prec = float(thresh_v[r05[np.argmax(prec_v[r05])]]) if len(r05) > 0 else th_f1_opt

    return {
        "val_f1_opt": round(th_f1_opt, 4),
        "val_rec75": round(th_rec75, 4),
        "val_high_prec": round(th_high_prec, 4),
    }


def bench_latency(predict_fn, x_row):
    for _ in range(5):
        _ = predict_fn(x_row)
    lats = []
    for _ in range(50):
        t0 = time.perf_counter()
        _ = predict_fn(x_row)
        lats.append((time.perf_counter() - t0) * 1000.0)
    return {
        "single_tx_median_ms": round(float(np.median(lats)), 4),
        "single_tx_p95_ms": round(float(np.percentile(lats, 95)), 4),
    }


def run_experiment_config(
    exp_id: str,
    desc: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    rf_class_weight,
    lr_class_weight,
    lgb_params: dict,
):
    print(f"\n>>> Running {exp_id}: {desc} (Train={len(y_train):,}, Pos={int(y_train.sum()):,})")
    t_start = time.time()

    # 1. RF
    t0 = time.time()
    rf = RandomForestClassifier(
        n_estimators=150,
        max_depth=14,
        min_samples_leaf=4,
        class_weight=rf_class_weight,
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X_train, y_train)
    rf_time = time.time() - t0

    # 2. LightGBM
    t0 = time.time()
    lgb_clf = lgb.LGBMClassifier(**lgb_params)
    lgb_clf.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        eval_metric="average_precision",
        callbacks=[lgb.early_stopping(stopping_rounds=30, verbose=False)],
    )
    lgb_time = time.time() - t0

    # 3. Logistic Regression
    t0 = time.time()
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_train)
    lr = LogisticRegression(
        C=1.0,
        class_weight=lr_class_weight,
        max_iter=1000,
        random_state=42,
        solver="lbfgs",
    )
    lr.fit(X_tr_s, y_train)
    lr_time = time.time() - t0

    # Save temporary experimental artifacts for size measurement
    exp_dir = EXP_MODELS_DIR / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    rf_p = exp_dir / "rf.joblib"
    lgb_p = exp_dir / "lgb.joblib"
    lr_p = exp_dir / "lr.joblib"
    joblib.dump(rf, rf_p)
    joblib.dump(lgb_clf, lgb_p)
    joblib.dump({"scaler": scaler, "model": lr}, lr_p)
    total_size_mb = round((rf_p.stat().st_size + lgb_p.stat().st_size + lr_p.stat().st_size) / (1024 * 1024), 2)

    # Validation predictions (threshold selection ONLY on validation)
    rf_val = rf.predict_proba(X_val)[:, 1]
    lgb_val = lgb_clf.predict_proba(X_val)[:, 1]
    lr_val = lr.predict_proba(scaler.transform(X_val))[:, 1]
    trio_val = 0.65 * rf_val + 0.30 * lgb_val + 0.05 * lr_val

    val_ths = select_validation_thresholds(y_val, trio_val)

    # Held-out Test predictions (evaluated once using frozen validation thresholds)
    rf_test = rf.predict_proba(X_test)[:, 1]
    lgb_test = lgb_clf.predict_proba(X_test)[:, 1]
    lr_test = lr.predict_proba(scaler.transform(X_test))[:, 1]
    trio_test = 0.65 * rf_test + 0.30 * lgb_test + 0.05 * lr_test

    lat = bench_latency(
        lambda x: 0.65 * rf.predict_proba(x)[:, 1] + 0.30 * lgb_clf.predict_proba(x)[:, 1] + 0.05 * lr.predict_proba(scaler.transform(x))[:, 1],
        X_test[:1],
    )

    res = {
        "experiment_id": exp_id,
        "description": desc,
        "train_rows": int(len(y_train)),
        "train_illicit": int(y_train.sum()),
        "train_clean": int((y_train == 0).sum()),
        "train_pos_rate": round(float(y_train.mean()), 6),
        "lgb_best_iteration": int(lgb_clf.best_iteration_),
        "train_time_seconds": round(time.time() - t_start, 2),
        "component_train_times_s": {"rf": round(rf_time, 2), "lgb": round(lgb_time, 2), "lr": round(lr_time, 2)},
        "artifact_size_mb": total_size_mb,
        "latency": lat,
        "validation_thresholds": val_ths,
        "validation_pr_auc": round(float(average_precision_score(y_val, trio_val)), 4),
        "test_individual_pr_auc": {
            "random_forest": round(float(average_precision_score(y_test, rf_test)), 4),
            "lightgbm": round(float(average_precision_score(y_test, lgb_test)), 4),
            "logistic_regression": round(float(average_precision_score(y_test, lr_test)), 4),
        },
        "test_at_val_f1_opt": eval_scores(y_test, trio_test, val_ths["val_f1_opt"]),
        "test_at_val_rec75": eval_scores(y_test, trio_test, val_ths["val_rec75"]),
        "test_at_val_high_prec": eval_scores(y_test, trio_test, val_ths["val_high_prec"]),
    }
    print(
        f"    -> PR-AUC={res['test_at_val_f1_opt']['pr_auc']} | "
        f"F1-Opt(th={val_ths['val_f1_opt']}): P={res['test_at_val_f1_opt']['precision']*100:.2f}%, "
        f"R={res['test_at_val_f1_opt']['recall']*100:.2f}%, FP/TP={res['test_at_val_f1_opt']['fp_to_tp_ratio']} | "
        f"P@100={res['test_at_val_f1_opt']['precision_at_100']:.2f}"
    )
    return res


def main():
    print("=" * 80)
    print("  TRACEX SENTINEL 2.0 — PHASE 1.5 ML VALIDATION & IMBALANCE EXPERIMENTS")
    print("=" * 80)

    con = duckdb.connect()
    tbl = build_deduplicated_feature_table(con)
    cols_str = ", ".join(FEATURE_COLUMNS)

    # Extract deduplicated natural-prevalence Validation and Test splits
    val_rows = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-08' AND timestamp < '2022-09-10'"
    ).fetchall()
    val_arr = np.array(val_rows, dtype=np.float32)
    X_val, y_val = val_arr[:, :-1], val_arr[:, -1].astype(np.int32)

    test_rows = con.execute(
        f"SELECT {cols_str}, is_laundering FROM {tbl} WHERE timestamp >= '2022-09-10'"
    ).fetchall()
    test_arr = np.array(test_rows, dtype=np.float32)
    X_test, y_test = test_arr[:, :-1], test_arr[:, -1].astype(np.int32)

    # Raw train stats
    raw_train_stats = con.execute(
        f"SELECT COUNT(*), SUM(is_laundering) FROM {tbl} WHERE timestamp < '2022-09-08'"
    ).fetchone()

    print(f"Deduplicated Raw Train (< 2022-09-08): {raw_train_stats[0]:,} ({int(raw_train_stats[1]):,} illicit, {int(raw_train_stats[1])/raw_train_stats[0]*100:.4f}%)")
    print(f"Deduplicated Val (2022-09-08..10):     {len(y_val):,} ({int(y_val.sum()):,} illicit, {y_val.mean()*100:.4f}%)")
    print(f"Deduplicated Test (>= 2022-09-10):     {len(y_test):,} ({int(y_test.sum()):,} illicit, {y_test.mean()*100:.4f}%)")

    # Exp A: Reproduce active v3 artifacts on deduplicated Val & Test (without retraining)
    rf_v3 = RandomForestAMLClassifier.load(MODELS_DIR / "random_forest_aml_v3.joblib")
    lgb_v3 = LightGBMAMLClassifier.load(MODELS_DIR / "lightgbm_aml_v3.joblib")
    lr_v3 = WeightedLogisticBaseline.load(MODELS_DIR / "logistic_baseline_v3.joblib")

    trio_val_a = 0.65 * rf_v3.predict_proba(X_val) + 0.30 * lgb_v3.predict_proba(X_val) + 0.05 * lr_v3.predict_proba(X_val)
    trio_test_a = 0.65 * rf_v3.predict_proba(X_test) + 0.30 * lgb_v3.predict_proba(X_test) + 0.05 * lr_v3.predict_proba(X_test)
    lat_a = bench_latency(
        lambda x: 0.65 * rf_v3.predict_proba(x) + 0.30 * lgb_v3.predict_proba(x) + 0.05 * lr_v3.predict_proba(x),
        X_test[:1],
    )
    exp_a = {
        "experiment_id": "EXP_A_ACTIVE_V3_BASELINE",
        "description": "Active v3 artifacts (14.6:1 DuckDB sample + RF/LR balanced weights) on deduplicated Test",
        "train_rows": 47277,
        "train_illicit": 3027,
        "train_clean": 44250,
        "validation_pr_auc": round(float(average_precision_score(y_val, trio_val_a)), 4),
        "latency": lat_a,
        "test_at_08051": eval_scores(y_test, trio_test_a, 0.8051),
        "test_at_04647": eval_scores(y_test, trio_test_a, 0.4647),
    }
    print(f"\n>>> EXP_A (Active v3 on dedup test): PR-AUC={exp_a['test_at_08051']['pr_auc']}, @0.8051 P={exp_a['test_at_08051']['precision']*100:.2f}%, R={exp_a['test_at_08051']['recall']*100:.2f}%")

    # Extract exact 20:1 (60,540 clean) and 50:1 (151,350 clean)
    X_tr_20, y_tr_20, _, _ = sample_exact_train(con, tbl, clean_ratio=20, seed=42)
    X_tr_50, y_tr_50, _, _ = sample_exact_train(con, tbl, clean_ratio=50, seed=42)

    base_lgb = {
        "objective": "binary",
        "boosting_type": "gbdt",
        "n_estimators": 300,
        "learning_rate": 0.03,
        "num_leaves": 31,
        "min_child_samples": 30,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "scale_pos_weight": 1.0,
        "random_state": 42,
        "verbosity": -1,
        "n_jobs": 4,
    }

    experiments = [exp_a]
    experiments.append(run_experiment_config(
        "EXP_B_EXACT20_DOUBLE_WEIGHT",
        "Exact 20:1 (60,540 clean) + deduplicated join + RF balanced_subsample & LR balanced",
        X_tr_20, y_tr_20, X_val, y_val, X_test, y_test,
        rf_class_weight="balanced_subsample",
        lr_class_weight="balanced",
        lgb_params=base_lgb,
    ))
    experiments.append(run_experiment_config(
        "EXP_C1_EXACT20_NO_DOUBLE_WEIGHT",
        "Exact 20:1 (60,540 clean) + NO double class weighting (RF=None, LR=None, LGB spw=1.0)",
        X_tr_20, y_tr_20, X_val, y_val, X_test, y_test,
        rf_class_weight=None,
        lr_class_weight=None,
        lgb_params=base_lgb,
    ))
    experiments.append(run_experiment_config(
        "EXP_C2_EXACT50_NO_DOUBLE_WEIGHT",
        "Exact 50:1 (151,350 clean) + NO double class weighting (RF=None, LR=None, LGB spw=1.0)",
        X_tr_50, y_tr_50, X_val, y_val, X_test, y_test,
        rf_class_weight=None,
        lr_class_weight=None,
        lgb_params=base_lgb,
    ))
    experiments.append(run_experiment_config(
        "EXP_D1_EXACT50_BALANCED_WEIGHT",
        "Exact 50:1 (151,350 clean) + RF balanced_subsample & LR balanced",
        X_tr_50, y_tr_50, X_val, y_val, X_test, y_test,
        rf_class_weight="balanced_subsample",
        lr_class_weight="balanced",
        lgb_params=base_lgb,
    ))
    experiments.append(run_experiment_config(
        "EXP_E1_EXACT20_LGB_REG_SPW5",
        "Exact 20:1 (60,540 clean) + RF=None, LR=None + LightGBM reg(alpha=1,lambda=1,mcs=50,spw=5)",
        X_tr_20, y_tr_20, X_val, y_val, X_test, y_test,
        rf_class_weight=None,
        lr_class_weight=None,
        lgb_params={**base_lgb, "scale_pos_weight": 5.0, "min_child_samples": 50, "reg_alpha": 1.0, "reg_lambda": 1.0},
    ))

    out = {
        "partitions_deduplicated": {
            "raw_train": {"rows": int(raw_train_stats[0]), "illicit": int(raw_train_stats[1]), "prevalence": round(float(raw_train_stats[1] / raw_train_stats[0]), 6)},
            "validation": {"rows": int(len(y_val)), "illicit": int(y_val.sum()), "clean": int((y_val == 0).sum()), "prevalence": round(float(y_val.mean()), 6)},
            "test": {"rows": int(len(y_test)), "illicit": int(y_test.sum()), "clean": int((y_test == 0).sum()), "prevalence": round(float(y_test.mean()), 6)},
        },
        "experiments": experiments,
    }

    METRICS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = METRICS_DIR / "phase1_5_validation_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"\nSaved Phase 1.5 validation results to: {out_path}")


if __name__ == "__main__":
    main()
