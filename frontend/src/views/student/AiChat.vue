<template>
  <div class="chat-wrap">
    <div class="chat-head">
      <h2 class="page-title">AI 答疑</h2>
      <div class="head-actions">
        <el-button link type="primary" @click="openMyFeedback">我的知识库反馈</el-button>
        <el-select v-model="courseId" placeholder="全部方向（可选过滤）" clearable style="width: 220px">
          <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
      </div>
    </div>

    <div class="messages" ref="msgRef">
      <div v-if="!messages.length" class="welcome">
        <img class="welcome-flower" :src="flowerImg" alt="" aria-hidden="true" />
        <img class="welcome-sparkle" :src="sparkleImg" alt="" aria-hidden="true" />
        <div class="welcome-title">你好，我是你的编程学习助手</div>
        <div class="welcome-sub">选择上方课程方向后提问，我可以结合你的掌握度、课程资料和学习路径，帮你做这些事：</div>
        <div class="welcome-grid">
          <div class="welcome-item"><b>概念答疑</b><span>讲解知识点、举例说明，并附上课程资料出处</span></div>
          <div class="welcome-item"><b>对话式排计划</b><span>告诉我考试范围、天数和每天时长，生成可导入的临时学习计划</span></div>
          <div class="welcome-item"><b>薄弱点诊断</b><span>根据你的 BKT 掌握度指出薄弱知识点和复习建议</span></div>
          <div class="welcome-item"><b>学习路径规划</b><span>结合前置关系推荐下一步该学什么</span></div>
        </div>
        <div class="welcome-examples">
          <span class="we-label">试试这样问：</span>
          <el-tag v-for="ex in examples" :key="ex" class="we-tag" effect="plain" @click="useExample(ex)">{{ ex }}</el-tag>
        </div>
      </div>
      <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
        <div class="bubble">{{ m.content }}</div>
      <div v-if="m.meta" class="meta">
        <el-tag size="small" type="success" effect="plain" style="margin-right: 6px">个性化</el-tag>
        Guardian：{{ m.meta.guard }} · 引用 {{ m.meta.sources }} 条
        <span v-if="m.meta.context && m.meta.context.chars_budget">
          · 上下文：历史 {{ m.meta.context.history_rounds || 0 }} 轮 · 画像 {{ m.meta.context.weak_kps || 0 }} 项 · 片段
          {{ m.meta.context.chunks || 0 }} 条 · 约 {{ m.meta.context.chars_used || 0 }}/{{ m.meta.context.chars_budget }} 字
          <span v-if="m.meta.context.truncated">（已按预算裁剪）</span>
        </span>
        <div v-if="m.meta.citations && m.meta.citations.length" class="citations">
          <details>
            <summary>查看参考片段（{{ m.meta.citations.length }}）</summary>
            <div v-for="(c, ci) in m.meta.citations" :key="ci" class="citation">
              <div class="cite-src">[{{ ci + 1 }}] {{ c.source || '课程资料' }}</div>
              <div class="cite-content">{{ c.content }}</div>
            </div>
          </details>
        </div>
        <div v-else class="cite-empty">未检索到课程资料片段</div>
        <div v-if="m.meta.kb_miss" class="kb-miss-box">
          <div class="kb-miss-tip">这是合理问题但课程知识库暂无相关资料？可以反馈给管理员补充知识点或资料。</div>
          <el-button
            size="small"
            type="primary"
            plain
            :disabled="m.feedbackSent"
            @click="openKbFeedback(m, i)"
          >
            {{ m.feedbackSent ? '已反馈给管理员' : '反馈知识库缺失' }}
          </el-button>
        </div>
      </div>
      <div v-if="m.meta?.verify_pending" class="verify-line">代码沙箱验证中…</div>
      <div v-else-if="m.meta?.code_checks?.length" class="verify-line">
        <el-tag
          v-for="(c, ci) in m.meta.code_checks"
          :key="ci"
          size="small"
          :type="checkTagType(c.status)"
          effect="plain"
        >
          {{ checkLabel(c) }}
        </el-tag>
      </div>
      <!-- 对话式临时学习计划卡片（V1.12） -->
      <div v-if="m.meta?.temp_plan" class="temp-plan">
        <div class="tp-head">
          <div>
            <b>{{ m.meta.temp_plan.title }}</b>
            <div class="tp-summary">{{ m.meta.temp_plan.summary }}</div>
          </div>
          <el-button
            size="small"
            type="primary"
            :loading="importingId === m.meta.temp_plan.id"
            :disabled="importedIds.includes(m.meta.temp_plan.id) || m.meta.temp_plan.status === 'imported'"
            @click="doImport(m.meta.temp_plan)"
          >
            {{ importedIds.includes(m.meta.temp_plan.id) || m.meta.temp_plan.status === 'imported' ? '已导入学习路径' : '导入为我的学习路径' }}
          </el-button>
        </div>
        <div v-for="g in groupPlan(m.meta.temp_plan.items)" :key="g.day" class="tp-day">
          <div class="tp-day-title">第 {{ g.day }} 天</div>
          <div v-for="(it, ii) in g.items" :key="ii" class="tp-item">
            <el-tag size="small" :type="it.task === '复习' ? 'warning' : 'success'" effect="plain">{{ it.task }}</el-tag>
            <span class="tp-kp">{{ it.kp_name }}</span>
            <span class="tp-min">{{ it.minutes }} 分钟</span>
            <span class="tp-reason">{{ it.reason }}</span>
          </div>
        </div>
        <div class="tp-tip">导入后将以该计划顺序覆盖当前课程的学习路径（保留已有掌握度与复习记录）。</div>
      </div>
      </div>
      <div v-if="streaming" class="msg assistant"><div class="bubble">思考中...</div></div>
    </div>

    <div class="input-row">
      <el-input v-model="input" type="textarea" :rows="2" placeholder="输入你的问题，例如：什么是列表推导式？" @keydown.enter.prevent="send" />
      <el-button type="primary" :loading="streaming" @click="send">发送</el-button>
    </div>

    <el-dialog v-model="fb.visible" title="反馈知识库缺失" width="540px">
      <div class="fb-origin"><b>我的问题：</b>{{ fb.question }}</div>
      <div class="fb-tip">管理员会核查该知识点是否超出课程范围或资料未覆盖，并在补充知识库或知识图谱后回复你。</div>
      <el-input
        v-model="fb.note"
        type="textarea"
        :rows="3"
        maxlength="500"
        show-word-limit
        placeholder="可补充说明（选填）：例如你希望讲解的知识点、参考章节或疑问点"
      />
      <template #footer>
        <el-button @click="fb.visible = false">取消</el-button>
        <el-button type="primary" :loading="fb.saving" @click="submitKbFeedback">提交反馈</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="myFb.visible" title="我的知识库反馈" width="620px">
      <el-empty v-if="!myFb.items.length" :image-size="48" description="暂无反馈记录" />
      <div v-for="item in myFb.items" :key="item.id" class="myfb-item">
        <div class="myfb-head">
          <span>{{ fmtTime(item.created_at) }}</span>
          <el-tag size="small" :type="item.status === 'replied' ? 'success' : 'warning'">
            {{ item.status === 'replied' ? '已回复' : '待回复' }}
          </el-tag>
        </div>
        <div class="myfb-content">{{ item.content }}</div>
        <div v-if="item.admin_reply" class="myfb-reply"><b>管理员回复：</b>{{ item.admin_reply }}</div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import {
  listCourses,
  askStream,
  importTempPlan,
  getChatVerify,
  createMessage,
  listMyMessages,
  type CodeCheck,
  type Course,
  type StudentMessage,
  type TempPlanItem,
  type TempPlanMeta,
} from '../../api/student'
import flowerImg from '../../assets/decor/flower.webp'
import sparkleImg from '../../assets/decor/sparkle.webp'

