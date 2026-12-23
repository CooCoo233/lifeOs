<script setup lang="ts">
import { computed } from 'vue'
import { useAppStore } from '@/stores/app'
import { businessHour, formatWeekday, parseDateString } from '@/utils/date'

const props = defineProps<{
  userName: string
  date: string
  description?: string
}>()

const app = useAppStore()
const presentation = computed(() => {
  const hour = businessHour(app.now)
  if (hour < 6 || hour >= 23) return { period: 'night', greeting: '夜深了', line: '今天已经很努力了，早点休息，明天再慢慢来。' }
  if (hour >= 18) return { period: 'night', greeting: '晚上好', line: '一天慢慢收尾，把剩下的时间留给自己。' }
  if (hour >= 14) return { period: 'day', greeting: '下午好', line: '下午的时光还长，按自己的节奏一件件来。' }
  if (hour >= 11) return { period: 'day', greeting: '中午好', line: '先好好吃顿饭，休息一下再继续。' }
  return { period: 'day', greeting: '上午好', line: '新的一天开始了，先从最想完成的那件小事做起。' }
})
const dateLabel = computed(() => {
  const date = parseDateString(props.date)
  return `${date.getUTCMonth() + 1} 月 ${date.getUTCDate()} 日 · ${formatWeekday(props.date)}`
})
</script>

<template>
  <section class="welcome" :class="`welcome--${presentation.period}`" :data-period="presentation.period" data-testid="welcome-banner">
    <div class="welcome__text">
      <h1 class="welcome__title">{{ presentation.greeting }}，{{ userName }}</h1>
      <p class="welcome__desc">{{ description || presentation.line }}</p>
      <div class="welcome__chips">
        <span class="welcome__chip">{{ dateLabel }}</span>
        <span class="welcome__chip welcome__chip--muted" title="网页端尚未接通天气数据">天气 · 未接通</span>
        <span class="welcome__chip welcome__chip--muted" title="网页端尚未接通手环睡眠数据">昨夜睡眠 · 未接通</span>
        <slot />
      </div>
    </div>
    <div class="welcome__orb" aria-hidden="true"><span class="welcome__orb-core" /></div>
  </section>
</template>

<style scoped>
.welcome {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 22px 26px;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-panel);
  box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04);
  overflow: hidden;
}
.welcome::before {
  position: absolute;
  z-index: -1;
  inset: 0;
  background: linear-gradient(112deg, var(--color-primary-soft) 0%, var(--color-surface) 58%, var(--color-amber-soft) 100%);
  content: '';
  pointer-events: none;
}
.welcome--night::before {
  background: linear-gradient(112deg, var(--color-blue-soft) 0%, var(--color-surface) 62%, var(--color-primary-soft) 100%);
}
.welcome__text { display: grid; gap: 7px; min-width: 0; }
.welcome__title {
  font-family: Georgia, 'Songti SC', 'STSong', 'SimSun', serif;
  font-size: 30px;
  font-weight: 700;
  line-height: 1.25;
  overflow-wrap: anywhere;
}
.welcome__desc { font-size: 14px; color: var(--color-text-secondary); }
.welcome__chips { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 5px; }
.welcome__chip {
  padding: 4px 12px;
  border-radius: var(--radius-pill);
  background: color-mix(in srgb, var(--color-surface) 74%, transparent);
  border: 1px solid var(--color-line-soft);
  color: var(--color-primary-deep);
  font-size: 12px;
  font-weight: var(--font-weight-medium);
  white-space: nowrap;
}
.welcome__chip--muted { color: var(--color-text-secondary); }
/* 右侧太阳 / 月亮氛围光晕：纯 CSS 渐变圆，颜色随主题令牌 */
.welcome__orb {
  position: relative;
  flex: none;
  width: 118px;
  height: 118px;
  margin-inline-end: 6px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(var(--color-primary-rgb), 0.20) 0%, rgba(var(--color-primary-rgb), 0.07) 52%, transparent 72%);
}
.welcome__orb-core {
  position: absolute;
  inset: 27px;
  border-radius: 50%;
  background: radial-gradient(circle at 36% 32%, #fff7dd 0%, #f6cf7d 58%, #eda94e 100%);
  box-shadow: 0 0 34px 10px rgba(237, 169, 78, 0.38);
}
.welcome--night .welcome__orb {
  background: radial-gradient(circle, rgba(var(--color-primary-rgb), 0.16) 0%, transparent 70%);
}
.welcome--night .welcome__orb-core {
  background: radial-gradient(circle at 38% 34%, #ffffff 0%, #dbe7f5 60%, #a9c2de 100%);
  box-shadow: 0 0 30px 8px rgba(169, 194, 222, 0.42), inset -12px -6px 0 rgba(120, 150, 190, 0.35);
}
@media (max-width: 640px) {
  .welcome { padding: 18px; }
  .welcome__title { font-size: 24px; }
  .welcome__orb { width: 76px; height: 76px; }
  .welcome__orb-core { inset: 18px; }
}
</style>
