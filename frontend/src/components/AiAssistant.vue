<template>
  <div class="ai-assistant">
    <!-- 卡通 AI 助手（可拖动，点击展开/收起分析面板） -->
    <div
      class="mascot"
      :class="{ dragging, thinking: loading }"
      :style="{ left: pos.x + 'px', top: pos.y + 'px' }"
      title="AI 编程助手：点击分析错误，按住可拖动"
      @pointerdown="onMascotDown"
    >
      <div class="mascot-bob">
        <img :src="currentImg" class="mascot-img" :alt="stateLabel" draggable="false" />
        <div v-if="loading" class="thinking-dots"><span /><span /><span /></div>
      </div>
      <div class="mascot-badge">AI</div>
    </div>

    <!-- 分析面板 -->
    <transition name="ai-pop">
      <div
        v-if="visible"
        class="panel"
        :style="{ left: panel.x + 'px', top: panel.y + 'px' }"
      >
        <div class="panel-head" @pointerdown="onPanelDown">
          <div class="panel-title">
            <img :src="currentImg" class="panel-avatar" alt="AI" draggable="false" />
            AI 编程助手
            <span class="panel-sub">{{ stateLabel }} · 可拖动标题栏</span>
          </div>
          <button class="panel-close" title="收起" @pointerdown.stop @click="visible = false">×</button>
        </div>

        <div class="panel-body">
          <div v-if="loading" class="state thinking">
            <span class="spinner" /> 正在阅读你的代码与报错，请稍候…
          </div>
          <template v-else>
            <div v-if="errorMsg" class="state error">{{ errorMsg }}</div>
            <template v-if="feedback">
              <div class="agent-meta">
                多智能体协作：{{ (agentChain.length ? agentChain : ['Router', 'Coach', 'Guardian']).join(' → ') }}
                <template v-if="sources > 0"> · 引用 {{ sources }} 条课程知识片段</template>
                <template v-else> · 未命中课程知识片段（基于通用编程知识分析）</template>
              </div>
              <div v-if="codeChecks.length || behavior" class="verify-row">
                <el-tag v-if="codeChecks.length" size="small" :type="verifyTagType">{{ verifyText }}</el-tag>
                <el-tag v-if="behavior" size="small" type="warning" effect="plain">学习行为：{{ behavior.label }}</el-tag>
                <div v-if="behavior?.advice" class="behavior-tip">{{ behavior.advice }}</div>
              </div>
              <div class="feedback">{{ feedback }}</div>
            </template>
            <div v-else-if="!errorMsg" class="state tip">
              {{ ready ? '点击下方按钮，我来分析代码的错误或未通过原因。' : '请先点击页面上的「运行调试 / 提交判分」，再让我帮你分析错误。' }}
            </div>
          </template>
        </div>

        <div class="panel-foot">
          <el-button size="small" type="primary" :disabled="!ready" :loading="loading" @click="analyze">
            {{ feedback ? '重新分析' : '分析当前错误' }}
          </el-button>
          <el-button size="small" @click="visible = false">收起</el-button>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { analyzeCode } from '../api/student'
import idleImg from '../assets/ai-idle.png'
import thinkingImg from '../assets/ai-thinking.png'
import answerImg from '../assets/ai-answer.png'
import angryImg from '../assets/ai-angry.png'

interface AnalyzeContext {
  language: string
  code: string
  stderr?: string
  stdout?: string
  question_id?: number | null
  cases?: any[]
}

const props = defineProps<{
  /** 收集当前代码与运行结果；无运行结果时返回 null */
  context: () => AnalyzeContext | null
  /** 是否已有运行结果 */
  ready: boolean
}>()

const pos = reactive({ x: 0, y: 0 })
const panel = reactive({ x: 0, y: 0 })
const visible = ref(false)
const loading = ref(false)
const dragging = ref(false)
const answered = ref(false)
const feedback = ref('')
const errorMsg = ref('')
const agentChain = ref<string[]>([])
const sources = ref(0)
const codeChecks = ref<any[]>([])
const behavior = ref<any>(null)

const verifyText = computed(() => {
  if (!codeChecks.value.length) return ''
  const failed = codeChecks.value.find((c) => c.status === 'failed')
  if (failed) return `沙箱验证：未通过（${(failed.message || '').slice(0, 30)}）`
  if (codeChecks.value.some((c) => c.status === 'passed' || c.status === 'syntax_ok')) return '沙箱验证：通过'
  const first = codeChecks.value[0]
  if (first.status === 'busy') return '沙箱验证：服务繁忙已跳过'
  if (first.status === 'timeout') return '沙箱验证：超时已跳过'
  return '沙箱验证：已跳过'
})
const verifyTagType = computed(() => {
  if (codeChecks.value.some((c) => c.status === 'failed')) return 'danger'
  if (codeChecks.value.some((c) => c.status === 'passed' || c.status === 'syntax_ok')) return 'success'
  return 'info'
})

// 四种形态：拖拽生气（angry）/ 思考中（thinking）/ 回答（answer）/ 待机（sleep）
const mascotState = computed<'sleep' | 'angry' | 'thinking' | 'answer'>(() => {
  if (dragging.value) return 'angry'
  if (loading.value) return 'thinking'
  if (answered.value) return 'answer'
  return 'sleep'
})
const currentImg = computed(
  () => ({ sleep: idleImg, angry: angryImg, thinking: thinkingImg, answer: answerImg }[mascotState.value]),
)
const stateLabel = computed(
  () => ({ sleep: '待机中', angry: '被拖拽中', thinking: '思考中', answer: '回答中' }[mascotState.value]),
)