const route = useRoute()
const courses = ref<Course[]>([])
const courseId = ref<number | null>(null)
interface Citation {
  chunk_id: number | null
  source: string
  content: string
}
interface ChatMeta {
  guard: string
  sources: number
  citations?: Citation[]
  context?: {
    history_rounds?: number
    weak_kps?: number
    chunks?: number
    chars_used?: number
    chars_budget?: number
    truncated?: boolean
  }
  temp_plan?: TempPlanMeta | null
  kb_miss?: boolean
  qa_log_id?: number | null
  verify_pending?: boolean
  code_checks?: CodeCheck[]
}
const messages = ref<{ role: string; content: string; meta?: ChatMeta; feedbackSent?: boolean }[]>([])
const importingId = ref<number | null>(null)
const importedIds = ref<number[]>([])

function checkTagType(status: string) {
  if (status === 'failed') return 'danger'
  if (status === 'passed' || status === 'syntax_ok') return 'success'
  return 'info'
}
function checkLabel(c: CodeCheck) {
  const lang = { python: 'Python', c: 'C', cpp: 'C++' }[c.language] || c.language
  if (c.status === 'passed') return `${lang} 沙箱验证通过`
  if (c.status === 'syntax_ok') return `${lang} 语法检查通过（片段未运行）`
  if (c.status === 'failed') return `${lang} 未通过：${(c.message || '').slice(0, 24)}`
  if (c.status === 'busy') return '验证服务繁忙，已跳过'
  if (c.status === 'timeout') return '验证超时，已跳过'
  return `${lang} 已跳过：${(c.message || '').slice(0, 20)}`
}

