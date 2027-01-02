<template>
  <el-card v-loading="loading">
    <template #header>
      <div class="panel-head">
        <b>学习目标</b>
        <span class="panel-sub">目标与进度会同步显示在学生首页</span>
      </div>
    </template>
    <div class="progress-grid">
      <div class="progress-box">
        <div class="pb-head">
          <span>今日刷题目标</span>
          <b>{{ data?.progress.daily_done ?? 0 }} / {{ form.daily_target }} 题</b>
        </div>
        <el-progress :percentage="pct(data?.progress.daily_done ?? 0, form.daily_target)" :stroke-width="10" :show-text="false" />
        <div class="pb-tip">按今日作答过的不同题目数统计</div>
      </div>
      <div class="progress-box">
        <div class="pb-head">
          <span>本周学习天数</span>
          <b>{{ data?.progress.weekly_done ?? 0 }} / {{ form.weekly_target }} 天</b>
        </div>
        <el-progress :percentage="pct(data?.progress.weekly_done ?? 0, form.weekly_target)" :stroke-width="10" :show-text="false" />
        <div class="pb-tip">按本周（周一至周日）有作答或代码运行的日期统计</div>
      </div>
    </div>
    <el-form label-width="110px" class="goal-form" @submit.prevent>
      <el-form-item label="每日题目目标">
        <el-input-number v-model="form.daily_target" :min="1" :max="50" />
        <span class="form-tip">1~50 题</span>
      </el-form-item>
      <el-form-item label="每周学习天数">
        <el-input-number v-model="form.weekly_target" :min="1" :max="7" />
        <span class="form-tip">1~7 天</span>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="saving" @click="save">保存目标</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getPreferences, updatePreferences, type PreferencesData } from '../../api/student'

const loading = ref(true)
const saving = ref(false)
const data = ref<PreferencesData | null>(null)
const form = reactive({ daily_target: 5, weekly_target: 5 })

function pct(done: number, target: number) {
  if (!target) return 0
  return Math.min(100, Math.round((done / target) * 100))
}

onMounted(async () => {
  try {
    const res = await getPreferences()
    data.value = res
    form.daily_target = res.daily_target
    form.weekly_target = res.weekly_target
  } catch (e: any) {
    ElMessage.error(e.message || '学习目标加载失败')
  } finally {
    loading.value = false
  }
})

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const res = await updatePreferences({ daily_target: form.daily_target, weekly_target: form.weekly_target })
    data.value = res
    form.daily_target = res.daily_target
    form.weekly_target = res.weekly_target
    ElMessage.success('学习目标已保存')
  } catch (e: any) {
    ElMessage.error(e.message || '学习目标保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.panel-sub {
  font-size: 12px;
  font-weight: 400;
  color: var(--muted, #9c8a82);
}
.progress-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.progress-box {
  padding: 14px 16px;
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
  background: var(--mint-soft, #eef7f3);
}
.pb-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 13px;
  color: var(--brown, #775c55);
}
.pb-head b {
  color: var(--mint-dark, #2f6b5a);
}
.pb-tip {
  margin-top: 8px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.goal-form {
  max-width: 460px;
}
.form-tip {
  margin-left: 10px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
@media (max-width: 640px) {
  .progress-grid {
    grid-template-columns: 1fr;
  }
}
</style>
