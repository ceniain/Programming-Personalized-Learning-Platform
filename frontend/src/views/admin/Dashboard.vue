<template>
  <div>
    <h2 class="page-title">数据看板</h2>

    <el-row :gutter="16" class="mb">
      <el-col :span="6" v-for="card in cards" :key="card.label">
        <el-card class="stat-card">
          <div class="stat-value">{{ card.value }}</div>
          <div class="stat-label">{{ card.label }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16">
      <el-col :span="16">
        <el-card>
          <template #header><b>近 7 天活跃趋势</b></template>
          <div ref="trendRef" class="chart" />
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card>
          <template #header><b>Guardian 校验分布</b></template>
          <div ref="guardRef" class="chart" />
        </el-card>
      </el-col>
    </el-row>

    <el-card class="mt">
      <template #header><b>各课程资源概览</b></template>
      <el-table :data="stats?.per_course || []" style="width: 100%">
        <el-table-column prop="name" label="课程方向" />
        <el-table-column prop="kp_count" label="知识点数" width="120" />
        <el-table-column prop="question_count" label="题目数" width="120" />
        <el-table-column prop="doc_count" label="知识库文档数" width="140" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { getStatsOverview, type StatsOverview } from '../../api/admin'

const stats = ref<StatsOverview | null>(null)
const trendRef = ref<HTMLDivElement>()
const guardRef = ref<HTMLDivElement>()
let trendChart: echarts.ECharts | null = null
let guardChart: echarts.ECharts | null = null

const cards = computed(() => [
  { label: '注册学生数', value: stats.value?.total_students ?? 0 },
  { label: '今日活跃用户', value: stats.value?.today_active ?? 0 },
  { label: '累计问答数', value: stats.value?.total_qa ?? 0 },
  { label: '累计代码运行数', value: stats.value?.total_code_runs ?? 0 },
  { label: '课程方向数', value: stats.value?.total_courses ?? 0 },
  { label: '知识库文档数', value: stats.value?.total_documents ?? 0 },
  { label: '知识切片数', value: stats.value?.total_chunks ?? 0 },
  { label: '题库题目数', value: stats.value?.total_questions ?? 0 },
])

onMounted(async () => {
  stats.value = await getStatsOverview()
  const daily = stats.value.daily

  trendChart = echarts.init(trendRef.value!)
  const palette = ['#3f7c6a', '#775c55', '#b07a3c', '#c98b90', '#6fa495', '#b3a29a']
  trendChart.setOption({
    color: palette,
    tooltip: { trigger: 'axis' },
    legend: { data: ['问答数', '代码运行数', '新增用户'] },
    xAxis: { type: 'category', data: daily.map((d) => d.date.slice(5)) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [
      { name: '问答数', type: 'line', smooth: true, data: daily.map((d) => d.qa) },
      { name: '代码运行数', type: 'line', smooth: true, data: daily.map((d) => d.runs) },
      { name: '新增用户', type: 'line', smooth: true, data: daily.map((d) => d.new_users) },
    ],
  })

  const guardStats = stats.value.guard_stats || {}
  const labels: Record<string, string> = { passed: '通过', regenerated: '重生成', fallback: '降级', unknown: '未知' }
  guardChart = echarts.init(guardRef.value!)
  guardChart.setOption({
    color: palette,
    tooltip: { trigger: 'item' },
    legend: { bottom: 0 },
    series: [
      {
        type: 'pie',
        radius: ['40%', '65%'],
        data: Object.entries(guardStats).map(([k, v]) => ({ name: labels[k] || k, value: v })),
      },
    ],
  })

  window.addEventListener('resize', onResize)
})

function onResize() {
  trendChart?.resize()
  guardChart?.resize()
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  trendChart?.dispose()
  guardChart?.dispose()
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.mb {
  margin-bottom: 16px;
}
.mt {
  margin-top: 16px;
}
.stat-card {
  text-align: center;
  margin-bottom: 12px;
}
.stat-value {
  font-size: 26px;
  font-weight: 700;
  color: var(--mint-dark, #2f6b5a);
}
.stat-label {
  color: var(--brown, #775c55);
  font-size: 13px;
  margin-top: 6px;
}
.chart {
  height: 300px;
}
</style>
