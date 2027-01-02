<template>
  <div class="ai-ball-root">
    <button
      type="button"
      class="ai-ball"
      :class="{ active: open }"
      title="打开 AI 答疑"
      aria-label="打开 AI 答疑"
      @click="openPanel"
    >
      <svg class="ai-ball-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M4.5 6.5h15v9.5h-8.2L7 19v-3H4.5V6.5Z"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linejoin="round"
        />
        <path d="M8 10h8M8 12.8h5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
      </svg>
      <span class="ai-ball-label">AI答疑</span>
    </button>

    <transition name="ai-pop">
      <section v-if="open" class="ai-panel" role="dialog" aria-label="AI 答疑">
        <header class="ai-panel-head">
          <div class="ai-title-group">
            <b>AI 答疑</b>
            <span class="ai-chapter-now">{{ kpName || '当前章节' }}</span>
          </div>
          <div class="ai-head-actions">
            <button type="button" class="ai-open-full" @click="openFullPage">完整页面</button>
            <button type="button" class="ai-close" aria-label="收起 AI 答疑" @click="open = false">×</button>
          </div>
        </header>

        <div ref="msgRef" class="ai-messages">
          <div v-if="!messages.length" class="ai-welcome">
            <p class="ai-welcome-title">围绕「{{ kpName || '当前知识点' }}」向我提问</p>
            <p class="ai-welcome-sub">我会结合课程知识库与你的学习画像回答，并给出参考片段。</p>
            <div class="ai-quick-list">
              <button
                v-for="p in quickPrompts"
                :key="p.label"
                type="button"
                class="ai-quick-btn"
                @click="send(p.question)"
              >
                {{ p.label }}
              </button>
            </div>
          </div>

          <div v-for="(m, i) in messages" :key="i" class="ai-msg" :class="m.role">
            <div class="ai-bubble">{{ m.content || (m.role === 'assistant' && streaming ? '思考中…' : '') }}</div>
            <div v-if="m.role === 'assistant' && m.citations && m.citations.length" class="ai-cites">
              <details>
                <summary>参考片段（{{ m.citations.length }}）</summary>
                <div v-for="(c, ci) in m.citations" :key="ci" class="ai-cite">
                  <div class="ai-cite-src">[{{ ci + 1 }}] {{ c.source || '课程资料' }}</div>
                  <div class="ai-cite-body">{{ c.content }}</div>
                </div>
              </details>
            </div>
          </div>
        </div>

        <div class="ai-input-row">
          <textarea
            v-model="input"
            class="ai-input"
            rows="2"
            maxlength="2000"
            placeholder="输入你的问题，按 Enter 发送…"
            @keydown.enter.exact.prevent="send()"
          />
          <el-button type="primary" size="small" :loading="streaming" :disabled="!input.trim()" @click="send()">
            发送
          </el-button>
        </div>
      </section>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { askStream, type ChatCitation } from '../api/student'

const props = defineProps<{
  courseId: number
  kpId: number
  kpName?: string
}>()

interface ChatMsg {
  role: 'user' | 'assistant'
  content: string
  citations?: ChatCitation[]
}

const router = useRouter()
const open = ref(false)
const input = ref('')
const streaming = ref(false)
const messages = ref<ChatMsg[]>([])
const msgRef = ref<HTMLElement | null>(null)

const quickPrompts = computed(() => {
  const name = props.kpName || '这个知识点'
  return [
    { label: '讲解核心概念', question: `请结合「${name}」给我讲解一下核心概念` },
    { label: '举个例子', question: `关于「${name}」能举一个例子说明吗？` },
    { label: '常见易错点', question: `学习「${name}」时最容易犯哪些错误？` },
    { label: '解题思路', question: `和「${name}」相关的题目一般怎么入手？` },
  ]
})

async function scrollBottom() {
  await nextTick()
  if (msgRef.value) msgRef.value.scrollTop = msgRef.value.scrollHeight
}

function buildHistory() {
  const pairs: { q: string; a: string }[] = []
  for (let i = 0; i < messages.value.length - 1; i++) {
    const cur = messages.value[i]
    const next = messages.value[i + 1]
    if (cur.role === 'user' && next.role === 'assistant' && next.content) {
      pairs.push({ q: cur.content, a: next.content })
    }
  }
  return pairs.slice(-4)
}

async function send(preset?: string) {
  const question = (preset ?? input.value).trim()
  if (!question || streaming.value) return
  const history = buildHistory()
  input.value = ''
  messages.value.push({ role: 'user', content: question })
  const aiIndex = messages.value.length
  messages.value.push({ role: 'assistant', content: '' })
  streaming.value = true
  await scrollBottom()
  try {
    await askStream(
      question,
      props.courseId || null,
      history,
      (delta) => {
        messages.value[aiIndex].content += delta
        scrollBottom()
      },
      (meta) => {
        if (meta.citations && meta.citations.length) {
          messages.value[aiIndex].citations = meta.citations
        }
      },
    )
    if (!messages.value[aiIndex].content) {
      messages.value[aiIndex].content = '暂时没有找到合适的回答，可以换个问法再试试。'
    }
  } catch (e: any) {
    messages.value[aiIndex].content = e?.message || 'AI 答疑请求失败'
    ElMessage.error(e?.message || 'AI 答疑请求失败')
  } finally {
    streaming.value = false
    scrollBottom()
  }
}

