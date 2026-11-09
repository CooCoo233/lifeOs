<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { useRoute } from 'vue-router'
import { computed, ref } from 'vue'
import { useAppStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import { formatWeekday } from '@/utils/date'
import BaseBadge from '@/components/common/BaseBadge.vue'
import DateSwitcher from '@/components/common/DateSwitcher.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import AuthDialog from '@/components/layout/AuthDialog.vue'

const route = useRoute()
const appStore = useAppStore()
const auth = useAuthStore()
const authOpen = ref(false)

function handleAuth(): void {
  if (auth.restoreStatus === 'checking') return
  if (auth.restoreStatus === 'unavailable') void auth.restoreSession()
  else if (auth.username) auth.logout()
  else authOpen.value = true
}

const authAction = computed(() => {
  if (auth.restoreStatus === 'checking') return '验证中'
  if (auth.restoreStatus === 'unavailable') return '重试'
  return auth.username ? '退出登录' : '登录'
})

const authStatus = computed(() => {
  if (auth.restoreStatus === 'checking') return '正在确认登录状态'
  if (auth.restoreStatus === 'unavailable') return '暂时无法确认登录状态，请重试'
  if (auth.restoreStatus === 'expired') return '登录已失效，请重新登录'
  return ''
})

const pageTitle = computed(() => {
  const title = route.meta.title
  return typeof title === 'string' ? title : '总览'
})

const pageDescription = computed(() => {
  const desc = route.meta.description
  return typeof desc === 'string' ? desc : ''
})

const currentWeekday = computed(() => formatWeekday(appStore.currentDate))
</script>

<template>
  <header class="topbar">
    <div class="topbar__text">
      <div class="topbar__row">
        <Button
          class="topbar__menu"
          html-type="button"
          aria-label="打开导航菜单"
          @click="appStore.toggleSidebar"
        >
          <BaseIcon :symbol-id="icons.menu" />
        </Button>
        <h2 class="topbar__title">{{ pageTitle }}</h2>
        <Button html-type="button" :loading="auth.restoreStatus === 'checking'" @click="handleAuth">{{ authAction }}</Button>
      </div>
      <p v-if="authStatus" class="topbar__auth-status" role="status">{{ authStatus }}</p>
      <p class="topbar__desc" :class="{ 'topbar__invisible': !pageDescription }">{{ pageDescription }}</p>
    </div>
    <div class="topbar__date-area">
      <DateSwitcher>
        <template #date-label>
          <time class="topbar__date" :datetime="appStore.currentDate">
            {{ currentWeekday }}
            <BaseBadge class="topbar__date-status" :class="{ 'topbar__invisible': appStore.isToday }" tone="warning">非今天</BaseBadge>
          </time>
        </template>
      </DateSwitcher>
    </div>
  </header>
  <AuthDialog v-model:open="authOpen" />
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--space-5);
  min-height: var(--header-height);
  padding: var(--space-5) var(--space-5) 0;
}

.topbar__row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.topbar__title {
  font-size: var(--font-size-title);
  line-height: 1.15;
}

.topbar__auth-status {
  margin-top: var(--space-1);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.topbar__desc {
  min-height: 1.6em;
  max-width: 640px;
  margin-top: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  line-height: 1.6;
}

.topbar__invisible {
  visibility: hidden;
}

.topbar__date-area {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-2);
  flex-shrink: 0;
}

.topbar__date {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.topbar__date-status {
  position: absolute;
  left: calc(100% + var(--space-2));
}

.topbar__menu {
  display: none;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  padding: 0;
  color: var(--color-text);
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

@media (max-width: 768px) {
  .topbar {
    flex-wrap: wrap;
    align-items: flex-start;
    padding: var(--space-4) var(--space-4) 0;
  }

  .topbar__date-area {
    width: 100%;
    align-items: flex-start;
    flex-shrink: 1;
  }

  .topbar__title {
    font-size: var(--font-size-xl);
  }

  .topbar__desc {
    display: none;
  }

  .topbar__menu {
    display: inline-flex;
  }
}
</style>