async function pollVerify(target: { meta?: ChatMeta }, qaLogId: number) {
  for (let i = 0; i < 10; i++) {
    await new Promise((r) => setTimeout(r, 800))
    try {
      const res = await getChatVerify(qaLogId)
      if (res.status === 'done') {
        if (target.meta) {
          target.meta.code_checks = res.code_checks
          target.meta.verify_pending = false
        }
        return
      }
    } catch {
      break
    }
  }
  if (target.meta) target.meta.verify_pending = false
}

function groupPlan(items: TempPlanItem[]) {
  const groups: { day: number; items: TempPlanItem[] }[] = []
  for (const it of items || []) {
    let g = groups.find((x) => x.day === it.day)
    if (!g) {
      g = { day: it.day, items: [] }
      groups.push(g)
    }
    g.items.push(it)
  }
  return groups
}

async function doImport(plan: TempPlanMeta) {
  importingId.value = plan.id
  try {
    const res = await importTempPlan(plan.id)
    importedIds.value.push(plan.id)
    plan.status = 'imported'
    ElMessage.success(`已导入学习路径（共 ${res.node_count} 个知识点节点），可前往「学习路径」查看`)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    importingId.value = null
  }
}
const fb = reactive({ visible: false, saving: false, question: '', note: '', targetIdx: -1 })
const myFb = reactive({ visible: false, loading: false, items: [] as StudentMessage[] })

function fmtTime(t: string | null) {
  return t ? t.replace('T', ' ').slice(0, 19) : '-'
}

function openKbFeedback(target: { role: string; content: string; meta?: ChatMeta; feedbackSent?: boolean }, idx: number) {
  // 找到该回答对应的学生提问
  let question = ''
  for (let i = idx - 1; i >= 0; i--) {
    if (messages.value[i].role === 'user') {
      question = messages.value[i].content
      break
    }
  }
  fb.question = question.slice(0, 500)
  fb.note = ''
  fb.targetIdx = idx
  fb.visible = true
}

async function submitKbFeedback() {
  if (fb.saving) return
  const content = [`【知识库缺失反馈】`, `原问题：${fb.question}`, fb.note.trim() ? `补充说明：${fb.note.trim()}` : '']
    .filter(Boolean)
    .join('\n')
    .slice(0, 2000)
  fb.saving = true
  try {
    await createMessage({ kind: 'kb_miss', course_id: courseId.value, content })
    const target = messages.value[fb.targetIdx]
    if (target) target.feedbackSent = true
    ElMessage.success('已反馈给管理员，可在「我的知识库反馈」查看回复')
    fb.visible = false
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    fb.saving = false
  }
}

