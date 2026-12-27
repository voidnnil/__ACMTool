<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  activityApi,
  type ActivityHeatmapDay,
  type ActivityHeatmapResponse,
} from '@/services/activity'
import { getApiErrorMessage } from '@/services/http'
import {
  buildHeatmapGrid,
  formatChineseDate,
  formatChineseRange,
  formatScoreValue,
  type HeatmapCell,
} from '@/utils/activityHeatmap'

type LuoguSummary = ActivityHeatmapDay['luogu']
type AtCoderSummary = ActivityHeatmapDay['atcoder']
type AtCoderContest = AtCoderSummary['contests'][number]

const HEATMAP_LEVELS = [0, 1, 2, 3, 4] as const
// 周一至周日；仅标注周一、周三、周五，避免窄列中文字拥挤。
const WEEKDAY_LABELS = ['一', '', '三', '', '五', '', ''] as const
const SKELETON_WEEK_COUNT = 27
const MAX_CELL_SIZE_PX = 28
const MAX_CELL_GAP_PX = 5
const TOOLTIP_GAP_PX = 2
const VIEWPORT_PADDING_PX = 8

const data = ref<ActivityHeatmapResponse | null>(null)
const isLoading = ref(true)
const errorMessage = ref('')
const activeCell = ref<HeatmapCell | null>(null)
const tooltipStyle = ref<Record<string, string> | null>(null)
const tooltipEl = ref<HTMLElement | null>(null)

let requestSerial = 0

const grid = computed(() => {
  if (!data.value) {
    return null
  }
  return buildHeatmapGrid(
    data.value.from,
    data.value.to,
    data.value.days,
    data.value.max_score,
  )
})

const rangeLabel = computed(() =>
  data.value ? formatChineseRange(data.value.from, data.value.to) : '',
)

const weekCount = computed(() => grid.value?.weeks.length ?? SKELETON_WEEK_COUNT)
const heatmapLayoutStyle = computed(() => {
  const maxGridWidth =
    weekCount.value * MAX_CELL_SIZE_PX +
    Math.max(0, weekCount.value - 1) * MAX_CELL_GAP_PX
  return {
    '--heatmap-week-count': String(weekCount.value),
    '--heatmap-grid-max-width': `${maxGridWidth}px`,
  }
})

const isEmpty = computed(() => (data.value ? data.value.days.length === 0 : false))

const activeDay = computed(() => activeCell.value?.day ?? null)
const activeLuogu = computed(() => activeDay.value?.luogu ?? null)
const activeAtCoder = computed(() => activeDay.value?.atcoder ?? null)
const activeDifficulties = computed(() =>
  activeLuogu.value
    ? activeLuogu.value.by_difficulty.filter((item) => item.count > 0)
    : [],
)
const hasActivities = computed(() => {
  if (activeLuogu.value && hasLuoguActivity(activeLuogu.value)) {
    return true
  }
  return Boolean(activeAtCoder.value && hasAtCoderActivity(activeAtCoder.value))
})

function hasLuoguActivity(luogu: LuoguSummary): boolean {
  return (
    luogu.passed_count > 0 ||
    luogu.score > 0 ||
    luogu.by_difficulty.some((item) => item.count > 0)
  )
}

function hasAtCoderActivity(atcoder: AtCoderSummary): boolean {
  return (
    atcoder.contest_count > 0 ||
    atcoder.contests.length > 0 ||
    atcoder.score > 0 ||
    atcoder.base_score > 0 ||
    atcoder.rating_extra_score > 0
  )
}

function formatSeries(series: AtCoderContest['series']): string {
  return series.toUpperCase()
}

function formatContestRating(contest: AtCoderContest): string {
  const { rating_before: before, rating_after: after } = contest
  if (before === null && after === null) {
    return '无 rating 记录'
  }
  const change =
    contest.rating_change ?? (before !== null && after !== null ? after - before : null)
  const beforeText = before === null ? '—' : String(before)
  const afterText = after === null ? '—' : String(after)
  const changeText = change === null ? '' : `（${change > 0 ? '+' : ''}${change}）`
  return `Rating ${beforeText} → ${afterText}${changeText}`
}

