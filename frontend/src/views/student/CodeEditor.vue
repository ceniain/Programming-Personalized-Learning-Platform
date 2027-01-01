<template>
  <div>
    <div class="head">
      <h2 class="page-title">在线 IDE</h2>
      <div class="controls">
        <el-radio-group v-model="mode" size="small" @change="onModeChange">
          <el-radio-button value="judge" :disabled="!question">正式判分</el-radio-button>
          <el-radio-button value="debug">自由调试</el-radio-button>
        </el-radio-group>
        <el-select v-model="language" style="width: 190px" @change="onLanguageChange">
          <el-option label="Python" value="python" />
          <el-option label="Python3" value="python3" />
          <el-option label="C 语言" value="c" />
          <el-option label="C++" value="cpp" />
          <el-option label="Java（暂未接入沙箱）" value="java" />
          <el-option label="JavaScript（暂未接入沙箱）" value="javascript" />
          <el-option label="TypeScript（暂未接入沙箱）" value="typescript" />
          <el-option label="C#（暂未接入沙箱）" value="csharp" />
        </el-select>
        <el-button type="primary" :loading="running" @click="run">{{ mode === 'judge' ? '提交判分' : '运行调试' }}</el-button>
      </div>
    </div>

    <el-alert
      v-if="!question"
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 12px"
      title="当前为自由调试模式：可自选语言并填写自定义输入，运行后自行判断输出；如需按题目测试用例正式判分，请从「编程题单」点击“去刷题”进入题目。"
    />

    <el-card v-if="question" class="question-card">
      <template #header>
        <div class="q-head">
          <b>{{ question.stem?.split('\n')[0] || '题目' }}</b>
          <div class="q-head-right">
            <el-tag size="small" effect="plain">本题语言：{{ langLabel(question.language) }}</el-tag>
            <el-tag v-if="question.judge_mode === 'leetcode'" size="small" type="success">正式判分 · LeetCode 模式</el-tag>
            <el-tag v-else-if="question.judge_mode === 'stdin'" size="small" type="warning">输入输出判分</el-tag>
            <el-tag v-else size="small" type="info">自由练习（暂无测试用例）</el-tag>
            <el-button size="small" @click="openAsk">提问管理员</el-button>
            <el-button v-if="refSolutions.length" size="small" type="success" plain @click="refDialog.visible = true">
              查看参考代码（{{ refSolutions.length }} 种解法）
            </el-button>
            <el-tag v-else-if="referenceCount > 0" size="small" type="info">通过后可查看 {{ referenceCount }} 种参考解法</el-tag>
          </div>
        </div>
      </template>
      <div class="question-stem">{{ question.stem }}</div>
      <el-alert v-if="question.explanation" title="参考思路" type="info" :description="question.explanation" :closable="false" style="margin-top: 8px" />
      <el-alert
        v-if="mode === 'judge'"
        type="warning"
        :closable="false"
        show-icon
        style="margin-top: 8px"
        title="正式判分使用题目内置测试用例，可选择 Python / C / C++ / Java 判分（Java 暂未接入沙箱）；切换语言会自动载入该语言的预置代码。自定义输入调试请切换到「自由调试」。"
      />
    </el-card>

    <div ref="editorRef" class="editor" />

    <!-- 自由调试模式：自定义输入 + 输出紧跟其下 -->
    <template v-if="mode === 'debug'">
      <el-card class="stdin-card">
        <template #header>
          <div class="output-head">
            <b>自定义输入（stdin）</b>
            <span class="hint">程序运行时的“键盘输入”，点击「运行调试」后在下方查看输出</span>
          </div>
        </template>
        <el-input
          v-model="stdinText"
          type="textarea"
          :rows="3"
          placeholder="每行按一次回车输入，例如两行：&#10;5&#10;1 2 3 4 5"
        />
        <div class="stdin-guide">
          <div><b>填写格式：</b>按程序读取顺序填写，<b>每行相当于一次回车</b>——程序调用一次 <code>input()</code> / <code>scanf</code> / <code>cin</code> 就读取一行（或按格式读取若干数值）。</div>
          <div><b>示例：</b>程序先读整数 <code>n</code> 再读 <code>n</code> 个整数 → 第一行填 <code>5</code>，第二行填 <code>1 2 3 4 5</code>；只读一个数就填一行 <code>42</code>；不需要输入时留空。</div>
          <div><b>查看结果：</b>点击「运行调试」后，程序 <code>print</code> / <code>printf</code> / <code>cout</code> 的输出显示在下方「运行输出」卡片的 stdout 区域，报错显示在红色 stderr 区域。</div>
        </div>
      </el-card>

      <el-card ref="resultCardRef" class="output">
        <template #header>
          <div class="output-head">
            <b>运行输出</b>
            <div class="output-right">
              <el-tag type="info">自由调试 · 不判对错</el-tag>
              <span class="hint">遇到报错？点击右下角卡通 AI 助手分析</span>
            </div>
          </div>
        </template>
        <div class="io-block">
          <div class="io-label">标准输出（stdout）</div>
          <pre v-if="result?.stdout" class="stdout">{{ result.stdout }}</pre>
          <div v-else-if="result" class="empty">（程序没有输出任何内容）</div>
          <div v-else class="empty">点击「运行调试」后，程序输出会显示在这里</div>
        </div>
        <div v-if="result?.stderr" class="io-block">
          <div class="io-label error">错误输出（stderr）</div>
          <pre class="stderr">{{ result.stderr }}</pre>
        </div>
        <div v-if="result?.coach_feedback" class="coach">{{ result.coach_feedback }}</div>
      </el-card>
    </template>

    <!-- 正式判分模式：按题目测试用例判分 -->
    <el-card v-else ref="resultCardRef" class="output">
      <template #header>
        <div class="output-head">
          <b>判分结果</b>
          <div class="output-right">
            <template v-if="result">
              <el-tag v-if="result.mode === 'free'" type="info">自由练习（暂无测试用例，不判对错）</el-tag>
              <el-tag v-else-if="result.passed === true" type="success">通过 {{ result.passed_count }}/{{ result.total }}</el-tag>
              <el-tag v-else-if="result.passed === false" type="danger">未通过 {{ result.passed_count }}/{{ result.total }}</el-tag>
            </template>
            <span class="hint">遇到报错？点击右下角卡通 AI 助手分析</span>
          </div>
        </div>
      </template>
      <div v-if="result?.cases?.length" class="cases">
        <div v-for="(c, i) in result.cases" :key="i" class="case-row">
          <el-tag size="small" :type="c.passed ? 'success' : 'danger'">用例 {{ i + 1 }} {{ c.passed ? '通过' : '未通过' }}</el-tag>
          <span v-if="!c.passed" class="case-detail">
            期望 {{ c.expected }}，实际 {{ c.error || c.got }}
          </span>
        </div>
      </div>
      <div class="io-block">
        <div class="io-label">标准输出（stdout）</div>
        <pre v-if="result?.stdout" class="stdout">{{ result.stdout }}</pre>
        <div v-else-if="result" class="empty">（程序没有输出任何内容）</div>
        <div v-else class="empty">点击「提交判分」后，结果会显示在这里</div>
      </div>
      <div v-if="result?.stderr" class="io-block">
        <div class="io-label error">错误输出（stderr）</div>
        <pre class="stderr">{{ result.stderr }}</pre>
      </div>
      <div v-if="result?.coach_feedback" class="coach">{{ result.coach_feedback }}</div>
      <div v-if="result?.passed === true && refSolutions.length" class="ref-unlocked">
        <el-alert type="success" :closable="false" style="margin-bottom: 8px">
          <template #title>恭喜通过本题！已解锁参考代码（{{ refSolutions.length }} 种解法），可对比你的写法与思路。</template>
        </el-alert>
        <el-button type="success" plain @click="refDialog.visible = true">查看参考代码（{{ refSolutions.length }} 种解法）</el-button>
      </div>
    </el-card>

    <!-- V1.13 学习行为诊断（基于连续运行记录） -->
    <el-card v-if="result?.behavior" class="behavior-card">
      <template #header>
        <b>学习行为诊断</b>
      </template>
      <div class="behavior-row">
        <el-tag :type="behaviorTagType(result.behavior.type)">{{ result.behavior.label }}</el-tag>
        <span v-if="result.behavior.run_seq">连续第 {{ result.behavior.run_seq }} 次运行</span>
        <span v-if="result.behavior.diff_span != null">代码改动跨度 {{ Math.round(result.behavior.diff_span * 100) }}%</span>
        <span v-if="result.behavior.elapsed_sec != null">距上次 {{ result.behavior.elapsed_sec }} 秒</span>
      </div>
      <div class="behavior-advice">建议：{{ result.behavior.advice }}</div>
    </el-card>

    <AiAssistant ref="assistantRef" :context="assistantContext" :ready="!!result" />

    <!-- 参考代码弹窗（通过后可见） -->
    <el-dialog v-model="refDialog.visible" :title="`参考代码（${refSolutions.length} 种解法）`" width="760px" top="6vh">
      <div v-for="(s, i) in refSolutions" :key="i" class="ref-card">
        <div class="ref-title">
          <b>{{ s.title || `解法 ${i + 1}` }}</b>
          <el-tag size="small" effect="plain" style="margin-left: 8px">{{ langLabel(s.language || question?.language || null) }}</el-tag>
          <el-button size="small" style="margin-left: auto" @click="copyCode(s.code)">复制代码</el-button>
        </div>
        <pre class="ref-code">{{ s.code }}</pre>
        <div v-if="s.explanation" class="ref-explain">思路：{{ s.explanation }}</div>
      </div>
    </el-dialog>

    <!-- 向管理员提问 -->
    <el-dialog v-model="askDialog.visible" title="向管理员提问" width="560px">
      <div v-if="question" class="ask-q">题目：{{ question.stem?.split('\n')[0] }}</div>
      <el-input
        v-model="askDialog.content"
        type="textarea"
        :rows="4"
        maxlength="500"
        show-word-limit
        placeholder="描述你的疑问，例如：为什么这里用 while 而不是 if？"
      />
      <el-button type="primary" :loading="askDialog.saving" style="margin-top: 10px" @click="sendAsk">发送</el-button>

      <el-divider />
      <div class="my-msgs-title">我的提问与回复</div>
      <div v-if="!myMessages.length" class="empty">暂无提问</div>
      <div v-for="m in myMessages" :key="m.id" class="msg-item">
        <div class="msg-q">
          <el-tag size="small" :type="m.status === 'replied' ? 'success' : 'info'">{{ m.status === 'replied' ? '已回复' : '待回复' }}</el-tag>
          <span class="msg-title" v-if="m.question_title">{{ m.question_title }}</span>
          <div class="msg-text">Q：{{ m.content }}</div>
        </div>
        <div v-if="m.admin_reply" class="msg-a">A：{{ m.admin_reply }}</div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, onBeforeUnmount, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import * as monaco from 'monaco-editor'
