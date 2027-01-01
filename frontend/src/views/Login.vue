<template>
  <div class="login-page">
    <section class="brand-panel">
      <div class="brand-top">
        <span class="brand-mark">学</span>
        <span class="brand-name">编程个性化学习平台</span>
      </div>

      <div class="brand-main">
        <h1 class="brand-title">
          什么都不重要，<br />
          只要你有一颗<em>变好的心</em>
        </h1>
        <p class="brand-desc">基于多智能体与 RAG 的编程学习空间：知识追踪、个性化路径、课程问答与代码沙箱，陪你按自己的节奏慢慢变强。</p>

        <ul class="feature-list">
          <li>BKT 知识追踪</li>
          <li>RAG 课程答疑</li>
          <li>SM-2 智能复习</li>
          <li>多智能体协作</li>
        </ul>
      </div>

      <div class="brand-foot">
        <span class="foot-label">PERSONALIZED LEARNING</span>
        <span class="foot-square"></span>
      </div>
    </section>

    <section class="form-panel">
      <div class="form-wrap">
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
      </div>
    </section>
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
  min-height: 100vh;
  display: grid;
  grid-template-columns: 0.92fr 1.08fr;
  background: var(--cream, #f8f4e9);
}

.brand-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 48px 56px 40px;
  background: var(--mint, #d5eae3);
  border-right: 1px solid rgba(119, 92, 85, 0.12);
  overflow: hidden;
}
.brand-panel::after {
  content: '';
  position: absolute;
  right: 0;
  bottom: 0;
  width: 34%;
  height: 4px;
  background: var(--pink, #fdd3d5);
}

.brand-top {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.brand-mark {
  color: var(--brown, #775c55);
  font-size: 20px;
  font-weight: 700;
}
.brand-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--brown, #775c55);
  letter-spacing: 0.4px;
}

.brand-main {
  max-width: 520px;
  animation: fadeUp 0.5s ease both;
}
.brand-title {
  margin: 0;
  font-size: 42px;
  line-height: 1.42;
  color: var(--ink, #4a3b36);
  font-weight: 700;
  letter-spacing: 0.5px;
}
.brand-title em {
  font-style: normal;
  color: var(--mint-dark, #2f6b5a);
  border-bottom: 6px solid var(--pink, #fdd3d5);
}
.brand-desc {
  margin: 22px 0 28px;
  max-width: 450px;
  color: var(--brown, #775c55);
  font-size: 14px;
  line-height: 1.9;
}

.feature-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 22px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.feature-list li {
  position: relative;
  padding-left: 12px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.feature-list li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  width: 4px;
  height: 4px;
  margin-top: -2px;
  background: var(--brown, #775c55);
}
.feature-list li:nth-child(2)::before,
.feature-list li:nth-child(4)::before {
  background: var(--rose, #8c4a50);
}

.brand-foot {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 10px;
  letter-spacing: 1.8px;
  color: rgba(119, 92, 85, 0.7);
}
.foot-square {
  width: 10px;
  height: 10px;
  background: var(--pink, #fdd3d5);
  animation: squareFloat 4s ease-in-out infinite;
}

.form-panel {
  display: flex;
  align-items: center;
  padding: 48px 56px 48px 72px;
  background: var(--cream, #f8f4e9);
}
.form-wrap {
  width: 100%;
  max-width: 400px;
  animation: fadeUp 0.55s ease 0.06s both;
}
.card-kicker {
  font-size: 10px;
  letter-spacing: 1.8px;
  font-weight: 700;
  color: var(--mint-deep, #3f7c6a);
}
.title {
  margin: 8px 0 4px;
  font-size: 26px;
  color: var(--ink, #4a3b36);
  font-weight: 700;
}
.subtitle {
  margin: 0 0 10px;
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
  margin: 8px 0 6px 1px;
}
.submit {
  width: 100%;
  margin-top: 6px;
  height: 44px;
  font-size: 15px;
  letter-spacing: 2px;
}
.form-tip {
  margin-top: 14px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

@keyframes fadeUp {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@keyframes squareFloat {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-7px);
  }
}

@media (max-width: 900px) {
  .login-page {
    grid-template-columns: 1fr;
  }
  .brand-panel {
    padding: 28px 24px;
    border-right: none;
    border-bottom: 1px solid rgba(119, 92, 85, 0.12);
  }
  .brand-title {
    font-size: 28px;
  }
  .brand-desc {
    margin: 14px 0 16px;
  }
  .brand-foot {
    display: none;
  }
  .form-panel {
    padding: 28px 24px 44px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .brand-main,
  .form-wrap,
  .foot-square {
    animation: none;
  }
}
</style>
