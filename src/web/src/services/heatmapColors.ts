import http from './http'

export interface HeatmapColors {
  low_color: string | null
  high_color: string | null
}

export const heatmapColorsApi = {
  async getColors(): Promise<HeatmapColors> {
    const { data } = await http.get<HeatmapColors>('/activity/colors')
    return data
  },

  async updateColors(payload: HeatmapColors): Promise<HeatmapColors> {
    const { data } = await http.patch<HeatmapColors>('/activity/colors', payload)
    return data
  },
}
