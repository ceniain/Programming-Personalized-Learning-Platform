import http from './http'

export interface AuthResult {
  access_token: string
  token_type: string
  user: { id: number; email: string; role: string; nickname?: string | null }
}

export async function register(email: string, password: string): Promise<AuthResult> {
  const { data } = await http.post('/auth/register', { email, password })
  return data
}

export async function login(email: string, password: string): Promise<AuthResult> {
  const { data } = await http.post('/auth/login', { email, password })
  return data
}
