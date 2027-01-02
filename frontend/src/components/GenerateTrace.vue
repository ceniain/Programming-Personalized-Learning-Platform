<template>
  <div class="trace">
    <div v-for="(row, idx) in rows" :key="row.key" class="trace-row" :class="`st-${row.event.status}`">
      <div class="trace-rail">
        <span class="dot" />
        <span v-if="idx < rows.length - 1" class="line" />
      </div>
      <div class="trace-body">
        <button type="button" class="trace-head" @click="toggle(row.key)">
          <span class="node-name">{{ row.event.label || nodeLabel(row.event.node) }}</span>
          <span class="status-chip" :class="`chip-${row.event.status}`">
            {{ statusLabel(row.event.status) }}
            <template v-if="(row.event.attempt || 1) > 1"> · 第 {{ row.event.attempt }} 次</template>
          </span>
          <span v-if="row.event.duration_ms" class="dur">{{ row.event.duration_ms }} ms</span>
          <span class="expand">{{ expanded.has(row.key) ? '收起明细' : '查看明细' }}</span>
        </button>
        <div v-if="row.event.summary" class="trace-summary">{{ row.event.summary }}</div>
        <div v-if="row.event.node === 'CodeVerifier' && sandboxBrief(row.event)" class="sandbox-brief">
          {{ sandboxBrief(row.event) }}
        </div>

        <div v-if="expanded.has(row.key)" class="trace-detail">
          <!-- 意图解析 -->
          <template v-if="row.event.node === 'IntentParser'">
            <div class="kv-grid">
              <div><span>模式</span>{{ modeLabel(row.event.detail?.mode) }}</div>
              <div><span>题型</span>{{ typeLabel(row.event.detail?.question_type) }}</div>
              <div v-if="row.event.detail?.language"><span>语言</span>{{ langLabel(row.event.detail.language) }}</div>
              <div><span>难度</span>{{ row.event.detail?.difficulty }}</div>
              <div><span>数量</span>{{ row.event.detail?.count }} 道</div>
              <div><span>知识点</span>{{ row.event.detail?.kp_name }}（ID {{ row.event.detail?.kp_id }}）</div>
            </div>
          </template>

          <!-- RAG 检索证据 -->
          <template v-else-if="row.event.node === 'Retriever'">
            <div v-if="row.event.detail?.query" class="detail-line">
              <span class="k">检索查询</span>{{ row.event.detail.query }}
            </div>
            <div v-if="row.event.detail?.max_similarity" class="detail-line">
              <span class="k">最高相似度</span>{{ row.event.detail.max_similarity }}
            </div>
            <div v-if="citations(row.event).length" class="citation-list">
              <div v-for="(c, ci) in citations(row.event)" :key="ci" class="citation-card">
                <div class="citation-head">
                  <b>{{ c.source || `片段 ${ci + 1}` }}</b>
                  <span v-if="c.similarity !== undefined && c.similarity !== null">相似度 {{ c.similarity }}</span>
                  <span v-if="c.score !== undefined && c.score !== null">混合分 {{ c.score }}</span>
                </div>
                <div class="citation-text">{{ c.content }}</div>
              </div>
            </div>
            <div v-else class="detail-empty">本次检索未命中课程知识片段，流程已中止。</div>
          </template>

          <!-- 出题生成 -->
          <template v-else-if="row.event.node === 'Generator'">
            <div v-if="row.event.detail?.feedback" class="feedback-box">
              <div class="k">修复依据（上一轮失败原因）</div>
              <div>{{ row.event.detail.feedback }}</div>
            </div>
            <div v-if="row.event.detail?.titles?.length" class="detail-line">
              <span class="k">候选题</span>{{ row.event.detail.titles.join('、') }}
            </div>
            <div v-if="row.event.attempt === 2" class="detail-note">修复重试最多执行 1 次，避免无限循环消耗。</div>
          </template>

          <!-- 质量校验 -->
          <template v-else-if="row.event.node === 'QualityValidator'">
            <div v-if="row.event.detail?.candidates?.length" class="check-candidates">
              <div v-for="(cand, ci) in row.event.detail.candidates" :key="ci" class="check-cand">
                <div class="check-cand-head">
                  <b>{{ cand.title || `候选 ${ci + 1}` }}</b>
                  <span class="status-chip" :class="cand.passed ? 'chip-passed' : 'chip-failed'">
                    {{ cand.passed ? '通过' : '拒绝' }}
                  </span>
                </div>
                <div class="check-list">
                  <div v-for="c in checkEntries(cand.checks)" :key="c.key" class="check-item">
                    <span class="check-mark" :class="c.passed ? 'ok' : 'bad'">{{ c.passed ? '通过' : '未通过' }}</span>
                    <span class="check-label">{{ c.label }}</span>
                    <span v-if="c.reason" class="check-reason">{{ c.reason }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div v-else class="detail-empty">暂无校验明细</div>
          </template>

          <!-- 沙箱验证 -->
          <template v-else-if="row.event.node === 'CodeVerifier'">
            <div v-if="row.event.detail?.results?.length" class="sandbox-results">
              <div v-for="(r, ri) in row.event.detail.results" :key="ri" class="sandbox-item">
                <span class="check-mark" :class="r.passed ? 'ok' : 'bad'">{{ r.passed ? '通过' : '失败' }}</span>
                <span class="sandbox-title">{{ r.title }}</span>
                <span class="sandbox-count">参考解通过 {{ r.passed_count }}/{{ r.total }} 用例</span>
                <span v-if="r.reason" class="check-reason">{{ r.reason }}</span>
              </div>
            </div>
            <div v-else class="detail-empty">{{ row.event.summary || '无需沙箱验证' }}</div>
          </template>

          <!-- 保存候选 -->
          <template v-else-if="row.event.node === 'Persist'">
            <div v-if="row.event.detail?.note" class="detail-note">{{ row.event.detail.note }}</div>
            <div v-if="row.event.detail?.candidate_ids?.length" class="detail-line">
              <span class="k">候选快照 ID</span>{{ row.event.detail.candidate_ids.join('、') }}
            </div>
            <div class="kv-grid">
              <div><span>校验通过待审核</span>{{ row.event.detail?.validated ?? 0 }} 道</div>
              <div><span>自动校验拒绝</span>{{ row.event.detail?.rejected ?? 0 }} 道</div>
            </div>
          </template>

          <template v-else>
            <div class="detail-empty">该节点没有更多可展示的明细。</div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

interface TraceNodeEvent {
  trace_id?: number | null
  node: string
  label?: string
  status: string
  attempt?: number
  duration_ms?: number
  summary?: string
  detail?: Record<string, any>
}

const props = defineProps<{ nodes: TraceNodeEvent[] }>()
const expanded = ref<Set<string>>(new Set())

watch(
  () => props.nodes,
  () => {
    // 保留用户已展开的节点
  },
)

const statusLabels: Record<string, string> = {
  running: '执行中',
  passed: '通过',
  failed: '失败',
  skipped: '跳过',
  retrying: '修复重试',
}
const nodeLabels: Record<string, string> = {
  IntentParser: '意图解析',
  Retriever: 'RAG 检索',
  Generator: '出题生成',
  QualityValidator: '质量校验',
  CodeVerifier: '沙箱验证',
  Persist: '保存候选',
  Error: '出题异常',
}
const checkLabels: Record<string, string> = {
  schema: '结构约束',
  difficulty: '难度范围',
  kp: '知识点范围',
  dedupe: '查重校验',
  variant: '变式有效性',
  rag: 'RAG 依据',
  guardian: 'Guardian 一致性',
  code_verify: '沙箱验证',
}

const rows = computed(() => {
  const map = new Map<string, { key: string; event: TraceNodeEvent }>()
  for (const n of props.nodes || []) {
    if (!n || !n.node) continue
    const key = `${n.node}-${n.attempt || 1}`
    map.set(key, { key, event: n })
  }
  return Array.from(map.values())
})

function toggle(key: string) {
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}
function statusLabel(s: string) {
  return statusLabels[s] || s
}
function nodeLabel(n: string) {
  return nodeLabels[n] || n
}
function modeLabel(m?: string) {
  return { request: '按我的要求', example: '例题变式', weak: '薄弱点出题' }[m || ''] || m || '-'
}
function typeLabel(t?: string) {
  return { quiz: '概念/测评题', concept: '概念题', code: '编程题' }[t || ''] || t || '-'
}
function langLabel(l?: string) {
  return { python: 'Python', c: 'C', cpp: 'C++' }[l || ''] || l || ''
}
function citations(event: TraceNodeEvent): any[] {
  return Array.isArray(event.detail?.citations) ? event.detail.citations : []
}
function sandboxBrief(event: TraceNodeEvent) {
  const results = Array.isArray(event.detail?.results) ? event.detail.results : []
  return results
    .map((r: any) => `《${r.title || '编程题'}》参考解通过 ${r.passed_count ?? 0}/${r.total ?? 0} 条用例`)
    .join('；')
}
function checkEntries(checks: Record<string, any> | undefined) {
  if (!checks || typeof checks !== 'object') return []
  return Object.entries(checks).map(([key, val]: [string, any]) => ({
    key,
    label: checkLabels[key] || key,
    passed: !!val?.passed,
    reason: val?.reason || (val?.max_similarity !== undefined && key === 'dedupe' ? `最高相似度 ${val.max_similarity}` : ''),
  }))
}
</script>

<style scoped>
.trace {
  display: flex;
  flex-direction: column;
}
.trace-row {
  display: flex;
  gap: 10px;
}
.trace-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 16px;
  flex-shrink: 0;
}
.dot {
  width: 9px;
  height: 9px;
  margin-top: 6px;
  border-radius: 50%;
  background: var(--muted, #9c8a82);
  border: 2px solid var(--surface, #fffdf8);
  box-shadow: 0 0 0 1px var(--border, #e6ddd0);
}
.st-running .dot {
  background: var(--mint-deep, #3f7c6a);
}
.st-passed .dot {
  background: var(--mint-deep, #3f7c6a);
}
.st-failed .dot {
  background: var(--rose, #8c4a50);
}
.st-retrying .dot {
  background: #b07a3c;
}
.st-skipped .dot {
  background: #b3a29a;
}
.line {
  flex: 1;
  width: 1px;
  min-height: 14px;
  background: var(--border-light, #efe8de);
  margin: 3px 0;
}
.trace-body {
  flex: 1;
  min-width: 0;
  padding-bottom: 12px;
}
.trace-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
  text-align: left;
  color: var(--ink, #4a3b36);
}
.node-name {
  font-size: 14px;
  font-weight: 600;
}
.status-chip {
  display: inline-block;
  padding: 1px 7px;
  font-size: 12px;
  line-height: 1.6;
  border-radius: 2px;
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
}
.chip-passed {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-color: var(--mint, #d5eae3);
}
.chip-failed,
.chip-error {
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
  border-color: var(--pink, #fdd3d5);
}
.chip-running {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint-soft, #eef7f3);
  border-color: var(--mint, #d5eae3);
}
.chip-retrying {
  color: #8a5a22;
  background: #fbf3e6;
  border-color: #ecd9bb;
}
.chip-skipped {
  color: var(--muted, #9c8a82);
}
.dur {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.expand {
  margin-left: auto;
  font-size: 12px;
  color: var(--mint-deep, #3f7c6a);
}
.trace-summary {
  margin-top: 2px;
  font-size: 13px;
  color: var(--brown, #775c55);
  word-break: break-word;
}
.sandbox-brief {
  margin-top: 2px;
  font-size: 12px;
  color: var(--mint-dark, #2f6b5a);
}
.trace-detail {
  margin-top: 8px;
  padding: 10px 12px;
  font-size: 13px;
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
}
.detail-line {
  margin-bottom: 6px;
  color: var(--ink, #4a3b36);
  word-break: break-word;
}
.k {
  display: inline-block;
  margin-right: 8px;
  color: var(--muted, #9c8a82);
  font-size: 12px;
}
.kv-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 6px 14px;
  color: var(--ink, #4a3b36);
}
.kv-grid > div span {
  display: block;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.detail-empty,
.detail-note {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.detail-note {
  margin-top: 4px;
}
.citation-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 6px;
}
.citation-card {
  padding: 8px 10px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 2px;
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
.feedback-box {
  margin-bottom: 8px;
  padding: 8px 10px;
  background: var(--pink, #fdd3d5);
  color: var(--rose, #8c4a50);
  border-radius: 2px;
  font-size: 12px;
  white-space: pre-wrap;
}
.check-cand + .check-cand {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border-light, #efe8de);
}
.check-cand-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.check-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.check-item,
.sandbox-item {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
}
.check-mark {
  flex-shrink: 0;
  padding: 0 5px;
  border-radius: 2px;
  font-size: 11px;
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
}
.sandbox-results {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.sandbox-title {
  font-weight: 500;
}
.sandbox-count {
  color: var(--brown, #775c55);
}
</style>
