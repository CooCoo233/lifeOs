<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AuthDialog from '@/components/layout/AuthDialog.vue'
import LoginScene from '@/components/layout/LoginScene.vue'
import '@/assets/styles/login-font.css'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { workspaceRedirect } from '@/router'
import { useAuthStore } from '@/stores/auth'
import { themeId } from '@/theme/desktopTheme'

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

const today = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())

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
          <p class="login-intro__date">{{ today }}</p>
          <h1 id="login-title">
            <span class="login-intro__title-first">把日子，过成</span>
            <span class="login-intro__title-second">自己的<em :key="themeId">节奏<svg class="ink" viewBox="0 -60 340 80" aria-hidden="true"><g class="d-fresh"><path d="M3 4C45-4 120 8 196-2C225-6 252-2 264-14C270-20 272-28 272-34" pathLength="1" /><path class="thin fill" d="M268-17q4-13 17-9q-6 11-17 9Z" pathLength="1" /><g class="pop bloom"><ellipse class="petal" cx="272" cy="-48" rx="6" ry="10" /><ellipse class="petal" cx="272" cy="-48" rx="6" ry="10" transform="rotate(72 272 -39)" /><ellipse class="petal" cx="272" cy="-48" rx="6" ry="10" transform="rotate(144 272 -39)" /><ellipse class="petal" cx="272" cy="-48" rx="6" ry="10" transform="rotate(216 272 -39)" /><ellipse class="petal" cx="272" cy="-48" rx="6" ry="10" transform="rotate(288 272 -39)" /><circle class="amber" cx="272" cy="-39" r="4" /></g></g><g class="d-night"><path d="M3 4C45-4 120 8 196-2C225-6 266 2 266-16Q267.5-26.5 278-28Q267.5-29.5 266-40Q264.5-29.5 254-28Q264.5-26.5 266-16" pathLength="1" /><path class="amber pop star" d="M298-57Q299.3-49.3 307-48Q299.3-46.7 298-39Q296.7-46.7 289-48Q296.7-49.3 298-57Z" /><path class="amber pop star" style="--t:2.05s;--tw:3.6s" d="M318-30Q318.9-24.9 324-24Q318.9-23.1 318-18Q317.1-23.1 312-24Q317.1-24.9 318-30Z" /></g><g class="d-sea"><path d="M3 4C45-4 120 8 196-2C210-4 214-8 222-8s10 6 18 6q11-8 22 0t22 0t22 0" pathLength="1" /><path class="thin fill" d="M276-2C274-16 284-27 296-27C306-21 306-10 300-2Z" pathLength="1" /><circle class="dot pop" cx="295" cy="-18" r="1.5" /><g class="bubble"><circle class="pop" cx="310" cy="-34" r="3" /><circle class="pop" style="--t:2.05s" cx="317" cy="-47" r="4.5" /></g></g><g class="d-warm"><path d="M3 4C45-4 120 8 196-2C225-6 248-6 256-22q8-11 15 0q9-11 17-3" pathLength="1" /><g class="geese"><path class="thin" d="M284-44q6-7 11 0q6-7 11 0" pathLength="1" /><path class="thin" style="--t:2.05s" d="M312-54q4-5 8 0q4-5 8 0" pathLength="1" /></g></g></svg></em>。</span>
          </h1>
          <p class="login-intro__description">
            <span>记下想坚持的习惯，排好今天要做的事。</span>
            <span>回头看时，进步都在。</span>
          </p>
          <button
            class="login-intro__button btn"
            type="button"
            aria-haspopup="dialog"
            :aria-busy="auth.restoreStatus === 'checking'"
            :disabled="auth.restoreStatus === 'checking'"
            @click="authOpen = true"
          >
            <span>登录 · 翻开今天</span>
          </button>
          <p class="login-intro__status" role="status">{{ status }}</p>
        </section>

        <div class="login-stage">
          <div class="login-colophon" aria-hidden="true"><i /></div>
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
/* 登录页布局（小克书画题款方案）：左大字手绘线、右竖排题字加印，动画散边不动 */
.login-page {
  --seal: '芽';
  --words: '一日一芽';
  --d-fresh: inline;
  --d-night: none;
  --d-warm: none;
  --d-sea: none;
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
:global(:root[data-lifeos-theme='night'] .login-page) { --seal: '月'; --words: '月下小坐'; --d-fresh: none; --d-night: inline; }
:global(:root[data-lifeos-theme='warm'] .login-page) { --seal: '霞'; --words: '晚来舒展'; --d-fresh: none; --d-warm: inline; }
:global(:root[data-lifeos-theme='sea'] .login-page) { --seal: '浪'; --words: '乘浪而行'; --d-fresh: none; --d-sea: inline; }

/* 纸纹：内联 feTurbulence，极淡一层 */
.login-page::after {
  position: absolute;
  inset: 0;
  z-index: -1;
  content: '';
  pointer-events: none;
  opacity: 0.05;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E");
}
:global(:root[data-lifeos-theme='night'] .login-page::after) { opacity: 0.07; }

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

.login-intro__date {
  margin-bottom: 24px;
  color: var(--color-text-secondary);
  font-size: 13px;
  letter-spacing: 0.2em;
}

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
  color: var(--color-text-secondary);
  font-size: clamp(28px, 2.6vw, 36px);
  font-weight: 400;
  letter-spacing: 0.32em;
  line-height: 1.25;
}

