<script setup lang="ts">
import PlanningCatalog from '@/components/planning/PlanningCatalog.vue'
</script>

<template>
  <div class="catalog-page">
    <p class="catalog-page__intro">长路拆成一段段，走一步算一步。</p>
    <PlanningCatalog kind="plan" />
  </div>
</template>

<style scoped>
.catalog-page { display: grid; gap: 14px; }
.catalog-page__intro { margin: 2px 2px 0; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
</style>
