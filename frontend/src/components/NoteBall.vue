<template>
  <div class="note-ball-root">
    <button
      type="button"
      class="note-ball"
      :class="{ active: open }"
      title="打开学习笔记"
      aria-label="打开学习笔记"
      @click="openPanel"
    >
      <svg class="note-ball-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M5 4.5h9.5L19 9v10.5H5V4.5Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
        <path d="M14.5 4.5V9H19" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
        <path d="M8 12.5h8M8 15.5h5.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
      </svg>
      <span class="note-ball-label">笔记</span>
      <i v-if="hasCurrentNote" class="note-ball-dot" aria-label="当前章节已有笔记"></i>
    </button>

    <transition name="note-pop">
      <section v-if="open" class="note-panel" role="dialog" aria-label="学习笔记">
        <div class="note-panel-inner">
          <header class="note-panel-head">
            <div class="note-title-group">
              <b>学习笔记</b>
              <span class="note-chapter-now">{{ currentChapterName }}</span>
            </div>
            <div class="note-head-actions">
              <button type="button" class="note-all-btn" @click="openAllNotes">全部笔记</button>
              <button type="button" class="note-close" aria-label="收起学习笔记" @click="open = false">×</button>
            </div>
          </header>

          <div class="note-chapter-row">
            <span class="note-label">章节</span>
            <el-select
              v-model="selectedKpId"
              size="small"
              class="note-chapter-select"
              placeholder="选择章节"
              :loading="loadingChapters"
              @change="onChapterChange"
            >
              <el-option
                v-for="c in chapters"
                :key="c.id"
                :label="chapterLabel(c)"
                :value="c.id"
              />
            </el-select>
          </div>

          <textarea
            v-model="content"
            class="note-textarea"
            maxlength="5000"
            placeholder="在本章节记录你的理解、易错点或代码示例…"
          />

          <div class="note-foot">
            <div class="note-meta">
              <span>{{ content.length }}/5000</span>
              <span v-if="updatedAt"> · 更新于 {{ fmtTime(updatedAt) }}</span>
              <span v-if="dirty" class="note-dirty"> · 未保存</span>
            </div>
            <div class="note-actions">
              <el-button size="small" text :disabled="!content || saving" @click="clearNote">清空</el-button>
              <el-button type="primary" size="small" :loading="saving" @click="saveNote">保存笔记</el-button>
            </div>
          </div>
        </div>
      </section>
    </transition>

    <el-dialog v-model="allVisible" title="全部学习笔记" width="640px" append-to-body>
      <div class="all-notes-toolbar">
        <el-input
          v-model="allKeyword"
          size="small"
          clearable
          placeholder="搜索课程、章节或笔记内容"
          style="width: 260px"
        />
        <span class="all-notes-count">共 {{ allNotes.length }} 条</span>
      </div>
      <div v-if="allLoading" class="all-notes-loading">加载中…</div>
      <el-empty
        v-else-if="!filteredAllNotes.length"
        :image-size="56"
        :description="allNotes.length ? '没有匹配的笔记' : '还没有保存任何学习笔记'"
      />
      <div v-else class="all-notes-list">
        <article v-for="n in filteredAllNotes" :key="n.kp_id" class="all-note-item">
          <div class="all-note-head">
            <div class="all-note-title">
              <b>{{ n.kp_name }}</b>
              <span v-if="n.course_name" class="all-note-course">{{ n.course_name }}</span>
            </div>
            <span class="all-note-time">{{ fmtTime(n.updated_at) }}</span>
          </div>
          <p class="all-note-content">{{ n.content }}</p>
          <div class="all-note-foot">
            <el-button link type="primary" size="small" @click="goChapter(n)">去该章节</el-button>
          </div>
        </article>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getGraph, getNote, listNotes, saveNote as saveNoteApi, type NoteItem } from '../api/student'

const props = defineProps<{
  courseId: number
  kpId: number
  kpName?: string
}>()

const router = useRouter()
const open = ref(false)
const allVisible = ref(false)
const allLoading = ref(false)
const allKeyword = ref('')
const allNotes = ref<NoteItem[]>([])
const chapters = ref<{ id: number; name: string }[]>([])
const loadingChapters = ref(false)
const selectedKpId = ref<number>(props.kpId)
const loadedKpId = ref<number | null>(null)
const content = ref('')
const loadedContent = ref('')
const updatedAt = ref<string | null>(null)
const noteKpIds = ref<Set<number>>(new Set())
const loadingNote = ref(false)
const saving = ref(false)

const dirty = computed(() => content.value !== loadedContent.value)
const currentChapterName = computed(() => {
  const c = chapters.value.find((x) => x.id === selectedKpId.value)
  return c?.name || props.kpName || ''
})
const hasCurrentNote = computed(() => noteKpIds.value.has(props.kpId))
const filteredAllNotes = computed(() => {
  const kw = allKeyword.value.trim().toLowerCase()
  if (!kw) return allNotes.value
  return allNotes.value.filter((n) =>
    `${n.course_name || ''} ${n.kp_name} ${n.content}`.toLowerCase().includes(kw),
  )
})

