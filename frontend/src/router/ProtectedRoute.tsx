import React from 'react'
import { Navigate, useLocation, Outlet } from 'react-router-dom'
import { useCurrentUser } from '@/api/queries'
import { Shield } from 'lucide-react'

export const ProtectedRoute: React.FC = () => {
  const location = useLocation()
  const token =
    typeof window !== 'undefined'
      ? localStorage.getItem('tracex_session_token') || sessionStorage.getItem('tracex_session_token')
      : null

  if (!token) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  const { data: user, isLoading, isError } = useCurrentUser()

  if (isLoading) {
    return (
      <div className="min-h-screen w-screen bg-[#F8FAFC] flex flex-col items-center justify-center p-4">
        <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-teal-700 text-white shadow-md mb-4 animate-pulse">
          <Shield className="w-6 h-6" />
        </div>
        <div className="text-sm font-semibold text-slate-800">Verifying Identity & Security Session...</div>
        <div className="text-xs text-slate-500 mt-1">TraceX Sentinel 2.0 Enterprise Gatekeeper</div>
      </div>
    )
  }

  if (isError || !user) {
    localStorage.removeItem('tracex_session_token')
    sessionStorage.removeItem('tracex_session_token')
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return <Outlet />
}

