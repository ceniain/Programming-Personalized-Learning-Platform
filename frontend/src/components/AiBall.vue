<template>
  <div class="ai-assistant">
    <!-- 卡通 AI 答疑悬浮球（与编程答疑悬浮球一致的可拖动形象） -->
    <div
      class="mascot"
      :class="{ dragging, thinking: streaming }"
      :style="{ left: pos.x + 'px', top: pos.y + 'px' }"
      title="AI 答疑助手：点击提问，按住可拖动"
      @pointerdown="onMascotDown"
    >
      <div class="mascot-bob">
        <img :src="currentImg" class="mascot-img" :alt="stateLabel" draggable="false" />
        <div v-if="streaming" class="thinking-dots"><span /><span /><span /></div>
      </div>
      <div class="mascot-badge">AI</div>
    </div>

    <transition name="ai-pop">
      <section
        v-if="open"
        class="panel"
        :style="{ left: panel.x + 'px', top: panel.y + 'px' }"
        role="dialog"
        aria-label="AI 答疑"
      >
        <div class="panel-head" @pointerdown="onPanelDown">
          <div class="panel-title">
            <img :src="currentImg" class="panel-avatar" alt="AI" draggable="false" />
            AI 答疑
            <span class="panel-sub">{{ stateLabel }} · 可拖动</span>
          </div>
          <div class="panel-head-actions">
            <button type="button" class="panel-full" @pointerdown.stop @click="openFullPage">完整页面</button>
            <button type="button" class="panel-close" title="收起" @pointerdown.stop @click="closePanel">×</button>
          </div>
        </div>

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
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { askStream, type ChatCitation } from '../api/student'
import idleImg from '../assets/ai-idle.png'
import thinkingImg from '../assets/ai-thinking.png'
import answerImg from '../assets/ai-answer.png'
import angryImg from '../assets/ai-angry.png'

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
const pos = reactive({ x: 0, y: 0 })
const panel = reactive({ x: 0, y: 0 })
const open = ref(false)
const input = ref('')
const streaming = ref(false)
const dragging = ref(false)
const answered = ref(false)
const messages = ref<ChatMsg[]>([])
const msgRef = ref<HTMLElement | null>(null)

const MASCOT_SIZE = 88
const PANEL_W = 380
const PANEL_H = 500
const NOTE_BALL_SIZE = 62
const NOTE_GAP = 12
const MARGIN = 28

// 四种形态：拖拽生气（angry）/ 思考中（thinking）/ 回答（answer）/ 待机（sleep）
const mascotState = computed<'sleep' | 'angry' | 'thinking' | 'answer'>(() => {
  if (dragging.value) return 'angry'
  if (streaming.value) return 'thinking'
  if (answered.value) return 'answer'
  return 'sleep'
})
const currentImg = computed(
  () => ({ sleep: idleImg, angry: angryImg, thinking: thinkingImg, answer: answerImg }[mascotState.value]),
)
const stateLabel = computed(
  () => ({ sleep: '待机中', angry: '被拖拽中', thinking: '思考中', answer: '回答中' }[mascotState.value]),
)

const quickPrompts = computed(() => {
  const name = props.kpName || '这个知识点'
  return [
    { label: '讲解核心概念', question: `请结合「${name}」给我讲解一下核心概念` },
    { label: '举个例子', question: `关于「${name}」能举一个例子说明吗？` },
    { label: '常见易错点', question: `学习「${name}」时最容易犯哪些错误？` },
    { label: '解题思路', question: `和「${name}」相关的题目一般怎么入手？` },
  ]
})

function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v))
}

function initPos() {
  const rightReserved = NOTE_BALL_SIZE + NOTE_GAP + MARGIN
  pos.x = clamp(window.innerWidth - rightReserved - MASCOT_SIZE, 4, Math.max(4, window.innerWidth - MASCOT_SIZE - 4))
  pos.y = clamp(
    window.innerHeight - MARGIN - MASCOT_SIZE,
    4,
    Math.max(4, window.innerHeight - MASCOT_SIZE - 4),
  )
}

