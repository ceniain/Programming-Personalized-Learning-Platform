<template>
  <div>
    <h2 class="page-title">用户管理</h2>

    <div class="toolbar">
      <el-input v-model="keyword" placeholder="按邮箱搜索" clearable style="width: 240px" @keyup.enter="load" />
      <el-button type="primary" @click="load">搜索</el-button>
    </div>

    <el-table :data="users" v-loading="loading" style="width: 100%">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="email" label="邮箱" />
      <el-table-column prop="nickname" label="昵称" width="140" />
      <el-table-column prop="role" label="角色" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="row.role === 'admin' ? 'danger' : 'primary'">{{ row.role === 'admin' ? '管理员' : '学生' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="{ row }">
          <el-tag size="small" :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '启用' : '禁用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="注册时间" width="180" />
      <el-table-column label="操作" width="200">
        <template #default="{ row }">
          <el-button size="small" :type="row.status === 1 ? 'warning' : 'success'" @click="onToggle(row)">
            {{ row.status === 1 ? '禁用' : '启用' }}
          </el-button>
          <el-button size="small" @click="onReset(row)">重置密码</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listUsers, toggleUser, resetPassword, type AdminUser } from '../../api/admin'

const users = ref<AdminUser[]>([])
const keyword = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    users.value = await listUsers(keyword.value)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function onToggle(row: AdminUser) {
  try {
    await toggleUser(row.id)
    ElMessage.success(row.status === 1 ? '已禁用' : '已启用')
    load()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function onReset(row: AdminUser) {
  try {
    const { value } = await ElMessageBox.prompt('请输入新密码（至少 6 位）', `重置 ${row.email} 的密码`, {
      inputPattern: /^.{6,}$/,
      inputErrorMessage: '密码至少 6 位',
      inputValue: '123456',
    })
    await resetPassword(row.id, value)
    ElMessage.success('密码已重置')
  } catch (e: any) {
    if (e !== 'cancel' && e?.message) ElMessage.error(e.message)
  }
}

onMounted(load)
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.toolbar {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
</style>
