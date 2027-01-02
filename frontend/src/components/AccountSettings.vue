<template>
  <div class="account-settings">
    <el-card class="mb">
      <template #header><b>头像设置</b></template>
      <div class="avatar-row">
        <div class="avatar-preview">
          <img v-if="avatarSrcVal" :src="avatarSrcVal" alt="当前头像" class="avatar-preview-img" />
          <span v-else class="avatar-preview-fallback">{{ initial }}</span>
        </div>
        <div class="avatar-panel">
          <div class="tip-line">选择薄荷生巧预设头像，或上传本地图片（JPG / PNG / WebP，不超过 2MB）</div>
          <div class="preset-grid">
            <button
              v-for="p in PRESET_AVATARS"
              :key="p.id"
              type="button"
              class="preset-item"
              :class="{ active: store.user?.avatar_url === `preset:${p.id}` }"
              :title="p.label"
              @click="choosePreset(p.id)"
            >
              <img :src="p.src" :alt="p.label" />
            </button>
          </div>
          <div class="avatar-actions">
            <input
              ref="fileRef"
              type="file"
              class="file-input"
              accept="image/jpeg,image/png,image/webp"
              @change="onFilePick"
            />
            <el-button size="small" :loading="avatarBusy" @click="pickFile">上传本地图片</el-button>
            <el-button size="small" :disabled="!store.user?.avatar_url || avatarBusy" @click="onResetAvatar">
              恢复默认头像
            </el-button>
          </div>
        </div>
      </div>
    </el-card>

    <el-card class="mb">
      <template #header><b>基本资料</b></template>
      <el-form label-width="80px" @submit.prevent>
        <el-form-item label="邮箱">
          <el-input :model-value="store.user?.email || ''" disabled />
        </el-form-item>
        <el-form-item label="昵称">
          <el-input v-model="profile.nickname" maxlength="20" show-word-limit placeholder="2~20 个字符" />
        </el-form-item>
        <el-form-item label="个人签名">
          <el-input
            v-model="profile.bio"
            type="textarea"
            :rows="2"
            maxlength="60"
            show-word-limit
            placeholder="写一句给自己的话（选填，最多 60 字）"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="profileBusy" @click="saveProfile">保存资料</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="mb">
      <template #header><b>修改密码</b></template>
      <el-form label-width="96px" @submit.prevent>
        <el-form-item label="原密码">
          <el-input v-model="pwd.old" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input
            v-model="pwd.new1"
            type="password"
            show-password
            autocomplete="new-password"
            placeholder="至少 8 位且包含字母和数字"
          />
        </el-form-item>
        <el-form-item label="确认新密码">
          <el-input v-model="pwd.new2" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="pwdBusy" @click="submitPassword">修改密码</el-button>
          <span class="form-hint">修改后当前设备保持登录，其他设备需重新登录</span>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card>
      <template #header><b>账号安全</b></template>
      <div v-if="security" class="sec-grid">
        <div class="sec-item">
          <span>邮箱</span>
          <b>{{ store.user?.email || '—' }}</b>
        </div>
        <div class="sec-item">
          <span>账号状态</span>
          <b>{{ statusText }}</b>
        </div>
        <div class="sec-item">
          <span>注册时间</span>
          <b>{{ fmtDate(store.user?.created_at) }}</b>
        </div>
        <div class="sec-item">
          <span>上次登录</span>
          <b>{{ fmtDateTime(security.last_login_at) }}</b>
        </div>
        <div class="sec-item">
          <span>上次修改密码</span>
          <b>{{ fmtDateTime(security.password_changed_at) }}</b>
        </div>
      </div>
      <div class="security-row">
        <div>
          <div class="security-title">退出其他设备</div>
          <div class="form-hint">让除当前设备外的所有已登录会话立即失效</div>
        </div>
        <el-button :loading="logoutBusy" @click="onLogoutOthers">退出其他设备</el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '../store/user'
import {
  changePassword,
  logoutOthers,
  resetAvatar,
  updateAvatarPreset,
  updateProfile,
  uploadAvatar,
  type UserOut,
} from '../api/auth'
import { PRESET_AVATARS, avatarSrc } from '../utils/avatar'
import type { AccountOverview } from '../api/student'

const props = defineProps<{ security?: AccountOverview['security'] | null }>()

const store = useUserStore()
const security = computed(() => props.security)
const statusText = computed(() => ((security.value?.status ?? store.user?.status ?? 1) === 1 ? '正常' : '已禁用'))

function fmtDate(v?: string | null) {
  return v ? v.replace('T', ' ').slice(0, 10) : '—'
}

function fmtDateTime(v?: string | null) {
  return v ? v.replace('T', ' ').slice(0, 16) : '暂无记录'
}
const profile = reactive({ nickname: '', bio: '' })
const pwd = reactive({ old: '', new1: '', new2: '' })
const profileBusy = ref(false)
const avatarBusy = ref(false)
const pwdBusy = ref(false)
const logoutBusy = ref(false)
const fileRef = ref<HTMLInputElement | null>(null)

watch(
  () => store.user,
  (u) => {
    profile.nickname = u?.nickname || ''
    profile.bio = u?.bio || ''
  },
  { immediate: true, deep: true },
)

const avatarSrcVal = computed(() => avatarSrc(store.user?.avatar_url))
const initial = computed(() => (store.user?.nickname || store.user?.email || '同').slice(0, 1).toUpperCase())

function applyUser(u: UserOut) {
  store.updateUser(u)
}

