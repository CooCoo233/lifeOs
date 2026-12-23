<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthDialog from '@/components/layout/AuthDialog.vue'
import LoginScene from '@/components/layout/LoginScene.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { workspaceRedirect } from '@/router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const isRegister = computed(() => route.name === 'register')
const authOpen = ref(isRegister.value)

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
        <span class="login-brand__divider" aria-hidden="true" />
        <span class="login-brand__tagline">个人生活工作台</span>
      </div>

      <div class="login-page__hero">
        <section class="login-intro" aria-labelledby="login-title">
          <h1 id="login-title">
            <span class="login-intro__title-first">把日子，过成</span>
            <span class="login-intro__title-second">自己的<em>节奏</em>。</span>
          </h1>
          <p class="login-intro__description">
            <span>记下想坚持的习惯，排好今天要做的事。</span>
            <span>回头看时，进步都在。</span>
          </p>
          <button
            class="login-intro__button"
            type="button"
            aria-haspopup="dialog"
            :aria-busy="auth.restoreStatus === 'checking'"
            :disabled="auth.restoreStatus === 'checking'"
            @click="authOpen = true"
          >
            <span>登录</span>
            <span aria-hidden="true">→</span>
          </button>
          <p class="login-intro__status" role="status">{{ status }}</p>
        </section>

        <div class="login-stage">
          <div class="login-anim-wrap">
            <LoginScene />
          </div>
        </div>
      </div>

      <footer class="login-page__footer">习惯打卡 · 每日计划 · 历史回顾</footer>
    </div>
  </main>
  <AuthDialog :open="authOpen" :is-register="isRegister" @update:open="updateAuthOpen" @switch-mode="switchMode" />
</template>

<style scoped>
/* 登录页布局（小克方案）：品牌 / 主体 / 页脚三行，左文案右动画，动画不套卡片框 */
.login-page {
  position: relative;
  isolation: isolate;
  overflow-x: clip;
  min-height: 100svh;
  background: linear-gradient(145deg, var(--color-surface), var(--color-bg) 68%);
}

/* 左下很淡的 amber 光晕（单独一层，night 下透明度减半） */
.login-page::before {
  position: absolute;
  inset: 0;
  z-index: -1;
  content: '';
  pointer-events: none;
  background: radial-gradient(44% 38% at 8% 96%, var(--color-amber-soft), transparent 70%);
}
:global(:root[data-lifeos-theme='night'] .login-page::before) { opacity: 0.5; }

.login-page__shell {
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: var(--space-5);
  max-width: 1280px;
  min-height: 100svh;
  margin-inline: auto;
  padding: 32px clamp(24px, 5vw, 72px);
}

.login-brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-family: 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  font-size: var(--font-size-xl);
  font-weight: 700;
  letter-spacing: -0.03em;
}

.login-brand__mark {
  display: grid;
  width: 40px;
  aspect-ratio: 1;
  place-items: center;
  border-radius: var(--radius-md);
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
  box-shadow: inset 0 0 0 1px var(--color-primary-border), 0 4px 14px rgba(var(--color-primary-rgb), 0.16);
}

.login-brand__divider {
  width: 1px;
  height: 14px;
  background: var(--color-border, var(--color-primary-border));
}

.login-brand__tagline {
  color: var(--color-text-secondary);
  font-family: var(--font-sans);
  font-size: 13px;
  font-weight: 400;
  letter-spacing: 0.08em;
}

.login-page__hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  align-items: center;
  gap: clamp(40px, 5vw, 80px);
}

/* 左栏（小克书页感方案）：一条对齐轴、少元素、大小对比拉开，全部左对齐 */
.login-intro {
  --btn-fg: var(--color-on-primary);
  padding-bottom: 5vh;
  text-align: left;
}

/* night 的 primary-deep 是浅绿，白字对比度实测 1.76 不够，按钮字色改深色（10.12） */
:global(:root[data-lifeos-theme='night'] .login-intro) { --btn-fg: var(--color-bg); }

.login-intro h1 {
  margin-bottom: 28px;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  letter-spacing: 0.01em;
}

.login-intro h1 > span {
  display: block;
  white-space: nowrap;
}

.login-intro__title-first {
  color: var(--color-text);
  font-size: clamp(32px, 3.8vw, 48px);
  font-weight: 400;
  line-height: 1.25;
}

.login-intro__title-second {
  margin-top: 8px;
  color: var(--color-primary-deep);
  font-size: clamp(48px, 5.4vw, 76px);
  font-weight: 700;
  line-height: 1.2;
}

/* 笔触只垫「节奏」两字 */
.login-intro__title-second em {
  font-style: normal;
  background: linear-gradient(transparent 68%, var(--color-primary-soft) 68% 90%, transparent 90%);
}

/* night 下笔触偏隐，改用 border 色 */
:global(:root[data-lifeos-theme='night'] .login-intro__title-second em) {
  background: linear-gradient(transparent 68%, var(--color-primary-border) 68% 90%, transparent 90%);
}

