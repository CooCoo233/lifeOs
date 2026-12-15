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
    { name: '健康数据', sub: '手环未连接', tone: 'b', icon: 'M3 12h4.2l2.4-6.5 4 13 2.4-6.5H21', act: () => { health.value = true } },
    { name: '回收站', sub: '已删除项目保留 30 天', tone: 'a', icon: 'M4.5 6.5h15M7 6.5l.8 13h8.4l.8-13', act: openRecycle },
  ],
  [
    { name: '设置', sub: '账户、日历与提醒', to: '/settings', tone: 's', icon: 'M4 7h16M4 12h16M4 17h16' },
    { name: '主题外观', sub: themeLabel.value, to: '/settings/appearance', tone: 'g', icon: 'M12 3.5a8.5 8.5 0 1 0 .01 0Z' },
    { name: '关于 LifeOS', sub: '版本与项目说明', tone: 'b', icon: 'M12 11v5.5M12 8h.01', act: () => { about.value = true } },
  ],
])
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
    <section class="m-profile">
      <span class="m-avatar">{{ letterAvatar(name) }}</span>
      <span class="m-profile__text"><strong>{{ name }}</strong><small>个人账户</small><em>LifeOS 个人工作空间</em></span>
      <button class="m-profile-edit" type="button" @click="profile = true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg>编辑资料</button>
    </section>
    <section class="m-stats">
      <div><strong>{{ streak }}<small> 天</small></strong><span>连续打卡</span></div>
      <div><strong>{{ weekDone }}<small> 项</small></strong><span>本周完成</span></div>
      <div><strong>{{ habitTotal }}<small> 个</small></strong><span>习惯总数</span></div>
    </section>
    <nav v-for="(group, index) in menuGroups" :key="index" class="m-menu m-rows">
      <template v-for="item in group" :key="item.name">
        <RouterLink v-if="item.to" class="m-menu__row" :to="item.to">
          <span class="m-menu__tile" :data-tone="item.tone" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="item.icon" /></svg></span>
          <span class="m-menu__body"><strong>{{ item.name }}</strong><small>{{ item.sub }}</small></span>
          <svg class="m-menu__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m9 5 7 7-7 7" /></svg>
        </RouterLink>
        <button v-else class="m-menu__row" type="button" @click="item.act?.()">
          <span class="m-menu__tile" :data-tone="item.tone" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="item.icon" /></svg></span>
          <span class="m-menu__body"><strong>{{ item.name }}</strong><small>{{ item.sub }}</small></span>
          <svg class="m-menu__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m9 5 7 7-7 7" /></svg>
        </button>
      </template>
    </nav>
    <RecordSheet v-if="profile" kind="profile" title="个人资料" :date="app.today" :server-name="auth.nickname" @close="profile = false" @done="profile = false" />
    <BottomSheet v-if="health" title="健康数据" @close="health = false"><p>健康数据页以后再做。手环还没有连接，这里不会显示假的步数或睡眠。</p></BottomSheet>
    <BottomSheet v-if="about" title="关于" @close="about = false"><p>LifeOS 把习惯、计划和任务放在同一个工作日里。手机布局使用现有网页接口。</p><button class="m-danger" type="button" @click="logout">退出登录</button></BottomSheet>
  </div>
</template>
