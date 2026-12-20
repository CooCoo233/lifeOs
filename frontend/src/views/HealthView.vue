<script setup lang="ts">
import SectionCard from '@/components/common/SectionCard.vue'
</script>

<template>
  <div class="health">
    <header class="health__intro">
      <h1 class="health__title">健康数据</h1>
      <p class="health__line">身体的状态，也值得被温柔地记录下来。</p>
    </header>

    <section class="health__card health__sync" aria-label="同步状态">
      <div>
        <h2 class="health__card-title">同步状态</h2>
        <p class="health__muted">网页端尚未接通手环数据，这里暂时没有可同步的记录。</p>
      </div>
      <span class="health__badge">未接通</span>
    </section>

    <section class="health__card health__sleep" aria-label="昨夜睡眠">
      <header class="health__card-head">
        <h2 class="health__card-title">昨夜睡眠</h2>
        <span class="health__badge">未接通</span>
      </header>
      <p class="health__big" aria-hidden="true">—</p>
      <p class="health__muted">接通手环后，这里会显示昨夜的睡眠时长与入睡、醒来时间；没有记录的夜晚会留空，不会用 0 代替。</p>
    </section>

    <div class="health__grid">
      <section class="health__card" aria-label="今日步数">
        <header class="health__card-head">
          <h2 class="health__card-title">今日步数</h2>
          <span class="health__badge">未接通</span>
        </header>
        <p class="health__value" aria-hidden="true">—</p>
        <p class="health__muted">暂无步数记录</p>
      </section>
      <section class="health__card" aria-label="心率">
        <header class="health__card-head">
          <h2 class="health__card-title">心率</h2>
          <span class="health__badge">未接通</span>
        </header>
        <p class="health__value" aria-hidden="true">—</p>
        <p class="health__muted">暂无心率记录</p>
      </section>
    </div>

    <SectionCard title="近 7 / 30 天趋势" subtitle="睡眠、步数与心率的变化" class="health__card">
      <div class="health__trend" role="img" aria-label="趋势图占位：尚未接通数据">
        <span>接通后这里会画出真实趋势，缺失的日子会断开，不会补假数据。</span>
      </div>
    </SectionCard>
  </div>
</template>

<style scoped>
.health { display: grid; gap: 16px; max-width: 980px; }
.health__title { font-size: 26px; line-height: 1.2; }
.health__line { margin-top: 4px; color: var(--color-text-secondary); font-size: 14px; }
.health__card {
  padding: 20px;
  background: var(--color-surface);
  border: 1px solid var(--color-line);
  border-radius: 18px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04);
}
.health__sync { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.health__card-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.health__card-title { font-size: 15px; font-weight: 700; }
.health__badge {
  flex: none;
  padding: 3px 10px;
  border-radius: var(--radius-pill);
  background: var(--color-surface-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
  white-space: nowrap;
}
.health__muted { margin-top: 6px; color: var(--color-text-secondary); font-size: 13.5px; line-height: 1.65; }
.health__sleep {
  background: linear-gradient(118deg, var(--color-blue-soft) 0%, var(--color-surface) 66%);
}
.health__big { margin-top: 10px; font-size: 44px; line-height: 1.1; color: var(--color-text-muted); }
.health__grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.health__value { margin-top: 10px; font-size: 30px; line-height: 1.15; color: var(--color-text-muted); }
.health__trend {
  display: grid;
  place-items: center;
  min-height: 150px;
  padding: 20px;
  border: 1px dashed var(--color-line-strong);
  border-radius: 14px;
  background: var(--color-surface-2);
  color: var(--color-text-secondary);
  font-size: 13.5px;
  text-align: center;
}
@media (max-width: 640px) {
  .health__grid { grid-template-columns: minmax(0, 1fr); }
  .health__sync { align-items: flex-start; flex-direction: column; }
}
</style>
