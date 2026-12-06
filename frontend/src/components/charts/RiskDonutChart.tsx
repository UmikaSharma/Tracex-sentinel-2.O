import React from 'react'
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from 'recharts'
import { getRiskColor } from '@/lib/utils'

interface RiskDonutChartProps {
  data: Array<{ name: string; value: number }>
}

export const RiskDonutChart: React.FC<RiskDonutChartProps> = ({ data }) => {
  const filtered = data.filter((d) => d.value > 0)
  const displayData = filtered.length > 0 ? filtered : [{ name: 'NO DATA', value: 1 }]

  const CustomTooltip = ({ active, payload }: any) => {
    if (active && payload && payload.length) {
      const item = payload[0]
      return (
        <div className="bg-white border border-slate-200 px-3 py-2 rounded-md shadow-md">
          <div className="text-xs font-semibold text-slate-900">{item.name}</div>
          <div className="text-xs text-slate-600 mt-0.5">
            Alerts: <span className="font-mono text-slate-900 font-semibold">{item.value}</span>
          </div>
        </div>
      )
    }
    return null
  }

  return (
    <div className="h-64 w-full flex items-center justify-center">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={displayData}
            cx="50%"
            cy="50%"
            innerRadius={62}
            outerRadius={88}
            paddingAngle={3}
            dataKey="value"
          >
            {displayData.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={entry.name === 'NO DATA' ? '#E2E8F0' : getRiskColor(entry.name)}
                stroke="#FFFFFF"
                strokeWidth={2}
              />
            ))}
          </Pie>
          <Tooltip content={<CustomTooltip />} />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