import editorWorker from 'monaco-editor/editor/editor.worker?worker'
import { ElMessage } from 'element-plus'
import AiAssistant from '../../components/AiAssistant.vue'
import {
  runCode,
  submitAnswer,
  getQuestionDetail,
  createMessage,
  listMyMessages,
  type QuestionDetail,
  type ReferenceSolution,
  type StudentMessage,
} from '../../api/student'

;(self as any).MonacoEnvironment = {
  getWorker() {
    return new editorWorker()
  },
}

type Lang = 'python' | 'python3' | 'c' | 'cpp' | 'java' | 'javascript' | 'typescript' | 'csharp'

const PY_TEMPLATE = '# 在此编写 Python 代码（读取一个整数并输出它的 2 倍）\nn = int(input())\nprint(n * 2)\n'

const TEMPLATES: Record<Lang, string> = {
  python: PY_TEMPLATE,
  python3: PY_TEMPLATE,
  c: '#include <stdio.h>\n\nint main() {\n    int n;\n    if (scanf("%d", &n) == 1) {\n        printf("%d\\n", n * 2);\n    }\n    return 0;\n}\n',
  cpp: '#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    int n;\n    if (cin >> n) {\n        cout << n * 2 << endl;\n    }\n    return 0;\n}\n',
  java: 'import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        if (sc.hasNextInt()) {\n            int n = sc.nextInt();\n            System.out.println(n * 2);\n        }\n    }\n}\n',
  javascript: 'const lines = require("fs").readFileSync(0, "utf8").split("\\n");\nconst n = parseInt(lines[0]);\nconsole.log(n * 2);\n',
  typescript: 'const lines: string[] = require("fs").readFileSync(0, "utf8").split("\\n");\nconst n: number = parseInt(lines[0]);\nconsole.log(n * 2);\n',
  csharp: 'using System;\n\nclass Program {\n    static void Main() {\n        var line = Console.ReadLine();\n        if (int.TryParse(line, out int n)) {\n            Console.WriteLine(n * 2);\n        }\n    }\n}\n',
}

