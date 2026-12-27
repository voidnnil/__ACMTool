<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import MarkdownContent from '@/components/MarkdownContent.vue'
import { getApiErrorMessage } from '@/services/http'
import { llmApi, type ChatMessage } from '@/services/llm'
import { isUnauthorizedApiError } from '@/utils/apiError'

const CHAT_STORAGE_KEY = 'acmtool.chat.messages'
const MAX_STORED_MESSAGES = 50
const MAX_MESSAGE_LENGTH = 4000

const SUGGESTIONS = [
  '总结我最近一周的做题和比赛情况',
  '最近有哪些 AtCoder 比赛？',
  '列出我的重要日期',
] as const

function isChatRole(value: unknown): value is ChatMessage['role'] {
  return value === 'user' || value === 'assistant'
}

function readStoredMessages(): ChatMessage[] {
  try {
    const rawValue = window.sessionStorage.getItem(CHAT_STORAGE_KEY)
    if (!rawValue) {
      return []
    }

    const parsed: unknown = JSON.parse(rawValue)
    if (!Array.isArray(parsed)) {
      return []
    }

    const restored: ChatMessage[] = []
    for (const entry of parsed) {
      if (typeof entry !== 'object' || entry === null) {
        continue
      }
      const { role, content } = entry as { role?: unknown; content?: unknown }
      if (!isChatRole(role) || typeof content !== 'string' || content.trim() === '') {
        continue
      }
      restored.push({ role, content })
    }
    return restored.slice(-MAX_STORED_MESSAGES)
  } catch {
    return []
  }
}

function persistMessages(): void {
  try {
    if (messages.value.length === 0) {
      window.sessionStorage.removeItem(CHAT_STORAGE_KEY)
      return
    }
    window.sessionStorage.setItem(
      CHAT_STORAGE_KEY,
      JSON.stringify(messages.value.slice(-MAX_STORED_MESSAGES)),
    )
  } catch {
    // sessionStorage 不可用时不影响当前会话继续聊天。
  }
}

function clearStoredMessages(): void {
  try {
    window.sessionStorage.removeItem(CHAT_STORAGE_KEY)
  } catch {
    // 忽略存储访问异常。
  }
}

const messages = ref<ChatMessage[]>(readStoredMessages())
const draft = ref('')
const model = ref('deepseek-flash')
const hasApiKey = ref(false)
const isLoadingSettings = ref(true)
const settingsLoadError = ref('')
const isSending = ref(false)
const sendError = ref('')

const messagesEl = ref<HTMLElement | null>(null)
const inputEl = ref<HTMLTextAreaElement | null>(null)

let settingsRequestSerial = 0
let sendRequestSerial = 0

const isChatAvailable = computed(
  () => !isLoadingSettings.value && !settingsLoadError.value && hasApiKey.value,
)

const isComposerLocked = computed(() => !isChatAvailable.value || isSending.value)
const isSendDisabled = computed(() => isComposerLocked.value || draft.value.trim().length === 0)
const isClearDisabled = computed(() => messages.value.length === 0 || isSending.value)

const inputPlaceholder = computed(() => {
  if (isLoadingSettings.value) {
    return '正在加载 API Key 配置…'
  }
  if (settingsLoadError.value) {
    return 'API Key 配置加载失败，请先重试。'
  }
  if (!hasApiKey.value) {
    return '请先在配置页填写 DeepSeek API Key'
  }
  return '输入消息，Enter 发送，Shift+Enter 换行'
})

function trimMessages(): void {
  if (messages.value.length > MAX_STORED_MESSAGES) {
    messages.value = messages.value.slice(-MAX_STORED_MESSAGES)
  }
}

function scrollToBottom(): void {
  const container = messagesEl.value
  if (container) {
    container.scrollTop = container.scrollHeight
  }
}

async function loadSettings(): Promise<void> {
  const currentRequest = settingsRequestSerial + 1
  settingsRequestSerial = currentRequest
  isLoadingSettings.value = true
  settingsLoadError.value = ''

  try {
    const settings = await llmApi.getSettings()
    if (currentRequest !== settingsRequestSerial) {
      return
    }
    hasApiKey.value = settings.has_api_key === true
    if (typeof settings.model === 'string' && settings.model.trim() !== '') {
      model.value = settings.model
    }
  } catch (error) {
    if (currentRequest !== settingsRequestSerial) {
      return
    }
    // 401 由 http 拦截器统一处理登录失效，不在此处展示加载错误。
    if (isUnauthorizedApiError(error)) {
      return
    }
    settingsLoadError.value = getApiErrorMessage(error, '加载 API Key 配置失败，请稍后重试。')
  } finally {
    if (currentRequest === settingsRequestSerial) {
      isLoadingSettings.value = false
    }
  }
}

function handleRetrySettings(): void {
  void loadSettings()
}

function fillSuggestion(suggestion: string): void {
  if (isComposerLocked.value) {
    return
  }
  draft.value = suggestion
  sendError.value = ''
  void nextTick(() => {
    inputEl.value?.focus()
  })
}