function formatContestScore(contest: AtCoderContest): string {
  const total = `得分 ${formatScoreValue(contest.score)}`
  if (contest.base_score === 0 && contest.rating_extra_score === 0) {
    return total
  }
  return `${total}（基础 ${formatScoreValue(contest.base_score)} + Rating 额外 ${formatScoreValue(contest.rating_extra_score)}）`
}

function placeTooltip(anchor: HTMLElement): void {
  const tooltip = tooltipEl.value
  if (!tooltip) {
    return
  }

  const anchorRect = anchor.getBoundingClientRect()
  const tooltipRect = tooltip.getBoundingClientRect()
  const maxLeft = Math.max(
    VIEWPORT_PADDING_PX,
    window.innerWidth - tooltipRect.width - VIEWPORT_PADDING_PX,
  )
  const left = Math.min(
    Math.max(anchorRect.left + anchorRect.width / 2 - tooltipRect.width / 2, VIEWPORT_PADDING_PX),
    maxLeft,
  )

  let top = anchorRect.top - tooltipRect.height - TOOLTIP_GAP_PX
  if (top < VIEWPORT_PADDING_PX) {
    top = anchorRect.bottom + TOOLTIP_GAP_PX
  }
  const maxTop = Math.max(
    VIEWPORT_PADDING_PX,
    window.innerHeight - tooltipRect.height - VIEWPORT_PADDING_PX,
  )

  tooltipStyle.value = {
    left: `${Math.round(left)}px`,
    top: `${Math.round(Math.min(Math.max(top, VIEWPORT_PADDING_PX), maxTop))}px`,
  }
}

function openTooltip(cell: HeatmapCell, event: Event): void {
  const anchor = event.currentTarget
  if (!(anchor instanceof HTMLElement)) {
    return
  }
  activeCell.value = cell
  tooltipStyle.value = null
  void nextTick(() => {
    if (activeCell.value?.iso === cell.iso) {
      placeTooltip(anchor)
    }
  })
}

function closeTooltip(): void {
  activeCell.value = null
}

function handleDocumentClick(event: MouseEvent): void {
  if (!activeCell.value) {
    return
  }
  const target = event.target
  if (!(target instanceof Element)) {
    closeTooltip()
    return
  }
  if (target.closest('[data-date]') || target.closest('[data-testid="activity-tooltip"]')) {
    return
  }
  closeTooltip()
}

async function loadHeatmap(): Promise<void> {
  const currentRequest = requestSerial + 1
  requestSerial = currentRequest
  closeTooltip()
  isLoading.value = true
  errorMessage.value = ''
  data.value = null

  try {
    const response = await activityApi.getHeatmap()
    if (currentRequest !== requestSerial) {
      return
    }
    data.value = response
  } catch (error) {
    if (currentRequest !== requestSerial) {
      return
    }
    errorMessage.value = getApiErrorMessage(error, '加载活动热力图失败，请稍后重试。')
  } finally {
    if (currentRequest === requestSerial) {
      isLoading.value = false
    }
  }
}

function handleRetry(): void {
  void loadHeatmap()
}

onMounted(() => {
  document.addEventListener('click', handleDocumentClick)
  void loadHeatmap()
})

onBeforeUnmount(() => {
  requestSerial += 1
  document.removeEventListener('click', handleDocumentClick)
})
</script>

