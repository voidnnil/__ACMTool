import http from './http'

export interface LoginResponse {
  access_token: string
  username: string
}

export interface CurrentUserResponse {
  username: string
}

export interface UpdatePasswordPayload {
  current_password: string
  new_password: string
}

export const authApi = {
  async login(password: string): Promise<LoginResponse> {
    const { data } = await http.post<LoginResponse>('/auth/login', { password })
    return data
  },

  async getCurrentUser(): Promise<CurrentUserResponse> {
    const { data } = await http.get<CurrentUserResponse>('/auth/me')
    return data
  },

  async updateUsername(username: string): Promise<CurrentUserResponse> {
    const { data } = await http.patch<CurrentUserResponse>('/auth/me', { username })
    return data
  },

  async updatePassword(payload: UpdatePasswordPayload): Promise<void> {
    await http.patch('/auth/me', payload)
  },
}