function rollbackFailedUserMessage(failedMessage: ChatMessage, text: string): void {
  const index = messages.value.lastIndexOf(failedMessage)
  if (index !== -1) {
    messages.value.splice(index, 1)
  }
  if (draft.value === '') {
    draft.value = text
  }
  persistMessages()
}

async function handleSend(): Promise<void> {
  if (isComposerLocked.value) {
    return
  }

  const text = draft.value.trim()
  if (!text) {
    return
  }

  const currentRequest = sendRequestSerial + 1
  sendRequestSerial = currentRequest
  sendError.value = ''

  const userMessage: ChatMessage = { role: 'user', content: text }
  messages.value.push(userMessage)
  draft.value = ''
  isSending.value = true

  // payload 只包含当前可见消息的 role/content，当前用户消息始终在末尾。
  const payload: ChatMessage[] = messages.value.map(({ role, content }) => ({ role, content }))
  void nextTick(scrollToBottom)

  try {
    const response = await llmApi.chat(payload)
    if (currentRequest !== sendRequestSerial) {
      return
    }
    messages.value.push({ role: 'assistant', content: response.reply })
    trimMessages()
    persistMessages()
    sendError.value = ''
  } catch (error) {
    if (currentRequest !== sendRequestSerial) {
      return
    }
    rollbackFailedUserMessage(userMessage, text)
    if (!isUnauthorizedApiError(error)) {
      sendError.value = getApiErrorMessage(error, '发送消息失败，请稍后重试。')
    }
  } finally {
    if (currentRequest === sendRequestSerial) {
      isSending.value = false
      void nextTick(scrollToBottom)
    }
  }
}

function handleInputKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) {
    return
  }
  event.preventDefault()
  void handleSend()
}

function handleClear(): void {
  if (isClearDisabled.value) {
    return
  }
  messages.value = []
  draft.value = ''
  sendError.value = ''
  clearStoredMessages()
  void nextTick(scrollToBottom)
}

onMounted(() => {
  void loadSettings()
  void nextTick(scrollToBottom)
})

onBeforeUnmount(() => {
  settingsRequestSerial += 1
  sendRequestSerial += 1
})
</script>

<template>
  <div class="page-stack chat-page">
    <header class="page-heading chat-page__heading">
      <h1>AI 助手</h1>
      <p class="chat-page__description">
        用自然语言总结做题和比赛情况、查询 AtCoder 比赛或管理重要日期。当前模型：{{ model }}。
      </p>
    </header>

    <section class="card chat-card" aria-label="AI 助手对话">
      <div class="chat-card__settings">
        <p
          v-if="isLoadingSettings"
          class="chat-settings__loading"
          data-testid="chat-settings-loading"
          role="status"
        >
          正在加载 API Key 配置…
        </p>

        <div v-else-if="settingsLoadError" class="form chat-settings__error">
          <p class="form-message form-message--error" role="alert">{{ settingsLoadError }}</p>
          <div class="form-actions">
            <button
              class="button button--primary"
              type="button"
              data-testid="chat-settings-retry"
              @click="handleRetrySettings"
            >
              重试
            </button>
          </div>
        </div>

        <div
          v-else-if="!hasApiKey"
          class="chat-settings__notice"
          data-testid="chat-key-missing"
          role="status"
        >
          <p class="chat-settings__notice-text">尚未配置 DeepSeek API Key，请先前往配置页填写。</p>
          <RouterLink
            class="button button--primary chat-settings__link"
            :to="{ name: 'settings' }"
            data-testid="chat-settings-link"
          >
            前往配置页
          </RouterLink>
        </div>
      </div>

      <div
        ref="messagesEl"
        class="chat-messages"
        data-testid="chat-messages"
        role="log"
        aria-live="polite"
        aria-label="对话消息"
      >
        <div v-if="messages.length === 0" class="chat-empty">
          <p class="chat-empty__title">你好，我是 ACMTool 的 AI 助手</p>
          <p class="chat-empty__description">
            可以让我帮你总结近期做题与比赛情况、查询未来 AtCoder 比赛，或管理重要日期。
          </p>
          <div class="chat-empty__suggestions" aria-label="示例问题">
            <button
              v-for="suggestion in SUGGESTIONS"
              :key="suggestion"
              class="chat-suggestion"
              type="button"
              data-testid="chat-suggestion"
              :disabled="isComposerLocked"
              @click="fillSuggestion(suggestion)"
            >
              {{ suggestion }}
            </button>
          </div>
        </div>

        <ul v-else class="chat-message-list">
          <li
            v-for="(message, index) in messages"
            :key="index"
            class="chat-message"
            :class="`chat-message--${message.role}`"
            data-testid="chat-message"
            :data-role="message.role"
          >
            <span class="chat-message__role">
              {{ message.role === 'user' ? '你' : 'AI 助手' }}
            </span>
            <div class="chat-message__bubble">
              <MarkdownContent
                v-if="message.role === 'assistant'"
                :content="message.content"
              />
              <p v-else class="chat-message__content">{{ message.content }}</p>
            </div>
          </li>
        </ul>

        <p v-if="isSending" class="chat-thinking" role="status">AI 正在思考…</p>

        <p v-if="sendError" class="form-message form-message--error" role="alert">
          {{ sendError }}
        </p>
      </div>

      <form class="chat-composer" novalidate @submit.prevent="handleSend">
        <div class="chat-composer__field">
          <label class="chat-composer__label" for="chat-message-input">消息内容</label>
          <textarea
            id="chat-message-input"
            ref="inputEl"
            v-model="draft"
            class="chat-composer__textarea chat-input"
            data-testid="chat-message-input"
            name="message"
            rows="3"
            :maxlength="MAX_MESSAGE_LENGTH"
            :placeholder="inputPlaceholder"
            :disabled="isComposerLocked"
            @keydown="handleInputKeydown"
          ></textarea>
        </div>

        <div class="form-actions chat-composer__actions">
          <button
            class="button chat-composer__clear"
            type="button"
            data-testid="chat-clear"
            :disabled="isClearDisabled"
            @click="handleClear"
          >
            清空对话
          </button>
          <button
            class="button button--primary"
            type="submit"
            data-testid="chat-send"
            :disabled="isSendDisabled"
          >
            {{ isSending ? '发送中…' : '发送' }}
          </button>
        </div>
      </form>
    </section>
  </div>
