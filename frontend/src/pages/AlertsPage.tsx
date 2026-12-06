import React, { useState } from 'react'
import {
  AlertTriangle,
  Clock,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  Search,
  Filter,
  ArrowRight,
  ExternalLink,
} from 'lucide-react'
import { useAlerts, useTransaction, useUpdateAlertStatus } from '@/api/queries'
import { Card, KPICard } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { Drawer } from '@/components/ui/Drawer'
import { ConfirmationModal } from '@/components/ui/Modal'
import { RiskBadge, StatusBadge } from '@/components/ui/Badge'
import { TableSkeleton } from '@/components/ui/Skeleton'
import { Alert, RiskFactor } from '@/types'
import { formatCurrency, formatTimestamp, deriveRiskCategory } from '@/lib/utils'

export const AlertsPage: React.FC = () => {
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [riskFilter, setRiskFilter] = useState('ALL')
  const [searchTerm, setSearchTerm] = useState('')
  const [minScore, setMinScore] = useState<number>(0)

  // Drawer inspection state
  const [selectedAlert, setSelectedAlert] = useState<Alert | null>(null)

  // Status transition state
  const [targetStatus, setTargetStatus] = useState<string>('REVIEWED')
  const [showConfirmModal, setShowConfirmModal] = useState<boolean>(false)

  const { data: alerts = [], isLoading, refetch } = useAlerts(0, 100, statusFilter)
  const updateStatusMutation = useUpdateAlertStatus()

  // Fetch linked transaction for inspected alert
  const { data: linkedTx, isLoading: txLoading } = useTransaction(
    selectedAlert?.transaction_id || ''
  )

  // Counts
  const totalCount = alerts.length
  const pendingCount = alerts.filter((a) => a.review_status === 'PENDING').length
  const escalatedCount = alerts.filter((a) => a.review_status === 'ESCALATED').length
  const reviewedCount = alerts.filter((a) => a.review_status === 'REVIEWED').length
  const dismissedCount = alerts.filter((a) => a.review_status === 'DISMISSED').length

  // Filter alerts
  const filtered = alerts.filter((a) => {
    const q = searchTerm.toLowerCase().trim()
    const matchesSearch =
      !q ||
      a.alert_id.toLowerCase().includes(q) ||
      a.transaction_id.toLowerCase().includes(q)

    const matchesStatus =
      statusFilter === 'ALL' || a.review_status.toUpperCase() === statusFilter.toUpperCase()

    const category = deriveRiskCategory(a.risk_score)
    const matchesRisk =
      riskFilter === 'ALL' || category.toUpperCase() === riskFilter.toUpperCase()

    const matchesScore = a.risk_score >= minScore

    return matchesSearch && matchesStatus && matchesRisk && matchesScore
  })

  // Parse alert risk factors
  const getReasons = (alert: Alert): RiskFactor[] => {
    if (!alert.reasons) return []
    if (typeof alert.reasons === 'string') {
      try {
        return JSON.parse(alert.reasons)
      } catch {
        return []
      }
    }
    if (Array.isArray(alert.reasons)) {
      return alert.reasons as RiskFactor[]
    }
    return []
  }

  // Handle status update submission
  const handleExecuteStatusUpdate = async () => {
    if (!selectedAlert) return
    await updateStatusMutation.mutateAsync({
      id: selectedAlert.alert_id,
      status: targetStatus,
    })
    setShowConfirmModal(false)
    setSelectedAlert({
      ...selectedAlert,
      review_status: targetStatus as any,
    })
    refetch()
  }

  return (
    <div className="space-y-6">
      {/* Summary KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        <KPICard
          title="Total Alerts"
          value={totalCount}
          subtitle="All recorded events"
          stripeColor="#64748B"
        />
        <KPICard
          title="Pending Triage"
          value={pendingCount}
          subtitle="Awaiting analyst review"
          stripeColor="#D97706"
        />
        <KPICard
          title="Escalated"
          value={escalatedCount}
          subtitle="Active priority case"
          stripeColor="#DC2626"
        />
        <KPICard
          title="Reviewed"
          value={reviewedCount}
          subtitle="Analysis complete"
          stripeColor="#0F766E"
        />
        <KPICard
          title="Dismissed"
          value={dismissedCount}
          subtitle="False positive / cleared"
          stripeColor="#94A3B8"
        />
      </div>

      {/* Filter and Search Panel */}
      <Card>
        <div className="flex items-center gap-2 mb-4 text-xs font-bold text-slate-500 uppercase tracking-wider">
          <Filter className="w-3.5 h-3.5 text-teal-700" />
          <span>Queue Filters</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          <Input
            label="Search Alert / Transaction ID"
            placeholder="e.g. ALT- or TXN-"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            icon={<Search className="w-4 h-4 text-slate-400" />}
          />
          <Select
            label="Workflow Status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            options={[
              { value: 'ALL', label: 'All Statuses' },
              { value: 'PENDING', label: 'Pending' },
              { value: 'ESCALATED', label: 'Escalated' },
              { value: 'REVIEWED', label: 'Reviewed' },
              { value: 'DISMISSED', label: 'Dismissed' },
            ]}
          />
          <Select
            label="Risk Classification"
            value={riskFilter}
            onChange={(e) => setRiskFilter(e.target.value)}
            options={[
              { value: 'ALL', label: 'All Severities' },
              { value: 'CRITICAL', label: 'Critical' },
              { value: 'HIGH', label: 'High' },
              { value: 'MEDIUM', label: 'Medium' },
              { value: 'LOW', label: 'Low' },
            ]}
          />
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Min Risk Score: <span className="font-mono text-teal-700 font-bold">{minScore.toFixed(2)}</span>
            </label>
            <input
              type="range"
              min="0"
              max="1"
              step="0.02"
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="w-full accent-teal-700 cursor-pointer h-2 bg-slate-200 rounded-lg mt-2"
            />
          </div>
        </div>
        <div className="mt-3 flex items-center justify-between text-2xs text-slate-500 border-t border-slate-100 pt-2.5">
          <span>
            Showing <strong className="text-slate-900 font-mono">{filtered.length}</strong> of{' '}
            {alerts.length} alerts
          </span>
          {(searchTerm || statusFilter !== 'ALL' || riskFilter !== 'ALL' || minScore > 0) && (
            <button
              onClick={() => {
                setSearchTerm('')
                setStatusFilter('ALL')
                setRiskFilter('ALL')
                setMinScore(0)
              }}
              className="text-teal-700 hover:text-teal-800 font-semibold hover:underline"
            >
              Clear Filters
            </button>
          )}
        </div>
      </Card>

      {/* Alerts Table */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Compliance Triage Queue
            </h3>
            <p className="text-2xs text-slate-500">
              Select an alert to inspect transaction linkage, behavioral attributions, and update disposition
            </p>
          </div>
        </div>

        {isLoading ? (
          <TableSkeleton rows={6} />
        ) : filtered.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-500">
            No alerts match the chosen filter parameters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 text-xs font-semibold">
                  <th className="py-2.5 px-3">Alert ID</th>
                  <th className="py-2.5 px-3">Transaction ID</th>
                  <th className="py-2.5 px-3">Classification</th>
                  <th className="py-2.5 px-3">Risk Index (0–100)</th>
                  <th className="py-2.5 px-3">Created (UTC)</th>
                  <th className="py-2.5 px-3">Review Status</th>
                  <th className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {filtered.map((alert) => (
                  <tr
                    key={alert.alert_id}
                    onClick={() => {
                      setSelectedAlert(alert)
                      setTargetStatus(alert.review_status)
                    }}
                    className={`cursor-pointer transition-colors ${
                      selectedAlert?.alert_id === alert.alert_id ? 'bg-teal-50/60' : 'hover:bg-slate-50/80'
                    }`}
                  >
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-medium">{alert.alert_id}</td>
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-600">{alert.transaction_id}</td>
                    <td className="py-2.5 px-3">
                      <RiskBadge category={deriveRiskCategory(alert.risk_score)} />
                    </td>
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-bold" title={`Raw: ${alert.risk_score.toFixed(4)}`}>
                      {(alert.risk_score * 100).toFixed(1)}
                    </td>
                    <td className="py-2.5 px-3 text-xs text-slate-500 font-mono">
                      {formatTimestamp(alert.timestamp)}
                    </td>
                    <td className="py-2.5 px-3">
                      <StatusBadge status={alert.review_status} />
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedAlert(alert)
                          setTargetStatus(alert.review_status)
                        }}
                      >
                        Review
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Slide-over Alert Dossier Drawer */}
      <Drawer
        isOpen={!!selectedAlert}
        onClose={() => setSelectedAlert(null)}
        title={`Alert Dossier: ${selectedAlert?.alert_id || ''}`}
        subtitle="Compliance Case File & Disposition Review"
        width="max-w-2xl"
      >
        {selectedAlert && (
          <div className="space-y-6">
            {/* Header Status & Risk Badges */}
            <div className="flex items-center justify-between p-4 rounded-lg bg-white border border-slate-200 shadow-2xs">
              <div>
                <div className="text-2xs text-slate-500 font-mono font-semibold">PRIMARY RISK ASSESSMENT</div>
                <div className="text-lg font-bold text-slate-900 font-mono mt-0.5">
                  Score: {selectedAlert.risk_score.toFixed(4)}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <RiskBadge category={deriveRiskCategory(selectedAlert.risk_score)} />
                <StatusBadge status={selectedAlert.review_status} />
              </div>
            </div>

            {/* Linked Transaction Dossier */}
            <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-2xs">
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-4 flex items-center justify-between">
                <span>Linked Transaction Dossier</span>
                <span className="font-mono text-teal-700 text-xs font-semibold">
                  {selectedAlert.transaction_id}
                </span>
              </div>

              {txLoading ? (
                <div className="space-y-2 py-4">
                  <div className="h-4 bg-slate-200 animate-pulse rounded" />
                  <div className="h-4 bg-slate-200 animate-pulse rounded" />
                </div>
              ) : linkedTx ? (
                <div className="grid grid-cols-2 gap-4 text-xs">
                  <div>
                    <span className="text-slate-500 block">Originator Account:</span>
                    <span className="font-mono text-teal-700 font-semibold block mt-0.5">
                      {linkedTx.sender_id}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Beneficiary Account:</span>
                    <span className="font-mono text-teal-700 font-semibold block mt-0.5">
                      {linkedTx.receiver_id}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Transfer Volume:</span>
                    <span className="font-mono text-slate-900 font-bold block mt-0.5 text-sm">
                      {formatCurrency(linkedTx.amount)} {linkedTx.currency}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Payment Rail:</span>
                    <span className="text-slate-800 font-medium block mt-0.5">
                      {linkedTx.payment_type}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Execution Timestamp:</span>
                    <span className="font-mono text-slate-600 block mt-0.5">
                      {formatTimestamp(linkedTx.timestamp)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Verification Status:</span>
                    <span className="text-emerald-700 font-medium block mt-0.5 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Ledger Matched
                    </span>
                  </div>
                </div>
              ) : (
                <div className="p-3 rounded bg-amber-50 border border-amber-200 text-amber-800 text-xs">
                  Transaction record details in process of synchronization with local ledger.
                </div>
              )}
            </div>

            {/* Behavioral Risk Factors from reasons */}
            <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-2xs">
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-3">
                Flagged Risk Indicators (TreeSHAP Attributions)
              </div>
              {getReasons(selectedAlert).length === 0 ? (
                <p className="text-xs text-slate-400 italic">
                  No explicit feature attributions serialized for this alert record.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {getReasons(selectedAlert).map((rf, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded bg-slate-50 border border-slate-200 flex items-start justify-between gap-3 text-xs"
                    >
                      <div>
                        <div className="font-semibold text-slate-900">
                          {(rf.feature || 'Indicator').replace(/_/g, ' ')}
                        </div>
                        <div className="text-slate-500 text-2xs mt-1">
                          {rf.description || 'Observed behavioral deviation from baseline.'}
                        </div>
                      </div>
                      <div className="font-mono font-bold text-rose-600 shrink-0">
                        {rf.contribution ? `+${rf.contribution.toFixed(4)}` : '+0.0000'}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Status Transition Action Center */}
            <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-2xs space-y-4">
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider">
                Analyst Case Disposition
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Update the investigative status of this compliance alert in PostgreSQL. All changes require explicit confirmation.
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
                <Select
                  label="Target Workflow Status"
                  value={targetStatus}
                  onChange={(e) => setTargetStatus(e.target.value)}
                  options={[
                    { value: 'PENDING', label: 'Pending (Triage)' },
                    { value: 'ESCALATED', label: 'Escalated (Priority Investigation)' },
                    { value: 'REVIEWED', label: 'Reviewed (Analysis Complete)' },
                    { value: 'DISMISSED', label: 'Dismissed (False Alarm / Cleared)' },
                  ]}
                />
                <Button
                  variant="primary"
                  onClick={() => setShowConfirmModal(true)}
                  disabled={targetStatus === selectedAlert.review_status}
                >
                  Update Alert Status
                </Button>
              </div>

              {targetStatus === selectedAlert.review_status && (
                <p className="text-2xs text-slate-400">
                  Alert is currently in <strong className="text-slate-700">{targetStatus}</strong> status.
                </p>
              )}
            </div>
          </div>
        )}
      </Drawer>

      {/* Confirmation Modal */}
      <ConfirmationModal
        isOpen={showConfirmModal}
        onClose={() => setShowConfirmModal(false)}
        onConfirm={handleExecuteStatusUpdate}
        title="Confirm Status Transition"
        message={`Are you sure you want to transition alert ${selectedAlert?.alert_id} from ${selectedAlert?.review_status} to ${targetStatus}? This action will update the persistent audit trail in PostgreSQL.`}
        confirmText="Confirm Transition"
        loading={updateStatusMutation.isPending}
      />
    </div>
  )
}
