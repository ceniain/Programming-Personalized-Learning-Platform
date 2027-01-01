<template>
  <div>
    <h2 class="page-title">知识库管理</h2>

    <el-card class="mb">
      <template #header><b>上传文档</b></template>
      <el-form :inline="true" class="upload-form">
        <el-form-item label="课程">
          <el-select v-model="upload.courseId" placeholder="选择课程" style="width: 180px">
            <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题">
          <el-input v-model="upload.title" placeholder="文档标题" style="width: 200px" />
        </el-form-item>
        <el-form-item label="章节">
          <el-input v-model="upload.chapter" placeholder="如 第 3 章" style="width: 150px" />
        </el-form-item>
        <el-form-item label="文件">
          <input type="file" accept=".pdf,.docx,.md,.txt" @change="onFileChange" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="uploading" @click="doUpload">上传并处理</el-button>
        </el-form-item>
      </el-form>
      <div class="tip">支持 PDF / Markdown / TXT；上传后自动解析、切片、向量化。</div>
    </el-card>

    <el-card class="mb">
      <template #header>
        <div class="card-head">
          <b>文档列表</b>
          <el-button type="danger" plain :disabled="!selectedIds.length" :loading="batchDeleting" @click="onBatchDelete">
            批量删除{{ selectedIds.length ? `（${selectedIds.length}）` : '' }}
          </el-button>
        </div>
      </template>
      <el-table :data="docs" v-loading="loading" style="width: 100%" @selection-change="onSelectionChange">
        <el-table-column type="selection" width="48" />
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="title" label="标题" />
        <el-table-column label="课程" width="150">
          <template #default="{ row }">{{ courseName(row.course_id) }}</template>
        </el-table-column>
        <el-table-column prop="chapter" label="章节" width="130" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="error_msg" label="失败原因" width="180" show-overflow-tooltip />
        <el-table-column label="操作" width="170">
          <template #default="{ row }">
            <el-button size="small" @click="openChunks(row)">查看切片</el-button>
            <el-button size="small" type="danger" @click="onDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card>
      <template #header><b>检索测试</b></template>
      <el-form :inline="true">
        <el-form-item label="课程">
          <el-select v-model="retrieval.courseId" clearable placeholder="全部课程" style="width: 180px">
            <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="问题">
          <el-input v-model="retrieval.query" placeholder="输入检索问题" style="width: 300px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="retrieval.loading" @click="doRetrieval">检索</el-button>
        </el-form-item>
      </el-form>
      <div v-for="(r, i) in retrieval.results" :key="i" class="hit">
        <div class="hit-head">命中 {{ i + 1 }} · 距离 {{ r.distance?.toFixed?.(4) ?? r.distance }}</div>
        <div class="hit-content">{{ r.content }}</div>
      </div>
      <div v-if="retrieval.done && retrieval.results.length === 0" class="tip">未检索到相关内容</div>
    </el-card>

    <el-drawer v-model="drawer.visible" :title="`切片列表 · ${drawer.title}`" size="55%">
      <el-empty v-if="drawer.chunks.length === 0" description="暂无切片" />
      <div v-for="c in drawer.chunks" :key="c.id" class="chunk">
        <div class="chunk-head">#{{ c.index }} · {{ c.source_loc || '' }}</div>
        <div class="chunk-content">{{ c.content }}</div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listAdminCourses,
  listDocs,
  uploadDoc,
  deleteDoc,
  batchDeleteDocs,
  listChunks,
  testRetrieval,
  type AdminCourse,
  type AdminDoc,
} from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const docs = ref<AdminDoc[]>([])
const loading = ref(false)
const selectedIds = ref<number[]>([])
const batchDeleting = ref(false)

const upload = reactive({ courseId: undefined as number | undefined, title: '', chapter: '', file: null as File | null })
const uploading = ref(false)

