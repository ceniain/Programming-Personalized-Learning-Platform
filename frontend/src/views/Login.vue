<template>
  <div class="login-page">
    <div class="login-shell">
      <section class="brand-panel">
        <div class="brand-top">
          <span class="brand-badge">学</span>
          <span class="brand-name">编程个性化学习平台</span>
        </div>

        <h1 class="brand-slogan">
          什么都不重要，
          <br />
          只要你有一颗变好的心
        </h1>
        <img class="sparkle-accent" src="../assets/decor/sparkle.webp" alt="" aria-hidden="true" />

        <div class="route-block">
          <div class="route-title">学习过程</div>
          <svg class="learning-route" viewBox="0 0 480 280" role="img" aria-label="学习过程路径">
            <polyline
              class="route-line"
              points="36,238 118,176 196,210 290,112 370,148 444,58"
              fill="none"
              stroke="#775c55"
              stroke-width="2"
            />
            <g v-for="(s, i) in steps" :key="s.label">
              <circle :cx="s.x" :cy="s.y" r="7" :fill="i % 2 === 0 ? '#d5eae3' : '#fdd3d5'" stroke="#3f7c6a" stroke-width="2" />
              <text :x="s.lx" :y="s.ly" :text-anchor="s.anchor" class="route-label">{{ s.label }}</text>
            </g>
          </svg>
        </div>
      </section>

      <section class="form-panel">
        <el-card class="login-card" shadow="never">
          <h2 class="title">{{ mode === 'login' ? '账号登录' : '创建账号' }}</h2>

          <el-tabs v-model="mode" class="login-tabs">
            <el-tab-pane label="登录" name="login" />
            <el-tab-pane label="注册" name="register" />
          </el-tabs>

          <el-form @submit.prevent="onSubmit">
            <div class="field-label">邮箱</div>
            <el-form-item>
              <el-input
                v-model="email"
                size="large"
                placeholder="请输入邮箱"
                autocomplete="username"
                @keyup.enter="onSubmit"
              />
            </el-form-item>
            <div class="field-label">密码</div>
            <el-form-item>
              <el-input
                v-model="password"
                size="large"
                type="password"
                :placeholder="mode === 'register' ? '密码（至少 8 位，含字母和数字）' : '请输入密码'"
                show-password
                autocomplete="current-password"
                @keyup.enter="onSubmit"
              />
            </el-form-item>
            <el-button type="primary" size="large" class="submit" :loading="submitting" @click="onSubmit">
              {{ mode === 'login' ? '登录' : '注册' }}
            </el-button>
          </el-form>

          <div class="form-tip">注册密码需至少 8 位且同时包含字母和数字 · 演示账号：demo@example.com / Demo12345</div>
        </el-card>
      </section>
    </div>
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
const submitting = ref(false)
const router = useRouter()
const store = useUserStore()

const steps = [
  { x: 36, y: 238, lx: 30, ly: 264, anchor: 'start', label: '01 选择方向' },
  { x: 118, y: 176, lx: 110, ly: 202, anchor: 'start', label: '02 入学测评' },
  { x: 196, y: 210, lx: 188, ly: 236, anchor: 'start', label: '03 生成路径' },
  { x: 290, y: 112, lx: 284, ly: 88, anchor: 'start', label: '04 知识点学习' },
  { x: 370, y: 148, lx: 364, ly: 174, anchor: 'start', label: '05 在线 IDE / 刷题' },
  { x: 444, y: 58, lx: 432, ly: 38, anchor: 'end', label: '06 复习与画像' },
]