<template>
  <section
    class="card activity-heatmap"
    data-testid="activity-heatmap"
    aria-labelledby="activity-heatmap-title"
    :style="heatmapLayoutStyle"
  >
    <header class="activity-heatmap__header">
      <div>
        <h2 id="activity-heatmap-title" class="activity-heatmap__title">近期活动</h2>
        <p v-if="rangeLabel" class="activity-heatmap__range">{{ rangeLabel }}</p>
      </div>

      <div
        v-if="grid && !isLoading && !errorMessage"
        class="activity-heatmap__legend"
        role="group"
        aria-label="活动强度图例：从少到多"
      >
        <span>少</span>
        <span class="activity-heatmap__legend-swatches" aria-hidden="true">
          <span
            v-for="level in HEATMAP_LEVELS"
            :key="level"
            class="activity-heatmap__swatch"
            :class="`activity-heatmap__cell--level-${level}`"
          />
        </span>
        <span>多</span>
      </div>
    </header>

    <div
      v-if="isLoading"
      class="activity-heatmap__scroll"
      role="status"
      aria-label="正在加载活动热力图"
    >
      <div class="activity-heatmap__skeleton" aria-hidden="true">
        <span
          v-for="index in SKELETON_WEEK_COUNT * 7"
          :key="index"
          class="activity-heatmap__skeleton-cell"
        />
      </div>
      <p class="activity-heatmap__status">正在加载活动记录…</p>
    </div>

    <div v-else-if="errorMessage" class="activity-heatmap__error" role="alert">
      <p class="activity-heatmap__error-title">活动热力图加载失败</p>
      <p class="activity-heatmap__error-message">{{ errorMessage }}</p>
      <button
        class="button button--primary activity-heatmap__retry"
        type="button"
        data-testid="activity-heatmap-retry"
        @click="handleRetry"
      >
        重试
      </button>
    </div>

    <template v-else-if="grid">
      <p v-if="isEmpty" class="activity-heatmap__empty" role="status">暂无活动记录</p>

      <div class="activity-heatmap__body">
        <div class="activity-heatmap__y-axis" aria-hidden="true">
          <span class="activity-heatmap__months-spacer" />
          <div class="activity-heatmap__weekday-list">
            <span
              v-for="(label, weekdayIndex) in WEEKDAY_LABELS"
              :key="weekdayIndex"
            >{{ label }}</span>
          </div>
        </div>

        <div class="activity-heatmap__scroll">
          <div class="activity-heatmap__canvas" data-testid="activity-heatmap-grid">
            <div class="activity-heatmap__months" aria-hidden="true">
              <span
                v-for="month in grid.monthLabels"
                :key="`${month.weekIndex}-${month.label}`"
                class="activity-heatmap__month-label"
                :style="{ gridColumnStart: String(month.weekIndex + 1) }"
              >
                {{ month.label }}
              </span>
            </div>

            <div class="activity-heatmap__weeks">
              <div
                v-for="week in grid.weeks"
                :key="week.weekIndex"
                class="activity-heatmap__week"
              >
                <template v-for="(cell, weekdayIndex) in week.cells" :key="weekdayIndex">
                  <button
                    v-if="cell"
                    type="button"
                    class="activity-heatmap__cell activity-heatmap__cell--interactive"
                    :class="[
                      `activity-heatmap__cell--level-${cell.level}`,
                      { 'is-active': activeCell?.iso === cell.iso },
                    ]"
                    :data-date="cell.iso"
                    :data-level="cell.level"
                    :aria-label="`${formatChineseDate(cell.iso)}，当日总分 ${formatScoreValue(cell.score)}`"
                    :aria-describedby="
                      activeCell?.iso === cell.iso ? 'activity-heatmap-tooltip' : undefined
                    "
                    @mouseenter="openTooltip(cell, $event)"
                    @mouseleave="closeTooltip"
                    @focus="openTooltip(cell, $event)"
                    @blur="closeTooltip"
                    @click="openTooltip(cell, $event)"
                    @keydown.esc="closeTooltip"
                  />
                  <span
                    v-else
                    class="activity-heatmap__cell activity-heatmap__cell--outside"
                    aria-hidden="true"
                  />
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <Teleport to="body">
      <Transition name="activity-tooltip">
        <div
          v-if="activeCell"
          id="activity-heatmap-tooltip"
          ref="tooltipEl"
          class="activity-tooltip"
          role="tooltip"
          data-testid="activity-tooltip"
          :data-date="activeCell.iso"
          :style="tooltipStyle"
        >
        <div class="activity-tooltip__header">
          <p class="activity-tooltip__date">{{ formatChineseDate(activeCell.iso) }}</p>
          <p class="activity-tooltip__total">
            当日总分 <strong>{{ formatScoreValue(activeCell.score) }}</strong>
          </p>
        </div>

        <template v-if="activeDay && hasActivities">
          <section
            v-if="activeLuogu && hasLuoguActivity(activeLuogu)"
            class="activity-tooltip__section"
          >
            <h3 class="activity-tooltip__section-title">洛谷</h3>
            <p class="activity-tooltip__line">
              通过 <strong>{{ activeLuogu.passed_count }}</strong> 题 · 得分
              <strong>{{ formatScoreValue(activeLuogu.score) }}</strong>
            </p>
            <ul v-if="activeDifficulties.length > 0" class="activity-tooltip__chips">
              <li
                v-for="item in activeDifficulties"
                :key="item.key"
                class="activity-tooltip__chip"
                :class="`activity-tooltip__chip--${item.key}`"
                :data-difficulty="item.key"
              >
                {{ item.label }}×{{ item.count }}
              </li>
            </ul>
          </section>

          <section
            v-if="activeAtCoder && hasAtCoderActivity(activeAtCoder)"
            class="activity-tooltip__section"
          >
            <h3 class="activity-tooltip__section-title">AtCoder</h3>
            <p class="activity-tooltip__line">
              参赛 <strong>{{ activeAtCoder.contest_count }}</strong> 场 · 得分
              <strong>{{ formatScoreValue(activeAtCoder.score) }}</strong>
            </p>
            <p
              v-if="activeAtCoder.base_score > 0 || activeAtCoder.rating_extra_score > 0"
              class="activity-tooltip__line activity-tooltip__line--muted"
            >
              基础 {{ formatScoreValue(activeAtCoder.base_score) }} + Rating 额外
              {{ formatScoreValue(activeAtCoder.rating_extra_score) }}
            </p>

            <ul v-if="activeAtCoder.contests.length > 0" class="activity-tooltip__contests">
              <li
                v-for="contest in activeAtCoder.contests"
                :key="`${contest.contest_id}-${contest.started_at}`"
                class="activity-tooltip__contest"
              >
                <div class="activity-tooltip__contest-head">
                  <span class="activity-tooltip__series">{{ formatSeries(contest.series) }}</span>
                  <span class="activity-tooltip__contest-name">{{ contest.contest_name }}</span>
                </div>
                <p class="activity-tooltip__contest-meta">{{ formatContestRating(contest) }}</p>
                <p class="activity-tooltip__contest-meta">{{ formatContestScore(contest) }}</p>
              </li>
            </ul>
          </section>
        </template>

        <p v-else class="activity-tooltip__empty">无活动</p>
        </div>
      </Transition>
    </Teleport>
  </section>
