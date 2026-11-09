<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

defineProps<{
  userName: string
  date: string
  weekday: string
}>()

const hour = ref(new Date().getHours())
let timer: ReturnType<typeof setInterval> | undefined

const welcome = computed(() => {
  if (hour.value < 8) {
    return { greeting: '夜深了', description: '夜深了🌙' }
  }
  if (hour.value < 14) {
    return { greeting: '早上好', description: '今天也开始了！！！' }
  }
  if (hour.value < 19) {
    return { greeting: '下午好', description: '今天也开始了！！！' }
  }
  return { greeting: '晚上好', description: '今天快结束了呢' }
})

onMounted(() => {
  // 使用电脑本地时间，与页面选择的工作日期无关。
  timer = setInterval(() => {
    hour.value = new Date().getHours()
  }, 60_000)
})

onUnmounted(() => {
  if (timer !== undefined) clearInterval(timer)
})
</script>

<template>
  <section class="welcome">
    <div class="welcome__text">
      <p class="welcome__date">{{ date }} · {{ weekday }}</p>
      <h2 class="welcome__title">{{ welcome.greeting }}，{{ userName }}</h2>
      <p class="welcome__desc">{{ welcome.description }}</p>
    </div>
  </section>
</template>

<style scoped>
.welcome {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-5);
  background: linear-gradient(135deg, var(--color-primary-soft), var(--color-surface));
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
}

.welcome__date {
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
}

.welcome__title {
  margin-top: var(--space-1);
  font-size: var(--font-size-xl);
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.welcome__desc {
  margin-top: var(--space-1);
  color: var(--color-text-secondary);
}
</style>
