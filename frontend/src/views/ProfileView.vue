<script setup lang="ts">
import { computed } from 'vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { formatDisplayDate, formatWeekday } from '@/utils/date'

const auth = useAuthStore()
const appStore = useAppStore()

const displayName = computed(() => auth.nickname || auth.username || '朋友')
const initial = computed(() => displayName.value.slice(0, 1).toUpperCase())
const todayText = computed(() => `${formatDisplayDate(appStore.today)} · ${formatWeekday(appStore.today)}`)

/** 入口卡：健康页路由由外壳组注册，此处先用路径跳转。 */
const entries = [
  { to: '/health', icon: icons.habits, title: '健康数据', hint: '睡眠、步数与心率，慢慢养好身体' },
  { to: '/history', icon: icons.history, title: '历史回顾', hint: '月历色块、选中日详情与报告存档' },
  { to: '/settings', icon: icons.settings, title: '设置', hint: '主题外观、日历偏好与账户' },
  { to: '/settings/recycle-bin', icon: icons.delete, title: '回收站', hint: '已删除的项目，保留期内可查看' },
] as const
</script>

<template>
  <div class="profile">
    <section class="profile__head" aria-label="个人主页">
      <span class="profile__avatar" aria-hidden="true">{{ initial }}</span>
      <div class="profile__identity">
        <h2 class="profile__name">{{ displayName }}</h2>
        <p class="profile__meta">
          {{ auth.accessToken ? '已登录' : '未登录' }}
          <template v-if="auth.username && auth.username !== auth.nickname"> · {{ auth.username }}</template>
          · 今天是 {{ todayText }}
        </p>
        <p class="profile__warm">把日子过成自己的节奏，一天一点点来。</p>
      </div>
    </section>

    <section class="profile__stats" aria-label="今日与本周统计">
      <article class="profile__stat">
        <h3>今日完成</h3>
        <p class="profile__stat-value">待接入</p>
        <p class="profile__stat-hint">今日的实际完成统计接入后会显示在这里，数字以真实记录为准。</p>
      </article>
      <article class="profile__stat">
        <h3>本周打卡</h3>
        <p class="profile__stat-value">待接入</p>
        <p class="profile__stat-hint">本周的打卡汇总接入后会显示在这里，预期只作辅助、例外不算未完成。</p>
      </article>
    </section>

    <nav class="profile__entries" aria-label="个人主页入口">
      <RouterLink v-for="entry in entries" :key="entry.to" class="profile__entry" :to="entry.to">
        <span class="profile__entry-icon"><BaseIcon :icon="entry.icon" :size="20" /></span>
        <span class="profile__entry-body">
          <strong>{{ entry.title }}</strong>
          <small>{{ entry.hint }}</small>
        </span>
        <BaseIcon class="profile__entry-next" :icon="icons.next" :size="16" />
      </RouterLink>
    </nav>
  </div>
</template>

<style scoped>
.profile { display: grid; gap: 18px; max-width: 880px; margin: 0 auto; }
.profile__head {
  display: flex; align-items: center; gap: 20px; padding: 26px 28px;
  background: linear-gradient(135deg, var(--color-surface), var(--color-primary-soft));
  border: 1px solid var(--color-line-soft); border-radius: 20px;
  box-shadow: 0 8px 28px rgba(var(--color-overlay-rgb), .07);
}
.profile__avatar {
  display: grid; place-items: center; flex: 0 0 84px; height: 84px; border-radius: 50%;
  background: var(--color-surface); color: var(--color-primary-deep);
  font-size: 36px; font-weight: 700;
  box-shadow: inset 0 0 0 1px var(--color-primary-border), 0 6px 18px rgba(var(--color-primary-rgb), .18);
}
.profile__identity { min-width: 0; overflow-wrap: anywhere; }
.profile__name { font-size: 24px; letter-spacing: .01em; }
.profile__meta { margin-top: 5px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.profile__warm { margin-top: 10px; color: var(--color-primary-deep); font-size: var(--font-size-sm); }

.profile__stats { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.profile__stat {
  padding: 20px 22px; background: var(--color-surface);
  border: 1px solid var(--color-line-soft); border-radius: 18px;
  box-shadow: 0 6px 24px rgba(var(--color-overlay-rgb), .06);
}
.profile__stat h3 { font-size: var(--font-size-base); }
.profile__stat-value {
  margin-top: 10px; color: var(--color-text-secondary);
  font-size: 22px; font-weight: var(--font-weight-semibold); letter-spacing: .04em;
}
.profile__stat-hint { margin-top: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); line-height: 1.65; }

.profile__entries { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.profile__entry {
  display: flex; align-items: center; gap: 14px; padding: 18px 20px;
  background: var(--color-surface); border: 1px solid var(--color-line-soft); border-radius: 18px;
  box-shadow: 0 6px 24px rgba(var(--color-overlay-rgb), .05); color: var(--color-text);
  transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease, transform var(--motion-fast) ease;
}
.profile__entry:hover {
  background: var(--color-primary-soft); border-color: var(--color-primary-border);
  color: var(--color-primary-deep); transform: translateY(-1px);
}
.profile__entry:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
.profile__entry-icon {
  display: grid; place-items: center; flex: 0 0 44px; height: 44px; border-radius: 14px;
  background: var(--color-primary-soft); color: var(--color-primary-deep);
  box-shadow: inset 0 0 0 1px var(--color-primary-border);
}
.profile__entry-body { display: grid; gap: 2px; min-width: 0; }
.profile__entry-body small { color: var(--color-text-secondary); line-height: 1.55; }
.profile__entry-next { margin-inline-start: auto; flex: none; color: var(--color-text-muted); }

@media (max-width: 640px) {
  .profile__head { flex-wrap: wrap; padding: 22px; }
  .profile__stats, .profile__entries { grid-template-columns: minmax(0, 1fr); }
}
@media (prefers-reduced-motion: reduce) {
  .profile__entry { transition: none; }
  .profile__entry:hover { transform: none; }
}
</style>
