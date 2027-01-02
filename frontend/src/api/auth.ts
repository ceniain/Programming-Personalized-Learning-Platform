import http from './http'

export interface UserOut {
  id: number
  email: string
  role: string
  nickname?: string | null
  avatar_url?: string | null
  bio?: string | null
  status?: number
  created_at?: string | null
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

export async function updateProfile(payload: { nickname?: string; bio?: string }): Promise<UserOut> {
  const { data } = await http.patch('/auth/profile', payload)
  return data
}

export async function updateAvatarPreset(presetId: string): Promise<UserOut> {
  const { data } = await http.put('/auth/avatar/preset', { preset_id: presetId })
  return data
}

export async function uploadAvatar(file: File): Promise<UserOut> {
  const fd = new FormData()
  fd.append('file', file)
  const { data } = await http.post('/auth/avatar', fd)
  return data
}

export async function resetAvatar(): Promise<UserOut> {
  const { data } = await http.delete('/auth/avatar')
  return data
}

export async function logoutOthers(): Promise<void> {
  await http.post('/auth/logout-others')
}
