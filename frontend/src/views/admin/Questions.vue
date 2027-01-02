<template>
  <div>
    <div class="head">
      <h2 class="page-title">题库管理</h2>
      <div class="controls">
        <el-select v-model="courseId" placeholder="选择课程" style="width: 200px" @change="onCourseChange">
          <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-button type="primary" :disabled="!courseId" @click="openDialog()">新增题目</el-button>
      </div>
    </div>

    <el-tabs v-model="activeTab" @tab-change="load">
      <el-tab-pane label="入学测评题" name="quiz" />
      <el-tab-pane label="知识点概念题" name="concept" />
      <el-tab-pane label="编程代码题" name="code" />
    </el-tabs>

    <el-table :data="questions" v-loading="loading" style="width: 100%">
      <el-table-column prop="id" label="ID" width="60" />
      <el-table-column label="题干" show-overflow-tooltip>
        <template #default="{ row }">
          <span v-if="row.source === 'ai'" class="ai-tag">AI 生成</span>
          <span v-if="row.source === 'ai' && row.version" class="ai-tag version">v{{ row.version }}</span>
          <span>{{ row.stem }}</span>
        </template>
      </el-table-column>
      <el-table-column label="知识点" width="140">
        <template #default="{ row }">{{ kpName(row.kp_id) }}</template>
      </el-table-column>
      <el-table-column prop="difficulty" label="难度" width="70" />
      <el-table-column v-if="activeTab === 'code'" prop="language" label="语言" width="90" />
      <el-table-column v-if="activeTab === 'code'" label="参考代码" width="100">
        <template #default="{ row }">{{ row.reference_solutions?.length ? `${row.reference_solutions.length} 种解法` : '未配置' }}</template>
      </el-table-column>
      <el-table-column v-if="activeTab !== 'code'" label="答案" width="90">
        <template #default="{ row }">
          {{ row.answer ? (row.options ? `${row.answer}${row.options[letterIndex(row.answer)] ? '. ' + row.options[letterIndex(row.answer)].slice(0, 12) : ''}` : row.answer.slice(0, 12)) : '-' }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="240">
        <template #default="{ row }">
          <el-button size="small" @click="openDialog(row)">编辑</el-button>
          <el-button v-if="row.type === 'code'" size="small" type="primary" plain @click="openTc(row)">测试用例</el-button>
          <el-button size="small" type="danger" @click="onDelete(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog.visible" :title="dialog.id ? '编辑题目' : '新增题目'" width="640px" top="6vh">
      <el-form label-width="90px">
        <el-form-item label="题目类型">
          <el-radio-group v-model="dialog.type">
            <el-radio value="quiz">入学测评题</el-radio>
            <el-radio value="concept">概念题</el-radio>
            <el-radio value="code">编程代码题</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="知识点">
          <el-select v-model="dialog.kp_id" clearable placeholder="不关联知识点（测评题可不选）" style="width: 100%">
            <el-option v-for="k in kps" :key="k.id" :label="k.name" :value="k.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="难度">
          <el-input-number v-model="dialog.difficulty" :min="1" :max="5" />
        </el-form-item>
        <el-form-item label="题干">
          <el-input v-model="dialog.stem" type="textarea" :rows="3" />
        </el-form-item>

        <!-- quiz / concept 选项 -->
        <template v-if="dialog.type !== 'code'">
          <el-form-item label="选项">
            <el-input
              v-model="dialog.optionsText"
              type="textarea"
              :rows="4"
              placeholder="每行一个选项，如：&#10;x = 1&#10;int x = 1&#10;var x = 1&#10;let x = 1"
            />
          </el-form-item>
          <el-form-item label="答案">
            <el-select v-if="dialog.type === 'quiz' || dialogOptions.length" v-model="dialog.answer" placeholder="选择正确选项" style="width: 200px">
              <el-option v-for="(opt, i) in dialogOptions" :key="i" :label="`${letter(i)}. ${opt.slice(0, 30)}`" :value="letter(i)" />
            </el-select>
            <el-input v-else v-model="dialog.answer" placeholder="参考要点" />
          </el-form-item>
        </template>

        <!-- code 题字段 -->
        <template v-if="dialog.type === 'code'">
          <el-form-item label="语言">
            <el-select v-model="dialog.language" style="width: 160px">
              <el-option label="Python" value="python" />
              <el-option label="Python3" value="python3" />
              <el-option label="C 语言" value="c" />
              <el-option label="C++" value="cpp" />
              <el-option label="Java" value="java" />
              <el-option label="JavaScript" value="javascript" />
              <el-option label="TypeScript" value="typescript" />
              <el-option label="C#" value="csharp" />
            </el-select>
          </el-form-item>
          <el-form-item label="预置代码">
            <el-input v-model="dialog.starter_code" type="textarea" :rows="4" />
          </el-form-item>
          <el-form-item label="测试用例">
            <div class="tc-hint">保存后请在题目列表点击「测试用例」按钮维护正式判分用例（无测试用例时题目为自由练习，不判对错）。</div>
          </el-form-item>
          <el-form-item label="参考代码">
            <div style="width: 100%">
              <div class="tc-hint" style="margin-bottom: 6px">
                可添加多种解法（如暴力 / 双指针 / 哈希），学生<b>通过本题后</b>才可查看；未通过时不展示。
              </div>
              <div v-for="(s, i) in dialog.reference_solutions" :key="i" class="ref-item">
                <div class="ref-head">
                  <el-input v-model="s.title" placeholder="解法名称，如：解法一：双指针" style="width: 220px" size="small" />
                  <el-select v-model="s.language" size="small" style="width: 130px">
                    <el-option label="Python" value="python" />
                    <el-option label="Python3" value="python3" />
                    <el-option label="C 语言" value="c" />
                    <el-option label="C++" value="cpp" />
                    <el-option label="Java" value="java" />
                    <el-option label="JavaScript" value="javascript" />
                    <el-option label="TypeScript" value="typescript" />
                    <el-option label="C#" value="csharp" />
                  </el-select>
                  <el-button size="small" type="danger" @click="dialog.reference_solutions.splice(i, 1)">删除</el-button>
                </div>
                <el-input v-model="s.code" type="textarea" :rows="5" placeholder="参考代码（完整可运行）" style="margin-top: 6px" />
                <el-input v-model="s.explanation" type="textarea" :rows="1" placeholder="解法思路说明（可选）" style="margin-top: 6px" />
              </div>
              <el-button size="small" @click="addRefSolution">+ 添加参考解法</el-button>
            </div>
          </el-form-item>
        </template>

        <!-- concept 判分要点 -->
        <el-form-item v-if="dialog.type === 'concept'" label="判分要点">
          <el-input v-model="dialog.concept_rubric" type="textarea" :rows="2" placeholder="供 AI 判分参考的要点" />
        </el-form-item>

        <el-form-item label="答案解析">
          <el-input v-model="dialog.explanation" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <!-- 测试用例维护（正式判分 / 调试用例） -->
    <el-dialog v-model="tcDialog.visible" :title="`测试用例 - ${tcDialog.title}`" width="760px" top="5vh">
      <el-alert type="info" :closable="false" style="margin-bottom: 10px">
        <template #title>
          正式判分（LeetCode 模式）：按「函数调用」或「表达式」用例自动构造输入、调用函数、结构化比较；
          「输入输出」用于调试或 C 语言题。留空保存 = 自由练习（不判对错）。
        </template>
      </el-alert>
      <div class="tc-entry">入口函数：<b>{{ tcDialog.entry || '未识别（请确认预置代码含 class Solution 或 def 函数）' }}</b></div>

      <div v-for="(tc, i) in tcDialog.cases" :key="i" class="tc-item">
        <div class="tc-item-head">
          <span>用例 {{ i + 1 }}</span>
          <el-radio-group v-model="tc.kind" size="small">
            <el-radio-button value="args">函数调用 args</el-radio-button>
            <el-radio-button value="call">表达式 call</el-radio-button>
            <el-radio-button value="input">输入输出</el-radio-button>
          </el-radio-group>
          <el-button size="small" type="danger" @click="tcDialog.cases.splice(i, 1)">删除</el-button>
        </div>
        <el-input
          v-model="tc.input"
          type="textarea"
          :rows="2"
          :placeholder="tcPlaceholder(tc.kind, 'input')"
        />
        <el-input
          v-model="tc.expected"
          type="textarea"
          :rows="2"
          style="margin-top: 6px"
          :placeholder="tcPlaceholder(tc.kind, 'expected')"
        />
      </div>
      <el-button size="small" @click="addTcCase">+ 添加用例</el-button>

      <template #footer>
        <el-button @click="tcDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="tcDialog.saving" @click="saveTc">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listAdminCourses,
  listKps,
  listQuestions,
  createQuestion,
  updateQuestion,
  deleteQuestion,
  updateTestCases,
  type AdminCourse,
  type AdminKp,
  type AdminQuestion,
  type QuestionPayload,
} from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const courseId = ref<number | undefined>(undefined)
const kps = ref<AdminKp[]>([])
const questions = ref<AdminQuestion[]>([])
const activeTab = ref('quiz')
const loading = ref(false)

