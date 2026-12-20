<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { dailyBriefFallback } from '@/data/dailyBriefFallback'
import { useDailyBrief } from '@/composables/useDailyBrief'
import { formatBriefTime, type BriefCategory } from '@/utils/dailyBriefResponse'

const props = defineProps<{ compact?: boolean }>()

const categories = {
  tech_news: { label: '科技资讯', tone: 'info' },
  knowledge: { label: '每日知识', tone: 'success' },
  joke: { label: '趣味内容', tone: 'warning' },
  inspiration: { label: '每日思考', tone: 'neutral' },
} as const satisfies Record<BriefCategory, { label: string; tone: string }>

const { state, operation, retryAvailable, retryBusy, refresh, retry } = useDailyBrief()
const brief = computed(() => state.value.kind === 'response' ? state.value.brief : undefined)
const ready = computed(() => brief.value?.status === 'ready' ? brief.value : undefined)
const items = computed(() => ready.value?.items ?? (state.value.kind === 'loading' ? [] : [dailyBriefFallback]))
const defaultCount = computed(() => 2)
const extra = computed(() => items.value.slice(defaultCount.value))
const extraIds = computed(() => extra.value.map((item) => `brief-item-${item.id}`).join(' '))
const showExtra = ref(false)
const expandedItemId = ref<string>()
const notice = computed(() => {
  if (state.value.kind === 'loading') return '正在读取今日简报…'
  if (state.value.kind === 'unknown') return '暂时无法确认采集结果，请刷新简报查看状态。'
  if (state.value.kind === 'expired') return '北京时间已跨日，请刷新简报。'
  if (state.value.kind === 'error') return '暂时无法读取今日简报。'
  if (brief.value?.status === 'pending') return '今日简报正在准备中。'
  if (brief.value?.status === 'unavailable') {
    if (brief.value.reason === 'cooldown') return '今日简报暂不可用，请稍后刷新查看。'
    return brief.value.retryAvailable ? '今日简报暂不可用。' : '今日简报暂不可用，今日手动次数已用完。'
  }
  return ''
})

watch(items, () => {
  showExtra.value = false
  expandedItemId.value = undefined
})

function toggleMore() {
  showExtra.value = !showExtra.value
  if (!showExtra.value && extra.value.some((item) => item.id === expandedItemId.value)) expandedItemId.value = undefined
}
</script>

<template>
  <SectionCard class="brief" :class="{ 'brief--compact': compact }" title="每日简报"
    subtitle="Daily Brief · 每天 06:00 更新" aria-label="每日简报">
    <template #action>
      <BaseBadge v-if="ready">{{ ready.date }}</BaseBadge>
      <BaseBadge v-else-if="items.length">本地备用</BaseBadge>
    </template>
    <div v-if="notice" class="brief__footer brief__notice">
      <p role="status">{{ notice }}</p>
      <div v-if="state.kind !== 'loading'" class="brief__actions">
        <button class="brief__control" type="button" :disabled="Boolean(operation)" @click="refresh">
          {{ operation === 'get' ? '正在刷新…' : '刷新简报' }}
        </button>
        <button v-if="retryAvailable || operation === 'post'" class="brief__control" type="button"
          :disabled="Boolean(operation) || retryBusy" @click="retry">
          {{ retryBusy ? '正在采集…' : '重新采集' }}
        </button>
      </div>
    </div>
    <div v-if="items.length" class="brief__grid" :class="{ 'brief__grid--single': ready && items.length === 1 }">
      <article
        v-for="(item, index) in items"
        v-show="index < defaultCount || showExtra"
        :id="`brief-item-${item.id}`"
        :key="item.id"
        :aria-labelledby="`brief-title-${item.id}`"
        class="brief__item"
      >
        <BaseBadge :tone="categories[item.category].tone" class="brief__category">{{ categories[item.category].label }}</BaseBadge>
        <h4 :id="`brief-title-${item.id}`" class="brief__title">{{ item.title }}</h4>
        <p v-if="item.summary === item.content" class="brief__text">{{ item.content }}</p>
        <template v-else>
          <p v-if="expandedItemId !== item.id" class="brief__text brief__summary">{{ item.summary }}</p>
          <p v-show="expandedItemId === item.id" :id="`brief-body-${item.id}`" class="brief__text">{{ item.content }}</p>
        </template>

        <footer class="brief__footer">
          <div class="brief__source">
            <span>{{ item.source }}</span>
            <time v-if="item.publishedAt" :datetime="item.publishedAt">{{ formatBriefTime(item.publishedAt) }}</time>
          </div>
          <div class="brief__actions">
            <button
              v-if="item.summary !== item.content"
              class="brief__control"
              type="button"
              :aria-expanded="expandedItemId === item.id"
              :aria-controls="`brief-body-${item.id}`"
              @click="expandedItemId = expandedItemId === item.id ? undefined : item.id"
            >{{ expandedItemId === item.id ? '收起内容' : compact ? '展开正文' : '展开内容' }}</button>
            <a v-if="item.url" class="brief__control" :href="item.url" target="_blank" rel="noopener noreferrer">查看原文</a>
          </div>
        </footer>
      </article>
    </div>
    <button
      v-if="extra.length > 0"
      class="brief__control brief__more"
      type="button"
      :aria-expanded="showExtra"
      :aria-controls="extraIds"
      @click="toggleMore"
    >{{ showExtra ? '收起多余内容 ↑' : compact ? '更多简报' : `查看另外 ${extra.length} 条 ↓` }}</button>
  </SectionCard>
