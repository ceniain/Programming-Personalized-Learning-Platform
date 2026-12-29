<template>
  <div>
    <div class="head">
      <h2 class="page-title">学习路径</h2>
      <el-button @click="$router.push(`/student/graph/${courseId}`)">查看知识图谱</el-button>
    </div>

    <el-empty v-if="!loading && nodes.length === 0" description="尚未生成路径，请先完成入学测评" />

    <el-timeline v-else>
      <el-timeline-item
        v-for="n in nodes"
        :key="n.id"
        :type="statusType(n.status)"
        :timestamp="n.next_review_at ? `下次复习：${n.next_review_at}` : ''"
        placement="top"
      >
        <el-card class="node" @click="go(n)">
          <div class="node-top">
            <b>{{ n.kp_name || `知识点 #${n.kp_id}` }}</b>
            <el-tag size="small" :type="statusType(n.status)">{{ statusLabel(n.status) }}</el-tag>
          </div>
          <div class="node-action">点击进入学习 →</div>
        </el-card>
      </el-timeline-item>
    </el-timeline>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getPath, type PathNode } from '../../api/student'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.courseId)
const nodes = ref<PathNode[]>([])
const loading = ref(true)

function statusLabel(s: string) {
  return { pending: '待学习', learning: '学习中', mastered: '已掌握', review: '待复习' }[s] || s
}

function statusType(s: string) {
  return { pending: 'info', learning: 'warning', mastered: 'success', review: 'danger' }[s] as any
}

function go(n: PathNode) {
  router.push({ path: `/student/learn/${n.id}`, query: { kp_id: String(n.kp_id), name: n.kp_name } })
}

onMounted(async () => {
  nodes.value = await getPath(courseId)
  loading.value = false
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.node {
  cursor: pointer;
}
.node-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.node-action {
  margin-top: 8px;
  color: #1890ff;
  font-size: 13px;
}
</style>