const route = useRoute()
const mode = ref<'judge' | 'debug'>('debug')
const language = ref<Lang>('python')
const editorRef = ref<HTMLDivElement>()
const resultCardRef = ref<any>()
const assistantRef = ref<any>()
const running = ref(false)
const result = ref<any>(null)
const stdinText = ref('')
const question = ref<QuestionDetail | null>(null)
let editor: monaco.editor.IStandaloneCodeEditor | null = null
// 记录“系统自动填充”的内容（模板或题目预置代码）：切换语言时若用户未改动则替换为新语言模板
let autoContent = TEMPLATES.python

const askDialog = reactive({ visible: false, saving: false, content: '' })
const myMessages = ref<StudentMessage[]>([])
// 参考代码：仅通过本题后由后端下发（含多种解法）
const refSolutions = ref<ReferenceSolution[]>([])
const referenceCount = ref(0)
const refDialog = reactive({ visible: false })

function behaviorTagType(type: string) {
  return (
    { syntax: 'danger', logic: 'warning', concept: 'primary', blind: 'danger', normal: 'success', initial: 'info' }[
      type
    ] || 'info'
  )
}

function copyCode(code: string) {
  navigator.clipboard?.writeText(code).then(
    () => ElMessage.success('已复制代码'),
    () => ElMessage.warning('复制失败，请手动选择复制'),
  )
}

