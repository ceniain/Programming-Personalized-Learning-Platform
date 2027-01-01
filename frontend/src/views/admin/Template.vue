<template>
  <div>
    <div class="head">
      <h2 class="page-title">路径模板</h2>
      <el-select v-model="courseId" placeholder="选择课程" style="width: 220px" @change="load">
        <el-option v-for="c in courses" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
    </div>

    <el-alert
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 12px"
      title="路径模板决定学生生成学习路径时知识点的先后顺序；系统已为每门课程预置包含全部知识点的标准模板，可按需调整顺序。"
    />

    <el-row :gutter="16" v-if="courseId">
      <el-col :span="14">
        <el-card>
          <template #header>
            <div class="card-head">
              <b>模板节点顺序（已加入 {{ sequence.length }} / {{ kps.length }} 个知识点）</b>
              <div class="head-actions">
                <el-input v-model="templateName" placeholder="模板名称" style="width: 180px" />
                <el-button type="primary" :loading="saving" @click="save">保存模板</el-button>
              </div>
            </div>
          </template>
          <el-empty
            v-if="sequence.length === 0"
            :description="kps.length ? '模板为空，请从右侧「可选知识点」中把知识点加入模板' : '该课程暂无知识点，请先到「知识图谱」页添加知识点'"
          />
          <div v-for="(kpId, i) in sequence" :key="kpId" class="seq-item">
            <span class="seq-order">{{ i + 1 }}</span>
            <span class="seq-name">{{ kpName(kpId) }}</span>
            <div class="seq-actions">
              <el-button size="small" :disabled="i === 0" @click="move(i, -1)">上移</el-button>
              <el-button size="small" :disabled="i === sequence.length - 1" @click="move(i, 1)">下移</el-button>
              <el-button size="small" type="danger" @click="sequence.splice(i, 1)">移除</el-button>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card>
          <template #header>
            <div class="card-head">
              <b>可选知识点（未加入 {{ unusedKps.length }}）</b>
              <el-button v-if="unusedKps.length" size="small" @click="addAll">全部加入</el-button>
            </div>
          </template>
          <el-empty v-if="kps.length === 0" :image-size="70" description="该课程暂无知识点，请先到「知识图谱」页添加" />
          <el-alert
            v-else-if="unusedKps.length === 0"
            type="success"
            :closable="false"
            show-icon
            :title="`全部 ${kps.length} 个知识点均已在模板中，可在左侧调整顺序或移除`"
          />
          <el-table v-else :data="unusedKps" size="small">
            <el-table-column prop="name" label="知识点" />
            <el-table-column prop="difficulty" label="难度" width="70" />
            <el-table-column width="90">
              <template #default="{ row }">
                <el-button size="small" type="primary" @click="addToSeq(row.id)">加入</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  listAdminCourses,
  listKps,
  getTemplate,
  saveTemplate,
  type AdminCourse,
  type AdminKp,
} from '../../api/admin'

const courses = ref<AdminCourse[]>([])
const courseId = ref<number | undefined>(undefined)
const kps = ref<AdminKp[]>([])
const sequence = ref<number[]>([])
const templateName = ref('')
const saving = ref(false)

const unusedKps = computed(() => kps.value.filter((k) => !sequence.value.includes(k.id)))

function kpName(id: number) {
  return kps.value.find((k) => k.id === id)?.name || `#${id}`
}

async function load() {
  if (!courseId.value) return
  kps.value = await listKps(courseId.value)
  const tpl = await getTemplate(courseId.value)
  sequence.value = tpl.node_sequence || []
  templateName.value = tpl.name || ''
}

function addToSeq(id: number) {
  sequence.value.push(id)
}

function addAll() {
  for (const k of unusedKps.value) {
    sequence.value.push(k.id)
  }
}

function move(index: number, delta: number) {
  const target = index + delta
  const tmp = sequence.value[index]
  sequence.value[index] = sequence.value[target]
  sequence.value[target] = tmp
}

async function save() {
  if (!courseId.value) return
  saving.value = true
  try {
    await saveTemplate(courseId.value, { name: templateName.value, node_sequence: sequence.value })
    ElMessage.success('模板已保存')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    saving.value = false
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
  gap: 8px;
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.seq-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 4px;
  border-bottom: 1px solid var(--border-light, #efe8de);
}
.seq-order {
  width: 24px;
  height: 24px;
  border-radius: 2px;
  background: var(--mint, #d5eae3);
  color: var(--mint-dark, #2f6b5a);
  font-weight: 600;
  text-align: center;
  line-height: 24px;
  font-size: 12px;
}
.seq-name {
  flex: 1;
}
</style>
