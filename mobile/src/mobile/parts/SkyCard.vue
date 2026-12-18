<script setup lang="ts">
import { computed } from 'vue'
import { skyForHour, letterAvatar } from '@/mobile/logic'
import { businessHour } from '@/utils/date'

const props = defineProps<{ now: Date; name: string; title?: string; sub?: string; scene?: string }>()
const sky = computed(() => skyForHour(businessHour(props.now)))

/* 天空画布 336×104（卡片实际尺寸），slice 裁切；太阳/月亮落在文字与头像之间的空当，
   云避开左侧文字区，位置写死、重渲染不跳。取值与设计原型一致。 */
interface Cloud { x: number; y: number; s: number; fill: string; opacity: number; drift: string }
const morningClouds: Cloud[] = [
  { x: 128, y: 90, s: 0.92, fill: '#ffe3d3', opacity: 0.5, drift: 'b' },
  { x: 296, y: 30, s: 0.62, fill: '#ffd9c9', opacity: 0.45, drift: '' },
  { x: 206, y: 22, s: 0.5, fill: '#ffffff', opacity: 0.28, drift: 'c' },
]
const dayClouds: Cloud[] = [
  { x: 202, y: 78, s: 1, fill: '#ffffff', opacity: 0.94, drift: '' },
  { x: 302, y: 20, s: 0.6, fill: '#ffffff', opacity: 0.82, drift: 'b' },
  { x: 88, y: 94, s: 0.74, fill: '#ffffff', opacity: 0.6, drift: 'c' },
]
const nightClouds: Cloud[] = [
  { x: 252, y: 90, s: 1, fill: '#8f9bd0', opacity: 0.16, drift: 'b' },
  { x: 84, y: 96, s: 0.8, fill: '#8f9bd0', opacity: 0.1, drift: '' },
]
/* 星星：[x, y, 半径, 底透明度, 闪烁周期秒, 相位秒]，大小和节奏都错开，浅浅的 */
const stars: Array<[number, number, number, number, number, number]> = [
  [18, 16, 1.3, 0.85, 4.2, -1.1], [44, 34, 1, 0.6, 5.6, -3.2], [62, 12, 1.5, 0.95, 3.8, -0.6],
  [84, 44, 0.9, 0.55, 6.2, -4.4], [96, 20, 1.1, 0.75, 4.9, -2.3], [118, 8, 1, 0.65, 5.3, -1.7],
  [132, 38, 1.4, 0.9, 4.1, -3.8], [150, 18, 0.9, 0.6, 6.6, -0.9], [168, 50, 1, 0.55, 5.1, -2.9],
  [182, 12, 1.3, 0.85, 4.4, -1.4], [196, 34, 0.9, 0.6, 5.9, -4.9], [210, 16, 1.1, 0.75, 4.7, -0.3],
  [222, 56, 0.9, 0.5, 6.4, -3.5], [268, 12, 1.2, 0.8, 4.3, -2.1], [292, 22, 0.9, 0.6, 5.5, -1.2],
  [316, 10, 1.4, 0.9, 3.9, -3.1], [326, 40, 1, 0.65, 5.8, -0.7], [306, 64, 0.9, 0.5, 6.1, -4.2],
  [30, 62, 0.9, 0.5, 5.4, -2.6], [72, 74, 1, 0.45, 6.8, -1.9], [142, 68, 0.9, 0.5, 5.7, -0.5],
  [188, 80, 1, 0.45, 6.3, -3.7], [258, 72, 0.9, 0.5, 5.2, -1.6], [108, 56, 0.8, 0.5, 6.5, -4.6],
  [52, 88, 0.8, 0.4, 7, -2.2], [216, 88, 0.8, 0.4, 6.9, -0.8], [282, 90, 0.8, 0.45, 6.7, -3.3],
]
/* 三颗稍亮的四角星，点缀就好，不多 */
const sparkles: Array<[number, number, number, number, number]> = [
  [76, 26, 1, 4.6, -1.8], [204, 24, 0.8, 5.4, -3.6], [300, 44, 0.9, 4.9, -0.9],
]
</script>

