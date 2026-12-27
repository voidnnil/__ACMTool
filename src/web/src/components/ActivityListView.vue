<script setup lang="ts">
import { computed } from 'vue'
import type { ActivityHeatmapDay, ActivityHeatmapResponse } from '@/services/activity'
import type { ImportantDate } from '@/services/importantDates'
import {
  formatContestRating,
  formatContestScore,
  formatSeries,
  hasAtCoderActivity,
  hasDayActivity,
  hasLuoguActivity,
} from '@/utils/activityFormat'
import { formatChineseDate, formatScoreValue } from '@/utils/activityHeatmap'

interface ActivityListRow {
  date: string
  day: ActivityHeatmapDay | null
  hasActivity: boolean
  importantDates: ImportantDate[]
}

const props = defineProps<{
  data: ActivityHeatmapResponse
  importantDates: ImportantDate[]
  selectedDate: string | null
}>()

const emit = defineEmits<{
  (event: 'select-date', date: string): void
}>()

const importantDatesByDate = computed(() => {
  const datesByDay = new Map<string, ImportantDate[]>()
  for (const importantDate of props.importantDates) {
    const entries = datesByDay.get(importantDate.date)
    if (entries) {
      entries.push(importantDate)
    } else {
      datesByDay.set(importantDate.date, [importantDate])
    }
  }
  return datesByDay
})

const rows = computed<ActivityListRow[]>(() => {
  const dayByDate = new Map<string, ActivityHeatmapDay>()
  const displayedDates = new Set<string>()

  for (const day of props.data.days) {
    dayByDate.set(day.date, day)
    if (
      day.date >= props.data.from &&
      day.date <= props.data.to &&
      hasDayActivity(day)
    ) {
      displayedDates.add(day.date)
    }
  }

  for (const importantDate of props.importantDates) {
    if (importantDate.date < props.data.from || importantDate.date > props.data.to) {
      continue
    }
    displayedDates.add(importantDate.date)
  }

  return [...displayedDates]
    .sort((left, right) => (left === right ? 0 : left < right ? 1 : -1))
    .map((date) => {
      const day = dayByDate.get(date) ?? null
      return {
        date,
        day,
        hasActivity: day ? hasDayActivity(day) : false,
        importantDates: importantDatesByDate.value.get(date) ?? [],
      }
    })
})

function activeDifficulties(day: ActivityHeatmapDay) {
  return day.luogu.by_difficulty.filter((item) => item.count > 0)
}

function selectDate(date: string): void {
  emit('select-date', date)
}
</script>

<template>
  <section class="activity-list-view" aria-label="活动列表" data-testid="activity-list-view">
    <p v-if="rows.length === 0" class="activity-list__empty" role="status">
      该日期范围内暂无活动或重要日期
    </p>

    <ul v-else class="activity-list">
      <li
        v-for="row in rows"
        :key="row.date"
        class="activity-list__item"
        :class="{ 'is-selected': selectedDate === row.date }"
        data-testid="activity-list-row"
      >
        <div class="activity-list__head">
          <button
            type="button"
            class="activity-list__date-button"
            data-testid="activity-list-select-date"
            :aria-pressed="selectedDate === row.date"
            @click="selectDate(row.date)"
          >
            {{ formatChineseDate(row.date) }}
          </button>

          <span v-if="row.importantDates.length > 0" class="activity-list__badge">
            重要日期 {{ row.importantDates.length }}
          </span>
        </div>

        <template v-if="row.day && row.hasActivity">
          <p class="activity-list__score">
            当日总分 <strong>{{ formatScoreValue(row.day.score) }}</strong>
          </p>

          <section
            v-if="hasLuoguActivity(row.day.luogu)"
            class="activity-list__section"
            aria-label="洛谷活动"
          >
            <h3 class="activity-list__section-title">洛谷</h3>
            <p class="activity-list__line">
              通过 <strong>{{ row.day.luogu.passed_count }}</strong> 题 · 得分
              <strong>{{ formatScoreValue(row.day.luogu.score) }}</strong>
            </p>
            <ul
              v-if="activeDifficulties(row.day).length > 0"
              class="activity-list__chips"
              aria-label="洛谷难度统计"
            >
              <li
                v-for="item in activeDifficulties(row.day)"
                :key="item.key"
                class="activity-list__chip"
              >
                {{ item.label }}×{{ item.count }}
              </li>
            </ul>
          </section>

          <section
            v-if="hasAtCoderActivity(row.day.atcoder)"
            class="activity-list__section"
            aria-label="AtCoder 活动"
          >
            <h3 class="activity-list__section-title">AtCoder</h3>
            <p class="activity-list__line">
              参赛 <strong>{{ row.day.atcoder.contest_count }}</strong> 场 · 得分
              <strong>{{ formatScoreValue(row.day.atcoder.score) }}</strong>
            </p>
            <p
              v-if="row.day.atcoder.base_score > 0 || row.day.atcoder.rating_extra_score > 0"
              class="activity-list__subline"
            >
              基础 {{ formatScoreValue(row.day.atcoder.base_score) }} + Rating 额外
              {{ formatScoreValue(row.day.atcoder.rating_extra_score) }}
            </p>
            <ul
              v-if="row.day.atcoder.contests.length > 0"
              class="activity-list__contests"
              aria-label="AtCoder 参赛场次"
            >
              <li
                v-for="contest in row.day.atcoder.contests"
                :key="`${contest.contest_id}-${contest.started_at}`"
                class="activity-list__contest"
              >
                <div class="activity-list__contest-head">
                  <span class="activity-list__series">{{ formatSeries(contest.series) }}</span>
                  <span class="activity-list__contest-name">{{ contest.contest_name }}</span>
                </div>
                <p class="activity-list__contest-meta">{{ formatContestRating(contest) }}</p>
                <p class="activity-list__contest-meta">{{ formatContestScore(contest) }}</p>
              </li>
            </ul>
          </section>
        </template>

        <section
          v-if="row.importantDates.length > 0"
          class="activity-list__important"
          aria-label="重要日期"
        >
          <h3 class="activity-list__section-title">重要日期</h3>
          <ul class="activity-list__important-list">
            <li
              v-for="importantDate in row.importantDates"
              :key="importantDate.id"
              class="activity-list__important-item"
            >
              {{ importantDate.name }}
            </li>
          </ul>
        </section>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.activity-list-view {
  display: grid;
  gap: 10px;
  min-width: 0;
}

