import React, { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Clock, Database, ShieldCheck, Activity, LogOut, User as UserIcon } from 'lucide-react'
import { useHealth, useCurrentUser } from '@/api/queries'
import { api } from '@/api/endpoints'
import { cn } from '@/lib/utils'

export const TopHeader: React.FC = () => {
  const location = useLocation()
  const navigate = useNavigate()
  const { data: health } = useHealth()
  const { data: currentUser } = useCurrentUser()
  const [time, setTime] = useState<string>('')
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false)

  const handleLogout = async () => {
    setIsLoggingOut(true)
    try {
      await api.auth.logout()
    } catch {
      // Continue even if network error on logout
    } finally {
      localStorage.removeItem('tracex_session_token')
      sessionStorage.removeItem('tracex_session_token')
      setIsLoggingOut(false)
      navigate('/login', { replace: true })
    }
  }

  useEffect(() => {
    const updateTime = () => {
      const now = new Date()
      setTime(
        now.toLocaleString('en-US', {
          timeZone: 'UTC',
          month: 'short',
          day: '2-digit',
          year: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
        }) + ' UTC'
      )
    }
    updateTime()
    const timer = setInterval(updateTime, 1000)
    return () => clearInterval(timer)
  }, [])

  const getPageTitle = (path: string) => {
    switch (path) {
      case '/': return 'Executive Risk Overview'
      case '/monitoring': return 'Transaction Monitoring & Live Scoring'
      case '/alerts': return 'Alert Management & Review Queue'
      case '/network': return 'Network Intelligence & Entity Flow'
      case '/investigations': return 'Investigations & Case Dossier'
      case '/diagnostics': return 'Restricted Model Diagnostics & Health'
      default: return 'AML Intelligence Platform'
    }
  }

  const isDbOnline = health?.dbStatus === 'connected'

  return (
    <header className="h-16 px-6 lg:px-8 border-b border-slate-200 bg-white flex items-center justify-between z-20 shrink-0">
      <div>
        <h2 className="text-base font-bold text-slate-900 tracking-tight">
          {getPageTitle(location.pathname)}
        </h2>
        <p className="text-xs text-slate-500">
          TraceX Sentinel 2.0 • Transaction Monitoring & Investigation System
        </p>
      </div>

      <div className="flex items-center gap-4">
        {/* System Surveillance Mode */}
        <div className="hidden sm:flex items-center gap-1.5 text-xs text-slate-700 bg-slate-50 px-2.5 py-1 rounded border border-slate-200">
          <Activity className="w-3.5 h-3.5 text-teal-700" />
          <span className="font-semibold text-2xs uppercase tracking-wider text-slate-600">Surveillance: Active</span>
        </div>

        {/* Live Clock */}
        <div className="hidden md:flex items-center gap-1.5 text-xs text-slate-700 font-mono bg-slate-50 px-2.5 py-1 rounded border border-slate-200">
          <Clock className="w-3.5 h-3.5 text-slate-500" />
          <span>{time || 'Loading UTC...'}</span>
        </div>

        {/* Database indicator */}
        <div className="flex items-center gap-2 text-xs text-slate-700 bg-slate-50 px-2.5 py-1 rounded border border-slate-200">
          <Database className="w-3.5 h-3.5 text-teal-700" />
          <span className="font-mono text-2xs text-slate-800">tracex_sentinel</span>
          <span
            className={cn(
              'w-2 h-2 rounded-full shrink-0',
              isDbOnline ? 'bg-emerald-500' : 'bg-red-500'
            )}
            title={isDbOnline ? 'PostgreSQL Connected' : 'PostgreSQL Disconnected'}
          />
        </div>

        {/* Security Environment Badge */}
        <div className="hidden lg:flex items-center gap-1.5 text-xs px-2.5 py-1 rounded bg-teal-50 border border-teal-200 text-teal-800 font-mono font-medium text-2xs">
          <ShieldCheck className="w-3.5 h-3.5 text-teal-700" />
          <span>AUDIT READY</span>
        </div>

        {/* Authenticated Officer Profile */}
        <div className="flex items-center gap-2 pl-2 border-l border-slate-200">
          <div className="hidden sm:flex flex-col text-right">
            <span className="text-xs font-semibold text-slate-900 leading-tight">
              {currentUser?.full_name || 'Compliance Officer'}
            </span>
            <span className="text-2xs font-mono text-teal-700">
              {currentUser?.role || 'ADMIN'}
            </span>
          </div>

          <button
            onClick={handleLogout}
            disabled={isLoggingOut}
            title="Log Out & Invalidate Session"
            className="p-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-rose-50 hover:border-rose-200 hover:text-rose-700 text-slate-600 transition-colors flex items-center gap-1 text-xs font-medium cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden md:inline">Sign Out</span>
          </button>
        </div>
      </div>
    </header>
  )
}
