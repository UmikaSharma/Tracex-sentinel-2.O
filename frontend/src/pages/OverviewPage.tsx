import React from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Clock,
  ShieldAlert,
  ArrowUpRight,
  TrendingUp,
  RefreshCw,
  ServerOff,
  CheckCircle2,
} from 'lucide-react'
import { useTransactions, useAlerts, useHealth } from '@/api/queries'
import { KPICard, Card } from '@/components/ui/Card'
import { RiskBadge, StatusBadge } from '@/components/ui/Badge'
import { CardSkeleton, TableSkeleton } from '@/components/ui/Skeleton'
import { RiskDonutChart } from '@/components/charts/RiskDonutChart'
import { WorkflowBarChart } from '@/components/charts/WorkflowBarChart'
import { ActivityTimelineChart } from '@/components/charts/ActivityTimelineChart'
import { formatTimestamp, formatNumber, formatCurrency, deriveRiskCategory } from '@/lib/utils'

export const OverviewPage: React.FC = () => {
  const { data: health, refetch: refetchHealth, isFetching: healthFetching } = useHealth()
  const {
    data: transactions = [],
    isLoading: txLoading,
    refetch: refetchTx,
    isFetching: txFetching,
  } = useTransactions(0, 100)
  const {
    data: alerts = [],
    isLoading: alertsLoading,
    refetch: refetchAlerts,
    isFetching: alertsFetching,
  } = useAlerts(0, 100)

  const isRefreshing = healthFetching || txFetching || alertsFetching

  const handleRefresh = () => {
    refetchHealth()
    refetchTx()
    refetchAlerts()
  }

  const isOffline = health && !health.online
  const totalTx = transactions.length
  const totalAlerts = alerts.length
  const pendingAlerts = alerts.filter((a) => a.review_status === 'PENDING').length
  const highCriticalAlerts = alerts.filter((a) => {
    const cat = deriveRiskCategory(a.risk_score)
    return cat === 'CRITICAL' || cat === 'HIGH'
  }).length

  // Build transaction lookup map for amounts
  const txAmountMap = new Map<string, number>()
  transactions.forEach((tx) => {
    const amt = typeof tx.amount === 'string' ? parseFloat(tx.amount) : tx.amount
    txAmountMap.set(tx.transaction_id, amt)
  })

  // Risk distribution data (derived from score using validated Clean Trio thresholds)
  const riskCounts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 }
  alerts.forEach((a) => {
    const cat = deriveRiskCategory(a.risk_score)
    if (riskCounts[cat] !== undefined) riskCounts[cat] += 1
  })
  const riskChartData = [
    { name: 'CRITICAL', value: riskCounts.CRITICAL },
    { name: 'HIGH', value: riskCounts.HIGH },
    { name: 'MEDIUM', value: riskCounts.MEDIUM },
    { name: 'LOW', value: riskCounts.LOW },
  ]

  // Workflow distribution data
  const workflowCounts = { PENDING: 0, ESCALATED: 0, REVIEWED: 0, DISMISSED: 0 }
  alerts.forEach((a) => {
    const st = (a.review_status || 'PENDING').toUpperCase() as keyof typeof workflowCounts
    if (workflowCounts[st] !== undefined) workflowCounts[st] += 1
  })
  const workflowChartData = [
    { status: 'PENDING', count: workflowCounts.PENDING },
    { status: 'ESCALATED', count: workflowCounts.ESCALATED },
    { status: 'REVIEWED', count: workflowCounts.REVIEWED },
    { status: 'DISMISSED', count: workflowCounts.DISMISSED },
  ]

  // Top prioritized alerts (sorted by derived severity tier then risk score)
  const priorityAlerts = [...alerts]
    .sort((a, b) => {
      const order = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 }
      const aOrder = order[deriveRiskCategory(a.risk_score)] ?? 4
      const bOrder = order[deriveRiskCategory(b.risk_score)] ?? 4
      if (aOrder !== bOrder) return aOrder - bOrder
      return b.risk_score - a.risk_score
    })
    .slice(0, 6)

  return (
    <div className="space-y-6">
      {/* Executive Command Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between pb-4 border-b border-slate-200 gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">
            Executive AML Command Centre
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Surveillance Interval: <span className="font-semibold text-slate-700">Real-Time Ingestion</span> • Partition: <span className="font-semibold text-slate-700">Production Ledger</span>
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-md bg-white border border-slate-200 text-xs text-slate-600 shadow-2xs">
            <span
              className={`w-2 h-2 rounded-full shrink-0 ${
                health?.online ? 'bg-emerald-500' : 'bg-red-500'
              }`}
            />
            <span className="font-medium text-2xs">
              {health?.online ? 'FastAPI Service Connected' : 'FastAPI Offline'}
            </span>
          </div>

          <button
            onClick={handleRefresh}
            disabled={isRefreshing}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:border-slate-400 transition-colors shadow-2xs disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-slate-500 ${isRefreshing ? 'animate-spin' : ''}`} />
            <span>Refresh Ledger</span>
          </button>
        </div>
      </div>

      {/* Backend Offline Diagnostic Banner */}
      {isOffline && (
        <div className="p-4 rounded-lg bg-red-50 border border-red-200 text-red-900 text-sm shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <ServerOff className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold text-red-800">
                Backend Service Disconnected ({health?.error || 'Port 8000 unreachable'})
              </div>
              <div className="text-xs text-red-700 mt-1">
                The application cannot reach the FastAPI server at <code className="bg-red-100 px-1.5 py-0.5 rounded font-mono">http://localhost:8000</code>. Ensure uvicorn is running:
                <div className="font-mono text-xs bg-red-100/80 px-2 py-1 rounded mt-1.5 text-red-900 select-all inline-block">
                  .\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
                </div>
              </div>
            </div>
          </div>
          <button
            onClick={handleRefresh}
            disabled={isRefreshing}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-white border border-red-300 text-red-700 hover:bg-red-50 text-xs font-semibold shadow-xs shrink-0 self-start sm:self-center transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
            <span>Retry Connection</span>
          </button>
        </div>
      )}

      {/* 4 Primary KPI Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {txLoading || alertsLoading ? (
          <>
            <CardSkeleton />
            <CardSkeleton />
            <CardSkeleton />
            <CardSkeleton />
          </>
        ) : (
          <>
            <KPICard
              title="Monitored Transactions"
              value={formatNumber(totalTx)}
              subtitle="Historical Seeded Ledger (HI-Small)"
              stripeColor="#0F766E"
              icon={<Activity className="w-5 h-5 text-teal-700" />}
            />
            <KPICard
              title="Generated AML Alerts"
              value={formatNumber(totalAlerts)}
              subtitle="Exceeding alert threshold"
              stripeColor="#EA580C"
              icon={<AlertTriangle className="w-5 h-5 text-amber-600" />}
            />
            <KPICard
              title="Pending Review Queue"
              value={formatNumber(pendingAlerts)}
              subtitle="Awaiting analyst triage"
              stripeColor="#D97706"
              icon={<Clock className="w-5 h-5 text-amber-600" />}
            />
            <KPICard
              title="High & Critical Priority"
              value={formatNumber(highCriticalAlerts)}
              subtitle="Immediate action required"
              stripeColor="#DC2626"
              icon={<ShieldAlert className="w-5 h-5 text-red-600" />}
            />
          </>
        )}
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Risk Distribution Donut */}
        <Card>
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Risk Classification Breakdown
              </h3>
              <p className="text-2xs text-slate-500">
                Severity distribution across flagged transactions
              </p>
            </div>
            <div className="flex items-center gap-2 text-2xs font-mono text-slate-600">
              <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-red-600" /> Critical ({riskCounts.CRITICAL})</span>
              <span className="inline-flex items-center gap-1 ml-1"><span className="w-2 h-2 rounded-full bg-orange-500" /> High ({riskCounts.HIGH})</span>
              <span className="inline-flex items-center gap-1 ml-1"><span className="w-2 h-2 rounded-full bg-amber-500" /> Med ({riskCounts.MEDIUM})</span>
            </div>
          </div>
          <RiskDonutChart data={riskChartData} />
        </Card>

        {/* Workflow Status Bar Chart */}
        <Card>
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                Alert Workflow Distribution
              </h3>
              <p className="text-2xs text-slate-500">
                Disposition status across compliance lifecycle
              </p>
            </div>
            <Link
              to="/alerts"
              className="text-xs text-teal-700 hover:text-teal-800 font-semibold flex items-center gap-1 transition-colors"
            >
              View Queue <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>
          <WorkflowBarChart data={workflowChartData} />
        </Card>
      </div>

      {/* Transaction Activity Timeline */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Transaction Surveillance Activity
            </h3>
            <p className="text-2xs text-slate-500">
              Hourly transaction volume stream in monitored ledger
            </p>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-teal-800 bg-teal-50 px-2.5 py-1 rounded-md border border-teal-200 font-mono">
            <TrendingUp className="w-3.5 h-3.5 text-teal-700" /> Live Stream
          </div>
        </div>
        <ActivityTimelineChart transactions={transactions} />
      </Card>

      {/* Prioritized Alerts Triage Queue */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Prioritized Alert Review Queue
            </h3>
            <p className="text-2xs text-slate-500">
              Recent alerts requiring compliance evaluation
            </p>
          </div>
          <Link
            to="/alerts"
            className="text-xs text-teal-700 hover:text-teal-800 font-semibold flex items-center gap-1 transition-colors"
          >
            All Alerts ({alerts.length}) <ArrowUpRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        {alertsLoading ? (
          <TableSkeleton rows={4} />
        ) : priorityAlerts.length === 0 ? (
          <div className="py-12 text-center">
            <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2" />
            <h4 className="text-sm font-semibold text-slate-800">Review Queue Clear</h4>
            <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
              No pending compliance alerts detected in the current surveillance window. New alerts will automatically populate here upon scoring.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 text-xs font-semibold">
                  <th className="py-2.5 px-3">Alert ID</th>
                  <th className="py-2.5 px-3">Transaction ID</th>
                  <th className="py-2.5 px-3">Amount</th>
                  <th className="py-2.5 px-3">Classification</th>
                  <th className="py-2.5 px-3">Risk Index (0–100)</th>
                  <th className="py-2.5 px-3">Timestamp (UTC)</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {priorityAlerts.map((alert) => {
                  const amt = txAmountMap.get(alert.transaction_id)
                  return (
                    <tr key={alert.alert_id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-medium">
                        {alert.alert_id.length > 12 ? alert.alert_id.slice(-8) : alert.alert_id}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-600">
                        {alert.transaction_id.length > 12 ? alert.transaction_id.slice(-8) : alert.transaction_id}
                      </td>
                      <td className="py-2.5 px-3 text-xs font-semibold text-slate-900">
                        {amt !== undefined ? formatCurrency(amt) : '—'}
                      </td>
                      <td className="py-2.5 px-3">
                        <RiskBadge category={deriveRiskCategory(alert.risk_score)} />
                      </td>
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-semibold" title={`Raw: ${alert.risk_score.toFixed(4)}`}>
                        {(alert.risk_score * 100).toFixed(1)}
                      </td>
                      <td className="py-2.5 px-3 text-xs text-slate-500 font-mono">
                        {formatTimestamp(alert.timestamp)}
                      </td>
                      <td className="py-2.5 px-3">
                        <StatusBadge status={alert.review_status} />
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <Link
                          to="/alerts"
                          className="inline-flex items-center gap-1 text-xs text-teal-700 hover:text-teal-800 font-semibold transition-colors"
                        >
                          Review <ArrowUpRight className="w-3 h-3" />
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Operational Footnote */}
      <div className="p-4 rounded-lg bg-white border border-slate-200 text-xs text-slate-500 leading-relaxed shadow-2xs">
        <strong className="text-slate-800 font-semibold">Institutional Surveillance Notice:</strong> Metrics displayed in this command centre reflect authenticated records from PostgreSQL (<code className="text-teal-800 font-mono">tracex_sentinel</code>). Risk scoring operates on calibrated multi-model detection logic. An elevated score indicates statistical behavioral anomaly and warrants compliance investigation; it does not constitute conclusive legal proof of illicit activity.
      </div>
    </div>
  )
}
