<script setup lang="ts">
import { ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { authApi } from '@/services/auth'
import { getApiErrorMessage } from '@/services/http'
import AccountSettings from '@/components/AccountSettings.vue'
import HeatmapColorSettings from '@/components/HeatmapColorSettings.vue'
import LlmSettings from '@/components/LlmSettings.vue'

const authStore = useAuthStore()

const profileUsername = ref(authStore.username)
const isSavingUsername = ref(false)
const usernameError = ref('')
const usernameSuccess = ref('')

const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const isChangingPassword = ref(false)
const passwordError = ref('')
const passwordSuccess = ref('')

function clearUsernameFeedback(): void {
  usernameError.value = ''
  usernameSuccess.value = ''
}

function clearPasswordFeedback(): void {
  passwordError.value = ''
  passwordSuccess.value = ''
}

async function handleUsernameSubmit(): Promise<void> {
  if (isSavingUsername.value) {
    return
  }

  const nextUsername = profileUsername.value.trim()
  if (!nextUsername) {
    usernameError.value = '请输入用户名。'
    usernameSuccess.value = ''
    return
  }
  if (nextUsername === authStore.username) {
    return
  }

  usernameError.value = ''
  usernameSuccess.value = ''
  isSavingUsername.value = true

  try {
    const updatedUser = await authApi.updateUsername(nextUsername)
    authStore.setUsername(updatedUser.username)
    profileUsername.value = updatedUser.username
    usernameSuccess.value = '用户名已修改。'
  } catch (error) {
    usernameError.value = getApiErrorMessage(error, '修改用户名失败，请稍后重试。')
  } finally {
    isSavingUsername.value = false
  }
}

async function handlePasswordSubmit(): Promise<void> {
  if (isChangingPassword.value) {
    return
  }

  passwordError.value = ''
  passwordSuccess.value = ''

  if (!currentPassword.value || !newPassword.value || !confirmPassword.value) {
    passwordError.value = '请完整填写当前密码、新密码和确认新密码。'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    passwordError.value = '两次输入的新密码不一致。'
    return
  }

  isChangingPassword.value = true

  try {
    await authApi.updatePassword({
      current_password: currentPassword.value,
      new_password: newPassword.value,
    })
    currentPassword.value = ''
    newPassword.value = ''
    confirmPassword.value = ''
    passwordSuccess.value = '密码已修改。'
  } catch (error) {
    passwordError.value = getApiErrorMessage(error, '修改密码失败，请稍后重试。')
  } finally {
    isChangingPassword.value = false
  }
}
</script>

<template>
  <div class="page-stack">
    <header class="page-heading">
      <h1>配置</h1>
    </header>

    <section class="card" aria-labelledby="username-section-title">
      <h2 id="username-section-title" class="card-title">修改用户名</h2>
      <p class="card-description">修改后，首页会展示新的用户名。</p>

      <form class="form" novalidate @submit.prevent="handleUsernameSubmit">
        <div class="field">
          <label for="settings-username">用户名</label>
          <input
            id="settings-username"
            v-model.trim="profileUsername"
            name="username"
            type="text"
            autocomplete="username"
            required
            :disabled="isSavingUsername"
            @input="clearUsernameFeedback"
          />
        </div>

        <p v-if="usernameError" class="form-message form-message--error" role="alert">
          {{ usernameError }}
        </p>
        <p v-else-if="usernameSuccess" class="form-message form-message--success" role="status">
          {{ usernameSuccess }}
        </p>

        <div class="form-actions">
          <button
            class="button button--primary"
            type="submit"
            :disabled="
              isSavingUsername ||
              profileUsername.length === 0 ||
              profileUsername === authStore.username
            "
          >
            {{ isSavingUsername ? '保存中…' : '保存用户名' }}
          </button>
        </div>
      </form>
    </section>

    <section class="card" aria-labelledby="password-section-title">
      <h2 id="password-section-title" class="card-title">修改密码</h2>
      <p class="card-description">输入当前密码验证身份后，设置新的访问密码。</p>

      <form class="form" novalidate @submit.prevent="handlePasswordSubmit">
        <div class="field">
          <label for="current-password">当前密码</label>
          <input
            id="current-password"
            v-model="currentPassword"
            name="current_password"
            type="password"
            autocomplete="current-password"
            required
            :disabled="isChangingPassword"
            @input="clearPasswordFeedback"
          />
        </div>

        <div class="field">
          <label for="new-password">新密码</label>
          <input
            id="new-password"
            v-model="newPassword"
            name="new_password"
            type="password"
            autocomplete="new-password"
            required
            :disabled="isChangingPassword"
            @input="clearPasswordFeedback"
          />
        </div>

        <div class="field">
          <label for="confirm-password">确认新密码</label>
          <input
            id="confirm-password"
            v-model="confirmPassword"
            name="confirm_password"
            type="password"
            autocomplete="new-password"
            required
            :disabled="isChangingPassword"
            @input="clearPasswordFeedback"
          />
        </div>

        <p v-if="passwordError" class="form-message form-message--error" role="alert">
          {{ passwordError }}
        </p>
        <p v-else-if="passwordSuccess" class="form-message form-message--success" role="status">
          {{ passwordSuccess }}
        </p>

        <div class="form-actions">
          <button
            class="button button--primary"
            type="submit"
            :disabled="
              isChangingPassword ||
              !currentPassword ||
              !newPassword ||
              !confirmPassword
            "
          >
            {{ isChangingPassword ? '修改中…' : '修改密码' }}
          </button>
        </div>
      </form>
    </section>

    <AccountSettings />
    <HeatmapColorSettings />
    <LlmSettings />
  </div>
</template>
