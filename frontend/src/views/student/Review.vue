<template>
  <div>
    <h2 class="page-title">今日复习</h2>

    <el-alert
      type="info"
      :closable="false"
      class="mb"
      title="复习计划由 SM-2 间隔重复算法生成：答对时间隔按 1 → 6 → 间隔×难度因子 递增，答错重置为 1 天。"
    />

    <el-card class="mb">
      <template #header><b>今日待复习（{{ today.length }}）</b></template>
      <el-empty v-if="!today.length" :image-size="56" description="今日暂无到期复习" />
      <el-table v-else :data="today">
        <el-table-column prop="course_name" label="方向" width="160" />
        <el-table-column prop="kp_name" label="知识点" />
        <el-table-column prop="next_review_at" label="应复习日期" width="140" />
        <el-table-column label="当前间隔" width="110">
          <template #default="{ row }">{{ row.interval_days }} 天</template>
        </el-table-column>
        <el-table-column label="难度因子" width="100">
          <template #default="{ row }">{{ row.ease_factor }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button size="small" type="primary" @click="go(row)">去复习</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card>
      <template #header><b>接下来要复习</b></template>
      <el-empty v-if="!upcoming.length" :image-size="56" description="暂无复习安排，去完成知识点练习吧" />
      <el-table v-else :data="upcoming">
        <el-table-column prop="course_name" label="方向" width="160" />
        <el-table-column prop="kp_name" label="知识点" />
        <el-table-column prop="next_review_at" label="计划复习日期" width="140" />
        <el-table-column label="当前间隔" width="110">
          <template #default="{ row }">{{ row.interval_days }} 天</template>
        </el-table-column>
        <el-table-column label="难度因子" width="100">
          <template #default="{ row }">{{ row.ease_factor }}</template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <el-button size="small" @click="go(row)">去学习</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getProfile, type ReviewItem } from '../../api/student'

const router = useRouter()
const today = ref<ReviewItem[]>([])
const upcoming = ref<ReviewItem[]>([])

function go(n: ReviewItem) {
  router.push({ path: `/student/learn/${n.node_id}`, query: { kp_id: String(n.kp_id), name: n.kp_name } })
}

onMounted(async () => {
  try {
    const profile = await getProfile()
    today.value = profile.review_today
    upcoming.value = profile.review_upcoming || []
  } catch (e: any) {
    ElMessage.error(e.message)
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
</style>
