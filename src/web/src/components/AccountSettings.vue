<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { activityApi, type ActivityAccounts } from '@/services/activity'
import { getApiErrorMessage } from '@/services/http'

const luoguUidInput = ref('')
const atcoderHandleInput = ref('')
const savedAccounts = ref<ActivityAccounts>({
  luogu_uid: null,
  atcoder_handle: null,
})

const isLoading = ref(true)
const isSaving = ref(false)
const loadError = ref('')
const errorMessage = ref('')
const successMessage = ref('')

let loadRequestSerial = 0

function normalizeAccountValue(value: string): string | null {
  const trimmed = value.trim()
  return trimmed ? trimmed : null
}

function normalizeAccounts(accounts: ActivityAccounts): ActivityAccounts {
  return {
    luogu_uid: accounts.luogu_uid === null ? null : normalizeAccountValue(accounts.luogu_uid),
    atcoder_handle:
      accounts.atcoder_handle === null ? null : normalizeAccountValue(accounts.atcoder_handle),
  }
}

const normalizedInput = computed<ActivityAccounts>(() => ({
  luogu_uid: normalizeAccountValue(luoguUidInput.value),
  atcoder_handle: normalizeAccountValue(atcoderHandleInput.value),
}))

const hasUnsavedChanges = computed(
  () =>
    normalizedInput.value.luogu_uid !== savedAccounts.value.luogu_uid ||
    normalizedInput.value.atcoder_handle !== savedAccounts.value.atcoder_handle,
)

const isSaveDisabled = computed(
  () => isLoading.value || isSaving.value || !hasUnsavedChanges.value,
)

function clearFeedback(): void {
  errorMessage.value = ''
  successMessage.value = ''
}

function applyAccounts(accounts: ActivityAccounts): void {
  savedAccounts.value = normalizeAccounts(accounts)
  luoguUidInput.value = accounts.luogu_uid ?? ''
  atcoderHandleInput.value = accounts.atcoder_handle ?? ''
}

async function loadAccounts(): Promise<void> {
  const currentRequest = loadRequestSerial + 1
  loadRequestSerial = currentRequest
  isLoading.value = true
  loadError.value = ''
  clearFeedback()

  try {
    const accounts = await activityApi.getAccounts()
    if (currentRequest !== loadRequestSerial) {
      return
    }
    applyAccounts(accounts)
  } catch (error) {
    if (currentRequest !== loadRequestSerial) {
      return
    }
    // 401 由 http 拦截器统一处理登录失效，不在此处展示加载错误。
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      return
    }
    loadError.value = getApiErrorMessage(error, '加载账号配置失败，请稍后重试。')
  } finally {
    if (currentRequest === loadRequestSerial) {
      isLoading.value = false
    }
  }
}

function handleRetry(): void {
  void loadAccounts()
}

async function handleSave(): Promise<void> {
  if (isSaveDisabled.value) {
    return
  }

  const payload = normalizedInput.value
  clearFeedback()
  isSaving.value = true

  try {
    const updatedAccounts = await activityApi.updateAccounts(payload)
    applyAccounts(updatedAccounts)
    successMessage.value = '账号配置已保存。'
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error, '保存账号配置失败，请稍后重试。')
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  void loadAccounts()
})

onBeforeUnmount(() => {
  loadRequestSerial += 1
})
</script>

<template>
  <section
    class="card account-settings"
    data-testid="account-settings"
    aria-labelledby="account-settings-title"
  >
    <h2 id="account-settings-title" class="card-title">做题账号</h2>
    <p class="card-description">
      配置后由定时同步任务抓取；修改账号会清除该来源已抓取的旧数据。
    </p>

    <div v-if="loadError" class="form">
      <p class="form-message form-message--error" role="alert">{{ loadError }}</p>
      <div class="form-actions">
        <button
          class="button button--primary"
          type="button"
          data-testid="account-settings-retry"
          @click="handleRetry"
        >
          重试
        </button>
      </div>
    </div>

    <form v-else class="form" novalidate @submit.prevent="handleSave">
      <p v-if="isLoading" class="account-settings__loading" role="status">
        正在加载账号配置…
      </p>

      <div class="field">
        <label for="settings-luogu-uid">洛谷 UID</label>
        <input
          id="settings-luogu-uid"
          v-model="luoguUidInput"
          name="luogu_uid"
          type="text"
          inputmode="numeric"
          placeholder="例如 898989"
          autocomplete="off"
          :disabled="isLoading || isSaving"
          @input="clearFeedback"
        />
      </div>

      <div class="field">
        <label for="settings-atcoder-handle">AtCoder 用户名</label>
        <input
          id="settings-atcoder-handle"
          v-model="atcoderHandleInput"
          name="atcoder_handle"
          type="text"
          placeholder="例如 voidname"
          autocomplete="off"
          :disabled="isLoading || isSaving"
          @input="clearFeedback"
        />
      </div>

      <p v-if="errorMessage" class="form-message form-message--error" role="alert">
        {{ errorMessage }}
      </p>
      <p v-else-if="successMessage" class="form-message form-message--success" role="status">
        {{ successMessage }}
      </p>

      <div class="form-actions">
        <button
          class="button button--primary"
          type="submit"
          data-testid="account-settings-save"
          :disabled="isSaveDisabled"
        >
          {{ isSaving ? '保存中…' : '保存账号' }}
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.account-settings__loading {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}
</style>
