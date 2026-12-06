export interface Transaction {
  transaction_id: string
  sender_id: string
  receiver_id: string
  amount: string | number
  currency: string
  timestamp: string
  payment_type: string
}

export interface RiskFactor {
  feature: string
  contribution: number
  description: string
}

export interface ConsensusMetrics {
  agreement_level: 'STRONG_CONSENSUS' | 'MODERATE_AGREEMENT' | 'DIVERGENT'
  divergence_score: number
  models_alerting: number
  total_models: number
}

export interface AnomalyDetectionResult {
  isolation_forest_anomaly_score: number
  is_anomaly: boolean
  anomaly_status: 'NORMAL' | 'ELEVATED' | 'SEVERE_NOVEL_ANOMALY'
}

export interface ScoreResponse {
  transaction_id: string
  risk_score: number
  risk_category: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  alert_triggered: boolean
  alert_id: string | null
  alert_threshold: number
  model_version: string
  consensus: ConsensusMetrics | null
  anomaly_detection: AnomalyDetectionResult | null
  top_risk_factors: RiskFactor[]
  limitations: string[]
  timestamp: string
}

export interface Alert {
  alert_id: string
  transaction_id: string
  risk_score: number
  risk_category: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  alert_triggered: boolean
  reasons: RiskFactor[] | string | null
  timestamp: string
  review_status: 'PENDING' | 'REVIEWED' | 'ESCALATED' | 'DISMISSED'
  model_version: string
}

export interface ScoreRequest {
  transaction_id: string
  sender_id: string
  receiver_id: string
  amount: number
  currency: string
  timestamp: string
  payment_type: string
  sender_tx_count_24h?: number
  sender_vol_sum_24h?: number
}

export type RiskCategory = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type AlertStatus = 'PENDING' | 'REVIEWED' | 'ESCALATED' | 'DISMISSED'


export interface InvestigationNote {
  note_id: string
  alert_id: string
  transaction_id: string
  content: string
  created_at: string
  updated_at: string
  author: string
}

export interface UserProfile {
  user_id: string
  email: string
  full_name: string
  role: string
  is_active: boolean
}

export interface LoginStep1Response {
  status: 'OTP_REQUIRED'
  challenge_token: string
  masked_email: string
  expires_in_seconds: number
  message: string
}

export interface VerifyOTPResponse {
  status: 'AUTHENTICATED'
  session_token: string
  token_type: string
  expires_at: string
  user: UserProfile
}

export interface SecurityAuditLog {
  log_id: string
  user_id?: string | null
  email?: string | null
  event_type: string
  status: string
  details?: string | null
  ip_address?: string | null
  user_agent?: string | null
  timestamp: string
}
