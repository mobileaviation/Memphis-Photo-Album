import axios from 'axios'
import { storage } from './lib/storage'

export const TOKEN_KEY = 'memphis.token'
export const USER_KEY = 'memphis.user'

export function faceCropUrl(id) {
  return `${APP_BASE}api/faces/${encodeURIComponent(id)}/crop?token=${encodeURIComponent(storage.getItem(TOKEN_KEY) || '')}`
}

// Vite injects the deployment base path (for example /photos/).
export const APP_BASE = import.meta.env.BASE_URL || '/'

const api = axios.create({
  baseURL: `${APP_BASE}api`,
  timeout: 120000,
})

api.interceptors.request.use((config) => {
    const token = storage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    const isLogin = error.config?.url?.includes('/auth/login')
    if (status === 401 && !isLogin) {
      storage.removeItem(TOKEN_KEY)
      storage.removeItem(USER_KEY)
      const loginPath = `${APP_BASE}login`
      if (!window.location.pathname.startsWith(loginPath)) {
        window.location.assign(`${loginPath}?expired=1`)
      }
    }
    return Promise.reject(error)
  },
)

export function mediaUrl(photoId, kind = 'thumb') {
  const token = storage.getItem(TOKEN_KEY) || ''
  return `${APP_BASE}api/photos/${photoId}/${kind}?token=${encodeURIComponent(token)}`
}

export function apiError(error) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item.msg || item.detail || 'Invalid value').join(', ')
  }
  if (error?.code === 'ECONNABORTED') return 'The request took too long. Please try again.'
  if (!error?.response) return 'Cannot reach the server. Is the API running?'
  return error.message || 'Something went wrong.'
}

export default api