async function openMyFeedback() {
  myFb.visible = true
  myFb.loading = true
  try {
    const all = await listMyMessages()
    myFb.items = all.filter((m) => m.kind === 'kb_miss')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    myFb.loading = false
  }
}

const input = ref('')
const streaming = ref(false)
const msgRef = ref<HTMLDivElement>()
const examples = [
  '我下周要考数组和链表，每天 1 小时，帮我排计划',
  '什么是列表推导式？',
  '我目前最薄弱的知识点是什么？',
  '结合我的学习路径，下一步该学什么？',
]
function useExample(text: string) {
  if (streaming.value) return
  input.value = text
  if (!courseId.value) {
    ElMessage.info('请先在上方选择课程方向，再点击发送')
    return
  }
  send()
}

onMounted(async () => {
  courses.value = await listCourses()
  if (route.query.course_id) courseId.value = Number(route.query.course_id)
  if (route.query.q) {
    input.value = String(route.query.q)
    await send()
  }
})

async function scrollBottom() {
  await nextTick()
  msgRef.value?.scrollTo({ top: msgRef.value.scrollHeight })
}

async function send() {
  const q = input.value.trim()
  if (!q || streaming.value) return
  input.value = ''
  // 短期会话记忆：取最近 4 轮问答传给后端（仅当前学生本次会话）
  const history: { q: string; a: string }[] = []
  for (let i = 0; i < messages.value.length - 1; i++) {
    const cur = messages.value[i]
    const nxt = messages.value[i + 1]
    if (cur.role === 'user' && nxt.role === 'assistant' && nxt.content) {
      history.push({ q: cur.content, a: nxt.content })
    }
  }
  const recentHistory = history.slice(-4)
  messages.value.push({ role: 'user', content: q })
  const assistant: { role: string; content: string; meta?: ChatMeta } = { role: 'assistant', content: '' }
  messages.value.push(assistant)
  const idx = messages.value.length - 1
  streaming.value = true
  try {
    await askStream(
      q,
      courseId.value,
      recentHistory,
      (text) => {
        assistant.content += text
        scrollBottom()
      },
      (meta) => {
        assistant.meta = meta
        scrollBottom()
      },
    )
    // 先展示回答，再异步轮询代码沙箱验证结果
    const target = messages.value[idx]
    if (target?.meta?.verify_pending && target.meta.qa_log_id) {
      pollVerify(target, target.meta.qa_log_id)
    }
  } catch (e: any) {
    assistant.content = '请求失败：' + e.message
  } finally {
    streaming.value = false
    scrollBottom()
  }
}
</script>

