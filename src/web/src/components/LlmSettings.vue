<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getApiErrorMessage } from '@/services/http'
import { llmApi, type LlmSettings } from '@/services/llm'
import { isUnauthorizedApiError } from '@/utils/apiError'

const apiKeyInput = ref('')
const model = ref('deepseek-flash')
const hasApiKey = ref(false)
const isLoading = ref(true)
const isSaving = ref(false)
const isClearing = ref(false)
const loadError = ref('')
const errorMessage = ref('')
const successMessage = ref('')

let requestSerial = 0

const isBusy = computed(() => isLoading.value || isSaving.value || isClearing.value)
const isSaveDisabled = computed(() => isBusy.value || apiKeyInput.value.trim().length === 0)
const isClearDisabled = computed(() => isBusy.value || !hasApiKey.value)

function clearFeedback(): void {
  errorMessage.value = ''
  successMessage.value = ''
}

function applySettings(settings: LlmSettings): void {
  hasApiKey.value = settings.has_api_key === true
  if (typeof settings.model === 'string' && settings.model.trim() !== '') {
    model.value = settings.model
  }
}

async function loadSettings(): Promise<void> {
  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  isLoading.value = true
  loadError.value = ''
  clearFeedback()

  try {
    const settings = await llmApi.getSettings()
    if (currentRequest !== requestSerial) {
      return
    }
    applySettings(settings)
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    // 401 由 http 拦截器统一处理登录失效，不在此处展示加载错误。
    if (isUnauthorizedApiError(error)) {
      return
    }
    loadError.value = getApiErrorMessage(error, '加载 API Key 配置失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isLoading.value = false
    }
  }
}

function handleRetry(): void {
  void loadSettings()
}

async function handleSave(): Promise<void> {
  if (isSaveDisabled.value) {
    return
  }

  const apiKey = apiKeyInput.value.trim()
  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  clearFeedback()
  isSaving.value = true

  try {
    const settings = await llmApi.updateSettings(apiKey)
    if (currentRequest !== requestSerial) {
      return
    }
    applySettings(settings)
    apiKeyInput.value = ''
    successMessage.value = 'DeepSeek API Key 已保存。'
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    if (isUnauthorizedApiError(error)) {
      return
    }
    errorMessage.value = getApiErrorMessage(error, '保存 DeepSeek API Key 失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isSaving.value = false
    }
  }
}

async function handleClear(): Promise<void> {
  if (isClearDisabled.value) {
    return
  }

  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  clearFeedback()
  isClearing.value = true

  try {
    const settings = await llmApi.updateSettings(null)
    if (currentRequest !== requestSerial) {
      return
    }
    applySettings(settings)
    apiKeyInput.value = ''
    successMessage.value = '已清除 DeepSeek API Key。'
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    if (isUnauthorizedApiError(error)) {
      return
    }
    errorMessage.value = getApiErrorMessage(error, '清除 DeepSeek API Key 失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isClearing.value = false
    }
  }
}

onMounted(() => {
  void loadSettings()
})

onBeforeUnmount(() => {
  requestSerial += 1
})
</script>

<template>
  <section
    class="card llm-settings"
    data-testid="llm-settings"
    aria-labelledby="llm-settings-title"
  >
    <h2 id="llm-settings-title" class="card-title">DeepSeek API</h2>
    <p class="card-description">
      用于 AI 助手对话。请填写你自己的 DeepSeek 官方 API Key；Key 仅保存在本机数据库，保存后不会在页面回显。API 请求由后端发往 DeepSeek 官方，当前模型：{{ model }}。
    </p>

    <div v-if="loadError" class="form">
      <p class="form-message form-message--error" role="alert">{{ loadError }}</p>
      <div class="form-actions">
        <button
          class="button button--primary"
          type="button"
          data-testid="llm-settings-retry"
          @click="handleRetry"
        >
          重试
        </button>
      </div>
    </div>

    <form v-else class="form" novalidate @submit.prevent="handleSave">
      <p v-if="isLoading" class="llm-settings__loading" role="status">
        正在加载 API Key 配置…
      </p>
      <p
        v-else
        class="llm-settings__status"
        data-testid="llm-settings-status"
        :data-configured="hasApiKey ? 'true' : 'false'"
        role="status"
      >
        {{ hasApiKey ? '已配置 DeepSeek API Key' : '未配置 DeepSeek API Key' }}
      </p>

      <div class="field">
        <label for="settings-deepseek-api-key">DeepSeek API Key</label>
        <input
          id="settings-deepseek-api-key"
          v-model="apiKeyInput"
          data-testid="llm-api-key"
          name="api_key"
          type="password"
          autocomplete="new-password"
          maxlength="255"
          spellcheck="false"
          :placeholder="hasApiKey ? '输入新的 API Key 可替换' : '输入 DeepSeek API Key'"
          :disabled="isBusy"
          @input="clearFeedback"
        />
      </div>

      <p v-if="errorMessage" class="form-message form-message--error" role="alert">
        {{ errorMessage }}
      </p>
      <p v-else-if="successMessage" class="form-message form-message--success" role="status">
        {{ successMessage }}
      </p>

      <div class="form-actions llm-settings__actions">
        <button
          class="button llm-settings__clear-button"
          type="button"
          data-testid="llm-settings-clear"
          :disabled="isClearDisabled"
          @click="handleClear"
        >
          {{ isClearing ? '清除中…' : '清除 API Key' }}
        </button>
        <button
          class="button button--primary"
          type="submit"
          data-testid="llm-settings-save"
          :disabled="isSaveDisabled"
        >
          {{ isSaving ? '保存中…' : '保存 API Key' }}
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.llm-settings__loading,
.llm-settings__status {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}

.llm-settings__actions {
  flex-wrap: wrap;
  gap: 10px;
}

.llm-settings__clear-button {
  border-color: var(--color-border-strong);
  background: var(--color-surface);
  color: var(--color-text);
}

.llm-settings__clear-button:hover:not(:disabled) {
  border-color: var(--color-border-hover);
  background: var(--color-surface-subtle);
}
</style>
