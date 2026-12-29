<template>
  <div>
    <div class="head">
      <h2 class="page-title">知识图谱管理</h2>
      <el-select v-model="courseId" placeholder="选择课程" style="width: 220px" @change="load">
        <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
    </div>

    <el-row :gutter="16">
      <el-col :span="12">
        <el-card>
          <template #header>
            <div class="card-head">
              <b>知识点（{{ kps.length }}）</b>
              <el-button size="small" type="primary" @click="openKpDialog()">新增知识点</el-button>
            </div>
          </template>
          <el-table :data="kps" v-loading="loading" size="small">
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="name" label="名称" />
            <el-table-column prop="difficulty" label="难度" width="70" />
            <el-table-column label="操作" width="140">
              <template #default="{ row }">
                <el-button size="small" @click="openKpDialog(row)">编辑</el-button>
                <el-button size="small" type="danger" @click="onDeleteKp(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card>
          <template #header>
            <div class="card-head">
              <b>图谱关系（{{ relations.length }}）</b>
            </div>
          </template>
          <el-form :inline="true" class="rel-form">
            <el-form-item label="前置">
              <el-select v-model="relForm.from" placeholder="起点" style="width: 130px">
                <el-option v-for="k in kps" :key="k.id" :label="k.name" :value="k.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="后继">
              <el-select v-model="relForm.to" placeholder="终点" style="width: 130px">
                <el-option v-for="k in kps" :key="k.id" :label="k.name" :value="k.id" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-select v-model="relForm.type" style="width: 110px">
                <el-option label="前置依赖" value="prereq" />
                <el-option label="相关关联" value="related" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" size="small" @click="addRelation">添加关系</el-button>
            </el-form-item>
          </el-form>
          <el-table :data="relations" size="small">
            <el-table-column label="起点" width="140">
              <template #default="{ row }">{{ kpName(row.from_kp_id) }}</template>
            </el-table-column>
            <el-table-column label="终点" width="140">
              <template #default="{ row }">{{ kpName(row.to_kp_id) }}</template>
            </el-table-column>
            <el-table-column label="类型" width="90">
              <template #default="{ row }">{{ row.relation_type === 'prereq' ? '前置' : '相关' }}</template>
            </el-table-column>
            <el-table-column label="操作">
              <template #default="{ row }">
                <el-button size="small" type="danger" @click="onDeleteRel(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="kpDialog.visible" :title="kpDialog.id ? '编辑知识点' : '新增知识点'" width="440px">
      <el-form label-width="70px">
        <el-form-item label="名称">
          <el-input v-model="kpDialog.name" />
        </el-form-item>
        <el-form-item label="难度">
          <el-input-number v-model="kpDialog.difficulty" :min="1" :max="5" />
        </el-form-item>
        <el-form-item label="简述">
          <el-input v-model="kpDialog.summary" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="kpDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="saveKp">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listAdminCourses,
  listKps,
  createKp,
  updateKp,
  deleteKp,
  listRelations,
  createRelation,
  deleteRelation,
  type AdminCourse,
  type AdminKp,
  type AdminRelation,
} from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const courseId = ref<number | undefined>(undefined)
const kps = ref<AdminKp[]>([])
const relations = ref<AdminRelation[]>([])
const loading = ref(false)

const relForm = reactive({ from: undefined as number | undefined, to: undefined as number | undefined, type: 'prereq' })
const kpDialog = reactive({ visible: false, id: 0, name: '', difficulty: 1, summary: '' })

function kpName(id: number) {
  return kps.value.find((k) => k.id === id)?.name || `#${id}`
}

async function load() {
  if (!courseId.value) return
  loading.value = true
  try {
    kps.value = await listKps(courseId.value)
    relations.value = await listRelations(courseId.value)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function openKpDialog(row?: AdminKp) {
  kpDialog.id = row?.id || 0
  kpDialog.name = row?.name || ''
  kpDialog.difficulty = row?.difficulty || 1
  kpDialog.summary = row?.summary || ''
  kpDialog.visible = true
}

async function saveKp() {
  if (!kpDialog.name.trim() || !courseId.value) {
    ElMessage.warning('请输入知识点名称')
    return
  }
  try {
    if (kpDialog.id) {
      await updateKp(kpDialog.id, { name: kpDialog.name, difficulty: kpDialog.difficulty, summary: kpDialog.summary })
    } else {
      await createKp({ course_id: courseId.value, name: kpDialog.name, difficulty: kpDialog.difficulty, summary: kpDialog.summary })
    }
    ElMessage.success('已保存')
    kpDialog.visible = false
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function onDeleteKp(row: AdminKp) {
  try {
    await ElMessageBox.confirm(`删除知识点「${row.name}」将同时删除其相关关系与路径节点，确定继续？`, '确认删除', { type: 'warning' })
    await deleteKp(row.id)
    ElMessage.success('已删除')
    load()
  } catch (e: any) {
    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)
  }
}

async function addRelation() {
  if (!relForm.from || !relForm.to) {
    ElMessage.warning('请选择起点和终点知识点')
    return
  }
  try {
    await createRelation({ from_kp_id: relForm.from, to_kp_id: relForm.to, relation_type: relForm.type })
    ElMessage.success('已添加')
    relForm.from = undefined
    relForm.to = undefined
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function onDeleteRel(row: AdminRelation) {
  try {
    await deleteRelation(row.id)
    ElMessage.success('已删除')
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

onMounted(async () => {
  courses.value = await listAdminCourses()
  if (courses.value.length) {
    courseId.value = courses.value[0].id
    load()
  }
})
</script>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.page-title {
  margin-top: 0;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.rel-form {
  margin-bottom: 8px;
}
</style>