const MASCOT_SIZE = 88
const PANEL_W = 340
const PANEL_H = 400

function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v))
}

function initPos() {
  pos.x = clamp(window.innerWidth - MASCOT_SIZE - 24, 8, window.innerWidth - MASCOT_SIZE - 8)
  pos.y = clamp(window.innerHeight - MASCOT_SIZE - 48, 8, window.innerHeight - MASCOT_SIZE - 8)
}

function placePanelNearMascot() {
  const rightSide = pos.x + MASCOT_SIZE / 2 > window.innerWidth / 2
  const px = rightSide ? pos.x - PANEL_W - 8 : pos.x + MASCOT_SIZE + 8
  const py = pos.y + MASCOT_SIZE - PANEL_H
  panel.x = clamp(px, 8, Math.max(8, window.innerWidth - PANEL_W - 8))
  panel.y = clamp(py, 8, Math.max(8, window.innerHeight - PANEL_H - 8))
}

// ---------- 拖动（吉祥物 / 面板标题栏） ----------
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
  // 松开鼠标后恢复待机（sleep），不再保持此前的回答形态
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
  if ((e.target as HTMLElement).closest('.panel-close')) return
  e.preventDefault()
  dragState = { kind: 'panel', startX: e.clientX, startY: e.clientY, origX: panel.x, origY: panel.y, moved: false }
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
}

function togglePanel() {
  visible.value = !visible.value
  if (visible.value) {
    placePanelNearMascot()
    if (props.ready && !feedback.value && !loading.value) {
      analyze()
    }
  }
}

async function analyze() {
  const ctx = props.context()
  if (!ctx) return
  loading.value = true
  answered.value = false
  feedback.value = ''
  errorMsg.value = ''
  try {
    const res: any = await analyzeCode(ctx)
    feedback.value = res.feedback || ''
    agentChain.value = res.agent_chain || []
    sources.value = res.sources || 0
    codeChecks.value = res.code_checks || []
    behavior.value = res.behavior || null
    // 思考完成后仅当确实生成了回答才切到 answer，否则回到 sleep
    answered.value = !!feedback.value.trim()
  } catch (e: any) {
    errorMsg.value = e.response?.data?.detail || e.message || '分析失败，请稍后重试'
    answered.value = false
  } finally {
    loading.value = false
  }
}

function onResize() {
  pos.x = clamp(pos.x, 4, window.innerWidth - MASCOT_SIZE - 4)
  pos.y = clamp(pos.y, 4, window.innerHeight - MASCOT_SIZE - 4)
  if (visible.value) {
    panel.x = clamp(panel.x, 4, window.innerWidth - PANEL_W - 4)
    panel.y = clamp(panel.y, 4, window.innerHeight - PANEL_H - 4)
  }
}

onMounted(() => {
  initPos()
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
})

// 外部重新运行后重置分析结果
function reset() {
  answered.value = false
  feedback.value = ''
  errorMsg.value = ''
  agentChain.value = []
  sources.value = 0
  codeChecks.value = []
  behavior.value = null
}

defineExpose({ reset, open: () => { if (!visible.value) togglePanel() } })
</script>

<style scoped>
.ai-assistant {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 2000;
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
  transition: border-color 0.2s ease, transform 0.15s ease;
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
@keyframes blink-dot {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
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

.verify-row {
  margin: 6px 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.behavior-tip {
  width: 100%;
  font-size: 12px;
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border-radius: 2px;
  padding: 4px 8px;
}
.panel {
  position: fixed;
  width: 340px;
  max-height: 400px;
  display: flex;
  flex-direction: column;
  background: var(--surface, #fffdf8);
  border-radius: var(--radius-card, 6px);
  box-shadow: var(--shadow-float, 0 6px 18px rgba(74, 59, 54, 0.12));
  border: 1px solid var(--border, #e6ddd0);
  pointer-events: auto;
  overflow: hidden;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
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
  font-size: 14px;
  font-weight: 600;
}
.panel-sub {
  font-size: 11px;
  font-weight: 400;
  opacity: 0.85;
  margin-left: 4px;
}
.panel-avatar {
  width: 26px;
  height: 26px;
  object-fit: contain;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 50%;
  padding: 1px;
}
.panel-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--mint, #d5eae3);
}
.panel-dot.on {
  background: var(--pink, #fdd3d5);
  animation: blink-dot 0.8s infinite;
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
.panel-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  min-height: 120px;
  max-height: 280px;
}
.agent-meta {
  font-size: 11px;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint-soft, #eef7f3);
  border-left: 3px solid var(--mint-deep, #3f7c6a);
  border-radius: 2px;
  padding: 4px 8px;
  margin-bottom: 8px;
  line-height: 1.5;
}
.feedback {
  white-space: pre-wrap;
  word-break: break-word;
}
.state {
  color: var(--brown, #775c55);
}
.state.tip {
  color: var(--muted, #9c8a82);
}
.state.error {
  color: var(--el-color-danger, #b4575d);
}
.state.thinking {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--mint-dark, #2f6b5a);
}
.spinner {
  width: 14px;
  height: 14px;
  border: 2px solid var(--mint, #d5eae3);
  border-top-color: var(--mint-deep, #3f7c6a);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  flex-shrink: 0;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.panel-foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--border-light, #efe8de);
  background: var(--mint-soft, #eef7f3);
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
</style>
