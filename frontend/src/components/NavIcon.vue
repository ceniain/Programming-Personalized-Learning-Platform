<template>
  <svg
    class="nav-icon"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <template v-if="name === 'home'">
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5.5 9.5V21h13V9.5" />
      <path d="M9.5 21v-6h5v6" />
    </template>
    <template v-else-if="name === 'review'">
      <rect x="4" y="5" width="16" height="15" rx="2" />
      <path d="M8 3v4M16 3v4M4 9h16" />
      <path d="m9 14 2 2 4-4" />
    </template>
    <template v-else-if="name === 'courses'">
      <path d="M3.5 6.5 12 3l8.5 3.5L12 10z" />
      <path d="M6 9.5v5.5c0 2 2.7 3.5 6 3.5s6-1.5 6-3.5V9.5" />
      <path d="M20.5 7v6" />
    </template>
    <template v-else-if="name === 'chat'">
      <path d="M4 5h16v11H9l-5 4z" />
      <path d="M8 9h8M8 12h5" />
    </template>
    <template v-else-if="name === 'code'">
      <path d="m8 8-4 4 4 4M16 8l4 4-4 4M14 5l-4 14" />
    </template>
    <template v-else-if="name === 'problems'">
      <path d="M6 3h12v18H6z" />
      <path d="M9 8h6M9 12h6M9 16h4" />
    </template>
    <template v-else-if="name === 'profile'">
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c1.5-4 5-6 8-6s6.5 2 8 6" />
    </template>
    <template v-else-if="name === 'dashboard'">
      <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
    </template>
    <template v-else-if="name === 'users'">
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20c1-3.5 3.5-5.5 6.5-5.5s5.5 2 6.5 5.5" />
      <circle cx="17" cy="9" r="2.5" />
      <path d="M16 14.5c2.5.2 4.5 1.8 5.5 4.5" />
    </template>
    <template v-else-if="name === 'kb'">
      <path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z" />
      <path d="M8 4v16M12 9h4M12 13h4" />
    </template>
    <template v-else-if="name === 'graph'">
      <circle cx="6" cy="6" r="2.5" />
      <circle cx="18" cy="8" r="2.5" />
      <circle cx="12" cy="18" r="2.5" />
      <path d="m8.2 7 7.5.7M7.4 8.2l3.7 7.6M16.7 10.2l-3.8 5.7" />
    </template>
    <template v-else-if="name === 'questions'">
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9a2.5 2.5 0 1 1 4 2c-.9.7-1.5 1.2-1.5 2.5" />
      <circle cx="12" cy="17" r=".9" fill="currentColor" stroke="none" />
    </template>
    <template v-else-if="name === 'messages'">
      <path d="M4 5h16v12H9l-5 4z" />
      <path d="M8 9h8M8 12h5" />
    </template>
    <template v-else-if="name === 'template'">
      <rect x="4" y="5" width="16" height="14" rx="2" />
      <path d="M4 9h16M9 9v10" />
    </template>
    <template v-else-if="name === 'spark'">
      <path d="M11 3l1.9 5.4L18.5 10l-5.6 1.6L11 17l-1.9-5.4L3.5 10l5.6-1.6z" />
      <path d="M18.5 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" />
    </template>
    <template v-else>
      <path d="M4 4h16v16H4z" />
      <path d="M9 4v16" />
    </template>
  </svg>
</template>

<script setup lang="ts">
defineProps<{ name: string }>()
</script>
