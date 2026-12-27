import http from './http'

export interface ImportantDate {
  id: number
  date: string
  name: string
}

export const importantDatesApi = {
  async list(): Promise<ImportantDate[]> {
    const { data } = await http.get<{ important_dates: ImportantDate[] }>('/important-dates')
    return data.important_dates
  },

  async create(payload: { date: string; name: string }): Promise<ImportantDate> {
    const { data } = await http.post<ImportantDate>('/important-dates', payload)
    return data
  },

  async update(id: number, payload: { date?: string; name?: string }): Promise<ImportantDate> {
    const { data } = await http.patch<ImportantDate>(`/important-dates/${id}`, payload)
    return data
  },

  async remove(id: number): Promise<void> {
    await http.delete(`/important-dates/${id}`)
  },
}
