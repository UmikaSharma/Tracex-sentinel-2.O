import React, { useState, useMemo } from 'react'
import {
  Share2,
  Search,
  ArrowUpRight,
  ArrowDownLeft,
  Scale,
  Users,
  Info,
} from 'lucide-react'
import { useTransactions } from '@/api/queries'
import { Card, KPICard } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Input'
import { NetworkGraph } from '@/components/charts/NetworkGraph'
import { formatCurrency, formatTimestamp } from '@/lib/utils'

export const NetworkPage: React.FC = () => {
  const { data: transactions = [], isLoading } = useTransactions(0, 100)
  const [selectedAccount, setSelectedAccount] = useState<string>('')
  const [searchAccount, setSearchAccount] = useState<string>('')

  // Aggregate account statistics from authentic transactions
  const accountStats = useMemo(() => {
    const map = new Map<
      string,
      {
        sentVol: number
        recvVol: number
        sentCount: number
        recvCount: number
        counterparties: Set<string>
      }
    >()

    transactions.forEach((tx) => {
      const s = tx.sender_id
      const r = tx.receiver_id
      const amt = typeof tx.amount === 'string' ? parseFloat(tx.amount) : tx.amount

      if (!map.has(s)) {
        map.set(s, { sentVol: 0, recvVol: 0, sentCount: 0, recvCount: 0, counterparties: new Set() })
      }
      const sData = map.get(s)!
      sData.sentVol += amt
      sData.sentCount += 1
      sData.counterparties.add(r)

      if (!map.has(r)) {
        map.set(r, { sentVol: 0, recvVol: 0, sentCount: 0, recvCount: 0, counterparties: new Set() })
      }
      const rData = map.get(r)!
      rData.recvVol += amt
      rData.recvCount += 1
      rData.counterparties.add(s)
    })

    return map
  }, [transactions])

  const accountList = useMemo(() => {
    return Array.from(accountStats.keys()).sort()
  }, [accountStats])

  // Select top hub account by default if none selected
  const activeAccount = useMemo(() => {
    if (selectedAccount && accountStats.has(selectedAccount)) {
      return selectedAccount
    }
    let topAcc = ''
    let maxTx = -1
    accountStats.forEach((stats, acc) => {
      const total = stats.sentCount + stats.recvCount
      if (total > maxTx) {
        maxTx = total
        topAcc = acc
      }
    })
    return topAcc || accountList[0] || ''
  }, [selectedAccount, accountStats, accountList])

  const activeStats = activeAccount ? accountStats.get(activeAccount) : null
  const outflow = activeStats?.sentVol || 0
  const inflow = activeStats?.recvVol || 0
  const netPosition = inflow - outflow
  const counterpartyCount = activeStats?.counterparties.size || 0

  // Direct counterparty transaction history
  const counterpartyHistory = useMemo(() => {
    if (!activeAccount) return []
    return transactions.filter(
      (tx) => tx.sender_id === activeAccount || tx.receiver_id === activeAccount
    )
  }, [transactions, activeAccount])

  return (
    <div className="space-y-6">
      {/* Account Selector and Search Panel */}
      <Card>
        <div className="flex items-center gap-2 mb-4 text-xs font-bold text-slate-500 uppercase tracking-wider">
          <Search className="w-3.5 h-3.5 text-teal-700" />
          <span>Focal Entity Selector</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Input
            label="Search Entity / Account ID"
            placeholder="e.g. 8000EBD30"
            value={searchAccount}
            onChange={(e) => {
              setSearchAccount(e.target.value)
              if (accountStats.has(e.target.value)) {
                setSelectedAccount(e.target.value)
              }
            }}
          />
          <Select
            label="Select Monitored Account"
            value={activeAccount}
            onChange={(e) => setSelectedAccount(e.target.value)}
            options={accountList.map((acc) => ({
              value: acc,
              label: `${acc} (${(accountStats.get(acc)?.sentCount || 0) + (accountStats.get(acc)?.recvCount || 0)} transactions)`,
            }))}
          />
        </div>
      </Card>

      {/* Selected Account Dossier Tiles */}
      {activeAccount && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <KPICard
            title="Total Outflow (Sent)"
            value={formatCurrency(outflow)}
            subtitle={`${activeStats?.sentCount || 0} outbound transfers`}
            stripeColor="#1E3A5F"
            icon={<ArrowUpRight className="w-4 h-4 text-slate-700" />}
          />
          <KPICard
            title="Total Inflow (Received)"
            value={formatCurrency(inflow)}
            subtitle={`${activeStats?.recvCount || 0} inbound transfers`}
            stripeColor="#059669"
            icon={<ArrowDownLeft className="w-4 h-4 text-emerald-600" />}
          />
          <KPICard
            title="Net Flow Position"
            value={formatCurrency(netPosition)}
            subtitle="Inflow minus outflow balance"
            stripeColor={netPosition < 0 ? '#DC2626' : '#059669'}
            icon={<Scale className="w-4 h-4 text-slate-500" />}
          />
          <KPICard
            title="Connected Counterparties"
            value={counterpartyCount}
            subtitle="Direct transaction partners"
            stripeColor="#0F766E"
            icon={<Users className="w-4 h-4 text-teal-700" />}
          />
        </div>
      )}

      {/* Interactive Network Graph */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Share2 className="w-4 h-4 text-teal-700" />
              Counterparty Network Topology
            </h3>
            <p className="text-2xs text-slate-500">
              Interactive 2D graph of transaction flows. Red = Selected entity, Teal = Hub entity, Navy = Originator, Green = Beneficiary. Click any node to focus.
            </p>
          </div>
        </div>

        {isLoading ? (
          <div className="h-96 w-full flex items-center justify-center text-xs text-slate-500">
            Building graph topology from monitored transactions...
          </div>
        ) : (
          <NetworkGraph
            transactions={transactions}
            selectedAccount={activeAccount}
            onSelectAccount={(acc) => setSelectedAccount(acc)}
          />
        )}
      </Card>

      {/* Counterparty Transaction History */}
      <Card>
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Direct Counterparty Transaction History
            </h3>
            <p className="text-2xs text-slate-500">
              Transactions involving focal entity:{' '}
              <strong className="font-mono text-teal-700">{activeAccount}</strong>
            </p>
          </div>
          <span className="text-2xs font-mono text-slate-500 bg-slate-100 px-2 py-0.5 rounded">
            {counterpartyHistory.length} records
          </span>
        </div>

        {counterpartyHistory.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-500">
            No transactions found for the selected entity.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600 text-xs font-semibold">
                  <th className="py-2.5 px-3">Transaction ID</th>
                  <th className="py-2.5 px-3">Direction</th>
                  <th className="py-2.5 px-3">Counterparty Account</th>
                  <th className="py-2.5 px-3">Amount</th>
                  <th className="py-2.5 px-3">Currency</th>
                  <th className="py-2.5 px-3">Payment Rail</th>
                  <th className="py-2.5 px-3">Timestamp (UTC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {counterpartyHistory.map((tx) => {
                  const isOutbound = tx.sender_id === activeAccount
                  const counterparty = isOutbound ? tx.receiver_id : tx.sender_id
                  return (
                    <tr key={tx.transaction_id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-medium">{tx.transaction_id}</td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`inline-flex items-center gap-1 text-2xs font-semibold px-2 py-0.5 rounded font-mono ${
                            isOutbound
                              ? 'bg-slate-100 text-slate-800 border border-slate-200'
                              : 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                          }`}
                        >
                          {isOutbound ? 'OUTBOUND →' : 'INBOUND ←'}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-semibold">{counterparty}</td>
                      <td className="py-2.5 px-3 font-mono text-xs text-slate-900 font-bold">
                        {formatCurrency(tx.amount)}
                      </td>
                      <td className="py-2.5 px-3 text-xs text-slate-700">{tx.currency}</td>
                      <td className="py-2.5 px-3">
                        <span className="text-2xs text-slate-700 px-2 py-0.5 rounded bg-slate-100 border border-slate-200">
                          {tx.payment_type}
                        </span>
                      </td>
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

      {/* Scope Disclosure */}
      <div className="p-4 rounded-lg bg-white border border-slate-200 text-xs text-slate-500 flex items-start gap-3 leading-relaxed shadow-2xs">
        <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
        <div>
          <strong className="text-slate-800 font-semibold">Graph Scope & Capabilities Notice:</strong> This network view visualizes genuine transaction paths present in the active monitored sample in PostgreSQL. Deep multi-hop graph expansion across historical clearing networks requires dedicated graph database integration (e.g. Neo4j or Amazon Neptune).
        </div>
      </div>
    </div>
  )
}