.activity-list {
  display: grid;
  gap: 12px;
  min-width: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.activity-list__item {
  display: grid;
  gap: 8px;
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.activity-list__item.is-selected {
  border-color: var(--color-primary);
  box-shadow: 0 0 0 2px var(--color-primary-soft);
}

.activity-list__head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  min-width: 0;
}

.activity-list__date-button {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  min-width: 0;
  min-height: 36px;
  padding: 4px 10px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  color: var(--color-text);
  font-size: 0.9rem;
  font-weight: 600;
  line-height: 1.4;
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.activity-list__date-button:hover {
  border-color: var(--color-border-hover);
  background: var(--color-surface);
}

.activity-list__date-button[aria-pressed='true'] {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
  color: var(--color-primary);
}

.activity-list__badge {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 6px;
  padding: 2px 8px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.activity-list__badge::before {
  content: '';
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #f59e0b;
}

.activity-list__score {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.86rem;
  line-height: 1.5;
}

.activity-list__score strong {
  color: var(--color-primary);
  font-size: 1rem;
}

.activity-list__section {
  display: grid;
  gap: 4px;
  min-width: 0;
  padding-top: 8px;
  border-top: 1px solid var(--color-border);
}

.activity-list__section-title {
  margin: 0;
  color: var(--color-primary);
  font-size: 0.84rem;
  font-weight: 700;
  line-height: 1.4;
  letter-spacing: 0.03em;
}

.activity-list__line {
  margin: 0;
  font-size: 0.88rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.activity-list__line strong {
  font-weight: 700;
}

.activity-list__subline {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.82rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.activity-list__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
  margin: 2px 0 0;
  padding: 0;
  list-style: none;
}

.activity-list__chip {
  padding: 1px 7px;
  border: 1px solid var(--color-border);
  border-radius: 5px;
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.activity-list__contests {
  display: grid;
  gap: 6px;
  min-width: 0;
  margin: 2px 0 0;
  padding: 0;
  list-style: none;
}

.activity-list__contest {
  display: grid;
  gap: 2px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
}

.activity-list__contest-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 6px;
  min-width: 0;
}

.activity-list__series {
  flex: none;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.activity-list__contest-name {
  min-width: 0;
  font-weight: 600;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.activity-list__contest-meta {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 0.82rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.activity-list__important {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.activity-list__important-list {
  display: grid;
  gap: 4px;
  min-width: 0;
  margin: 0;
  padding: 0;
  list-style: none;
}

.activity-list__important-item {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
  font-size: 0.88rem;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.activity-list__important-item::before {
  content: '';
  flex: none;
  width: 7px;
  height: 7px;
  margin-top: 0.45em;
  border-radius: 50%;
  background: #f59e0b;
}

.activity-list__empty {
  margin: 0;
  padding: 12px 14px;
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  color: var(--color-text-muted);
  font-size: 0.88rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

@media (max-width: 640px) {
  .activity-list__item {
    padding: 12px;
  }

  .activity-list__contest {
    padding: 8px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .activity-list__item,
  .activity-list__date-button {
    transition: none;
  }
}
</style>
