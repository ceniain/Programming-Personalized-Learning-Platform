<template>
  <div class="dashboard">
    <section class="welcome-hero">
      <div class="hero-copy">
        <div class="hero-eyebrow">MY LEARNING SPACE</div>
        <h2>你好，{{ nickname }}</h2>
        <p>今天也来一点薄荷色的学习吧：先复习到期知识，再继续你的个性化路径。</p>
        <div class="hero-actions">
          <el-button type="primary" @click="goStart">{{ enrolled.length ? '继续学习' : '选择学习方向' }}</el-button>
          <el-button class="hero-ghost" @click="$router.push('/student/review')">今日复习</el-button>
        </div>
      </div>
      <div class="streak-card">
        <span class="streak-num">{{ streakDays }}</span>
        <span class="streak-label">连续学习天数</span>
        <span class="streak-dot"></span>
      </div>
      <span class="hero-circle c1"></span>
      <span class="hero-circle c2"></span>
    </section>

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

    <!-- 今日待复习 -->
    <el-card class="mb review-panel">
      <template #header>
        <div class="card-head">
          <b>今日待复习（{{ reviewToday.length }}）</b>
          <el-button link type="primary" size="small" @click="$router.push('/student/review')">查看复习计划 →</el-button>
        </div>
      </template>
      <el-empty
        v-if="!reviewToday.length"
        :image-size="56"
        description="今日暂无到期复习；完成练习后，系统会按 SM-2 算法自动安排复习时间"
      />
      <el-row v-else :gutter="12">
        <el-col v-for="n in reviewToday" :key="n.node_id" :span="6">
          <el-card shadow="hover" class="review-card" @click="goLearn(n)">
            <div class="review-status">{{ n.course_name }}</div>
            <div class="review-kp">{{ n.kp_name }}</div>
            <div class="review-date">应复习日期：{{ n.next_review_at }}</div>
          </el-card>
        </el-col>
      </el-row>
    </el-card>

    <!-- 已选方向 -->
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
import { listCourses, getProfile, type Course, type ProfileData, type ReviewItem } from '../../api/student'

const router = useRouter()
const store = useUserStore()
const enrolled = ref<Course[]>([])
const reviewToday = ref<ProfileData['review_today']>([])
const streakDays = ref(0)

const nickname = computed(() => store.user?.nickname || store.user?.email || '同学')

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
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
}
.welcome-hero {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 26px 30px;
  margin-bottom: 18px;
  border-radius: 22px;
  background: linear-gradient(125deg, #d5eae3 0%, #eaf6f1 48%, #fdd3d5 100%);
  border: 1px solid rgba(255, 255, 255, 0.85);
  box-shadow: 0 10px 28px rgba(119, 92, 85, 0.1);
  overflow: hidden;
}
.hero-copy {
  position: relative;
  z-index: 1;
}
.hero-eyebrow {
  font-size: 10px;
  letter-spacing: 1.8px;
  font-weight: 700;
  color: var(--mint-dark, #2f6b5a);
}
.welcome-hero h2 {
  margin: 6px 0 6px;
  font-size: 24px;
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
.hero-ghost {
  background: rgba(255, 253, 248, 0.82);
  border-color: rgba(119, 92, 85, 0.25);
  color: var(--brown, #775c55);
}
.streak-card {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 132px;
  padding: 14px 18px;
  border-radius: 18px;
  background: rgba(255, 253, 248, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.9);
  box-shadow: 0 8px 20px rgba(119, 92, 85, 0.12);
}
.streak-num {
  font-size: 30px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--mint-dark, #2f6b5a);
}
.streak-label {
  margin-top: 4px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.streak-dot {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pink, #fdd3d5);
  box-shadow: 0 0 0 4px rgba(253, 211, 213, 0.4);
}
.hero-circle {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}
.hero-circle.c1 {
  width: 150px;
  height: 150px;
  right: 150px;
  top: -70px;
  background: rgba(255, 253, 248, 0.45);
}
.hero-circle.c2 {
  width: 96px;
  height: 96px;
  left: 42%;
  bottom: -52px;
  border: 18px solid rgba(255, 253, 248, 0.4);
}

.mb {
  margin-bottom: 16px;
}
.welcome-alert {
  border-radius: 14px;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.review-panel {
  border-radius: 16px;
}
.review-card {
  text-align: center;
  cursor: pointer;
  border-radius: 14px;
  background: linear-gradient(160deg, #fffdf8 0%, #f0f9f5 100%);
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.review-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 20px rgba(63, 124, 106, 0.14);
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
  border-radius: 16px;
  overflow: hidden;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.course-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgba(119, 92, 85, 0.12);
}
.course-card::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 4px;
  background: var(--mint, #d5eae3);
}
.course-card.course-python::before {
  background: linear-gradient(90deg, #3f7c6a, #d5eae3);
}
.course-card.course-c::before {
  background: linear-gradient(90deg, #775c55, #fdd3d5);
}
.course-card.course-ds::before {
  background: linear-gradient(90deg, #b07a3c, #fdd3d5);
}
.course-card.course-net::before {
  background: linear-gradient(90deg, #d5eae3, #fdd3d5);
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
  padding: 2px 9px;
  border-radius: 999px;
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