async function onSubmit() {
  if (submitting.value) return
  if (!email.value || !password.value) {
    ElMessage.warning('请填写邮箱和密码')
    return
  }
  if (mode.value === 'register' && !/^(?=.*[A-Za-z])(?=.*\d).{8,}$/.test(password.value)) {
    ElMessage.warning('密码至少 8 位，且需同时包含字母和数字')
    return
  }
  submitting.value = true
  try {
    const res = mode.value === 'login' ? await login(email.value, password.value) : await register(email.value, password.value)
    store.setAuth(res.user)
    ElMessage.success(mode.value === 'login' ? '登录成功' : '注册成功')
    router.push(res.user.role === 'admin' ? '/admin/dashboard' : '/student/dashboard')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 20px;
  background: var(--cream, #f8f4e9);
}

.login-shell {
  width: min(1000px, 100%);
  display: grid;
  grid-template-columns: 1.05fr 0.95fr;
  gap: 0;
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 6px;
  background: var(--surface, #fffdf8);
}

.brand-panel {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 38px 34px 26px;
  background: var(--mint-soft, #eef7f3);
  border-right: 1px solid var(--border, #e6ddd0);
  border-radius: 6px 0 0 6px;
}
.brand-panel::before {
  content: '';
  position: absolute;
  right: -6%;
  bottom: -5%;
  width: 80%;
  height: 94%;
  background: url('../assets/decor/deer.webp') right bottom / contain no-repeat;
  opacity: 0.26;
  pointer-events: none;
  z-index: 0;
}
.brand-panel > * {
  position: relative;
  z-index: 1;
}
.brand-panel > .sparkle-accent {
  position: absolute;
  top: 92px;
  right: 26px;
  width: 104px;
  height: auto;
  opacity: 0.72;
  pointer-events: none;
  z-index: 1;
}
.brand-top {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 30px;
}
.brand-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 4px;
  background: var(--brown, #775c55);
  color: var(--cream, #f8f4e9);
  font-size: 16px;
  font-weight: 700;
}
.brand-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--brown, #775c55);
}

.brand-slogan {
  margin: 0 0 26px;
  font-size: 30px;
  line-height: 1.45;
  color: var(--ink, #4a3b36);
  font-weight: 700;
  letter-spacing: 0.5px;
}

.route-block {
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid rgba(119, 92, 85, 0.16);
}
.route-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--brown, #775c55);
  margin-bottom: 4px;
}
.learning-route {
  display: block;
  width: 100%;
  height: auto;
}
.route-line {
  stroke-dasharray: 5 5;
  animation: routeDash 18s linear infinite;
}
.route-label {
  font-family: var(--font-sans, 'PingFang SC', 'Microsoft YaHei', sans-serif);
  font-size: 12px;
  fill: var(--ink, #4a3b36);
  font-weight: 600;
}

.form-panel {
  display: flex;
  align-items: center;
  padding: 30px 32px;
}
.login-card {
  width: 100%;
  border: none;
  background: transparent;
}
.login-card :deep(.el-card__body) {
  padding: 0;
}
.title {
  margin: 0 0 8px;
  font-size: 22px;
  color: var(--ink, #4a3b36);
  font-weight: 700;
}
.login-tabs :deep(.el-tabs__item) {
  font-size: 14px;
  font-weight: 600;
  color: var(--muted, #9c8a82);
}
.login-tabs :deep(.el-tabs__item.is-active) {
  color: var(--mint-dark, #2f6b5a);
}
.login-tabs :deep(.el-tabs__active-bar) {
  background: var(--mint-deep, #3f7c6a);
  height: 2px;
}
.login-tabs :deep(.el-tabs__nav-wrap::after) {
  height: 1px;
  background: var(--border-light, #efe8de);
}
.field-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--brown, #775c55);
  margin: 6px 0 6px 2px;
}
.submit {
  width: 100%;
  margin-top: 6px;
  height: 42px;
  font-size: 14px;
  letter-spacing: 1px;
  border-radius: 2px;
}
.form-tip {
  margin-top: 14px;
  text-align: center;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

@keyframes routeDash {
  from {
    stroke-dashoffset: 0;
  }
  to {
    stroke-dashoffset: -200;
  }
}

@media (max-width: 820px) {
  .login-shell {
    grid-template-columns: 1fr;
  }
  .brand-panel {
    border-right: none;
    border-bottom: 1px solid var(--border, #e6ddd0);
    border-radius: 6px 6px 0 0;
    padding: 24px 20px 16px;
  }
  .brand-panel::before {
    width: 54%;
    height: 90%;
    right: -4%;
    bottom: -6%;
    opacity: 0.16;
  }
  .brand-panel > .sparkle-accent {
    display: none;
  }
  .brand-slogan {
    font-size: 22px;
    margin-bottom: 16px;
  }
  .form-panel {
    padding: 22px 20px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .route-line {
    animation: none;
  }
}
</style>
