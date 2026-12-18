<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthDialog from '@/components/layout/AuthDialog.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { workspaceRedirect } from '@/router'
import { useAuthStore } from '@/stores/auth'
import { skyForHour } from '@/mobile/logic'
import { businessHour } from '@/utils/date'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const isRegister = computed(() => route.name === 'register')
const sky = computed(() => skyForHour(businessHour(new Date())))
const stars = [
  { left: '58%', top: '24%' },
  { left: '72%', top: '52%' },
  { left: '84%', top: '30%' },
  { left: '66%', top: '72%' },
  { left: '90%', top: '64%' },
]

function switchMode(register: boolean): void {
  const redirect = workspaceRedirect(route.query.redirect)
  void router.replace({ name: register ? 'register' : 'login', query: redirect ? { redirect } : undefined })
}

const status = computed(() => {
  if (auth.restoreStatus === 'expired') return '登录已失效，请重新登录。'
  if (auth.restoreStatus === 'unavailable') return '暂时无法恢复登录，请重新登录。'
  return ''
})
</script>

<template>
  <main class="m-auth" :data-lifeos-theme="undefined">
    <div class="auth-shell">
      <header class="auth-sky" :class="`is-${sky.period}`">
        <template v-if="sky.period === 'night'">
          <i class="auth-sky__moon" />
          <i v-for="star in stars" :key="star.left" class="auth-sky__star" :style="star" />
        </template>
        <template v-else>
          <i class="auth-sky__sun" />
          <i class="auth-sky__cloud" style="width:72px;right:12%;top:30%" />
          <i class="auth-sky__cloud" style="width:46px;right:30%;top:62%;animation-delay:-12s" />
        </template>
        <div class="auth-sky__copy">
          <div class="auth-brand">
            <span class="auth-brand__mark"><BaseIcon :symbol-id="icons.habits" :size="18" /></span>
            <span>LifeOS</span>
          </div>
          <h1>{{ isRegister ? '创建你的 LifeOS' : '欢迎回来' }}</h1>
          <p>把日子过成自己的节奏。</p>
        </div>
      </header>
      <section class="auth-body" aria-labelledby="login-title">
        <h2 id="login-title">{{ isRegister ? '注册' : '登录' }}</h2>
        <p v-if="status" class="auth-body__status" role="status">{{ status }}</p>
        <AuthDialog :is-register="isRegister" @switch-mode="switchMode" />
      </section>
    </div>
  </main>
</template>

<style scoped>
.m-auth {
  min-height: 100dvh;
  background: var(--bg);
  color: var(--ink);
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, -apple-system, "Segoe UI", sans-serif;
}
.auth-shell { display: flex; flex-direction: column; max-width: 480px; min-height: 100dvh; margin-inline: auto; background: var(--card); }
.auth-sky { position: relative; overflow: hidden; padding: calc(30px + env(safe-area-inset-top)) 24px 36px; color: #fff; }
.auth-sky::after { content: ""; position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(90deg, rgba(16,32,64,.22), rgba(16,32,64,.05) 58%, rgba(16,32,64,0) 80%); }
.auth-sky.is-morning { background: linear-gradient(120deg, #9ec5ff 0%, #f7c7b0 70%, #ffe0b8 100%); }
.auth-sky.is-day { background: linear-gradient(160deg, #7ec8f8, #d7f0ff 75%); color: #0f3a5c; }
.auth-sky.is-night { background: linear-gradient(160deg, #1b2454, #3a2d66 60%, #1a2748); }
.auth-sky__copy { position: relative; z-index: 1; }
.auth-brand { display: flex; align-items: center; gap: 9px; font-size: 17px; font-weight: 700; letter-spacing: -.01em; }
.auth-brand__mark { display: grid; width: 34px; height: 34px; place-items: center; border-radius: 11px;
  color: var(--primary-ink); background: rgba(255,255,255,.9); }
.auth-sky h1 { margin: 28px 0 0; font-size: 26px; font-weight: 700; letter-spacing: -.01em; text-shadow: 0 1px 2px rgba(15,30,60,.22); }
.auth-sky p { margin: 6px 0 0; font-size: 14px; opacity: .92; text-shadow: 0 1px 2px rgba(15,30,60,.22); }
.auth-sky__sun, .auth-sky__moon, .auth-sky__cloud, .auth-sky__star { position: absolute; pointer-events: none; }
.auth-sky__sun { top: 28px; right: 46px; width: 40px; height: 40px; border-radius: 50%; background: #ffe08a; box-shadow: 0 0 28px #ffe08a; }
.auth-sky.is-morning .auth-sky__sun { top: auto; bottom: -16px; width: 58px; height: 58px; }
.auth-sky__moon { top: 32px; right: 54px; width: 32px; height: 32px; border-radius: 50%; box-shadow: -9px 2px 0 0 #f4f1d8; }
.auth-sky__cloud { height: 18px; border-radius: 99px; background: rgba(255,255,255,.72); animation: auth-drift 36s linear infinite; }
.auth-sky__cloud::before, .auth-sky__cloud::after { content: ""; position: absolute; background: inherit; border-radius: 50%; }
.auth-sky__cloud::before { width: 18px; height: 18px; left: 7px; top: -9px; }
.auth-sky__cloud::after { width: 24px; height: 24px; right: 5px; top: -13px; }
.auth-sky__star { width: 3px; height: 3px; border-radius: 50%; background: #fff; animation: auth-twinkle 3.6s ease-in-out infinite; }
@keyframes auth-drift { from { transform: translateX(0); } to { transform: translateX(14px); } }
@keyframes auth-twinkle { 50% { opacity: .35; } }
.auth-body { padding: 28px 24px calc(28px + env(safe-area-inset-bottom)); }
.auth-body h2 { margin: 0 0 18px; font-size: 20px; font-weight: 700; letter-spacing: -.01em; }
.auth-body__status { margin: 0 0 12px; color: var(--ink-2); font-size: 13px; }
@media (prefers-reduced-motion: reduce) { .auth-sky__cloud, .auth-sky__star { animation: none; } }
</style>
