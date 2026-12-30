<template>
  <div class="chat-wrap">
    <div class="chat-head">
      <h2 class="page-title">AI 答疑</h2>
      <el-select v-model="courseId" placeholder="全部方向（可选过滤）" clearable style="width: 220px">
        <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
    </div>

    <div class="messages" ref="msgRef">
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
      </div>
      </div>
      <div v-if="streaming" class="msg assistant"><div class="bubble">思考中...</div></div>
    </div>

    <div class="input-row">
      <el-input v-model="input" type="textarea" :rows="2" placeholder="输入你的问题，例如：什么是列表推导式？" @keydown.enter.prevent="send" />
      <el-button type="primary" :loading="streaming" @click="send">发送</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import { listCourses, askStream, type Course } from '../../api/student'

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
}
const messages = ref<{ role: string; content: string; meta?: ChatMeta }[]>([])
const input = ref('')
const streaming = ref(false)
const msgRef = ref<HTMLDivElement>()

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
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  margin: 12px 0;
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
  border-radius: 10px;
  white-space: pre-wrap;
}
.msg.user .bubble {
  background: #1890ff;
  color: #fff;
}
.msg.assistant .bubble {
  background: #f0f2f5;
  color: #333;
}
.meta {
  font-size: 12px;
  color: #999;
  margin-top: 4px;
  max-width: 70%;
}
.citations {
  margin-top: 6px;
}
.citations summary {
  cursor: pointer;
  color: #409eff;
  user-select: none;
}
.citation {
  margin-top: 6px;
  padding: 8px 10px;
  background: #fafafa;
  border: 1px solid #ebeef5;
  border-radius: 6px;
}
.cite-src {
  font-size: 12px;
  color: #606266;
  font-weight: 600;
  margin-bottom: 4px;
}
.cite-content {
  font-size: 12px;
  color: #555;
  white-space: pre-wrap;
  line-height: 1.6;
}
.cite-empty {
  margin-top: 4px;
  color: #bbb;
}
.input-row {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}
</style>