function chapterLabel(c: { id: number; name: string }) {
  return noteKpIds.value.has(c.id) ? `${c.name} · 已有笔记` : c.name
}

function fmtTime(v: string | null) {
  return v ? v.replace('T', ' ').slice(0, 16) : ''
}

function ensureChapter(id: number, name?: string) {
  if (id && !chapters.value.some((c) => c.id === id)) {
    chapters.value.unshift({ id, name: name || `章节 #${id}` })
  }
}

async function loadChapters() {
  loadingChapters.value = true
  try {
    const [graph, notes] = await Promise.all([
      props.courseId ? getGraph(props.courseId).catch(() => ({ nodes: [], edges: [] })) : Promise.resolve({ nodes: [], edges: [] }),
      listNotes().catch(() => []),
    ])
    chapters.value = (graph.nodes || []).map((n) => ({ id: n.id, name: n.name }))
    noteKpIds.value = new Set(notes.map((n) => n.kp_id))
    ensureChapter(props.kpId, props.kpName)
  } finally {
    loadingChapters.value = false
  }
}

async function loadNote(kpId: number) {
  if (!kpId) return
  loadingNote.value = true
  try {
    const res = await getNote(kpId)
    loadedKpId.value = kpId
    content.value = res.content || ''
    loadedContent.value = res.content || ''
    updatedAt.value = res.updated_at
  } catch (e: any) {
    ElMessage.error(e?.message || '笔记加载失败')
  } finally {
    loadingNote.value = false
  }
}

async function openPanel() {
  open.value = true
  window.dispatchEvent(new CustomEvent('floating-ball-open', { detail: 'note' }))
  if (loadedKpId.value !== selectedKpId.value || !loadedKpId.value) {
    await loadNote(selectedKpId.value)
  }
}

function onOtherBall(e: Event) {
  if ((e as CustomEvent).detail !== 'note') open.value = false
}

async function openAllNotes() {
  allVisible.value = true
  allLoading.value = true
  allKeyword.value = ''
  try {
    allNotes.value = await listNotes()
  } catch (e: any) {
    allNotes.value = []
    ElMessage.error(e?.message || '全部笔记加载失败')
  } finally {
    allLoading.value = false
  }
}

function goChapter(note: NoteItem) {
  allVisible.value = false
  open.value = false
  router.push({ path: `/student/learn/${note.kp_id}`, query: { kp_id: String(note.kp_id), name: note.kp_name } })
}

async function onChapterChange(nextId: number) {
  if (dirty.value && loadedKpId.value) {
    try {
      await ElMessageBox.confirm('当前章节的笔记尚未保存，切换章节将丢弃修改，是否继续？', '切换章节', {
        type: 'warning',
        confirmButtonText: '继续切换',
        cancelButtonText: '留在本章',
      })
    } catch {
      selectedKpId.value = loadedKpId.value
      return
    }
  }
  await loadNote(nextId)
}

async function saveNote() {
  if (saving.value || !selectedKpId.value) return
  saving.value = true
  try {
    const res = await saveNoteApi(selectedKpId.value, content.value)
    content.value = res.content || ''
    loadedContent.value = res.content || ''
    updatedAt.value = res.updated_at
    const next = new Set(noteKpIds.value)
    if (res.content) next.add(selectedKpId.value)
    else next.delete(selectedKpId.value)
    noteKpIds.value = next
    ElMessage.success(res.content ? '笔记已保存' : '笔记已清空')
  } catch (e: any) {
    ElMessage.error(e?.message || '笔记保存失败')
  } finally {
    saving.value = false
  }
}

