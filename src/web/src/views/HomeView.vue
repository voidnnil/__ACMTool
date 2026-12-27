<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'
import ActivityHeatmap from '@/components/ActivityHeatmap.vue'

const authStore = useAuthStore()
</script>

<template>
  <div class="page-stack home-page">
    <header class="home-greeting">
      <h1 class="home-greeting__text">Hi, {{ authStore.username }}</h1>
    </header>

    <ActivityHeatmap />
  </div>
</template>

<style scoped>
.home-page {
  grid-template-columns: minmax(0, 1fr);
}

.home-greeting {
  padding: 4px 4px 0;
}

.home-greeting__text {
  margin: 0;
  font-size: clamp(1.85rem, 4vw, 2.6rem);
  line-height: 1.25;
  letter-spacing: -0.02em;
  overflow-wrap: anywhere;
}
</style>