function openPanel() {
  open.value = true
  window.dispatchEvent(new CustomEvent('floating-ball-open', { detail: 'ai' }))
  scrollBottom()
}

function openFullPage() {
  open.value = false
  router.push({
    path: '/student/chat',
    query: { q: `请讲解一下${props.kpName || '这个知识点'}`, course_id: String(props.courseId) },
  })
}

function onOtherBall(e: Event) {
  if ((e as CustomEvent).detail !== 'ai') open.value = false
}

watch(
  () => props.kpId,
  () => {
    messages.value = []
    input.value = ''
    streaming.value = false
  },
)

onMounted(() => window.addEventListener('floating-ball-open', onOtherBall))
onBeforeUnmount(() => window.removeEventListener('floating-ball-open', onOtherBall))
</script>

<style scoped>
.ai-ball-root {
  position: fixed;
  right: 100px;
  bottom: 28px;
  z-index: 1900;
}

.ai-ball {
  position: relative;
  width: 62px;
  height: 62px;
  padding: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border: 2px solid var(--rose, #8c4a50);
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(74, 59, 54, 0.18);
  transition: transform 0.18s ease, background 0.18s ease, border-color 0.18s ease;
}
.ai-ball:hover {
  background: var(--cream, #f8f4e9);
  border-color: var(--brown, #775c55);
  color: var(--brown, #775c55);
  transform: translateY(-2px);
}
.ai-ball.active {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border-color: var(--brown, #775c55);
}
.ai-ball-icon {
  width: 23px;
  height: 23px;
}
.ai-ball-label {
  font-size: 10px;
  line-height: 1.2;
  font-weight: 600;
}

.ai-panel {
  position: fixed;
  right: 28px;
  bottom: 102px;
  width: min(400px, calc(100vw - 24px));
  height: min(520px, calc(100vh - 132px));
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 6px;
  box-shadow: 0 3px 10px rgba(74, 59, 54, 0.18);
}
.ai-panel-head {
  flex-shrink: 0;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 11px 14px;
  background: var(--mint-soft, #eef7f3);
  border-bottom: 1px solid var(--border, #e6ddd0);
}
.ai-title-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.ai-title-group b {
  font-size: 15px;
  color: var(--ink, #4a3b36);
}
.ai-chapter-now {
  font-size: 12px;
  color: var(--brown, #775c55);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ai-head-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.ai-open-full {
  padding: 2px 6px;
  font-size: 11px;
  line-height: 1.4;
  color: var(--mint-dark, #2f6b5a);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--mint-deep, #3f7c6a);
  border-radius: 2px;
  cursor: pointer;
}
.ai-open-full:hover {
  color: var(--brown, #775c55);
  border-color: var(--brown, #775c55);
}
.ai-close {
  width: 24px;
  height: 24px;
  padding: 0;
  font-size: 20px;
  line-height: 20px;
  color: var(--brown, #775c55);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 50%;
  cursor: pointer;
}
.ai-close:hover {
  border-color: var(--brown, #775c55);
}

.ai-messages {
  flex: 1;
  overflow-y: auto;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ai-welcome {
  padding: 10px 12px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 6px;
}
.ai-welcome-title {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.ai-welcome-sub {
  margin: 0 0 8px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--brown, #775c55);
}
.ai-quick-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.ai-quick-btn {
  padding: 3px 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--mint-dark, #2f6b5a);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--mint-deep, #3f7c6a);
  border-radius: 2px;
  cursor: pointer;
}
.ai-quick-btn:hover {
  color: var(--brown, #775c55);
  border-color: var(--brown, #775c55);
}
.ai-msg {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ai-msg.user {
  align-items: flex-end;
}
.ai-msg.assistant {
  align-items: flex-start;
}
.ai-bubble {
  max-width: 92%;
  padding: 8px 10px;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
  border-radius: 6px;
}
.ai-msg.user .ai-bubble {
  color: var(--ink, #4a3b36);
  background: var(--mint, #d5eae3);
  border: 1px solid var(--mint-deep, #3f7c6a);
}
.ai-msg.assistant .ai-bubble {
  color: var(--ink, #4a3b36);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
}
.ai-cites {
  width: 92%;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.ai-cites summary {
  cursor: pointer;
  color: var(--mint-dark, #2f6b5a);
}
.ai-cite {
  margin-top: 6px;
  padding: 6px 8px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.ai-cite-src {
  font-size: 11px;
  color: var(--brown, #775c55);
  margin-bottom: 2px;
}
.ai-cite-body {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}

.ai-input-row {
  flex-shrink: 0;
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 10px;
  background: var(--surface, #fffdf8);
  border-top: 1px solid var(--border, #e6ddd0);
}
.ai-input {
  flex: 1;
  min-width: 0;
  padding: 6px 8px;
  box-sizing: border-box;
  resize: none;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.5;
  color: var(--ink, #4a3b36);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  outline: none;
}
.ai-input:focus {
  border-color: var(--mint-deep, #3f7c6a);
}

.ai-pop-enter-active,
.ai-pop-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
  transform-origin: bottom right;
}
.ai-pop-enter-from,
.ai-pop-leave-to {
  opacity: 0;
  transform: scale(0.94) translateY(6px);
}

@media (max-width: 640px) {
  .ai-ball-root {
    right: 86px;
    bottom: 18px;
  }
  .ai-panel {
    right: 12px;
    bottom: 92px;
    width: calc(100vw - 24px);
    height: min(500px, calc(100vh - 112px));
  }
}
</style>
