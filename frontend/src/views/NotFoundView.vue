<script setup lang="ts">
import AppIcon from '@/components/AppIcon.vue'
</script>

<template>
  <section class="not-found">
    <span class="not-found__code font-display">404</span>
    <h1 class="not-found__title">页面不存在</h1>
    <p class="not-found__desc">你访问的地址无效，或对应内容已被删除。</p>
    <div class="not-found__actions">
      <RouterLink to="/" class="btn btn--primary btn--sm">
        <AppIcon name="home" :size="14" />
        返回今日
      </RouterLink>
      <RouterLink to="/projects" class="btn btn--secondary btn--sm">
        <AppIcon name="folder" :size="14" />
        查看项目
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.not-found {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 58vh;
  padding: 24px;
  text-align: center;
}

.not-found__code {
  font-size: 64px;
  line-height: 0.95;
  color: var(--text-faint);
  letter-spacing: -0.02em;
}

.not-found__title {
  margin: 4px 0 0;
  font-size: var(--text-xl);
  font-weight: 600;
  color: var(--text);
}

.not-found__desc {
  margin: 0;
  max-width: 360px;
  font-size: var(--text-sm);
  line-height: 1.65;
  color: var(--text-muted);
}

.not-found__actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 12px;
}
</style>