</template>

<style scoped>
.activity-heatmap {
  --heatmap-level-0: #eef2f7;
  --heatmap-level-1: #dbeafe;
  --heatmap-level-2: #93c5fd;
  --heatmap-level-3: #3b82f6;
  --heatmap-level-4: #1d4ed8;
  --heatmap-cell-size: 28px;
  --heatmap-cell-gap: clamp(1px, 0.5vw, 5px);
  --heatmap-legend-size: 16px;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
  min-width: 0;
}

.activity-heatmap__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px 20px;
}

.activity-heatmap__title {
  margin: 0;
  font-size: 1.08rem;
  line-height: 1.35;
}

.activity-heatmap__range {
  margin: 4px 0 0;
  color: var(--color-text-muted);
  font-size: 0.84rem;
  line-height: 1.5;
}

.activity-heatmap__legend {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-top: 2px;
  color: var(--color-text-muted);
  font-size: 0.82rem;
  line-height: 1;
  white-space: nowrap;
}

.activity-heatmap__legend-swatches {
  display: inline-flex;
  gap: var(--heatmap-cell-gap);
}

.activity-heatmap__swatch {
  width: var(--heatmap-legend-size);
  height: var(--heatmap-legend-size);
  border-radius: 3px;
}

.activity-heatmap__body {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  min-width: 0;
  container-name: heatmap;
  container-type: inline-size;
}

