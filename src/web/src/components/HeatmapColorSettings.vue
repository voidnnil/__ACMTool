<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { getApiErrorMessage } from '@/services/http'
import { heatmapColorsApi, type HeatmapColors } from '@/services/heatmapColors'
import {
  buildHeatmapPalette,
  DEFAULT_HEATMAP_HIGH_COLOR,
  DEFAULT_HEATMAP_LOW_COLOR,
  DEFAULT_HEATMAP_PALETTE,
  isValidHeatmapHexColor,
  type HeatmapPalette,
} from '@/utils/heatmapPalette'

const lowColorInput = ref(DEFAULT_HEATMAP_LOW_COLOR)
const highColorInput = ref(DEFAULT_HEATMAP_HIGH_COLOR)
const savedColors = ref<HeatmapColors>({
  low_color: null,
  high_color: null,
})

const isLoading = ref(true)
const isSaving = ref(false)
const isResetting = ref(false)
const loadError = ref('')
const errorMessage = ref('')
const successMessage = ref('')

let requestSerial = 0

function isUnauthorizedError(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 401
}

function clearFeedback(): void {
  errorMessage.value = ''
  successMessage.value = ''
}

function parseColorsResponse(colors: HeatmapColors): HeatmapColors {
  const { low_color: lowColor, high_color: highColor } = colors
  if (lowColor === null && highColor === null) {
    return { low_color: null, high_color: null }
  }
  if (
    typeof lowColor !== 'string' ||
    typeof highColor !== 'string' ||
    !isValidHeatmapHexColor(lowColor) ||
    !isValidHeatmapHexColor(highColor)
  ) {
    throw new Error('Invalid heatmap colors response')
  }
  return {
    low_color: lowColor.toLowerCase(),
    high_color: highColor.toLowerCase(),
  }
}

function applyColorsFromServer(colors: HeatmapColors): void {
  const normalized = parseColorsResponse(colors)
  savedColors.value = normalized
  if (normalized.low_color === null || normalized.high_color === null) {
    lowColorInput.value = DEFAULT_HEATMAP_LOW_COLOR
    highColorInput.value = DEFAULT_HEATMAP_HIGH_COLOR
    return
  }
  lowColorInput.value = normalized.low_color
  highColorInput.value = normalized.high_color
}

const isUsingDefault = computed(
  () => savedColors.value.low_color === null && savedColors.value.high_color === null,
)

const hasUnsavedChanges = computed(() => {
  if (isUsingDefault.value) {
    return (
      lowColorInput.value !== DEFAULT_HEATMAP_LOW_COLOR ||
      highColorInput.value !== DEFAULT_HEATMAP_HIGH_COLOR
    )
  }
  return (
    lowColorInput.value !== savedColors.value.low_color ||
    highColorInput.value !== savedColors.value.high_color
  )
})

const isFormDisabled = computed(
  () => isLoading.value || isSaving.value || isResetting.value,
)

const isSaveDisabled = computed(
  () => isFormDisabled.value || !hasUnsavedChanges.value,
)

const isResetDisabled = computed(
  () =>
    isFormDisabled.value ||
    (isUsingDefault.value && !hasUnsavedChanges.value),
)

const previewPalette = computed<HeatmapPalette>(() => {
  if (isUsingDefault.value && !hasUnsavedChanges.value) {
    return DEFAULT_HEATMAP_PALETTE
  }
  return buildHeatmapPalette(lowColorInput.value, highColorInput.value)
})

function readColorInputValue(event: Event): string | null {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) {
    return null
  }
  const color = target.value.toLowerCase()
  return isValidHeatmapHexColor(color) ? color : null
}

function handleLowColorInput(event: Event): void {
  const color = readColorInputValue(event)
  if (!color) {
    return
  }
  lowColorInput.value = color
  clearFeedback()
}

function handleHighColorInput(event: Event): void {
  const color = readColorInputValue(event)
  if (!color) {
    return
  }
  highColorInput.value = color
  clearFeedback()
}

