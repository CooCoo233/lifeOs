<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthDialog from '@/components/layout/AuthDialog.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { workspaceRedirect } from '@/router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const isRegister = computed(() => route.name === 'register')
const authOpen = ref(isRegister.value)
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const markedDays = new Set([1, 2, 4, 6, 8, 9, 10, 13, 15, 16, 17, 20, 22, 23, 24])

watch(isRegister, (register) => {
  if (register) authOpen.value = true
})

function switchMode(register: boolean): void {
  const redirect = workspaceRedirect(route.query.redirect)
  void router.replace({ name: register ? 'register' : 'login', query: redirect ? { redirect } : undefined })
}

function updateAuthOpen(open: boolean): void {
  authOpen.value = open
  if (!open && isRegister.value && auth.sessionId === null) switchMode(false)
}

const status = computed(() => {
  if (auth.restoreStatus === 'expired') return '登录已失效，请重新登录。'
  if (auth.restoreStatus === 'unavailable') return '暂时无法恢复登录，请重新登录。'
  return ''
})
</script>

<template>
  <main class="login-page">
    <div class="login-page__shell">
      <div class="login-brand">
        <span class="login-brand__mark"><BaseIcon :icon="icons.habits" :size="20" /></span>
        <span>LifeOS</span>
      </div>

      <div class="login-page__hero">
        <section class="login-intro" aria-labelledby="login-title">
          <p class="login-intro__eyebrow">个人生活工作台</p>
          <h1 id="login-title"><span>把日子过成</span><span>自己的节奏。</span></h1>
          <p class="login-intro__description">记录想坚持的习惯，安排每天要做的事，也给自己留一个回看进步的地方。</p>
          <Button
            class="login-intro__button"
            type="primary"
            html-type="button"
            aria-haspopup="dialog"
            :loading="auth.restoreStatus === 'checking'"
            @click="authOpen = true"
          >登录<BaseIcon :icon="icons.next" :size="14" /></Button>
          <p v-if="status" class="login-intro__status" role="status">{{ status }}</p>
        </section>

        <div class="login-art" aria-hidden="true">
          <div class="login-art__note">
            <div class="login-art__note-head">
              <span class="login-art__icon"><BaseIcon :icon="icons.calendar" :size="22" /></span>
              <span>日常手记</span>
            </div>
            <div class="login-art__weekdays">
              <span v-for="day in weekdays" :key="day">{{ day }}</span>
            </div>
            <div class="login-art__days">
              <span v-for="day in 28" :key="day" :class="{ 'login-art__day--marked': markedDays.has(day) }">
                <BaseIcon v-if="markedDays.has(day)" :icon="icons.habits" :size="14" />
              </span>
            </div>
          </div>
          <div class="login-art__caption">习惯打卡<span></span>每日计划<span></span>历史回顾</div>
        </div>
      </div>
    </div>
  </main>
  <AuthDialog :open="authOpen" :is-register="isRegister" @update:open="updateAuthOpen" @switch-mode="switchMode" />
</template>

<style scoped>
.login-page {
  min-height: 100svh;
  background: linear-gradient(145deg, var(--color-surface), var(--color-surface-2) 65%, var(--color-primary-soft));
}

.login-page__shell {
  display: grid;
  grid-template-rows: auto 1fr;
  gap: clamp(var(--space-6), 6vh, 72px);
  max-width: 1360px;
  min-height: 100svh;
  margin-inline: auto;
  padding: clamp(var(--space-5), 5vw, 72px);
}

.login-brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-size: var(--font-size-xl);
  font-weight: 700;
  letter-spacing: -0.03em;
}

.login-brand__mark,
.login-art__icon {
  display: grid;
  width: 40px;
  aspect-ratio: 1;
  place-items: center;
  border-radius: var(--radius-md);
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
}

.login-page__hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
  align-items: center;
  gap: clamp(var(--space-6), 5vw, 72px);
}

.login-intro__eyebrow {
  margin-bottom: var(--space-4);
  color: var(--color-primary-deep);
  font-weight: var(--font-weight-semibold);
  letter-spacing: 0.12em;
}

.login-intro h1 {
  font-size: clamp(40px, 5.3vw, 76px);
  font-weight: 700;
  letter-spacing: -0.045em;
  line-height: 1.13;
}

.login-intro h1 span {
  display: block;
  white-space: nowrap;
}

.login-intro h1 span:last-child {
  color: var(--color-primary-deep);
}

.login-intro__description {
  max-width: 24em;
  margin-block: var(--space-5) var(--space-6);
  color: var(--color-text-secondary);
  font-size: clamp(var(--font-size-lg), 1.4vw, 18px);
  line-height: 1.8;
}

