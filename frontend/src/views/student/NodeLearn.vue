<template>
  <div>
    <div class="head">
      <h2 class="page-title">节点学习：{{ kpName }}</h2>
      <el-button @click="$router.back()">返回路径</el-button>
    </div>

    <el-empty v-if="!loading && questions.length === 0" description="该知识点暂无练习题" />

    <el-card v-for="q in questions" :key="q.id" class="q-card">
      <div class="q-type">
        <el-tag size="small" :type="typeTag(q.type)">{{ typeLabel(q.type) }}</el-tag>
        <span class="stem">{{ q.stem }}</span>
      </div>

      <!-- 选择题 -->
      <el-radio-group v-if="q.type !== 'code' && q.options" v-model="selections[q.id]" class="options">
        <el-radio v-for="(opt, oi) in q.options" :key="oi" :value="letter(oi)">{{ letter(oi) }}. {{ opt }}</el-radio>
      </el-radio-group>

      <!-- 简答（无选项的 concept） -->
      <el-input v-else-if="q.type === 'concept' && !q.options" v-model="selections[q.id]" type="textarea" :rows="3" placeholder="请输入你的回答" />

      <!-- 代码题 -->
      <div v-else-if="q.type === 'code'">
        <el-input v-model="codes[q.id]" type="textarea" :rows="6" class="code-input" placeholder="在此编写代码" />
      </div>

      <div class="q-actions">
        <el-button type="primary" size="small" :loading="submitting[q.id]" @click="submit(q)">提交</el-button>
      </div>

      <el-alert v-if="results[q.id]" :type="results[q.id].passed ? 'success' : 'error'" :closable="false" class="result">
        <template #title>
          {{ results[q.id].passed ? '回答正确' : '回答有误' }}（当前掌握度：{{ results[q.id].mastery ?? '-' }}）
        </template>
        <div v-if="results[q.id].explanation" class="explain">解析：{{ results[q.id].explanation }}</div>
        <div v-if="results[q.id].feedback" class="explain">提示：{{ results[q.id].feedback }}</div>
      </el-alert>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import { getExercises, submitAnswer, type Question } from '../../api/student'

const route = useRoute()
const kpId = Number(route.query.kp_id || 0)
const kpName = String(route.query.name || '')

const questions = ref<Question[]>([])
const selections = ref<Record<number, string>>({})
const codes = ref<Record<number, string>>({})
const results = ref<Record<number, any>>({})
const submitting = ref<Record<number, boolean>>({})
const loading = ref(true)

function letter(i: number) {
  return String.fromCharCode(65 + i)
}

function typeLabel(t: string) {
  return { quiz: '测评题', concept: '概念题', code: '编程题' }[t] || t
}

function typeTag(t: string) {
  return { quiz: 'info', concept: 'warning', code: 'success' }[t] as any
}

onMounted(async () => {
  questions.value = await getExercises(kpId)
  for (const q of questions.value) {
    if (q.type === 'code' && q.starter_code) codes.value[q.id] = q.starter_code
  }
  loading.value = false
})

async function submit(q: Question) {
  submitting.value[q.id] = true
  try {
    const payload: any = { question_id: q.id }
    if (q.type === 'code') payload.code = codes.value[q.id] || ''
    else payload.selected = selections.value[q.id]
    const res = await submitAnswer(payload)
    results.value[q.id] = res
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    submitting.value[q.id] = false
  }
}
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
.q-card {
  margin-bottom: 12px;
}
.q-type {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.stem {
  font-weight: 600;
}
.options {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.code-input :deep(textarea) {
  font-family: Consolas, monospace;
}
.q-actions {
  margin-top: 12px;
}
.result {
  margin-top: 12px;
}
.explain {
  margin-top: 6px;
  font-size: 13px;
  white-space: pre-wrap;
}
</style>