async function loadColors(): Promise<void> {
  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  isLoading.value = true
  loadError.value = ''
  clearFeedback()

  try {
    const colors = await heatmapColorsApi.getColors()
    if (currentRequest !== requestSerial) {
      return
    }
    applyColorsFromServer(colors)
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    // 401 由 http 拦截器统一处理登录失效，不在此处展示加载错误。
    if (isUnauthorizedError(error)) {
      return
    }
    loadError.value = getApiErrorMessage(error, '加载颜色配置失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isLoading.value = false
    }
  }
}

function handleRetry(): void {
  void loadColors()
}

async function handleSave(): Promise<void> {
  if (isSaveDisabled.value) {
    return
  }

  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  clearFeedback()
  isSaving.value = true

  try {
    const updatedColors = await heatmapColorsApi.updateColors({
      low_color: lowColorInput.value,
      high_color: highColorInput.value,
    })
    if (currentRequest !== requestSerial) {
      return
    }
    applyColorsFromServer(updatedColors)
    successMessage.value = '热力图颜色已保存。'
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    if (isUnauthorizedError(error)) {
      return
    }
    errorMessage.value = getApiErrorMessage(error, '保存热力图颜色失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isSaving.value = false
    }
  }
}

async function handleReset(): Promise<void> {
  if (isResetDisabled.value) {
    return
  }

  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  clearFeedback()
  isResetting.value = true

  try {
    const updatedColors = await heatmapColorsApi.updateColors({
      low_color: null,
      high_color: null,
    })
    if (currentRequest !== requestSerial) {
      return
    }
    applyColorsFromServer(updatedColors)
    successMessage.value = '已恢复默认配色。'
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    if (isUnauthorizedError(error)) {
      return
    }
    errorMessage.value = getApiErrorMessage(error, '恢复默认配色失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isResetting.value = false
    }
  }
}

onMounted(() => {
  void loadColors()
})

onBeforeUnmount(() => {
  requestSerial += 1
})
</script>