.login-intro__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  min-width: 132px;
  min-height: 48px;
  border-radius: var(--radius-pill);
  border-color: var(--color-primary-deep);
  background: var(--color-primary-deep);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.login-intro__status {
  margin-top: var(--space-3);
  color: var(--color-text-secondary);
}

.login-art {
  position: relative;
  isolation: isolate;
  display: grid;
  justify-items: center;
  align-content: center;
  gap: clamp(var(--space-5), 4vw, 52px);
  min-height: clamp(420px, 62vh, 620px);
  padding: var(--space-6);
  overflow: hidden;
  border: 1px solid var(--color-primary-border);
  border-radius: calc(2 * var(--radius-lg));
  background:
    radial-gradient(ellipse at 12% 6%, var(--color-surface) 0%, transparent 54%),
    linear-gradient(155deg, var(--color-primary-soft) 30%, var(--color-primary-border));
}

.login-art::before,
.login-art::after {
  position: absolute;
  z-index: -1;
  content: '';
  pointer-events: none;
}

.login-art::before {
  inset: 0;
  background-image:
    linear-gradient(to right, rgba(var(--color-primary-rgb), 0.09) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(var(--color-primary-rgb), 0.09) 1px, transparent 1px);
  background-size: var(--space-6) var(--space-6);
}

.login-art::after {
  right: -42%;
  bottom: -78%;
  width: 148%;
  aspect-ratio: 1;
  border: 1px solid rgba(var(--color-primary-rgb), 0.24);
  border-radius: 50%;
  box-shadow: 0 0 0 32px rgba(var(--color-primary-rgb), 0.055),
    0 0 0 64px rgba(var(--color-primary-rgb), 0.035),
    0 0 0 96px rgba(var(--color-primary-rgb), 0.025);
}

.login-art__note {
  width: min(100%, 380px);
  padding: clamp(var(--space-4), 3vw, var(--space-6));
  transform: rotate(-5deg);
  border: 1px solid var(--color-primary-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-md);
}

.login-art__note-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.login-art__weekdays,
.login-art__days {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: var(--space-2);
}

.login-art__weekdays {
  margin-bottom: var(--space-2);
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
  text-align: center;
}

.login-art__days span {
  display: grid;
  aspect-ratio: 1;
  place-items: center;
  border-radius: var(--radius-sm);
  background: var(--color-surface-3);
}

.login-art__days .login-art__day--marked {
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
}

.login-art__caption {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.login-art__caption span {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: currentColor;
}

@media (max-width: 900px) {
  .login-page__shell {
    max-width: 660px;
    gap: var(--space-6);
  }

  .login-page__hero {
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: var(--space-6);
  }

  .login-art {
    min-height: 0;
    padding: clamp(var(--space-4), 5vw, var(--space-6));
  }
}

@media (max-width: 420px) {
  .login-intro h1 {
    font-size: clamp(28px, 10vw, 40px);
  }
}

/* 精修：晨光氛围、眉题胶囊、按钮柔光、手记卡层次 */
.login-page { background:
  radial-gradient(52% 42% at 12% 8%, var(--color-primary-soft), transparent 70%),
  radial-gradient(44% 38% at 92% 88%, var(--color-amber-soft), transparent 70%),
  linear-gradient(145deg, var(--color-surface), var(--color-bg) 68%); }
.login-brand__mark { box-shadow: inset 0 0 0 1px var(--color-primary-border), 0 4px 14px rgba(var(--color-primary-rgb), .16); }
.login-intro__eyebrow { display: inline-block; padding: 4px 14px; border-radius: var(--radius-pill);
  background: var(--color-primary-soft); box-shadow: inset 0 0 0 1px var(--color-primary-border); }
.login-intro__button { box-shadow: 0 10px 26px rgba(var(--color-primary-rgb), .28);
  transition: transform var(--motion-fast) ease, box-shadow var(--motion-fast) ease; }
.login-intro__button:hover { transform: translateY(-1px); box-shadow: 0 14px 30px rgba(var(--color-primary-rgb), .32); }
.login-art { box-shadow: var(--shadow-md); }
.login-art__note { box-shadow: 0 18px 44px rgba(var(--color-overlay-rgb), .16); }
.login-art__days span { transition: background-color var(--motion-fast) ease; }
.login-art__caption { padding: 6px 16px; border-radius: var(--radius-pill); background: var(--color-surface);
  box-shadow: inset 0 0 0 1px var(--color-primary-border); }
@media (prefers-reduced-motion: reduce) { .login-intro__button { transition: none; } .login-intro__button:hover { transform: none; } }


/* 组D对齐：serif 大标题配氛围渐变，温暖手记感 */
.login-intro h1, .login-brand { font-family: 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif; }
.login-intro h1 { font-weight: 600; letter-spacing: .01em; }
.login-art__note-head { font-family: 'Noto Serif SC', 'Songti SC', SimSun, serif; }

</style>
