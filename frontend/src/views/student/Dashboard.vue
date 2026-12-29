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
    <el-card v-if="reviewToday.length" class="mb">
      <template #header><b>今日待复习</b></template>
      <el-row :gutter="12">
        <el-col v-for="n in reviewToday" :key="n.node_id" :span="6">
          <el-card shadow="hover" class="review-card">
            <div class="review-status">{{ n.status }}</div>
            <div class="review-kp">知识点 #{{ n.kp_id }}</div>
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
import { listCourses, getProfile, type Course, type ProfileData } from '../../api/student'

const enrolled = ref<Course[]>([])
const reviewToday = ref<ProfileData['review_today']>([])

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
.review-card {
  text-align: center;
}
.review-status {
  color: #e6a23c;
  font-weight: 600;
}
.review-kp {
  margin-top: 6px;
  color: #666;
  font-size: 13px;
}
</style>
