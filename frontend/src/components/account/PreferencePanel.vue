<template>
  <el-card v-loading="loading">
    <template #header>
      <div class="panel-head">
        <b>偏好设置</b>
        <span class="panel-sub">调整 AI 回答风格与页面装饰显示</span>
      </div>
    </template>
    <el-form label-width="110px" @submit.prevent>
      <el-form-item label="AI 回答风格">
        <el-radio-group v-model="form.ai_style" class="style-group">
          <el-radio value="concise" border>简洁高效</el-radio>
          <el-radio value="detailed" border>详细讲解</el-radio>
          <el-radio value="encouraging" border>温和鼓励</el-radio>
        </el-radio-group>
        <div class="style-desc">
          {{
            {
              concise: '直接给出结论与关键步骤，控制回答篇幅，适合快速查阅。',
              detailed: '给出完整推导、示例与注意事项，适合系统学习。',
              encouraging: '先肯定你的思考，再循序渐进地引导，语气更亲切。',
            }[form.ai_style]
          }}
        </div>
      </el-form-item>
      <el-form-item label="页面装饰">
        <el-switch v-model="form.show_decorations" active-text="显示装饰插画" inactive-text="隐藏装饰插画" />
        <div class="style-desc">关闭后将隐藏全站页面中的花朵、纸杯蛋糕等装饰图案，让界面更简洁。</div>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="saving" @click="save">保存偏好</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getPreferences, updatePreferences } from '../../api/student'
import { applyDecorPref } from '../../utils/decor'

const loading = ref(true)
const saving = ref(false)
const form = reactive<{ ai_style: 'concise' | 'detailed' | 'encouraging'; show_decorations: boolean }>({
  ai_style: 'detailed',
  show_decorations: true,
})

onMounted(async () => {
  try {
    const res = await getPreferences()
    form.ai_style = res.ai_style
    form.show_decorations = res.show_decorations
    applyDecorPref(res.show_decorations)
  } catch (e: any) {
    ElMessage.error(e.message || '偏好设置加载失败')
  } finally {
    loading.value = false
  }
})

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const res = await updatePreferences({ ai_style: form.ai_style, show_decorations: form.show_decorations })
    form.ai_style = res.ai_style
    form.show_decorations = res.show_decorations
    applyDecorPref(res.show_decorations)
    ElMessage.success('偏好设置已保存')
  } catch (e: any) {
    ElMessage.error(e.message || '偏好设置保存失败')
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
.style-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.style-desc {
  width: 100%;
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.55;
  color: var(--muted, #9c8a82);
}
</style>
