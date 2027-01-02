<template>
  <div>
    <div class="head">
      <h2 class="page-title">节点学习：{{ kpName }}</h2>
      <el-button @click="$router.back()">返回路径</el-button>
    </div>

    <!-- 知识点讲解 -->
    <el-card v-if="kp" class="kp-card">
      <template #header>
        <div class="kp-header">
          <b>知识点讲解</b>
          <div class="kp-tags">
            <el-tag size="small" type="info">难度 {{ kp.difficulty }}</el-tag>
            <el-tag size="small" :type="kp.mastery >= 90 ? 'success' : kp.mastery >= 30 ? 'warning' : 'info'">
              掌握度 {{ kp.mastery }}
            </el-tag>
            <img v-if="kp.mastery >= 90" class="mastery-flower" :src="flowerImg" alt="" aria-hidden="true" />
            <el-button
              size="small"
              type="primary"
              plain
              @click="$router.push({ path: '/student/generate', query: { mode: 'request', course_id: String(kp.course_id), kp_id: String(kpId) } })"
            >
              AI 出题
            </el-button>
            <el-button size="small" :loading="favBusy" @click="toggleFav">
              {{ favorited ? '已收藏知识点' : '收藏知识点' }}
            </el-button>
          </div>
        </div>
      </template>
      <p class="kp-summary">{{ kp.summary || '暂无知识点讲解，等待管理员补充资料。' }}</p>
      <el-button
        link
        type="primary"
        size="small"
        @click="$router.push({ path: '/student/chat', query: { q: `请讲解一下${kpName}`, course_id: kp.course_id } })"
      >
        去 AI 答疑深入提问 →
      </el-button>
      <div class="note-block">
        <div class="note-head">
          <b>我的笔记</b>
          <span v-if="noteUpdatedAt" class="note-time">更新于 {{ fmtNoteTime(noteUpdatedAt) }}</span>
        </div>
        <el-input
          v-model="note"
          type="textarea"
          :rows="3"
          maxlength="5000"
          show-word-limit
          placeholder="记录这个知识点的理解、易错点或代码示例（最多 5000 字）"
        />
        <div class="note-actions">
          <el-button type="primary" size="small" :loading="noteBusy" @click="onSaveNote">保存笔记</el-button>
          <el-button size="small" :disabled="!note || noteBusy" @click="onClearNote">清空笔记</el-button>
        </div>
      </div>
    </el-card>

    <h3 class="section-title">课后练习（{{ questions.length }} 题）</h3>
    <el-empty
      v-if="!loading && questions.length === 0"
      :image="succulentImg"
      :image-size="58"
      description="该知识点暂无练习题，等待管理员补充题库"
    />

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
        <div class="code-hint">编程语言：{{ { python: 'Python', python3: 'Python3', c: 'C 语言', cpp: 'C++', java: 'Java', javascript: 'JavaScript', typescript: 'TypeScript', csharp: 'C#' }[q.language || ''] || 'Python' }}（提交后将在沙箱中编译/运行并比对测试用例）</div>
        <el-input v-model="codes[q.id]" type="textarea" :rows="10" class="code-input" placeholder="在此编写代码" />
      </div>

      <div class="q-actions">
        <el-button type="primary" size="small" :loading="submitting[q.id]" @click="submit(q)">提交</el-button>
        <el-button
          v-if="kp"
          size="small"
          class="example-btn"
          @click="$router.push({ path: '/student/generate', query: { mode: 'example', base_question_id: String(q.id), course_id: String(kp.course_id) } })"
        >
          举一反三
        </el-button>
      </div>

      <el-alert v-if="results[q.id]" :type="resultType(results[q.id])" :closable="false" class="result">
        <template #title>
          <span class="result-title">
            <img v-if="results[q.id].passed" class="result-flower" :src="flowerImg" alt="" aria-hidden="true" />
            {{ resultTitle(results[q.id]) }}（当前掌握度：{{ results[q.id].mastery ?? '-' }}）
          </span>
        </template>
        <div v-if="results[q.id].stderr" class="explain">错误输出：{{ results[q.id].stderr }}</div>
        <div v-if="results[q.id].correct_answer" class="explain">
          <b>正确答案：</b>{{ formatCorrectAnswer(q, results[q.id].correct_answer) }}
        </div>
        <div v-if="results[q.id].explanation" class="explain">解析：{{ results[q.id].explanation }}</div>
        <div v-if="results[q.id].feedback" class="explain">提示：{{ results[q.id].feedback }}</div>
        <div v-if="results[q.id].reference_solutions?.length" class="ref-block">
          <div class="explain">
            <b>参考代码（{{ results[q.id].reference_solutions.length }} 种解法，通过后解锁）：</b>
          </div>
          <div v-for="(s, si) in results[q.id].reference_solutions" :key="si" class="ref-card">
            <div class="ref-title">{{ s.title || `解法 ${si + 1}` }}</div>
            <pre class="ref-code">{{ s.code }}</pre>
            <div v-if="s.explanation" class="explain">思路：{{ s.explanation }}</div>
          </div>
        </div>
        <div v-if="results[q.id].review" class="explain">
          复习安排：下次复习 {{ results[q.id].review.next_review_at }}（间隔 {{ results[q.id].review.interval_days }} 天）
        </div>
      </el-alert>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute } from 'vue-router'
