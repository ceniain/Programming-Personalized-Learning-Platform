<template>
  <div>
    <div class="head">
      <h2 class="page-title">学生留言</h2>
      <el-radio-group v-model="status" @change="load">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button value="pending">待回复</el-radio-button>
        <el-radio-button value="replied">已回复</el-radio-button>
      </el-radio-group>
    </div>

    <el-table :data="rows" v-loading="loading" stripe>
      <el-table-column label="学生" width="210" prop="student_email" />
      <el-table-column label="类型 / 题目" min-width="200">
        <template #default="{ row }">
          <template v-if="row.kind === 'kb_miss'">
            <el-tag size="small" type="warning" effect="plain">知识库缺失</el-tag>
            <span class="course-name">{{ row.course_name || '未指定课程' }}</span>
          </template>
          <template v-else>{{ row.question_title || '-' }}</template>
        </template>
      </el-table-column>
      <el-table-column label="留言内容" min-width="260" prop="content" show-overflow-tooltip />
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="row.status === 'replied' ? 'success' : 'warning'" size="small">
            {{ row.status === 'replied' ? '已回复' : '待回复' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ fmt(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="130">
        <template #default="{ row }">
          <el-button size="small" type="primary" @click="openReply(row)">
            {{ row.status === 'replied' ? '修改回复' : '回复' }}
          </el-button>
        </template>
      </el-table-column>
      <template #empty>
        <div class="admin-empty">
          <img :src="succulentImg" alt="" aria-hidden="true" />
          <span>暂无学生留言</span>
        </div>
      </template>
    </el-table>

    <el-dialog v-model="dlg.visible" title="回复学生留言" width="560px">
      <div class="detail">
        <div><b>学生：</b>{{ dlg.email }}</div>
        <div v-if="dlg.question"><b>{{ dlg.kind === 'kb_miss' ? '课程：' : '题目：' }}</b>{{ dlg.question }}</div>
        <div class="detail-content"><b>留言：</b>{{ dlg.content }}</div>
        <div v-if="dlg.existed" class="detail-content existed"><b>上次回复：</b>{{ dlg.existed }}</div>
      </div>
      <el-input
        v-model="dlg.reply"
        type="textarea"
        :rows="4"
        maxlength="500"
        show-word-limit
        placeholder="输入回复内容"
      />
      <template #footer>
        <el-button @click="dlg.visible = false">取消</el-button>
        <el-button type="primary" :loading="dlg.saving" @click="saveReply">提交回复</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listMessages, replyMessage, type AdminMessage } from '../../api/admin'
import succulentImg from '../../assets/decor/succulent.webp'

const rows = ref<AdminMessage[]>([])
const loading = ref(false)
const status = ref('')

const dlg = reactive({
  visible: false,
  saving: false,
  id: 0,
  email: '',
  question: '',
  kind: 'question',
  content: '',
  existed: '',
  reply: '',
})

function fmt(t: string | null) {
  if (!t) return '-'
  return t.replace('T', ' ').slice(0, 19)
}

async function load() {
  loading.value = true
  try {
    rows.value = await listMessages(status.value || undefined)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    loading.value = false
  }
}

function openReply(row: AdminMessage) {
  dlg.id = row.id
  dlg.email = row.student_email || '-'
  dlg.kind = row.kind || 'question'
  dlg.question = dlg.kind === 'kb_miss' ? (row.course_name || '未指定课程') : (row.question_title || '')
  dlg.content = row.content
  dlg.existed = row.admin_reply || ''
  dlg.reply = row.admin_reply || ''
  dlg.visible = true
}

async function saveReply() {
  const reply = dlg.reply.trim()
  if (!reply) {
    ElMessage.warning('请输入回复内容')
    return
  }
  dlg.saving = true
  try {
    await replyMessage(dlg.id, reply)
    ElMessage.success('回复成功')
    dlg.visible = false
    await load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    dlg.saving = false
  }
}

onMounted(load)
</script>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.page-title {
  margin: 0;
}
.detail {
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border-light, #efe8de);
  border-radius: var(--radius-card, 6px);
  padding: 10px 12px;
  margin-bottom: 10px;
  font-size: 13px;
  line-height: 1.8;
}
.detail-content {
  white-space: pre-wrap;
}
.existed {
  color: var(--mint-dark, #2f6b5a);
}
.course-name {
  margin-left: 6px;
  color: var(--brown, #775c55);
}
.admin-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 14px 0;
  color: var(--muted, #9c8a82);
  font-size: 13px;
}
.admin-empty img {
  width: 56px;
  height: auto;
  opacity: 0.92;
}
</style>
