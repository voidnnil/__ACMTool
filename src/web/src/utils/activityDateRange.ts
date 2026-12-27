const DAY_MS = 86_400_000
const ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/
const SHANGHAI_TIME_ZONE = 'Asia/Shanghai'

export type HeatmapRangePreset = 'sixPlusOne' | 'ninePlusThree'
export type HeatmapRangeKind = HeatmapRangePreset | 'custom'

export interface HeatmapDateRange {
  from: string
  to: string
}

interface CalendarDateParts {
  year: number
  month: number
  day: number
}

function parseIsoDate(iso: string): CalendarDateParts | null {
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

export function getShanghaiTodayIso(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: SHANGHAI_TIME_ZONE,
    calendar: 'gregory',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now)
  const values: Record<string, string> = {}
  for (const part of parts) {
    if (part.type === 'year' || part.type === 'month' || part.type === 'day') {
      values[part.type] = part.value
    }
  }
  return `${values.year}-${values.month}-${values.day}`
}

export function addDaysToIsoDate(iso: string, offsetDays: number): string {
  const parts = parseIsoDate(iso)
  if (!parts) {
    return iso
  }
  const date = new Date(Date.UTC(parts.year, parts.month - 1, parts.day) + offsetDays * DAY_MS)
  return formatUtcDate(date)
}

export function addMonthsToIsoDate(iso: string, offsetMonths: number): string {
  const parts = parseIsoDate(iso)
  if (!parts) {
    return iso
  }
  const targetMonthIndex = parts.year * 12 + (parts.month - 1) + offsetMonths
  const targetYear = Math.floor(targetMonthIndex / 12)
  const targetMonth = ((targetMonthIndex % 12) + 12) % 12
  const lastDayOfTargetMonth = new Date(
    Date.UTC(targetYear, targetMonth + 1, 0),
  ).getUTCDate()
  return formatUtcDate(
    new Date(
      Date.UTC(
        targetYear,
        targetMonth,
        Math.min(parts.day, lastDayOfTargetMonth),
      ),
    ),
  )
}

export function getPresetDateRange(
  preset: HeatmapRangePreset,
  now: Date = new Date(),
): HeatmapDateRange {
  const today = getShanghaiTodayIso(now)
  if (preset === 'sixPlusOne') {
    return {
      from: addMonthsToIsoDate(today, -6),
      to: addMonthsToIsoDate(today, 1),
    }
  }
  return {
    from: addMonthsToIsoDate(today, -9),
    to: addMonthsToIsoDate(today, 3),
  }
}

export function isValidIsoDate(iso: string): boolean {
  return parseIsoDate(iso) !== null
}
