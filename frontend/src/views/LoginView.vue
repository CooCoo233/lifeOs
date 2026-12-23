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
      </div>

      <div class="login-page__hero">
        <section class="login-intro" aria-labelledby="login-title">
          <p class="login-intro__eyebrow"><span class="login-intro__eyebrow-line" aria-hidden="true" />个人生活工作台</p>
          <h1 id="login-title">
            <span class="login-intro__title-first">把日子，过成</span>
            <span class="login-intro__title-second">自己的节奏。</span>
          </h1>
          <p class="login-intro__description">
            <span>记录想坚持的习惯，</span>
            <span>安排每天要做的事，</span>
            <span>也给自己留一个回看进步的地方。</span>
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
            <i aria-hidden="true"><BaseIcon :icon="icons.next" :size="18" /></i>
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

.login-page__hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  align-items: center;
  gap: clamp(40px, 5vw, 80px);
}

/* 左栏（小克方案）：两条对齐轴——眉题/标题首行贴左，其余缩进 --in；不等距留白 */
.login-intro {
  --in: clamp(24px, 2.8vw, 40px);
  --btn-fg: var(--color-on-primary);
  padding-bottom: 5vh;
  text-align: left;
}

/* night 的 primary-deep 是浅绿，白字对比度实测 1.76 不够，按钮字色改深色（10.12） */
:global(:root[data-lifeos-theme='night'] .login-intro) { --btn-fg: var(--color-bg); }

.login-intro__eyebrow {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 28px;
  color: var(--color-text-secondary);
  font-size: 13px;
  letter-spacing: 0.3em;
}

.login-intro__eyebrow-line {
  width: 32px;
  height: 1px;
  background: var(--color-primary-deep);
}

.login-intro h1 {
  margin-bottom: 40px;
  font-family: 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  letter-spacing: 0.01em;
}

.login-intro h1 span {
  display: block;
  white-space: nowrap;
}

.login-intro__title-first {
  margin-bottom: 4px;
  color: var(--color-text);
  font-size: clamp(32px, 3.2vw, 44px);
  font-weight: 400;
  line-height: 1.2;
}

.login-intro__title-second {
  margin-left: var(--in);
  color: var(--color-primary-deep);
  font-size: clamp(44px, 4.8vw, 68px);
  font-weight: 600;
  line-height: 1.2;
}

.login-intro__description {
  margin-left: var(--in);
  margin-bottom: 44px;
  color: var(--color-text-secondary);
  font-size: 15px;
  line-height: 2.1;
}

.login-intro__description span { display: block; }

/* 胶囊按钮：文字 + 右侧圆形箭头，默认无阴影，hover 只上浮不换底色 */
.login-intro__button {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  height: 56px;
  min-width: 156px;
  margin-left: var(--in);
  margin-bottom: 12px;
  padding: 6px 6px 6px 28px;
  border: 0;
  border-radius: 99px;
  background: var(--color-primary-deep);
  color: var(--btn-fg);
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.12em;
  cursor: pointer;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.login-intro__button i {
  display: grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border-radius: 50%;
  background: var(--btn-fg);
  color: var(--color-primary-deep);
}

.login-intro__button i :deep(svg) { transition: transform 0.18s ease; }

.login-intro__button:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 12px 24px -12px var(--color-primary-deep);
}

.login-intro__button:hover:not(:disabled) i :deep(svg) { transform: translateX(3px); }

.login-intro__button:focus-visible {
  outline: 3px solid var(--color-primary-border);
  outline-offset: 3px;
}

.login-intro__button:disabled { cursor: wait; }

/* 状态行固定占高，避免出现/消失时页面跳动 */
.login-intro__status {
  height: 20px;
  margin-left: var(--in);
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

  .login-brand { justify-content: center; }

  .login-page__hero {
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 0;
  }

  /* 左栏窄屏：左对齐、整块居中，缩进收为 24，间距 20/4/24/32，按钮不通栏 */
  .login-intro {
    --in: 24px;
    max-width: 420px;
    margin-inline: auto;
    padding-bottom: 0;
  }

  .login-intro__eyebrow { margin-bottom: 20px; }
  .login-intro h1 { margin-bottom: 24px; }
  .login-intro__title-first { font-size: 32px; }
  .login-intro__title-second { font-size: clamp(34px, 11vw, 48px); }
  .login-intro__description { margin-bottom: 32px; }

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

@media (prefers-reduced-motion: reduce) {
  .login-intro__button,
  .login-intro__button i :deep(svg) { transition: none; }
  .login-intro__button:hover:not(:disabled) { transform: none; }
  .login-intro__button:hover:not(:disabled) i :deep(svg) { transform: none; }
}
</style>
