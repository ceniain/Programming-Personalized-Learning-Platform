<template>
  <div>
    <div class="head">
      <h2 class="page-title">课程方向</h2>
      <div class="head-actions">
        <el-button type="danger" plain :disabled="!selectedIds.length" :loading="batchDeleting" @click="batchRemove">
          批量删除{{ selectedIds.length ? `（${selectedIds.length}）` : '' }}
        </el-button>
        <el-button type="primary" @click="openCreate">新增课程方向</el-button>
      </div>
    </div>

    <el-alert
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 12px"
      title="可勾选多门自建课程后批量删除；系统核心课程（Python / C / 数据结构 / 计算机网络）受保护，不可勾选与删除。"
    />

    <el-table :data="courses" v-loading="loading" style="width: 100%" @selection-change="onSelectionChange">
      <el-table-column type="selection" width="48" :selectable="isSelectable" />
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="名称" />
      <el-table-column prop="code" label="编码" width="120" />
      <el-table-column label="默认语言" width="120">
        <template #default="{ row }">{{ langLabel(row.language) }}</template>
      </el-table-column>
      <el-table-column prop="description" label="简介" />
      <el-table-column prop="kp_count" label="知识点" width="90" />
      <el-table-column prop="question_count" label="题目" width="80" />
      <el-table-column label="操作" width="160">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" type="danger" :disabled="isCore(row)" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialogVisible" :title="editing ? '编辑课程' : '新增课程方向'" width="480px">
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="编码" v-if="!editing">
          <el-input v-model="form.code" placeholder="唯一编码，如 java" />
        </el-form-item>
        <el-form-item label="默认语言">
          <el-select v-model="form.language">
            <el-option label="Python" value="python" />
            <el-option label="Python3" value="python3" />
            <el-option label="C 语言" value="c" />
            <el-option label="C++" value="cpp" />
            <el-option label="Java" value="java" />
            <el-option label="JavaScript" value="javascript" />
            <el-option label="TypeScript" value="typescript" />
            <el-option label="C#" value="csharp" />
            <el-option label="概念为主（无代码）" value="none" />
          </el-select>
        </el-form-item>
        <el-form-item label="简介">
          <el-input v-model="form.description" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listAdminCourses,
  createCourse,
  updateCourse,
  deleteCourse,
  batchDeleteCourses,
  type AdminCourse,
} from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const editing = ref<AdminCourse | null>(null)
const saving = ref(false)
const form = ref({ name: '', code: '', language: 'python', description: '' })
const selectedIds = ref<number[]>([])
const batchDeleting = ref(false)

function langLabel(lang: string) {
  return (
    { python: 'Python', python3: 'Python3', c: 'C 语言', cpp: 'C++', java: 'Java', javascript: 'JavaScript', typescript: 'TypeScript', csharp: 'C#', none: '概念为主' }[lang] || lang
  )
}

function isCore(row: AdminCourse) {
  return ['python', 'c', 'ds', 'net'].includes(row.code)
}

function isSelectable(row: AdminCourse) {
  return !isCore(row)
}

function onSelectionChange(rows: AdminCourse[]) {
  selectedIds.value = rows.map((r) => r.id)
}

async function remove(row: AdminCourse) {
  try {
    await ElMessageBox.confirm(
      `确认删除课程「${row.name}」？该操作会级联删除其下所有知识点、题目、学习路径与知识库文档，不可恢复。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteCourse(row.id)
    ElMessage.success('已删除')
    load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}

async function batchRemove() {
  const targets = courses.value.filter((c) => selectedIds.value.includes(c.id))
  if (!targets.length) return
  const names = targets.map((c) => `「${c.name}」`).join('、')
  try {
    await ElMessageBox.confirm(
      `确认批量删除以下 ${targets.length} 门课程：${names}？将级联删除其下所有知识点、题目、学习路径与知识库文档，不可恢复。`,
      '批量删除确认',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  batchDeleting.value = true
  try {
    const res = await batchDeleteCourses(selectedIds.value)
    if (res.deleted.length) {
      ElMessage.success(`已删除 ${res.deleted.length} 门课程`)
    }
    if (res.skipped.length) {
      ElMessage.warning(`跳过 ${res.skipped.length} 门：${res.skipped.map((s) => s.reason).join('、')}`)
    }
    selectedIds.value = []
    load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    batchDeleting.value = false
  }
}

async function load() {
  loading.value = true
  try {
    courses.value = await listAdminCourses()
    selectedIds.value = []
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editing.value = null
  form.value = { name: '', code: '', language: 'python', description: '' }
  dialogVisible.value = true
}

function openEdit(row: AdminCourse) {
  editing.value = row
  form.value = { name: row.name, code: row.code, language: row.language, description: row.description || '' }
  dialogVisible.value = true
}

async function save() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请输入课程名称')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await updateCourse(editing.value.id, { name: form.value.name, language: form.value.language, description: form.value.description })
    } else {
      if (!form.value.code.trim()) {
        ElMessage.warning('请输入课程编码')
        return
      }
      await createCourse(form.value)
    }
    ElMessage.success('保存成功')
    dialogVisible.value = false
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.head-actions {
  display: flex;
  gap: 8px;
}
.page-title {
  margin-top: 0;
}
</style>