</template>

<style scoped>
.brief--compact { display: flex; flex-direction: column; min-height: 0; border-radius: 18px; padding: 18px; }
.brief--compact .brief__grid { flex: 1; min-height: 0; overflow-y: auto; scrollbar-width: thin; scrollbar-color: rgba(var(--color-primary-rgb),.45) transparent; padding-inline-end: 2px; }
.brief--compact .brief__grid::-webkit-scrollbar { width: 6px; }
.brief--compact .brief__grid::-webkit-scrollbar-thumb { border-radius: 99px; background: rgba(var(--color-primary-rgb),.40); }
.brief--compact :deep(.panel-head) { margin-bottom: 10px; }
.brief--compact .brief__grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0; }
.brief--compact .brief__item { min-height: 0; border: 0; border-top: 1px solid var(--color-line-soft); border-radius: 0; background: transparent; padding: 12px 2px; }
.brief--compact .brief__item:first-child { border-top: 0; padding-top: 2px; }
.brief--compact .brief__title { font-size: 15px; line-height: 1.45; }
.brief--compact .brief__text { font-size: 13.5px; line-height: 1.6; }
.brief--compact .brief__summary { -webkit-line-clamp: 3; }
.brief__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
  align-items: start;
}

.brief__grid--single {
  grid-template-columns: minmax(0, 1fr);
}

.brief__grid--single .brief__item {
  min-height: 0;
}

.brief__item {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  min-width: 0;
  min-height: 176px;
  padding: var(--space-4);
  border: var(--border-width) solid var(--color-line-soft);
  border-radius: var(--radius-md);
  background: var(--color-surface-2);
  overflow-wrap: anywhere;
}

.brief__category {
  align-self: flex-start;
}

.brief__title,
.brief__summary {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.brief__title {
  -webkit-line-clamp: 2;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
}

.brief__text {
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  white-space: pre-line;
}

.brief__summary {
  -webkit-line-clamp: 4;
}

.brief__footer,
.brief__actions,
.brief__source {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1) var(--space-3);
}

.brief__footer {
  justify-content: space-between;
  padding-top: var(--space-1);
  margin-top: auto;
}

.brief__notice {
  margin-bottom: var(--space-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.brief__control:disabled {
  color: var(--color-text-secondary);
  cursor: default;
}

.brief__source {
  min-width: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
}

.brief__control {
  min-height: var(--control-height-sm);
  border: 0;
  padding: 0;
  color: var(--color-primary-deep);
  background: transparent;
  font: inherit;
  font-size: var(--font-size-sm);
  cursor: pointer;
}

a.brief__control {
  display: inline-flex;
  align-items: center;
}

.brief__control:hover,
.brief__control:focus-visible {
  text-decoration: underline;
}

.brief__more {
  display: block;
  margin: var(--space-3) auto 0;
  padding-inline: var(--space-2);
  border-radius: var(--radius-sm);
}

@media (max-width: 900px) {
  .brief__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
