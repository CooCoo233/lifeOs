<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { letterAvatar, weekDates } from '@/mobile/logic'
import { shownName } from '@/mobile/profile'
import { themeChoices, themeId } from '@/mobile/theme'
import { offlineRefusal } from '@/mobile/actions'
import { pageError } from '@/mobile/feedback'
import RecordSheet from '@/mobile/parts/RecordSheet.vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'

const app = useAppStore()
const auth = useAuthStore()
const habits = useHabitsStore()
const plans = usePlansStore()
const tasks = useTasksStore()
const router = useRouter()
const profile = ref(false)
const about = ref(false)
const health = ref(false)
const name = computed(() => shownName(auth.nickname))
const streak = computed(() => habits.getDailyHabits(app.today).reduce((best, item) => Math.max(best, item.streak), 0))
const weekDone = computed(() => weekDates(app.today, app.weekStartsOn).reduce((sum, day) => sum + habits.getDailySummary(day).done + plans.getDailySummary(day).done + tasks.getDailySummary(day).done, 0))
const habitTotal = computed(() => habits.getDailySummary(app.today).total)
const themeLabel = computed(() => {
  const theme = themeChoices.find((item) => item.id === themeId.value)
  return theme?.id === 'fresh' ? '清新绿 · 默认' : (theme?.name ?? '清新绿 · 默认')
})
const menuGroups = computed(() => [
  [
    { name: '历史记录', sub: '月历、快照和完成趋势', to: '/history', tone: 'g', icon: 'M4.7 8.4A8.5 8.5 0 1 1 3.6 13M12 8v4.5l3 1.8' },
    { name: '健康数据', sub: '待开发 · 手环未连接', tone: 'b', icon: 'M3 12h4.2l2.4-6.5 4 13 2.4-6.5H21', act: () => { health.value = true } },
    { name: '回收站', sub: '已删除项目保留 30 天', tone: 'a', icon: 'M4.5 6.5h15M7 6.5l.8 13h8.4l.8-13', act: openRecycle },
  ],
  [
    { name: '设置', sub: '账户、日历与提醒', to: '/settings', tone: 's', icon: 'M4 7h16M4 12h16M4 17h16' },
    { name: '主题外观', sub: themeLabel.value, to: '/settings/appearance', tone: 'g', icon: 'M12 3.5a8.5 8.5 0 1 0 .01 0Z' },
    { name: '关于 LifeOS', sub: '版本与项目说明', tone: 'b', icon: 'M12 11v5.5M12 8h.01', act: () => { about.value = true } },
  ],
])
const healthCards = [
  { name: '睡眠', sub: '入睡、醒来与时长', tone: 'b', icon: 'M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z' },
  { name: '心率', sub: '静息与日常心率', tone: 'a', icon: 'M12 20.5S4 15.5 4 9.8A4.6 4.6 0 0 1 12 7a4.6 4.6 0 0 1 8 2.8c0 5.7-8 10.7-8 10.7Z' },
  { name: '步数', sub: '每日活动量', tone: 'g', icon: 'M7 4.5a2 2 0 1 1 0 4 2 2 0 0 1 0-4Zm10 6a2 2 0 1 1 0 4 2 2 0 0 1 0-4ZM5.5 13.5c2.5 0 4 1.2 4 3.2 0 1.6-1.2 2.8-3 2.8s-3-1.2-3-3c0-1.7.8-3 2-3Zm13 6c2.5 0 4 1.2 4 3.2 0 1.6-1.2 2.8-3 2.8s-3-1.2-3-3c0-1.7.8-3 2-3Z' },
]
function openRecycle() {
  if (f3Mode === 'legacy') { pageError.value = '当前工作区没有回收站接口。'; return }
  void router.push('/settings/recycle-bin')
}
async function logout() {
  const refused = offlineRefusal('logout')
  if (refused) { pageError.value = refused; return }
  await auth.logout()
  if (auth.logoutStatus === 'local-only') pageError.value = '本机已退出，但没能确认服务端会话已撤销。'
}
</script>

