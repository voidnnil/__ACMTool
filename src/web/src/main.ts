import { createApp } from 'vue'
import App from '@/App.vue'
import router from '@/router'
import { pinia } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { configureHttpAuth } from '@/services/http'
import '@/assets/main.css'

const app = createApp(App)
app.use(pinia)

const authStore = useAuthStore(pinia)

configureHttpAuth({
  getToken: () => authStore.token,
  onUnauthorized: () => {
    const wasAuthenticated = authStore.isAuthenticated
    const currentRoute = router.currentRoute.value
    authStore.clearSession()

    if (wasAuthenticated && currentRoute.meta.requiresAuth) {
      void router.replace({
        name: 'login',
        query: { redirect: currentRoute.fullPath },
      })
    }
  },
})

app.use(router)

void router.isReady().then(() => {
  app.mount('#app')
})
