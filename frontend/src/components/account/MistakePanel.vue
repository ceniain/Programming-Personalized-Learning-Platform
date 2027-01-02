<template>
  <div v-loading="loading" class="mistake-panel">
    <el-card class="mb">
      <template #header>
        <div class="panel-head">
          <b>待攻克错题</b>
          <div class="panel-right">
            <span class="panel-sub">共 {{ data?.wrong_count ?? 0 }} 题（答对后自动移出）</span>
            <el-button size="small" type="primary" plain @click="$router.push({ path: '/student/generate', query: { mode: 'weak' } })">
              针对薄弱点出题
            </el-button>
          </div>
        </div>
      </template>
      <el-empty v-if="!loading && !data?.wrong_questions.length" :image="succulentImg" :image-size="64" description="暂无未通过的错题，继续保持" />
      <div v-else class="mistake-list">
        <div v-for="q in data?.wrong_questions || []" :key="q.question_id" class="mistake-item">
          <span class="mistake-type">{{ q.question_type }}</span>
          <div class="mistake-main">
            <div class="mistake-title">{{ q.title }}</div>
            <div class="mistake-sub">
              {{ q.course_name }}<span v-if="q.kp_name"> · {{ q.kp_name }}</span>
              <span> · 答错 {{ q.wrong_count }} 次</span>
              <span v-if="q.last_wrong_at"> · 最近 {{ q.last_wrong_at.slice(0, 16) }}</span>
            </div>
          </div>
          <el-button size="small" type="primary" plain @click="$router.push(q.link)">去订正</el-button>
        </div>
      </div>
    </el-card>

    <el-card>
      <template #header>
        <div class="panel-head">
          <b>到期复习</b>
          <div class="panel-right">
            <span class="panel-sub">共 {{ data?.due_count ?? 0 }} 项（SM-2 间隔重复安排）</span>
            <el-button size="small" type="primary" plain @click="$router.push({ path: '/student/generate', query: { mode: 'weak' } })">
              薄弱点出题
            </el-button>
          </div>
        </div>
      </template>
      <el-empty v-if="!loading && !data?.due_reviews.length" :image="succulentImg" :image-size="64" description="今日暂无到期复习" />
      <div v-else class="mistake-list">
        <div v-for="r in data?.due_reviews || []" :key="r.node_id" class="mistake-item">
          <span class="mistake-type review">复习</span>
          <div class="mistake-main">
            <div class="mistake-title">{{ r.kp_name }}</div>
            <div class="mistake-sub">
              {{ r.course_name }} · 应复习日期 {{ r.next_review_at }} · 当前间隔 {{ r.interval_days }} 天
            </div>
          </div>
          <el-button size="small" type="primary" plain @click="$router.push(r.link)">去复习</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getMistakeBook, type MistakeBook } from '../../api/student'
import succulentImg from '../../assets/decor/succulent.webp'

const loading = ref(true)
const data = ref<MistakeBook | null>(null)

onMounted(async () => {
  try {
    data.value = await getMistakeBook()
  } catch (e: any) {
    ElMessage.error(e.message || '错题本加载失败')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.mb {
  margin-bottom: 16px;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.panel-right {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}
.panel-sub {
  font-size: 12px;
  font-weight: 400;
  color: var(--muted, #9c8a82);
}
.mistake-list {
  display: flex;
  flex-direction: column;
}
.mistake-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 4px;
  border-bottom: 1px solid var(--border-light, #efe8de);
}
.mistake-item:last-child {
  border-bottom: 0;
}
.mistake-type {
  flex-shrink: 0;
  min-width: 52px;
  padding: 2px 6px;
  font-size: 12px;
  text-align: center;
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border-radius: 2px;
}
.mistake-type.review {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
}
.mistake-main {
  flex: 1;
  min-width: 0;
}
.mistake-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mistake-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
</style>
