import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { authApi } from '@/services/auth'
import { getApiErrorMessage } from '@/services/http'

const TOKEN_STORAGE_KEY = 'acmtool.access_token'
const USERNAME_STORAGE_KEY = 'acmtool.username'

function readStoredValue(storageKey: string): string {
  return window.localStorage.getItem(storageKey) ?? ''
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(readStoredValue(TOKEN_STORAGE_KEY))
  const username = ref(readStoredValue(USERNAME_STORAGE_KEY))
  const isInitialized = ref(false)
  const isSessionVerified = ref(false)
  const initializationError = ref('')

  let initializationPromise: Promise<void> | null = null

  const isAuthenticated = computed(() => token.value !== '' && isSessionVerified.value)

  function setUsername(nextUsername: string): void {
    username.value = nextUsername
    window.localStorage.setItem(USERNAME_STORAGE_KEY, nextUsername)
  }

  function persistSession(accessToken: string, currentUsername: string): void {
    token.value = accessToken
    username.value = currentUsername
    window.localStorage.setItem(TOKEN_STORAGE_KEY, accessToken)
    window.localStorage.setItem(USERNAME_STORAGE_KEY, currentUsername)
    isSessionVerified.value = true
    initializationError.value = ''
  }

  function clearSession(): void {
    token.value = ''
    username.value = ''
    isSessionVerified.value = false
    window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    window.localStorage.removeItem(USERNAME_STORAGE_KEY)
  }

  async function initialize(): Promise<void> {
    if (isInitialized.value) {
      return
    }

    if (!initializationPromise) {
      initializationPromise = (async () => {
        initializationError.value = ''
        if (!token.value) {
          return
        }

        try {
          const currentUser = await authApi.getCurrentUser()
          setUsername(currentUser.username)
          isSessionVerified.value = true
        } catch (error) {
          // 401 由响应拦截器负责清理；其它错误只让本次会话处于未验证状态。
          initializationError.value = getApiErrorMessage(error, '无法验证登录状态，请重新登录。')
        }
      })().finally(() => {
        isInitialized.value = true
        initializationPromise = null
      })
    }

    await initializationPromise
  }

  async function login(password: string): Promise<void> {
    initializationError.value = ''
    const session = await authApi.login(password)
    persistSession(session.access_token, session.username)
    isInitialized.value = true
  }

  return {
    token,
    username,
    isInitialized,
    initializationError,
    isAuthenticated,
    initialize,
    login,
    clearSession,
    setUsername,
  }
})