const dialog = reactive({
  visible: false,
  saving: false,
  id: 0,
  type: 'quiz',
  kp_id: null as number | null,
  difficulty: 1,
  stem: '',
  optionsText: '',
  answer: '',
  language: 'python',
  starter_code: '',
  testCases: [] as Record<string, any>[],
  reference_solutions: [] as { title: string; language: string; code: string; explanation: string }[],
  concept_rubric: '',
  explanation: '',
})

function addRefSolution() {
  dialog.reference_solutions.push({
    title: `解法${['一', '二', '三', '四', '五', '六', '七', '八', '九', '十'][dialog.reference_solutions.length] || dialog.reference_solutions.length + 1}：参考实现`,
    language: dialog.language || 'python',
    code: '',
    explanation: '',
  })
}

// 测试用例维护弹窗
type TcKind = 'args' | 'call' | 'input'
interface TcEdit {
  kind: TcKind
  input: string
  expected: string
  extra: Record<string, any>
}

const tcDialog = reactive({
  visible: false,
  saving: false,
  questionId: 0,
  title: '',
  entry: '',
  cases: [] as TcEdit[],
})

function deriveEntry(starter: string | null): string {
  if (!starter) return ''
  const m1 = starter.match(/class\s+Solution[\s\S]*?def\s+(\w+)\s*\(/)
  if (m1) return m1[1]
  const m2 = starter.match(/^def\s+(\w+)\s*\(/m)
  return m2 ? m2[1] : ''
}

function tcPlaceholder(kind: TcKind, field: 'input' | 'expected'): string {
  if (field === 'input') {
    if (kind === 'args') return '参数数组（JSON），例如 [[2,7,11,15], 9]'
    if (kind === 'call') return '调用表达式，例如 to_list(Solution().reverseList(build_list([1,2,3])))'
    return '程序 stdin 输入（例如 5）'
  }
  if (kind === 'input') return '期望 stdout 输出（例如 10）'
  return '期望返回值（JSON），例如 [0,1] / true / "abc"'
}

function addTcCase() {
  tcDialog.cases.push({ kind: 'args', input: '', expected: '', extra: {} })
}

function openTc(row: AdminQuestion) {
  tcDialog.questionId = row.id
  tcDialog.title = (row.stem || '').split('\n')[0].slice(0, 40)
  tcDialog.entry = deriveEntry(row.starter_code)
  const list = (row.test_cases || []).map((t: any): TcEdit => {
    const extra: Record<string, any> = {}
    if (t.mutate !== undefined) extra.mutate = t.mutate
    if (t.unordered !== undefined) extra.unordered = t.unordered
    if (t.entry !== undefined) extra.entry = t.entry
    if ('args' in t) {
      return { kind: 'args', input: JSON.stringify(t.args), expected: JSON.stringify(t.expected), extra }
    }
    if ('call' in t) {
      return { kind: 'call', input: String(t.call), expected: JSON.stringify(t.expected), extra }
    }
    if (typeof t.input === 'string' && t.input.trim().startsWith('call:')) {
      return { kind: 'call', input: t.input.trim().slice(5).trim(), expected: JSON.stringify(t.expected), extra }
    }
    return { kind: 'input', input: String(t.input ?? ''), expected: String(t.expected ?? ''), extra }
  })
  tcDialog.cases = list.length ? list : [{ kind: 'args', input: '', expected: '', extra: {} }]
  tcDialog.visible = true
}

async function saveTc() {
  const cases: Record<string, any>[] = []
  for (let i = 0; i < tcDialog.cases.length; i++) {
    const tc = tcDialog.cases[i]
    if (!tc.input.trim() && !tc.expected.trim()) continue
    try {
      if (tc.kind === 'args') {
        let args: any
        try {
          args = JSON.parse(tc.input)
        } catch {
          throw new Error('参数数组不是合法 JSON')
        }
        if (!Array.isArray(args)) throw new Error('args 必须是数组，例如 [[2,7,11,15], 9]')
        const expected = JSON.parse(tc.expected)
        cases.push({ ...tc.extra, args, expected })
      } else if (tc.kind === 'call') {
        if (!tc.input.trim()) throw new Error('表达式不能为空')
        const expected = JSON.parse(tc.expected)
        cases.push({ ...tc.extra, call: tc.input.trim(), expected })
      } else {
        cases.push({ ...tc.extra, input: tc.input, expected: tc.expected })
      }
    } catch (e: any) {
      ElMessage.error(`用例 ${i + 1}：${e.message}`)
      return
    }
  }
  tcDialog.saving = true
  try {
    await updateTestCases(tcDialog.questionId, cases)
    ElMessage.success(cases.length ? `已保存 ${cases.length} 个测试用例` : '已清空测试用例（题目变为自由练习）')
    tcDialog.visible = false
    load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    tcDialog.saving = false
  }
}

const dialogOptions = computed(() => dialog.optionsText.split('\n').map((s) => s.trim()).filter(Boolean))

function letter(i: number) {
  return String.fromCharCode(65 + i)
}

function letterIndex(l: string) {
  return l ? l.charCodeAt(0) - 65 : -1
}

function kpName(id: number | null) {
  if (!id) return '-'
  return kps.value.find((k) => k.id === id)?.name || `#${id}`
}

async function loadKps() {
  if (courseId.value) kps.value = await listKps(courseId.value)
}

async function load() {
  if (!courseId.value) return
  loading.value = true
  try {
    questions.value = await listQuestions(courseId.value, activeTab.value)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function onCourseChange() {
  loadKps()
  load()
}

function openDialog(row?: AdminQuestion) {
  dialog.id = row?.id || 0
  dialog.type = row?.type || activeTab.value
  dialog.kp_id = row?.kp_id ?? null
  dialog.difficulty = row?.difficulty || 1
  dialog.stem = row?.stem || ''
  dialog.optionsText = (row?.options || []).join('\n')
  dialog.answer = row?.answer || ''
  dialog.language = row?.language || 'python'
  dialog.starter_code = row?.starter_code || ''
  dialog.testCases = row?.test_cases ? JSON.parse(JSON.stringify(row.test_cases)) : []
  dialog.reference_solutions = (row?.reference_solutions || []).map((s) => ({
    title: s.title || '参考解法',
    language: s.language || row?.language || 'python',
    code: s.code || '',
    explanation: s.explanation || '',
  }))
  dialog.concept_rubric = row?.concept_rubric || ''
  dialog.explanation = row?.explanation || ''
  dialog.visible = true
}

async function save() {
  if (!courseId.value) return
  if (!dialog.stem.trim()) {
    ElMessage.warning('请输入题干')
    return
  }
  const payload: QuestionPayload = {
    course_id: courseId.value,
    kp_id: dialog.kp_id,
    type: dialog.type,
    difficulty: dialog.difficulty,
    stem: dialog.stem,
    explanation: dialog.explanation || null,
  }
  if (dialog.type === 'quiz') {
    if (dialogOptions.value.length < 2) {
      ElMessage.warning('请至少输入 2 个选项')
      return
    }
    if (!dialog.answer) {
      ElMessage.warning('请选择答案')
      return
    }
    payload.options = dialogOptions.value
    payload.answer = dialog.answer
  } else if (dialog.type === 'concept') {
    payload.options = dialogOptions.value.length ? dialogOptions.value : null
    payload.answer = dialog.answer || null
    payload.concept_rubric = dialog.concept_rubric || null
  } else {
    payload.language = dialog.language
    payload.starter_code = dialog.starter_code || null
    payload.test_cases = dialog.testCases.length ? dialog.testCases : null
    const refs = dialog.reference_solutions
      .filter((s) => (s.code || '').trim())
      .map((s, i) => ({
        title: s.title || `参考解法 ${i + 1}`,
        language: s.language || dialog.language,
        code: s.code,
        explanation: s.explanation || '',
      }))
    payload.reference_solutions = refs.length ? refs : null
  }

  dialog.saving = true
  try {
    if (dialog.id) await updateQuestion(dialog.id, payload)
    else await createQuestion(payload)
    ElMessage.success('已保存')
    dialog.visible = false
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    dialog.saving = false
  }
}

async function onDelete(row: AdminQuestion) {
  try {
    await ElMessageBox.confirm('确定删除该题目？', '确认删除', { type: 'warning' })
    await deleteQuestion(row.id)
    ElMessage.success('已删除')
    load()
  } catch (e: any) {
    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)
  }
}

onMounted(async () => {
  courses.value = await listAdminCourses()
  if (courses.value.length) {
    courseId.value = courses.value[0].id
    await loadKps()
    await load()
  }
})
</script>

<style scoped>
.ai-tag {
  display: inline-block;
  margin-right: 5px;
  padding: 0 5px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-radius: 2px;
  vertical-align: middle;
}
.ai-tag.version {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.page-title {
  margin-top: 0;
}
.ref-item {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 8px;
  margin-bottom: 8px;
  background: var(--mint-soft, #eef7f3);
}
.ref-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.controls {
  display: flex;
  gap: 8px;
}
.tc-hint {
  color: var(--muted, #9c8a82);
  font-size: 13px;
  line-height: 1.6;
}
.tc-entry {
  margin-bottom: 10px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.tc-item {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 10px;
  margin-bottom: 10px;
}
.tc-item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
</style>
