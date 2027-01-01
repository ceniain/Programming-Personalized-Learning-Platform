<template>
  <div>
    <div class="head">
      <div>
        <div class="title-row">
          <img class="kg-star" :src="starImg" alt="" aria-hidden="true" />
          <h2 class="page-title">知识图谱</h2>
        </div>
        <div class="sub">节点颜色表示掌握度（深薄荷 ≥90 / 浅薄荷 30~89 / 奶粉色 &lt;30），大小与掌握度正相关；<b>点击任意节点即可进入该知识点的学习界面</b>。</div>
      </div>
      <el-button @click="$router.push(`/student/path/${courseId}`)">查看学习路径</el-button>
    </div>
    <div ref="chartRef" class="chart" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import * as echarts from 'echarts'
import { useRoute, useRouter } from 'vue-router'
import { getGraph } from '../../api/student'
import starImg from '../../assets/decor/star.webp'

const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.courseId)
const chartRef = ref<HTMLDivElement>()
let chart: echarts.ECharts | null = null

function sizeOf(m: number) {
  return 20 + m
}

function nodeStyle(m: number) {
  if (m >= 90) return { color: '#3f7c6a', borderColor: '#2f6b5a', borderWidth: 1.5 }
  if (m >= 30) return { color: '#a7c9be', borderColor: '#6fa495', borderWidth: 1.5 }
  return { color: '#fdd3d5', borderColor: '#c98b90', borderWidth: 1.5 }
}

function openKp(kpId: number, name: string) {
  router.push({ path: `/student/learn/${kpId}`, query: { kp_id: String(kpId), name } })
}

onMounted(async () => {
  const graph = await getGraph(courseId)
  chart = echarts.init(chartRef.value!)
  chart.setOption({
    tooltip: {
      formatter: (p: any) =>
        p.dataType === 'node'
          ? `${p.data.name}<br/>掌握度：${p.data.value}<br/><span style="color:#3f7c6a">点击进入学习 →</span>`
          : p.data.source + ' → ' + p.data.target,
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        label: { show: true, position: 'right', color: '#4a3b36' },
        data: graph.nodes.map((n) => ({
          id: String(n.id),
          name: n.name,
          value: n.mastery,
          symbolSize: sizeOf(n.mastery),
          itemStyle: nodeStyle(n.mastery),
        })),
        links: graph.edges.map((e) => ({
          source: String(e.from),
          target: String(e.to),
          lineStyle: { color: '#cfe3db', width: 1.4 },
        })),
        force: { repulsion: 260, edgeLength: 120 },
        emphasis: { focus: 'adjacency', itemStyle: { borderColor: '#775c55', borderWidth: 2 } },
      },
    ],
  })

  // 点击节点 → 跳转到该知识点的学习界面
  chart.on('click', (params: any) => {
    if (params.dataType === 'node' && params.data?.id) {
      openKp(Number(params.data.id), String(params.data.name || ''))
    }
  })
  // 悬停节点时鼠标变为手型，提示可点击
  chart.on('mouseover', (params: any) => {
    if (params.dataType === 'node') chart?.getZr().setCursorStyle('pointer')
  })
  chart.on('mouseout', () => {
    chart?.getZr().setCursorStyle('default')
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
.title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.kg-star {
  width: 26px;
  height: 26px;
  object-fit: contain;
  flex-shrink: 0;
}
.page-title {
  margin-top: 0;
  margin-bottom: 4px;
  color: var(--ink, #4a3b36);
}
.sub {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 8px;
}
.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.chart {
  height: 70vh;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: var(--radius-card, 6px);
}
</style>
