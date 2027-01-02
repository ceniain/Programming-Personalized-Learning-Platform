<template>
  <div class="account-page">
    <div class="account-head">
      <h2 class="page-title page-heading">个人主页</h2>
      <div class="account-quick">
        <el-button size="small" type="primary" plain @click="$router.push({ path: '/student/generate', query: { mode: 'weak' } })">
          薄弱点智能出题
        </el-button>
        <el-button size="small" @click="$router.push({ path: '/student/generate', query: { mode: 'request' } })">
          去智能出题
        </el-button>
      </div>
    </div>

    <section v-loading="loading" class="profile-card mb">
      <div class="profile-main">
        <div class="profile-avatar">
          <img v-if="avatarUrl" :src="avatarUrl" alt="头像" />
          <span v-else>{{ initial }}</span>
        </div>
        <div class="profile-info">
          <div class="profile-name-row">
            <h3>{{ nickname }}</h3>
            <span class="role-chip">学生</span>
          </div>
          <p class="profile-bio" :class="{ empty: !bio }">
            {{ bio || '还没有填写个人签名，在下方编辑一句属于自己的话吧。' }}
          </p>
          <div class="profile-meta">
            <span>加入时间：{{ joinDate }}</span>
            <span>已选方向：{{ courses.length ? courses.length + ' 个' : '暂未选择' }}</span>
          </div>
          <div v-if="courses.length" class="course-tags">
            <button
              v-for="c in courses"
              :key="c.id"
              type="button"
              class="course-tag"
              @click="$router.push(`/student/path/${c.id}`)"
            >
              {{ c.name }}
            </button>
          </div>
        </div>
      </div>

      <div class="stat-grid">
        <div v-for="s in statItems" :key="s.label" class="stat-tile">
          <span class="stat-num">{{ s.value }}</span>
          <span class="stat-label">{{ s.label }}</span>
        </div>
      </div>
    </section>

    <el-tabs v-model="activeTab" class="account-tabs">
      <el-tab-pane label="学习档案" name="profile">
        <el-card class="mb">
          <template #header>
            <div class="card-head">
              <b>成就徽章</b>
              <span class="card-sub">已获得 {{ earnedCount }} / {{ badges.length }}</span>
            </div>
          </template>
          <div class="badge-grid">
            <div v-for="b in badges" :key="b.key" class="badge-item" :class="{ earned: b.earned }">
              <img :src="badgeIcon(b.icon)" :alt="b.name" class="badge-icon" />
              <div class="badge-name">{{ b.name }}</div>
              <div class="badge-desc">{{ b.desc }}</div>
              <span class="badge-state">{{ b.earned ? '已获得' : '未获得' }}</span>
            </div>
          </div>
        </el-card>

        <el-card class="recent-card">
          <template #header>
            <div class="card-head">
              <b>最近学习足迹</b>
              <span class="card-sub">最近 {{ recent.length }} 条</span>
            </div>
          </template>
          <el-empty
            v-if="!loading && !recent.length"
            :image="succulentImg"
            :image-size="64"
            description="还没有学习足迹，去完成一次练习或向 AI 提问吧"
          />
          <div v-else class="recent-list">
            <button
              v-for="(item, idx) in recent"
              :key="`${item.type}-${idx}`"
              type="button"
              class="recent-item"
              @click="goRecent(item)"
            >
              <span class="recent-type" :class="`type-${item.type}`">{{ typeLabel(item.type) }}</span>
              <span class="recent-title">{{ item.title }}</span>
              <span class="recent-time">{{ fmtTime(item.time) }}</span>
            </button>
          </div>
        </el-card>
      </el-tab-pane>

      <el-tab-pane label="学习目标" name="goals">
        <GoalPanel />
      </el-tab-pane>

      <el-tab-pane label="我的收藏" name="favorites">
        <FavoritesPanel />
      </el-tab-pane>

      <el-tab-pane label="错题本" name="mistakes">
        <MistakePanel />
      </el-tab-pane>

      <el-tab-pane label="学习笔记" name="notes">
        <NotesPanel />
      </el-tab-pane>

      <el-tab-pane label="偏好设置" name="preferences">
        <PreferencePanel />
      </el-tab-pane>

      <el-tab-pane label="账号设置" name="settings">
        <AccountSettings :security="overview?.security || null" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import AccountSettings from '../../components/AccountSettings.vue'
