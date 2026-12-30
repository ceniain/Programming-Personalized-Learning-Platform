<template>
  <el-container class="layout">
    <el-aside width="220px" class="aside">
      <div class="logo">编程个性化学习平台</div>
      <el-menu :default-active="active" router class="menu">
        <el-menu-item index="/student/dashboard">首页</el-menu-item>
        <el-menu-item index="/student/review">今日复习</el-menu-item>
        <el-menu-item index="/student/courses">选择方向</el-menu-item>
        <el-menu-item index="/student/chat">AI 答疑</el-menu-item>
        <el-menu-item index="/student/code">在线 IDE</el-menu-item>
        <el-menu-item index="/student/problems">编程题单</el-menu-item>
        <el-menu-item index="/student/profile">学情画像</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">
        <span class="nickname">{{ store.user?.nickname || store.user?.email }}</span>
        <el-button link type="primary" @click="onLogout">退出登录</el-button>
      </el-header>
      <el-main class="main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '../../store/user'

const route = useRoute()
const router = useRouter()
const store = useUserStore()
const active = computed(() => route.path)

function onLogout() {
  store.logout()
  router.push('/login')
}
</script>

<style scoped>
.layout {
  height: 100vh;
}
.aside {
  background: #001529;
}
.logo {
  color: #fff;
  font-weight: 600;
  padding: 18px 16px;
  font-size: 15px;
}
.menu {
  border-right: none;
  background: #001529;
}
.menu :deep(.el-menu-item) {
  color: #b7c0cd;
}
.menu :deep(.el-menu-item.is-active) {
  color: #fff;
  background: #1890ff;
}
.header {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  background: #fff;
  border-bottom: 1px solid #eee;
}
.nickname {
  color: #333;
}
.main {
  background: #f5f7fa;
  overflow: auto;
}
</style>
