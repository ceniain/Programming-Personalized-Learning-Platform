<template>
  <div class="generate-page">
    <div class="page-head">
      <h2 class="page-title">智能出题</h2>
    </div>

    <el-card class="gen-card mb">
      <div class="mode-tabs">
        <button
          v-for="m in modeOptions"
          :key="m.value"
          type="button"
          class="mode-tab"
          :class="{ active: form.mode === m.value }"
          @click="switchMode(m.value)"
        >
          <b>{{ m.label }}</b>
          <span>{{ m.desc }}</span>
        </button>
      </div>

      <!-- 按我的要求 -->
      <div v-if="form.mode === 'request'" class="form-block">
        <div class="form-row">
          <div class="field">
            <span class="field-label">课程方向</span>
            <el-select v-model="form.course_id" placeholder="请选择课程方向" class="w-full">
              <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </div>
          <div class="field">
            <span class="field-label">知识点</span>
            <el-select v-model="form.kp_id" filterable placeholder="请选择知识点" class="w-full">
              <el-option v-for="k in currentKps" :key="k.id" :label="`${k.name}（难度 ${k.difficulty}）`" :value="k.id" />
            </el-select>
          </div>
        </div>
      </div>

      <!-- 例题举一反三 -->
      <div v-else-if="form.mode === 'example'" class="form-block">
        <div v-if="!form.base_question_id" class="warn-box">
          尚未指定母题。请前往
          <router-link to="/student/problems">编程题单</router-link>
          或
          <router-link to="/student/courses">知识点学习</router-link>
          页面，点击题目旁的「举一反三」进入。
        </div>
        <div v-else class="base-box" v-loading="loadingBase">
          <div class="base-head">
            <span class="base-tag">母题 #{{ form.base_question_id }}</span>
            <span v-if="form.course_id" class="base-tag">{{ courseName(form.course_id) }}</span>
            <span v-if="baseDetail" class="base-tag">{{ typeLabel(baseDetail.type) }}</span>
            <span v-if="baseDetail?.language" class="base-tag">{{ langLabel(baseDetail.language) }}</span>
          </div>
          <div v-if="baseDetail" class="base-stem">{{ baseDetail.stem }}</div>
          <div v-else class="base-stem muted">母题详情未加载，仍可按所选方向与编号尝试出题。</div>

          <div v-if="!baseDetail" class="form-row base-fallback">
            <div class="field">
              <span class="field-label">母题所属方向</span>
              <el-select v-model="form.course_id" placeholder="请选择课程方向" class="w-full">
                <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
              </el-select>
            </div>
          </div>

          <div class="axes-block">
            <span class="field-label">变式维度（可多选，至少保留同一知识点与核心解法，禁止只改数字）</span>
            <div class="axis-chips">
              <button
                v-for="a in axisOptions"
                :key="a.value"
                type="button"
                class="axis-chip"
                :class="{ active: form.variant_axes.includes(a.value) }"
                @click="toggleAxis(a.value)"
              >
                {{ a.label }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 薄弱点出题 -->
      <div v-else class="form-block">
        <div class="weak-head">
          <b>薄弱知识点推荐</b>
          <span>来自到期复习、错题待攻克与低掌握度知识点</span>
        </div>
        <div v-if="weakKps.length" class="weak-grid">
          <button
            v-for="w in weakKps"
            :key="w.kp_id"
            type="button"
            class="weak-card"
            :class="{ active: form.kp_id === w.kp_id && form.course_id === w.course_id }"
            @click="selectWeak(w)"
          >
            <div class="weak-top">
              <b>{{ w.kp_name }}</b>
              <span class="weak-mastery">{{ w.mastery }}%</span>
            </div>
            <div class="weak-meta">{{ w.course_name }} · {{ w.reason }}</div>
          </button>
        </div>
        <div v-else class="muted-tip">暂无薄弱点推荐，请在下方手动选择方向与知识点。</div>

        <div class="form-row weak-select-row">
          <div class="field">
            <span class="field-label">课程方向</span>
            <el-select v-model="form.course_id" placeholder="请选择课程方向" class="w-full">
              <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </div>
          <div class="field">
            <span class="field-label">知识点</span>
            <el-select v-model="form.kp_id" filterable placeholder="请选择薄弱知识点" class="w-full">
              <el-option v-for="k in currentKps" :key="k.id" :label="`${k.name}（难度 ${k.difficulty}）`" :value="k.id" />
            </el-select>
          </div>
        </div>
      </div>

      <!-- 公共设置 -->
      <div class="form-block common-block">
        <div class="form-row">
          <div class="field">
            <span class="field-label">题型（概念题与编程题同步支持）</span>
            <div class="type-btns">
              <button
                v-for="opt in questionTypeOptions"
                :key="opt.value"
                type="button"
                class="type-btn"
                :class="{ active: form.question_type === opt.value }"
                @click="form.question_type = opt.value"
              >
                {{ opt.label }}
              </button>
            </div>
            <p class="hint">{{ typeHint }}</p>
          </div>
          <div class="field narrow">
            <span class="field-label">难度</span>
            <el-select v-model="form.difficulty" clearable placeholder="跟随知识点" class="w-full">
              <el-option v-for="d in difficultyOptions" :key="d.value" :label="d.label" :value="d.value" />
            </el-select>
          </div>
          <div class="field narrow">
            <span class="field-label">数量</span>
            <el-input-number v-model="form.count" :min="1" :max="3" class="w-full" />
          </div>
        </div>
        <div class="field">
          <span class="field-label">补充要求（选填）</span>
          <el-input
            v-model="form.user_request"
            type="textarea"
            :rows="2"
            maxlength="500"
            show-word-limit
            :placeholder="requestPlaceholder"
          />
        </div>
      </div>

      <div class="submit-bar">
        <el-button type="primary" class="generate-btn" :loading="generating" @click="startGenerate">
          {{ generating ? '出题智能体运行中…' : '开始智能出题' }}
        </el-button>
        <span v-if="blockedReason" class="submit-hint">{{ blockedReason }}</span>
      </div>
    </el-card>

    <!-- 实时过程 -->
    <el-card v-if="traceNodes.length || generating" class="mb trace-card">
      <template #header>
        <div class="card-head">
          <b>智能体执行过程</b>
          <span class="card-sub">
            {{ generating ? '实时更新中' : '本次执行已完成' }} · 生成记录 #{{ currentTraceId ?? '—' }}
          </span>
        </div>
      </template>
      <GenerateTrace :nodes="traceNodes" />
    </el-card>

    <el-card v-if="streamError" class="mb error-card">
      <div class="error-title">出题未完成</div>
      <div class="error-msg">{{ streamError }}</div>
      <p class="muted-tip">失败记录不会进入人工审核队列，也不会写入正式题库。</p>
    </el-card>

    <!-- 本次结果 -->
    <el-card v-if="result" class="mb result-card">
      <template #header>
        <div class="card-head">
          <b>本次生成结果</b>
          <span class="card-sub">
            记录 #{{ result.trace_id ?? '—' }} · 耗时 {{ result.duration_ms }} ms ·
            {{ result.status === 'generated' ? '生成成功' : '生成失败' }}
          </span>
        </div>
      </template>

      <div class="result-summary">
        <span class="summary-item">校验通过 {{ result.lifecycle?.validated ?? 0 }} 道</span>
        <span class="summary-item">自动校验拒绝 {{ result.lifecycle?.rejected ?? 0 }} 道</span>
        <span class="summary-item muted">已入题库 {{ result.lifecycle?.published ?? 0 }} 道</span>
      </div>

      <div v-if="result.status === 'failed'" class="fail-tip">{{ result.message || '本次出题失败，未生成候选题。' }}</div>

      <div v-if="activeCandidates.length" class="cand-list">
        <div v-for="c in activeCandidates" :key="c.candidate_id" class="cand-card">
          <div class="cand-head">
            <b class="cand-title">{{ c.title }}</b>
            <span class="status-badge" :class="statusMeta(c.status).cls">{{ statusMeta(c.status).label }}</span>
          </div>
          <div class="cand-meta">
            <span>{{ c.question_type === 'code' ? '编程题' : '概念题' }}</span>
            <span>难度 {{ c.difficulty }}</span>
            <span v-if="c.language">{{ langLabel(c.language) }}</span>
            <span>候选 #{{ c.candidate_id }} · v{{ c.version || 1 }}</span>
          </div>
          <p class="cand-desc">{{ candidateDesc(c) }}</p>
          <div v-if="canViewCandidate(c) || (c.status === 'published' && c.question_id)" class="cand-actions">
            <el-button v-if="canViewCandidate(c)" size="small" @click="openPreview(c)">查看题目</el-button>
            <el-button v-if="c.status === 'published' && c.question_id" type="primary" size="small" @click="goAnswer(c)">去作答</el-button>
          </div>
        </div>
      </div>
      <el-empty
        v-else-if="result.rejected?.length"
        description="本次没有通过自动校验的候选题"
        :image-size="56"
      />
      <el-empty v-else description="本次未产生候选题" :image-size="56" />

      <div v-if="result.rejected?.length" class="reject-box">
        <div class="reject-title">自动校验拒绝的候选（不进入人工审核，也不会进入题库）</div>
        <div v-for="(r, i) in result.rejected" :key="i" class="reject-item">
          <b>{{ r.title }}</b>
          <ul>
            <li v-for="(reason, j) in r.reasons" :key="j">{{ reason }}</li>
          </ul>
        </div>
      </div>
    </el-card>

    <!-- 最近出题记录 -->
    <el-card class="history-card">
      <template #header>
        <div class="card-head">
          <b>最近出题记录</b>
          <div class="head-actions">
            <span class="card-sub">仅展示自己的生成记录，可回看过程与结果溯源</span>
            <el-button link size="small" :loading="loadingHistory" @click="loadHistory">刷新</el-button>
          </div>
        </div>
      </template>

      <div v-if="loadingHistory && !history.length" class="muted-tip">加载中…</div>
      <el-empty v-else-if="!history.length" description="还没有出题记录，完成一次智能出题后可在这里回看" :image-size="60" />
      <div v-else class="history-list">
        <div
          v-for="h in history"
          :key="h.id"
          class="history-item"
          :class="{ active: historyDetail?.id === h.id }"
        >
          <div class="history-main">
            <span class="history-id">#{{ h.id }}</span>
            <span class="history-mode">{{ modeLabel(h.mode) }}</span>
            <span class="status-badge small" :class="h.status === 'generated' ? 'st-ok' : 'st-bad'">
              {{ h.status === 'generated' ? '生成完成' : '生成失败' }}
            </span>
            <span class="history-counts">{{ summaryCounts(h) }}</span>
            <span class="history-time">{{ h.created_at || '' }}</span>
            <span v-if="h.duration_ms" class="history-dur">{{ h.duration_ms }} ms</span>
          </div>
          <el-button link size="small" class="history-btn" @click="toggleHistory(h.id)">
            {{ historyDetail?.id === h.id ? '收起回看' : '回看过程与结果' }}
          </el-button>
        </div>

        <div v-if="historyDetail" class="history-detail">
          <div class="detail-head">
            <b>生成记录 #{{ historyDetail.id }} 回看</b>
            <span>{{ historyDetail.created_at }} · {{ historyDetail.status === 'generated' ? '生成完成' : '生成失败' }}</span>
          </div>
          <div v-if="historyLoading" class="muted-tip">加载中…</div>
          <template v-else>
            <GenerateTrace :nodes="historyDetail.trace || []" />
            <div v-if="historyDetail.candidates?.length" class="cand-list">
              <div v-for="c in historyDetail.candidates" :key="c.candidate_id" class="cand-card">
                <div class="cand-head">
                  <b class="cand-title">{{ c.title }}</b>
                  <span class="status-badge" :class="statusMeta(c.status).cls">{{ statusMeta(c.status).label }}</span>
                </div>
                <div class="cand-meta">
                  <span>{{ c.question_type === 'code' ? '编程题' : '概念题' }}</span>
                  <span>难度 {{ c.difficulty }}</span>
                  <span v-if="c.language">{{ langLabel(c.language) }}</span>
                  <span>候选 #{{ c.candidate_id }} · v{{ c.version || 1 }}</span>
                  <span v-if="c.updated_at">更新于 {{ c.updated_at }}</span>
                </div>
                <p class="cand-desc">{{ candidateDesc(c) }}</p>
                <div v-if="canViewCandidate(c) || (c.status === 'published' && c.question_id)" class="cand-actions">
                  <el-button v-if="canViewCandidate(c)" size="small" @click="openPreview(c)">查看题目</el-button>
                  <el-button v-if="c.status === 'published' && c.question_id" type="primary" size="small" @click="goAnswer(c)">去作答</el-button>
                </div>
              </div>
            </div>
            <div v-else class="muted-tip">该记录没有候选题目。</div>
            <div v-if="historyDetail.question_ids?.length" class="published-ids">
              已发布题目 ID：{{ historyDetail.question_ids.join('、') }}
            </div>
          </template>
        </div>
      </div>
    </el-card>

    <el-dialog v-model="previewVisible" :title="previewCandidate?.title || '题目预览'" width="680px" append-to-body>
      <div v-if="previewCandidate?.payload_preview" class="preview-body">
        <div class="preview-meta">
          <span>{{ previewCandidate.question_type === 'code' ? '编程题' : '概念题' }}</span>
          <span>难度 {{ previewCandidate.difficulty }}</span>
          <span v-if="previewCandidate.language">{{ langLabel(previewCandidate.language) }}</span>
          <span>候选 #{{ previewCandidate.candidate_id }} · v{{ previewCandidate.version || 1 }}</span>
        </div>
        <p class="preview-stem">{{ previewCandidate.payload_preview.stem }}</p>
        <template v-if="previewCandidate.question_type === 'code'">
          <div class="preview-sub">预置代码</div>
          <pre class="preview-code">{{ previewCandidate.payload_preview.starter_code || '（无预置代码）' }}</pre>
        </template>
        <div v-else class="preview-options">
          <div v-for="(opt, idx) in previewCandidate.payload_preview.options || []" :key="idx" class="preview-option">
            <b>{{ String.fromCharCode(65 + idx) }}.</b>
            <span>{{ opt }}</span>
          </div>
        </div>
        <p class="preview-note">该题已通过自动校验，可直接查看；是否加入正式题库由管理员审核决定。</p>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import GenerateTrace from '../../components/GenerateTrace.vue'
import {
  generateQuestionsStream,
  getGenerateContext,
  getGenerateTrace,
  getQuestionDetail,
  listGenerateTraces,
  type GenerateCandidate,
  type GenerateContext,
  type GenerateNodeEvent,
  type GenerateRequestPayload,
  type GenerateResultEvent,
  type GenerateTraceDetail,
  type GenerateTraceSummary,
  type QuestionDetail,
  type WeakKpRecommendation,
} from '../../api/student'

type Mode = 'request' | 'example' | 'weak'
type QType = 'quiz' | 'code'

const route = useRoute()
const router = useRouter()

const context = ref<GenerateContext | null>(null)
const loadingContext = ref(true)
const loadingBase = ref(false)
const baseDetail = ref<QuestionDetail | null>(null)

const form = reactive<{
  mode: Mode
  course_id: number | null
  kp_id: number | null
  question_type: QType
  difficulty: number | null
  count: number
  user_request: string
  base_question_id: number | null
  variant_axes: string[]
}>({
  mode: 'request',
  course_id: null,
  kp_id: null,
  question_type: 'quiz',
  difficulty: null,
  count: 1,
  user_request: '',
  base_question_id: null,
  variant_axes: [],
})

const generating = ref(false)
const traceNodes = ref<GenerateNodeEvent[]>([])
const currentTraceId = ref<number | null>(null)
const result = ref<GenerateResultEvent | null>(null)
const streamError = ref('')

const history = ref<GenerateTraceSummary[]>([])
const loadingHistory = ref(false)
const historyDetail = ref<GenerateTraceDetail | null>(null)
const historyLoading = ref(false)
const previewVisible = ref(false)
const previewCandidate = ref<GenerateCandidate | null>(null)

const modeOptions = [
  { value: 'request' as Mode, label: '按我的要求出题', desc: '指定方向、知识点、题型与难度' },
  { value: 'example' as Mode, label: '例题举一反三', desc: '基于母题做非简单改数的变式' },
  { value: 'weak' as Mode, label: '薄弱点出题', desc: '针对错题与低掌握度知识点' },
]

const axisOptions = [
  { value: 'data', label: '更换数据与边界条件' },
  { value: 'scenario', label: '更换应用场景/表述' },
  { value: 'reverse', label: '反向设问' },
  { value: 'harder', label: '提高难度' },
  { value: 'easier', label: '降低难度' },
]

const difficultyOptions = [
  { value: 1, label: '1 · 入门' },
  { value: 2, label: '2 · 简单' },
  { value: 3, label: '3 · 中等' },
  { value: 4, label: '4 · 较难' },
  { value: 5, label: '5 · 困难' },
]

const courses = computed(() => context.value?.courses || [])
const weakKps = computed(() => context.value?.weak_kps || [])
const selectedCourse = computed(() => courses.value.find((c) => c.id === form.course_id) || null)
const currentKps = computed(() => selectedCourse.value?.kps || [])

const questionTypeOptions = computed(() => {
  const types = selectedCourse.value?.question_types || ['quiz']
  const labels = context.value?.question_type_labels || { quiz: '概念题', code: '编程题' }
  return types.map((t) => ({ value: t as QType, label: labels[t] || t }))
})

const typeHint = computed(() => {
  if (!selectedCourse.value) return '请先选择课程方向，题型与语言将按方向自动适配。'
  if (form.question_type === 'code') {
    const lang = selectedCourse.value.language || 'c'
    return `编程题将按该方向适配 ${langLabel(lang)}，参考解会在沙箱中运行测试用例（含边界用例）校验。`
  }
  if (selectedCourse.value.question_types.length === 1) {
    return '该方向仅支持概念题，不涉及代码沙箱执行。'
  }
  return '概念题由质量门禁校验结构、知识点、查重、RAG 依据与 Guardian 一致性。'
})

const requestPlaceholder = computed(() => {
  if (form.mode === 'example') return '例如：重点考察边界条件，换一个生活化场景'
  if (form.mode === 'weak') return '例如：多考察易错点，解析写得更详细'
  return '例如：结合期末常考题型，题干简洁一些'
})

const activeCandidates = computed(() => (result.value?.candidates || []).filter((c) => c.status !== 'rejected'))

const blockedReason = computed(() => {
  if (loadingContext.value) return '正在加载出题配置…'
  if (!context.value) return '出题配置加载失败，请刷新页面重试'
  if (!form.course_id) return '请选择课程方向'
  if (form.mode === 'request' && !form.kp_id) return '请选择要出题的知识点'
  if (form.mode === 'example' && !form.base_question_id) {
    return '请从题目列表或知识点页面点击「举一反三」选择母题'
  }
  if (form.mode === 'weak' && !form.kp_id) return '请选择一个薄弱知识点，或手动选择知识点'
  if (!questionTypeOptions.value.some((o) => o.value === form.question_type)) {
    return '当前方向不支持所选题型'
  }
  return ''
})

watch(
  () => form.course_id,
  (id) => {
    const course = courses.value.find((c) => c.id === id)
    if (!course) return
    if (!course.question_types.includes(form.question_type)) {
      form.question_type = (course.question_types[0] as QType) || 'quiz'
    }
    if (form.kp_id && !course.kps.some((k) => k.id === form.kp_id)) {
      form.kp_id = null
    }
  },
)

function toId(v: unknown): number | null {
  const raw = Array.isArray(v) ? v[0] : v
  if (raw === undefined || raw === null || raw === '') return null
  const n = Number(raw)
  return Number.isFinite(n) && n > 0 ? n : null
}

function langLabel(lang?: string | null) {
  if (!lang) return ''
  const map: Record<string, string> = { python: 'Python', c: 'C', cpp: 'C++', java: 'Java' }
  return map[lang] || lang.toUpperCase()
}

function typeLabel(type?: string | null) {
  if (!type) return ''
  if (type === 'code') return '编程题'
  if (type === 'quiz' || type === 'concept') return '概念题'
  return type
}

function modeLabel(mode?: string) {
  return { request: '按我的要求', example: '例题举一反三', weak: '薄弱点出题' }[mode || ''] || mode || ''
}

function courseName(id: number | null) {
  return courses.value.find((c) => c.id === id)?.name || '未选方向'
}

function switchMode(mode: Mode) {
  if (form.mode === mode) return
  form.mode = mode
  streamError.value = ''
  result.value = null
  traceNodes.value = []
  currentTraceId.value = null
}

function toggleAxis(axis: string) {
  const idx = form.variant_axes.indexOf(axis)
  if (idx >= 0) form.variant_axes.splice(idx, 1)
  else form.variant_axes.push(axis)
}

function selectWeak(w: WeakKpRecommendation) {
  form.course_id = w.course_id
  form.kp_id = w.kp_id
}

function statusMeta(status: string) {
  const map: Record<string, { label: string; cls: string; desc: string }> = {
    generated: {
      label: '生成成功',
      cls: 'st-generated',
      desc: '候选题已生成，尚未完成全部自动校验。',
    },
    validated: {
      label: '校验通过 · 待审核入题库',
      cls: 'st-wait',
      desc: '已通过结构、知识点、查重、RAG 依据与沙箱等自动门禁，可直接查看题目内容；是否加入正式题库由管理员审核决定。',
    },
    approved: {
      label: '审核通过 · 待发布',
      cls: 'st-approved',
      desc: '管理员已审核通过，发布后进入正式题库；当前可直接查看题目内容。',
    },
    published: {
      label: '已发布',
      cls: 'st-published',
      desc: '已写入正式题库并开放给学生作答。',
    },
    rejected: {
      label: '自动校验拒绝',
      cls: 'st-rejected',
      desc: '未通过自动质量门禁，不会进入人工审核，也不会进入正式题库。',
    },
    review_rejected: {
      label: '人工审核拒绝',
      cls: 'st-rejected',
      desc: '管理员审核未通过，不会加入正式题库。',
    },
  }
  return map[status] || { label: status, cls: 'st-generated', desc: '' }
}

function canViewCandidate(c: GenerateCandidate) {
  return ['validated', 'approved', 'published'].includes(c.status) && !!c.payload_preview?.stem
}

function openPreview(c: GenerateCandidate) {
  previewCandidate.value = c
  previewVisible.value = true
}

function candidateDesc(c: GenerateCandidate) {
  if (c.status === 'review_rejected' && c.review?.reason) {
    return `人工审核拒绝原因：${c.review.reason}`
  }
  if (c.status === 'approved' && c.review?.comment) {
    return `${statusMeta(c.status).desc} 审核备注：${c.review.comment}`
  }
  return statusMeta(c.status).desc
}

function summaryCounts(h: GenerateTraceSummary) {
  const sc = h.status_counts || {}
  const parts: string[] = []
  if (sc.published) parts.push(`已入题库 ${sc.published}`)
  if (sc.approved) parts.push(`审核通过待发布 ${sc.approved}`)
  if (sc.validated) parts.push(`校验通过待审核入题库 ${sc.validated}`)
  if (sc.rejected) parts.push(`自动拒绝 ${sc.rejected}`)
  if (sc.review_rejected) parts.push(`审核拒绝 ${sc.review_rejected}`)
  if (sc.generated) parts.push(`生成成功待校验 ${sc.generated}`)
  return parts.length ? parts.join(' · ') : '暂无候选'
}

async function loadContext() {
  loadingContext.value = true
  try {
    context.value = await getGenerateContext()
  } catch (e: any) {
    ElMessage.error(e?.message || '出题配置加载失败')
  } finally {
    loadingContext.value = false
  }
}

async function loadHistory() {
  loadingHistory.value = true
  try {
    history.value = await listGenerateTraces()
  } catch {
    // 历史记录加载失败不阻塞出题
  } finally {
    loadingHistory.value = false
  }
}

async function loadBaseQuestion(id: number) {
  loadingBase.value = true
  try {
    const detail = await getQuestionDetail(id)
    baseDetail.value = detail
    if (detail.course_id) form.course_id = detail.course_id
    if (detail.kp_id) form.kp_id = detail.kp_id
    if (detail.type === 'code') form.question_type = 'code'
    else form.question_type = 'quiz'
    if (detail.difficulty && detail.difficulty >= 1 && detail.difficulty <= 5) {
      form.difficulty = detail.difficulty
    }
  } catch {
    baseDetail.value = null
  } finally {
    loadingBase.value = false
  }
}

async function applyRoutePrefill() {
  const q = route.query
  const rawMode = typeof q.mode === 'string' ? q.mode : ''
  form.mode = (['request', 'example', 'weak'].includes(rawMode) ? rawMode : 'request') as Mode
  form.course_id = toId(q.course_id)
  form.kp_id = toId(q.kp_id)
  form.base_question_id = toId(q.base_question_id)

  if (form.mode === 'example' && form.base_question_id) {
    await loadBaseQuestion(form.base_question_id)
  }

  // 薄弱点模式优先使用推荐列表自动带入方向与知识点，避免默认方向覆盖推荐
  if (form.mode === 'weak' && !form.kp_id) {
    const pool = form.course_id
      ? weakKps.value.filter((w) => w.course_id === form.course_id)
      : weakKps.value
    const pick = pool[0] || (form.course_id ? null : weakKps.value[0])
    if (pick) {
      form.course_id = pick.course_id
      form.kp_id = pick.kp_id
    }
  }

  if (!form.course_id && courses.value.length) {
    form.course_id = courses.value[0].id
  }
  const course = courses.value.find((c) => c.id === form.course_id)
  if (course) {
    if (form.kp_id && !course.kps.some((k) => k.id === form.kp_id)) form.kp_id = null
    if (!course.question_types.includes(form.question_type)) {
      form.question_type = (course.question_types[0] as QType) || 'quiz'
    }
  }
}

function buildPayload(): GenerateRequestPayload {
  const payload: GenerateRequestPayload = {
    mode: form.mode,
    course_id: form.course_id as number,
    kp_id: form.kp_id ?? null,
    question_type: form.question_type,
    difficulty: typeof form.difficulty === 'number' ? form.difficulty : null,
    count: form.count,
    user_request: form.user_request.trim() || null,
  }
  if (form.mode === 'example') {
    payload.base_question_id = form.base_question_id
    payload.variant_axes = [...form.variant_axes]
  }
  if (form.mode === 'weak' && form.kp_id) {
    payload.weak_kp_ids = [form.kp_id]
  }
  return payload
}

async function startGenerate() {
  if (generating.value) return
  if (blockedReason.value) {
    ElMessage.warning(blockedReason.value)
    return
  }
  const payload = buildPayload()
  generating.value = true
  traceNodes.value = []
  result.value = null
  streamError.value = ''
  currentTraceId.value = null
  try {
    await generateQuestionsStream(payload, {
      onTraceStart(data) {
        currentTraceId.value = data.trace_id
      },
      onNode(event) {
        traceNodes.value = [...traceNodes.value, event]
      },
      onResult(res) {
        result.value = res
        currentTraceId.value = res.trace_id
        if (res.trace?.length) traceNodes.value = res.trace
      },
      onError(err) {
        streamError.value = err.message || '出题失败，请稍后重试'
        if (err.trace_id) currentTraceId.value = err.trace_id
      },
    })
  } catch (e: any) {
    streamError.value = e?.message || '出题请求失败'
  } finally {
    generating.value = false
    await loadHistory()
  }
}

async function toggleHistory(id: number) {
  if (historyDetail.value?.id === id) {
    historyDetail.value = null
    return
  }
  historyLoading.value = true
  try {
    historyDetail.value = await getGenerateTrace(id)
  } catch (e: any) {
    ElMessage.error(e?.message || '生成记录加载失败')
    historyDetail.value = null
  } finally {
    historyLoading.value = false
  }
}

function goAnswer(c: GenerateCandidate) {
  if (!c.question_id) return
  if (c.question_type === 'code') {
    router.push({ path: '/student/code', query: { question_id: String(c.question_id) } })
  } else {
    const kp = courses.value.flatMap((x) => x.kps).find((k) => k.id === c.kp_id)
    router.push({
      path: `/student/learn/${c.kp_id || 0}`,
      query: c.kp_id ? { kp_id: String(c.kp_id), ...(kp ? { name: kp.name } : {}) } : {},
    })
  }
}

onMounted(async () => {
  await Promise.all([loadContext(), loadHistory()])
  await applyRoutePrefill()
})
</script>

<style scoped>
.generate-page {
  display: flex;
  flex-direction: column;
  max-width: 1040px;
}
.page-head {
  margin-bottom: 16px;
}
.page-head .page-title {
  margin: 0;
}
.mb {
  margin-bottom: 16px;
}
.w-full {
  width: 100%;
}
.muted {
  color: var(--muted, #9c8a82);
  font-size: 12px;
}
.muted-tip {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  line-height: 1.7;
}

.mode-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 16px;
}
.mode-tab {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 10px 12px;
  text-align: left;
  cursor: pointer;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
  transition: border-color 0.18s ease, background 0.18s ease;
}
.mode-tab b {
  font-size: 14px;
  color: var(--ink, #4a3b36);
}
.mode-tab span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.mode-tab:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.mode-tab.active {
  background: var(--mint-soft, #eef7f3);
  border-color: var(--mint-deep, #3f7c6a);
  box-shadow: inset 3px 0 0 var(--mint-deep, #3f7c6a);
}
.mode-tab.active b {
  color: var(--mint-dark, #2f6b5a);
}

.form-block {
  padding: 14px 0;
  border-top: 1px solid var(--border-light, #efe8de);
}
.form-block:first-of-type {
  border-top: 0;
  padding-top: 0;
}
.form-row {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}
.field {
  flex: 1;
  min-width: 220px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.field.narrow {
  flex: 0 0 140px;
  min-width: 140px;
}
.field-label {
  font-size: 12px;
  color: var(--brown, #775c55);
}
.hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--muted, #9c8a82);
}

.type-btns {
  display: flex;
  gap: 8px;
}
.type-btn {
  flex: 1;
  padding: 7px 10px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  cursor: pointer;
  transition: all 0.18s ease;
}
.type-btn:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.type-btn.active {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
  font-weight: 600;
}

.warn-box {
  padding: 12px 14px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px dashed var(--border, #e6ddd0);
  border-radius: 4px;
}
.warn-box a {
  color: var(--mint-deep, #3f7c6a);
  text-decoration: underline;
}
.base-box {
  padding: 12px 14px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.base-head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.base-tag {
  padding: 1px 8px;
  font-size: 12px;
  color: var(--brown, #775c55);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
}
.base-stem {
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 150px;
  overflow: auto;
}
.base-fallback {
  margin-top: 10px;
}
.axes-block {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.axis-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.axis-chip {
  padding: 4px 12px;
  font-size: 12px;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  cursor: pointer;
  transition: all 0.18s ease;
}
.axis-chip:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.axis-chip.active {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
}

.weak-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 10px;
}
.weak-head b {
  font-size: 14px;
  color: var(--ink, #4a3b36);
}
.weak-head span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.weak-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}
.weak-card {
  padding: 10px 12px;
  text-align: left;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.18s ease;
}
.weak-card:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.weak-card.active {
  background: var(--mint-soft, #eef7f3);
  border-color: var(--mint-deep, #3f7c6a);
}
.weak-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}
.weak-top b {
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.weak-mastery {
  font-size: 12px;
  font-weight: 600;
  color: var(--rose, #8c4a50);
}
.weak-meta {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.weak-select-row {
  margin-top: 14px;
}

.common-block {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.submit-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding-top: 14px;
  border-top: 1px solid var(--border-light, #efe8de);
}
.generate-btn {
  min-width: 140px;
}
.submit-hint {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  line-height: 1.6;
}

.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.card-head b {
  font-size: 14px;
  color: var(--ink, #4a3b36);
}
.card-sub {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.head-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.trace-card :deep(.el-card__body) {
  padding-top: 12px;
}

.error-card {
  border-left: 4px solid var(--rose, #8c4a50);
  background: var(--pink-soft, #fff5f5);
}
.error-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--rose, #8c4a50);
  margin-bottom: 4px;
}
.error-msg {
  font-size: 13px;
  color: var(--ink, #4a3b36);
  word-break: break-word;
  margin-bottom: 6px;
}

.result-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-bottom: 12px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.summary-item.muted {
  color: var(--muted, #9c8a82);
}
.fail-tip {
  margin-bottom: 12px;
  padding: 8px 12px;
  font-size: 13px;
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border-radius: 2px;
}

.cand-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cand-card {
  padding: 12px 14px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
}
.cand-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.cand-title {
  font-size: 14px;
  line-height: 1.6;
  color: var(--ink, #4a3b36);
  word-break: break-word;
}
.status-badge {
  flex-shrink: 0;
  padding: 1px 8px;
  font-size: 12px;
  line-height: 1.7;
  border-radius: 2px;
  border: 1px solid transparent;
}
.status-badge.small {
  font-size: 11px;
  padding: 0 6px;
}
.st-ok,
.st-published {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
}
.st-bad,
.st-rejected {
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border-color: var(--rose, #8c4a50);
}
.st-wait {
  color: #8a5a22;
  background: #fbf3e6;
  border-color: #d8b47f;
}
.st-approved {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border-color: var(--border, #e6ddd0);
}
.st-generated {
  color: var(--muted, #9c8a82);
  background: var(--cream, #f8f4e9);
  border-color: var(--border-light, #efe8de);
}
.cand-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.cand-desc {
  margin: 8px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}
.cand-actions {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.cand-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.preview-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.preview-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.preview-stem {
  margin: 0;
  font-size: 14px;
  line-height: 1.85;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}
.preview-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.preview-code {
  margin: 0;
  padding: 10px 12px;
  max-height: 260px;
  overflow: auto;
  font-family: Consolas, Monaco, 'Courier New', monospace;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
  white-space: pre;
}
.preview-options {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.preview-option {
  display: flex;
  gap: 8px;
  padding: 8px 10px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.preview-option b {
  flex-shrink: 0;
  color: var(--mint-dark, #2f6b5a);
}
.preview-note {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

.reject-box {
  margin-top: 14px;
  padding: 10px 12px;
  background: var(--pink-soft, #fff5f5);
  border: 1px solid var(--pink, #fdd3d5);
  border-radius: 4px;
}
.reject-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--rose, #8c4a50);
  margin-bottom: 6px;
}
.reject-item + .reject-item {
  margin-top: 8px;
}
.reject-item b {
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.reject-item ul {
  margin: 4px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.history-item {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 12px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.history-item.active {
  border-color: var(--mint-deep, #3f7c6a);
  background: var(--mint-soft, #eef7f3);
}
.history-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.history-id {
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.history-mode {
  color: var(--ink, #4a3b36);
}
.history-counts {
  color: var(--brown, #775c55);
}
.history-time,
.history-dur {
  color: var(--muted, #9c8a82);
}
.history-btn {
  flex-shrink: 0;
}
.history-detail {
  padding: 12px 14px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
}
.detail-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}
.detail-head b {
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.detail-head span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.history-detail .cand-list {
  margin-top: 12px;
}
.published-ids {
  margin-top: 10px;
  font-size: 12px;
  color: var(--mint-dark, #2f6b5a);
}

@media (max-width: 720px) {
  .mode-tabs {
    grid-template-columns: 1fr;
  }
  .field.narrow {
    flex: 1 1 140px;
  }
}
</style>