import {
  getExercises,
  getKnowledge,
  getNote,
  saveNote,
  submitAnswer,
  addFavorite,
  removeFavorite,
  type KnowledgeInfo,
  type Question,
} from '../../api/student'
import flowerImg from '../../assets/decor/flower.webp'
import succulentImg from '../../assets/decor/succulent.webp'

const route = useRoute()
const kpId = Number(route.query.kp_id || 0)
const kpName = String(route.query.name || '')

const kp = ref<KnowledgeInfo | null>(null)
const questions = ref<Question[]>([])
const selections = ref<Record<number, string>>({})
const codes = ref<Record<number, string>>({})
const results = ref<Record<number, any>>({})
const submitting = ref<Record<number, boolean>>({})
const loading = ref(true)
const favorited = ref(false)
const favBusy = ref(false)
const note = ref('')
const noteUpdatedAt = ref<string | null>(null)
const noteBusy = ref(false)

function letter(i: number) {
  return String.fromCharCode(65 + i)
}

// 选择题：答案字母 + 选项内容；简答题：直接展示参考要点
function formatCorrectAnswer(q: Question, ans: string) {
  if (q.options?.length && ans.length === 1 && ans >= 'A' && ans <= 'Z') {
    const idx = ans.charCodeAt(0) - 65
    return q.options[idx] ? `${ans}. ${q.options[idx]}` : ans
  }
  return ans
}

function typeLabel(t: string) {
  return { quiz: '测评题', concept: '概念题', code: '编程题' }[t] || t
}

function typeTag(t: string) {
  return { quiz: 'info', concept: 'warning', code: 'success' }[t] as any
}

// 自由练习（无测试用例，passed=null）不判对错
function resultType(r: any) {
  if (r.passed === null || r.passed === undefined) return r.stderr ? 'warning' : 'info'
  return r.passed ? 'success' : 'error'
}

function resultTitle(r: any) {
  if (r.passed === null || r.passed === undefined) {
    return r.stderr ? '自由练习：代码运行出错' : '自由练习：代码运行完成（暂无测试用例，不判对错）'
  }
  return r.passed ? '回答正确' : '回答有误'
}

