import React, { useState, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { Shield, KeyRound, Lock, Mail, ArrowRight, RefreshCw, AlertCircle, CheckCircle2, ShieldCheck, ArrowLeft } from 'lucide-react'
import { api } from '@/api/endpoints'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

export const LoginPage: React.FC = () => {
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as any)?.from?.pathname || '/'

  // Step 1 vs Step 2 State
  const [step, setStep] = useState<1 | 2>(1)
  const [email, setEmail] = useState<string>('')
  const [password, setPassword] = useState<string>('')
  const [rememberMe, setRememberMe] = useState<boolean>(false)

  // Step 2 2FA State
  const [challengeToken, setChallengeToken] = useState<string>('')
  const [maskedEmail, setMaskedEmail] = useState<string>('')
  const [otp, setOtp] = useState<string>('')
  const [timeLeft, setTimeLeft] = useState<number>(300) // 5 minutes (300 seconds)
  const [resendCooldown, setResendCooldown] = useState<number>(30)

  // Status & Feedback
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [infoMessage, setInfoMessage] = useState<string | null>(null)

  // Check for remembered email on mount
  useEffect(() => {
    const savedEmail = localStorage.getItem('tracex_remembered_email')
    if (savedEmail) {
      setEmail(savedEmail)
      setRememberMe(true)
    }
  }, [])

  // 5-minute Countdown Timer for OTP Expiration
  useEffect(() => {
    if (step !== 2 || timeLeft <= 0) return
    const timer = setInterval(() => {
      setTimeLeft((prev) => Math.max(0, prev - 1))
    }, 1000)
    return () => clearInterval(timer)
  }, [step, timeLeft])

  // Resend cooldown timer
  useEffect(() => {
    if (step !== 2 || resendCooldown <= 0) return
    const timer = setInterval(() => {
      setResendCooldown((prev) => Math.max(0, prev - 1))
    }, 1000)
    return () => clearInterval(timer)
  }, [step, resendCooldown])

  // Step 1: Submit Credentials
  const handleCredentialSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setInfoMessage(null)

    if (!email || !password) {
      setError('Please provide both administrator email and account password.')
      return
    }

    setLoading(true)
    try {
      const res = await api.auth.loginStep1(email, password, rememberMe)
      setChallengeToken(res.data.challenge_token)
      setMaskedEmail(res.data.masked_email)
      setTimeLeft(res.data.expires_in_seconds || 300)
      setResendCooldown(30)
      setStep(2)
      setInfoMessage('Verification code generated. Please check your registered administrator email.')
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Credential validation failed.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  // Step 2: Submit 2FA OTP
  const handleOtpSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    const cleanOtp = otp.trim()
    if (cleanOtp.length !== 6 || !/^\d+$/.test(cleanOtp)) {
      setError('Please enter a valid 6-digit numeric verification code.')
      return
    }

    if (timeLeft <= 0) {
      setError('This verification code has expired. Please request a new code or log in again.')
      return
    }

    setLoading(true)
    try {
      const res = await api.auth.verifyOTP(challengeToken, cleanOtp, rememberMe)
      const token = res.data.session_token

      // Session storage handling
      if (rememberMe) {
        localStorage.setItem('tracex_session_token', token)
        localStorage.setItem('tracex_remembered_email', email.trim().toLowerCase())
      } else {
        sessionStorage.setItem('tracex_session_token', token)
        localStorage.removeItem('tracex_remembered_email')
      }

      // Navigate to dashboard
      navigate(from, { replace: true })
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Two-factor verification failed.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  // Resend OTP
  const handleResend = async () => {
    if (resendCooldown > 0 || loading) return
    setError(null)
    setLoading(true)
    try {
      const res = await api.auth.resendOTP(challengeToken)
      setChallengeToken(res.data.challenge_token)
      setTimeLeft(300)
      setResendCooldown(45)
      setOtp('')
      setInfoMessage('A fresh verification code has been dispatched to your email.')
    } catch (err: any) {
      const msg = err.response?.data?.detail || err.message || 'Could not resend verification code.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const formatTimer = (seconds: number) => {
    const m = Math.floor(seconds / 60)
    const s = seconds % 60
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`
  }

  return (
    <div className="min-h-screen w-screen bg-[#F8FAFC] flex flex-col justify-center items-center p-4 selection:bg-teal-100 selection:text-teal-900">
      <div className="w-full max-w-md space-y-6">
        {/* Institutional Branding */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-teal-700 text-white shadow-md mb-1">
            <Shield className="w-7 h-7" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">TraceX Sentinel 2.0</h1>
          <p className="text-xs font-medium text-slate-500 uppercase tracking-widest">
            Enterprise AML Intelligence & Surveillance Platform
          </p>
        </div>

        {/* Security Card */}
        <div className="bg-white border border-slate-200 rounded-xl shadow-xs p-6 md:p-8 space-y-6">
          <div className="border-b border-slate-100 pb-4">
            <div className="flex items-center justify-between">
              <span className="text-2xs font-bold text-teal-800 bg-teal-50 px-2 py-0.5 rounded border border-teal-200 uppercase tracking-wider flex items-center gap-1">
                <ShieldCheck className="w-3 h-3 text-teal-700" />
                {step === 1 ? 'Step 1 of 2: Primary Authentication' : 'Step 2 of 2: Identity Verification'}
              </span>
              <span className="text-2xs font-mono text-slate-400">NIST SP 800-63B</span>
            </div>
            <h2 className="text-lg font-bold text-slate-900 mt-2">
              {step === 1 ? 'Compliance Officer Sign In' : 'Two-Factor Verification'}
            </h2>
            <p className="text-xs text-slate-500 mt-1">
              {step === 1
                ? 'Enter your institutional credentials to initiate your secure session.'
                : `Enter the 6-digit one-time passcode sent to ${maskedEmail || 'your registered email'}.`}
            </p>
          </div>

          {/* Feedback Alerts */}
          {error && (
            <div className="p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div className="leading-relaxed">{error}</div>
            </div>
          )}

          {infoMessage && !error && (
            <div className="p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-start gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <div className="leading-relaxed">{infoMessage}</div>
            </div>
          )}

          {/* Step 1: Credential Form */}
          {step === 1 && (
            <form onSubmit={handleCredentialSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Administrator Email
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="compliance.officer@institution.bank"
                    className="w-full bg-white border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-700/20 focus:border-teal-700 transition-colors"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Account Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    className="w-full bg-white border border-slate-300 rounded-lg pl-9 pr-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-700/20 focus:border-teal-700 transition-colors"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between pt-1">
                <label className="flex items-center gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-slate-300 text-teal-700 focus:ring-teal-700/20 w-4 h-4"
                  />
                  <span className="text-xs text-slate-600 font-medium">Remember Email</span>
                </label>
                <span className="text-2xs text-slate-400 font-mono">2FA required on every login</span>
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full justify-center py-2.5 text-sm"
                disabled={loading}
                icon={<ArrowRight className="w-4 h-4" />}
              >
                {loading ? 'Validating Credentials...' : 'Authenticate & Request Code'}
              </Button>
            </form>
          )}

          {/* Step 2: 2FA OTP Form */}
          {step === 2 && (
            <form onSubmit={handleOtpSubmit} className="space-y-5">
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-slate-700">
                    6-Digit Security Code (OTP)
                  </label>
                  <span
                    className={`text-xs font-mono font-semibold ${
                      timeLeft < 60 ? 'text-rose-600 animate-pulse' : 'text-slate-600'
                    }`}
                  >
                    Expires in: {formatTimer(timeLeft)}
                  </span>
                </div>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    maxLength={6}
                    autoFocus
                    value={otp}
                    onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                    placeholder="000000"
                    className="w-full bg-white border border-slate-300 rounded-lg pl-9 pr-3 py-2.5 text-center font-mono text-xl tracking-[0.5em] text-slate-900 placeholder:text-slate-300 placeholder:tracking-normal focus:outline-none focus:ring-2 focus:ring-teal-700/20 focus:border-teal-700 transition-colors"
                  />
                </div>
                <p className="text-2xs text-slate-500 mt-1.5 leading-relaxed">
                  Single-use cryptographic passcode (valid for 5 minutes). In local development, the code is printed in your backend terminal and saved to <code className="font-mono text-teal-700 bg-slate-50 px-1 py-0.5 rounded border border-slate-200">logs/dev_email_inbox.log</code>.
                </p>
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full justify-center py-2.5 text-sm"
                disabled={loading || otp.length !== 6 || timeLeft <= 0}
                icon={<ShieldCheck className="w-4 h-4" />}
              >
                {loading ? 'Verifying Identity...' : 'Confirm OTP & Open Platform'}
              </Button>

              <div className="pt-2 flex items-center justify-between text-xs border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => {
                    setStep(1)
                    setOtp('')
                    setError(null)
                  }}
                  className="text-slate-500 hover:text-slate-800 font-medium inline-flex items-center gap-1 transition-colors"
                >
                  <ArrowLeft className="w-3 h-3" /> Back to Login
                </button>

                <button
                  type="button"
                  disabled={resendCooldown > 0 || loading}
                  onClick={handleResend}
                  className="text-teal-700 hover:text-teal-900 disabled:text-slate-400 font-semibold inline-flex items-center gap-1 transition-colors"
                >
                  <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
                  {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : 'Resend Code'}
                </button>
              </div>
            </form>
          )}

          {/* Statutory Notice */}
          <div className="pt-4 border-t border-slate-100 text-2xs text-slate-500 space-y-1 leading-relaxed">
            <p className="font-semibold text-slate-700">🔒 Mandatory Two-Factor Enforcement Policy:</p>
            <p>
              Every single login requires active two-factor verification. Device trust exemptions and persistent cookie bypasses are strictly prohibited in accordance with institutional security policies.
            </p>
          </div>
        </div>

        {/* Audit Readiness Notice */}
        <p className="text-center text-2xs text-slate-400">
          All authentication attempts, failed challenges, and session creations are permanently recorded in the PostgreSQL security audit log (<code className="font-mono text-slate-500">security_audit_logs</code>).
        </p>
      </div>
    </div>
  )
}

