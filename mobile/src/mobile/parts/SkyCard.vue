<script setup lang="ts">
import { computed } from 'vue'
import { skyForHour, letterAvatar } from '@/mobile/logic'
import { businessHour } from '@/utils/date'

const props = defineProps<{ now: Date; name: string }>()
const sky = computed(() => skyForHour(businessHour(props.now)))
const stars = [
  { left: '12%', top: '22%', delay: '0s' },
  { left: '28%', top: '58%', delay: '0.8s' },
  { left: '46%', top: '30%', delay: '1.4s' },
  { left: '62%', top: '64%', delay: '0.4s' },
  { left: '78%', top: '26%', delay: '1.8s' },
]
</script>

<template>
  <section class="m-sky" :class="`is-${sky.period}`" aria-label="问候">
    <template v-if="sky.period === 'morning'">
      <i class="m-sky__sun" />
      <i class="m-sky__cloud" style="width:54px;left:18%;top:22%" />
      <i class="m-sky__cloud" style="width:36px;left:46%;top:58%;animation-delay:-8s" />
    </template>
    <template v-else-if="sky.period === 'day'">
      <i class="m-sky__sun" />
      <i class="m-sky__cloud" style="width:64px;left:8%;top:28%" />
      <i class="m-sky__cloud" style="width:42px;left:34%;top:58%;animation-delay:-12s" />
      <i class="m-sky__cloud" style="width:28px;left:58%;top:24%;animation-delay:-20s" />
    </template>
    <template v-else>
      <i class="m-sky__moon" />
      <i v-for="star in stars" :key="star.left" class="m-sky__star" :style="{ left: star.left, top: star.top, animationDelay: star.delay }" />
    </template>
    <div class="m-sky__copy">
      <strong>{{ sky.greet }}</strong>
      <p>{{ name }}，{{ sky.sub }}</p>
    </div>
    <RouterLink class="m-avatar" to="/me" :aria-label="`${name}的个人页`">{{ letterAvatar(name) }}</RouterLink>
  </section>
</template>