<style scoped>
.chat-wrap {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 120px);
}
.page-title {
  margin-top: 0;
}
.chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.messages {
  flex: 1;
  overflow: auto;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 16px;
  margin: 12px 0;
}
.welcome {
  position: relative;
  border: 1px solid var(--border, #e6ddd0);
  border-left: 4px solid var(--mint-deep, #3f7c6a);
  background: var(--mint-soft, #eef7f3);
  border-radius: var(--radius-card, 6px);
  padding: 16px 118px 16px 18px;
  margin-bottom: 16px;
  overflow: hidden;
}
.welcome-flower {
  position: absolute;
  top: 12px;
  right: 18px;
  width: 82px;
  height: auto;
  pointer-events: none;
}
.welcome-sparkle {
  position: absolute;
  right: 24px;
  bottom: 14px;
  width: 90px;
  height: auto;
  opacity: 0.64;
  pointer-events: none;
}
.welcome-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.welcome-sub {
  font-size: 13px;
  color: var(--brown, #775c55);
  margin: 6px 0 12px;
}
.welcome-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 16px;
}
.welcome-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-control, 2px);
  font-size: 12px;
}
.welcome-item b {
  font-size: 13px;
  color: var(--mint-dark, #2f6b5a);
}
.welcome-item span {
  color: var(--muted, #9c8a82);
}
.welcome-examples {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
}
@media (max-width: 760px) {
  .welcome {
    padding-right: 18px;
  }
  .welcome-flower,
  .welcome-sparkle {
    display: none;
  }
}
.we-label {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.we-tag {
  cursor: pointer;
}
.msg {
  display: flex;
  flex-direction: column;
  margin-bottom: 12px;
}
.msg.user {
  align-items: flex-end;
}
.msg.assistant {
  align-items: flex-start;
}
.bubble {
  max-width: 70%;
  padding: 10px 14px;
  border-radius: var(--radius-card, 6px);
  white-space: pre-wrap;
  line-height: 1.7;
}
.msg.user .bubble {
  background: var(--mint-deep, #3f7c6a);
  color: #fffdf8;
  border-radius: var(--radius-card, 6px) 2px var(--radius-card, 6px) var(--radius-card, 6px);
}
.msg.assistant .bubble {
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border-light, #efe8de);
  color: var(--ink, #4a3b36);
  border-radius: 2px var(--radius-card, 6px) var(--radius-card, 6px) var(--radius-card, 6px);
}
.meta {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-top: 4px;
  max-width: 70%;
}
.citations {
  margin-top: 6px;
}
.citations summary {
  cursor: pointer;
  color: var(--mint-deep, #3f7c6a);
  user-select: none;
}
.citation {
  margin-top: 6px;
  padding: 8px 10px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-left: 3px solid var(--pink, #fdd3d5);
  border-radius: var(--radius-control, 2px);
}
.cite-src {
  font-size: 12px;
  color: var(--brown, #775c55);
  font-weight: 600;
  margin-bottom: 4px;
}
.cite-content {
  font-size: 12px;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  line-height: 1.6;
}
.cite-empty {
  margin-top: 4px;
  color: var(--muted, #9c8a82);
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}
.kb-miss-box {
  margin-top: 8px;
  padding: 8px 10px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border-light, #efe8de);
  border-left: 3px solid var(--pink, #fdd3d5);
  border-radius: var(--radius-control, 2px);
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}
.kb-miss-tip {
  font-size: 12px;
  color: var(--brown, #775c55);
  line-height: 1.6;
}
.fb-origin {
  padding: 8px 10px;
  margin-bottom: 8px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: var(--radius-control, 2px);
  font-size: 13px;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}
.fb-tip {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 10px;
  line-height: 1.6;
}
.myfb-item {
  padding: 10px 12px;
  margin-bottom: 10px;
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  background: var(--surface, #fffdf8);
}
.myfb-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 6px;
}
.myfb-content {
  font-size: 13px;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  line-height: 1.6;
}
.myfb-reply {
  margin-top: 8px;
  padding: 8px 10px;
  background: var(--mint-soft, #eef7f3);
  border-left: 3px solid var(--mint-deep, #3f7c6a);
  font-size: 13px;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  line-height: 1.6;
}
.verify-line {
  margin-top: 6px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.temp-plan {
  margin-top: 8px;
  max-width: 72%;
  border: 1px solid var(--border, #e6ddd0);
  border-left: 4px solid var(--mint-deep, #3f7c6a);
  background: var(--mint-soft, #eef7f3);
  border-radius: var(--radius-card, 6px);
  padding: 10px 12px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.tp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}
.tp-summary {
  font-size: 12px;
  color: var(--brown, #775c55);
  margin-top: 2px;
}
.tp-day {
  border-top: 1px dashed var(--border, #e6ddd0);
  padding-top: 6px;
  margin-top: 6px;
}
.tp-day-title {
  font-weight: 600;
  color: var(--mint-dark, #2f6b5a);
  margin-bottom: 4px;
}
.tp-item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  line-height: 1.8;
}
.tp-kp {
  font-weight: 500;
}
.tp-min {
  color: #b07a3c;
}
.tp-reason {
  color: var(--muted, #9c8a82);
  font-size: 12px;
}
.tp-tip {
  margin-top: 8px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.input-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}
</style>
