<template>
  <div class="review-page">
    <div class="page-head">
      <h2 class="page-title">出题审核</h2>
      <p class="page-sub">
        智能出题自动校验通过的候选题进入待审核队列。人工审核通过后还需执行发布，发布才会写入正式题库并对学生可见。
      </p>
    </div>

    <el-card class="list-card">
      <template #header>
        <div class="head-row">
          <div class="head-title">
            <b>候选题审核队列</b>
            <span class="head-sub">共 {{ list.length }} 条</span>
          </div>
          <el-button size="small" :loading="loading" @click="loadList">刷新</el-button>
        </div>
      </template>

      <div class="filter-row">
        <div class="filter-tabs">
          <button
            v-for="opt in statusOptions"
            :key="opt.value"
            type="button"
            class="filter-tab"
            :class="{ active: filterStatus === opt.value }"
            @click="setFilter(opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>
        <el-select
          v-model="filterCourseId"
          clearable
          placeholder="全部方向"
          size="small"
          class="course-filter"
          @change="loadList"
        >
          <el-option v-for="c in courseOptions" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
      </div>

      <el-table :data="list" v-loading="loading" style="width: 100%" empty-text="当前筛选下暂无候选题">
        <el-table-column prop="id" label="ID" width="64" />
        <el-table-column label="候选题" min-width="240">
          <template #default="{ row }">
            <div class="cell-title">{{ row.title }}</div>
            <div class="cell-tags">
              <span class="mini-tag">{{ typeText(row) }}</span>
              <span v-if="row.status === 'published' && row.question_id" class="mini-tag strong">
                正式题 #{{ row.question_id }}
              </span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="方向 / 知识点" min-width="160">
          <template #default="{ row }">
            <div class="cell-strong">{{ row.course_name || '—' }}</div>
            <div class="cell-sub">{{ row.kp_name || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="difficulty" label="难度" width="64" />
        <el-table-column label="版本" width="64">
          <template #default="{ row }">v{{ row.version || 1 }}</template>
        </el-table-column>
        <el-table-column label="状态" width="170">
          <template #default="{ row }">
            <span class="status-badge" :class="statusMeta(row.status).cls">{{ statusMeta(row.status).label }}</span>
          </template>
        </el-table-column>
        <el-table-column label="生成时间" width="150">
          <template #default="{ row }">{{ row.created_at || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="104" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.status === 'validated'" size="small" type="primary" plain @click="openDetail(row.id)">
              审核
            </el-button>
            <el-button v-else size="small" @click="openDetail(row.id)">查看详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog
      v-model="detailVisible"
      :title="`候选题目详情${detail ? ' #' + detail.id : ''}`"
      width="880px"
      top="5vh"
      class="review-dialog"
    >
      <div v-loading="detailLoading" class="dialog-body">
        <div v-if="!detail && !detailLoading" class="empty-tip">候选详情加载失败，请关闭后重试。</div>
        <template v-if="detail">
          <div class="detail-top">
            <h3>{{ detail.title }}</h3>
            <span class="status-badge" :class="statusMeta(detail.status).cls">
              {{ statusMeta(detail.status).label }}
            </span>
          </div>
          <p class="state-desc">{{ statusMeta(detail.status).desc }}</p>

          <div class="meta-grid">
            <div><span>候选 ID</span>#{{ detail.id }}</div>
            <div><span>生成记录</span>#{{ detail.generation_id }}</div>
            <div><span>课程方向</span>{{ detail.course_name || '—' }}</div>
            <div><span>知识点</span>{{ detail.kp_name || '—' }}</div>
            <div><span>题型 / 语言</span>{{ typeText(detail) }}</div>
            <div><span>难度</span>{{ detail.difficulty ?? '—' }}</div>
            <div><span>版本</span>v{{ detail.version || 1 }}</div>
            <div><span>关联正式题</span>{{ detail.question_id ? `#${detail.question_id}` : '未发布' }}</div>
            <div><span>生成时间</span>{{ detail.created_at || '—' }}</div>
            <div><span>发布时间</span>{{ detail.published_at || '—' }}</div>
          </div>

          <div v-if="reviewInfo" class="review-record">
            <div class="review-record-head">
              <b>{{ reviewInfo.decision }}</b>
              <span>{{ reviewInfo.reviewer }}{{ reviewInfo.time ? ' · ' + reviewInfo.time : '' }}</span>
            </div>
            <div v-if="reviewInfo.body" class="review-record-body">{{ reviewInfo.body }}</div>
          </div>

          <section class="sec">
            <h4>题目内容</h4>
            <template v-if="detail.payload">
              <div class="payload-tags">
                <span class="mini-tag">{{ typeText(detail) }}</span>
                <span class="mini-tag">难度 {{ detail.difficulty ?? '—' }}</span>
                <span v-if="detail.language" class="mini-tag">{{ langLabel(detail.language) }}</span>
              </div>
              <div class="payload-stem">{{ detail.payload.stem || '（缺少题干）' }}</div>

              <template v-if="detail.question_type === 'code'">
                <div class="code-label">预置代码 starter_code</div>
                <pre class="code-block">{{ detail.payload.starter_code || '（空）' }}</pre>
                <div class="code-label">参考解 reference_code</div>
                <pre class="code-block">{{ detail.payload.reference_code || '（空）' }}</pre>
                <div class="code-label">测试用例（{{ testCases.length }} 条）</div>
                <div class="tc-list">
                  <div v-for="(tc, idx) in testCases" :key="idx" class="tc-row">
                    <span class="tc-idx">用例 {{ idx + 1 }}</span>
                    <div class="tc-body">
                      <div class="tc-line">{{ tc.line }}</div>
                      <div class="tc-exp">期望：{{ tc.expectedText }}</div>
                    </div>
                  </div>
                  <div v-if="!testCases.length" class="mini-muted">未解析到测试用例</div>
                </div>
              </template>

              <template v-else>
                <div class="option-list">
                  <div
                    v-for="o in optionRows"
                    :key="o.letter"
                    class="option-row"
                    :class="{ correct: o.correct }"
                  >
                    <span class="opt-letter">{{ o.letter }}</span>
                    <span class="opt-text">{{ o.text }}</span>
                    <span v-if="o.correct" class="opt-mark">正确答案</span>
                  </div>
                </div>
                <div v-if="!optionRows.length" class="mini-muted">未解析到选项</div>
                <div class="kv-line"><span>答案</span>{{ detail.payload.answer || '—' }}</div>
              </template>

              <div v-if="detail.payload.explanation" class="explain-box">
                <span class="k">答案解析</span>{{ detail.payload.explanation }}
              </div>
            </template>
            <div v-else class="mini-muted">该候选缺少题目内容快照。</div>
          </section>

          <section class="sec">
            <h4>自动校验报告</h4>
            <div v-if="validationChecks.length" class="check-list">
              <div v-for="c in validationChecks" :key="c.key" class="check-item">
                <span class="check-mark" :class="c.passed ? 'ok' : 'bad'">{{ c.passed ? '通过' : '未通过' }}</span>
                <span class="check-label">{{ c.label }}</span>
                <span v-if="c.reason" class="check-reason">{{ c.reason }}</span>
              </div>
            </div>
            <div v-else class="mini-muted">暂无自动校验明细。</div>
            <div v-if="validationReasons.length" class="reason-box">
              <div class="reason-title">拒绝原因</div>
              <ul>
                <li v-for="(r, i) in validationReasons" :key="i">{{ r }}</li>
              </ul>
            </div>
          </section>

          <section class="sec">
            <h4>RAG 引用依据</h4>
            <template v-if="ragData.citations.length">
              <div class="rag-meta">
                <span v-if="ragData.query">检索查询：{{ ragData.query }}</span>
                <span>最高相似度：{{ ragData.maxSimilarity }}</span>
              </div>
              <div class="citation-list">
                <div v-for="(c, i) in ragData.citations" :key="i" class="citation-card">
                  <div class="citation-head">
                    <b>{{ c.source || `片段 ${i + 1}` }}</b>
                    <span v-if="c.similarity !== undefined && c.similarity !== null">相似度 {{ c.similarity }}</span>
                    <span v-if="c.score !== undefined && c.score !== null">混合分 {{ c.score }}</span>
                  </div>
                  <div class="citation-text">{{ c.content }}</div>
                </div>
              </div>
            </template>
            <div v-else class="mini-muted">该生成记录未包含 RAG 引用片段。</div>
          </section>

          <section class="sec">
            <h4>智能体生成过程</h4>
            <div v-if="detail.generation" class="gen-meta">
              生成记录 #{{ detail.generation.id }} · {{ detail.generation.status }} ·
              {{ detail.generation.created_at || '' }}
              <template v-if="detail.generation.duration_ms"> · {{ detail.generation.duration_ms }} ms</template>
            </div>
            <GenerateTrace v-if="detailTrace.length" :nodes="detailTrace" />
            <div v-else class="mini-muted">暂无生成过程记录。</div>
          </section>

          <section class="sec">
            <h4>版本链</h4>
            <div v-if="versionChain.length" class="chain-list">
              <div
                v-for="v in versionChain"
                :key="v.id"
                class="chain-item"
                :class="{ current: v.is_current }"
              >
                <div class="chain-main">
                  <span class="chain-version">v{{ v.version }}</span>
                  <span class="status-badge small" :class="statusMeta(v.status).cls">{{ statusMeta(v.status).label }}</span>
                  <span v-if="v.is_current" class="mini-tag strong">当前查看</span>
                  <span class="chain-sub">候选 #{{ v.id }}</span>
                  <span v-if="v.question_id" class="chain-sub">正式题 #{{ v.question_id }}</span>
                  <span class="chain-sub">创建 {{ v.created_at || '—' }}</span>
                  <span v-if="v.published_at" class="chain-sub">发布 {{ v.published_at }}</span>
                </div>
                <div v-if="chainReviewText(v.review)" class="chain-review">{{ chainReviewText(v.review) }}</div>
              </div>
            </div>
            <div v-else class="mini-muted">暂无版本记录。</div>
          </section>
        </template>
      </div>

      <template #footer>
        <div class="dialog-footer">
          <el-button @click="detailVisible = false">关闭</el-button>
          <template v-if="detail">
            <el-button
              v-if="detail.status === 'validated'"
              type="danger"
              plain
              :loading="acting"
              @click="onReject"
            >
              审核拒绝
            </el-button>
            <el-button
              v-if="detail.status === 'validated'"
              type="primary"
              :loading="acting"
              @click="onApprove"
            >
              审核通过
            </el-button>
            <el-button
              v-if="detail.status === 'approved'"
              type="primary"
              :loading="acting"
              @click="onPublish"
            >
              发布到正式题库
            </el-button>
          </template>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import GenerateTrace from '../../components/GenerateTrace.vue'
import {
  approveQuestionCandidate,
  getQuestionCandidate,
  listAdminCourses,
  listQuestionCandidates,
  publishQuestionCandidate,
  rejectQuestionCandidate,
  type AdminCandidate,
  type AdminCandidateDetail,
  type AdminCourse,
} from '../../api/admin'

const route = useRoute()

const statusOptions = [
  { value: 'validated', label: '待人工审核' },
  { value: 'approved', label: '审核通过待发布' },
  { value: 'published', label: '已发布' },
  { value: 'review_rejected', label: '人工审核拒绝' },
  { value: 'rejected', label: '自动校验拒绝' },
  { value: 'generated', label: '生成成功待校验' },
  { value: '', label: '全部' },
]
const initialStatus = typeof route.query.status === 'string' && statusOptions.some((o) => o.value === route.query.status)
  ? (route.query.status as string)
  : 'validated'

const filterStatus = ref(initialStatus)
const filterCourseId = ref<number | null>(null)
const courseOptions = ref<AdminCourse[]>([])
const list = ref<AdminCandidate[]>([])
const loading = ref(false)

const detailVisible = ref(false)
const detailLoading = ref(false)
const detail = ref<AdminCandidateDetail | null>(null)
const acting = ref(false)

const CHECK_LABELS: Record<string, string> = {
  schema: '结构约束',
  difficulty: '难度范围',
  kp: '知识点范围',
  dedupe: '查重校验',
  variant: '变式有效性',
  rag: 'RAG 依据',
  guardian: 'Guardian 一致性',
  code_verify: '沙箱验证',
}

const detailTrace = computed(() => (detail.value?.generation_trace || []) as any[])
const versionChain = computed(() => detail.value?.version_chain || [])
const payload = computed<Record<string, any>>(() => detail.value?.payload || {})

const optionRows = computed(() => {
  const opts = Array.isArray(payload.value.options) ? payload.value.options : []
  const answer = String(payload.value.answer || '').trim().toUpperCase()
  const letters = ['A', 'B', 'C', 'D', 'E', 'F']
  return opts.map((text: any, i: number) => ({
    letter: letters[i] || String(i + 1),
    text: String(text),
    correct: (letters[i] || '') === answer,
  }))
})

const testCases = computed(() => {
  const cases = Array.isArray(payload.value.test_cases) ? payload.value.test_cases : []
  return cases.map((c: any) => {
    let line = ''
    if (c && typeof c === 'object') {
      if ('args' in c) line = `args：${safeJson(c.args)}`
      else if ('call' in c) line = `call：${c.call}`
      else if ('input' in c) line = `input：${typeof c.input === 'string' ? c.input : safeJson(c.input)}`
      else line = safeJson(c)
    } else {
      line = String(c)
    }
    const exp = c && typeof c === 'object' ? c.expected : undefined
    return {
      line,
      expectedText: typeof exp === 'string' ? exp : safeJson(exp),
    }
  })
})

const validationChecks = computed(() => {
  const checks = detail.value?.validation?.checks
  if (!checks || typeof checks !== 'object') return []
  return Object.entries(checks as Record<string, any>).map(([key, val]) => {
    let reason = val?.reason || ''
    if (key === 'code_verify' && val) {
      reason = `${val.passed ? '通过' : '未通过'} ${val.passed_count ?? 0}/${val.total ?? 0} 条用例${val.reason ? ' · ' + val.reason : ''}`
    }
    return { key, label: CHECK_LABELS[key] || key, passed: !!val?.passed, reason }
  })
})

const validationReasons = computed<string[]>(() => {
  const reasons = detail.value?.validation?.reasons
  return Array.isArray(reasons) ? reasons.map((r: any) => String(r)) : []
})

const ragData = computed(() => {
  const rag: any = detail.value?.rag || {}
  return {
    query: rag.query || '',
    maxSimilarity: rag.max_similarity ?? 0,
    citations: Array.isArray(rag.citations) ? rag.citations : [],
  }
})

const reviewInfo = computed(() => {
  const r: any = detail.value?.review
  if (!r) return null
  const decision =
    r.decision === 'approved' ? '人工审核通过' : r.decision === 'rejected' ? '人工审核拒绝' : r.decision || '审核记录'
  return {
    decision,
    reviewer: r.reviewer_name || (r.reviewer_id ? `管理员 #${r.reviewer_id}` : ''),
    time: r.reviewed_at || '',
    body: r.comment || r.reason || '',
  }
})

function safeJson(v: any) {
  try {
    return JSON.stringify(v)
  } catch {
    return String(v)
  }
}

function langLabel(lang?: string | null) {
  if (!lang) return ''
  const map: Record<string, string> = { python: 'Python', c: 'C', cpp: 'C++', java: 'Java' }
  return map[lang] || String(lang).toUpperCase()
}

function typeText(row: { question_type: string; language?: string | null }) {
  if (row.question_type === 'code') return `编程题 · ${langLabel(row.language) || '未指定语言'}`
  return '概念题'
}

function statusMeta(status: string) {
  const map: Record<string, { label: string; cls: string; desc: string }> = {
    generated: {
      label: '生成成功（待校验）',
      cls: 'st-generated',
      desc: '候选题已生成，尚未完成全部自动校验。',
    },
    validated: {
      label: '校验通过 · 待人工审核',
      cls: 'st-wait',
      desc: '已通过自动质量门禁，进入人工审核队列；尚未写入正式题库，学生不可见。',
    },
    approved: {
      label: '人工审核通过 · 待发布',
      cls: 'st-approved',
      desc: '管理员已审核通过，但尚未发布，仍不会写入正式题库，学生不可见。',
    },
    published: {
      label: '已发布',
      cls: 'st-published',
      desc: '已写入正式题库并对学生可见。',
    },
    rejected: {
      label: '自动校验拒绝',
      cls: 'st-rejected',
      desc: '未通过自动质量门禁，不进入人工审核，也不会写入正式题库。',
    },
    review_rejected: {
      label: '人工审核拒绝',
      cls: 'st-rejected',
      desc: '管理员人工审核未通过，不会写入正式题库。',
    },
  }
  return map[status] || { label: status, cls: 'st-generated', desc: '' }
}

function chainReviewText(review: Record<string, any> | null) {
  if (!review) return ''
  const who = review.reviewer_name || (review.reviewer_id ? `管理员 #${review.reviewer_id}` : '管理员')
  const when = review.reviewed_at ? ` · ${review.reviewed_at}` : ''
  if (review.decision === 'approved') {
    return `审核通过：${who}${when}${review.comment ? ' · ' + review.comment : ''}`
  }
  if (review.decision === 'rejected') {
    return `审核拒绝：${who}${when}${review.reason ? ' · 原因：' + review.reason : ''}`
  }
  return ''
}

function setFilter(status: string) {
  if (filterStatus.value === status) return
  filterStatus.value = status
  loadList()
}

async function loadList() {
  loading.value = true
  try {
    list.value = await listQuestionCandidates({
      status: filterStatus.value || undefined,
      course_id: filterCourseId.value || undefined,
      limit: 100,
    })
  } catch (e: any) {
    ElMessage.error(e?.message || '候选列表加载失败')
  } finally {
    loading.value = false
  }
}

async function loadDetail(id: number) {
  detailLoading.value = true
  try {
    detail.value = await getQuestionCandidate(id)
  } catch (e: any) {
    ElMessage.error(e?.message || '候选详情加载失败')
    detail.value = null
  } finally {
    detailLoading.value = false
  }
}

async function openDetail(id: number) {
  detail.value = null
  detailVisible.value = true
  await loadDetail(id)
}

async function runAction(fn: () => Promise<any>, okMsg: string) {
  acting.value = true
  try {
    await fn()
    ElMessage.success(okMsg)
    await loadList()
    if (detail.value) await loadDetail(detail.value.id)
  } catch (e: any) {
    ElMessage.error(e?.message || '操作失败')
  } finally {
    acting.value = false
  }
}

async function onApprove() {
  if (!detail.value) return
  const id = detail.value.id
  let comment = ''
  try {
    const res = await ElMessageBox.prompt('填写审核意见（选填，最多 500 字）。通过后仍需执行「发布」，才会写入正式题库。', '审核通过', {
      confirmButtonText: '确认通过',
      cancelButtonText: '取消',
      inputType: 'textarea',
      inputPlaceholder: '例如：题干清晰，解析与答案一致，可用于课后练习',
      inputValidator: (v: string) => {
        if ((v || '').trim().length > 500) return '审核意见最多 500 字'
        return true
      },
    })
    comment = (res.value || '').trim()
  } catch {
    return
  }
  await runAction(() => approveQuestionCandidate(id, comment), '已审核通过，可继续发布到正式题库')
}

async function onReject() {
  if (!detail.value) return
  const id = detail.value.id
  let reason = ''
  try {
    const res = await ElMessageBox.prompt('请填写审核拒绝原因（必填，最多 500 字）', '审核拒绝', {
      confirmButtonText: '确认拒绝',
      cancelButtonText: '取消',
      inputType: 'textarea',
      inputPlaceholder: '例如：题目表述不清、选项存在歧义、与知识点不符…',
      inputValidator: (v: string) => {
        const s = (v || '').trim()
        if (!s) return '拒绝原因不能为空'
        if (s.length > 500) return '拒绝原因最多 500 字'
        return true
      },
    })
    reason = (res.value || '').trim()
  } catch {
    return
  }
  await runAction(() => rejectQuestionCandidate(id, reason), '已审核拒绝，该候选不会进入正式题库')
}

async function onPublish() {
  if (!detail.value) return
  const id = detail.value.id
  try {
    await ElMessageBox.confirm(
      '发布后该题将写入正式题库并开放给学生作答，确定发布吗？',
      '发布到正式题库',
      { confirmButtonText: '确认发布', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  await runAction(() => publishQuestionCandidate(id), '发布成功，题目已写入正式题库')
}

onMounted(async () => {
  try {
    courseOptions.value = await listAdminCourses()
  } catch {
    courseOptions.value = []
  }
  await loadList()
})
</script>

<style scoped>
.review-page {
  display: flex;
  flex-direction: column;
}
.page-head {
  margin-bottom: 16px;
}
.page-head .page-title {
  margin: 0 0 6px;
}
.page-sub {
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}
.head-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.head-title b {
  font-size: 14px;
  color: var(--ink, #4a3b36);
}
.head-sub {
  margin-left: 8px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}
.filter-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.course-filter {
  width: 190px;
}
.filter-tab {
  padding: 4px 12px;
  font-size: 12px;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  cursor: pointer;
  transition: all 0.18s ease;
}
.filter-tab:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.filter-tab.active {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
  font-weight: 600;
}
.cell-title {
  font-size: 13px;
  color: var(--ink, #4a3b36);
  line-height: 1.5;
  word-break: break-word;
}
.cell-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}
.mini-tag {
  display: inline-block;
  padding: 0 6px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 2px;
}
.mini-tag.strong {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
}
.cell-strong {
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.cell-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.status-badge {
  display: inline-block;
  padding: 1px 8px;
  font-size: 12px;
  line-height: 1.7;
  border-radius: 2px;
  border: 1px solid transparent;
  white-space: nowrap;
}
.status-badge.small {
  font-size: 11px;
  padding: 0 6px;
}
.st-published {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint-deep, #3f7c6a);
}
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

.dialog-body {
  min-height: 160px;
  max-height: 70vh;
  overflow-y: auto;
  padding-right: 4px;
}
.empty-tip {
  padding: 30px 0;
  text-align: center;
  font-size: 13px;
  color: var(--muted, #9c8a82);
}
.detail-top {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.detail-top h3 {
  margin: 0;
  font-size: 16px;
  line-height: 1.6;
  color: var(--ink, #4a3b36);
  word-break: break-word;
}
.state-desc {
  margin: 4px 0 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}
.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 8px 16px;
  padding: 10px 12px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.meta-grid > div {
  font-size: 13px;
  color: var(--ink, #4a3b36);
  word-break: break-word;
}
.meta-grid span {
  display: block;
  font-size: 11px;
  color: var(--muted, #9c8a82);
  margin-bottom: 1px;
}
.review-record {
  margin-top: 12px;
  padding: 10px 12px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--mint, #d5eae3);
  border-radius: 4px;
}
.review-record-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.review-record-head b {
  font-size: 13px;
  color: var(--mint-dark, #2f6b5a);
}
.review-record-head span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.review-record-body {
  margin-top: 4px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
}

.sec {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--border-light, #efe8de);
}
.sec h4 {
  margin: 0 0 10px;
  font-size: 14px;
  color: var(--ink, #4a3b36);
}
.payload-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}
.payload-stem {
  font-size: 14px;
  line-height: 1.8;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}
.code-label {
  margin: 12px 0 6px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.code-block {
  margin: 0;
  padding: 10px 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: Consolas, 'Courier New', monospace;
  max-height: 220px;
  overflow: auto;
}
.tc-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.tc-row {
  display: flex;
  gap: 8px;
  padding: 7px 10px;
  font-size: 12px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.tc-idx {
  flex-shrink: 0;
  color: var(--brown, #775c55);
  font-weight: 600;
}
.tc-body {
  min-width: 0;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  word-break: break-word;
}
.tc-exp {
  color: var(--mint-dark, #2f6b5a);
}
.option-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
}
.option-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 10px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.option-row.correct {
  background: var(--mint-soft, #eef7f3);
  border-color: var(--mint-deep, #3f7c6a);
}
.opt-letter {
  flex-shrink: 0;
  font-weight: 700;
  color: var(--brown, #775c55);
}
.opt-text {
  flex: 1;
  min-width: 0;
  word-break: break-word;
}
.opt-mark {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--mint-dark, #2f6b5a);
}
.kv-line {
  margin-top: 8px;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.kv-line span,
.k {
  display: inline-block;
  margin-right: 8px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.explain-box {
  margin-top: 12px;
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink, #4a3b36);
  background: var(--cream, #f8f4e9);
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
}
.check-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.check-item {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
}
.check-mark {
  flex-shrink: 0;
  padding: 0 5px;
  font-size: 11px;
  border-radius: 2px;
}
.check-mark.ok {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
}
.check-mark.bad {
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
}
.check-label {
  color: var(--ink, #4a3b36);
}
.check-reason {
  color: var(--muted, #9c8a82);
  word-break: break-word;
}
.reason-box {
  margin-top: 10px;
  padding: 8px 10px;
  background: var(--pink-soft, #fff5f5);
  border: 1px solid var(--pink, #fdd3d5);
  border-radius: 4px;
}
.reason-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--rose, #8c4a50);
}
.reason-box ul {
  margin: 4px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
}
.rag-meta,
.gen-meta {
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--brown, #775c55);
  line-height: 1.7;
}
.rag-meta span + span {
  margin-left: 14px;
}
.citation-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.citation-card {
  padding: 8px 10px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.citation-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12px;
  color: var(--brown, #775c55);
  margin-bottom: 4px;
}
.citation-head b {
  color: var(--ink, #4a3b36);
}
.citation-text {
  font-size: 12px;
  line-height: 1.7;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}
.chain-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.chain-item {
  padding: 8px 10px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.chain-item.current {
  background: var(--mint-soft, #eef7f3);
  border-color: var(--mint-deep, #3f7c6a);
}
.chain-main {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  font-size: 12px;
  color: var(--brown, #775c55);
}
.chain-version {
  font-weight: 700;
  color: var(--ink, #4a3b36);
}
.chain-sub {
  color: var(--muted, #9c8a82);
}
.chain-review {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--brown, #775c55);
  white-space: pre-wrap;
}
.mini-muted {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.dialog-footer {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}
</style>
