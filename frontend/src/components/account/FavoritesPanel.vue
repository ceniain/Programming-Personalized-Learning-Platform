<template>
  <el-card v-loading="loading">
    <template #header>
      <div class="panel-head">
        <b>我的收藏</b>
        <span class="panel-sub">共 {{ items.length }} 条</span>
      </div>
    </template>
    <el-empty v-if="!loading && !items.length" :image="succulentImg" :image-size="64" description="还没有收藏内容，去题单或知识点学习页收藏吧" />
    <div v-else class="fav-list">
      <div v-for="item in items" :key="item.id" class="fav-item">
        <span class="fav-type" :class="`type-${item.target_type}`">{{ item.target_type === 'question' ? '题目' : '知识点' }}</span>
        <div class="fav-main">
          <button type="button" class="fav-title" @click="$router.push(item.link)">{{ item.title }}</button>
          <div class="fav-sub">{{ item.subtitle }}<span v-if="item.created_at"> · 收藏于 {{ item.created_at.slice(0, 16) }}</span></div>
        </div>
        <div class="fav-actions">
          <el-button size="small" type="primary" plain @click="$router.push(item.link)">去查看</el-button>
          <el-button size="small" text :loading="busyId === item.id" @click="remove(item)">取消收藏</el-button>
        </div>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listFavorites, removeFavorite, type FavoriteItem } from '../../api/student'
import succulentImg from '../../assets/decor/succulent.webp'

const loading = ref(true)
const items = ref<FavoriteItem[]>([])
const busyId = ref<number | null>(null)

async function load() {
  loading.value = true
  try {
    items.value = await listFavorites()
  } catch (e: any) {
    ElMessage.error(e.message || '收藏列表加载失败')
  } finally {
    loading.value = false
  }
}

async function remove(item: FavoriteItem) {
  if (busyId.value === item.id) return
  busyId.value = item.id
  try {
    await removeFavorite(item.target_type, item.target_id)
    items.value = items.value.filter((x) => x.id !== item.id)
    ElMessage.success('已取消收藏')
  } catch (e: any) {
    ElMessage.error(e.message || '取消收藏失败')
  } finally {
    busyId.value = null
  }
}

onMounted(load)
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
.fav-list {
  display: flex;
  flex-direction: column;
}
.fav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 4px;
  border-bottom: 1px solid var(--border-light, #efe8de);
}
.fav-item:last-child {
  border-bottom: 0;
}
.fav-type {
  flex-shrink: 0;
  padding: 2px 8px;
  font-size: 12px;
  color: var(--mint-dark, #2f6b5a);
  background: var(--mint, #d5eae3);
  border-radius: 2px;
}
.fav-type.type-knowledge {
  color: var(--brown, #775c55);
  background: var(--cream, #f8f4e9);
  border: 1px solid var(--border, #e6ddd0);
}
.fav-main {
  flex: 1;
  min-width: 0;
}
.fav-title {
  padding: 0;
  border: 0;
  background: transparent;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  color: var(--ink, #4a3b36);
  text-align: left;
  cursor: pointer;
}
.fav-title:hover {
  color: var(--mint-dark, #2f6b5a);
}
.fav-sub {
  margin-top: 2px;
  font-size: 12px;
  color: var(--muted, #9c8a82);
}
.fav-actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 4px;
}
@media (max-width: 640px) {
  .fav-item {
    flex-wrap: wrap;
  }
  .fav-actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
