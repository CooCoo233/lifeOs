<script setup lang="ts">
import { ref } from 'vue'
import { Button, DatePicker } from 'ant-design-vue'
import zhCN from 'ant-design-vue/es/date-picker/locale/zh_CN'
import 'dayjs/locale/zh-cn'
import { useAppStore } from '@/stores'
import { isValidDateString } from '@/utils/date'
import BaseIcon from './BaseIcon.vue'
import { icons } from '@/assets/icons'

const appStore = useAppStore()
const pickerOpen = ref(false)
const pickerLocale = {
  ...zhCN,
  lang: {
    ...zhCN.lang,
    monthFormat: 'M',
    shortMonths: Array.from({ length: 12 }, (_, index) => String(index + 1)),
  },
}

function onDateChange(value: unknown): void {
  if (typeof value === 'string' && isValidDateString(value)) {
    appStore.setCurrentDate(value)
  }
}
</script>

<template>
  <div class="date-switcher">
    <div class="date-switcher__controls">
    <div v-if="$slots['date-label']" class="date-switcher__heading"><slot name="date-label" /></div>
    <Button
      class="date-switcher__arrow" type="text"
      html-type="button"
      aria-label="前一天"
      @click="appStore.goToPreviousDay"
    >
      <BaseIcon :symbol-id="icons.previous" />
    </Button>
    <label class="date-switcher__label" for="lifeos-work-date">当前工作日期</label>
    <DatePicker
      id="lifeos-work-date"
      v-model:open="pickerOpen"
      class="date-switcher__picker"
      popup-class-name="lifeos-date-popup"
      :value="appStore.currentDate"
      :locale="pickerLocale"
      format="YYYY-MM-DD"
      value-format="YYYY-MM-DD"
      :allow-clear="false"
      :show-today="false"
      :input-read-only="true"
      aria-label="当前工作日期"
      @click="pickerOpen = true"
      @change="onDateChange"
    >
      <template #suffixIcon><BaseIcon :symbol-id="icons.calendar" /></template>
    </DatePicker>
    <Button
      class="date-switcher__arrow" type="text"
      html-type="button"
      aria-label="后一天"
      @click="appStore.goToNextDay"
    >
      <BaseIcon :symbol-id="icons.next" />
    </Button>
    </div>
    <div class="date-switcher__today-slot">
    <Transition name="return-today">
    <Button
      v-if="!appStore.isToday"
      class="date-switcher__today" type="text"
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
  grid-column: 2;
  grid-row: 2;
  width: 148px;
  height: var(--control-height-sm);
  cursor: pointer;
}
.date-switcher__picker :deep(input) { cursor: pointer; }
.date-switcher__label {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
.date-switcher__arrow {
  grid-row: 2;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: var(--control-height-sm);
  height: var(--control-height-sm);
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
.return-today-leave-active { transition: opacity 180ms ease, transform 180ms ease; }
.return-today-enter-from,
.return-today-leave-to { opacity: 0; transform: translateX(-4px); }
.return-today-leave-active { pointer-events: none; }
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

<style>
/* 弹层挂载在 body，使用官方 popupClassName 限定窄屏样式。 */
@media (max-width: 360px) {
  .lifeos-date-popup .ant-picker-date-panel {
    width: calc(100vw - 16px);
  }
  .lifeos-date-popup .ant-picker-date-panel .ant-picker-content {
    width: 100%;
  }
  .lifeos-date-popup .ant-picker-date-panel .ant-picker-content th,
  .lifeos-date-popup .ant-picker-date-panel .ant-picker-content td {
    width: calc(100% / 7);
    min-width: 0;
  }
}
</style>