.login-intro__title-second {
  margin-top: 8px;
  color: var(--color-primary-deep);
  font-size: clamp(52px, 5.6vw, 80px);
  font-weight: 700;
  line-height: 1.2;
}

/* 「节奏」下一笔墨线（小克单 SVG 方案）：一个等比坐标系，每主题一条主 path 从头画到尾，
   同色同宽不透明，没有接点可露；装饰在同一坐标系里顺势长出 */
.login-intro__title-second em { position: relative; font-style: normal; }

.ink {
  position: absolute; left: 0; bottom: -0.2em; width: 3.4em; height: 0.8em;
  overflow: visible; pointer-events: none; fill: none;
  stroke: var(--color-primary); stroke-width: 4.2;
  stroke-linecap: round; stroke-linejoin: round;
}
.ink .thin { stroke-width: 2.6; }
.ink .fill { fill: var(--color-primary-soft); }
.ink .petal { fill: var(--color-primary-soft); stroke-width: 2.6; }
.ink .amber { fill: var(--color-amber); stroke: none; }
.ink .dot { fill: var(--color-primary); stroke: none; }
.ink path { stroke-dasharray: 1 2; }
.ink .pop { transform-box: fill-box; transform-origin: center; }
.ink .d-fresh { display: var(--d-fresh, inline); }
.ink .d-night { display: var(--d-night, none); }
.ink .d-sea { display: var(--d-sea, none); }
.ink .d-warm { display: var(--d-warm, none); }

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
  position: relative;
  overflow: hidden;
  width: 208px;
  height: 56px;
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

