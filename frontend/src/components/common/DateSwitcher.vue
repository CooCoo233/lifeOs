<script setup lang="ts">
import { useAppStore } from '@/stores'
import { isValidDateString } from '@/utils/date'

const appStore = useAppStore()

function onDateInput(event: Event): void {
  const value = (event.target as HTMLInputElement).value
  if (isValidDateString(value)) {
    appStore.setCurrentDate(value)
  }
}
</script>

<template>
  <div class="date-switcher">
    <button
      class="btn btn--sm"
      type="button"
      aria-label="前一天"
      @click="appStore.goToPreviousDay"
    >
      ‹
    </button>
    <input
      class="form-input date-switcher__input"
      type="date"
      :value="appStore.currentDate"
      aria-label="当前工作日期"
      @change="onDateInput"
    />
    <button
      class="btn btn--sm"
      type="button"
      aria-label="后一天"
      @click="appStore.goToNextDay"
    >
      ›
    </button>
    <button
      v-if="!appStore.isToday"
      class="btn btn--sm btn--primary"
      type="button"
      @click="appStore.goToToday"
    >
      回到今天
    </button>
  </div>
</template>

<style scoped>
.date-switcher {
  display: flex;
  align-items: center;
  gap: var(--space-1);
}

.date-switcher__input {
  width: 148px;
  min-height: 30px;
  padding: var(--space-1) var(--space-2);
  font-size: var(--font-size-sm);
}
</style>