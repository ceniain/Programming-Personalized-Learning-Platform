<template>
  <div class="login-page">
    <div class="bg-grid"></div>
    <span class="blob blob-mint"></span>
    <span class="blob blob-pink"></span>
    <span class="blob blob-cream"></span>

    <div class="login-shell">
      <section class="brand-panel">
        <div class="brand-top">
          <span class="brand-badge">学</span>
          <span class="brand-name">编程个性化学习平台</span>
        </div>

        <h1 class="brand-title">
          把每一次练习
          <br />
          变成<em>看得见的进步</em>
        </h1>
        <p class="brand-desc">
          基于多智能体与 RAG 的编程学习空间：知识追踪、个性化路径、课程问答与代码沙箱，陪你按自己的节奏慢慢变强。
        </p>

        <div class="feature-chips">
          <span class="chip chip-1">BKT 知识追踪</span>
          <span class="chip chip-2">RAG 课程答疑</span>
          <span class="chip chip-3">SM-2 智能复习</span>
          <span class="chip chip-4">多智能体协作</span>
        </div>

        <div class="floating-code code-a">
          <span class="dot"></span><span class="dot"></span><span class="dot"></span>
          <div class="code-line w80"></div>
          <div class="code-line w55"></div>
          <div class="code-line w70"></div>
        </div>
        <div class="floating-badge">
          <span class="badge-ring"></span>
          <span>掌握度实时生长</span>
        </div>
      </section>

      <section class="form-panel">
        <el-card class="login-card" shadow="never">
          <div class="card-kicker">WELCOME BACK</div>
          <h2 class="title">{{ mode === 'login' ? '欢迎回来' : '创建学习账号' }}</h2>
          <p class="subtitle">
            {{ mode === 'login' ? '登录后继续你的学习路径' : '注册后选择方向，开启个性化学习' }}
          </p>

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
                placeholder="密码（至少 6 位）"
                show-password
                autocomplete="current-password"
                @keyup.enter="onSubmit"
              />
            </el-form-item>
            <el-button type="primary" size="large" class="submit" :loading="submitting" @click="onSubmit">
              {{ mode === 'login' ? '登录' : '注册' }}
            </el-button>
          </el-form>

          <div class="form-tip">演示账号：demo@example.com / 123456</div>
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

async function onSubmit() {
  if (submitting.value) return
  if (!email.value || !password.value) {
    ElMessage.warning('请填写邮箱和密码')
    return
  }
  submitting.value = true
  try {
    const res = mode.value === 'login' ? await login(email.value, password.value) : await register(email.value, password.value)
    store.setAuth(res.access_token, res.user)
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
  position: relative;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 28px 20px;
  overflow: hidden;
  background:
    radial-gradient(circle at 12% 18%, rgba(213, 234, 227, 0.9), transparent 42%),
    radial-gradient(circle at 88% 82%, rgba(253, 211, 213, 0.75), transparent 40%),
    var(--cream, #f8f4e9);
}

.bg-grid {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(119, 92, 85, 0.12) 1px, transparent 1px);
  background-size: 26px 26px;
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.55), transparent 80%);
  pointer-events: none;
}

.blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(8px);
  pointer-events: none;
  animation: blobFloat 14s ease-in-out infinite alternate;
}
.blob-mint {
  width: 320px;
  height: 320px;
  top: -90px;
  left: -70px;
  background: rgba(213, 234, 227, 0.95);
}
.blob-pink {
  width: 260px;
  height: 260px;
  right: -60px;
  bottom: -70px;
  background: rgba(253, 211, 213, 0.85);
  animation-delay: -5s;
  animation-duration: 16s;
}
.blob-cream {
  width: 200px;
  height: 200px;
  right: 18%;
  top: 8%;
  background: rgba(255, 253, 248, 0.9);
  animation-delay: -8s;
  animation-duration: 18s;
}

.login-shell {
  position: relative;
  z-index: 1;
  width: min(1020px, 100%);
  display: grid;
  grid-template-columns: 1.08fr 0.92fr;
  gap: 28px;
  align-items: stretch;
}

.brand-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 520px;
  padding: 40px 36px;
  border-radius: 26px;
  background: linear-gradient(155deg, #d5eae3 0%, #e8f4ef 42%, #fdf1f2 100%);
  border: 1px solid rgba(255, 255, 255, 0.8);
  box-shadow: 0 18px 46px rgba(119, 92, 85, 0.14);
  overflow: hidden;
  animation: fadeUp 0.6s ease both;
}
.brand-panel::after {
  content: '';
  position: absolute;
  width: 220px;
  height: 220px;
  right: -80px;
  top: -70px;
  border-radius: 50%;
  border: 28px solid rgba(255, 253, 248, 0.55);
  pointer-events: none;
}

.brand-top {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 34px;
}
.brand-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 14px;
  background: var(--brown, #775c55);
  color: var(--cream, #f8f4e9);
  font-size: 18px;
  font-weight: 700;
  box-shadow: 0 8px 18px rgba(119, 92, 85, 0.25);
}
.brand-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--brown, #775c55);
  letter-spacing: 0.4px;
}

