<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { getApiErrorMessage } from '@/services/http'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const password = ref('')
const errorMessage = ref('')
const isSubmitting = ref(false)

function getSafeRedirect(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null
  }
  if (!value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) {
    return null
  }
  if (
    value === '/login' ||
    value.startsWith('/login?') ||
    value.startsWith('/login#') ||
    value.startsWith('/login/')
  ) {
    return null
  }
  return value
}

async function handleSubmit(): Promise<void> {
  if (isSubmitting.value) {
    return
  }
  if (!password.value) {
    errorMessage.value = '请输入密码。'
    return
  }

  errorMessage.value = ''
  isSubmitting.value = true

  try {
    await authStore.login(password.value)
    await router.replace(getSafeRedirect(route.query.redirect) ?? { name: 'home' })
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error, '登录失败，请稍后重试。')
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <section class="login-card" aria-labelledby="login-title">
    <p class="login-card__brand">ACMTool</p>
    <h1 id="login-title" class="login-card__title">登录</h1>
    <p class="login-card__subtitle">输入访问密码，继续使用 ACMTool。</p>

    <form class="form" novalidate @submit.prevent="handleSubmit">
      <div class="field">
        <label for="login-password">密码</label>
        <input
          id="login-password"
          v-model="password"
          name="password"
          type="password"
          autocomplete="current-password"
          autofocus
          required
          :disabled="isSubmitting"
          :aria-invalid="Boolean(errorMessage || authStore.initializationError)"
          :aria-describedby="errorMessage || authStore.initializationError ? 'login-error' : undefined"
        />
      </div>

      <p
        v-if="errorMessage || authStore.initializationError"
        id="login-error"
        class="form-message form-message--error"
        role="alert"
      >
        {{ errorMessage || authStore.initializationError }}
      </p>

      <button class="button button--primary button--block" type="submit" :disabled="isSubmitting">
        {{ isSubmitting ? '登录中…' : '登录' }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.login-card {
  width: 100%;
  max-width: 420px;
  padding: 36px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
}

.login-card__brand {
  margin: 0 0 18px;
  color: var(--color-primary);
  font-size: 0.92rem;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.login-card__title {
  margin: 0;
  font-size: 1.8rem;
  line-height: 1.25;
}

.login-card__subtitle {
  margin: 8px 0 28px;
  color: var(--color-text-muted);
  font-size: 0.95rem;
  line-height: 1.65;
}

@media (max-width: 480px) {
  .login-card {
    padding: 28px 22px;
  }
}
</style>
