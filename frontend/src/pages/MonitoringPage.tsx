import React, { useState } from 'react'
import {
  Search,
  SlidersHorizontal,
  Zap,
  CheckCircle,
  AlertTriangle,
  ArrowRight,
  Shield,
  Layers,
} from 'lucide-react'
import { useTransactions, useScoreTransaction } from '@/api/queries'
import { Card, KPICard } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { Drawer } from '@/components/ui/Drawer'
import { RiskBadge, StatusBadge, AgreementBadge, AnomalyBadge } from '@/components/ui/Badge'
import { TableSkeleton } from '@/components/ui/Skeleton'
import { ShapAttributionChart } from '@/components/charts/ShapAttributionChart'
import { Transaction, ScoreResponse, ScoreRequest } from '@/types'
import { formatCurrency, formatTimestamp } from '@/lib/utils'

export const MonitoringPage: React.FC = () => {
  const [searchTerm, setSearchTerm] = useState('')
  const [paymentFilter, setPaymentFilter] = useState('ALL')
  const [minAmount, setMinAmount] = useState<number | ''>('')
  const [maxAmount, setMaxAmount] = useState<number | ''>('')

  // Selected transaction for drawer inspector
  const [selectedTx, setSelectedTx] = useState<Transaction | null>(null)
  const [scoringResult, setScoringResult] = useState<ScoreResponse | null>(null)

  // Ad-hoc simulator state
  const [simTxId, setSimTxId] = useState(`TXN-SIM-${Date.now().toString().slice(-4)}`)
  const [simSender, setSimSender] = useState('8000EBD30')
  const [simReceiver, setSimReceiver] = useState('8000F5340')
  const [simAmount, setSimAmount] = useState<number>(48500)
  const [simCurrency, setSimCurrency] = useState('US Dollar')
  const [simFormat, setSimFormat] = useState('Wire')
  const [simVelocity24h, setSimVelocity24h] = useState<number>(12)
  const [simVolume24h, setSimVolume24h] = useState<number>(95000)

  const { data: transactions = [], isLoading } = useTransactions(0, 100)
  const scoreMutation = useScoreTransaction()

  // Filter transactions
  const filtered = transactions.filter((t) => {
    const q = searchTerm.toLowerCase().trim()
    const matchesSearch =
      !q ||
      t.transaction_id.toLowerCase().includes(q) ||
      t.sender_id.toLowerCase().includes(q) ||
      t.receiver_id.toLowerCase().includes(q)

    const matchesPayment =
      paymentFilter === 'ALL' || t.payment_type.toUpperCase() === paymentFilter.toUpperCase()

    const amt = typeof t.amount === 'string' ? parseFloat(t.amount) : t.amount
    const matchesMin = minAmount === '' || amt >= Number(minAmount)
    const matchesMax = maxAmount === '' || amt <= Number(maxAmount)

    return matchesSearch && matchesPayment && matchesMin && matchesMax
  })

  // Handle live score execution
  const handleScoreSelected = async () => {
    if (!selectedTx) return
    const amt = typeof selectedTx.amount === 'string' ? parseFloat(selectedTx.amount) : selectedTx.amount
    const payload: ScoreRequest = {
      transaction_id: selectedTx.transaction_id,
      sender_id: selectedTx.sender_id,
      receiver_id: selectedTx.receiver_id,
      amount: amt,
      currency: selectedTx.currency,
      timestamp: selectedTx.timestamp,
      payment_type: selectedTx.payment_type,
    }
    const result = await scoreMutation.mutateAsync(payload)
    setScoringResult(result)
  }

  // Handle ad-hoc simulation scoring
  const handleScoreSimulation = async (e: React.FormEvent) => {
    e.preventDefault()
    const payload: ScoreRequest = {
      transaction_id: simTxId,
      sender_id: simSender,
      receiver_id: simReceiver,
      amount: simAmount,
      currency: simCurrency,
      timestamp: new Date().toISOString(),
      payment_type: simFormat,
      sender_tx_count_24h: simVelocity24h,
      sender_vol_sum_24h: simVolume24h,
    }
    const result = await scoreMutation.mutateAsync(payload)
    setScoringResult(result)
    setSelectedTx({
      transaction_id: simTxId,
      sender_id: simSender,
      receiver_id: simReceiver,
      amount: simAmount,
      currency: simCurrency,
      timestamp: new Date().toISOString(),
      payment_type: simFormat,
    })
  }

  return (
    <div className="space-y-6">
      {/* Search and Filter Panel */}
      <Card>
        <div className="flex items-center gap-2 mb-4 text-xs font-bold text-slate-500 uppercase tracking-wider">
          <SlidersHorizontal className="w-3.5 h-3.5 text-teal-700" />
          <span>Surveillance Filters</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Input
            label="Search Transaction / Account"
            placeholder="e.g. TXN-HIS-00100 or 8000EBD30"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            icon={<Search className="w-4 h-4 text-slate-400" />}
          />
          <Select
            label="Payment Type"
            value={paymentFilter}
            onChange={(e) => setPaymentFilter(e.target.value)}
            options={[
              { value: 'ALL', label: 'All Payment Types' },
              { value: 'WIRE', label: 'Wire' },
              { value: 'ACH', label: 'ACH' },
              { value: 'CHEQUE', label: 'Cheque' },
              { value: 'CREDIT CARD', label: 'Credit Card' },
              { value: 'CASH', label: 'Cash' },
              { value: 'REINVESTMENT', label: 'Reinvestment' },
              { value: 'BITCOIN', label: 'Bitcoin' },
            ]}
          />
          <Input
            label="Min Amount ($)"
            type="number"
            placeholder="0.00"
            value={minAmount}
            onChange={(e) => setMinAmount(e.target.value === '' ? '' : Number(e.target.value))}
          />
          <Input
            label="Max Amount ($)"
            type="number"
            placeholder="1,000,000.00"
            value={maxAmount}
            onChange={(e) => setMaxAmount(e.target.value === '' ? '' : Number(e.target.value))}
          />
        </div>
        <div className="mt-3 flex items-center justify-between text-2xs text-slate-500 border-t border-slate-100 pt-2.5">
          <span>
            Displaying <strong className="text-slate-900 font-mono">{filtered.length}</strong> of{' '}
            {transactions.length} monitored transactions
          </span>
          {(searchTerm || paymentFilter !== 'ALL' || minAmount !== '' || maxAmount !== '') && (
            <button
              onClick={() => {
                setSearchTerm('')
                setPaymentFilter('ALL')
                setMinAmount('')
                setMaxAmount('')
              }}
              className="text-teal-700 hover:text-teal-800 font-semibold hover:underline"
            >
              Reset Filters
            </button>
          )}
        </div>
      </Card>

      {/* Transaction Table */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Monitored Transaction Ledger (Historical Seeded Dataset — HI-Small)
            </h3>
            <p className="text-2xs text-slate-500">
              Curated authentic sample from IBM AML HI-Small dataset. Click any row to inspect historical dossier or trigger real-time scoring.
            </p>
          </div>
        </div>

        {isLoading ? (
          <TableSkeleton rows={8} />
        ) : filtered.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-500">
            No transactions match the selected filter criteria.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 text-xs font-semibold">
                  <th className="py-2.5 px-3">Transaction ID</th>
                  <th className="py-2.5 px-3">Sender Account</th>
                  <th className="py-2.5 px-3">Receiver Account</th>
                  <th className="py-2.5 px-3">Amount</th>
                  <th className="py-2.5 px-3">Currency</th>
                  <th className="py-2.5 px-3">Payment Type</th>
                  <th className="py-2.5 px-3">Timestamp (UTC)</th>
                  <th className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {filtered.map((tx) => (
                  <tr
                    key={tx.transaction_id}
                    onClick={() => {
                      setSelectedTx(tx)
                      setScoringResult(null)
                    }}
                    className={`cursor-pointer transition-colors ${
                      selectedTx?.transaction_id === tx.transaction_id
                        ? 'bg-teal-50/60'
                        : 'hover:bg-slate-50/80'
                    }`}
                  >
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-medium">{tx.transaction_id}</td>
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-600">{tx.sender_id}</td>
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-600">{tx.receiver_id}</td>
                    <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-bold">
                      {formatCurrency(tx.amount)}
                    </td>
                    <td className="py-2.5 px-3 text-xs text-slate-700">{tx.currency}</td>
                    <td className="py-2.5 px-3">
                      <span className="inline-flex px-2 py-0.5 rounded text-2xs font-medium bg-slate-100 border border-slate-200 text-slate-700">
                        {tx.payment_type}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-xs text-slate-500 font-mono">
                      {formatTimestamp(tx.timestamp)}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedTx(tx)
                          setScoringResult(null)
                        }}
                      >
                        Inspect
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Ad-Hoc Transaction Simulator */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
          <div className="flex items-center gap-2">
            <Zap className="w-4 h-4 text-teal-700" />
            <h3 className="text-sm font-bold text-slate-900">
              Interactive AML Scoring Simulator
            </h3>
          </div>
          <span className="text-2xs font-mono text-slate-500 bg-slate-100 px-2 py-0.5 rounded">Clean Supervised Trio Testbed</span>
        </div>
        <p className="text-xs text-slate-600 mb-4 leading-relaxed">
          Test external or synthetic transactions against the live Clean Supervised Trio v4 scoring pipeline (Random Forest 65%, LightGBM v4 30%, Logistic Regression 5%).
          Evaluates behavioral velocity, transaction volume, TreeSHAP attributions, and consensus alignment to produce the combined TraceX AML Risk Index (0–100).
        </p>

        <form onSubmit={handleScoreSimulation} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <Input
              label="Transaction ID"
              value={simTxId}
              onChange={(e) => setSimTxId(e.target.value)}
              required
            />
            <Input
              label="Sender Account ID"
              value={simSender}
              onChange={(e) => setSimSender(e.target.value)}
              required
            />
            <Input
              label="Receiver Account ID"
              value={simReceiver}
              onChange={(e) => setSimReceiver(e.target.value)}
              required
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <Input
              label="Amount ($)"
              type="number"
              value={simAmount}
              onChange={(e) => setSimAmount(Number(e.target.value))}
              required
            />
            <Select
              label="Currency"
              value={simCurrency}
              onChange={(e) => setSimCurrency(e.target.value)}
              options={[
                { value: 'US Dollar', label: 'US Dollar (USD)' },
                { value: 'Euro', label: 'Euro (EUR)' },
                { value: 'Bitcoin', label: 'Bitcoin (BTC)' },
                { value: 'INR', label: 'Indian Rupee (INR)' },
              ]}
            />
            <Select
              label="Payment Format"
              value={simFormat}
              onChange={(e) => setSimFormat(e.target.value)}
              options={[
                { value: 'Wire', label: 'Wire' },
                { value: 'ACH', label: 'ACH' },
                { value: 'Cheque', label: 'Cheque' },
                { value: 'Credit Card', label: 'Credit Card' },
                { value: 'Cash', label: 'Cash' },
                { value: 'Reinvestment', label: 'Reinvestment' },
                { value: 'Bitcoin', label: 'Bitcoin' },
              ]}
            />
            <Input
              label="Sender 24h Velocity"
              type="number"
              value={simVelocity24h}
              onChange={(e) => setSimVelocity24h(Number(e.target.value))}
            />
          </div>

          <div className="flex justify-end pt-2">
            <Button
              type="submit"
              variant="primary"
              loading={scoreMutation.isPending}
              icon={<Zap className="w-4 h-4" />}
            >
              Evaluate Simulated Transaction
            </Button>
          </div>
        </form>
      </Card>

      {/* Slide-over Transaction & Scoring Dossier Drawer */}
      <Drawer
        isOpen={!!selectedTx}
        onClose={() => {
          setSelectedTx(null)
          setScoringResult(null)
        }}
        title={`Transaction Dossier: ${selectedTx?.transaction_id || ''}`}
        subtitle="Institutional AML Risk Intelligence & Real-Time Scoring"
        width="max-w-3xl"
      >
        {selectedTx && (
          <div className="space-y-6">
            {/* Transaction Metadata Card */}
            <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-2xs">
              <div className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-4">
                Core Transaction Attributes
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
                <div>
                  <span className="text-slate-500 block">Sender Account:</span>
                  <span className="font-mono text-teal-700 font-semibold mt-0.5 block">
                    {selectedTx.sender_id}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Receiver Account:</span>
                  <span className="font-mono text-teal-700 font-semibold mt-0.5 block">
                    {selectedTx.receiver_id}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Transfer Amount:</span>
                  <span className="font-mono text-slate-900 font-bold mt-0.5 block text-sm">
                    {formatCurrency(selectedTx.amount)} {selectedTx.currency}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Payment Instrument:</span>
                  <span className="text-slate-800 font-medium mt-0.5 block">
                    {selectedTx.payment_type}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Recorded Time:</span>
                  <span className="font-mono text-slate-600 mt-0.5 block">
                    {formatTimestamp(selectedTx.timestamp)}
                  </span>
                </div>
                <div>
                  <span className="text-slate-500 block">Ledger Status:</span>
                  <span className="text-emerald-700 font-medium mt-0.5 block flex items-center gap-1">
                    <CheckCircle className="w-3.5 h-3.5 text-emerald-600" /> Verified
                  </span>
                </div>
              </div>

              {!scoringResult && (
                <div className="mt-5 pt-4 border-t border-slate-100 flex justify-end">
                  <Button
                    variant="primary"
                    onClick={handleScoreSelected}
                    loading={scoreMutation.isPending}
                    icon={<Zap className="w-4 h-4" />}
                  >
                    Run Real-Time AML Scoring
                  </Button>
                </div>
              )}
            </div>

            {/* Unified Risk Assessment Result */}
            {scoringResult && (
              <div className="space-y-6">
                <div className="border-t border-slate-200 pt-4">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                      <Shield className="w-4 h-4 text-teal-700" />
                      Unified AML Risk Assessment
                    </h3>
                    <RiskBadge category={scoringResult.risk_category} />
                  </div>

                  {/* 4 Summary Tiles */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <KPICard
                      title="TraceX AML Risk Index (0–100)"
                      value={(scoringResult.risk_score * 100).toFixed(1)}
                      subtitle={`Raw: ${scoringResult.risk_score.toFixed(4)} | τ=${(scoringResult.alert_threshold * 100).toFixed(1)}`}
                      stripeColor={scoringResult.alert_triggered ? '#DC2626' : '#059669'}
                    />
                    <KPICard
                      title="Classification"
                      value={scoringResult.risk_category}
                      subtitle="Calibrated severity tier"
                      stripeColor={scoringResult.alert_triggered ? '#DC2626' : '#059669'}
                    />
                    <KPICard
                      title="Compliance Alert"
                      value={scoringResult.alert_triggered ? 'TRIGGERED' : 'CLEARED'}
                      subtitle={scoringResult.alert_id ? scoringResult.alert_id : 'Below threshold'}
                      stripeColor={scoringResult.alert_triggered ? '#DC2626' : '#059669'}
                    />
                    <KPICard
                      title="Detection Agreement"
                      value={
                        scoringResult.consensus?.agreement_level
                          ? scoringResult.consensus.agreement_level.replace(/_/g, ' ')
                          : 'Divergent'
                      }
                      subtitle={`Divergence: σ=${scoringResult.consensus?.divergence_score?.toFixed(3) || '0.000'}`}
                      stripeColor={
                        scoringResult.consensus?.agreement_level?.includes('STRONG')
                          ? '#059669'
                          : '#D97706'
                      }
                    />
                  </div>
                </div>

                {/* Agreement & Unusual Activity Cards */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {/* Agreement Card */}
                  <div className="p-4 rounded-lg bg-white border border-slate-200 shadow-2xs space-y-2">
                    <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider">
                      Detection Agreement Intelligence
                    </div>
                    <div>
                      <AgreementBadge
                        level={scoringResult.consensus?.agreement_level}
                        divergenceScore={scoringResult.consensus?.divergence_score}
                      />
                    </div>
                    <p className="text-xs text-slate-600 leading-relaxed">
                      {scoringResult.consensus?.agreement_level?.includes('STRONG')
                        ? `All independent detection components uniformly agree on this risk determination (${scoringResult.consensus.models_alerting}/${scoringResult.consensus.total_models} alerted).`
                        : scoringResult.consensus?.agreement_level?.includes('MODERATE')
                        ? `Detection components demonstrate moderate alignment. ${scoringResult.consensus.models_alerting} of ${scoringResult.consensus.total_models} flagged elevated risk.`
                        : `Detection components present divergent assessments (${scoringResult.consensus?.models_alerting || 0}/${scoringResult.consensus?.total_models || 3} alerted). Priority human review recommended.`}
                    </p>
                    <p className="text-2xs text-slate-400 italic">
                      * Detection agreement reflects inter-model consistency and does not constitute proof of guilt or innocence.
                    </p>
                  </div>

                  {/* Unusual Activity Card */}
                  <div className="p-4 rounded-lg bg-white border border-slate-200 shadow-2xs space-y-2">
                    <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider">
                      Unusual Activity & Geometric Novelty
                    </div>
                    <div>
                      <AnomalyBadge
                        isAnomaly={scoringResult.anomaly_detection?.is_anomaly ?? false}
                        status={scoringResult.anomaly_detection?.anomaly_status}
                      />
                    </div>
                    <p className="text-xs text-slate-600 leading-relaxed">
                      {scoringResult.anomaly_detection?.is_anomaly
                        ? 'High-dimensional topological isolation detected. Transaction structure deviates significantly from historical baseline distributions.'
                        : 'Geometric transaction profile conforms to standard historical peer behavior distributions.'}
                    </p>
                    <p className="text-2xs text-slate-400 italic">
                      * Unsupervised novelty is evaluated orthogonally and never conflated with supervised AML illicit probability.
                    </p>
                  </div>
                </div>

                {/* TreeSHAP Risk Factors Bar Chart & Table */}
                <div className="bg-white border border-slate-200 rounded-lg p-5 shadow-2xs space-y-4">
                  <div>
                    <h4 className="text-sm font-bold text-slate-900">
                      Key Behavioral Risk Indicators (TreeSHAP Mathematical Attribution)
                    </h4>
                    <p className="text-2xs text-slate-500">
                      Log-odds impact on primary risk determination (Red = Suspicion Increasing, Teal = Mitigating)
                    </p>
                  </div>

                  <ShapAttributionChart factors={scoringResult.top_risk_factors || []} />

                  {scoringResult.top_risk_factors?.length > 0 && (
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
                          {scoringResult.top_risk_factors.map((f, i) => (
                            <tr key={i} className="hover:bg-slate-50/60">
                              <td className="py-2 px-3 font-semibold text-slate-900">
                                {f.feature.replace(/_/g, ' ')}
                              </td>
                              <td className="py-2 px-3 font-mono font-semibold">
                                <span className={f.contribution >= 0 ? 'text-rose-600' : 'text-teal-700'}>
                                  {f.contribution >= 0 ? `+${f.contribution.toFixed(4)}` : f.contribution.toFixed(4)}
                                </span>
                              </td>
                              <td className="py-2 px-3 text-slate-600">{f.description}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </Drawer>
    </div>
  )
}
