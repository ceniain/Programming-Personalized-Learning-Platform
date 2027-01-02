<template>
  <el-container class="app-layout admin">
    <el-aside class="app-aside" :class="{ collapsed }">
      <div class="app-logo">
        <span class="brand-mark">管</span>
        <div v-show="!collapsed" class="brand-text">
          <b>管理后台</b>
          <small>ADMIN CONSOLE</small>
        </div>
      </div>
      <el-menu :default-active="active" router class="app-menu">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path" :title="item.label">
          <NavIcon :name="item.icon" />
          <span v-show="!collapsed" class="nav-label">{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div v-show="!collapsed" class="aside-user is-link" title="进入个人主页" @click="$router.push('/admin/account')">
        <img v-if="avatarUrlSrc" :src="avatarUrlSrc" class="avatar avatar-img" alt="头像" />
        <span v-else class="avatar">{{ initial }}</span>
        <div class="user-meta">
          <span class="user-name">{{ nickname }}</span>
          <span class="user-role">管理员 · 平台运营</span>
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
          <span class="admin-badge">管理后台</span>
        </div>
        <div class="header-right">
          <span class="nickname is-link" title="进入个人主页" @click="$router.push('/admin/account')">{{ nickname }}</span>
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
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import NavIcon from '../../components/NavIcon.vue'
import { useUserStore } from '../../store/user'
import { avatarSrc } from '../../utils/avatar'

const route = useRoute()
const router = useRouter()
const store = useUserStore()
const active = computed(() => route.path)
const collapsed = ref(window.innerWidth < 1024)

const menus = [
  { path: '/admin/dashboard', label: '数据看板', icon: 'dashboard' },
  { path: '/admin/users', label: '用户管理', icon: 'users' },
  { path: '/admin/courses', label: '课程方向', icon: 'courses' },
  { path: '/admin/kb', label: '知识库管理', icon: 'kb' },
  { path: '/admin/graph', label: '知识图谱', icon: 'graph' },
  { path: '/admin/questions', label: '题库管理', icon: 'questions' },
  { path: '/admin/question-review', label: '出题审核', icon: 'review' },
  { path: '/admin/messages', label: '学生留言', icon: 'messages' },
  { path: '/admin/template', label: '路径模板', icon: 'template' },
]

const pageTitle = computed(() => {
  if (route.path === '/admin/account') return '个人主页'
  return menus.find((m) => m.path === route.path)?.label || '管理后台'
})
const nickname = computed(() => store.user?.nickname || store.user?.email || '管理员')
const avatarUrlSrc = computed(() => avatarSrc(store.user?.avatar_url))
const initial = computed(() => (nickname.value || '管').slice(0, 1).toUpperCase())

async function onLogout() {
  await store.logout()
  router.push('/login')
}
</script>
