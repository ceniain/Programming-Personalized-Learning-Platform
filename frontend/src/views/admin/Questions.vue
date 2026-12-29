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
      <el-table-column prop="stem" label="题干" show-overflow-tooltip />
      <el-table-column label="知识点" width="140">
        <template #default="{ row }">{{ kpName(row.kp_id) }}</template>
      </el-table-column>
      <el-table-column prop="difficulty" label="难度" width="70" />
      <el-table-column v-if="activeTab === 'code'" prop="language" label="语言" width="90" />
      <el-table-column v-if="activeTab !== 'code'" label="答案" width="90">
        <template #default="{ row }">
          {{ row.answer ? (row.options ? `${row.answer}${row.options[letterIndex(row.answer)] ? '. ' + row.options[letterIndex(row.answer)].slice(0, 12) : ''}` : row.answer.slice(0, 12)) : '-' }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150">
        <template #default="{ row }">
          <el-button size="small" @click="openDialog(row)">编辑</el-button>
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
              <el-option label="C 语言" value="c" />
            </el-select>
          </el-form-item>
          <el-form-item label="预置代码">
            <el-input v-model="dialog.starter_code" type="textarea" :rows="4" />
          </el-form-item>
          <el-form-item label="测试用例">
            <div class="tc-list">
              <div v-for="(tc, i) in dialog.testCases" :key="i" class="tc-row">
                <el-input v-model="tc.input" placeholder="输入" style="width: 45%" />
                <el-input v-model="tc.expected" placeholder="期望输出" style="width: 45%" />
                <el-button size="small" type="danger" @click="dialog.testCases.splice(i, 1)">删</el-button>
              </div>
              <el-button size="small" @click="dialog.testCases.push({ input: '', expected: '' })">+ 添加用例</el-button>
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
  testCases: [{ input: '', expected: '' }] as { input: string; expected: string }[],
  concept_rubric: '',
  explanation: '',
})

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
  dialog.testCases = row?.test_cases?.length ? row.test_cases.map((t) => ({ ...t })) : [{ input: '', expected: '' }]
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
    const tcs = dialog.testCases.filter((t) => t.input.trim() !== '' || t.expected.trim() !== '')
    payload.test_cases = tcs.length ? tcs : null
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
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.page-title {
  margin-top: 0;
}
.controls {
  display: flex;
  gap: 8px;
}
.tc-list {
  width: 100%;
}
.tc-row {
  display: flex;
  gap: 6px;
  margin-bottom: 6px;
}
</style>
