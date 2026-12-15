<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { letterAvatar } from '@/mobile/logic'
import { shownName } from '@/mobile/profile'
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
const habitSummary = computed(() => habits.getDailySummary(app.today))
const planSummary = computed(() => plans.getDailySummary(app.today))
const taskSummary = computed(() => tasks.getDailySummary(app.today))
const menu = [
  { name: '历史记录', sub: '月历热力图', to: '/history', icon: 'M4.7 8.4A8.5 8.5 0 1 1 3.6 13M12 8v4.5l3 1.8' },
  { name: '健康数据', sub: '后续 · 手环未连接', icon: 'M3 12h4.2l2.4-6.5 4 13 2.4-6.5H21', act: () => { health.value = true } },
  { name: '回收站', sub: '已删除的内容', icon: 'M4.5 6.5h15M7 6.5l.8 13h8.4l.8-13', act: openRecycle },
  { name: '设置', sub: '账号与偏好', to: '/settings', icon: 'M4 7h16M4 12h16M4 17h16' },
  { name: '主题外观', sub: '四套本机主题', to: '/settings/appearance', icon: 'M12 3.5a8.5 8.5 0 1 0 .01 0Z' },
  { name: '关于', sub: '说明', icon: 'M12 11v5.5', act: () => { about.value = true } },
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
    <button class="m-hero" type="button" @click="profile = true">
      <span class="m-avatar">{{ letterAvatar(name) }}</span>
      <span><strong>{{ name }}</strong><small class="m-kicker">{{ auth.username }}</small><small class="m-kicker">个人空间</small></span>
    </button>
    <div class="m-stats">
      <div><strong>{{ habitSummary.done }}/{{ habitSummary.total }}</strong><span>习惯</span></div>
      <div><strong>{{ planSummary.done }}/{{ planSummary.total }}</strong><span>计划</span></div>
      <div><strong>{{ taskSummary.done }}/{{ taskSummary.total }}</strong><span>任务</span></div>
    </div>
    <nav class="m-menu m-rows">
      <template v-for="item in menu" :key="item.name">
        <RouterLink v-if="item.to" class="m-menu__row" :to="item.to">
          <span class="m-menu__tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="item.icon" /></svg></span>
          <span class="m-menu__body"><strong>{{ item.name }}</strong><small>{{ item.sub }}</small></span>
          <svg class="m-menu__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m9 5 7 7-7 7" /></svg>
        </RouterLink>
        <button v-else class="m-menu__row" type="button" @click="item.act?.()">
          <span class="m-menu__tile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path :d="item.icon" /></svg></span>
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