const retrieval = reactive({
  courseId: undefined as number | undefined,
  query: '',
  loading: false,
  done: false,
  results: [] as { content: string; distance: number }[],
})

const drawer = reactive({ visible: false, title: '', chunks: [] as { id: number; index: number; content: string; source_loc: string | null }[] })

function courseName(id: number) {
  return courses.value.find((c) => c.id === id)?.name || `课程#${id}`
}

function statusLabel(s: string) {
  return { pending: '待处理', processing: '处理中', success: '成功', failed: '失败' }[s] || s
}

function statusType(s: string) {
  return { pending: 'info', processing: 'warning', success: 'success', failed: 'danger' }[s] as any
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  upload.file = input.files?.[0] || null
}

function onSelectionChange(rows: AdminDoc[]) {
  selectedIds.value = rows.map((r) => r.id)
}

async function loadDocs() {
  loading.value = true
  try {
    docs.value = await listDocs()
    selectedIds.value = []
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function doUpload() {
  if (!upload.courseId || !upload.title.trim() || !upload.file) {
    ElMessage.warning('请填写课程、标题并选择文件')
    return
  }
  uploading.value = true
  try {
    const res = await uploadDoc(upload.courseId, upload.title, upload.chapter, upload.file)
    if (res.status === 'success') ElMessage.success('上传并处理成功')
    else ElMessage.error('处理失败：' + (res.error_msg || '未知错误'))
    upload.title = ''
    upload.chapter = ''
    upload.file = null
    loadDocs()
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    uploading.value = false
  }
}

async function onDelete(row: AdminDoc) {
  try {
    await ElMessageBox.confirm(`确定删除《${row.title}》及其全部切片？`, '确认删除', { type: 'warning' })
    await deleteDoc(row.id)
    ElMessage.success('已删除')
    loadDocs()
  } catch (e: any) {
    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)
  }
}

async function onBatchDelete() {
  const targets = docs.value.filter((d) => selectedIds.value.includes(d.id))
  if (!targets.length) return
  const names = targets.map((d) => `《${d.title}》`).join('、')
  try {
    await ElMessageBox.confirm(
      `确定批量删除以下 ${targets.length} 篇文档及其全部切片与向量：${names}？`,
      '批量删除确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  batchDeleting.value = true
  try {
    const res = await batchDeleteDocs(selectedIds.value)
    if (res.deleted.length) ElMessage.success(`已删除 ${res.deleted.length} 篇文档`)
    if (res.skipped.length) ElMessage.warning(`跳过 ${res.skipped.length} 篇：${res.skipped.map((s) => s.reason).join('、')}`)
    loadDocs()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    batchDeleting.value = false
  }
}

async function openChunks(row: AdminDoc) {
  drawer.title = row.title
  drawer.chunks = await listChunks(row.id)
  drawer.visible = true
}

async function doRetrieval() {
  if (!retrieval.query.trim()) {
    ElMessage.warning('请输入检索问题')
    return
  }
  retrieval.loading = true
  try {
    const res = await testRetrieval(retrieval.query, retrieval.courseId ?? null)
    retrieval.results = res.results || []
    retrieval.done = true
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    retrieval.loading = false
  }
}

onMounted(async () => {
  courses.value = await listAdminCourses()
  await loadDocs()
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.mb {
  margin-bottom: 16px;
}
.tip {
  color: var(--muted, #9c8a82);
  font-size: 13px;
}
.upload-form {
  margin-bottom: 0;
}
.hit {
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
  padding: 10px;
  margin-top: 10px;
  background: var(--mint-soft, #eef7f3);
}
.hit-head {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 4px;
}
.hit-content {
  white-space: pre-wrap;
  font-size: 13px;
}
.chunk {
  border-bottom: 1px solid var(--border-light, #efe8de);
  padding: 10px 0;
}
.chunk-head {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 4px;
}
.chunk-content {
  white-space: pre-wrap;
  font-size: 13px;
}
</style>
