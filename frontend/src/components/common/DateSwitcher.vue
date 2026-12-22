<script setup lang="ts">
import { computed } from 'vue'
import { Button } from 'ant-design-vue'
import { useAppStore } from '@/stores'
import { isValidDateString, parseDateString } from '@/utils/date'
import BaseIcon from './BaseIcon.vue'
import BaseDatePicker from './BaseDatePicker.vue'
import { icons } from '@/assets/icons'

const appStore = useAppStore()
const props = defineProps<{ compact?: boolean; pastOnly?: boolean }>()
const atLimit = computed(() => props.pastOnly && appStore.currentDate >= appStore.today)
const caption = computed(() => {
  const date = parseDateString(appStore.currentDate)
  return `${date.getUTCMonth() + 1} 月 ${date.getUTCDate()} 日 · 周${'日一二三四五六'[date.getUTCDay()]}`
})
function onDateChange(value: string): void {
  if (isValidDateString(value) && (!props.pastOnly || value <= appStore.today)) {
    if (value === appStore.today) appStore.goToToday()
    else appStore.setCurrentDate(value)
  }
}
</script>

<template>
  <div class="date-switcher" :class="{ 'date-switcher--compact': compact }">
    <div class="date-switcher__controls">
    <div v-if="$slots['date-label']" class="date-switcher__heading"><slot name="date-label" /></div>
    <Button
      class="date-switcher__arrow" type="text"
      html-type="button"
      aria-label="前一天"
      @click="appStore.goToPreviousDay"
    >
      <BaseIcon :icon="icons.previous" :size="20" />
    </Button>
    <BaseDatePicker id="lifeos-work-date" label="当前工作日期" class="date-switcher__picker" :model-value="appStore.currentDate"
      hide-label required read-only :max="pastOnly ? appStore.today : undefined" @update:model-value="onDateChange" />
    <span v-if="compact" class="date-switcher__caption" aria-hidden="true">{{ caption }}</span>
    <Button
      class="date-switcher__arrow" type="text"
      html-type="button"
      aria-label="后一天"
      :disabled="atLimit"
      @click="appStore.goToNextDay"
    >
      <BaseIcon :icon="icons.next" :size="20" />
    </Button>
    </div>
    <div class="date-switcher__today-slot">
    <Transition name="return-today">
    <Button
      v-if="!appStore.isToday"
      class="date-switcher__today" type="text"
      aria-label="回到今天"
      html-type="button"
      @click="appStore.goToToday"
    >
      回到今天
    </Button>
    </Transition>
    </div>
  </div>
</template>

<style scoped>
.date-switcher {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: var(--space-1);
  max-width: 100%;
}

.date-switcher__controls {
  display: grid;
  grid-template-columns: var(--control-height-sm) 148px var(--control-height-sm);
  align-items: center;
  column-gap: var(--space-1);
  row-gap: var(--space-2);
}

.date-switcher__heading {
  grid-column: 2;
  grid-row: 1;
  justify-self: center;
}

.date-switcher__picker {
  --date-field-height: var(--control-height-sm);
  grid-column: 2;
  grid-row: 2;
  width: 148px;
  height: var(--control-height-sm);
  cursor: pointer;
}
.date-switcher__picker :deep(input) { cursor: pointer; }
.date-switcher__arrow {
  grid-row: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: max(var(--control-height-sm), 40px);
  min-width: 40px;
  height: max(var(--control-height-sm), 40px);
  min-height: 40px;
  padding: 0;
}
/* 保留操作空间，避免日期框和顶部标题随按钮出现而移动。 */
.date-switcher__today-slot { width: 84px; height: var(--control-height-sm); }
.date-switcher__today {
  height: var(--control-height-sm);
  padding-inline: var(--space-2);
  color: var(--color-primary-deep);
}
.return-today-enter-active,
.return-today-leave-active { transition: opacity var(--motion-standard) ease, transform var(--motion-standard) ease; }
.return-today-enter-from,
.return-today-leave-to { opacity: 0; transform: translateX(-4px); }
.return-today-leave-active { pointer-events: none; }
.date-switcher--compact .date-switcher__controls { position: relative; grid-template-columns: 44px 160px 44px; row-gap: 0; }
.date-switcher--compact .date-switcher__picker,
.date-switcher--compact .date-switcher__arrow { grid-row: 1; }
.date-switcher--compact .date-switcher__picker { --date-field-height: 40px; width: 160px; height: 40px; }
.date-switcher--compact .date-switcher__picker :deep(input) { color: transparent; }
.date-switcher__caption {
  position: absolute; grid-area: 1 / 2; align-self: center; inset-inline: 20px;
  color: var(--color-text-secondary); font-size: var(--font-size-sm); pointer-events: none; white-space: nowrap;
}
.date-switcher--compact .date-switcher__arrow,
.date-switcher--compact .date-switcher__today {
  align-self: center; height: 40px; border-radius: 14px; background: var(--color-surface-3);
}
.date-switcher--compact .date-switcher__arrow { width: 44px; min-width: 44px; }
.date-switcher--compact .date-switcher__today-slot { width: auto; min-width: 84px; height: 40px; }
.date-switcher--compact .date-switcher__today { min-width: 84px; white-space: nowrap; background: var(--color-primary-soft); }
@media (max-width: 440px) {
  .date-switcher--compact .date-switcher__controls { grid-template-columns: 40px 138px 40px; }
  .date-switcher--compact .date-switcher__picker { width: 138px; }
  .date-switcher--compact .date-switcher__arrow { width: 40px; min-width: 40px; }
  .date-switcher__caption { inset-inline: 12px; }
}
@media (max-width: 360px) {
  .date-switcher {
    position: relative;
    padding-bottom: calc(var(--control-height-sm) + var(--space-1));
  }
  .date-switcher__today-slot {
    position: absolute;
    left: calc(var(--control-height-sm) + var(--space-1));
    bottom: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .return-today-enter-active,
  .return-today-leave-active { transition: none; }
  .return-today-enter-from,
  .return-today-leave-to { transform: none; }
}
</style>
