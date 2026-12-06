import React from 'react'
import { cn, getRiskBadgeClass, getStatusBadgeClass } from '@/lib/utils'

interface RiskBadgeProps {
  category: string
  className?: string
}

export const RiskBadge: React.FC<RiskBadgeProps> = ({ category, className }) => {
  const cat = (category || 'LOW').toUpperCase()
  return (
    <span className={cn(getRiskBadgeClass(cat), className)}>
      {cat}
    </span>
  )
}

interface StatusBadgeProps {
  status: string
  className?: string
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, className }) => {
  const st = (status || 'PENDING').toUpperCase()
  return (
    <span className={cn(getStatusBadgeClass(st), className)}>
      {st}
    </span>
  )
}

interface AgreementBadgeProps {
  level?: string
  divergenceScore?: number
  className?: string
}

export const AgreementBadge: React.FC<AgreementBadgeProps> = ({ level, divergenceScore, className }) => {
  const lvl = (level || 'DIVERGENT').toUpperCase()
  let label = 'Divergent Assessment'
  let colorStyle = 'bg-amber-50 text-amber-800 border-amber-200'

  if (lvl.includes('STRONG')) {
    label = 'Strong Consensus'
    colorStyle = 'bg-emerald-50 text-emerald-800 border-emerald-200'
  } else if (lvl.includes('MODERATE') || lvl.includes('PARTIAL')) {
    label = 'Partial Consensus'
    colorStyle = 'bg-teal-50 text-teal-800 border-teal-200'
  }

  return (
    <span className={cn('inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-semibold border font-mono', colorStyle, className)}>
      {label}
      {divergenceScore !== undefined && (
        <span className="opacity-75 text-2xs font-normal">
          (σ={divergenceScore.toFixed(3)})
        </span>
      )}
    </span>
  )
}

interface AnomalyBadgeProps {
  isAnomaly: boolean
  status?: string
  className?: string
}

export const AnomalyBadge: React.FC<AnomalyBadgeProps> = ({ isAnomaly, status = 'NORMAL', className }) => {
  if (isAnomaly) {
    return (
      <span className={cn('inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 font-mono', className)}>
        <span>⚠️ Unusual Activity ({status})</span>
      </span>
    )
  }
  return (
    <span className={cn('inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 font-mono', className)}>
      <span>✓ Normal Baseline Profile</span>
    </span>
  )
}
