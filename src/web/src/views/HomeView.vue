<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
</script>

<template>
  <section class="card home-card" aria-labelledby="home-username-label">
    <p id="home-username-label" class="home-card__label">当前用户名</p>
    <h1 class="home-card__username">{{ authStore.username }}</h1>
  </section>
</template>

<style scoped>
.home-card__label {
  margin: 0 0 10px;
  color: var(--color-text-muted);
  font-size: 0.9rem;
  font-weight: 600;
  letter-spacing: 0.03em;
}

.home-card__username {
  margin: 0;
  font-size: clamp(1.9rem, 5vw, 2.75rem);
  line-height: 1.2;
  overflow-wrap: anywhere;
}
</style>
