<template>
  <div>
    <h2 class="page-title">学情画像</h2>

    <el-row :gutter="16">
      <el-col :span="16">
        <el-card>
          <template #header><b>知识掌握度雷达图</b></template>
          <div ref="radarRef" class="radar" />
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card class="mb">
          <template #header><b>学习概览</b></template>
          <div class="stat">连续学习天数：<b>{{ profile?.streak_days || 0 }}</b> 天</div>
          <div class="stat">已选方向：<b>{{ enrolledCourses.length }}</b> 门</div>
          <div class="stat">今日待复习：<b>{{ profile?.review_today.length || 0 }}</b> 项</div>
        </el-card>

        <el-card>
          <template #header><b>各方向进度</b></template>
          <div v-for="p in profile?.progress || []" :key="p.course_id" class="progress-item">
            <div class="progress-label">
              {{ p.course_name }}
              <span class="progress-sub">已学 {{ p.started }}/{{ p.total }} · 已掌握 {{ p.mastered }}</span>
            </div>
            <el-progress :percentage="p.avg_mastery ?? 0" :color="colorOf(p.avg_mastery ?? 0)" />
            <div class="progress-sub">已学知识点平均掌握度 {{ p.avg_mastery ?? 0 }}%（掌握度 ≥90 计为已掌握）</div>
          </div>
          <div v-if="!profile?.progress?.length" class="empty">尚未选择方向</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card class="mt">
      <template #header><b>知识点掌握度明细</b></template>
      <el-table :data="kpList" style="width: 100%">
        <el-table-column prop="name" label="知识点" />
        <el-table-column label="掌握度" width="260">
          <template #default="{ row }">
            <el-progress :percentage="row.mastery" :color="colorOf(row.mastery)" />
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card class="mt">
      <template #header><b>错题本</b></template>
      <el-empty v-if="!profile?.mistakes?.length" description="暂无错题" />
      <el-collapse v-else>
        <el-collapse-item v-for="m in profile.mistakes" :key="m.id" :title="`${m.language} · ${m.created_at || ''}`">
          <pre class="code">{{ m.code }}</pre>
          <pre v-if="m.stderr" class="err">{{ m.stderr }}</pre>
        </el-collapse-item>
      </el-collapse>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import * as echarts from 'echarts'
import { listCourses, getGraph, getProfile, type ProfileData } from '../../api/student'

const profile = ref<ProfileData | null>(null)
const enrolledCourses = ref<{ id: number; name: string }[]>([])
const kpList = ref<{ name: string; mastery: number }[]>([])
const radarRef = ref<HTMLDivElement>()
let radar: echarts.ECharts | null = null

function colorOf(m: number) {
  return m >= 90 ? '#67c23a' : m >= 30 ? '#e6a23c' : '#909399'
}

onMounted(async () => {
  profile.value = await getProfile()
  const courses = await listCourses()
  enrolledCourses.value = courses.filter((c) => c.enrolled).map((c) => ({ id: c.id, name: c.name }))

  const allNodes: { name: string; mastery: number }[] = []
  for (const c of enrolledCourses.value) {
    const graph = await getGraph(c.id)
    allNodes.push(...graph.nodes.map((n) => ({ name: n.name, mastery: n.mastery })))
  }
  kpList.value = allNodes

  const radarIndicators = allNodes.slice(0, 12).map((n) => ({ name: n.name, max: 100 }))
  if (radarIndicators.length) {
    radar = echarts.init(radarRef.value!)
    radar.setOption({
      tooltip: {},
      radar: {
        indicator: radarIndicators,
        radius: '65%',
      },
      series: [
        {
          type: 'radar',
          data: [
            {
              value: radarIndicators.map((_, i) => allNodes[i].mastery),
              name: '掌握度',
              areaStyle: { opacity: 0.3 },
            },
          ],
        },
      ],
    })
  }
})

onBeforeUnmount(() => {
  radar?.dispose()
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
.radar {
  height: 420px;
}
.stat {
  margin-bottom: 8px;
  color: #555;
}
.progress-item {
  margin-bottom: 12px;
}
.progress-label {
  margin-bottom: 4px;
  font-size: 13px;
}
.progress-sub {
  font-size: 11px;
  color: #909399;
  margin-left: 4px;
}
.empty {
  color: #bbb;
}
.code,
.err {
  white-space: pre-wrap;
  font-family: Consolas, monospace;
  font-size: 12px;
}
.err {
  color: #f56c6c;
}
</style>
