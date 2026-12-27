<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router'
import AppHeader from '@/components/AppHeader.vue'

const route = useRoute()
</script>

<template>
  <div class="app-shell">
    <AppHeader v-if="route.meta.requiresAuth" />
    <main class="app-main" :class="{ 'app-main--auth': !route.meta.requiresAuth }">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.app-main {
  flex: 1;
  width: 100%;
  max-width: var(--container-width);
  margin: 0 auto;
  padding: 32px 20px 56px;
}

.app-main--auth {
  display: grid;
  place-items: center;
  max-width: none;
  padding: 32px 20px;
}

@media (max-width: 640px) {
  .app-main {
    padding: 24px 16px 40px;
  }

  .app-main--auth {
    padding: 24px 16px;
  }
}
</style>
