<script setup lang="ts">
import { themeId } from '@/theme/desktopTheme'
</script>

<template>
  <div class="scene" aria-hidden="true">
    <svg :key="themeId" viewBox="0 0 300 190" class="l" :class="themeId">
      <!-- 清新绿:浇水发芽 -->
      <g v-if="themeId === 'fresh'" transform="translate(-30 -20)" stroke="#2f8a5b">
        <path d="M50 185H310" />
        <g transform="translate(258 185) scale(.53) translate(-248 -185)">
          <path class="stem thick" pathLength="100" d="M248 185C244 160 240 130 250 98" />
          <g class="top"><path d="M250 98C228 102 214 90 212 76C234 72 248 82 250 98" /><path d="M250 98C270 102 286 88 288 72C266 70 252 80 250 98" /></g>
          <path class="br thick" pathLength="100" d="M243.7 140Q232 138 222 124" />
          <path class="br thick" pathLength="100" d="M244 153Q256 151 266 140" />
          <path class="small" d="M266 140C268 128 278 125 287 127C284 137 276 143 266 140" />
        </g>
        <g transform="translate(90 185)"><g class="walk">
          <circle cx="2" cy="-90" r="11" />
          <path d="M0-78C-6-66-6-48 0-34M1-68Q14-52 24-46" />
          <path class="leg-a" d="M0-34L-3 0h7" /><path class="leg-b" d="M0-34L5 0h7" />
          <path class="can" d="M22-46h18v15H22zM40-40l14-6" />
          <path class="drop" d="M50-25v4M54-20v4" />
        </g></g>
      </g>

      <!-- 夜幕深色:靠墙看月亮 -->
      <g v-else-if="themeId === 'night'" transform="translate(-350 -20)" stroke="#e8e6c8">
        <path d="M404 60V180H630" />
        <g transform="translate(445 178)">
          <path d="M0 0Q30-14 58 0l8-4" />
          <g class="sit"><path d="M0 0Q-4-22 0-46M0-36Q4-16 24-8" /><circle class="nod" cx="0" cy="-58" r="11" /></g>
        </g>
        <path class="draw" pathLength="100" d="M585 45a26 26 0 1 0 26 40a22 22 0 0 1-26-40" />
        <g fill="#e8e6c8" stroke="none">
          <circle v-for="(s, i) in [[430,45,2],[478,68,1.5],[515,40,2.2],[545,92,1.5],[628,38,1.8],[622,125,2],[555,140,1.5]]"
            :key="i" class="star" :style="{ animationDelay: `${-i * 0.3}s` }" :cx="s[0]" :cy="s[1]" :r="s[2]" />
        </g>
      </g>

      <!-- 暖阳米杏:晚霞下伸懒腰 -->
      <g v-else-if="themeId === 'warm'" transform="translate(-350 -20)" stroke="#b05a1c">
        <defs><radialGradient id="scene-glow">
          <stop offset="0" stop-color="#f59e4c" stop-opacity=".32" />
          <stop offset=".45" stop-color="#f7b36b" stop-opacity=".16" />
          <stop offset="1" stop-color="#f7b36b" stop-opacity="0" />
        </radialGradient></defs>
        <g class="sun"><circle cx="557" cy="160" r="82" fill="url(#scene-glow)" stroke="none" /></g>
        <path d="M370 185H630" />
        <g transform="translate(435 185)">
          <path d="M0-30L-10 0M0-30L10 0" />
          <g transform="translate(0 -30)"><g class="sway"><g transform="translate(0 30)">
            <circle cx="0" cy="-77" r="11" /><path d="M0-66V-30" />
            <path class="arm-l" d="M0-56Q-8-44-10-28" /><path class="arm-r" d="M0-56Q8-44 10-28" />
          </g></g></g>
        </g>
        <path class="sun" d="M525 160a32 32 0 0 1 64 0M557 116v-10M525 132l-8-8M589 132l8-8" />
        <path class="draw" pathLength="100" d="M500 160H615M520 170H598M538 179H580" />
      </g>

      <!-- 清海蓝:冲浪与小鱼 -->
      <g v-else transform="translate(-350 -260)" stroke="#2477b8">
        <path class="big" d="M490 420C540 418 556 358 610 352C640 350 650 378 624 386C612 388 606 376 616 370M610 420q20-30 50-32" />
        <g transform="translate(475 414)"><g class="surf"><g class="bob">
          <path d="M-36 0Q0 9 40-4" /><circle cx="6" cy="-60" r="10" />
          <path d="M2-49Q-8-38-4-26M-4-26L-18-14L-18 1M-4-26L12-16L18 0M0-43L-24-48M0-43L24-38" />
        </g></g></g>
        <path d="M360 424q20-8 40 0t40 0t40 0t40 0t40 0t40 0t40 0" />
        <g v-for="(f, i) in [[400,437],[500,442],[580,435]]" :key="i" :transform="`translate(${f[0]} ${f[1]})`">
          <path class="fish" :style="{ animationDelay: `${-i * 2.5}s` }" d="M0 0q7-6 14 0q-7 6-14 0M14 0l5-4v8z" />
        </g>
      </g>
    </svg>
  </div>
