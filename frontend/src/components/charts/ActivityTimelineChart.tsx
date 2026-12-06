import React from 'react'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { Transaction } from '@/types'

interface ActivityTimelineChartProps {
  transactions: Transaction[]
}

export const ActivityTimelineChart: React.FC<ActivityTimelineChartProps> = ({ transactions }) => {
  const timeMap = new Map<string, number>()

  transactions.forEach((tx) => {
    try {
      const d = new Date(tx.timestamp)
      if (!isNaN(d.getTime())) {
        const bucket = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')} ${String(d.getUTCHours()).padStart(2, '0')}:00`
        timeMap.set(bucket, (timeMap.get(bucket) || 0) + 1)
      }
    } catch {
      // Ignore unparseable
    }
  })

  const data = Array.from(timeMap.entries())
    .map(([time, count]) => ({ time, count }))
    .sort((a, b) => a.time.localeCompare(b.time))

  const CustomTooltip = ({ active, payload }: any) => {
    if (active && payload && payload.length) {
      const item = payload[0].payload
      return (
        <div className="bg-white border border-slate-200 px-3 py-2 rounded-md shadow-md">
          <div className="text-xs text-slate-500 font-mono">{item.time} UTC</div>
          <div className="text-xs text-slate-900 mt-1 font-semibold">
            Throughput: <span className="font-mono text-teal-700">{item.count} transactions</span>
          </div>
        </div>
      )
    }
    return null
  }

  if (data.length === 0) {
    return (
      <div className="h-64 w-full flex items-center justify-center text-xs text-slate-400">
        No transaction timestamp data available
      </div>
    )
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="areaGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#0F766E" stopOpacity={0.25} />
              <stop offset="95%" stopColor="#0F766E" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <XAxis
            dataKey="time"
            stroke="#64748B"
            fontSize={10}
            tickLine={false}
            axisLine={{ stroke: '#E2E8F0' }}
            tickFormatter={(val) => val.split(' ')[1] || val}
          />
          <YAxis
            stroke="#64748B"
            fontSize={10}
            tickLine={false}
            axisLine={{ stroke: '#E2E8F0' }}
            allowDecimals={false}
          />
          <Tooltip content={<CustomTooltip />} />
          <Area
            type="monotone"
            dataKey="count"
            stroke="#0F766E"
            strokeWidth={2}
            fillOpacity={1}
            fill="url(#areaGradient)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
