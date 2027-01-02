<template>
  <div class="dashboard">
    <section class="welcome-hero">
      <div class="hero-copy">
        <h2>你好，{{ nickname }}</h2>
        <p>可先复习到期知识点，再继续当前学习路径。</p>
        <div class="hero-actions">
          <el-button type="primary" @click="goStart">{{ enrolled.length ? '继续学习' : '选择学习方向' }}</el-button>
          <el-button @click="$router.push('/student/review')">今日复习</el-button>
        </div>
      </div>
      <img class="hero-sparkle" :src="sparkleImg" alt="" aria-hidden="true" />
      <div class="streak-card">
        <img class="streak-cupcake" :src="cupcakeImg" alt="" aria-hidden="true" />
        <span class="streak-num">{{ streakDays }}</span>
        <span class="streak-label">连续学习天数</span>
      </div>
    </section>

    <div v-if="prefs" class="goal-strip mb">
      <div class="goal-item">
        <div class="goal-line">
          <span>今日目标</span>
          <b>{{ prefs.progress.daily_done }} / {{ prefs.progress.daily_target }} 题</b>
        </div>
        <el-progress :percentage="goalPct(prefs.progress.daily_done, prefs.progress.daily_target)" :show-text="false" :stroke-width="8" />
      </div>
      <div class="goal-item">
        <div class="goal-line">
          <span>本周目标</span>
          <b>{{ prefs.progress.weekly_done }} / {{ prefs.progress.weekly_target }} 天</b>
        </div>
        <el-progress :percentage="goalPct(prefs.progress.weekly_done, prefs.progress.weekly_target)" :show-text="false" :stroke-width="8" />
      </div>
      <el-button link type="primary" size="small" @click="$router.push({ path: '/student/account', query: { tab: 'goals' } })">
        调整目标 →
      </el-button>
    </div>

    <el-alert
      v-if="enrolled.length === 0"
      type="info"
      show-icon
      :closable="false"
      class="mb welcome-alert"
      title="尚未选择学习方向"
      description="请先选择你感兴趣的学习方向，系统将为你生成个性化的学习路径。"
    >
      <template #default>
        <el-button type="primary" size="small" @click="$router.push('/student/courses')">去选择方向</el-button>
      </template>
    </el-alert>

    <el-card class="mb review-panel">
      <template #header>
        <div class="card-head">
          <b>今日待复习（{{ reviewToday.length }}）</b>
          <el-button link type="primary" size="small" @click="$router.push('/student/review')">查看复习计划 →</el-button>
        </div>
      </template>
      <el-empty
        v-if="!reviewToday.length"
        :image="succulentImg"
        :image-size="64"
        description="今日暂无到期复习；完成练习后，系统会按 SM-2 算法自动安排复习时间"
      />
      <el-row v-else :gutter="12">
        <el-col v-for="n in reviewToday" :key="n.node_id" :span="6">
          <el-card shadow="never" class="review-card" @click="goLearn(n)">
            <div class="review-status">{{ n.course_name }}</div>
            <div class="review-kp">{{ n.kp_name }}</div>
            <div class="review-date">应复习日期：{{ n.next_review_at }}</div>
          </el-card>
        </el-col>
      </el-row>
    </el-card>

    <div class="section-head">
      <h3>我的方向</h3>
      <span class="section-sub">共 {{ enrolled.length }} 个学习方向</span>
    </div>
    <el-row :gutter="16">
      <el-col v-for="c in enrolled" :key="c.id" :span="8">
        <el-card class="course-card" :class="`course-${c.code}`">
          <div class="course-top">
            <div class="course-name">{{ c.name }}</div>
            <span class="course-code">{{ (c.code || '').toUpperCase() }}</span>
          </div>
          <div class="course-desc">{{ c.description || c.code }}</div>
          <div class="course-actions">
            <el-button size="small" type="primary" @click="$router.push(`/student/path/${c.id}`)">学习路径</el-button>
            <el-button size="small" @click="$router.push(`/student/graph/${c.id}`)">知识图谱</el-button>
            <el-button size="small" @click="$router.push(`/student/onboarding/${c.id}`)">入学测评</el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '../../store/user'
import { listCourses, getProfile, getPreferences, type Course, type PreferencesData, type ProfileData, type ReviewItem } from '../../api/student'
import cupcakeImg from '../../assets/decor/cupcake.webp'
import sparkleImg from '../../assets/decor/sparkle.webp'
import succulentImg from '../../assets/decor/succulent.webp'