import GoalPanel from '../../components/account/GoalPanel.vue'
import FavoritesPanel from '../../components/account/FavoritesPanel.vue'
import MistakePanel from '../../components/account/MistakePanel.vue'
import NotesPanel from '../../components/account/NotesPanel.vue'
import PreferencePanel from '../../components/account/PreferencePanel.vue'
import { useUserStore } from '../../store/user'
import { avatarSrc } from '../../utils/avatar'
import { getAccountOverview, type AccountOverview } from '../../api/student'
import starImg from '../../assets/decor/star.webp'
import cupcakeImg from '../../assets/decor/cupcake.webp'
import flowerImg from '../../assets/decor/flower.webp'
import badgeLilyImg from '../../assets/decor/badge-lily.png'
import badgeRoseImg from '../../assets/decor/badge-rose.png'
import succulentImg from '../../assets/decor/succulent.webp'

const TABS = ['profile', 'goals', 'favorites', 'mistakes', 'notes', 'preferences', 'settings']
const route = useRoute()
const router = useRouter()
const store = useUserStore()
const loading = ref(true)
const overview = ref<AccountOverview | null>(null)
const activeTab = ref(typeof route.query.tab === 'string' && TABS.includes(route.query.tab) ? route.query.tab : 'profile')

const nickname = computed(() => store.user?.nickname || store.user?.email || '同学')
const bio = computed(() => (store.user?.bio || '').trim())
const avatarUrl = computed(() => avatarSrc(store.user?.avatar_url))
const initial = computed(() => (nickname.value || '同').slice(0, 1).toUpperCase())
const joinDate = computed(() => {
  const v = store.user?.created_at || overview.value?.user.created_at
  return v ? v.replace('T', ' ').slice(0, 10) : '—'
})

const courses = computed(() => overview.value?.courses || [])
const badges = computed(() => overview.value?.badges || [])
const recent = computed(() => overview.value?.recent || [])
const earnedCount = computed(() => badges.value.filter((b) => b.earned).length)

const statItems = computed(() => {
  const s = overview.value?.stats
  return [
    { label: '连续学习天数', value: s?.streak_days ?? 0 },
    { label: '掌握知识点', value: s?.mastered_kps ?? 0 },
    { label: '通过题目', value: s?.passed_problems ?? 0 },
    { label: 'AI 答疑', value: s?.qa_count ?? 0 },
    { label: '完成测评方向', value: s?.onboarding_done ?? 0 },
  ]
})

const badgeIcons: Record<string, string> = {
  star: starImg,
  cupcake: cupcakeImg,
  flower: flowerImg,
  lily: badgeLilyImg,
  rose: badgeRoseImg,
}

function badgeIcon(icon: string) {
  return badgeIcons[icon] || starImg
}

function fmtTime(v?: string | null) {
  return v ? v.replace('T', ' ').slice(0, 16) : ''
}

function typeLabel(type: string) {
  return (
    { submission: '作答', code_run: '代码运行', qa: 'AI 答疑', onboarding: '入学测评' }[type] || '学习记录'
  )
}

function goRecent(item: AccountOverview['recent'][number]) {
  if (item.link) router.push(item.link)
}

