<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ImportantDate } from '@/services/importantDates'
import { getApiErrorMessage } from '@/services/http'
import { formatChineseDate } from '@/utils/activityHeatmap'
import { isUnauthorizedApiError } from '@/utils/apiError'

interface Feedback {
  type: 'error' | 'success'
  message: string
}

interface NameValidation {
  name: string
  error: string
}

const MAX_NAME_LENGTH = 120

const props = defineProps<{
  date: string
  importantDates: ImportantDate[]
  loading: boolean
  createImportantDate: (payload: { date: string; name: string }) => Promise<ImportantDate>
  updateImportantDate: (
    id: number,
    payload: { date?: string; name?: string },
  ) => Promise<ImportantDate>
  deleteImportantDate: (id: number) => Promise<void>
}>()

const emit = defineEmits<{
  (event: 'close'): void
}>()

const newName = ref('')
const editingId = ref<number | null>(null)
const editingName = ref('')
const isMutating = ref(false)
const feedback = ref<Feedback | null>(null)

const dayDates = computed(() =>
  props.importantDates
    .filter((importantDate) => importantDate.date === props.date)
    .sort((left, right) => left.id - right.id),
)

const controlsDisabled = computed(() => props.loading || isMutating.value)

function validateName(rawName: string): NameValidation {
  const name = rawName.trim()
  if (!name) {
    return { name, error: '请输入重要日期名称。' }
  }
  if (name.length > MAX_NAME_LENGTH) {
    return { name, error: `重要日期名称不能超过 ${MAX_NAME_LENGTH} 个字符。` }
  }
  return { name, error: '' }
}

function setFeedback(type: Feedback['type'], message: string): void {
  feedback.value = { type, message }
}

function clearFeedback(): void {
  feedback.value = null
}

function startEditing(importantDate: ImportantDate): void {
  if (controlsDisabled.value) {
    return
  }
  editingId.value = importantDate.id
  editingName.value = importantDate.name
  clearFeedback()
}

function cancelEditing(): void {
  if (isMutating.value) {
    return
  }
  editingId.value = null
  editingName.value = ''
  clearFeedback()
}

async function handleAdd(): Promise<void> {
  if (controlsDisabled.value) {
    return
  }
  const validation = validateName(newName.value)
  if (validation.error) {
    setFeedback('error', validation.error)
    return
  }

  clearFeedback()
  isMutating.value = true
  try {
    await props.createImportantDate({
      date: props.date,
      name: validation.name,
    })
    newName.value = ''
    setFeedback('success', '已添加重要日期。')
  } catch (error) {
    if (!isUnauthorizedApiError(error)) {
      setFeedback('error', getApiErrorMessage(error, '添加重要日期失败，请稍后重试。'))
    }
  } finally {
    isMutating.value = false
  }
}

async function saveEditing(importantDate: ImportantDate): Promise<void> {
  if (controlsDisabled.value) {
    return
  }
  const validation = validateName(editingName.value)
  if (validation.error) {
    setFeedback('error', validation.error)
    return
  }

  clearFeedback()
  isMutating.value = true
  try {
    await props.updateImportantDate(importantDate.id, {
      name: validation.name,
    })
    editingId.value = null
    editingName.value = ''
    setFeedback('success', '已保存修改。')
  } catch (error) {
    if (!isUnauthorizedApiError(error)) {
      setFeedback('error', getApiErrorMessage(error, '保存重要日期失败，请稍后重试。'))
    }
  } finally {
    isMutating.value = false
  }
}

async function removeDate(importantDate: ImportantDate): Promise<void> {
  if (controlsDisabled.value) {
    return
  }

  clearFeedback()
  isMutating.value = true
  try {
    await props.deleteImportantDate(importantDate.id)
    if (editingId.value === importantDate.id) {
      editingId.value = null
      editingName.value = ''
    }
    setFeedback('success', '已删除重要日期。')
  } catch (error) {
    if (!isUnauthorizedApiError(error)) {
      setFeedback('error', getApiErrorMessage(error, '删除重要日期失败，请稍后重试。'))
    }
  } finally {
    isMutating.value = false
  }
}
</script>