<template>
  <section class="sky-card" :data-sky="sky.period" :data-weather="scene || ''" aria-label="问候">
    <!-- 清晨：蓝紫渐到粉橙，太阳刚从右下探出头，一圈柔光，两朵淡粉云 -->
    <div class="sky-layer sky-morning" aria-hidden="true">
      <svg viewBox="0 0 336 104" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="lifeos-sky-grad-morning" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stop-color="#557fba" /><stop offset=".38" stop-color="#8d8fc0" />
            <stop offset=".68" stop-color="#d99a9e" /><stop offset="1" stop-color="#f4bc8d" />
          </linearGradient>
          <radialGradient id="lifeos-sky-glow-morning">
            <stop offset="0" stop-color="#ffe3b0" stop-opacity=".95" />
            <stop offset=".45" stop-color="#ffd09a" stop-opacity=".5" />
            <stop offset="1" stop-color="#ffd09a" stop-opacity="0" />
          </radialGradient>
        </defs>
        <rect width="336" height="104" fill="url(#lifeos-sky-grad-morning)" />
        <circle cx="242" cy="86" r="52" fill="url(#lifeos-sky-glow-morning)" />
        <circle cx="242" cy="86" r="17" fill="#ffd9a1" />
        <g v-for="cloud in morningClouds" :key="`m-${cloud.x}-${cloud.y}`" class="cloud-drift" :class="cloud.drift">
          <g :transform="`translate(${cloud.x} ${cloud.y}) scale(${cloud.s})`" :fill="cloud.fill" :opacity="cloud.opacity">
            <ellipse cx="-22" cy="4" rx="20" ry="11" /><ellipse cx="0" cy="-4" rx="24" ry="15" />
            <ellipse cx="24" cy="4" rx="19" ry="10" /><rect x="-38" y="2" width="76" height="12" rx="6" />
          </g>
        </g>
      </svg>
    </div>
    <!-- 蓝天：明亮的蓝，小太阳在右上，白云三朵慢慢飘 -->
    <div class="sky-layer sky-day" aria-hidden="true">
      <svg viewBox="0 0 336 104" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="lifeos-sky-grad-day" x1="0" y1="0" x2=".35" y2="1">
            <stop offset="0" stop-color="#2e7cc2" /><stop offset=".58" stop-color="#5ea9dd" />
            <stop offset="1" stop-color="#9fd0ef" />
          </linearGradient>
          <radialGradient id="lifeos-sky-glow-day">
            <stop offset="0" stop-color="#fff3c4" stop-opacity=".95" />
            <stop offset=".5" stop-color="#ffe9a3" stop-opacity=".45" />
            <stop offset="1" stop-color="#ffe9a3" stop-opacity="0" />
          </radialGradient>
        </defs>
        <rect width="336" height="104" fill="url(#lifeos-sky-grad-day)" />
        <circle cx="246" cy="27" r="38" fill="url(#lifeos-sky-glow-day)" />
        <circle cx="246" cy="27" r="13" fill="#ffdf8e" />
        <g v-for="cloud in dayClouds" :key="`d-${cloud.x}-${cloud.y}`" class="cloud-drift" :class="cloud.drift">
          <g :transform="`translate(${cloud.x} ${cloud.y}) scale(${cloud.s})`" :fill="cloud.fill" :opacity="cloud.opacity">
            <ellipse cx="-22" cy="4" rx="20" ry="11" /><ellipse cx="0" cy="-4" rx="24" ry="15" />
            <ellipse cx="24" cy="4" rx="19" ry="10" /><rect x="-38" y="2" width="76" height="12" rx="6" />
          </g>
        </g>
      </svg>
    </div>
    <!-- 星空：深蓝紫，浅浅的星星，一弯月亮，底下飘着一点很淡的云 -->
    <div class="sky-layer sky-night" aria-hidden="true">
      <svg viewBox="0 0 336 104" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="lifeos-sky-grad-night" x1="0" y1="0" x2=".6" y2="1">
            <stop offset="0" stop-color="#131b3a" /><stop offset=".58" stop-color="#252c58" />
            <stop offset="1" stop-color="#3a3868" />
          </linearGradient>
          <radialGradient id="lifeos-sky-glow-night">
            <stop offset="0" stop-color="#dfe6ff" stop-opacity=".55" />
            <stop offset="1" stop-color="#dfe6ff" stop-opacity="0" />
          </radialGradient>
          <mask id="lifeos-sky-moon-mask">
            <rect width="336" height="104" fill="#ffffff" />
            <circle cx="250" cy="24" r="12.5" fill="#000000" />
          </mask>
        </defs>
        <rect width="336" height="104" fill="url(#lifeos-sky-grad-night)" />
        <circle
          v-for="star in stars" :key="`${star[0]}-${star[1]}`" class="star"
          :cx="star[0]" :cy="star[1]" :r="star[2]" fill="#ffffff" :fill-opacity="star[3]"
          :style="{ animationDuration: `${star[4]}s`, animationDelay: `${star[5]}s` }"
        />
        <path
          v-for="sparkle in sparkles" :key="`s-${sparkle[0]}-${sparkle[1]}`" class="star"
          :transform="`translate(${sparkle[0]} ${sparkle[1]}) scale(${sparkle[2]})`"
          d="M0-6.5C1-1.8 1.8-1 6.5 0 1.8 1 1 1.8 0 6.5-1 1.8-1.8 1-6.5 0-1.8-1-1-1.8 0-6.5Z"
          fill="#ffffff" fill-opacity=".92"
          :style="{ animationDuration: `${sparkle[3]}s`, animationDelay: `${sparkle[4]}s` }"
        />
        <circle cx="240" cy="29" r="34" fill="url(#lifeos-sky-glow-night)" />
        <circle cx="240" cy="29" r="13.5" fill="#f2ecd8" mask="url(#lifeos-sky-moon-mask)" />
        <g v-for="cloud in nightClouds" :key="`n-${cloud.x}-${cloud.y}`" class="cloud-drift" :class="cloud.drift">
          <g :transform="`translate(${cloud.x} ${cloud.y}) scale(${cloud.s})`" :fill="cloud.fill" :opacity="cloud.opacity">
            <ellipse cx="-22" cy="4" rx="20" ry="11" /><ellipse cx="0" cy="-4" rx="24" ry="15" />
            <ellipse cx="24" cy="4" rx="19" ry="10" /><rect x="-38" y="2" width="76" height="12" rx="6" />
          </g>
        </g>
      </svg>
    </div>
    <div class="greet-inner">
      <div class="greet-text">
        <h2 class="greet-title">{{ title || `${sky.greet}，${name}` }}</h2>
        <p class="greet-sub">{{ sub || sky.sub }}</p>
      </div>
      <RouterLink class="m-avatar sky-avatar" to="/me" :aria-label="`${name}的个人页`">{{ letterAvatar(name) }}</RouterLink>
    </div>
  </section>