onMounted(async () => {
  try {
    overview.value = await getAccountOverview()
  } catch (e: any) {
    ElMessage.error(e.message || '个人主页数据加载失败')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.account-page {
  display: flex;
  flex-direction: column;
  max-width: 860px;
}
.account-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 16px;
}
.account-quick {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.page-heading {
  margin: 0;
}
.mb {
  margin-bottom: 16px;
}
.account-tabs :deep(.el-tabs__header) {
  margin-bottom: 16px;
}
.account-tabs :deep(.el-tabs__item) {
  color: var(--brown, #775c55);
}
.account-tabs :deep(.el-tabs__item.is-active) {
  color: var(--mint-dark, #2f6b5a);
}

/* 学习名片 */
.profile-card {
  padding: 20px 22px;
  background: var(--mint-soft, #eef7f3);
  border: 1px solid var(--border, #e6ddd0);
  border-left: 4px solid var(--mint-deep, #3f7c6a);
  border-radius: 6px;
}
.profile-main {
  display: flex;
  align-items: flex-start;
  gap: 18px;
}
.profile-avatar {
  width: 84px;
  height: 84px;
  flex-shrink: 0;
  border-radius: 50%;
  overflow: hidden;
  border: 2px solid var(--mint-deep, #3f7c6a);
  background: var(--surface, #fffdf8);
  display: flex;
  align-items: center;
  justify-content: center;
}
.profile-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.profile-avatar span {
  font-size: 30px;
  font-weight: 700;
  color: var(--brown, #775c55);
}
.profile-info {
  flex: 1;
  min-width: 0;
}
.profile-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.profile-name-row h3 {
  margin: 0;
  font-size: 20px;
  color: var(--ink, #4a3b36);
}
.role-chip {
  padding: 1px 8px;
  font-size: 12px;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-radius: 2px;
}
.profile-bio {
  margin: 6px 0 8px;
  font-size: 13px;
  color: var(--brown, #775c55);
  word-break: break-word;
}
.profile-bio.empty {
  color: var(--muted, #9c8a82);
}
.profile-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.course-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.course-tag {
  padding: 3px 10px;
  font-size: 12px;
  color: var(--ink, #4a3b36);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 2px;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease;
}
.course-tag:hover {
  border-color: var(--mint-deep, #3f7c6a);
  color: var(--mint-dark, #2f6b5a);
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
}
.stat-tile {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 10px 6px;
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
  border-radius: 4px;
}
.stat-num {
  font-size: 22px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--mint-dark, #2f6b5a);
}
.stat-label {
  font-size: 12px;
  color: var(--brown, #775c55);
  text-align: center;
}

/* 卡片头 */
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.card-sub {
  font-size: 12px;
  font-weight: 400;
  color: var(--muted, #9c8a82);
}

/* 徽章墙 */
.badge-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.badge-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 14px 10px 12px;
  border: 1px solid var(--border-light, #efe8de);
  border-radius: 4px;
  background: var(--surface, #fffdf8);
}
.badge-item.earned {
  border-color: var(--mint, #d5eae3);
  background: var(--mint-soft, #eef7f3);
}
.badge-icon {
  width: 42px;
  height: 42px;
  object-fit: contain;
  margin-bottom: 6px;
  filter: grayscale(1);
  opacity: 0.4;
}
.badge-item.earned .badge-icon {
  filter: none;
  opacity: 1;
}
.badge-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--muted, #9c8a82);
}
.badge-item.earned .badge-name {
  color: var(--ink, #4a3b36);
}
.badge-desc {
  margin: 4px 0 8px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--muted, #9c8a82);
  min-height: 34px;
}
.badge-state {
  padding: 1px 8px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
  background: var(--cream, #f8f4e9);
  border-radius: 2px;
}
.badge-item.earned .badge-state {
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
}

/* 最近足迹 */
.recent-list {
  display: flex;
  flex-direction: column;
}
.recent-item {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 6px;
  background: transparent;
  border: 0;
  border-bottom: 1px solid var(--border-light, #efe8de);
  text-align: left;
  font-family: inherit;
  cursor: pointer;
  transition: background-color 0.18s ease;
}
.recent-item:last-child {
  border-bottom: 0;
}
.recent-item:hover {
  background: var(--mint-soft, #eef7f3);
}
.recent-type {
  flex-shrink: 0;
  min-width: 64px;
  padding: 2px 6px;
  font-size: 12px;
  text-align: center;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-radius: 2px;
}
.recent-type.type-code_run {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
}
.recent-type.type-qa {
  color: var(--rose, #8c4a50);
  background: var(--pink, #fdd3d5);
}
.recent-type.type-onboarding {
  color: var(--brown, #775c55);
  background: var(--surface, #fffdf8);
  border: 1px solid var(--border, #e6ddd0);
}
.recent-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: var(--ink, #4a3b36);
}
.recent-time {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}

@media (max-width: 720px) {
  .stat-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .badge-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .profile-main {
    flex-direction: column;
  }
  .recent-time {
    display: none;
  }
}
</style>
