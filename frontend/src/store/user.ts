import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchMe, logout as apiLogout, type UserOut } from '../api/auth'

export interface UserInfo {
  id: number
  email: string
  role: string
  nickname?: string | null
  avatar_url?: string | null
  bio?: string | null
  status?: number
  created_at?: string | null
}

export const useUserStore = defineStore('user', () => {
  const user = ref<UserInfo | null>(null)
  const loaded = ref(false)

  function setAuth(u: UserOut | UserInfo) {
    user.value = u
    loaded.value = true
  }

  function updateUser(patch: Partial<UserInfo>) {
    if (!user.value) return
    user.value = { ...user.value, ...patch }
  }

  async function fetchCurrentUser(): Promise<UserInfo | null> {
    if (loaded.value) return user.value
    // 清理旧版本遗留的本地令牌/用户缓存
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    try {
      const u = await fetchMe()
      user.value = u
    } catch {
      user.value = null
    } finally {
      loaded.value = true
    }
    return user.value
  }

  async function logout() {
    try {
      await apiLogout()
    } catch {
      // 忽略登出接口异常，本地状态仍需清理
    }
    user.value = null
    loaded.value = true
    localStorage.removeItem('token')
    localStorage.removeItem('user')
  }

  return { user, setAuth, updateUser, fetchCurrentUser, logout }
})
