import React, { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  LayoutDashboard,
  Activity,
  AlertTriangle,
  Share2,
  FileSearch,
  Server,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react'
import { useHealth } from '@/api/queries'
import { cn } from '@/lib/utils'

export const Sidebar: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false)
  const { data: health, refetch, isFetching } = useHealth()

  const navItems = [
    { name: 'Executive Overview', path: '/', icon: LayoutDashboard },
    { name: 'Transaction Monitoring', path: '/monitoring', icon: Activity },
    { name: 'Alert Management', path: '/alerts', icon: AlertTriangle },
    { name: 'Network Intelligence', path: '/network', icon: Share2 },
    { name: 'Investigations', path: '/investigations', icon: FileSearch },
  ]

  const isOnline = health?.online ?? false

  return (
    <motion.aside
      animate={{ width: collapsed ? 72 : 260 }}
      transition={{ duration: 0.2, ease: 'easeInOut' }}
      className="relative z-30 flex flex-col h-screen bg-white border-r border-slate-200 select-none shrink-0 shadow-sm"
    >
      {/* Brand Header */}
      <div className="flex items-center justify-between px-4 py-4 border-b border-slate-200">
        <div className="flex items-center gap-3 overflow-hidden">
          <div className="p-2 rounded-lg bg-teal-50 border border-teal-200 text-teal-700 shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          {!collapsed && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.15 }}
              className="truncate"
            >
              <h1 className="text-sm font-bold text-slate-900 tracking-tight truncate">
                TraceX Sentinel
              </h1>
              <div className="text-2xs font-semibold text-teal-700 uppercase tracking-wider">
                Enterprise AML v2.0
              </div>
            </motion.div>
          )}
        </div>
      </div>

      {/* Connection Status Pill */}
      {!collapsed && (
        <div className="px-4 py-3 border-b border-slate-100 bg-slate-50/60">
          <div className="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-md bg-white border border-slate-200 shadow-2xs">
            <div className="flex items-center gap-2 truncate">
              <span
                className={cn(
                  'w-2 h-2 rounded-full shrink-0',
                  isOnline ? 'bg-emerald-500' : 'bg-red-500'
                )}
              />
              <span className="text-2xs font-medium text-slate-700 truncate">
                {isOnline ? 'API & Database Online' : 'Backend Disconnected'}
              </span>
            </div>
            <button
              onClick={() => refetch()}
              disabled={isFetching}
              title="Refresh connection status"
              className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors"
            >
              <RefreshCw className={cn('w-3 h-3', isFetching && 'animate-spin')} />
            </button>
          </div>
        </div>
      )}

      {/* Primary Navigation */}
      <div className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        <div className="px-3 mb-2 text-2xs font-bold text-slate-400 uppercase tracking-widest">
          {!collapsed && 'Surveillance Operations'}
        </div>

        {navItems.map((item) => {
          const Icon = item.icon
          return (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === '/'}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-all duration-150',
                  isActive
                    ? 'bg-teal-50 text-teal-800 font-semibold border-l-2 border-teal-700'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
                )
              }
              title={collapsed ? item.name : undefined}
            >
              <Icon className="w-4 h-4 shrink-0 text-slate-500" />
              {!collapsed && <span className="truncate">{item.name}</span>}
            </NavLink>
          )
        })}

        {/* Separator for Restricted Area */}
        <div className="pt-5 px-3">
          <div className="border-t border-slate-200 pt-4">
            <div className="text-2xs font-bold text-slate-400 uppercase tracking-widest mb-2">
              {!collapsed && 'System Governance'}
            </div>
            <NavLink
              to="/diagnostics"
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 px-3 py-2 rounded-md text-xs font-medium transition-all duration-150',
                  isActive
                    ? 'bg-amber-50 text-amber-800 font-semibold border-l-2 border-amber-600'
                    : 'text-slate-500 hover:text-slate-800 hover:bg-slate-50'
                )
              }
              title={collapsed ? 'Restricted Diagnostics' : undefined}
            >
              <Server className="w-3.5 h-3.5 shrink-0 text-slate-400" />
              {!collapsed && <span className="truncate">Restricted Diagnostics</span>}
            </NavLink>
          </div>
        </div>
      </div>

      {/* Collapse Toggle Footer */}
      <div className="p-3 border-t border-slate-200 flex items-center justify-between bg-slate-50/50">
        {!collapsed && (
          <div className="text-2xs text-slate-400 pl-2 font-mono font-medium">
            CONFIDENTIAL AML
          </div>
        )}
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="p-1.5 rounded-md text-slate-500 hover:text-slate-900 hover:bg-slate-200 transition-colors ml-auto"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
        </button>
      </div>
    </motion.aside>
  )
}