.activity-heatmap__y-axis {
  display: flex;
  flex: none;
  flex-direction: column;
  gap: 4px;
}

.activity-heatmap__months-spacer {
  display: block;
  height: 22px;
}

.activity-heatmap__weekday-list {
  display: grid;
  grid-template-rows: repeat(7, var(--heatmap-cell-size));
  row-gap: var(--heatmap-cell-gap);
  width: 18px;
  color: var(--color-text-muted);
  font-size: 0.78rem;
  line-height: var(--heatmap-cell-size);
  user-select: none;
}

.activity-heatmap__scroll {
  flex: 1 1 auto;
  min-width: 0;
}

.activity-heatmap__canvas {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  max-width: calc(var(--heatmap-grid-max-width, 886px) + 16px);
  padding-right: 16px;
}

.activity-heatmap__months {
  display: grid;
  grid-template-columns: repeat(
    var(--heatmap-week-count, 27),
    minmax(0, 1fr)
  );
  column-gap: var(--heatmap-cell-gap);
  height: 22px;
  color: var(--color-text-muted);
  font-size: 0.8rem;
  line-height: 22px;
  white-space: nowrap;
}

.activity-heatmap__month-label {
  grid-row: 1;
}

.activity-heatmap__weeks {
  display: grid;
  grid-template-columns: repeat(
    var(--heatmap-week-count, 27),
    minmax(0, 1fr)
  );
  column-gap: var(--heatmap-cell-gap);
  width: 100%;
}

.activity-heatmap__week {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  row-gap: var(--heatmap-cell-gap);
  min-width: 0;
}

.activity-heatmap__cell {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 1;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background-color: var(--heatmap-level-0);
  appearance: none;
}

.activity-heatmap__cell--interactive {
  cursor: pointer;
  transition:
    box-shadow 0.12s ease,
    transform 0.12s ease;
}

.activity-heatmap__cell--interactive:hover,
.activity-heatmap__cell--interactive.is-active {
  position: relative;
  z-index: 1;
  box-shadow:
    0 0 0 1px var(--color-surface),
    0 0 0 2.5px var(--color-primary);
}

.activity-heatmap__cell--interactive:focus-visible {
  position: relative;
  z-index: 2;
  outline: 2px solid var(--color-primary);
  outline-offset: 1px;
}

.activity-heatmap__cell--outside {
  background-color: transparent;
}

.activity-heatmap__cell--level-0 {
  background-color: var(--heatmap-level-0);
}

.activity-heatmap__cell--level-1 {
  background-color: var(--heatmap-level-1);
}

.activity-heatmap__cell--level-2 {
  background-color: var(--heatmap-level-2);
}

.activity-heatmap__cell--level-3 {
  background-color: var(--heatmap-level-3);
}

.activity-heatmap__cell--level-4 {
  background-color: var(--heatmap-level-4);
}

.activity-heatmap__skeleton {
  display: grid;
  grid-template-columns: repeat(
    var(--heatmap-week-count, 27),
    minmax(0, 1fr)
  );
  gap: var(--heatmap-cell-gap);
  width: 100%;
  max-width: var(--heatmap-grid-max-width, 886px);
}

.activity-heatmap__skeleton-cell {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 1;
  border-radius: 4px;
  background-color: var(--color-border);
  animation: activity-heatmap-pulse 1.4s ease-in-out infinite;
}

.activity-heatmap__status {
  margin: 10px 0 0;
  color: var(--color-text-muted);
  font-size: 0.84rem;
}

.activity-heatmap__empty {
  margin: 0;
  padding: 8px 10px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.86rem;
}

.activity-heatmap__error {
  display: grid;
  gap: 10px;
  justify-items: start;
  padding: 14px 16px;
  border: 1px solid var(--color-danger-border);
  border-radius: var(--radius-sm);
  background: var(--color-danger-bg);
}

.activity-heatmap__error-title {
  margin: 0;
  color: var(--color-danger);
  font-size: 0.92rem;
  font-weight: 600;
}