/* hover 按侧边栏四主题悬浮性格（base.css .btn 同款），浓度适配实心按钮底色、文字保持清晰 */
:global(:root[data-lifeos-theme='fresh'] .login-intro__button:hover:not(:disabled)::after) {
  opacity: 0.8;
  filter: blur(5px);
  background:
    radial-gradient(38% 90% at 18% 30%, rgba(190, 245, 210, 0.32), transparent 70%),
    radial-gradient(30% 80% at 55% 75%, rgba(140, 225, 175, 0.26), transparent 70%),
    radial-gradient(26% 70% at 84% 25%, rgba(215, 250, 225, 0.3), transparent 70%);
  animation: lifeos-mist 7.9s ease-in-out infinite alternate;
}
:global(:root[data-lifeos-theme='sea'] .login-intro__button:hover:not(:disabled)::after) {
  opacity: 1;
  background: linear-gradient(105deg, transparent 30%, rgba(170, 225, 255, 0.55) 50%, transparent 70%);
  background-size: 220% 100%;
  animation: lifeos-sheen 0.9s ease-out 1;
}
:global(:root[data-lifeos-theme='night'] .login-intro__button:hover:not(:disabled)::after) {
  background:
    radial-gradient(5px 5px at 22% 40%, rgba(255, 240, 190, 0.95), transparent 70%),
    radial-gradient(4px 4px at 58% 65%, rgba(255, 230, 170, 0.85), transparent 70%),
    radial-gradient(4px 4px at 82% 32%, rgba(255, 245, 205, 0.9), transparent 70%);
  animation: lifeos-firefly 2.4s ease-in-out 1;
}
:global(:root[data-lifeos-theme='warm'] .login-intro__button:hover:not(:disabled)::after) {
  opacity: 1;
  background: linear-gradient(100deg, transparent, rgba(255, 205, 150, 0.45), rgba(250, 170, 185, 0.4), transparent);
  background-size: 220% 100%;
  animation: lifeos-sunset 1.6s ease-in-out 1;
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

/* 竖排题字加一枚印，随主题换（--words / --seal） */
.login-colophon {
  position: absolute;
  right: -40px;
  top: 6%;
  display: grid;
  justify-items: center;
  gap: 12px;
}

.login-colophon::before {
  content: var(--words);
  writing-mode: vertical-rl;
  letter-spacing: 0.5em;
  font: 15px 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  color: var(--color-text-secondary);
}

.login-colophon i::after {
  content: var(--seal);
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 4px;
  font: 700 17px 'Noto Serif SC', 'Source Han Serif SC', 'Songti SC', SimSun, serif;
  font-style: normal;
  background: var(--color-primary-deep);
  color: var(--color-on-primary);
}

/* 入场：左栏依次升起，手绘线最后描出 */
@media (prefers-reduced-motion: no-preference) {
  .login-intro > * { animation: login-rise 0.6s var(--motion-ease) backwards; }
  .login-intro > h1 { animation-delay: 0.08s; }
  .login-intro__description { animation-delay: 0.18s; }
  .login-intro__button { animation-delay: 0.28s; }
  /* 一笔从头画到尾：主 path 1.3s 描完，细线/填色/弹出随后，循环微动 2.6s 起 */
  .ink path { animation: login-draw 1.3s 0.7s cubic-bezier(0.45, 0.05, 0.35, 1) backwards; }
  .ink path.thin { animation: login-draw 0.4s var(--t, 1.9s) ease-out backwards; }
  .ink path.fill { animation: login-draw 0.4s 1.9s ease-out backwards, login-ink 0.3s 2.2s ease backwards; }
  .ink .pop { animation: login-grow 0.4s var(--t, 1.9s) ease-out backwards; }
  .ink .bloom { transform-box: view-box; transform-origin: 272px -39px; animation: login-grow 0.4s 1.9s ease-out backwards, login-deco-sway 5s 2.6s ease-in-out infinite; }
  .ink .star { animation: login-grow 0.4s var(--t, 1.9s) ease-out backwards, login-deco-twinkle 3.2s var(--tw, 2.6s) ease-in-out infinite; }
  .ink .bubble { animation: login-deco-float 4s 2.6s ease-in-out infinite; }
  .ink .geese { animation: login-deco-float 6s 2.6s ease-in-out infinite; }
}

@keyframes login-deco-sway {
  50% { transform: rotate(6deg); }
}
@keyframes login-deco-twinkle {
  50% { opacity: 0.45; }
}
@keyframes login-deco-float {
  50% { transform: translateY(-3px); }
}

@keyframes login-rise {
  from { opacity: 0; transform: translateY(14px); }
}

/* 只在开头 1% 显形，避免边描边淡入的另起一笔感 */
@keyframes login-draw {
  0% { stroke-dashoffset: 1; opacity: 0; }
  1% { opacity: 1; }
  100% { stroke-dashoffset: 0; opacity: 1; }
}
@keyframes login-ink {
  from { fill-opacity: 0; }
}
@keyframes login-grow {
  from { transform: scale(0); }
}
  to { opacity: 0.35; }
}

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

  .login-colophon { display: none; }

  .login-intro__title-first { font-size: 24px; }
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