onMounted(async () => {
  try {
    const [knowledge, exercises, noteRes] = await Promise.all([
      getKnowledge(kpId),
      getExercises(kpId),
      getNote(kpId).catch(() => null),
    ])
    kp.value = knowledge
    questions.value = exercises
    favorited.value = !!knowledge.favorited
    if (noteRes) {
      note.value = noteRes.content
      noteUpdatedAt.value = noteRes.updated_at
    }
    for (const q of exercises) {
      if (q.type === 'code' && q.starter_code) codes.value[q.id] = q.starter_code
    }
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
})

function fmtNoteTime(v: string | null) {
  return v ? v.replace('T', ' ').slice(0, 16) : ''
}

async function toggleFav() {
  if (favBusy.value) return
  favBusy.value = true
  try {
    if (favorited.value) {
      await removeFavorite('knowledge', kpId)
      favorited.value = false
      ElMessage.success('已取消收藏知识点')
    } else {
      await addFavorite('knowledge', kpId)
      favorited.value = true
      ElMessage.success('已收藏知识点')
    }
  } catch (e: any) {
    ElMessage.error(e.message || '收藏操作失败')
  } finally {
    favBusy.value = false
  }
}

async function onSaveNote() {
  if (noteBusy.value) return
  noteBusy.value = true
  try {
    const res = await saveNote(kpId, note.value)
    note.value = res.content
    noteUpdatedAt.value = res.updated_at
    ElMessage.success(res.content ? '笔记已保存' : '笔记已清空')
  } catch (e: any) {
    ElMessage.error(e.message || '笔记保存失败')
  } finally {
    noteBusy.value = false
  }
}

async function onClearNote() {
  try {
    await ElMessageBox.confirm('确定清空这个知识点的笔记吗？', '清空笔记', {
      type: 'warning',
      confirmButtonText: '确认清空',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  if (noteBusy.value) return
  noteBusy.value = true
  try {
    const res = await saveNote(kpId, '')
    note.value = res.content
    noteUpdatedAt.value = res.updated_at
    ElMessage.success('笔记已清空')
  } catch (e: any) {
    ElMessage.error(e.message || '笔记清空失败')
  } finally {
    noteBusy.value = false
  }
}

async function submit(q: Question) {
  submitting.value[q.id] = true
  try {
    const payload: any = { question_id: q.id }
    if (q.type === 'code') payload.code = codes.value[q.id] || ''
    else payload.selected = selections.value[q.id]
    const res = await submitAnswer(payload)
    results.value[q.id] = res
    if (kp.value && res.mastery != null) kp.value.mastery = res.mastery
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
.kp-card {
  margin-bottom: 16px;
}
.mastery-flower {
  width: 38px;
  height: auto;
  pointer-events: none;
}
.result-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.result-flower {
  width: 28px;
  height: auto;
  pointer-events: none;
}
.kp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.kp-tags {
  display: flex;
  gap: 6px;
}
.kp-summary {
  margin: 0 0 8px;
  line-height: 1.8;
  color: var(--ink, #4a3b36);
}
.section-title {
  font-size: 15px;
  margin: 4px 0 12px;
}
.q-card {
  margin-bottom: 12px;
}
.q-type {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 12px;
}
.stem {
  font-weight: 600;
  line-height: 1.6;
}
.options {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 2px;
  width: 100%;
}
.options :deep(.el-radio) {
  height: auto;
  min-height: 32px;
  margin-right: 0;
  padding: 4px 0;
  align-items: flex-start;
  white-space: normal;
  line-height: 1.6;
}
.options :deep(.el-radio__input) {
  margin-top: 4px;
}
.options :deep(.el-radio__label) {
  white-space: normal;
  word-break: break-word;
}
.code-hint {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 8px;
}
.code-input :deep(textarea) {
  font-family: Consolas, monospace;
}
.q-actions {
  margin-top: 12px;
}
.example-btn {
  margin-left: 8px;
}
.result {
  margin-top: 12px;
}
.ref-block {
  margin-top: 8px;
}
.ref-card {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 8px 10px;
  margin-top: 6px;
  background: var(--mint-soft, #eef7f3);
}
.ref-title {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 6px;
}
.ref-code {
  margin: 0;
  padding: 8px 10px;
  background: #2b2422;
  color: #f0e9df;
  border-radius: 4px;
  font-size: 12px;
  line-height: 1.6;
  overflow-x: auto;
  white-space: pre;
}
.explain {
  margin-top: 6px;
  font-size: 13px;
  white-space: pre-wrap;
}
.note-block {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border-light, #efe8de);
}
.note-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
  color: var(--ink, #4a3b36);
}
.note-time {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.note-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
</style>
