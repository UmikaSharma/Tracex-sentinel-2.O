import axios from 'axios'

const BASE_URL = (import.meta as any).env?.VITE_API_BASE_URL ?? 'http://localhost:8000'

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

// Attach session token to all outgoing requests
apiClient.interceptors.request.use((config) => {
  const token =
    localStorage.getItem('tracex_session_token') ||
    sessionStorage.getItem('tracex_session_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (res) => res,
  (err) => {
    // If session has expired or is revoked, clear token and redirect to login
    if (err.response?.status === 401 && !window.location.pathname.startsWith('/login')) {
      localStorage.removeItem('tracex_session_token')
      sessionStorage.removeItem('tracex_session_token')
      window.location.href = '/login'
    }
    if (err.code === 'ECONNABORTED') err.message = 'Request timed out.'
    if (err.code === 'ERR_NETWORK') err.message = `Cannot reach backend at ${BASE_URL}. Ensure FastAPI is running on port 8000.`
    return Promise.reject(err)
  }
)
