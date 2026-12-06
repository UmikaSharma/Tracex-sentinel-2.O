import React from 'react'
import { cn } from '@/lib/utils'

interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  children: React.ReactNode
  className?: string
  hover?: boolean
}

export const Card: React.FC<CardProps> = ({ children, className, hover = false, ...props }) => {
  return (
    <div
      className={cn(
        'bg-white border border-slate-200 rounded-lg p-5 shadow-sm',
        hover && 'transition-all duration-200 hover:border-slate-300 hover:shadow-md',
        className
      )}
      {...props}
    >
      {children}
    </div>
  )
}

export const CardHeader: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className, ...props }) => (
  <div className={cn('flex flex-col space-y-1.5 pb-4 border-b border-slate-100', className)} {...props} />
)

export const CardTitle: React.FC<React.HTMLAttributes<HTMLHeadingElement>> = ({ className, ...props }) => (
  <h3 className={cn('text-base font-semibold leading-none tracking-tight text-slate-900', className)} {...props} />
)

export const CardDescription: React.FC<React.HTMLAttributes<HTMLParagraphElement>> = ({ className, ...props }) => (
  <p className={cn('text-xs text-slate-500', className)} {...props} />
)

export const CardContent: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className, ...props }) => (
  <div className={cn('pt-4', className)} {...props} />
)

interface KPICardProps {
  title: string
  value: string | number
  subtitle?: string
  stripeColor?: string
  icon?: React.ReactNode
  trend?: {
    value: string
    positive?: boolean
  }
  className?: string
}

export const KPICard: React.FC<KPICardProps> = ({
  title,
  value,
  subtitle,
  stripeColor,
  icon,
  trend,
  className,
}) => {
  return (
    <div
      className={cn(
        'relative overflow-hidden bg-white border border-slate-200 rounded-lg p-5 shadow-sm transition-all duration-200 hover:border-slate-300 hover:shadow-md',
        className
      )}
    >
      {stripeColor && (
        <div
          className="absolute top-0 left-0 right-0 h-1"
          style={{ backgroundColor: stripeColor }}
        />
      )}
      <div className="flex items-start justify-between">
        <div className="min-w-0 pr-3">
          <div className="text-2xs font-bold text-slate-500 uppercase tracking-wider mb-1 truncate">
            {title}
          </div>
          <div className="text-2xl font-bold text-slate-900 tracking-tight">
            {value}
          </div>
          {subtitle && (
            <div className="text-xs text-slate-500 mt-1 truncate">
              {subtitle}
            </div>
          )}
          {trend && (
            <div className={cn('text-xs mt-2 font-medium flex items-center gap-1', trend.positive ? 'text-emerald-600' : 'text-rose-600')}>
              <span>{trend.positive ? '↑' : '↓'}</span>
              <span>{trend.value}</span>
            </div>
          )}
        </div>
        {icon && (
          <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-slate-600 shrink-0">
            {icon}
          </div>
        )}
      </div>
    </div>
  )
}