</template>

<style scoped>
/* 问候卡：一小片随时段变的天空（清晨 / 蓝天 / 星空），纯 SVG，
   天空自带配色、不走主题变量，四版主题下都是同一片天；
   三个场景叠在一起交叉淡入淡出，切换约 600ms。 */
.sky-card {
  position: relative;
  height: 104px;
  margin: 8px 0 14px;
  border-radius: 20px;
  overflow: hidden;
  isolation: isolate;
  border: 1px solid rgba(20, 40, 70, 0.10);
  box-shadow: 0 10px 24px rgba(28, 48, 65, 0.14);
}
.sky-layer {
  position: absolute;
  inset: 0;
  z-index: 0;
  opacity: 0;
  transition: opacity 0.6s ease;
  pointer-events: none;
}
.sky-layer svg { display: block; width: 100%; height: 100%; }
.sky-card[data-sky="morning"] .sky-morning,
.sky-card[data-sky="day"] .sky-day,
.sky-card[data-sky="night"] .sky-night { opacity: 1; }
/* 左侧一层淡淡的压暗：清晨的粉橙和蓝天的浅蓝再亮，白字也读得清 */
.sky-card::after {
  content: "";
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: linear-gradient(90deg, rgba(16, 32, 64, 0.24), rgba(16, 32, 64, 0.07) 55%, rgba(16, 32, 64, 0) 78%);
}
.greet-inner {
  position: relative;
  z-index: 2;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 0 18px;
}
.greet-text {
  min-width: 0;
  color: #ffffff;
  text-shadow: 0 1px 2px rgba(15, 30, 60, 0.28), 0 2px 12px rgba(15, 30, 60, 0.32);
}
.greet-title {
  font-size: 22px;
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.01em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.greet-sub {
  font-size: 12.5px;
  font-weight: 500;
  line-height: 1.4;
  margin-top: 5px;
  color: rgba(255, 255, 255, 0.93);
}
.sky-avatar {
  width: 44px;
  height: 44px;
  border: 2px solid rgba(255, 255, 255, 0.94);
  box-shadow: 0 4px 14px rgba(15, 30, 60, 0.28);
}
/* 云：一朵云半分钟才挪十来像素，几朵速度方向各不同，不会整齐划一 */
.cloud-drift { animation: cloud-drift 34s ease-in-out infinite alternate; }
.cloud-drift.b { animation-duration: 46s; animation-direction: alternate-reverse; }
.cloud-drift.c { animation-duration: 27s; }
@keyframes cloud-drift { from { transform: translateX(-7px); } to { transform: translateX(9px); } }
/* 星星：各自慢慢呼吸，周期和相位都错开（写在每颗星的 style 里） */
.star { animation: star-twinkle 4.6s ease-in-out infinite; }
@keyframes star-twinkle { 0%, 100% { opacity: 0.32; } 50% { opacity: 1; } }

.sky-card[data-weather="rain"] .sky-layer,.sky-card[data-weather="overcast"] .sky-layer{filter:saturate(.45) brightness(.82)}
.sky-card[data-weather="fog"] .sky-layer{filter:saturate(.3) brightness(1.05) blur(1px)}
.sky-card[data-weather="snow"] .sky-layer{filter:saturate(.55) brightness(1.12)}
.sky-card[data-weather="cloudy"] .sky-layer{filter:saturate(.75)}
@media (prefers-reduced-motion: reduce) {
  .sky-layer { transition: none; }
  .cloud-drift, .star { animation: none; }
}
</style>
