import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatCurrency(amount: number | string): string {
  const num = typeof amount === 'string' ? parseFloat(amount) : amount
  if (isNaN(num)) return 'N/A'
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 }).format(num)
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat('en-US').format(n)
}

export function formatTimestamp(ts: string | null | undefined): string {
  if (!ts) return 'N/A'
  try {
    const d = new Date(ts)
    if (isNaN(d.getTime())) return 'Invalid date'
    return d.toLocaleString('en-GB', {
      timeZone: 'UTC', year: 'numeric', month: 'short', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
    }) + ' UTC'
  } catch { return 'Invalid date' }
}

export function getRiskBadgeClass(category: string): string {
  switch (category?.toUpperCase()) {
    case 'CRITICAL': return 'badge-critical'
    case 'HIGH': return 'badge-high'
    case 'MEDIUM': return 'badge-medium'
    default: return 'badge-low'
  }
}

export function getStatusBadgeClass(status: string): string {
  switch (status?.toUpperCase()) {
    case 'ESCALATED': return 'badge-escalated'
    case 'REVIEWED': return 'badge-reviewed'
    case 'DISMISSED': return 'badge-dismissed'
    default: return 'badge-pending'
  }
}

export function getRiskColor(category: string): string {
  switch (category?.toUpperCase()) {
    case 'CRITICAL': return '#DC2626'
    case 'HIGH': return '#EA580C'
    case 'MEDIUM': return '#D97706'
    case 'LOW': return '#059669'
    default: return '#64748B'
  }
}

export function getStatusColor(status: string): string {
  switch (status?.toUpperCase()) {
    case 'PENDING': return '#D97706'
    case 'ESCALATED': return '#DC2626'
    case 'REVIEWED': return '#0F766E'
    case 'DISMISSED': return '#64748B'
    default: return '#64748B'
  }
}

/**
 * Single source of truth for active Clean Supervised Trio v4 (EXP_C2)
 * configuration and held-out test metrics (artifacts/metrics/phase1_5_validation_results.json).
 * Note: Risk Index is an uncalibrated priority ranking index, not a calibrated fraud probability.
 */
export const CLEAN_TRIO_METADATA = {
  modelVersion: 'clean_supervised_trio_v4',
  alertThreshold: 0.3468,
  surveillanceThreshold: 0.0888,
  mediumThreshold: 0.0444,
  f1OptimalReferenceThreshold: 0.3222,
  validationSurveillanceAlertVolume: 37954,
  validationTotalSamples: 1137240,
  heldOutTest: {
    totalSamples: 209433,
    illicitSamples: 1097,
    prAuc: '0.3138',
    rocAuc: '0.9828',
    priorityPrecision: '16.88%',
    priorityRecall: '67.91%',
    priorityF1: '0.2704',
    priorityFpTp: '4.92',
    priorityAlertVolume: 4414,
    surveillancePrecision: '6.72%',
    surveillanceRecall: '96.35%',
    surveillanceF1: '0.1256',
    surveillanceFpTp: '13.89',
    surveillanceAlertVolume: 15736,
    f1OptimalAccuracy: '97.84%',
    f1OptimalPrecision: '15.79%',
    f1OptimalRecall: '72.29%',
    f1OptimalF1: '0.2592',
    f1OptimalFpTp: '5.33',
  },
  activeModels: [
    {
      name: 'Random Forest Classifier (v4)',
      artifact: 'random_forest_aml_v4.joblib',
      weight: 0.65,
      role: 'Primary Bagging Anchor',
      type: 'Supervised (Bagging, class_weight=None)',
      trees: 150,
      prAuc: '0.3086',
      rocAuc: '0.9800',
    },
    {
      name: 'LightGBM v4 (EXP_C2)',
      artifact: 'lightgbm_aml_v4.joblib',
      weight: 0.30,
      role: 'High-Recall Boosting',
      type: 'Supervised (Boosting, spw=1.0)',
      trees: 160,
      prAuc: '0.2813',
      rocAuc: '0.9815',
    },
    {
      name: 'Logistic Regression (v4)',
      artifact: 'logistic_baseline_v4.joblib',
      weight: 0.05,
      role: 'Linear Stability Anchor',
      type: 'Supervised (Linear, class_weight=None)',
      trees: null as number | null,
      prAuc: '0.0748',
      rocAuc: '0.9520',
    },
  ],
} as const

/**
 * Derives a risk category from a raw composite risk score (0.0 – 1.0)
 * using the validated Clean Supervised Trio v4 threshold policy:
 *   CRITICAL  : score >= 0.3468  (Priority High-Precision Alert)
 *   HIGH      : score >= 0.0888  (Surveillance High-Recall)
 *   MEDIUM    : score >= 0.0444
 *   LOW       : score <  0.0444
 *
 * This provides a defensive client-side re-derivation to ensure displayed
 * severity always matches the score, even for legacy DB records seeded
 * before the current threshold policy was implemented.
 */
export function deriveRiskCategory(score: number): 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' {
  if (score >= CLEAN_TRIO_METADATA.alertThreshold) return 'CRITICAL'
  if (score >= CLEAN_TRIO_METADATA.surveillanceThreshold) return 'HIGH'
  if (score >= CLEAN_TRIO_METADATA.mediumThreshold) return 'MEDIUM'
  return 'LOW'
}
