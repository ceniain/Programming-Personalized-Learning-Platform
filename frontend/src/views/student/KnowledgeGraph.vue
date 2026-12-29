<template>
  <div>
    <div class="head">
      <h2 class="page-title">知识图谱</h2>
      <el-button @click="$router.push(`/student/path/${courseId}`)">查看学习路径</el-button>
    </div>
    <div ref="chartRef" class="chart" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import * as echarts from 'echarts'
import { useRoute } from 'vue-router'
import { getGraph } from '../../api/student'

const route = useRoute()
const courseId = Number(route.params.courseId)
const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

function sizeOf(m: number) {
  return 20 + m
}

onMounted(async () => {
  const graph = await getGraph(courseId)
  chart = echarts.init(chartRef.value!)
  chart.setOption({
    tooltip: { formatter: (p: any) => (p.dataType === 'node' ? `${p.data.name}<br/>掌握度：${p.data.value}` : p.data.source + ' → ' + p.data.target) },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        label: { show: true, position: 'right' },
        data: graph.nodes.map((n) => ({
          id: String(n.id),
          name: n.name,
          value: n.mastery,
          symbolSize: sizeOf(n.mastery),
          itemStyle: { color: n.mastery >= 90 ? '#67c23a' : n.mastery >= 30 ? '#e6a23c' : '#909399' },
        })),
        links: graph.edges.map((e) => ({ source: String(e.from), target: String(e.to) })),
        force: { repulsion: 260, edgeLength: 120 },
        emphasis: { focus: 'adjacency' },
      },
    ],
  })
  window.addEventListener('resize', onResize)
})

function onResize() {
  chart?.resize()
}

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart?.dispose()
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.chart {
  height: 70vh;
  background: #fff;
  border-radius: 8px;
}
</style>
