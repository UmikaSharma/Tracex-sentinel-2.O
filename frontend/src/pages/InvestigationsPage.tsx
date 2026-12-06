import React, { useState, useEffect } from 'react'
import {
  FileSearch,
  CheckCircle2,
  Clock,
  Shield,
  FileText,
  Save,
  AlertTriangle,
  History,
} from 'lucide-react'
import { useAlerts, useTransaction, useTransactions, useUpdateAlertStatus, useInvestigationNotes, useCreateInvestigationNote } from '@/api/queries'
import { Card, KPICard } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Select } from '@/components/ui/Input'
import { ConfirmationModal } from '@/components/ui/Modal'
import { RiskBadge, StatusBadge } from '@/components/ui/Badge'
import { ShapAttributionChart } from '@/components/charts/ShapAttributionChart'
import { RiskFactor } from '@/types'
import { formatCurrency, formatTimestamp, deriveRiskCategory } from '@/lib/utils'

export const InvestigationsPage: React.FC = () => {
  const { data: alerts = [], isLoading: alertsLoading, refetch } = useAlerts(0, 100)
  const { data: allTransactions = [] } = useTransactions(0, 100)
  const updateStatusMutation = useUpdateAlertStatus()

  // Selected investigation case
  const [selectedAlertId, setSelectedAlertId] = useState<string>('')
  const [targetStatus, setTargetStatus] = useState<string>('REVIEWED')
  const [showConfirmModal, setShowConfirmModal] = useState<boolean>(false)

  // Current note input & save indicator
  const [currentNote, setCurrentNote] = useState<string>('')
  const [noteSaved, setNoteSaved] = useState<boolean>(false)

  const activeAlert = alerts.find((a) => a.alert_id === selectedAlertId) || alerts[0]

  // Persistent notes query and mutation
  const { data: persistentNotes = [], isLoading: notesLoading } = useInvestigationNotes(activeAlert?.alert_id || '')
  const createNoteMutation = useCreateInvestigationNote()

  useEffect(() => {
    if (alerts.length > 0 && !selectedAlertId) {
      setSelectedAlertId(alerts[0].alert_id)
      setTargetStatus(alerts[0].review_status)
    }
  }, [alerts, selectedAlertId])

  useEffect(() => {
    if (activeAlert) {
      setTargetStatus(activeAlert.review_status)
      setCurrentNote('')
      setNoteSaved(false)
    }
  }, [activeAlert?.alert_id])

  const { data: linkedTx } = useTransaction(activeAlert?.transaction_id || '')

  const riskFactors: RiskFactor[] = React.useMemo(() => {
    if (!activeAlert?.reasons) return []
    if (typeof activeAlert.reasons === 'string') {
      try {
        return JSON.parse(activeAlert.reasons)
      } catch {
        return []
      }
    }
    if (Array.isArray(activeAlert.reasons)) {
      return activeAlert.reasons as RiskFactor[]
    }
    return []
  }, [activeAlert])

  const relatedTransactions = React.useMemo(() => {
    if (!linkedTx) return []
    const s = linkedTx.sender_id
    return allTransactions.filter(
      (t) => (t.sender_id === s || t.receiver_id === s) && t.transaction_id !== linkedTx.transaction_id
    )
  }, [linkedTx, allTransactions])

  const handleSaveNotes = async () => {
    if (!activeAlert || !currentNote.trim()) return
    try {
      await createNoteMutation.mutateAsync({
        alertId: activeAlert.alert_id,
        content: currentNote.trim(),
      })
      setCurrentNote('')
      setNoteSaved(true)
      setTimeout(() => setNoteSaved(false), 4000)
    } catch (err) {
      console.error('Failed to save investigation note:', err)
    }
  }

  const handleExecuteDisposition = async () => {
    if (!activeAlert) return
    await updateStatusMutation.mutateAsync({
      id: activeAlert.alert_id,
      status: targetStatus,
    })
    setShowConfirmModal(false)
    refetch()
  }

  if (alertsLoading) {
    return <div className="py-12 text-center text-xs text-slate-500">Loading active investigation cases...</div>
  }

  if (alerts.length === 0) {
    return (
      <div className="py-16 text-center">
        <FileSearch className="w-8 h-8 text-slate-400 mx-auto mb-3" />
        <h3 className="text-base font-semibold text-slate-900">No Active Investigation Cases</h3>
        <p className="text-xs text-slate-500 mt-1">
          Transactions flagged by the Clean Supervised Trio appear here as structured case files.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Case Selector Header */}
      <Card>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider mb-1">
              Active Investigation Case File
            </div>
            <h2 className="text-lg font-bold text-slate-900 font-mono flex items-center gap-2">
              <FileSearch className="w-5 h-5 text-teal-700" />
              {activeAlert?.alert_id}
            </h2>
          </div>
          <div className="w-full sm:w-96">
            <Select
              label="Switch Investigation Case"
              value={activeAlert?.alert_id || ''}
              onChange={(e) => setSelectedAlertId(e.target.value)}
              options={alerts.map((a) => ({
                value: a.alert_id,
                label: `${a.alert_id} — ${a.transaction_id} [${a.review_status}]`,
              }))}
            />
          </div>
        </div>
      </Card>

      {/* Case Overview KPI Tiles */}
      {activeAlert && (() => {
        const derivedCategory = deriveRiskCategory(activeAlert.risk_score)
        const isCritical = derivedCategory === 'CRITICAL'
        return (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <KPICard
              title="TraceX AML Risk Index (0–100)"
              value={(activeAlert.risk_score * 100).toFixed(1)}
              subtitle={`Raw: ${activeAlert.risk_score.toFixed(4)}`}
              stripeColor={isCritical ? '#DC2626' : derivedCategory === 'HIGH' ? '#EA580C' : '#059669'}
            />
            <KPICard
              title="Severity Classification"
              value={derivedCategory}
              subtitle="Risk category tier"
              stripeColor={isCritical ? '#DC2626' : derivedCategory === 'HIGH' ? '#EA580C' : '#059669'}
            />
            <KPICard
              title="Case Status"
              value={activeAlert.review_status}
              subtitle="Compliance lifecycle state"
              stripeColor="#0F766E"
            />
            <KPICard
              title="Triggered (UTC)"
              value={formatTimestamp(activeAlert.timestamp).split(',')[0]}
              subtitle={formatTimestamp(activeAlert.timestamp).split(',')[1] || ''}
              stripeColor="#64748B"
            />
          </div>
        )
      })()}

      {/* Section 1: Linked Transaction Characteristics */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4 flex items-center justify-between">
          <span>1. Underlying Transaction Characteristics</span>
          <span className="font-mono text-teal-700 text-xs font-semibold">
            {activeAlert?.transaction_id}
          </span>
        </div>

        {linkedTx ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <span className="text-slate-500 block">Originator Account:</span>
              <span className="font-mono text-teal-700 font-semibold block mt-1 text-sm">
                {linkedTx.sender_id}
              </span>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <span className="text-slate-500 block">Beneficiary Account:</span>
              <span className="font-mono text-teal-700 font-semibold block mt-1 text-sm">
                {linkedTx.receiver_id}
              </span>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <span className="text-slate-500 block">Transfer Amount:</span>
              <span className="font-mono text-slate-900 font-bold block mt-1 text-sm">
                {formatCurrency(linkedTx.amount)} {linkedTx.currency}
              </span>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <span className="text-slate-500 block">Payment Rail:</span>
              <span className="text-slate-800 font-medium block mt-1">
                {linkedTx.payment_type}
              </span>
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-500 italic">Transaction details loading...</p>
        )}
      </Card>

      {/* Section 2: Behavioral Evidence (TreeSHAP) */}
      <Card>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-4">
          2. Behavioral Risk Indicators & Attributions (TreeSHAP)
        </div>

        {riskFactors.length === 0 ? (
          <p className="text-xs text-slate-400 italic">
            No specific feature attributions serialized for this alert record.
          </p>
        ) : (
          <div className="space-y-4">
            <ShapAttributionChart factors={riskFactors} />
            <div className="overflow-x-auto pt-2">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 font-semibold">
                    <th className="py-2 px-3">Behavioral Indicator</th>
                    <th className="py-2 px-3">Attribution Impact</th>
                    <th className="py-2 px-3">Compliance Finding</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {riskFactors.map((rf, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/60">
                      <td className="py-2 px-3 font-semibold text-slate-900">
                        {(rf.feature || 'Indicator').replace(/_/g, ' ')}
                      </td>
                      <td className="py-2 px-3 font-mono font-semibold">
                        <span className={rf.contribution >= 0 ? 'text-rose-600' : 'text-teal-700'}>
                          {rf.contribution ? `+${rf.contribution.toFixed(4)}` : '+0.0000'}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-slate-600">
                        {rf.description || 'Observed deviation from normal baseline.'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      {/* Section 3: Related Entity Activity */}
      {linkedTx && (
        <Card>
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-3">
            3. Related Counterparty Activity for Sender:{' '}
            <code className="text-teal-700 font-mono">{linkedTx.sender_id}</code>
          </div>

          {relatedTransactions.length === 0 ? (
            <p className="text-xs text-slate-500 italic py-4">
              No additional historical transactions for this entity found in current active ledger.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 text-xs font-semibold">
                    <th className="py-2.5 px-3">Transaction ID</th>
                    <th className="py-2.5 px-3">Role</th>
                    <th className="py-2.5 px-3">Counterparty Account</th>
                    <th className="py-2.5 px-3">Amount</th>
                    <th className="py-2.5 px-3">Payment Type</th>
                    <th className="py-2.5 px-3">Timestamp (UTC)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {relatedTransactions.map((tx) => {
                    const isSender = tx.sender_id === linkedTx.sender_id
                    const counterparty = isSender ? tx.receiver_id : tx.sender_id
                    return (
                      <tr key={tx.transaction_id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-medium">{tx.transaction_id}</td>
                        <td className="py-2.5 px-3">
                          <span
                            className={`text-2xs font-semibold px-2 py-0.5 rounded font-mono ${
                              isSender
                                ? 'bg-slate-100 text-slate-800 border border-slate-200'
                                : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                            }`}
                          >
                            {isSender ? 'SENDER' : 'RECEIVER'}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-semibold">{counterparty}</td>
                        <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-bold">
                          {formatCurrency(tx.amount)}
                        </td>
                        <td className="py-2.5 px-3 text-xs text-slate-700">{tx.payment_type}</td>
                        <td className="py-2.5 px-3 text-xs text-slate-500 font-mono">
                          {formatTimestamp(tx.timestamp)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* Section 4: Analyst Case Notes Workspace */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider flex items-center gap-2">
            <FileText className="w-3.5 h-3.5 text-teal-700" />
            4. Analyst Investigation Notes & Audit Trail
          </div>
          {noteSaved && (
            <span className="text-2xs font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200 flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3" /> Note Saved to PostgreSQL
            </span>
          )}
        </div>

        {/* Existing notes history log */}
        <div className="space-y-3 mb-4">
          <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider">
            Case Audit Trail ({persistentNotes.length} {persistentNotes.length === 1 ? 'entry' : 'entries'})
          </div>
          {notesLoading ? (
            <p className="text-xs text-slate-400 italic">Loading investigation notes...</p>
          ) : persistentNotes.length === 0 ? (
            <p className="text-xs text-slate-400 italic bg-slate-50 p-3 rounded border border-slate-200">
              No notes recorded yet for this alert. Add an investigation entry below to document findings.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
              {persistentNotes.map((note) => (
                <div
                  key={note.note_id}
                  className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between text-2xs text-slate-500 border-b border-slate-200/60 pb-1">
                    <span className="font-semibold text-slate-700 flex items-center gap-1">
                      <Shield className="w-3 h-3 text-teal-700" /> {note.author}
                    </span>
                    <span className="font-mono">{formatTimestamp(note.created_at)}</span>
                  </div>
                  <p className="text-slate-800 leading-relaxed whitespace-pre-wrap">{note.content}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* New note input */}
        <textarea
          rows={3}
          value={currentNote}
          onChange={(e) => setCurrentNote(e.target.value)}
          placeholder="Document investigatory rationale, customer due diligence (CDD) findings, beneficial ownership checks, or reasons for status disposition..."
          className="w-full bg-white border border-slate-300 rounded-md p-3 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-700/20 focus:border-teal-700 transition-colors"
        />

        <div className="mt-3 flex items-center justify-between">
          <p className="text-2xs text-slate-500">
            ✅ <strong>Persistent Audit Trail:</strong> Notes are permanently recorded in PostgreSQL (<code className="text-teal-700 font-mono">investigation_notes</code> table) and survive application restarts.
          </p>
          <Button
            variant="secondary"
            onClick={handleSaveNotes}
            disabled={!currentNote.trim() || createNoteMutation.isPending}
            icon={<Save className="w-3.5 h-3.5" />}
          >
            {createNoteMutation.isPending ? 'Saving...' : 'Add Note'}
          </Button>
        </div>
      </Card>

      {/* Section 5: Case Disposition */}
      {activeAlert && (
        <Card>
          <div className="text-xs font-bold text-slate-500 uppercase tracking-wider pb-3 border-b border-slate-100 mb-3">
            5. Case Disposition & Status Transition
          </div>
          <p className="text-xs text-slate-600 mb-4 leading-relaxed">
            Record final compliance determination. Transitions are persisted directly into PostgreSQL.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
            <Select
              label="Select Case Disposition Status"
              value={targetStatus}
              onChange={(e) => setTargetStatus(e.target.value)}
              options={[
                { value: 'PENDING', label: 'Pending (Triage)' },
                { value: 'ESCALATED', label: 'Escalated (Priority Investigation)' },
                { value: 'REVIEWED', label: 'Reviewed (Analysis Complete)' },
                { value: 'DISMISSED', label: 'Dismissed (False Positive / Cleared)' },
              ]}
            />
            <Button
              variant="primary"
              onClick={() => setShowConfirmModal(true)}
              disabled={targetStatus === activeAlert.review_status}
            >
              Record Case Disposition
            </Button>
          </div>
        </Card>
      )}

      {/* Compliance Regulatory Notice */}
      <div className="p-4 rounded-lg bg-white border border-slate-200 text-xs text-slate-500 leading-relaxed shadow-2xs">
        <strong className="text-slate-800 font-semibold">Regulatory Compliance Notice:</strong> An elevated AML risk score or open investigation indicates behavioral deviation from baseline transaction models. It does not constitute legal proof of money laundering or terrorist financing. All case escalations must proceed in accordance with institutional BSA/AML policies and applicable statutory reporting guidelines (FinCEN, FATF, 6AMLD).
      </div>

      {/* Confirmation Modal */}
      <ConfirmationModal
        isOpen={showConfirmModal}
        onClose={() => setShowConfirmModal(false)}
        onConfirm={handleExecuteDisposition}
        title="Confirm Case Disposition"
        message={`Are you sure you want to transition case ${activeAlert?.alert_id} from ${activeAlert?.review_status} to ${targetStatus}? This will permanently update the compliance audit log.`}
        confirmText="Confirm Disposition"
        loading={updateStatusMutation.isPending}
      />
    </div>
  )
}