<template>
  <div data-testid="mobile-me">
    <template v-if="health">
      <header class="subpage-head">
        <button class="m-back" type="button" aria-label="返回" @click="health = false">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
        </button>
        <h1>健康数据</h1>
        <span class="health-badge">待开发</span>
      </header>
      <section class="m-card health-hero">
        <span class="health-hero-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4.2l2.4-6.5 4 13 2.4-6.5H21" /></svg></span>
        <b>手环还没有连接</b>
        <p>这一页还在开发中。连接手环后，睡眠、心率和步数会显示在这里；现在不显示任何示例数字。</p>
      </section>
      <div class="health-grid">
        <section v-for="item in healthCards" :key="item.name" class="m-card health-card">
          <span class="tile" :class="`tone-${item.tone}`" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="item.icon" /></svg></span>
          <b>{{ item.name }}</b>
          <span class="health-state">待开发</span>
          <p>{{ item.sub }}</p>
        </section>
      </div>
      <p class="health-note">数据通道接通之前，这里只占位，不会把假数据当成你的健康记录。</p>
    </template>
    <template v-else>
    <section class="m-card profile">
      <span class="profile-avatar" aria-hidden="true">{{ letterAvatar(name) }}</span>
      <span class="profile-text">
        <strong>{{ name }}</strong>
        <small class="account">个人账户</small>
        <em class="workspace">LifeOS 个人工作空间</em>
      </span>
      <button class="profile-edit" type="button" @click="profile = true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg>编辑资料
      </button>
    </section>
    <section class="m-card me-stats" aria-label="个人数据">
      <div class="stat"><span class="v">{{ streak }}<small> 天</small></span><span class="k">连续打卡</span></div>
      <div class="stat"><span class="v">{{ weekDone }}<small> 项</small></span><span class="k">本周完成</span></div>
      <div class="stat"><span class="v">{{ habitTotal }}<small> 个</small></span><span class="k">习惯总数</span></div>
    </section>
    <nav v-for="(group, index) in menuGroups" :key="index" class="m-card menu" :aria-label="index === 0 ? '记录与数据' : '设置与关于'">
      <template v-for="item in group" :key="item.name">
        <RouterLink v-if="item.to" class="menu-row" :to="item.to">
          <span class="tile" :class="`tone-${item.tone}`" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="item.icon" /></svg></span>
          <span class="body"><span class="name">{{ item.name }}</span><span class="sub">{{ item.sub }}</span></span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </RouterLink>
        <button v-else class="menu-row" type="button" @click="item.act?.()">
          <span class="tile" :class="`tone-${item.tone}`" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path :d="item.icon" /></svg></span>
          <span class="body"><span class="name">{{ item.name }}</span><span class="sub">{{ item.sub }}</span></span>
          <svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </template>
    </nav>
    <p class="version">LifeOS 手机端 · v1.0</p>
    </template>
    <RecordSheet v-if="profile" kind="profile" title="个人资料" :date="app.today" :server-name="auth.nickname" @close="profile = false" @done="profile = false" />
    <BottomSheet v-if="about" title="关于" @close="about = false">
      <p class="sheet-text">LifeOS 把习惯、计划和任务放在同一个工作日里。手机布局使用现有网页接口。</p>
      <button class="logout-btn" type="button" @click="logout">退出登录</button>
    </BottomSheet>
  </div>
</template>

