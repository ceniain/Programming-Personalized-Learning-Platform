<template>
  <div class="account-page">
    <h2 class="page-title page-heading">个人主页</h2>
    <AccountSettings />
  </div>
</template>

<script setup lang="ts">
import AccountSettings from '../../components/AccountSettings.vue'
</script>

<style scoped>
.account-page {
  display: flex;
  flex-direction: column;
}
.page-heading {
  margin: 0 0 16px;
}
</style>
