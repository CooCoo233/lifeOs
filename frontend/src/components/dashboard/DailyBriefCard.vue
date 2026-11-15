<script setup lang="ts">
import BaseBadge from '@/components/common/BaseBadge.vue'
import SectionCard from '@/components/common/SectionCard.vue'
</script>

<template>
  <SectionCard title="每日简报">
    <template #action>
      <BaseBadge>示例内容</BaseBadge>
    </template>
    <h4 class="brief__title">一只小猫的十分钟</h4>
    <p class="brief__story">清晨，窗台上的小猫盯着一缕阳光。它追了十分钟，什么也没抓住，却把整个房间照亮了。</p>
    <p class="brief__reminder">
      <strong>今日小提醒：</strong>一点点行动，也值得记录。
    </p>
  </SectionCard>
</template>

<style scoped>
.brief__title {
  margin: 0 0 var(--space-1);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
}

.brief__story {
  color: var(--color-text-secondary);
}

.brief__reminder {
  margin-top: var(--space-3);
  padding: var(--space-2) var(--space-3);
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
}
</style>
