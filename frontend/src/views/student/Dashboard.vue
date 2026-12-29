<template>
  <div>
    <h2 class="page-title">我的学习</h2>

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

    <!-- 今日待复习 -->
    <el-card class="mb">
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
    <h3>我的方向</h3>
    <el-row :gutter="16">
      <el-col v-for="c in enrolled" :key="c.id" :span="8">
        <el-card class="course-card">
          <div class="course-name">{{ c.name }}</div>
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
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listCourses, getProfile, type Course, type ProfileData, type ReviewItem } from '../../api/student'

const router = useRouter()
const enrolled = ref<Course[]>([])
const reviewToday = ref<ProfileData['review_today']>([])

function goLearn(n: ReviewItem) {
  router.push({ path: `/student/learn/${n.node_id}`, query: { kp_id: String(n.kp_id), name: n.kp_name } })
}

onMounted(async () => {
  try {
    const courses = await listCourses()
    enrolled.value = courses.filter((c) => c.enrolled)
    const profile = await getProfile()
    reviewToday.value = profile.review_today
  } catch (e: any) {
    // 忽略加载失败
  }
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.mb {
  margin-bottom: 16px;
}
.course-card {
  margin-bottom: 16px;
}
.course-name {
  font-size: 16px;
  font-weight: 600;
}
.course-desc {
  color: #888;
  font-size: 13px;
  margin: 8px 0 12px;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.review-card {
  text-align: center;
  cursor: pointer;
}
.review-status {
  color: #e6a23c;
  font-size: 12px;
}
.review-kp {
  margin-top: 6px;
  color: #333;
  font-weight: 600;
  font-size: 14px;
}
.review-date {
  margin-top: 4px;
  color: #999;
  font-size: 12px;
}
</style>