<template>
  <section
    class="important-date-editor"
    data-testid="important-date-editor"
    aria-labelledby="important-date-editor-title"
    :aria-busy="isMutating"
  >
    <header class="important-date-editor__header">
      <h4 id="important-date-editor-title" class="important-date-editor__title">
        重要日期 · {{ formatChineseDate(date) }}
      </h4>
      <button
        type="button"
        class="important-date-editor__button important-date-editor__close"
        data-testid="important-date-close"
        :disabled="isMutating"
        @click="emit('close')"
      >
        关闭
      </button>
    </header>

    <p
      v-if="feedback"
      class="form-message important-date-editor__feedback"
      :class="
        feedback.type === 'error'
          ? 'form-message--error'
          : 'form-message--success'
      "
      :role="feedback.type === 'error' ? 'alert' : 'status'"
    >
      {{ feedback.message }}
    </p>

    <ul v-if="dayDates.length > 0" class="important-date-editor__list">
      <li
        v-for="importantDate in dayDates"
        :key="importantDate.id"
        class="important-date-editor__row"
        data-testid="important-date-row"
        :data-important-date-id="importantDate.id"
      >
        <form
          v-if="editingId === importantDate.id"
          class="important-date-editor__edit-form"
          @submit.prevent="saveEditing(importantDate)"
        >
          <div class="important-date-editor__rename-field">
            <label
              class="important-date-editor__field-label"
              :for="`important-date-rename-${importantDate.id}`"
            >
              改名
            </label>
            <input
              :id="`important-date-rename-${importantDate.id}`"
              v-model="editingName"
              type="text"
              class="important-date-editor__input"
              data-testid="important-date-rename-input"
              :maxlength="MAX_NAME_LENGTH"
              :disabled="controlsDisabled"
              autocomplete="off"
            />
          </div>
          <div class="important-date-editor__row-actions">
            <button
              type="submit"
              class="important-date-editor__button important-date-editor__button--primary"
              data-testid="important-date-save"
              :disabled="controlsDisabled"
            >
              保存
            </button>
            <button
              type="button"
              class="important-date-editor__button"
              data-testid="important-date-cancel"
              :disabled="controlsDisabled"
              @click="cancelEditing"
            >
              取消
            </button>
            <button
              type="button"
              class="important-date-editor__button important-date-editor__button--danger"
              data-testid="important-date-delete"
              :disabled="controlsDisabled"
              @click="removeDate(importantDate)"
            >
              删除
            </button>
          </div>
        </form>

        <template v-else>
          <span class="important-date-editor__name">{{ importantDate.name }}</span>
          <div class="important-date-editor__row-actions">
            <button
              type="button"
              class="important-date-editor__button"
              data-testid="important-date-edit"
              :disabled="controlsDisabled"
              @click="startEditing(importantDate)"
            >
              编辑
            </button>
            <button
              type="button"
              class="important-date-editor__button important-date-editor__button--danger"
              data-testid="important-date-delete"
              :disabled="controlsDisabled"
              @click="removeDate(importantDate)"
            >
              删除
            </button>
          </div>
        </template>
      </li>
    </ul>

    <p v-else-if="!loading" class="important-date-editor__empty">
      该日期暂无重要日期，可在下方添加。
    </p>

    <form class="important-date-editor__add" @submit.prevent="handleAdd">
      <label class="important-date-editor__add-label" for="important-date-new-name">
        添加重要日期
      </label>
      <div class="important-date-editor__add-row">
        <input
          id="important-date-new-name"
          v-model="newName"
          type="text"
          class="important-date-editor__input"
          data-testid="important-date-input"
          :maxlength="MAX_NAME_LENGTH"
          placeholder="输入重要日期名称"
          :disabled="controlsDisabled"
          autocomplete="off"
        />
        <button
          type="submit"
          class="important-date-editor__button important-date-editor__button--primary"
          data-testid="important-date-add"
          :disabled="controlsDisabled"
        >
          添加
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.important-date-editor {
  display: grid;
  gap: 12px;
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
}

.important-date-editor__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 6px 12px;
  min-width: 0;
}

.important-date-editor__title {
  margin: 0;
  font-size: 0.94rem;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.important-date-editor__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: 0.82rem;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease,
    opacity 0.15s ease;
}

.important-date-editor__button:hover:not(:disabled) {
  border-color: var(--color-border-hover);
  background: var(--color-surface-subtle);
}

.important-date-editor__button:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.important-date-editor__button--primary {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: #ffffff;
}

.important-date-editor__button--primary:hover:not(:disabled) {
  border-color: var(--color-primary-hover);
  background: var(--color-primary-hover);
}

.important-date-editor__button--danger {
  border-color: var(--color-danger-border);
  background: var(--color-danger-bg);
  color: var(--color-danger);
}

.important-date-editor__button--danger:hover:not(:disabled) {
  border-color: var(--color-danger);
  background: var(--color-danger-bg);
}

.important-date-editor__close {
  min-height: 30px;
  padding: 0 10px;
  font-size: 0.78rem;
}

.important-date-editor__feedback {
  margin: 0;
  font-size: 0.86rem;
}

.important-date-editor__list {
  display: grid;
  gap: 8px;
  min-width: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.important-date-editor__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
}

.important-date-editor__name {
  flex: 1 1 160px;
  min-width: 0;
  font-size: 0.9rem;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.important-date-editor__row-actions {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.important-date-editor__row-actions .important-date-editor__button {
  min-height: 32px;
  padding: 0 10px;
  font-size: 0.8rem;
}

.important-date-editor__edit-form {
  display: grid;
  flex: 1 1 100%;
  gap: 8px;
  min-width: 0;
}

.important-date-editor__rename-field {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.important-date-editor__field-label {
  color: var(--color-text-muted);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.4;
}

.important-date-editor__input {
  width: 100%;
  min-width: 0;
  min-height: 40px;
  padding: 0 11px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  font-size: 0.88rem;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.important-date-editor__input:hover:not(:disabled) {
  border-color: var(--color-border-hover);
}

.important-date-editor__input:focus {
  border-color: var(--color-primary);
  outline: none;
  box-shadow: 0 0 0 4px var(--color-focus);
}

.important-date-editor__input:disabled {
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  cursor: not-allowed;
}

.important-date-editor__empty {
  margin: 0;
  padding: 10px 12px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  color: var(--color-text-muted);
  font-size: 0.84rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.important-date-editor__add {
  display: grid;
  gap: 6px;
  min-width: 0;
  padding-top: 10px;
  border-top: 1px solid var(--color-border);
}

.important-date-editor__add-label {
  color: var(--color-text-muted);
  font-size: 0.8rem;
  font-weight: 600;
  line-height: 1.4;
}

.important-date-editor__add-row {
  display: flex;
  flex-wrap: wrap;
  align-items: stretch;
  gap: 8px;
  min-width: 0;
}

.important-date-editor__add-row .important-date-editor__input {
  flex: 1 1 180px;
}

.important-date-editor__add-row .important-date-editor__button {
  min-height: 40px;
  padding: 0 16px;
}

@media (max-width: 640px) {
  .important-date-editor {
    padding: 12px;
  }

  .important-date-editor__add-row .important-date-editor__button {
    flex: 1 1 100%;
  }
}

@media (prefers-reduced-motion: reduce) {
  .important-date-editor__button,
  .important-date-editor__input {
    transition: none;
  }
}
</style>