function placePanelNearMascot() {
  const rightSide = pos.x + MASCOT_SIZE / 2 > window.innerWidth / 2
  const px = rightSide ? pos.x - PANEL_W - 8 : pos.x + MASCOT_SIZE + 8
  const py = pos.y + MASCOT_SIZE - PANEL_H
  panel.x = clamp(px, 8, Math.max(8, window.innerWidth - PANEL_W - 8))
  panel.y = clamp(py, 8, Math.max(8, window.innerHeight - PANEL_H - 8))
}

// ---------- 拖动（悬浮球 / 面板标题栏） ----------
let dragState: {
  kind: 'mascot' | 'panel'
  startX: number
  startY: number
  origX: number
  origY: number
  moved: boolean
} | null = null

function onMove(e: PointerEvent) {
  if (!dragState) return
  const dx = e.clientX - dragState.startX
  const dy = e.clientY - dragState.startY
  if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragState.moved = true
  if (dragState.kind === 'mascot') {
    pos.x = clamp(dragState.origX + dx, 4, window.innerWidth - MASCOT_SIZE - 4)
    pos.y = clamp(dragState.origY + dy, 4, window.innerHeight - MASCOT_SIZE - 4)
  } else {
    panel.x = clamp(dragState.origX + dx, 4, window.innerWidth - PANEL_W - 4)
    panel.y = clamp(dragState.origY + dy, 4, window.innerHeight - PANEL_H - 4)
  }
}

function onUp() {
  if (!dragState) return
  const wasMascot = dragState.kind === 'mascot'
  const moved = dragState.moved
  dragState = null
  dragging.value = false
  if (wasMascot) answered.value = false
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  if (wasMascot && !moved) togglePanel()
}

function onMascotDown(e: PointerEvent) {
  e.preventDefault()
  dragState = { kind: 'mascot', startX: e.clientX, startY: e.clientY, origX: pos.x, origY: pos.y, moved: false }
  dragging.value = true
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

function onPanelDown(e: PointerEvent) {
  if ((e.target as HTMLElement).closest('.panel-close') || (e.target as HTMLElement).closest('.panel-full')) return
  e.preventDefault()
  dragState = { kind: 'panel', startX: e.clientX, startY: e.clientY, origX: panel.x, origY: panel.y, moved: false }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

function closePanel() {
  open.value = false
  answered.value = false
}

function togglePanel() {
  if (open.value) {
    closePanel()
    return
  }
  open.value = true
  answered.value = false
  placePanelNearMascot()
  window.dispatchEvent(new CustomEvent('floating-ball-open', { detail: 'ai' }))
  scrollBottom()
}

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
  answered.value = false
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
    answered.value = !!messages.value[aiIndex].content.trim()
  } catch (e: any) {
    messages.value[aiIndex].content = e?.message || 'AI 答疑请求失败'
    answered.value = false
    ElMessage.error(e?.message || 'AI 答疑请求失败')
  } finally {
    streaming.value = false
    scrollBottom()
  }
}

function openFullPage() {
  closePanel()
  router.push({
    path: '/student/chat',
    query: { q: `请讲解一下${props.kpName || '这个知识点'}`, course_id: String(props.courseId) },
  })
}

function onOtherBall(e: Event) {
  if ((e as CustomEvent).detail !== 'ai') closePanel()
}

function onResize() {
  pos.x = clamp(pos.x, 4, Math.max(4, window.innerWidth - MASCOT_SIZE - 4))
  pos.y = clamp(pos.y, 4, Math.max(4, window.innerHeight - MASCOT_SIZE - 4))
  if (open.value) {
    panel.x = clamp(panel.x, 4, Math.max(4, window.innerWidth - PANEL_W - 4))
    panel.y = clamp(panel.y, 4, Math.max(4, window.innerHeight - PANEL_H - 4))
  }
}

watch(
  () => props.kpId,
  () => {
    messages.value = []
    input.value = ''
    streaming.value = false
    answered.value = false
    closePanel()
  },
)

onMounted(() => {
  initPos()
  window.addEventListener('resize', onResize)
  window.addEventListener('floating-ball-open', onOtherBall)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  window.removeEventListener('floating-ball-open', onOtherBall)
})
</script>

