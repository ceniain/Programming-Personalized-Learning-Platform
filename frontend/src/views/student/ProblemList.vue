<template>
  <div class="problems-page">
    <el-card>
      <template #header>
        <div class="header">
          <h2>编程题单</h2>
          <el-radio-group v-model="courseFilter" size="small" @change="load">
            <el-radio-button :value="undefined">全部</el-radio-button>
            <el-radio-button v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</el-radio-button>
          </el-radio-group>
        </div>
      </template>

      <el-table :data="problems" v-loading="loading" stripe>
        <el-table-column prop="id" label="题号" width="80" />
        <el-table-column label="题目" min-width="320">
          <template #default="{ row }">
            <router-link :to="`/student/code?question_id=${row.id}`" class="title-link">
              {{ row.title }}
            </router-link>
            <el-tag v-if="!row.has_test_cases" size="small" type="info" effect="plain" style="margin-left: 6px">自由练习</el-tag>
            <span v-if="row.passed_by_me" class="passed-wrap">
              <img class="passed-star" :src="starImg" alt="" aria-hidden="true" />
              <el-tag size="small" type="success" effect="plain">已通过</el-tag>
            </span>
          </template>
        </el-table-column>
        <el-table-column label="难度" width="100">
          <template #default="{ row }">
            <el-tag :type="diffType(row.difficulty_label)" size="small">{{ row.difficulty_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="语言" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ langLabel(row.language) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="通过率" width="100">
          <template #default="{ row }">
            <span v-if="row.pass_rate !== null">{{ row.pass_rate }}%</span>
            <el-tag v-else size="small" type="info" effect="plain">暂无</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120">
          <template #default="{ row }">
            <router-link :to="`/student/code?question_id=${row.id}`">
              <el-button size="small" type="primary">去刷题</el-button>
            </router-link>
          </template>
        </el-table-column>
        <template #empty>
          <div class="table-empty">
            <img :src="succulentImg" alt="" aria-hidden="true" />
            <span>暂无符合条件的编程题</span>
          </div>
        </template>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { listProblems, listCourses, type ProblemItem, type Course } from '../../api/student'
import starImg from '../../assets/decor/star.webp'
import succulentImg from '../../assets/decor/succulent.webp'

const problems = ref<ProblemItem[]>([])
const courses = ref<Course[]>([])
const courseFilter = ref<number | undefined>(undefined)
const loading = ref(false)

function diffType(label: string) {
  if (label === '简单') return 'success'
  if (label === '中等') return 'warning'
  return 'danger'
}

function langLabel(lang: string | null) {
  return (
    { python: 'Python', python3: 'Python3', c: 'C', cpp: 'C++', java: 'Java', javascript: 'JavaScript', typescript: 'TypeScript', csharp: 'C#' }[lang || ''] || lang || '-'
  )
}

async function load() {
  loading.value = true
  try {
    problems.value = await listProblems(courseFilter.value)
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  courses.value = await listCourses()
  await load()
})
</script>

<style scoped>
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.header h2 {
  margin: 0;
  font-size: 18px;
}
.passed-wrap {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 6px;
  vertical-align: middle;
}
.passed-star {
  width: 16px;
  height: 16px;
  object-fit: contain;
}
.table-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 14px 0;
  color: var(--muted, #9c8a82);
  font-size: 13px;
}
.table-empty img {
  width: 56px;
  height: auto;
  opacity: 0.92;
}
.title-link {
  color: var(--mint-deep, #3f7c6a);
  text-decoration: none;
  font-weight: 500;
}
.title-link:hover {
  color: var(--mint-dark, #2f6b5a);
  text-decoration: underline;
}
</style>
