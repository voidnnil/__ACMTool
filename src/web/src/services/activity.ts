import http from './http'

export interface ActivityHeatmapResponse {
  from: string
  to: string
  max_score: number
  days: ActivityHeatmapDay[]
}

export interface ActivityHeatmapDay {
  date: string
  score: number
  luogu: {
    passed_count: number
    score: number
    by_difficulty: Array<{
      key: string
      label: string
      count: number
      weight: number
      score: number
    }>
  }
  atcoder: {
    contest_count: number
    base_score: number
    rating_extra_score: number
    score: number
    rating_change: number | null
    contests: Array<{
      contest_id: string
      contest_name: string
      series: 'abc' | 'arc' | 'agc'
      started_at: string
      rating_before: number | null
      rating_after: number | null
      rating_change: number | null
      base_score: number
      rating_extra_score: number
      score: number
    }>
  }
}

export interface ActivityHeatmapParams {
  from?: string
  to?: string
}

export const activityApi = {
  async getHeatmap(params?: ActivityHeatmapParams): Promise<ActivityHeatmapResponse> {
    const { data } = await http.get<ActivityHeatmapResponse>('/activity/heatmap', { params })
    return data
  },
}
