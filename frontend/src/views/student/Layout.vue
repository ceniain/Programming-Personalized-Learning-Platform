<template>
  <el-container class="app-layout">
    <el-aside class="app-aside" :class="{ collapsed }">
      <div class="app-logo">
        <span class="brand-mark">学</span>
        <div v-show="!collapsed" class="brand-text">
          <b>编程个性化学习平台</b>
          <small>PERSONALIZED LEARNING</small>
        </div>
      </div>
      <el-menu :default-active="active" router class="app-menu">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path" :title="item.label">
          <NavIcon :name="item.icon" />
          <span v-show="!collapsed" class="nav-label">{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div v-show="!collapsed" class="aside-user is-link" title="进入个人主页" @click="$router.push('/student/account')">
        <img v-if="avatarUrlSrc" :src="avatarUrlSrc" class="avatar avatar-img" alt="头像" />
        <span v-else class="avatar">{{ initial }}</span>
        <div class="user-meta">
          <span class="user-name">{{ nickname }}</span>
          <span class="user-role">学生 · 学习进行中</span>
        </div>
      </div>
    </el-aside>
    <el-container class="app-body">
      <el-header class="app-header">
        <div class="header-left">
          <button class="collapse-btn" :aria-label="collapsed ? '展开侧边栏' : '收起侧边栏'" @click="collapsed = !collapsed">
            <NavIcon name="collapse" />
          </button>
          <span class="page-title">{{ pageTitle }}</span>
        </div>
        <div class="header-right">
          <span class="nickname is-link" title="进入个人主页" @click="$router.push('/student/account')">{{ nickname }}</span>
          <el-button link class="logout-btn" @click="onLogout">退出登录</el-button>
        </div>
      </el-header>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import NavIcon from '../../components/NavIcon.vue'
import { useUserStore } from '../../store/user'
import { avatarSrc } from '../../utils/avatar'
import { applyDecorPref } from '../../utils/decor'
import { getPreferences } from '../../api/student'

const route = useRoute()
const router = useRouter()
const store = useUserStore()
const active = computed(() => route.path)
const collapsed = ref(window.innerWidth < 1024)

const menus = [
  { path: '/student/dashboard', label: '首页', icon: 'home' },
  { path: '/student/review', label: '今日复习', icon: 'review' },
  { path: '/student/courses', label: '选择方向', icon: 'courses' },
  { path: '/student/chat', label: 'AI 答疑', icon: 'chat' },
  { path: '/student/code', label: '在线 IDE', icon: 'code' },
  { path: '/student/problems', label: '编程题单', icon: 'problems' },
  { path: '/student/generate', label: '智能出题', icon: 'spark' },
  { path: '/student/profile', label: '学情画像', icon: 'profile' },
]

const pageTitle = computed(() => {
  const p = route.path
  if (p.startsWith('/student/path/')) return '学习路径'
  if (p.startsWith('/student/graph/')) return '知识图谱'
  if (p.startsWith('/student/learn/')) return '知识点学习'
  if (p.startsWith('/student/onboarding/')) return '入学测评'
  if (p === '/student/account') return '个人主页'
  return menus.find((m) => m.path === p)?.label || '学习中心'
})

const nickname = computed(() => store.user?.nickname || store.user?.email || '同学')
const avatarUrlSrc = computed(() => avatarSrc(store.user?.avatar_url))
const initial = computed(() => (nickname.value || '同').slice(0, 1).toUpperCase())

async function onLogout() {
  await store.logout()
  applyDecorPref(true)
  router.push('/login')
}

onMounted(async () => {
  try {
    const prefs = await getPreferences()
    applyDecorPref(prefs.show_decorations)
  } catch {
    // 偏好加载失败不影响页面使用，保持默认显示装饰
  }
})
</script>
