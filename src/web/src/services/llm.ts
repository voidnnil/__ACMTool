import http from './http'

export interface LlmSettings {
  has_api_key: boolean
  model: string
}

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface LlmChatResponse {
  reply: string
  actions?: Array<{ name: string; ok: boolean; error?: string | null }>
}

export const llmApi = {
  async getSettings(): Promise<LlmSettings> {
    const { data } = await http.get<LlmSettings>('/llm/settings')
    return data
  },

  async updateSettings(apiKey: string | null): Promise<LlmSettings> {
    const { data } = await http.patch<LlmSettings>('/llm/settings', { api_key: apiKey })
    return data
  },

  async chat(messages: ChatMessage[]): Promise<LlmChatResponse> {
    const { data } = await http.post<LlmChatResponse>('/llm/chat', { messages })
    return data
  },
}
