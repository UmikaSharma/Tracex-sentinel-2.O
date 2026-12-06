import React, { useState } from 'react'
import { Transaction } from '@/types'
import { formatCurrency } from '@/lib/utils'

interface NetworkGraphProps {
  transactions: Transaction[]
  selectedAccount?: string
  onSelectAccount?: (account: string) => void
}

interface Node {
  id: string
  x: number
  y: number
  inDegree: number
  outDegree: number
  volume: number
  role: 'originator' | 'beneficiary' | 'hub' | 'selected'
}

interface Edge {
  source: string
  target: string
  amount: number
  paymentType: string
  txId: string
}

export const NetworkGraph: React.FC<NetworkGraphProps> = ({
  transactions,
  selectedAccount,
  onSelectAccount,
}) => {
  const [hoveredEdge, setHoveredEdge] = useState<Edge | null>(null)
  const [hoveredNode, setHoveredNode] = useState<string | null>(null)

  // Build graph data structure
  const nodeMap = new Map<string, { inDegree: number; outDegree: number; volume: number }>()
  const edges: Edge[] = []

  let relevantTx = transactions
  if (selectedAccount && selectedAccount.trim()) {
    const acc = selectedAccount.trim()
    const matched = transactions.filter((t) => t.sender_id === acc || t.receiver_id === acc)
    if (matched.length > 0) {
      relevantTx = matched
    }
  }

  // Limit to top 50 transactions for responsive SVG rendering
  relevantTx = relevantTx.slice(0, 50)

  relevantTx.forEach((tx) => {
    const s = tx.sender_id
    const r = tx.receiver_id
    const amt = typeof tx.amount === 'string' ? parseFloat(tx.amount) : tx.amount

    if (!nodeMap.has(s)) nodeMap.set(s, { inDegree: 0, outDegree: 0, volume: 0 })
    if (!nodeMap.has(r)) nodeMap.set(r, { inDegree: 0, outDegree: 0, volume: 0 })

    const sNode = nodeMap.get(s)!
    sNode.outDegree += 1
    sNode.volume += amt

    const rNode = nodeMap.get(r)!
    rNode.inDegree += 1
    rNode.volume += amt

    edges.push({
      source: s,
      target: r,
      amount: amt,
      paymentType: tx.payment_type,
      txId: tx.transaction_id,
    })
  })

  const width = 800
  const height = 480
  const centerX = width / 2
  const centerY = height / 2

  const nodeArray = Array.from(nodeMap.entries())
  const totalNodes = nodeArray.length

  const nodes: Node[] = nodeArray.map(([id, stats], idx) => {
    const isSelected = selectedAccount && id === selectedAccount.trim()
    let role: Node['role'] = 'originator'
    if (isSelected) {
      role = 'selected'
    } else if (stats.inDegree > 0 && stats.outDegree > 0) {
      role = 'hub'
    } else if (stats.inDegree > 0) {
      role = 'beneficiary'
    }

    let x = centerX
    let y = centerY

    if (isSelected) {
      x = centerX
      y = centerY
    } else {
      const angle = (idx / totalNodes) * 2 * Math.PI
      const radius = isSelected ? 0 : Math.min(width, height) * 0.38 + (idx % 2 === 0 ? 20 : -20)
      x = centerX + radius * Math.cos(angle)
      y = centerY + radius * Math.sin(angle)
    }

    return {
      id,
      x,
      y,
      inDegree: stats.inDegree,
      outDegree: stats.outDegree,
      volume: stats.volume,
      role,
    }
  })

  const nodePositions = new Map<string, { x: number; y: number }>()
  nodes.forEach((n) => nodePositions.set(n.id, { x: n.x, y: n.y }))

  const getNodeColor = (role: Node['role']) => {
    switch (role) {
      case 'selected': return '#DC2626' // Red
      case 'hub': return '#0F766E'      // Teal
      case 'originator': return '#1E3A5F' // Slate Navy
      case 'beneficiary': return '#059669' // Emerald
    }
  }

  return (
    <div className="relative w-full overflow-hidden rounded-lg bg-white border border-slate-200 p-4 shadow-sm">
      {/* Legend & Stats */}
      <div className="absolute top-4 left-4 z-10 flex flex-wrap gap-3 text-xs bg-white/95 backdrop-blur-xs p-2.5 rounded-md border border-slate-200 shadow-sm">
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-red-600" />
          <span className="text-slate-700 font-medium">Selected</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-teal-700" />
          <span className="text-slate-700 font-medium">Hub Entity</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-slate-800" />
          <span className="text-slate-700 font-medium">Originator</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-emerald-600" />
          <span className="text-slate-700 font-medium">Beneficiary</span>
        </div>
      </div>

      {/* Hover Card */}
      {hoveredEdge && (
        <div className="absolute bottom-4 left-4 z-10 bg-white border border-slate-200 p-3 rounded-md shadow-xl text-xs max-w-xs">
          <div className="text-slate-900 font-semibold">Transaction Flow</div>
          <div className="font-mono text-teal-700 font-semibold mt-1">
            {hoveredEdge.source} → {hoveredEdge.target}
          </div>
          <div className="mt-1 text-slate-600">
            Amount: <span className="font-bold text-slate-900">{formatCurrency(hoveredEdge.amount)}</span>
          </div>
          <div className="text-slate-400 text-2xs mt-0.5">
            Type: {hoveredEdge.paymentType} • ID: {hoveredEdge.txId}
          </div>
        </div>
      )}

      {/* SVG Canvas */}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto select-none bg-slate-50/50 rounded"
        style={{ minHeight: '440px' }}
      >
        <defs>
          <marker
            id="arrow"
            viewBox="0 0 10 10"
            refX="22"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#94A3B8" />
          </marker>
          <marker
            id="arrow-active"
            viewBox="0 0 10 10"
            refX="22"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#0F766E" />
          </marker>
        </defs>

        {/* Edges */}
        {edges.map((edge, idx) => {
          const sPos = nodePositions.get(edge.source)
          const tPos = nodePositions.get(edge.target)
          if (!sPos || !tPos) return null

          const isHovered =
            hoveredEdge?.txId === edge.txId ||
            hoveredNode === edge.source ||
            hoveredNode === edge.target

          return (
            <line
              key={`edge-${idx}`}
              x1={sPos.x}
              y1={sPos.y}
              x2={tPos.x}
              y2={tPos.y}
              stroke={isHovered ? '#0F766E' : '#CBD5E1'}
              strokeWidth={isHovered ? 2.5 : 1.2}
              strokeOpacity={isHovered ? 0.95 : 0.6}
              markerEnd={isHovered ? 'url(#arrow-active)' : 'url(#arrow)'}
              className="transition-all duration-150 cursor-pointer"
              onMouseEnter={() => setHoveredEdge(edge)}
              onMouseLeave={() => setHoveredEdge(null)}
            />
          )
        })}

        {/* Nodes */}
        {nodes.map((node) => {
          const isSelected = selectedAccount && node.id === selectedAccount.trim()
          const isHovered = hoveredNode === node.id
          const radius = isSelected ? 18 : Math.min(22, 10 + node.inDegree + node.outDegree * 2)

          return (
            <g
              key={node.id}
              className="cursor-pointer"
              onClick={() => onSelectAccount && onSelectAccount(node.id)}
              onMouseEnter={() => setHoveredNode(node.id)}
              onMouseLeave={() => setHoveredNode(null)}
            >
              {/* Outer halo if selected */}
              {isSelected && (
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={radius + 6}
                  fill="none"
                  stroke="#DC2626"
                  strokeWidth="2"
                  strokeDasharray="4 3"
                />
              )}

              {/* Node Circle */}
              <circle
                cx={node.x}
                cy={node.y}
                r={radius}
                fill={getNodeColor(node.role)}
                stroke="#FFFFFF"
                strokeWidth={2.5}
                className="transition-transform duration-150 hover:scale-110 drop-shadow-sm"
              />

              {/* Node ID label */}
              <text
                x={node.x}
                y={node.y + radius + 12}
                textAnchor="middle"
                fill={isHovered || isSelected ? '#0F172A' : '#64748B'}
                fontSize="10"
                fontFamily="JetBrains Mono, monospace"
                fontWeight={isHovered || isSelected ? '600' : '400'}
                className="pointer-events-none"
              >
                {node.id.length > 8 ? node.id.slice(-6) : node.id}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