function langLabel(lang: string | null) {
  return (
    { python: 'Python', python3: 'Python3', c: 'C 语言', cpp: 'C++', java: 'Java', javascript: 'JavaScript', typescript: 'TypeScript', csharp: 'C#' }[lang || ''] ||
    lang ||
    '-'
  )
}

function starterOf(lang: Lang): string {
  const fromQ = question.value?.starter_by_language?.[lang]
  return fromQ || TEMPLATES[lang]
}

function setEditorLanguage(lang: Lang) {
  const model = editor?.getModel()
  if (model) {
    monaco.editor.setModelLanguage(model, lang)
  }
}

async function loadMyMessages() {
  try {
    myMessages.value = await listMyMessages()
  } catch {
    myMessages.value = []
  }
}

async function openAsk() {
  askDialog.visible = true
  askDialog.content = ''
  await loadMyMessages()
}

async function sendAsk() {
  const content = askDialog.content.trim()
  if (!content) {
    ElMessage.warning('请先输入你的疑问')
    return
  }
  askDialog.saving = true
  try {
    await createMessage({ question_id: question.value?.id ?? null, content })
    ElMessage.success('已发送，管理员回复后会显示在这里')
    askDialog.content = ''
    await loadMyMessages()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    askDialog.saving = false
  }
}

onMounted(async () => {
  editor = monaco.editor.create(editorRef.value!, {
    value: TEMPLATES.python,
    language: 'python',
    theme: 'vs-dark',
    automaticLayout: true,
    minimap: { enabled: false },
    fontSize: 14,
  })

  // 如果题单跳转带了 question_id，加载题干与 starter_code
  const qid = route.query.question_id
  if (qid) {
    try {
      question.value = await getQuestionDetail(Number(qid))
      if (question.value?.language) {
        language.value = question.value.language as Lang
        setEditorLanguage(language.value)
      }
      if (question.value?.starter_code) {
        editor!.setValue(question.value.starter_code)
        autoContent = question.value.starter_code
      }
      // 参考代码：之前已通过则直接解锁，否则只显示数量提示
      referenceCount.value = question.value?.reference_count || 0
      refSolutions.value = question.value?.reference_solutions || []
      // 有题目时默认进入正式判分模式，语言锁定为题目语言
      mode.value = 'judge'
    } catch (e: any) {
      ElMessage.warning('题目加载失败：' + e.message)
    }
  }
})

function onModeChange() {
  if (mode.value === 'judge' && question.value) {
    // 进入正式判分：默认使用题目语言，并载入该语言的预置代码
    language.value = (question.value.language as Lang) || 'python'
    const starter = starterOf(language.value)
    editor?.setValue(starter)
    autoContent = starter
    setEditorLanguage(language.value)
  }
  result.value = null
  assistantRef.value?.reset()
}

function onLanguageChange() {
  if (mode.value === 'judge' && question.value) {
    // 正式判分切换语言：载入该语言的预置代码（Python 题会自动生成 C++ 骨架）
    const starter = starterOf(language.value)
    editor?.setValue(starter)
    autoContent = starter
  } else {
    const cur = (editor?.getValue() || '').trim()
    // 自由调试：未改动过代码（空 / 仍是系统填充的模板或题目预置代码）时，切换语言自动换成对应语言模板
    const untouched = !cur || cur === autoContent.trim() || Object.values(TEMPLATES).some((t) => t.trim() === cur)
    if (untouched) {
      const tpl = TEMPLATES[language.value]
      editor?.setValue(tpl)
      autoContent = tpl
    }
  }
  setEditorLanguage(language.value)
  result.value = null
  assistantRef.value?.reset()
}