<template>
  <section
    class="card heatmap-color-settings"
    data-testid="heatmap-color-settings"
    aria-labelledby="heatmap-color-settings-title"
  >
    <h2 id="heatmap-color-settings-title" class="card-title">热力图颜色</h2>
    <p class="card-description">
      0 档无活动固定灰色；低、高两色自动生成 1–4 档热力渐变，不配置时使用默认配色。
    </p>

    <div v-if="loadError" class="form">
      <p class="form-message form-message--error" role="alert">{{ loadError }}</p>
      <div class="form-actions">
        <button
          class="button button--primary"
          type="button"
          data-testid="heatmap-colors-retry"
          @click="handleRetry"
        >
          重试
        </button>
      </div>
    </div>

    <form v-else class="form" novalidate @submit.prevent="handleSave">
      <p v-if="isLoading" class="heatmap-color-settings__loading" role="status">
        正在加载颜色配置…
      </p>
      <p
        v-else
        class="heatmap-color-settings__mode"
        data-testid="heatmap-colors-status"
        :data-mode="isUsingDefault ? 'default' : 'custom'"
        role="status"
      >
        {{ isUsingDefault ? '当前使用默认配色。' : '当前使用自定义配色。' }}
      </p>

      <div class="field">
        <label for="settings-heatmap-low-color">低活跃度色（1 档）</label>
        <div class="heatmap-color-settings__color-control">
          <input
            id="settings-heatmap-low-color"
            class="heatmap-color-settings__color-input"
            data-testid="heatmap-colors-low"
            :value="lowColorInput"
            name="low_color"
            type="color"
            :disabled="isFormDisabled"
            @input="handleLowColorInput"
          />
          <code
            class="heatmap-color-settings__color-value"
            data-testid="heatmap-colors-low-value"
          >{{ lowColorInput }}</code>
        </div>
      </div>

      <div class="field">
        <label for="settings-heatmap-high-color">高活跃度色（4 档）</label>
        <div class="heatmap-color-settings__color-control">
          <input
            id="settings-heatmap-high-color"
            class="heatmap-color-settings__color-input"
            data-testid="heatmap-colors-high"
            :value="highColorInput"
            name="high_color"
            type="color"
            :disabled="isFormDisabled"
            @input="handleHighColorInput"
          />
          <code
            class="heatmap-color-settings__color-value"
            data-testid="heatmap-colors-high-value"
          >{{ highColorInput }}</code>
        </div>
      </div>

      <div class="heatmap-color-settings__preview-section">
        <p
          id="heatmap-colors-preview-label"
          class="heatmap-color-settings__preview-title"
        >
          5 档预览（0 档无活动固定灰色）
        </p>
        <div
          class="heatmap-color-settings__preview"
          data-testid="heatmap-colors-preview"
          role="group"
          aria-labelledby="heatmap-colors-preview-label"
        >
          <div
            v-for="(color, level) in previewPalette"
            :key="level"
            class="heatmap-color-settings__swatch-item"
          >
            <span
              class="heatmap-color-settings__swatch"
              data-testid="heatmap-preview-swatch"
              role="img"
              :aria-label="
                level === 0
                  ? `无活动颜色 ${color}`
                  : `${level} 档颜色 ${color}`
              "
              :data-level="level"
              :data-color="color"
              :style="{ backgroundColor: color }"
            />
            <span class="heatmap-color-settings__swatch-label">
              {{ level === 0 ? '无活动' : `${level} 档` }}
            </span>
            <code class="heatmap-color-settings__swatch-code">{{ color }}</code>
          </div>
        </div>
      </div>

      <p v-if="errorMessage" class="form-message form-message--error" role="alert">
        {{ errorMessage }}
      </p>
      <p v-else-if="successMessage" class="form-message form-message--success" role="status">
        {{ successMessage }}
      </p>

      <div class="form-actions heatmap-color-settings__actions">
        <button
          class="button heatmap-color-settings__reset-button"
          type="button"
          data-testid="heatmap-colors-reset"
          :disabled="isResetDisabled"
          @click="handleReset"
        >
          {{ isResetting ? '恢复中…' : '恢复默认配色' }}
        </button>
        <button
          class="button button--primary"
          type="submit"
          data-testid="heatmap-colors-save"
          :disabled="isSaveDisabled"
        >
          {{ isSaving ? '保存中…' : '保存颜色' }}
        </button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.heatmap-color-settings__loading,
.heatmap-color-settings__mode {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  line-height: 1.5;
}

.heatmap-color-settings__color-control {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  min-width: 0;
}

.heatmap-color-settings__color-input {
  flex: none;
  width: 64px;
  min-height: 44px;
  padding: 4px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.heatmap-color-settings__color-input:disabled {
  cursor: not-allowed;
}

.heatmap-color-settings__color-value {
  padding: 4px 8px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.84rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.heatmap-color-settings__preview-section {
  display: grid;
  gap: 8px;
  min-width: 0;
}

.heatmap-color-settings__preview-title {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.86rem;
  font-weight: 600;
  line-height: 1.4;
}

.heatmap-color-settings__preview {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
  min-width: 0;
}

.heatmap-color-settings__swatch-item {
  display: grid;
  gap: 5px;
  min-width: 0;
  text-align: center;
}

.heatmap-color-settings__swatch {
  display: block;
  width: 100%;
  height: 40px;
  border: 1px solid var(--color-border);
  border-radius: 6px;
}

.heatmap-color-settings__swatch-label {
  color: var(--color-text-muted);
  font-size: 0.78rem;
  line-height: 1.4;
}

.heatmap-color-settings__swatch-code {
  color: var(--color-text-muted);
  font-size: 0.7rem;
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.heatmap-color-settings__actions {
  flex-wrap: wrap;
  gap: 10px;
}

.heatmap-color-settings__reset-button {
  border-color: var(--color-border-strong);
  background: var(--color-surface);
  color: var(--color-text);
}

.heatmap-color-settings__reset-button:hover:not(:disabled) {
  border-color: var(--color-border-hover);
  background: var(--color-surface-subtle);
}
</style>
