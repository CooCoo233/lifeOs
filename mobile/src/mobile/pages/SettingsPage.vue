<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useHabitsStore } from '@/stores/habits'
import { usePlansStore } from '@/stores/plans'
import { useTasksStore } from '@/stores/tasks'
import { f3Mode } from '@/config/api'
import { themeChoices, themeId } from '@/mobile/theme'
import { briefTime, notifyEnabled, saveLocalPrefs } from '@/mobile/profile'
import { offlineRefusal } from '@/mobile/actions'
import { pageError } from '@/mobile/feedback'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import TimeSheet from '@/mobile/parts/TimeSheet.vue'

const auth = useAuthStore()
const router = useRouter()
const password = ref(false)
const clock = ref(false)
const themeName = () => themeChoices.find((item) => item.id === themeId.value)?.name ?? '清新绿'
function toggleNotify() {
  notifyEnabled.value = !notifyEnabled.value
  saveLocalPrefs()
}
function setBrief(value: string) {
  briefTime.value = value
  saveLocalPrefs()
  clock.value = false
}
async function logout() {
  const refused = offlineRefusal('logout')
  if (refused) { pageError.value = refused; return }
  await auth.logout()
  if (auth.logoutStatus === 'local-only') pageError.value = '本机已退出，但没能确认服务端会话已撤销。'
}
function exportLoaded() {
  const payload = {
    scope: 'browser-loaded-records',
    exportedAt: new Date().toISOString(),
    habits: useHabitsStore().habits,
    plans: usePlansStore().plans,
    tasks: useTasksStore().tasks,
  }
  const file = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = 'lifeos-loaded.json'
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div data-testid="mobile-settings">
    <header class="m-subhead"><RouterLink class="m-icon-btn" to="/me" aria-label="返回">‹</RouterLink><h1>设置</h1></header>
    <h2 class="m-group">账号</h2>
    <div class="m-menu">
      <button class="m-menu__row" type="button" @click="router.push('/me')"><span>头像和显示名</span><small>{{ auth.nickname }}</small></button>
      <button class="m-menu__row" type="button" @click="password = true">修改密码</button>
    </div>
    <h2 class="m-group">通用</h2>
    <div class="m-menu">
      <RouterLink class="m-menu__row" to="/settings/appearance"><span>主题外观</span><small>{{ themeName() }}</small></RouterLink>
      <button class="m-menu__row" type="button" @click="toggleNotify"><span>提醒通知</span><i class="m-switch" :class="{ 'is-on': notifyEnabled }"><i /></i></button>
      <button class="m-menu__row" type="button" @click="clock = true"><span>每日简报时间</span><small>{{ briefTime }}</small></button>
    </div>
    <p class="m-hint">提醒开关和简报时间只保存在这台设备，不会改变服务器的简报，也不会发推送。</p>
    <h2 class="m-group">数据</h2>
    <div class="m-menu">
      <button class="m-menu__row" type="button" @click="exportLoaded">导出已加载的数据</button>
      <button class="m-menu__row" type="button" @click="f3Mode === 'legacy' ? pageError = '当前工作区没有回收站接口。' : router.push('/settings/recycle-bin')">回收站</button>
    </div>
    <h2 class="m-group">关于</h2>
    <div class="m-menu"><p class="m-menu__row">LifeOS 手机布局 · 使用现有网页接口</p></div>
    <button class="m-danger" type="button" style="width:100%;margin-top:18px" @click="logout">退出登录</button>
    <BottomSheet v-if="password" title="修改密码" @close="password = false">
      <p>账号服务没有修改密码的接口。这里不会提交，也不会显示修改成功。</p>
    </BottomSheet>
    <TimeSheet v-if="clock" :value="briefTime" @close="clock = false" @pick="setBrief" />
  </div>
</template>
