<template>
  <div>
    <h2 class="page-title">入学测评</h2>

    <div v-if="result">
      <el-result icon="success" :title="`测评完成，答对率 ${Math.round(result.correct_rate * 100)}%`">
        <template #sub-title>
          已根据测评结果生成你的个性化学习路径与知识掌握度画像。
        </template>
        <template #extra>
          <el-button type="primary" @click="$router.push(`/student/path/${courseId}`)">查看学习路径</el-button>
          <el-button @click="$router.push('/student/dashboard')">返回首页</el-button>
        </template>
      </el-result>
    </div>

    <div v-else>
      <el-alert v-if="loading" type="info" :closable="false" title="正在加载测评题目..." />
      <el-form v-else>
        <el-card v-for="(q, i) in questions" :key="q.id" class="q-card">
          <div class="q-stem">{{ i + 1 }}. {{ q.stem }}</div>
          <el-radio-group v-model="answers[q.id]" class="q-options">
            <el-radio v-for="(opt, oi) in q.options" :key="oi" :value="letter(oi)" class="q-option">
              {{ letter(oi) }}. {{ opt }}
            </el-radio>
          </el-radio-group>
        </el-card>
      </el-form>
      <div class="actions">
        <el-button type="primary" :disabled="!allAnswered" :loading="submitting" @click="submit">提交测评</el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import { getOnboarding, submitOnboarding, type Question } from '../../api/student'

const route = useRoute()
const courseId = Number(route.params.courseId)

const questions = ref<Question[]>([])
const answers = ref<Record<number, string>>({})
const loading = ref(true)
const submitting = ref(false)
const result = ref<any>(null)

const allAnswered = computed(() => questions.value.every((q) => answers.value[q.id]))

function letter(i: number) {
  return String.fromCharCode(65 + i)
}

onMounted(async () => {
  try {
    questions.value = await getOnboarding(courseId)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
})

async function submit() {
  submitting.value = true
  try {
    const payload = questions.value.map((q) => ({ question_id: q.id, selected: answers.value[q.id] }))
    result.value = await submitOnboarding(courseId, payload)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.q-card {
  margin-bottom: 12px;
}
.q-stem {
  font-weight: 600;
  margin-bottom: 12px;
}
.q-options {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 2px;
  width: 100%;
}
.q-options :deep(.el-radio) {
  height: auto;
  min-height: 32px;
  margin-right: 0;
  padding: 4px 0;
  align-items: flex-start;
  white-space: normal;
  line-height: 1.6;
}
.q-options :deep(.el-radio__input) {
  margin-top: 4px;
}
.q-options :deep(.el-radio__label) {
  white-space: normal;
  word-break: break-word;
}
.actions {
  margin-top: 16px;
}
</style>
