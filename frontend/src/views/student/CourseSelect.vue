<template>
  <div>
    <h2 class="page-title">选择学习方向</h2>
    <p class="tip">可勾选一个或多个方向，系统将按所选方向分别出题测评并生成个性化学习路径。</p>

    <el-row :gutter="16">
      <el-col v-for="c in courses" :key="c.id" :span="12">
        <el-card class="course" :class="{ active: selected.includes(c.id) }" @click="toggle(c.id)">
          <el-checkbox :model-value="selected.includes(c.id)" @click.stop="toggle(c.id)">
            <span class="name">{{ c.name }}</span>
          </el-checkbox>
          <div class="desc">{{ c.description }}</div>
          <el-tag size="small" :type="langType(c.language)">{{ langLabel(c.language) }}</el-tag>
        </el-card>
      </el-col>
    </el-row>

    <div class="actions">
      <el-button type="primary" :loading="saving" @click="save">保存我的方向</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { listCourses, enroll, type Course } from '../../api/student'

const router = useRouter()
const courses = ref<Course[]>([])
const selected = ref<number[]>([])
const saving = ref(false)

onMounted(async () => {
  courses.value = await listCourses()
  selected.value = courses.value.filter((c) => c.enrolled).map((c) => c.id)
})

function toggle(id: number) {
  const i = selected.value.indexOf(id)
  if (i >= 0) selected.value.splice(i, 1)
  else selected.value.push(id)
}

function langLabel(lang: string) {
  return (
    { python: 'Python', python3: 'Python3', c: 'C 语言', cpp: 'C++', java: 'Java', javascript: 'JavaScript', typescript: 'TypeScript', csharp: 'C#', none: '概念为主' }[lang] || lang
  )
}

function langType(lang: string) {
  return { python: 'success', c: 'warning', cpp: 'warning', java: 'danger', none: 'info' }[lang] as any
}

async function save() {
  if (selected.value.length === 0) {
    ElMessage.warning('请至少选择一个方向')
    return
  }
  saving.value = true
  try {
    await enroll(selected.value)
    ElMessage.success('已保存，请进入对应方向完成入学测评')
    router.push('/student/dashboard')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.page-title {
  margin-top: 0;
  color: var(--ink, #4a3b36);
}
.tip {
  color: var(--brown, #775c55);
  font-size: 13px;
  margin-bottom: 16px;
}
.course {
  cursor: pointer;
  margin-bottom: 16px;
  border-radius: var(--radius-card, 6px);
  transition: border-color 0.18s ease, background-color 0.18s ease;
}
.course:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.course.active {
  border-color: var(--mint-deep, #3f7c6a);
  background: var(--mint-soft, #eef7f3);
  box-shadow: inset 3px 0 0 var(--mint-deep, #3f7c6a);
}
.name {
  font-weight: 600;
  color: var(--ink, #4a3b36);
}
.desc {
  color: var(--brown, #775c55);
  font-size: 13px;
  margin: 8px 0;
}
.actions {
  margin-top: 16px;
}
</style>
