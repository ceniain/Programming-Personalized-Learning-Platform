<template>
  <div>
    <div class="head">
      <h2 class="page-title">课程方向</h2>
      <el-button type="primary" @click="openCreate">新增课程方向</el-button>
    </div>

    <el-table :data="courses" v-loading="loading" style="width: 100%">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="名称" />
      <el-table-column prop="code" label="编码" width="120" />
      <el-table-column label="默认语言" width="120">
        <template #default="{ row }">{{ langLabel(row.language) }}</template>
      </el-table-column>
      <el-table-column prop="description" label="简介" />
      <el-table-column prop="kp_count" label="知识点" width="90" />
      <el-table-column prop="question_count" label="题目" width="80" />
      <el-table-column label="操作" width="100">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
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
            <el-option label="C 语言" value="c" />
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
import { ElMessage } from 'element-plus'
import { listAdminCourses, createCourse, updateCourse, type AdminCourse } from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const editing = ref<AdminCourse | null>(null)
const saving = ref(false)
const form = ref({ name: '', code: '', language: 'python', description: '' })

function langLabel(lang: string) {
  return { python: 'Python', c: 'C 语言', none: '概念为主' }[lang] || lang
}

async function load() {
  loading.value = true
  try {
    courses.value = await listAdminCourses()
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
.page-title {
  margin-top: 0;
}
</style>