async function clearNote() {
  if (saving.value || !selectedKpId.value) return
  try {
    await ElMessageBox.confirm(`确定清空「${currentChapterName.value || '当前章节'}」的笔记吗？`, '清空笔记', {
      type: 'warning',
      confirmButtonText: '确认清空',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  saving.value = true
  try {
    const res = await saveNoteApi(selectedKpId.value, '')
    content.value = ''
    loadedContent.value = ''
    updatedAt.value = res.updated_at
    const next = new Set(noteKpIds.value)
    next.delete(selectedKpId.value)
    noteKpIds.value = next
    ElMessage.success('笔记已清空')
  } catch (e: any) {
    ElMessage.error(e?.message || '笔记清空失败')
  } finally {
    saving.value = false
  }
}

watch(
  () => props.kpId,
  (id) => {
    if (!id) return
    ensureChapter(id, props.kpName)
    selectedKpId.value = id
    loadNote(id)
  },
)

watch(
  () => props.courseId,
  () => {
    selectedKpId.value = props.kpId
    ensureChapter(props.kpId, props.kpName)
    loadChapters().then(() => {
      selectedKpId.value = props.kpId
      loadNote(props.kpId)
    })
  },
)

onMounted(async () => {
  window.addEventListener('floating-ball-open', onOtherBall)
  await loadChapters()
  selectedKpId.value = props.kpId
  ensureChapter(props.kpId, props.kpName)
})

onBeforeUnmount(() => window.removeEventListener('floating-ball-open', onOtherBall))
</script>

<style scoped>
.note-ball-root {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 1900;
}

.note-ball {
  position: relative;
  width: 62px;
  height: 62px;
  padding: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border: 2px solid var(--mint-deep, #3f7c6a);
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(74, 59, 54, 0.18);
  transition: transform 0.18s ease, background 0.18s ease, border-color 0.18s ease;
}
.note-ball:hover {
  background: var(--mint-soft, #eef7f3);
  border-color: var(--brown, #775c55);
  transform: translateY(-2px);
}
.note-ball.active {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border-color: var(--brown, #775c55);
}
.note-ball-icon {
  width: 23px;
  height: 23px;
}
.note-ball-label {
  font-size: 11px;
  line-height: 1.2;
  font-weight: 600;
}
.note-ball-dot {
  position: absolute;
  top: 4px;
  right: 5px;
  width: 10px;
  height: 10px;
  background: var(--rose, #8c4a50);
  border: 2px solid var(--surface, #fffdf8);
  border-radius: 50%;
}

.note-panel {
  position: fixed;
  right: 28px;
  bottom: 120px;
  width: min(374px, calc(100vw - 24px));
  height: min(535px, calc(100vh - 150px));
  background-image: url('../assets/notepad.png');
  background-repeat: no-repeat;
  background-size: 100% 100%;
  filter: drop-shadow(0 3px 8px rgba(74, 59, 54, 0.16));
}
.note-panel-inner {
  height: 100%;
  box-sizing: border-box;
  padding: 64px 34px 30px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.note-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.note-title-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.note-title-group b {
  font-size: 17px;
  color: #2b454d;
  letter-spacing: 0.5px;
}
.note-chapter-now {
  font-size: 12px;
  color: #4b6b73;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.note-head-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.note-all-btn {
  padding: 3px 7px;
  font-size: 11px;
  line-height: 1.4;
  color: #2f6b5a;
  background: rgba(255, 253, 248, 0.68);
  border: 1px solid #7fb6bd;
  border-radius: 2px;
  cursor: pointer;
}
.note-all-btn:hover {
  color: var(--brown, #775c55);
  border-color: var(--brown, #775c55);
}
.note-close {
  flex-shrink: 0;
  width: 24px;
  height: 24px;
  padding: 0;
  font-size: 20px;
  line-height: 20px;
  color: #4b6b73;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 50%;
  cursor: pointer;
}
.note-close:hover {
  color: var(--brown, #775c55);
  border-color: #7fb6bd;
  background: rgba(255, 253, 248, 0.55);
}
.note-chapter-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.note-label {
  flex-shrink: 0;
  font-size: 12px;
  font-weight: 600;
  color: #3a5a63;
}
.note-chapter-select {
  flex: 1;
  min-width: 0;
}
.note-chapter-select :deep(.el-select__wrapper) {
  min-height: 30px;
  background: rgba(255, 253, 248, 0.72);
  box-shadow: 0 0 0 1px #8fbcc2 inset;
}
.note-textarea {
  flex: 1;
  width: 100%;
  min-height: 160px;
  padding: 4px 2px;
  box-sizing: border-box;
  resize: none;
  font-family: 'KaiTi', 'STKaiti', 'Microsoft YaHei', 'PingFang SC', sans-serif;
  font-size: 14px;
  line-height: 30px;
  color: #263f46;
  background: transparent;
  border: 0;
  outline: none;
}
.note-textarea::placeholder {
  color: #6f959c;
}
.note-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.note-meta {
  font-size: 11px;
  color: #4b6b73;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.note-dirty {
  color: var(--rose, #8c4a50);
}
.note-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.note-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}

.note-pop-enter-active,
.note-pop-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
  transform-origin: bottom right;
}
.note-pop-enter-from,
.note-pop-leave-to {
  opacity: 0;
  transform: scale(0.94) translateY(6px);
}

.all-notes-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.all-notes-count {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.all-notes-loading {
  padding: 24px 0;
  text-align: center;
  font-size: 13px;
  color: var(--muted, #9c8a82);
}
.all-notes-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 460px;
  overflow-y: auto;
  padding-right: 4px;
}
.all-note-item {
  padding: 12px 14px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 6px;
}
.all-note-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.all-note-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--ink, #4a3b36);
}
.all-note-title b {
  font-size: 14px;
}
.all-note-course {
  padding: 1px 6px;
  font-size: 11px;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-radius: 2px;
}
.all-note-time {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--muted, #9c8a82);
}
.all-note-content {
  margin: 8px 0 4px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--ink, #4a3b36);
  white-space: pre-wrap;
  word-break: break-word;
}
.all-note-foot {
  display: flex;
  justify-content: flex-end;
}

@media (max-width: 640px) {
  .note-ball-root {
    right: 14px;
    bottom: 18px;
  }
  .note-panel {
    right: 12px;
    bottom: 108px;
    width: calc(100vw - 24px);
    height: min(520px, calc(100vh - 132px));
  }
  .note-panel-inner {
    padding: 60px 28px 26px;
  }
}
</style>
