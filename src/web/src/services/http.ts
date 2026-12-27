import axios from 'axios'

interface HttpAuthConfig {
  getToken: () => string | null
  onUnauthorized: () => void
}

const http = axios.create({
  baseURL: '/api',
  timeout: 15_000,
})

let getToken: HttpAuthConfig['getToken'] = () => null
let onUnauthorized: HttpAuthConfig['onUnauthorized'] = () => {}

export function configureHttpAuth(config: HttpAuthConfig): void {
  getToken = config.getToken
  onUnauthorized = config.onUnauthorized
}

http.interceptors.request.use((request) => {
  const token = getToken()
  if (token) {
    request.headers.Authorization = `Bearer ${token}`
  }
  return request
})

http.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    // 登录接口的 401 表示密码错误，不是登录态失效。
    if (
      axios.isAxiosError(error) &&
      error.response?.status === 401 &&
      error.config?.url !== '/auth/login'
    ) {
      onUnauthorized()
    }
    return Promise.reject(error)
  },
)

function pickBackendMessage(data: unknown): string | null {
  if (typeof data !== 'object' || data === null) {
    return null
  }

  const responseBody = data as Record<string, unknown>
  for (const key of ['message', 'msg'] as const) {
    const value = responseBody[key]
    if (typeof value === 'string' && value.trim()) {
      return value.trim()
    }
  }
  return null
}

export function getApiErrorMessage(error: unknown, fallbackMessage: string): string {
  if (!axios.isAxiosError(error)) {
    return fallbackMessage
  }

  const backendMessage = pickBackendMessage(error.response?.data)
  if (backendMessage) {
    return backendMessage
  }
  if (!error.response) {
    return '无法连接服务器，请检查网络后重试。'
  }
  return fallbackMessage
}

export default http
