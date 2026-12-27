<script setup lang="ts">
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const authStore = useAuthStore()

function handleLogout(): void {
  authStore.clearSession()
  void router.replace({ name: 'login' })
}
</script>

<template>
  <header class="site-header">
    <div class="site-header__inner">
      <RouterLink class="site-brand" :to="{ name: 'home' }">
        <span class="site-brand__mark" aria-hidden="true">A</span>
        <span>ACMTool</span>
      </RouterLink>

      <nav class="site-nav" aria-label="主导航">
        <RouterLink class="site-nav__link" :to="{ name: 'home' }">首页</RouterLink>
        <RouterLink class="site-nav__link" :to="{ name: 'settings' }">配置</RouterLink>
        <button class="site-nav__logout" type="button" @click="handleLogout">退出登录</button>
      </nav>
    </div>
  </header>
</template>

<style scoped>
.site-header {
  position: sticky;
  top: 0;
  z-index: 10;
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
}

.site-header__inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  width: 100%;
  max-width: var(--container-width);
  min-height: 64px;
  margin: 0 auto;
  padding: 0 20px;
}

.site-brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--color-text);
  font-weight: 700;
  text-decoration: none;
  white-space: nowrap;
}

.site-brand:hover {
  color: var(--color-primary);
}

.site-brand__mark {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: var(--color-primary);
  color: #ffffff;
  font-size: 0.92rem;
  line-height: 1;
}

.site-nav {
  display: flex;
  align-items: center;
  gap: 4px;
}

.site-nav__link,
.site-nav__logout {
  padding: 8px 11px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--color-text-muted);
  font-size: 0.94rem;
  font-weight: 500;
  line-height: 1.4;
  text-decoration: none;
  cursor: pointer;
  transition:
    color 0.15s ease,
    background-color 0.15s ease;
}

.site-nav__link:hover,
.site-nav__logout:hover {
  color: var(--color-text);
  background: var(--color-surface-subtle);
}

.site-nav__link.router-link-active {
  color: var(--color-primary);
  background: var(--color-primary-soft);
  font-weight: 600;
}

.site-nav__logout:hover {
  color: var(--color-danger);
  background: var(--color-danger-bg);
}

@media (max-width: 560px) {
  .site-header__inner {
    gap: 10px;
    min-height: 58px;
    padding: 0 14px;
  }

  .site-brand {
    gap: 8px;
    font-size: 0.95rem;
  }

  .site-brand__mark {
    width: 26px;
    height: 26px;
    border-radius: 8px;
    font-size: 0.82rem;
  }

  .site-nav {
    gap: 2px;
  }

  .site-nav__link,
  .site-nav__logout {
    padding: 7px 8px;
    font-size: 0.88rem;
  }
}
</style>