</template>

<style scoped>
/* 四主题登录动画（Claude 提供）：主动作约10秒停最后一帧，轻微持续动作；
   pointer-events none 不挡登录输入；切主题靠 :key 重播；reduced-motion 直接最后一帧。 */
.scene { width: 100%; max-width: 600px; pointer-events: none; }
svg { display: block; width: 100%; height: auto; }
.fresh { background: #f2f8f3; }
.night { background: #161c22; }
.warm { background: #fbf2e8; }
.sea { background: #eef6fc; }
.l { fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.l path, .l circle { vector-effect: non-scaling-stroke; }
.l .thick { vector-effect: none; stroke-width: 3.8; }

/* 主动作播一遍后停在最后一帧 */
.stem { stroke-dasharray: 100 100; animation: stem 10s linear both; }
.br { stroke-dasharray: 100 100; animation: br 10s ease-out both; }
.draw { stroke-dasharray: 100 100; animation: draw 10s ease-in-out both; }
.top { transform-origin: 250px 98px; animation: top 10s linear both; }
.small { transform-origin: 266px 140px; animation: small 10s ease-out both; }
.walk { animation: walk 10s ease-in-out both; }
.leg-a, .leg-b { transform-origin: 0 -34px; animation: leg-a 10s linear both; }
.leg-b { animation-name: leg-b; }
.can { transform-origin: 24px -44px; animation: can 10s ease-in-out both; }
.drop { animation: drop 10s linear both; }
.sit { transform-origin: 0 0; animation: sit 10s ease-in-out both; }
.arm-l, .arm-r { transform-origin: 0 -56px; animation: arm-l 10s ease-in-out both; }
.arm-r { animation-name: arm-r; }
.sun { animation: sun 10s ease-out both; }
.surf { animation: surf 10s ease-in-out both; }
.big { animation: big 10s ease-in-out both; }

/* 轻微的持续动作 */
.nod { transform-origin: 0 -46px; animation: nod 2.5s ease-in-out 3 alternate; }
.sway { transform-origin: 0 0; animation: sway 2.2s ease-in-out infinite alternate; }
.bob { animation: bob 1.8s ease-in-out infinite alternate; }
.star { animation: star 1.8s ease-in-out infinite alternate; }
.fish { animation: fish 7s ease-in-out infinite alternate; }

@keyframes stem { 0%, 6% { stroke-dashoffset: 100; opacity: 0; } 8% { opacity: 1; } 24%, 56% { stroke-dashoffset: 65; opacity: 1; } 68% { stroke-dashoffset: 32; } 80%, 100% { stroke-dashoffset: 0; opacity: 1; } }
@keyframes top { 0%, 18% { transform: translate(-6px, 59px) scale(0); opacity: 0; } 20% { opacity: 1; } 30%, 56% { transform: translate(-6px, 59px) scale(.42); opacity: 1; } 68% { transform: translate(-6px, 30px) scale(.72); } 80%, 100% { transform: translate(0, 0) scale(1); opacity: 1; } }
@keyframes br { 0%, 68% { stroke-dashoffset: 100; opacity: 0; } 70% { opacity: 1; } 84%, 100% { stroke-dashoffset: 0; opacity: 1; } }
@keyframes small { 0%, 81% { transform: scale(0); opacity: 0; } 83% { opacity: 1; } 91%, 100% { transform: scale(1); opacity: 1; } }
@keyframes draw { 0%, 6% { stroke-dashoffset: 100; opacity: 0; } 8% { opacity: 1; } 36%, 100% { stroke-dashoffset: 0; opacity: 1; } }
@keyframes walk { 0%, 4% { transform: translateX(0); } 40%, 100% { transform: translateX(90px); } }
@keyframes leg-a { 0%, 4%, 13%, 22%, 31%, 40%, 100% { transform: rotate(0); } 8.5%, 26.5% { transform: rotate(20deg); } 17.5%, 35.5% { transform: rotate(-20deg); } }
@keyframes leg-b { 0%, 4%, 13%, 22%, 31%, 40%, 100% { transform: rotate(0); } 8.5%, 26.5% { transform: rotate(-20deg); } 17.5%, 35.5% { transform: rotate(20deg); } }
@keyframes can { 0%, 42% { transform: rotate(0); } 50%, 66% { transform: rotate(38deg); } 76%, 100% { transform: rotate(0); } }
@keyframes drop { 0%, 49% { opacity: 0; transform: translate(0, 0); } 51% { opacity: 1; } 56% { opacity: 0; transform: translate(17px, 21px); } 57% { opacity: 1; transform: translate(0, 0); } 63%, 100% { opacity: 0; transform: translate(17px, 21px); } }
@keyframes sit { 0% { transform: rotate(-28deg); } 14% { transform: rotate(-25deg); } 55%, 100% { transform: rotate(3deg); } }
@keyframes arm-l { 0% { transform: rotate(0); } 12% { transform: rotate(16deg); } 22% { transform: rotate(0); } 30% { transform: rotate(14deg); } 66%, 86% { transform: rotate(100deg); } 97%, 100% { transform: rotate(0); } }
@keyframes arm-r { 0% { transform: rotate(0); } 12% { transform: rotate(-16deg); } 22% { transform: rotate(0); } 30% { transform: rotate(-14deg); } 66%, 86% { transform: rotate(-100deg); } 97%, 100% { transform: rotate(0); } }
@keyframes sun { 0%, 6% { transform: translateY(-45px); opacity: 0; } 16% { opacity: 1; } 65%, 100% { transform: translateY(0); opacity: 1; } }
@keyframes surf { 0%, 20% { transform: translate(0, 0) rotate(0); } 45% { transform: translate(-6px, -26px) rotate(-14deg); } 65% { transform: translate(-24px, -18px) rotate(7deg); } 92%, 100% { transform: translate(-48px, -14px) rotate(0); } }
@keyframes big { 0%, 8% { transform: translateX(150px); opacity: 0; } 16% { opacity: 1; } 45% { transform: translateX(0); } 100% { transform: translateX(-50px); opacity: 1; } }
@keyframes nod { from { transform: rotate(-5deg); } to { transform: rotate(7deg); } }
@keyframes sway { from { transform: rotate(-2.5deg); } to { transform: rotate(2.5deg); } }
@keyframes bob { from { transform: translateY(0) rotate(-3deg); } to { transform: translateY(-5px) rotate(3deg); } }
@keyframes star { from { opacity: .2; } to { opacity: 1; } }
@keyframes fish { from { transform: translateX(30px); } to { transform: translateX(-35px); } }

/* 减少动态效果:直接显示最后一帧,关掉持续动作 */
@media (prefers-reduced-motion: reduce) {
  .l * { animation-duration: 1ms !important; animation-delay: 0s !important; }
  .l .nod, .l .sway, .l .bob, .l .star, .l .fish { animation: none !important; }
}
</style>