.brand-title {
  margin: 0;
  font-size: 34px;
  line-height: 1.35;
  color: var(--ink, #4a3b36);
  font-weight: 700;
  letter-spacing: 0.5px;
}
.brand-title em {
  font-style: normal;
  color: var(--mint-dark, #2f6b5a);
  position: relative;
}
.brand-title em::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 3px;
  height: 9px;
  border-radius: 999px;
  background: rgba(253, 211, 213, 0.85);
  z-index: -1;
}
.brand-desc {
  margin: 18px 0 26px;
  max-width: 430px;
  color: var(--brown, #775c55);
  font-size: 14px;
  line-height: 1.85;
}

.feature-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  max-width: 420px;
}
.chip {
  padding: 7px 14px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
  background: rgba(255, 253, 248, 0.82);
  border: 1px solid rgba(119, 92, 85, 0.12);
  box-shadow: 0 4px 12px rgba(119, 92, 85, 0.08);
  animation: chipFloat 5.5s ease-in-out infinite;
}
.chip-2 {
  background: var(--pink, #fdd3d5);
  color: var(--rose, #8c4a50);
  animation-delay: -1.4s;
}
.chip-3 {
  animation-delay: -2.6s;
}
.chip-4 {
  background: var(--mint, #d5eae3);
  animation-delay: -3.8s;
}

.floating-code {
  position: absolute;
  right: 26px;
  bottom: 30px;
  width: 148px;
  padding: 12px 14px;
  border-radius: 16px;
  background: rgba(255, 253, 248, 0.9);
  border: 1px solid rgba(255, 255, 255, 0.9);
  box-shadow: 0 12px 26px rgba(119, 92, 85, 0.16);
  animation: floatSlow 7s ease-in-out infinite;
  backdrop-filter: blur(6px);
}
.floating-code .dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-right: 4px;
  background: var(--pink, #fdd3d5);
}
.floating-code .dot:nth-child(2) {
  background: var(--mint, #d5eae3);
}
.floating-code .dot:nth-child(3) {
  background: var(--brown, #775c55);
  opacity: 0.5;
}
.code-line {
  height: 6px;
  margin-top: 9px;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--mint, #d5eae3), rgba(213, 234, 227, 0.25));
}
.code-line.w80 {
  width: 80%;
}
.code-line.w55 {
  width: 55%;
  background: linear-gradient(90deg, var(--pink, #fdd3d5), rgba(253, 211, 213, 0.25));
}
.code-line.w70 {
  width: 70%;
}

.floating-badge {
  position: absolute;
  left: 34px;
  bottom: 34px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba(119, 92, 85, 0.92);
  color: var(--cream, #f8f4e9);
  font-size: 12px;
  box-shadow: 0 10px 22px rgba(74, 59, 54, 0.22);
  animation: floatSlow 6s ease-in-out infinite reverse;
}
.badge-ring {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--mint, #d5eae3);
  box-shadow: 0 0 0 4px rgba(213, 234, 227, 0.25);
}

.form-panel {
  display: flex;
  align-items: center;
  animation: fadeUp 0.7s ease 0.08s both;
}
.login-card {
  width: 100%;
  padding: 10px 8px;
  border-radius: 24px;
  border: 1px solid rgba(230, 221, 208, 0.9);
  background: rgba(255, 253, 248, 0.94);
  box-shadow: 0 18px 46px rgba(119, 92, 85, 0.13);
  backdrop-filter: blur(8px);
}
.card-kicker {
  font-size: 10px;
  letter-spacing: 1.8px;
  font-weight: 700;
  color: var(--mint-deep, #3f7c6a);
}
.title {
  margin: 6px 0 4px;
  font-size: 24px;
  color: var(--ink, #4a3b36);
  font-weight: 700;
}
.subtitle {
  margin: 0 0 8px;
  color: var(--muted, #9c8a82);
  font-size: 13px;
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
  height: 3px;
  border-radius: 999px;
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
  margin-top: 4px;
  height: 44px;
  font-size: 15px;
  letter-spacing: 2px;
  border-radius: 12px;
  box-shadow: 0 10px 20px rgba(63, 124, 106, 0.22);
}
.form-tip {
  margin-top: 14px;
  text-align: center;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

@keyframes blobFloat {
  0% {
    transform: translate(0, 0) scale(1);
  }
  100% {
    transform: translate(22px, -18px) scale(1.06);
  }
}
@keyframes floatSlow {
  0%,
  100% {
    transform: translateY(0) rotate(-1deg);
  }
  50% {
    transform: translateY(-9px) rotate(1deg);
  }
}
@keyframes chipFloat {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-4px);
  }
}
@keyframes fadeUp {
  from {
    opacity: 0;
    transform: translateY(14px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (max-width: 860px) {
  .login-shell {
    grid-template-columns: 1fr;
    max-width: 440px;
  }
  .brand-panel {
    min-height: auto;
    padding: 24px 22px;
  }
  .brand-title {
    font-size: 24px;
  }
  .brand-desc,
  .floating-code,
  .floating-badge {
    display: none;
  }
  .feature-chips {
    margin-top: 4px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .blob,
  .chip,
  .floating-code,
  .floating-badge,
  .brand-panel,
  .form-panel {
    animation: none;
  }
}
</style>
