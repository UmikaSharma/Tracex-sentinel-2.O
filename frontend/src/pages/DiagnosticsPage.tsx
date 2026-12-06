import React from 'react'
import { Server, Database, ShieldAlert, Cpu, CheckCircle2, XCircle, ShieldCheck, History, Activity, AlertTriangle } from 'lucide-react'
import { useHealth, useSecurityAuditLogs } from '@/api/queries'
import { Card } from '@/components/ui/Card'
import { formatTimestamp, CLEAN_TRIO_METADATA } from '@/lib/utils'

export const DiagnosticsPage: React.FC = () => {
  const { data: health } = useHealth()
  const { data: auditLogs = [], isLoading: logsLoading } = useSecurityAuditLogs(0, 50)

  const activeModels = CLEAN_TRIO_METADATA.activeModels
  const { heldOutTest } = CLEAN_TRIO_METADATA

  // Held-out test benchmark comparison (v4 active models + historical v1/v2/v3 artifacts)
  const benchmarkFleet = [
    { model: 'Random Forest Classifier (v4 / EXP_C2)', type: 'Supervised (Bagging, 150 trees)', prAuc: '0.3086', rocAuc: '0.9800', recall: '—', precision: '—', f1: '—', fpBurden: '—', latency: '—', active: true },
    { model: 'LightGBM v4 (EXP_C2)', type: 'Supervised (Boosting, 160 trees)', prAuc: '0.2813', rocAuc: '0.9815', recall: '—', precision: '—', f1: '—', fpBurden: '—', latency: '—', active: true },
    { model: 'Logistic Regression (v4 / EXP_C2)', type: 'Supervised (Linear, class_weight=None)', prAuc: '0.0748', rocAuc: '0.9520', recall: '—', precision: '—', f1: '—', fpBurden: '—', latency: '—', active: true },
    { model: 'LightGBM v3 (Historical)', type: 'Supervised (Boosting, 175 trees)', prAuc: '0.2925', rocAuc: '0.9818', recall: '39.38%', precision: '30.97%', f1: '0.3467', fpBurden: '2.23', latency: '0.44 ms', active: false },
    { model: 'Random Forest Classifier (v3 Historical)', type: 'Supervised (Bagging, 150 trees)', prAuc: '0.2258', rocAuc: '0.9787', recall: '77.85%', precision: '11.64%', f1: '0.2025', fpBurden: '7.59', latency: '29.16 ms', active: false },
    { model: 'Weighted Logistic Regression (v3 Historical)', type: 'Supervised (Linear)', prAuc: '0.0380', rocAuc: '0.9344', recall: '83.59%', precision: '4.74%', f1: '0.0897', fpBurden: '20.09', latency: '0.19 ms', active: false },
    { model: 'Random Forest Classifier (v2 Baseline)', type: 'Supervised (Bagging)', prAuc: '0.3801', rocAuc: '0.9816', recall: '74.57%', precision: '13.50%', f1: '0.2286', fpBurden: '6.41', latency: '1.20 ms', active: false },
    { model: 'Stacking Classifier (Legacy)', type: 'Ensemble (5-Fold OOF)', prAuc: '0.3785', rocAuc: '0.9816', recall: '77.76%', precision: '12.84%', f1: '0.2205', fpBurden: '6.79', latency: '2.19 ms', active: false },
    { model: 'Calibrated Ensemble (Legacy)', type: 'Ensemble (Platt)', prAuc: '0.3746', rocAuc: '0.9823', recall: '84.78%', precision: '11.34%', f1: '0.2000', fpBurden: '7.82', latency: '2.47 ms', active: false },
    { model: 'Soft Voting Ensemble (Legacy)', type: 'Ensemble (Simplex)', prAuc: '0.3683', rocAuc: '0.9822', recall: '86.05%', precision: '11.01%', f1: '0.1953', fpBurden: '8.08', latency: '2.19 ms', active: false },
    { model: 'LightGBM v2 (Legacy)', type: 'Supervised (Boosting, 117 trees)', prAuc: '0.3072', rocAuc: '0.9822', recall: '97.36%', precision: '5.49%', f1: '0.1040', fpBurden: '17.20', latency: '0.55 ms', active: false },
    { model: 'XGBoost Classifier (Legacy)', type: 'Supervised (Boosting)', prAuc: '0.2512', rocAuc: '0.9810', recall: '88.88%', precision: '10.29%', f1: '0.1845', fpBurden: '8.71', latency: '0.86 ms', active: false },
    { model: 'LightGBM v1 (Defective — 1 Tree)', type: 'Supervised (Deprecated)', prAuc: '0.0738', rocAuc: '0.9602', recall: '80.67%', precision: '7.66%', f1: '0.1398', fpBurden: '12.06', latency: '0.09 ms', active: false },
    { model: 'CatBoost Classifier (Legacy)', type: 'Supervised (Boosting)', prAuc: '0.0684', rocAuc: '0.9603', recall: '82.50%', precision: '7.25%', f1: '0.1332', fpBurden: '12.80', latency: '0.06 ms', active: false },
    { model: 'Weighted Logistic Regression (v2 Baseline)', type: 'Supervised (Linear)', prAuc: '0.0546', rocAuc: '0.9503', recall: '77.94%', precision: '6.35%', f1: '0.1174', fpBurden: '14.75', latency: '0.08 ms', active: false },
    { model: 'Isolation Forest', type: 'Offline Diagnostic Only', prAuc: '0.0038', rocAuc: '0.3781', recall: '13.04%', precision: '0.25%', f1: '0.0049', fpBurden: '396.8', latency: '22.65 ms', active: false },
  ]

  return (
    <div className="space-y-6">
      {/* Warning Callout */}
      <div className="p-4 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-center gap-3 shadow-2xs">
        <ShieldAlert className="w-5 h-5 text-amber-700 shrink-0" />
        <div>
          <strong className="block font-bold text-amber-950">🔒 Restricted Administrative & Governance Console</strong>
          This view contains machine learning diagnostics and infrastructure health telemetry. It is strictly segregated from analyst workflows to adhere to model risk governance standards.
        </div>
      </div>

      {/* System Health Status */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4 flex items-center gap-2">
          <Server className="w-3.5 h-3.5 text-teal-700" />
          <span>1. Infrastructure & Service Telemetry</span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs font-semibold text-slate-500 uppercase">FastAPI Backend Gateway</div>
            <div className="flex items-center gap-2 mt-2">
              {health?.online ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              ) : (
                <XCircle className="w-4 h-4 text-rose-600" />
              )}
              <span className="text-sm font-bold text-slate-900">
                {health?.online ? 'OPERATIONAL' : 'UNREACHABLE'}
              </span>
            </div>
            <div className="text-2xs text-slate-500 font-mono mt-1">
              Version: {health?.version || '2.0.0'} • Port 8000
            </div>
          </div>

          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs font-semibold text-slate-500 uppercase">PostgreSQL Database Connection</div>
            <div className="flex items-center gap-2 mt-2">
              {health?.dbStatus === 'connected' ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              ) : (
                <XCircle className="w-4 h-4 text-rose-600" />
              )}
              <span className="text-sm font-bold text-slate-900">
                {health?.dbStatus === 'connected' ? 'CONNECTED' : 'DISCONNECTED'}
              </span>
            </div>
            <div className="text-2xs text-slate-500 font-mono mt-1">
              DB: tracex_sentinel • Port 5432
            </div>
          </div>

          <div className="p-4 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs font-semibold text-slate-500 uppercase">Live Scoring Models Active</div>
            <div className="flex items-center gap-2 mt-2">
              <Cpu className="w-4 h-4 text-teal-700" />
              <span className="text-sm font-bold text-slate-900 font-mono">
                3 Active Models
              </span>
            </div>
            <div className="text-2xs text-slate-500 font-mono mt-1">
              {CLEAN_TRIO_METADATA.modelVersion} • Weighted Trio
            </div>
          </div>
        </div>
      </Card>

      {/* Section 2: Active Clean Supervised Trio */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-3.5 h-3.5 text-teal-700" />
            <span>2. Live Scoring Pipeline — Clean Supervised Trio ({CLEAN_TRIO_METADATA.modelVersion})</span>
          </div>
          <span className="font-mono text-2xs text-teal-700 font-semibold">
            Held-Out Test: N={heldOutTest.totalSamples.toLocaleString()} (P={heldOutTest.illicitSamples.toLocaleString()})
          </span>
        </div>

        <p className="text-xs text-slate-600 mb-4 leading-relaxed">
          These three models constitute the active production scoring pipeline. Each transaction is scored by all three models independently, and their outputs are combined using the fixed weighted formula below to produce the <strong className="text-slate-800">TraceX AML Risk Index (0–100)</strong>.
        </p>

        {/* Scoring Formula */}
        <div className="p-4 rounded-lg bg-teal-50 border border-teal-200 mb-5">
          <div className="text-2xs font-bold text-teal-800 uppercase tracking-wider mb-2">Combined Scoring Formula</div>
          <div className="font-mono text-sm text-teal-900 font-bold">
            Risk Index = (0.65 × RF_v4 + 0.30 × LGB_v4 + 0.05 × LR_v4) × 100
          </div>
          <div className="text-2xs text-teal-700 mt-2 space-y-0.5">
            <div>Priority Threshold (τ<sub>alert</sub>): <strong className="font-mono">≥ {(CLEAN_TRIO_METADATA.alertThreshold * 100).toFixed(2)} ({CLEAN_TRIO_METADATA.alertThreshold})</strong> → Priority Case Escalation</div>
            <div>Surveillance Threshold (τ<sub>surv</sub>): <strong className="font-mono">≥ {(CLEAN_TRIO_METADATA.surveillanceThreshold * 100).toFixed(2)} ({CLEAN_TRIO_METADATA.surveillanceThreshold})</strong> → High-Recall Behavioral Monitoring (Validation Alert Vol: ~{CLEAN_TRIO_METADATA.validationSurveillanceAlertVolume.toLocaleString()} / {CLEAN_TRIO_METADATA.validationTotalSamples.toLocaleString()})</div>
            <div className="italic pt-1">* Score is an uncalibrated risk-ranking index, not a calibrated fraud probability.</div>
          </div>
        </div>

        {/* Active Model Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {activeModels.map((m) => (
            <div key={m.artifact} className="p-4 rounded-lg bg-white border border-slate-200 shadow-2xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-2xs font-bold text-teal-800 uppercase">{m.role}</span>
                <span className="text-2xs font-mono font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">
                  ACTIVE
                </span>
              </div>
              <div className="text-sm font-bold text-slate-900">{m.name}</div>
              <div className="text-2xs text-slate-500 font-mono">{m.type}</div>
              <div className="border-t border-slate-100 pt-2 mt-2 space-y-1">
                <div className="flex justify-between text-2xs">
                  <span className="text-slate-500">Weight</span>
                  <span className="font-mono font-bold text-slate-900">{(m.weight * 100).toFixed(0)}%</span>
                </div>
                {m.trees !== null && (
                  <div className="flex justify-between text-2xs">
                    <span className="text-slate-500">Trees</span>
                    <span className="font-mono font-semibold text-slate-800">{m.trees}</span>
                  </div>
                )}
                <div className="flex justify-between text-2xs">
                  <span className="text-slate-500">Test PR-AUC</span>
                  <span className="font-mono font-semibold text-teal-700">{m.prAuc}</span>
                </div>
                <div className="flex justify-between text-2xs">
                  <span className="text-slate-500">Test ROC-AUC</span>
                  <span className="font-mono text-slate-700">{m.rocAuc}</span>
                </div>
                <div className="flex justify-between text-2xs">
                  <span className="text-slate-500">Artifact</span>
                  <span className="font-mono text-slate-500 truncate ml-2">{m.artifact}</span>
                </div>
              </div>
              {/* Weight bar */}
              <div className="w-full bg-slate-100 rounded-full h-1.5 mt-1">
                <div
                  className="bg-teal-600 h-1.5 rounded-full transition-all"
                  style={{ width: `${m.weight * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>

        {/* Combined Trio Held-Out Test Performance (Priority vs Surveillance vs F1-Optimal Reference) */}
        <div className="mt-5 p-4 rounded-lg bg-slate-50 border border-slate-200 space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider">
              Combined Clean Supervised Trio v4 (EXP_C2) — Held-Out Test Benchmark (N=209,433, P=1,097)
            </div>
            <div className="text-2xs font-mono text-slate-600">
              PR-AUC: <strong className="text-teal-700">{heldOutTest.prAuc}</strong> • ROC-AUC: <strong className="text-slate-800">{heldOutTest.rocAuc}</strong>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-3 rounded bg-white border border-slate-200">
              <div className="text-2xs font-bold text-rose-800 uppercase mb-2">
                Active Priority (τ ≥ {CLEAN_TRIO_METADATA.alertThreshold} • {heldOutTest.priorityAlertVolume.toLocaleString()} Test Alerts)
              </div>
              <div className="grid grid-cols-4 gap-2">
                <div>
                  <div className="text-2xs text-slate-500">Precision</div>
                  <div className="text-sm font-mono font-bold text-slate-800">{heldOutTest.priorityPrecision}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">Recall</div>
                  <div className="text-sm font-mono font-bold text-emerald-700">{heldOutTest.priorityRecall}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">F1-Score</div>
                  <div className="text-sm font-mono font-bold text-slate-700">{heldOutTest.priorityF1}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">FP / TP</div>
                  <div className="text-sm font-mono font-bold text-amber-700">{heldOutTest.priorityFpTp}</div>
                </div>
              </div>
            </div>

            <div className="p-3 rounded bg-white border border-slate-200">
              <div className="text-2xs font-bold text-amber-800 uppercase mb-2">
                Active Surveillance (τ ≥ {CLEAN_TRIO_METADATA.surveillanceThreshold} • {heldOutTest.surveillanceAlertVolume.toLocaleString()} Test Alerts)
              </div>
              <div className="grid grid-cols-4 gap-2">
                <div>
                  <div className="text-2xs text-slate-500">Precision</div>
                  <div className="text-sm font-mono font-bold text-slate-800">{heldOutTest.surveillancePrecision}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">Recall</div>
                  <div className="text-sm font-mono font-bold text-emerald-700">{heldOutTest.surveillanceRecall}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">F1-Score</div>
                  <div className="text-sm font-mono font-bold text-slate-700">{heldOutTest.surveillanceF1}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">FP / TP</div>
                  <div className="text-sm font-mono font-bold text-amber-700">{heldOutTest.surveillanceFpTp}</div>
                </div>
              </div>
            </div>

            <div className="p-3 rounded bg-white border border-slate-200">
              <div className="text-2xs font-bold text-slate-600 uppercase mb-2">
                F1-Optimal Eval Ref (τ ≥ {CLEAN_TRIO_METADATA.f1OptimalReferenceThreshold} • Acc {heldOutTest.f1OptimalAccuracy})
              </div>
              <div className="grid grid-cols-4 gap-2">
                <div>
                  <div className="text-2xs text-slate-500">Precision</div>
                  <div className="text-sm font-mono font-bold text-slate-800">{heldOutTest.f1OptimalPrecision}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">Recall</div>
                  <div className="text-sm font-mono font-bold text-emerald-700">{heldOutTest.f1OptimalRecall}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">F1-Score</div>
                  <div className="text-sm font-mono font-bold text-slate-700">{heldOutTest.f1OptimalF1}</div>
                </div>
                <div>
                  <div className="text-2xs text-slate-500">FP / TP</div>
                  <div className="text-sm font-mono font-bold text-amber-700">{heldOutTest.f1OptimalFpTp}</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </Card>

      {/* Section 3: Isolation Forest — Offline Diagnostic */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4 flex items-center gap-2">
          <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
          <span>3. Isolation Forest — Offline Data-Quality Diagnostic</span>
        </div>

        <div className="p-4 rounded-lg bg-amber-50 border border-amber-200 mb-4">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-2xs font-mono font-bold text-amber-800 bg-amber-100 border border-amber-300 px-1.5 py-0.5 rounded">
              OFFLINE ONLY
            </span>
            <span className="text-2xs font-bold text-amber-900">Not used in live AML alert generation</span>
          </div>
          <p className="text-xs text-amber-800 leading-relaxed">
            The Isolation Forest model (<code className="font-mono text-amber-900">isolation_forest_aml.joblib</code>) is retained strictly as an offline data-quality and distribution-shift diagnostic tool. It does <strong>not</strong> contribute to the live TraceX AML Risk Index, does not trigger compliance alerts, and does not participate in the real-time scoring pipeline. The backend hardcodes <code className="font-mono text-amber-900">is_anomaly=False</code> for all live-scored transactions.
          </p>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs text-slate-500">PR-AUC</div>
            <div className="font-mono font-bold text-slate-700">0.0038</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs text-slate-500">ROC-AUC</div>
            <div className="font-mono font-bold text-slate-700">0.3781</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs text-slate-500">FP / TP Burden</div>
            <div className="font-mono font-bold text-amber-700">396.8 : 1</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
            <div className="text-2xs text-slate-500">Live Scoring Role</div>
            <div className="font-mono font-bold text-amber-700">Disabled</div>
          </div>
        </div>
      </Card>

      {/* Section 4: Historical Model Benchmark Leaderboard */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-2 border-b border-slate-100 mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <History className="w-3.5 h-3.5 text-slate-400" />
            <span>4. Historical Model Benchmark — Not Active in Live Scoring</span>
          </div>
          <span className="font-mono text-teal-700 text-2xs font-semibold">
            N=209,437 Test Records (Illicit P=1,097)
          </span>
        </div>
        <p className="text-xs text-slate-600 mb-4 leading-relaxed">
          Static benchmark leaderboard from Phase 2B/2C model evaluation. These metrics were measured on a strictly chronologically split, natural-prevalence test partition. <strong className="text-slate-800">Only the three models marked "ACTIVE" below are executed in the live scoring pipeline.</strong> All other models are preserved as historical artifacts for audit and governance comparison.
        </p>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 font-semibold">
                <th className="py-2.5 px-3">Detection Architecture</th>
                <th className="py-2.5 px-3">Model Class</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3">PR-AUC</th>
                <th className="py-2.5 px-3">ROC-AUC</th>
                <th className="py-2.5 px-3">Recall</th>
                <th className="py-2.5 px-3">Precision</th>
                <th className="py-2.5 px-3">F1-Score</th>
                <th className="py-2.5 px-3">FP Burden (FP/TP)</th>
                <th className="py-2.5 px-3">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {benchmarkFleet.map((m, idx) => (
                <tr key={idx} className={`hover:bg-slate-50/70 transition-colors ${!m.active ? 'opacity-60' : ''}`}>
                  <td className="py-2.5 px-3 font-semibold text-slate-900">{m.model}</td>
                  <td className="py-2.5 px-3 text-2xs text-slate-500 font-mono">{m.type}</td>
                  <td className="py-2.5 px-3">
                    {m.active ? (
                      <span className="text-2xs font-mono font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-1.5 py-0.5 rounded">ACTIVE</span>
                    ) : m.model === 'Isolation Forest' ? (
                      <span className="text-2xs font-mono font-bold text-amber-700 bg-amber-50 border border-amber-300 px-1.5 py-0.5 rounded">OFFLINE</span>
                    ) : (
                      <span className="text-2xs font-mono font-bold text-slate-400 bg-slate-50 border border-slate-200 px-1.5 py-0.5 rounded">INACTIVE</span>
                    )}
                  </td>
                  <td className="py-2.5 px-3 font-mono font-bold text-teal-700">{m.prAuc}</td>
                  <td className="py-2.5 px-3 font-mono text-slate-700">{m.rocAuc}</td>
                  <td className="py-2.5 px-3 font-mono text-emerald-700 font-semibold">{m.recall}</td>
                  <td className="py-2.5 px-3 font-mono text-slate-800">{m.precision}</td>
                  <td className="py-2.5 px-3 font-mono text-slate-700">{m.f1}</td>
                  <td className="py-2.5 px-3 font-mono text-amber-700 font-semibold">{m.fpBurden}</td>
                  <td className="py-2.5 px-3 text-2xs text-slate-500 font-mono">{m.latency}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Section 5: PostgreSQL Security Audit Trail */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-3.5 h-3.5 text-teal-700" />
            <span>5. PostgreSQL Security & Two-Factor Identity Audit Trail</span>
          </div>
          <span className="font-mono text-2xs text-slate-400">security_audit_logs</span>
        </div>

        <p className="text-xs text-slate-600 mb-3 leading-relaxed">
          Immutable audit log capturing all authentication attempts, two-factor OTP generation events, failed verification attempts, and session revocations.
        </p>

        {logsLoading ? (
          <p className="text-xs text-slate-400 italic py-4">Loading security audit records...</p>
        ) : auditLogs.length === 0 ? (
          <p className="text-xs text-slate-400 italic py-4">No security events logged yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 font-semibold">
                  <th className="py-2.5 px-3">Timestamp (UTC)</th>
                  <th className="py-2.5 px-3">Event Type</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Account / Email</th>
                  <th className="py-2.5 px-3">IP Address</th>
                  <th className="py-2.5 px-3">Event Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {auditLogs.slice(0, 20).map((log) => {
                  const isSuccess = log.status === 'SUCCESS'
                  const isBlocked = log.status === 'BLOCKED'
                  return (
                    <tr key={log.log_id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-2 px-3 font-mono text-slate-600 whitespace-nowrap">
                        {formatTimestamp(log.timestamp)}
                      </td>
                      <td className="py-2 px-3 font-mono font-semibold text-slate-900">
                        {log.event_type}
                      </td>
                      <td className="py-2 px-3">
                        <span
                          className={`text-2xs font-semibold px-2 py-0.5 rounded font-mono ${
                            isSuccess
                              ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                              : isBlocked
                              ? 'bg-rose-50 text-rose-800 border border-rose-200'
                              : 'bg-amber-50 text-amber-800 border border-amber-200'
                          }`}
                        >
                          {log.status}
                        </span>
                      </td>
                      <td className="py-2 px-3 font-mono text-teal-800">
                        {log.email || log.user_id || '—'}
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-500">
                        {log.ip_address || '127.0.0.1'}
                      </td>
                      <td className="py-2 px-3 text-slate-600 truncate max-w-xs">
                        {log.details || '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Governance Notice */}
      <div className="p-4 rounded-lg bg-white border border-slate-200 text-xs text-slate-500 leading-relaxed shadow-2xs">
        <strong className="text-slate-800 font-semibold">Model Risk Management (MRM) Disclosure:</strong> The live scoring pipeline executes the Clean Supervised Trio v4 (Random Forest v4, LightGBM v4, Logistic Regression v4). Benchmark metrics in Sections 2 and 4 are static held-out test partition results (N=209,433 for v4; N=209,437 for historical v1/v2/v3) and serve audit and governance validation purposes only. Risk scores are uncalibrated ranking indices, not calibrated fraud probabilities.
      </div>
    </div>
  )
}
