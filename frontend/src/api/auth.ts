import http from './http'

export interface UserOut {
  id: number
  email: string
  role: string
  nickname?: string | null
}

export interface AuthResult {
  access_token: string
  token_type: string
  user: UserOut
}

export async function register(email: string, password: string): Promise<AuthResult> {
  const { data } = await http.post('/auth/register', { email, password })
  return data
}

export async function login(email: string, password: string): Promise<AuthResult> {
  const { data } = await http.post('/auth/login', { email, password })
  return data
}

export async function logout(): Promise<void> {
  await http.post('/auth/logout')
}

export async function fetchMe(): Promise<UserOut> {
  const { data } = await http.get('/auth/me')
  return data
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  await http.post('/auth/change-password', { old_password: oldPassword, new_password: newPassword })
}