<style scoped>
.ai-assistant {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 1950;
}
.mascot {
  position: fixed;
  width: 88px;
  height: 88px;
  border-radius: 50%;
  background: var(--mint-soft, #eef7f3);
  border: 2px solid var(--mint-deep, #3f7c6a);
  cursor: grab;
  pointer-events: auto;
  touch-action: none;
  user-select: none;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: border-color 0.2s ease, transform 0.15s ease, background 0.2s ease;
}
.mascot:hover {
  border-color: var(--brown, #775c55);
  background: var(--mint, #d5eae3);
}
.mascot.dragging {
  cursor: grabbing;
  transform: scale(1.05);
}
.mascot-img {
  width: 82px;
  height: 82px;
  object-fit: contain;
  pointer-events: none;
  user-select: none;
}
.mascot-bob {
  animation: bob 2.6s ease-in-out infinite;
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
}
.mascot.thinking .mascot-bob {
  animation-duration: 0.9s;
}
@keyframes bob {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-4px); }
}
.mascot-badge {
  position: absolute;
  right: -2px;
  bottom: -2px;
  background: var(--pink, #fdd3d5);
  color: var(--rose, #8c4a50);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.5px;
  padding: 2px 6px;
  border-radius: 2px;
  border: 1px solid var(--rose, #8c4a50);
  pointer-events: none;
}
.thinking-dots {
  position: absolute;
  top: -6px;
  right: -10px;
  display: flex;
  gap: 3px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  padding: 4px 6px;
  border-radius: 2px;
}
.thinking-dots span {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--mint-deep, #3f7c6a);
  animation: dot-jump 1s infinite ease-in-out;
}
.thinking-dots span:nth-child(2) { animation-delay: 0.15s; }
.thinking-dots span:nth-child(3) { animation-delay: 0.3s; }
@keyframes dot-jump {
  0%, 80%, 100% { transform: translateY(0); opacity: 0.4; }
  40% { transform: translateY(-4px); opacity: 1; }
}

.panel {
  position: fixed;
  width: 380px;
  height: 500px;
  max-width: calc(100vw - 16px);
  max-height: calc(100vh - 16px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--surface, #fffdf8);
  border-radius: var(--radius-card, 6px);
  box-shadow: var(--shadow-float, 0 6px 18px rgba(74, 59, 54, 0.12));
  border: 1px solid var(--border, #e6ddd0);
  pointer-events: auto;
}
.panel-head {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  background: var(--brown, #775c55);
  color: var(--cream, #f8f4e9);
  border-bottom: 2px solid var(--mint, #d5eae3);
  cursor: move;
  touch-action: none;
  user-select: none;
}
.panel-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
}
.panel-sub {
  margin-left: 4px;
  font-size: 11px;
  font-weight: 400;
  opacity: 0.85;
  overflow: hidden;
  text-overflow: ellipsis;
}
.panel-avatar {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  object-fit: contain;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 50%;
  padding: 1px;
}
.panel-head-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.panel-full {
  padding: 2px 6px;
  font-size: 11px;
  line-height: 1.4;
  color: var(--cream, #f8f4e9);
  background: transparent;
  border: 1px solid rgba(248, 244, 233, 0.45);
  border-radius: 2px;
  cursor: pointer;
}
.panel-full:hover {
  background: rgba(248, 244, 233, 0.16);
}
.panel-close {
  border: 1px solid rgba(248, 244, 233, 0.4);
  background: transparent;
  color: var(--cream, #f8f4e9);
  width: 24px;
  height: 24px;
  border-radius: 2px;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.panel-close:hover {
  background: rgba(248, 244, 233, 0.16);
}

.ai-messages {
  flex: 1;
  min-height: 0;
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
  background: var(--mint-soft, #eef7f3);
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
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  outline: none;
}
.ai-input:focus {
  border-color: var(--mint-deep, #3f7c6a);
}

.ai-pop-enter-active,
.ai-pop-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
  transform-origin: bottom right;
}
.ai-pop-enter-from,
.ai-pop-leave-to {
  opacity: 0;
  transform: scale(0.92);
}

@media (max-width: 640px) {
  .mascot {
    width: 72px;
    height: 72px;
  }
  .mascot-img {
    width: 66px;
    height: 66px;
  }
  .panel {
    width: calc(100vw - 16px);
    height: min(480px, calc(100vh - 16px));
  }
}
</style>