function assistantContext() {
  if (!result.value) return null
  return {
    language: language.value,
    code: editor?.getValue() || '',
    stderr: result.value.stderr || '',
    stdout: result.value.stdout || '',
    question_id: question.value?.id ?? null,
    cases: result.value.cases || [],
  }
}

async function run() {
  const code = editor?.getValue() || ''
  if (!code.trim()) {
    ElMessage.warning('请先输入代码')
    return
  }
  if (mode.value === 'judge' && !question.value) {
    ElMessage.warning('正式判分需要先从题单进入题目')
    return
  }
  running.value = true
  result.value = null
  assistantRef.value?.reset()
  try {
    if (mode.value === 'judge' && question.value) {
      // 正式判分：按题目内置测试用例判分，使用所选语言（Python / C / C++ / Java），记录通过率与画像
      result.value = await submitAnswer({ question_id: question.value.id, code, source: 'ide', language: language.value })
      if (result.value?.reference_count != null) referenceCount.value = result.value.reference_count
      if (result.value?.reference_solutions?.length) refSolutions.value = result.value.reference_solutions
    } else {
      // 自由调试：按所选语言运行，可带自定义输入，不判对错、不记通过率
      result.value = await runCode(language.value, code, stdinText.value)
    }
    await nextTick()
    resultCardRef.value?.$el?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' })
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    running.value = false
  }
}

onBeforeUnmount(() => {
  editor?.dispose()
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
  flex-wrap: wrap;
  gap: 8px;
}
.controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.editor {
  height: 44vh;
  border-radius: var(--radius-card, 6px);
  overflow: hidden;
  margin-bottom: 12px;
}
.question-card {
  margin-bottom: 12px;
}
.q-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.q-head-right {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.ref-card {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 10px 12px;
  margin-bottom: 12px;
  background: var(--mint-soft, #eef7f3);
}
.ref-title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.ref-code {
  margin: 0;
  padding: 10px 12px;
  background: #2b2422;
  color: #f0e9df;
  border-radius: 4px;
  font-size: 13px;
  line-height: 1.6;
  overflow-x: auto;
  white-space: pre;
}
.ref-explain {
  margin-top: 8px;
  font-size: 13px;
  color: var(--brown, #775c55);
  line-height: 1.6;
}
.ask-q {
  margin-bottom: 8px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.my-msgs-title {
  font-size: 13px;
  color: var(--muted, #9c8a82);
  margin-bottom: 6px;
}
.msg-item {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 8px 10px;
  margin-bottom: 8px;
  font-size: 13px;
}
.msg-title {
  margin-left: 6px;
  color: var(--muted, #9c8a82);
}
.msg-text {
  margin-top: 4px;
  white-space: pre-wrap;
}
.msg-a {
  margin-top: 6px;
  padding: 6px 8px;
  background: var(--mint, #d5eae3);
  border-radius: 2px;
  color: var(--mint-dark, #2f6b5a);
  white-space: pre-wrap;
}
.question-stem {
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.7;
}
.stdin-card {
  margin-bottom: 12px;
}
.stdin-guide {
  margin-top: 8px;
  padding: 8px 10px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: var(--radius-card, 6px);
  font-size: 12px;
  line-height: 1.8;
  color: var(--brown, #775c55);
}
.stdin-guide code {
  background: var(--mint, #d5eae3);
  color: var(--mint-dark, #2f6b5a);
  padding: 0 4px;
  border-radius: 2px;
  font-family: Consolas, Monaco, monospace;
}
.hint {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.output {
  margin-top: 0;
}
.io-block {
  margin-bottom: 8px;
}
.io-label {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 2px;
}
.io-label.error {
  color: var(--el-color-danger, #b4575d);
}
.output-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
}
.output-right {
  display: flex;
  align-items: center;
  gap: 6px;
}
.cases {
  margin-bottom: 8px;
}
.case-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
  flex-wrap: wrap;
}
.case-detail {
  color: var(--el-color-danger, #b4575d);
  font-size: 12px;
  white-space: pre-wrap;
}
.behavior-card {
  margin-top: 12px;
}
.behavior-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.behavior-advice {
  margin-top: 8px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.stdout {
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
}
.stderr {
  color: var(--el-color-danger, #b4575d);
  white-space: pre-wrap;
}
.coach {
  margin-top: 8px;
  padding: 10px;
  background: var(--mint-soft, #eef7f3);
  border-left: 3px solid var(--mint-deep, #3f7c6a);
  border-radius: 2px;
  white-space: pre-wrap;
  color: var(--ink, #4a3b36);
}
.empty {
  color: var(--muted, #9c8a82);
  font-size: 13px;
}
</style>
