import type { ActivityHeatmapDay } from '@/services/activity'
import { formatScoreValue } from '@/utils/activityHeatmap'

export type LuoguSummary = ActivityHeatmapDay['luogu']
export type AtCoderSummary = ActivityHeatmapDay['atcoder']
export type AtCoderContest = AtCoderSummary['contests'][number]

export function hasLuoguActivity(luogu: LuoguSummary): boolean {
  return (
    luogu.passed_count > 0 ||
    luogu.score > 0 ||
    luogu.by_difficulty.some((item) => item.count > 0)
  )
}

export function hasAtCoderActivity(atcoder: AtCoderSummary): boolean {
  return (
    atcoder.contest_count > 0 ||
    atcoder.contests.length > 0 ||
    atcoder.score > 0 ||
    atcoder.base_score > 0 ||
    atcoder.rating_extra_score > 0
  )
}

export function hasDayActivity(day: ActivityHeatmapDay): boolean {
  return hasLuoguActivity(day.luogu) || hasAtCoderActivity(day.atcoder)
}

export function formatSeries(series: AtCoderContest['series']): string {
  return series.toUpperCase()
}

export function formatContestRating(contest: AtCoderContest): string {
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

export function formatContestScore(contest: AtCoderContest): string {
  const total = `得分 ${formatScoreValue(contest.score)}`
  if (contest.base_score === 0 && contest.rating_extra_score === 0) {
    return total
  }
  return `${total}（基础 ${formatScoreValue(contest.base_score)} + Rating 额外 ${formatScoreValue(contest.rating_extra_score)}）`
}