.login-intro__description {
  margin-bottom: 44px;
  color: var(--color-text-secondary);
  font-size: 16px;
  line-height: 1.9;
}

.login-intro__description span { display: block; }

/* 方正实心块按钮：箭头用文字，不套圆，避开开关感 */
.login-intro__button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  width: 168px;
  height: 52px;
  margin-bottom: 12px;
  border: 0;
  border-radius: 10px;
  background: var(--color-primary-deep);
  color: var(--btn-fg);
  font: 600 17px 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  letter-spacing: 0.2em;
  cursor: pointer;
  transition: gap 0.18s ease, box-shadow 0.18s ease;
}

.login-intro__button:hover:not(:disabled) {
  gap: 22px;
  box-shadow: 0 10px 22px -12px var(--color-primary-deep);
}

.login-intro__button:focus-visible {
  outline: 3px solid var(--color-primary-border);
  outline-offset: 3px;
}

.login-intro__button:disabled { cursor: wait; }

/* 状态行固定占高，避免出现/消失时页面跳动 */
.login-intro__status {
  height: 20px;
  color: var(--color-text-secondary);
  font-size: 13px;
  line-height: 20px;
}

/* 动画主视觉：最大 600×380，无边框无阴影无底色框，边缘靠双向 mask 散开融进背景 */
.login-stage {
  position: relative;
  isolation: isolate;
  justify-self: center;
  width: min(100%, 600px, 95svh);
  aspect-ratio: 30 / 19;
}

.login-stage :deep(.scene),
.login-stage :deep(svg) { height: 100%; }

/* 散边 mask 加在动画外包层（不加在 .login-stage 上，否则光晕也被裁掉）。
   双向线性不用径向，避免先吃掉四角；黑色只代表透明度。 */
.login-anim-wrap {
  height: 100%;
  --mask-x: linear-gradient(90deg, transparent, rgb(0 0 0 / 0.4) 4%, #000 10%, #000 90%, rgb(0 0 0 / 0.4) 96%, transparent);
  /* 底边收到 6%：sea 的小鱼在约 93% 高度，原 12% 渐隐会把它们吃淡（实测） */
  --mask-y: linear-gradient(transparent, rgb(0 0 0 / 0.4) 5%, #000 12%, #000 94%, rgb(0 0 0 / 0.4) 97%, transparent);
  -webkit-mask-image: var(--mask-x), var(--mask-y);
  mask-image: var(--mask-x), var(--mask-y);
  -webkit-mask-composite: source-in;
  mask-composite: intersect;
}

/* 光晕只留一层：soft 色椭圆渐隐，不加 blur；透明度分主题 */
.login-stage::before {
  position: absolute;
  inset: -18% -14%;
  z-index: -1;
  content: '';
  border-radius: 50%;
  background: radial-gradient(closest-side, var(--color-primary-soft), transparent);
  opacity: 0.9;
}
:global(:root[data-lifeos-theme='night'] .login-stage::before) { opacity: 0.55; }
:global(:root[data-lifeos-theme='warm'] .login-stage::before) { opacity: 0.7; }
:global(:root[data-lifeos-theme='sea'] .login-stage::before) { opacity: 0.8; }

.login-page__footer {
  color: var(--color-text-secondary);
  font-size: 13px;
  text-align: left;
}

@media (max-width: 900px) {
  .login-page__shell {
    max-width: 520px;
    padding: 32px 20px;
  }


  .login-page__hero {
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 0;
  }

  /* 左栏窄屏：整块居中、内部仍左对齐 */
  .login-intro {
    width: 100%;
    max-width: 420px;
    margin-inline: auto;
    padding-bottom: 0;
  }

  .login-intro__title-first { font-size: 30px; }
  .login-intro__title-second { font-size: clamp(40px, 12vw, 52px); }

  .login-stage {
    width: min(100%, 440px);
    margin-top: 24px;
  }

  /* 窄屏动画更小，散边收窄：左右 7%、上下 9%；光晕也收 */
  .login-anim-wrap {
    --mask-x: linear-gradient(90deg, transparent, rgb(0 0 0 / 0.4) 2.8%, #000 7%, #000 93%, rgb(0 0 0 / 0.4) 97.2%, transparent);
    --mask-y: linear-gradient(transparent, rgb(0 0 0 / 0.4) 3.75%, #000 9%, #000 91%, rgb(0 0 0 / 0.4) 96.25%, transparent);
  }

  .login-stage::before { inset: -8% -4%; }

  .login-page__footer { text-align: center; }
}

@media (max-width: 420px) {
  .login-intro__button { width: 100%; }
}

@media (prefers-reduced-motion: reduce) {
  .login-intro__button { transition: none; }
  .login-intro__button:hover:not(:disabled) { gap: 16px; }
}
</style>
