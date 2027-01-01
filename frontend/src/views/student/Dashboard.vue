<template>
  <div class="dashboard">
    <header class="dash-head">
      <div class="head-main">
        <h2>你好，{{ nickname }}</h2>
        <p>可先复习到期知识点，再继续当前学习路径。</p>
        <div class="head-actions">
          <el-button type="primary" @click="goStart">{{ enrolled.length ? '继续学习' : '选择学习方向' }}</el-button>
          <el-button class="ghost" @click="$router.push('/student/review')">今日复习</el-button>
        </div>
      </div>
      <div class="streak-block">
        <span class="streak-num">{{ streakDays }}</span>
        <span class="streak-label">连续学习天数</span>
      </div>
    </header>

    <el-alert
      v-if="enrolled.length === 0"
      type="info"
      show-icon
      :closable="false"
      class="mb"
      title="尚未选择学习方向"
      description="请先选择你感兴趣的学习方向，系统将为你生成个性化的学习路径。"
    >
      <template #default>
        <el-button type="primary" size="small" @click="$router.push('/student/courses')">去选择方向</el-button>
      </template>
    </el-alert>

    <div class="dash-grid">
      <section class="panel">
        <div class="panel-head">
          <b>今日待复习（{{ reviewToday.length }}）</b>
          <el-button link type="primary" size="small" @click="$router.push('/student/review')">查看复习计划</el-button>
        </div>
        <div class="panel-body">
          <div v-if="!reviewToday.length" class="empty-line">
            今日暂无到期复习；完成练习后，系统会按 SM-2 算法自动安排复习时间
          </div>
          <div v-else class="review-strip">
            <button v-for="n in reviewToday" :key="n.node_id" class="review-item" @click="goLearn(n)">
              <span class="review-course">{{ n.course_name }}</span>
              <span class="review-kp">{{ n.kp_name }}</span>
              <span class="review-date">应复习日期：{{ n.next_review_at }}</span>
            </button>
          </div>
        </div>
      </section>

      <aside class="side">
        <div class="side-head">
          <h3>我的方向</h3>
          <span>{{ enrolled.length }} 个方向</span>
        </div>
        <div v-if="!enrolled.length" class="side-empty">还没有选择方向，去选择一个吧。</div>
        <article v-for="c in enrolled" :key="c.id" class="course-item" :class="`course-${c.code}`">
          <div class="course-top">
            <span class="course-name">{{ c.name }}</span>
            <span class="course-code">{{ (c.code || '').toUpperCase() }}</span>
          </div>
          <p class="course-desc">{{ c.description || c.code }}</p>
          <div class="course-actions">
            <el-button link type="primary" size="small" @click="$router.push(`/student/path/${c.id}`)">学习路径</el-button>
            <span class="action-sep"></span>
            <el-button link type="primary" size="small" @click="$router.push(`/student/graph/${c.id}`)">知识图谱</el-button>
            <span class="action-sep"></span>
            <el-button link type="primary" size="small" @click="$router.push(`/student/onboarding/${c.id}`)">入学测评</el-button>
          </div>
        </article>
      </aside>
    </div>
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

/* 顶部：非对称文字区 + 裸数字 */
.dash-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 150px;
  gap: 24px;
  align-items: end;
  padding: 4px 0 20px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--border, #e6ddd0);
}
.head-main h2 {
  margin: 0 0 6px;
  font-size: 25px;
  color: var(--ink, #4a3b36);
  font-weight: 700;
}
.head-main p {
  margin: 0 0 16px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.head-actions {
  display: flex;
  gap: 8px;
}
.ghost {
  background: transparent;
  border-color: var(--brown, #775c55);
  color: var(--brown, #775c55);
}
.streak-block {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  padding-left: 16px;
  border-left: 3px solid var(--pink, #fdd3d5);
}
.streak-num {
  font-size: 36px;
  line-height: 1;
  font-weight: 700;
  color: var(--mint-dark, #2f6b5a);
}
.streak-label {
  margin-top: 6px;
  font-size: 12px;
  color: var(--brown, #775c55);
}

.mb {
  margin-bottom: 16px;
}

/* 主体：左宽右窄 */
.dash-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(280px, 0.85fr);
  gap: 20px;
  align-items: start;
}
.panel {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  background: var(--surface, #fffdf8);
  overflow: hidden;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background: var(--mint-soft, #eef7f3);
  border-bottom: 1px solid var(--border, #e6ddd0);
  color: var(--ink, #4a3b36);
  font-size: 14px;
}
.panel-body {
  padding: 14px 16px 16px;
}
.empty-line {
  padding: 22px 0;
  font-size: 13px;
  color: var(--muted, #9c8a82);
}

/* 横向滚动：每张卡约占一半宽度，露出下一张 */
.review-strip {
  display: flex;
  gap: 12px;
  overflow-x: auto;
  padding-bottom: 6px;
  scroll-snap-type: x mandatory;
}
.review-item {
  flex: 0 0 48%;
  min-width: 210px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 14px 16px;
  border: 1px solid var(--border, #e6ddd0);
  border-left: 3px solid var(--mint-deep, #3f7c6a);
  border-radius: 4px;
  background: var(--surface, #fffdf8);
  text-align: left;
  cursor: pointer;
  scroll-snap-align: start;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}
.review-item:nth-child(even) {
  border-left-color: var(--pink, #fdd3d5);
}
.review-item:hover {
  background: var(--mint-soft, #eef7f3);
}
.review-course {
  font-size: 12px;
  font-weight: 600;
  color: var(--mint-dark, #2f6b5a);
}
.review-kp {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.review-date {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

/* 右侧方向列表 */
.side {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.side-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--border, #e6ddd0);
}
.side-head h3 {
  margin: 0;
  font-size: 16px;
  color: var(--ink, #4a3b36);
}
.side-head span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.side-empty {
  padding: 18px;
  border: 1px solid var(--border, #e6ddd0);
  font-size: 13px;
  color: var(--muted, #9c8a82);
  background: var(--surface, #fffdf8);
}
.course-item {
  padding: 14px 16px;
  border: 1px solid var(--border, #e6ddd0);
  border-left: 4px solid var(--mint, #d5eae3);
  border-radius: 4px;
  background: var(--surface, #fffdf8);
  transition: background-color 0.18s ease;
}
.course-item:hover {
  background: #fbf7ee;
}
.course-python {
  border-left-color: var(--mint-deep, #3f7c6a);
}
.course-c {
  border-left-color: var(--brown, #775c55);
}
.course-ds {
  border-left-color: var(--pink, #fdd3d5);
}
.course-net {
  border-left-color: #b07a3c;
}
.course-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.course-name {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.course-code {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.6px;
  color: var(--muted, #9c8a82);
}
.course-desc {
  margin: 6px 0 10px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}
.course-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.course-actions .el-button {
  margin-left: 0;
  padding: 0;
  height: auto;
}
.action-sep {
  width: 1px;
  height: 11px;
  background: var(--border, #e6ddd0);
}

@media (max-width: 1024px) {
  .dash-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 640px) {
  .dash-head {
    grid-template-columns: 1fr;
    align-items: start;
  }
  .streak-block {
    align-items: flex-start;
    padding-left: 12px;
  }
  .review-item {
    flex-basis: 82%;
  }
}
</style>
