<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2 class="title">编程个性化学习平台</h2>
      <el-tabs v-model="mode">
        <el-tab-pane label="登录" name="login" />
        <el-tab-pane label="注册" name="register" />
      </el-tabs>
      <el-form @submit.prevent="onSubmit">
        <el-form-item>
          <el-input v-model="email" placeholder="邮箱" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="password" type="password" placeholder="密码（至少 6 位）" show-password />
        </el-form-item>
        <el-button type="primary" class="submit" @click="onSubmit">
          {{ mode === 'login' ? '登录' : '注册' }}
        </el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { useUserStore } from '../store/user'
import { login, register } from '../api/auth'

const mode = ref<'login' | 'register'>('login')
const email = ref('')
const password = ref('')
const router = useRouter()
const store = useUserStore()

async function onSubmit() {
  if (!email.value || !password.value) {
    ElMessage.warning('请填写邮箱和密码')
    return
  }
  try {
    const res = mode.value === 'login' ? await login(email.value, password.value) : await register(email.value, password.value)
    store.setAuth(res.access_token, res.user)
    ElMessage.success(mode.value === 'login' ? '登录成功' : '注册成功')
    router.push(res.user.role === 'admin' ? '/admin/dashboard' : '/student/dashboard')
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}
</script>

<style scoped>
.login-wrap {
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f5f7fa;
}
.login-card {
  width: 380px;
}
.title {
  text-align: center;
  margin-bottom: 12px;
}
.submit {
  width: 100%;
}
</style>