<style scoped>
/* 我的：个人头区 → 三格数据 → 两组菜单（原型 .profile/.me-stats/.menu 取值） */
.profile { position: relative; display: flex; align-items: center; gap: 12px; padding: 20px 18px; }
.profile-avatar {
  display: grid; width: 68px; height: 68px; flex: none; place-items: center;
  border: 1px solid var(--primary-border); border-radius: 50%;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 30px; font-weight: 800;
}
.profile-text { flex: 1; min-width: 0; }
.profile-text strong {
  display: block; font-size: 25px; font-weight: 700; line-height: 1.2; letter-spacing: -0.01em;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.profile-text .account { display: block; margin-top: 5px; color: var(--ink-2); font-size: 13px; }
.profile-text .workspace { display: block; margin-top: 3px; color: var(--primary-ink); font-size: 12px; font-style: normal; font-weight: 600; }
.profile-edit {
  display: flex; align-items: center; gap: 5px; flex: none; min-height: 36px;
  margin-left: auto; padding: 8px 11px;
  border: 1px solid var(--primary-border); border-radius: 999px;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 12.5px; font-weight: 700;
}
.profile-edit svg { width: 14px; height: 14px; }
.profile-edit:active { background: var(--done); }

.me-stats { display: grid; grid-template-columns: 1fr 1fr 1fr; margin-top: 14px; padding: 16px 6px; }
.stat { padding: 0 6px; text-align: center; }
.stat + .stat { border-left: 1px solid var(--surface-2); }
.stat .v { display: block; font-size: 20px; font-weight: 700; line-height: 1.2; font-variant-numeric: tabular-nums; }
.stat .v small { color: var(--ink-3); font-size: 12.5px; font-weight: 500; }
.stat .k { display: block; margin-top: 4px; color: var(--ink-2); font-size: 11.5px; }

.menu { margin-top: 14px; overflow: hidden; }
.menu-row {
  display: flex; align-items: center; gap: 13px; width: 100%; min-height: 71px;
  padding: 12px 14px 12px 16px; text-align: left; transition: background 0.15s ease;
}
.menu-row + .menu-row { border-top: 1px solid var(--surface-2); }
.menu-row:active { background: var(--done); }
.tile { display: grid; width: 42px; height: 42px; flex: none; place-items: center; border-radius: 14px; }
.tile svg { width: 22px; height: 22px; }
.tone-g { background: var(--primary-soft); color: var(--primary); }
.tone-b { background: var(--tile-blue); color: var(--blue); }
.tone-a { background: var(--tile-amber); color: var(--amber); }
.tone-s { background: var(--surface-2); color: var(--ink-2); }
.body { flex: 1; min-width: 0; }
.name { display: block; font-size: 15.5px; font-weight: 600; line-height: 1.35; }
.sub { display: block; margin-top: 2px; color: var(--ink-2); font-size: 12.5px; line-height: 1.4; }
.chev { width: 18px; height: 18px; flex: none; color: var(--ink-3); }
.version { margin: 23px 0 4px; color: var(--ink-3); font-size: 11.5px; text-align: center; }

.sheet-text { color: var(--ink-2); font-size: 14px; line-height: 1.75; }
.logout-btn {
  width: 100%; min-height: 54px; margin-top: 18px; padding: 14px;
  border: 1px solid var(--now-border); border-radius: 16px;
  background: var(--now-soft); color: var(--red);
  font-size: 15.5px; font-weight: 700;
}
.logout-btn:active { transform: scale(0.99); }

.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
.health-badge { margin-left: auto; padding: 3px 10px; border-radius: 999px; background: var(--tile-amber); color: var(--amber); font-size: 12px; font-weight: 700; }
.health-hero { padding: 26px 22px; text-align: center; }
.health-hero-icon { display: grid; width: 64px; height: 64px; margin: 0 auto 13px; place-items: center; border: 1px solid var(--primary-soft-border); border-radius: 50%; background: var(--primary-soft); color: var(--primary); }
.health-hero-icon svg { width: 31px; height: 31px; }
.health-hero b { display: block; font-size: 17px; }
.health-hero p { max-width: 290px; margin: 7px auto 0; color: var(--ink-2); font-size: 13.5px; line-height: 1.75; }
.health-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 14px; }
.health-card { padding: 17px 16px; }
.health-card .tile { margin-bottom: 11px; }
.health-card b { font-size: 15.5px; }
.health-state { float: right; padding: 2px 8px; border-radius: 999px; background: var(--surface-2); color: var(--ink-2); font-size: 11.5px; font-weight: 700; }
.health-card p { margin-top: 4px; color: var(--ink-2); font-size: 12.5px; line-height: 1.6; clear: both; }
.health-note { margin: 16px 4px 0; color: var(--ink-3); font-size: 12.5px; line-height: 1.65; text-align: center; }

@media (prefers-reduced-motion: reduce) {
  .menu-row { transition: none; }
  .logout-btn:active { transform: none; }
}
</style>
