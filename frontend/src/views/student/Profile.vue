<template>
  <div>
    <div class="page-head-row">
      <h2 class="page-title">学情画像</h2>
      <el-button type="primary" plain @click="$router.push({ path: '/student/generate', query: { mode: 'weak' } })">
        针对薄弱点智能出题
      </el-button>
    </div>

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
      <template #header><b>学习行为诊断</b></template>
      <template v-if="behavior?.latest">
        <div class="stat">
          最近卡壳类型：
          <el-tag :type="behaviorTagType(behavior.latest.behavior?.type || behavior.latest.behavior_type)">
            {{ behavior.latest.behavior?.label || behavior.latest.behavior_label }}
          </el-tag>
          <span v-if="behavior.latest.run_seq" class="behavior-sub">连续第 {{ behavior.latest.run_seq }} 次运行</span>
          <span v-if="behavior.latest.diff_span != null" class="behavior-sub">
            代码改动 {{ Math.round(behavior.latest.diff_span * 100) }}%
          </span>
        </div>
        <div class="behavior-advice">建议：{{ behavior.latest.behavior?.advice || behavior.latest.advice }}</div>
        <div class="behavior-stats">
          <el-tag v-for="s in behavior.stats" :key="s.type" size="small" effect="plain" :type="behaviorTagType(s.type)">
            {{ s.label }} {{ s.count }}
          </el-tag>
        </div>
        <el-table :data="behavior.recent" size="small" style="margin-top: 10px">
          <el-table-column prop="created_at" label="时间" width="180" />
          <el-table-column prop="language" label="语言" width="90" />
          <el-table-column label="诊断" width="120">
            <template #default="{ row }">
              <el-tag size="small" :type="behaviorTagType(row.behavior_type)">{{ row.behavior_label }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="run_seq" label="连续运行" width="90" />
          <el-table-column label="改动跨度" width="100">
            <template #default="{ row }">
              {{ row.diff_span != null ? Math.round(row.diff_span * 100) + '%' : '-' }}
            </template>
          </el-table-column>
        </el-table>
      </template>
      <el-empty v-else description="暂无运行记录，去在线 IDE 运行代码后生成诊断" />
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
import { listCourses, getGraph, getProfile, getBehavior, type BehaviorSummary, type ProfileData } from '../../api/student'

const profile = ref<ProfileData | null>(null)
const behavior = ref<BehaviorSummary | null>(null)

function behaviorTagType(type?: string) {
  return (
    { syntax: 'danger', logic: 'warning', concept: 'primary', blind: 'danger', normal: 'success', initial: 'info' }[
      type || ''
    ] || 'info'
  )
}
const enrolledCourses = ref<{ id: number; name: string }[]>([])
const kpList = ref<{ name: string; mastery: number }[]>([])
const radarRef = ref<HTMLDivElement>()
let radar: echarts.ECharts | null = null

function colorOf(m: number) {
  return m >= 90 ? '#3f7c6a' : m >= 30 ? '#6fa495' : '#d98b92'
}

onMounted(async () => {
  profile.value = await getProfile()
  try {
    behavior.value = await getBehavior()
  } catch {
    behavior.value = null
  }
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
              itemStyle: { color: '#3f7c6a' },
              lineStyle: { color: '#3f7c6a' },
              areaStyle: { opacity: 0.3, color: '#d5eae3' },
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
.page-head-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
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
  color: var(--brown, #775c55);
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
  color: var(--muted, #9c8a82);
  margin-left: 4px;
}
.empty {
  color: var(--muted, #9c8a82);
}
.behavior-sub {
  margin-left: 10px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.behavior-advice {
  margin: 8px 0;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.behavior-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.code,
.err {
  white-space: pre-wrap;
  font-family: Consolas, monospace;
  font-size: 12px;
}
.err {
  color: var(--el-color-danger, #b4575d);
}
</style>
