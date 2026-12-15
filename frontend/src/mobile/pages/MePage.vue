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
      <span><strong>{{ name }}</strong><small class="m-kicker">{{ auth.username }}</small></span>
    </button>
    <div class="m-stats">
      <div><strong>{{ habitSummary.done }}/{{ habitSummary.total }}</strong><span>习惯</span></div>
      <div><strong>{{ planSummary.done }}/{{ planSummary.total }}</strong><span>计划</span></div>
      <div><strong>{{ taskSummary.done }}/{{ taskSummary.total }}</strong><span>任务</span></div>
    </div>
    <nav class="m-menu">
      <RouterLink class="m-menu__row" to="/history">历史记录</RouterLink>
      <button class="m-menu__row" type="button" @click="health = true"><span>健康数据</span><small>后续 · 手环未连接</small></button>
      <button class="m-menu__row" type="button" @click="openRecycle">回收站</button>
      <RouterLink class="m-menu__row" to="/settings">设置</RouterLink>
      <RouterLink class="m-menu__row" to="/settings/appearance">主题外观</RouterLink>
      <button class="m-menu__row" type="button" @click="about = true">关于</button>
    </nav>
    <RecordSheet v-if="profile" kind="profile" title="个人资料" :date="app.today" :server-name="auth.nickname" @close="profile = false" @done="profile = false" />
    <BottomSheet v-if="health" title="健康数据" @close="health = false"><p>健康数据页以后再做。手环还没有连接，这里不会显示假的步数或睡眠。</p></BottomSheet>
    <BottomSheet v-if="about" title="关于" @close="about = false"><p>LifeOS 把习惯、计划和任务放在同一个工作日里。手机布局使用现有网页接口。</p><button class="m-danger" type="button" @click="logout">退出登录</button></BottomSheet>
  </div>
</template>
