import React from 'react'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from 'recharts'
import { RiskFactor } from '@/types'

interface ShapAttributionChartProps {
  factors: RiskFactor[]
}

export const ShapAttributionChart: React.FC<ShapAttributionChartProps> = ({ factors }) => {
  const data = factors.slice(0, 8).map((f) => {
    const cleanName = f.feature.replace(/_/g, ' ')
    const titleCase = cleanName.charAt(0).toUpperCase() + cleanName.slice(1)
    return {
      feature: titleCase,
      contribution: Number(f.contribution.toFixed(4)),
      description: f.description,
    }
  })

  const CustomTooltip = ({ active, payload }: any) => {
    if (active && payload && payload.length) {
      const item = payload[0].payload
      const isPositive = item.contribution >= 0
      return (
        <div className="bg-white border border-slate-200 px-3 py-2.5 rounded-md shadow-md max-w-xs">
          <div className="text-xs font-semibold text-slate-900">{item.feature}</div>
          <div className="text-xs mt-1 font-mono">
            Attribution Impact:{' '}
            <span className={isPositive ? 'text-rose-600 font-semibold' : 'text-teal-700 font-semibold'}>
              {isPositive ? `+${item.contribution}` : item.contribution}
            </span>
          </div>
          <div className="text-2xs text-slate-500 mt-1 border-t border-slate-100 pt-1 leading-snug">
            {item.description}
          </div>
        </div>
      )
    }
    return null
  }

  if (data.length === 0) {
    return (
      <div className="h-56 w-full flex items-center justify-center text-xs text-slate-400">
        No risk factor attributions available
      </div>
    )
  }

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          layout="vertical"
          data={data}
          margin={{ top: 5, right: 30, left: 100, bottom: 5 }}
        >
          <XAxis
            type="number"
            stroke="#64748B"
            fontSize={10}
            tickLine={false}
            axisLine={{ stroke: '#E2E8F0' }}
          />
          <YAxis
            type="category"
            dataKey="feature"
            stroke="#475569"
            fontSize={11}
            tickLine={false}
            axisLine={{ stroke: '#E2E8F0' }}
            width={120}
          />
          <Tooltip content={<CustomTooltip />} />
          <ReferenceLine x={0} stroke="#CBD5E1" strokeWidth={1} />
          <Bar dataKey="contribution" radius={[0, 4, 4, 0]}>
            {data.map((entry, index) => (
              <Cell
                key={`cell-${index}`}
                fill={entry.contribution >= 0 ? '#DC2626' : '#0D9488'}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