</template>

<style scoped>
.chat-page {
  grid-template-columns: minmax(0, 1fr);
}

.chat-page__heading {
  display: grid;
  gap: 8px;
  min-width: 0;
}

.chat-page__description {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.94rem;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.chat-card {
  display: grid;
  gap: 14px;
  min-width: 0;
}

.chat-card__settings {
  display: grid;
  gap: 10px;
  min-width: 0;
}

.chat-settings__loading {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}

.chat-settings__notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
  min-width: 0;
  padding: 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-primary-soft);
  color: var(--color-text);
  font-size: 0.92rem;
  line-height: 1.55;
}

.chat-settings__notice-text {
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
}

.chat-settings__link {
  flex: none;
  text-decoration: none;
  white-space: nowrap;
}

.chat-messages {
  display: grid;
  gap: 12px;
  align-content: start;
  min-width: 0;
  min-height: 180px;
  max-height: min(58vh, 560px);
  padding: 14px;
  overflow-x: hidden;
  overflow-y: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
  overscroll-behavior: contain;
}

.chat-empty {
  display: grid;
  gap: 10px;
  min-width: 0;
}

.chat-empty__title {
  margin: 0;
  font-size: 1rem;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.chat-empty__description {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.92rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.chat-empty__suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}

.chat-suggestion {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  max-width: 100%;
  min-height: 38px;
  padding: 8px 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 0.88rem;
  line-height: 1.4;
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    color 0.15s ease,
    background-color 0.15s ease;
}

.chat-suggestion:hover:not(:disabled) {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.chat-suggestion:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.chat-message-list {
  display: grid;
  gap: 12px;
  min-width: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.chat-message {
  display: grid;
  gap: 4px;
  justify-items: start;
  min-width: 0;
}

.chat-message--user {
  justify-items: end;
}

.chat-message__role {
  color: var(--color-text-muted);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.4;
}

.chat-message__bubble {
  min-width: 0;
  max-width: min(86%, 680px);
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.chat-message--user .chat-message__bubble {
  border-color: var(--color-border-strong);
  background: var(--color-primary-soft);
}

.chat-message__content {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
  line-height: 1.6;
}

.chat-thinking {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}

.chat-composer {
  display: grid;
  gap: 10px;
  min-width: 0;
}

.chat-composer__field {
  display: grid;
  gap: 7px;
  min-width: 0;
}

.chat-composer__label {
  font-size: 0.92rem;
  font-weight: 600;
}

.chat-composer__textarea {
  width: 100%;
  min-width: 0;
  min-height: 96px;
  max-height: 240px;
  padding: 10px 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  line-height: 1.55;
  resize: vertical;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.chat-composer__textarea::placeholder {
  color: var(--color-text-muted);
}

.chat-composer__textarea:hover:not(:disabled) {
  border-color: var(--color-border-hover);
}

.chat-composer__textarea:focus {
  border-color: var(--color-primary);
  outline: none;
  box-shadow: 0 0 0 4px var(--color-focus);
}

.chat-composer__textarea:disabled {
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  cursor: not-allowed;
}

.chat-composer__actions {
  flex-wrap: wrap;
  gap: 10px;
}

.chat-composer__clear {
  border-color: var(--color-border-strong);
  background: var(--color-surface);
  color: var(--color-text);
}

.chat-composer__clear:hover:not(:disabled) {
  border-color: var(--color-border-hover);
  background: var(--color-surface-subtle);
}
</style>
