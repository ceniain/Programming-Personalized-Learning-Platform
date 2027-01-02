<template>
  <el-card v-loading="loading">
    <template #header>
      <div class="panel-head">
        <b>学习笔记</b>
        <span class="panel-sub">共 {{ notes.length }} 条（在知识点学习页记录与编辑）</span>
      </div>
    </template>
    <el-empty v-if="!loading && !notes.length" :image="succulentImg" :image-size="64" description="还没有学习笔记，进入任意知识点学习页即可记录" />
    <div v-else class="note-list">
      <div v-for="n in notes" :key="n.kp_id" class="note-item">
        <div class="note-head">
          <div>
            <b class="note-kp">{{ n.kp_name }}</b>
            <span class="note-sub">{{ n.course_name }}<span v-if="n.updated_at"> · 更新于 {{ n.updated_at.slice(0, 16) }}</span></span>
          </div>
          <div class="note-actions">
            <el-button size="small" type="primary" plain @click="$router.push(`/student/learn/0?kp_id=${n.kp_id}`)">去编辑</el-button>
            <el-button size="small" text :loading="busyKp === n.kp_id" @click="remove(n)">删除</el-button>
          </div>
        </div>
        <p class="note-content">{{ n.content }}</p>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listNotes, deleteNote, type NoteItem } from '../../api/student'
import succulentImg from '../../assets/decor/succulent.webp'

const loading = ref(true)
const notes = ref<NoteItem[]>([])
const busyKp = ref<number | null>(null)

onMounted(async () => {
  try {
    notes.value = await listNotes()
  } catch (e: any) {
    ElMessage.error(e.message || '学习笔记加载失败')
  } finally {
    loading.value = false
  }
})

async function remove(n: NoteItem) {
  try {
    await ElMessageBox.confirm(`确定删除「${n.kp_name}」的笔记吗？`, '删除笔记', {
      type: 'warning',
      confirmButtonText: '确认删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  if (busyKp.value === n.kp_id) return
  busyKp.value = n.kp_id
  try {
    await deleteNote(n.kp_id)
    notes.value = notes.value.filter((x) => x.kp_id !== n.kp_id)
    ElMessage.success('笔记已删除')
  } catch (e: any) {
    ElMessage.error(e.message || '笔记删除失败')
  } finally {
    busyKp.value = null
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
.note-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.note-item {
  padding: 12px 14px;
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
  background: var(--surface, #fffdf8);
}
.note-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.note-kp {
  font-size: 14px;
  color: var(--ink, #4a3b36);
  margin-right: 8px;
}
.note-sub {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.note-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
.note-content {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.65;
  color: var(--brown, #775c55);
  white-space: pre-wrap;
  word-break: break-word;
}
@media (max-width: 640px) {
  .note-head {
    flex-direction: column;
  }
}
</style>