async function choosePreset(presetId: string) {
  if (avatarBusy.value) return
  if (store.user?.avatar_url === `preset:${presetId}`) return
  avatarBusy.value = true
  try {
    const u = await updateAvatarPreset(presetId)
    applyUser(u)
    ElMessage.success('头像已更新')
  } catch (e: any) {
    ElMessage.error(e.message || '头像更新失败')
  } finally {
    avatarBusy.value = false
  }
}

function pickFile() {
  if (avatarBusy.value) return
  fileRef.value?.click()
}

async function onFilePick(e: Event) {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  target.value = ''
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    ElMessage.warning('仅支持 JPG / PNG / WebP 图片')
    return
  }
  if (file.size > 2 * 1024 * 1024) {
    ElMessage.warning('头像不能超过 2MB')
    return
  }
  avatarBusy.value = true
  try {
    const u = await uploadAvatar(file)
    applyUser(u)
    ElMessage.success('头像已更新')
  } catch (err: any) {
    ElMessage.error(err.message || '头像上传失败')
  } finally {
    avatarBusy.value = false
  }
}

async function onResetAvatar() {
  if (avatarBusy.value) return
  avatarBusy.value = true
  try {
    const u = await resetAvatar()
    applyUser(u)
    ElMessage.success('已恢复默认头像')
  } catch (e: any) {
    ElMessage.error(e.message || '恢复默认头像失败')
  } finally {
    avatarBusy.value = false
  }
}

async function saveProfile() {
  if (profileBusy.value) return
  const nickname = profile.nickname.trim()
  const bio = profile.bio.trim()
  if (nickname.length < 2 || nickname.length > 20) {
    ElMessage.warning('昵称长度需为 2~20 个字符')
    return
  }
  if (bio.length > 60) {
    ElMessage.warning('个人签名不能超过 60 个字符')
    return
  }
  profileBusy.value = true
  try {
    const u = await updateProfile({ nickname, bio })
    applyUser(u)
    ElMessage.success('资料已保存')
  } catch (e: any) {
    ElMessage.error(e.message || '资料保存失败')
  } finally {
    profileBusy.value = false
  }
}

async function submitPassword() {
  if (pwdBusy.value) return
  if (!pwd.old || !pwd.new1 || !pwd.new2) {
    ElMessage.warning('请填写完整的密码信息')
    return
  }
  if (pwd.new1.length < 8 || !/[A-Za-z]/.test(pwd.new1) || !/\d/.test(pwd.new1)) {
    ElMessage.warning('新密码至少 8 位，且必须同时包含字母和数字')
    return
  }
  if (pwd.new1 !== pwd.new2) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  pwdBusy.value = true
  try {
    await changePassword(pwd.old, pwd.new1)
    pwd.old = ''
    pwd.new1 = ''
    pwd.new2 = ''
    ElMessage.success('密码修改成功，当前设备保持登录')
  } catch (e: any) {
    ElMessage.error(e.message || '密码修改失败')
  } finally {
    pwdBusy.value = false
  }
}

async function onLogoutOthers() {
  try {
    await ElMessageBox.confirm('退出后其他设备需要重新登录，当前设备保持登录。', '退出其他设备', {
      type: 'warning',
      confirmButtonText: '确认退出',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  logoutBusy.value = true
  try {
    await logoutOthers()
    ElMessage.success('其他设备已全部退出，当前设备保持登录')
  } catch (e: any) {
    ElMessage.error(e.message || '操作失败')
  } finally {
    logoutBusy.value = false
  }
}
</script>

<style scoped>
.account-settings {
  max-width: 860px;
}
.mb {
  margin-bottom: 16px;
}
.avatar-row {
  display: flex;
  align-items: flex-start;
  gap: 22px;
}
.avatar-preview {
  width: 104px;
  height: 104px;
  flex-shrink: 0;
  border-radius: 50%;
  overflow: hidden;
  border: 2px solid var(--mint-deep, #3f7c6a);
  background: var(--mint-soft, #eef7f3);
  display: flex;
  align-items: center;
  justify-content: center;
}
.avatar-preview-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.avatar-preview-fallback {
  font-size: 38px;
  font-weight: 700;
  color: var(--brown, #775c55);
}
.avatar-panel {
  flex: 1;
  min-width: 0;
}
.tip-line {
  font-size: 12px;
  color: var(--muted, #9c8a82);
  margin-bottom: 10px;
}
.preset-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}
.preset-item {
  width: 56px;
  height: 56px;
  padding: 0;
  border: 2px solid var(--border, #e6ddd0);
  border-radius: 4px;
  background: var(--surface, #fffdf8);
  cursor: pointer;
  overflow: hidden;
  transition: border-color 0.18s ease;
}
.preset-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.preset-item:hover {
  border-color: var(--mint-deep, #3f7c6a);
}
.preset-item.active {
  border-color: var(--mint-deep, #3f7c6a);
  box-shadow: inset 0 0 0 2px var(--mint, #d5eae3);
}
.avatar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.file-input {
  display: none;
}
.form-hint {
  margin-left: 12px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.sec-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 20px;
  padding-bottom: 14px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--border-light, #efe8de);
}
.sec-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.sec-item span {
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.sec-item b {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
  word-break: break-all;
}
.security-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.security-title {
  font-weight: 600;
  color: var(--ink, #4a3b36);
  margin-bottom: 4px;
}
.security-row .form-hint {
  margin-left: 0;
}
@media (max-width: 640px) {
  .avatar-row {
    flex-direction: column;
  }
  .form-hint {
    display: block;
    margin-left: 0;
    margin-top: 6px;
  }
  .security-row {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