.activity-heatmap__error-message {
  margin: 0;
  color: var(--color-danger);
  font-size: 0.86rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.activity-heatmap__retry {
  min-height: 36px;
  padding: 0 16px;
  font-size: 0.88rem;
}

.activity-tooltip {
  position: fixed;
  top: 0;
  left: 0;
  z-index: 1000;
  width: min(620px, calc(100vw - 16px));
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text);
  box-shadow: 0 16px 40px rgba(15, 23, 42, 0.18);
  font-size: 1.05rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
  pointer-events: none;
  text-align: left;
}

.activity-tooltip-enter-active,
.activity-tooltip-leave-active {
  transition: opacity 0.16s ease;
}

.activity-tooltip-enter-from,
.activity-tooltip-leave-to {
  opacity: 0;
}

.activity-tooltip__header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 2px 12px;
}

.activity-tooltip__date {
  margin: 0;
  font-weight: 600;
}

.activity-tooltip__total {
  margin: 0;
  color: var(--color-text-muted);
  white-space: nowrap;
}

.activity-tooltip__total strong {
  color: var(--color-primary);
  font-size: 1.16rem;
}

.activity-tooltip__section {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--color-border);
}

.activity-tooltip__section-title {
  margin: 0 0 4px;
  color: var(--color-primary);
  font-size: 0.98rem;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.activity-tooltip__line {
  margin: 0 0 4px;
}

.activity-tooltip__line:last-child {
  margin-bottom: 0;
}

.activity-tooltip__line strong {
  font-weight: 600;
}

.activity-tooltip__line--muted {
  color: var(--color-text-muted);
  font-size: 0.98rem;
}

.activity-tooltip__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 4px 0 0;
  padding: 0;
  list-style: none;
}

.activity-tooltip__chip {
  padding: 2px 8px;
  border: 1px solid var(--color-border);
  border-radius: 5px;
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.94rem;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.activity-tooltip__chip--unknown {
  color: #bfbfbf;
}

.activity-tooltip__chip--red {
  color: #fe4c61;
}

.activity-tooltip__chip--orange {
  color: #f39c11;
}

.activity-tooltip__chip--yellow {
  color: #ffc116;
}

.activity-tooltip__chip--green {
  color: #52c41a;
}

.activity-tooltip__chip--cyan {
  color: #00c0c0;
}

.activity-tooltip__chip--blue {
  color: #3498db;
}

.activity-tooltip__chip--purple {
  color: #9d3dcf;
}

.activity-tooltip__chip--black {
  color: #0e1d69;
}

.activity-tooltip__contests {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 6px 0 0;
  padding: 0;
  list-style: none;
}

.activity-tooltip__contest {
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
}

.activity-tooltip__contest:only-child {
  grid-column: 1 / -1;
}

.activity-tooltip__contest-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 6px;
}

.activity-tooltip__series {
  flex: none;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 0.86rem;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.activity-tooltip__contest-name {
  font-weight: 600;
}

.activity-tooltip__contest-meta {
  margin: 2px 0 0;
  color: var(--color-text-muted);
  font-size: 0.95rem;
  line-height: 1.5;
}

.activity-tooltip__empty {
  margin: 8px 0 0;
  color: var(--color-text-muted);
}

@container heatmap (max-width: 927.98px) {
  .activity-heatmap__canvas {
    max-width: var(--heatmap-grid-max-width, 886px);
    padding-right: 0;
  }
}

@container heatmap (max-width: 911.98px) {
  .activity-heatmap__y-axis {
    display: none;
  }
}

@keyframes activity-heatmap-pulse {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.45;
  }
}

@media (max-width: 640px) {
  .activity-heatmap {
    gap: 14px;
  }

  .activity-heatmap__title {
    font-size: 1rem;
  }

  .activity-heatmap__legend {
    padding-top: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .activity-heatmap__skeleton-cell {
    animation: none;
  }

  .activity-heatmap__cell--interactive {
    transition: none;
  }
}
</style>
