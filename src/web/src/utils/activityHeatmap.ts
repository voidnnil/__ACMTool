import type { ActivityHeatmapDay } from '@/services/activity'

const DAY_MS = 86_400_000
const ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/
const MIN_MONTH_LABEL_GAP_WEEKS = 2
const WEEKDAY_NAMES = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

export type ActivityLevel = 0 | 1 | 2 | 3 | 4

export interface HeatmapCell {
  iso: string
  weekdayIndex: number
  weekIndex: number
  level: ActivityLevel
  score: number
  day: ActivityHeatmapDay | null
}

export interface HeatmapWeek {
  weekIndex: number
  cells: Array<HeatmapCell | null>
}

export interface HeatmapMonthLabel {
  weekIndex: number
  label: string
}

export interface HeatmapGrid {
  weeks: HeatmapWeek[]
  monthLabels: HeatmapMonthLabel[]
}

interface CalendarParts {
  year: number
  month: number
  day: number
}

function parseIsoDate(iso: string): CalendarParts | null {
  const match = ISO_DATE_PATTERN.exec(iso)
  if (!match) {
    return null
  }

  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const utcDate = new Date(Date.UTC(year, month - 1, day))
  if (
    utcDate.getUTCFullYear() !== year ||
    utcDate.getUTCMonth() !== month - 1 ||
    utcDate.getUTCDate() !== day
  ) {
    return null
  }
  return { year, month, day }
}

function formatUtcDate(date: Date): string {
  const year = String(date.getUTCFullYear()).padStart(4, '0')
  const month = String(date.getUTCMonth() + 1).padStart(2, '0')
  const day = String(date.getUTCDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function getMondayFirstWeekdayIndex(utcDay: number): number {
  return (utcDay + 6) % 7
}

export function getActivityLevel(score: number, maxScore: number): ActivityLevel {
  if (!(score > 0) || !(maxScore > 0)) {
    return 0
  }
  const ratio = Math.min(1, score / maxScore)
  // 用平方根拉伸低分区间，避免大多数活跃日都落在同一档。
  return Math.min(4, Math.max(1, Math.ceil(Math.sqrt(ratio) * 4))) as ActivityLevel
}

export function formatScoreValue(score: number): string {
  if (!Number.isFinite(score)) {
    return '0'
  }
  const rounded = Math.round(score * 10) / 10
  if (rounded === 0) {
    return '0'
  }
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1)
}

export function formatChineseDate(iso: string): string {
  const parts = parseIsoDate(iso)
  if (!parts) {
    return iso
  }
  const weekdayName = WEEKDAY_NAMES[new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay()]
  return `${parts.year}年${parts.month}月${parts.day}日 ${weekdayName}`
}

export function formatChineseRange(fromIso: string, toIso: string): string {
  const fromParts = parseIsoDate(fromIso)
  const toParts = parseIsoDate(toIso)
  if (!fromParts || !toParts) {
    return `${fromIso} – ${toIso}`
  }
  return `${fromParts.year}年${fromParts.month}月${fromParts.day}日 – ${toParts.year}年${toParts.month}月${toParts.day}日`
}

export function buildHeatmapGrid(
  fromIso: string,
  toIso: string,
  days: ActivityHeatmapDay[],
  maxScore: number,
): HeatmapGrid {
  const fromParts = parseIsoDate(fromIso)
  const toParts = parseIsoDate(toIso)
  if (!fromParts || !toParts) {
    return { weeks: [], monthLabels: [] }
  }

  const fromTime = Date.UTC(fromParts.year, fromParts.month - 1, fromParts.day)
  const toTime = Date.UTC(toParts.year, toParts.month - 1, toParts.day)
  if (fromTime > toTime) {
    return { weeks: [], monthLabels: [] }
  }

  const dayByIso = new Map(days.map((day) => [day.date, day]))
  const totalDays = Math.floor((toTime - fromTime) / DAY_MS) + 1
  const firstWeekdayIndex = getMondayFirstWeekdayIndex(new Date(fromTime).getUTCDay())
  const weekCount = Math.ceil((firstWeekdayIndex + totalDays) / 7)
  const weeks: HeatmapWeek[] = Array.from({ length: weekCount }, (_, weekIndex) => ({
    weekIndex,
    cells: Array.from({ length: 7 }, () => null),
  }))

  const monthLabels: HeatmapMonthLabel[] = []
  let previousMonthKey = ''

  for (let offset = 0; offset < totalDays; offset += 1) {
    const current = new Date(fromTime + offset * DAY_MS)
    const iso = formatUtcDate(current)
    const weekdayIndex = getMondayFirstWeekdayIndex(current.getUTCDay())
    const absoluteIndex = firstWeekdayIndex + offset
    const weekIndex = Math.floor(absoluteIndex / 7)
    const day = dayByIso.get(iso) ?? null
    const score = day?.score ?? 0

    weeks[weekIndex].cells[weekdayIndex] = {
      iso,
      weekdayIndex,
      weekIndex,
      level: getActivityLevel(score, maxScore),
      score,
      day,
    }

    const month = current.getUTCMonth() + 1
    const monthKey = `${current.getUTCFullYear()}-${month}`
    if (monthKey !== previousMonthKey) {
      previousMonthKey = monthKey
      // 范围首月可能只有几天，若与下个月标签过近则让位于完整月份。
      while (
        monthLabels.length > 0 &&
        weekIndex - monthLabels[monthLabels.length - 1].weekIndex < MIN_MONTH_LABEL_GAP_WEEKS
      ) {
        monthLabels.pop()
      }
      monthLabels.push({ weekIndex, label: `${month}月` })
    }
  }

  return { weeks, monthLabels }
}