const router = useRouter()
const store = useUserStore()
const enrolled = ref<Course[]>([])
const reviewToday = ref<ProfileData['review_today']>([])
const streakDays = ref(0)
const prefs = ref<PreferencesData | null>(null)

const nickname = computed(() => store.user?.nickname || store.user?.email || '同学')

function goalPct(done: number, target: number) {
  if (!target) return 0
  return Math.min(100, Math.round((done / target) * 100))
}

function goLearn(n: ReviewItem) {
  router.push({ path: `/student/learn/${n.node_id}`, query: { kp_id: String(n.kp_id), name: n.kp_name } })
}

function goStart() {
  if (enrolled.value.length) router.push(`/student/path/${enrolled.value[0].id}`)
  else router.push('/student/courses')
}

onMounted(async () => {
  try {
    const courses = await listCourses()
    enrolled.value = courses.filter((c) => c.enrolled)
    const profile = await getProfile()
    reviewToday.value = profile.review_today
    streakDays.value = profile.streak_days || 0
  } catch (e: any) {
    // 忽略加载失败
  }
  try {
    prefs.value = await getPreferences()
  } catch {
    prefs.value = null
  }
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
}
.welcome-hero {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 22px 24px;
  margin-bottom: 18px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border, #e6ddd0);
  border-left: 4px solid var(--mint-deep, #3f7c6a);
  border-radius: 6px;
}
.welcome-hero h2 {
  margin: 0 0 6px;
  font-size: 22px;
  color: var(--ink, #4a3b36);
}
.welcome-hero p {
  margin: 0 0 16px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.hero-actions {
  display: flex;
  gap: 10px;
}
.hero-actions .el-button {
  margin-left: 0;
}
.hero-sparkle {
  position: absolute;
  right: 156px;
  top: 12px;
  width: 96px;
  height: auto;
  opacity: 0.68;
  pointer-events: none;
}
.streak-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 128px;
  padding: 12px 16px;
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 6px;
  background: var(--surface, #fffdf8);
}
.streak-num {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--mint-dark, #2f6b5a);
}
.streak-label {
  margin-top: 4px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.streak-cupcake {
  position: absolute;
  top: -9px;
  right: -8px;
  width: 44px;
  height: auto;
  pointer-events: none;
}
@media (max-width: 900px) {
  .hero-sparkle {
    display: none;
  }
}

.mb {
  margin-bottom: 16px;
}
.goal-strip {
  display: flex;
  align-items: center;
  gap: 22px;
  padding: 12px 18px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 6px;
}
.goal-item {
  flex: 1;
  min-width: 0;
}
.goal-line {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 5px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.goal-line b {
  color: var(--mint-dark, #2f6b5a);
}
@media (max-width: 720px) {
  .goal-strip {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }
}
.welcome-alert {
  border-radius: 6px;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.review-panel {
  border-radius: 6px;
}
.review-card {
  text-align: center;
  cursor: pointer;
  border-radius: 4px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border, #e6ddd0);
  transition: border-color 0.18s ease;
}
.review-card:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.review-status {
  color: var(--mint-dark, #2f6b5a);
  font-size: 12px;
  font-weight: 600;
}
.review-kp {
  margin-top: 6px;
  color: var(--ink, #4a3b36);
  font-weight: 600;
  font-size: 14px;
}
.review-date {
  margin-top: 4px;
  color: var(--rose, #8c4a50);
  font-size: 12px;
}

.section-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin: 4px 0 12px;
}
.section-head h3 {
  margin: 0;
  color: var(--ink, #4a3b36);
  font-size: 17px;
}
.section-sub {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

.course-card {
  position: relative;
  margin-bottom: 16px;
  border-radius: 6px;
  overflow: hidden;
  transition: border-color 0.18s ease;
}
.course-card:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.course-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: var(--mint, #d5eae3);
}
.course-card.course-python::before {
  background: var(--mint-deep, #3f7c6a);
}
.course-card.course-c::before {
  background: var(--brown, #775c55);
}
.course-card.course-ds::before {
  background: #b07a3c;
}
.course-card.course-net::before {
  background: var(--pink, #fdd3d5);
}
.course-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.course-name {
  font-size: 16px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.course-code {
  padding: 1px 8px;
  border-radius: 2px;
  background: var(--mint-soft, #eef7f3);
  color: var(--mint-dark, #2f6b5a);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.6px;
}
.course-desc {
  color: var(--brown, #775c55);
  font-size: 13px;
  margin: 8px 0 12px;
  min-height: 38px;
}
.course-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.course-actions .el-button {
  margin-left: 0;
}
</style>
