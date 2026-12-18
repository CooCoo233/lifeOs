<script setup lang="ts">
import { themeChoices, themeId, applyTheme, type ThemeId } from '@/mobile/theme'

function choose(id: ThemeId) { applyTheme(id) }
</script>

<template>
  <div data-testid="mobile-theme">
    <header class="subpage-head">
      <RouterLink class="m-back" to="/settings" aria-label="返回">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m14.5 5-7 7 7 7" /></svg>
      </RouterLink>
      <h1>主题外观</h1>
    </header>
    <p class="appearance-lede">点一张卡，整个手机立刻换上——五个页面、日期胶囊、加号按钮和弹窗一起变。可以来回试，选中的会记在这台设备上。</p>
    <div class="theme-grid" role="group" aria-label="选择主题">
      <button
        v-for="theme in themeChoices"
        :key="theme.id"
        class="theme-card"
        :class="{ sel: themeId === theme.id }"
        type="button"
        :aria-pressed="themeId === theme.id"
        :aria-label="`主题：${theme.name}`"
        @click="choose(theme.id)"
      >
        <span class="theme-preview" :data-preview="theme.id" aria-hidden="true">
          <span class="pv-top"><span class="pv-greet">晚上好</span><span class="pv-avatar">我</span></span>
          <span class="pv-week">
            <span v-for="day in [14, 15, 16, 17, 18, 19, 20]" :key="day" class="pv-day" :class="{ on: day === 17 }"><i />{{ day }}</span>
          </span>
          <span class="pv-progress">
            <span class="pv-ring" />
            <span class="pv-lines">
              <span class="pv-line"><i class="dot-blue" /><b style="width: 72%" /></span>
              <span class="pv-line"><i class="dot-primary" /><b style="width: 56%" /></span>
            </span>
          </span>
          <span class="pv-rows">
            <span class="pv-row done">
              <span class="pv-tile g"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 5.5a1.4 1.4 0 1 0 0-2.8 1.4 1.4 0 0 0 0 2.8ZM6 21l3.2-5.2 2.2 1.6 2-3.2M9.2 15.8 7 11l4.2-1.6 2.4 2.2 3.2-1M15.6 10.6 18 8" /></svg></span>
              <span class="pv-bar"><b style="width: 66%" /><i style="width: 44%" /></span>
              <span class="pv-check on"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg></span>
            </span>
            <span class="pv-row">
              <span class="pv-tile b"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16 4.5A7.5 7.5 0 1 1 8.2 16 6.2 6.2 0 0 0 16 4.5Z" /></svg></span>
              <span class="pv-bar"><b style="width: 54%" /><i style="width: 38%" /></span>
              <span class="pv-check"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg></span>
            </span>
          </span>
          <span class="pv-tabbar">
            <span v-for="tab in 5" :key="tab" class="pv-tab" :class="{ on: tab === 1 }">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="4" /></svg><i />
            </span>
          </span>
        </span>
        <span class="theme-name">
          <b>{{ theme.name }}</b>
          <span v-if="theme.id === 'fresh'" class="default-tag">默认</span>
          <span class="theme-radio" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg>
          </span>
        </span>
        <span class="theme-desc">{{ theme.hint }}{{ themeId === theme.id ? ' · 当前' : '' }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
/* 主题外观：四版预览卡，每张里是一台用该主题变量拼的小总览（原型 .theme-* / .pv-* 取值）。
   预览变量在下方按 mobile-themes.css 的四版令牌逐项抄入，保证未选中主题也以本色显示。 */
.subpage-head { display: flex; align-items: center; gap: 12px; padding: 8px 2px 18px; }
.subpage-head h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
.appearance-lede { margin: -6px 4px 16px; color: var(--ink-2); font-size: 13.5px; line-height: 1.8; }
.theme-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.theme-card {
  padding: 10px 10px 13px; border: 2px solid var(--line); border-radius: 20px;
  background: var(--card); box-shadow: var(--shadow); text-align: left;
  transition: border-color 0.18s ease;
}
.theme-card.sel { border-color: var(--primary); }
.theme-card:active { transform: scale(0.985); }
.theme-preview {
  display: flex; flex-direction: column; height: 234px; overflow: hidden;
  padding: 10px 9px 0; border: 1px solid var(--line); border-radius: 14px;
  background: var(--bg); color: var(--ink);
}
.theme-preview[data-preview="fresh"] {
  --bg: #f5f7fa; --card: #ffffff; --surface-2: #eff2f5; --line: #e1e8ef;
  --ink: #1c3041; --ink-2: #526778; --ink-3: #9ca3af;
  --primary: #147d4c; --primary-ink: #087945; --primary-soft: #e7f6ee; --done: #f0f8f4;
  --on-primary: #ffffff; --on-primary-soft: rgba(255, 255, 255, 0.75);
  --primary-border: #cfe9da; --primary-soft-border: #d3ecdd; --ring-track: #cbe6d6;
  --blue: #2563eb; --tile-blue: #eff6ff; --check-border: #c9d6e1; --tabbar: rgba(255, 255, 255, 0.94);
}
.theme-preview[data-preview="night"] {
  --bg: #12181f; --card: #1b232e; --surface-2: #242f3c; --line: #2b3746;
  --ink: #e9eff4; --ink-2: #aebac6; --ink-3: #8a99a8;
  --primary: #3fb97f; --primary-ink: #73d6a6; --primary-soft: #1c3329; --done: #1d2f28;
  --on-primary: #0a2116; --on-primary-soft: rgba(10, 33, 22, 0.72);
  --primary-border: #2c4a3a; --primary-soft-border: #29473a; --ring-track: #2b4a3b;
  --blue: #6aa8e8; --tile-blue: #1d2f44; --check-border: #435365; --tabbar: rgba(21, 29, 38, 0.94);
}
.theme-preview[data-preview="warm"] {
  --bg: #faf6ef; --card: #fffdf9; --surface-2: #efe2d0; --line: #e6d8c3;
  --ink: #3d2c20; --ink-2: #6f5846; --ink-3: #846c57;
  --primary: #b0581e; --primary-ink: #9a4a16; --primary-soft: #fae9da; --done: #fbf1e6;
  --on-primary: #ffffff; --on-primary-soft: rgba(255, 255, 255, 0.8);
  --primary-border: #eecfae; --primary-soft-border: #f0d8bd; --ring-track: #eed3b4;
  --blue: #2f6f6a; --tile-blue: #e6f1ed; --check-border: #d8c2a4; --tabbar: rgba(255, 253, 249, 0.94);
}
.theme-preview[data-preview="sea"] {
  --bg: #f2f7fb; --card: #ffffff; --surface-2: #e2edf4; --line: #d3e2ec;
  --ink: #173247; --ink-2: #48657c; --ink-3: #576e83;
  --primary: #1d74b8; --primary-ink: #146191; --primary-soft: #e0eff9; --done: #edf5fa;
  --on-primary: #ffffff; --on-primary-soft: rgba(255, 255, 255, 0.8);
  --primary-border: #bcdcf0; --primary-soft-border: #c6e1f1; --ring-track: #bcdcf0;
  --blue: #0f766e; --tile-blue: #e2f3f1; --check-border: #b3c9d8; --tabbar: rgba(255, 255, 255, 0.94);
}
.pv-top { display: flex; align-items: center; justify-content: space-between; padding: 0 1px 8px; }
.pv-greet { font-size: 10.5px; font-weight: 700; letter-spacing: 0.01em; }
.pv-avatar {
  display: grid; width: 18px; height: 18px; flex: none; place-items: center;
  border: 1px solid var(--primary-border); border-radius: 50%;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 8.5px; font-weight: 700;
}
.pv-week {
  display: grid; grid-template-columns: repeat(7, 1fr); gap: 1px;
  padding: 4px 3px; border: 1px solid var(--line); border-radius: 9px; background: var(--card);
}
.pv-day {
  display: flex; flex-direction: column; align-items: center; gap: 2px;
  padding: 3px 0 4px; border-radius: 6px;
  font-size: 8px; font-weight: 600; line-height: 1; font-variant-numeric: tabular-nums;
}
.pv-day i { width: 8px; height: 2.5px; border-radius: 999px; background: var(--ink-3); opacity: 0.55; }
.pv-day.on { background: var(--primary); color: var(--on-primary); }
.pv-day.on i { background: var(--on-primary-soft); opacity: 1; }
.pv-progress {
  display: flex; align-items: center; gap: 9px; margin-top: 8px; padding: 8px 9px;
  border: 1px solid var(--primary-soft-border); border-radius: 11px; background: var(--primary-soft);
}
.pv-ring {
  position: relative; width: 34px; height: 34px; flex: none; border-radius: 50%;
  background: conic-gradient(var(--primary) 0 68%, var(--ring-track) 68% 100%);
}
.pv-ring::after { content: ""; position: absolute; inset: 5px; border-radius: 50%; background: var(--primary-soft); }
.pv-lines { display: flex; flex: 1; flex-direction: column; gap: 6px; min-width: 0; }
.pv-line { display: flex; align-items: center; gap: 5px; }
.pv-line i { width: 5px; height: 5px; flex: none; border-radius: 50%; }
.pv-line .dot-blue { background: var(--blue); }
.pv-line .dot-primary { background: var(--primary); }
.pv-line b { height: 5px; border-radius: 999px; background: var(--ink-3); opacity: 0.45; }
.pv-rows { margin-top: 8px; overflow: hidden; border: 1px solid var(--line); border-radius: 11px; background: var(--card); }
.pv-row { display: flex; align-items: center; gap: 7px; padding: 6px 8px; }
.pv-row + .pv-row { border-top: 1px solid var(--surface-2); }
.pv-row.done { background: var(--done); }
.pv-tile { display: grid; width: 20px; height: 20px; flex: none; place-items: center; border-radius: 50%; }
.pv-tile svg { width: 12px; height: 12px; }
.pv-tile.g { background: var(--primary-soft); color: var(--primary); }
.pv-tile.b { background: var(--tile-blue); color: var(--blue); }
.pv-bar { display: flex; flex: 1; flex-direction: column; gap: 4px; min-width: 0; }
.pv-bar b { height: 5.5px; border-radius: 999px; background: var(--ink-2); opacity: 0.55; }
.pv-bar i { height: 4.5px; border-radius: 999px; background: var(--ink-3); opacity: 0.4; }
.pv-check {
  display: grid; width: 17px; height: 17px; flex: none; place-items: center;
  border: 1.5px solid var(--check-border); border-radius: 50%; color: transparent;
}
.pv-check svg { width: 10px; height: 10px; stroke-width: 3; }
.pv-check.on { border-color: var(--primary); background: var(--primary); color: var(--on-primary); }
.pv-tabbar {
  display: grid; grid-template-columns: repeat(5, 1fr);
  margin: auto -9px 0; padding: 6px 8px 7px;
  border-top: 1px solid var(--line); background: var(--tabbar);
}
.pv-tab { display: flex; flex-direction: column; align-items: center; gap: 3px; color: var(--ink-3); }
.pv-tab svg { width: 12px; height: 12px; }
.pv-tab i { width: 10px; height: 2.5px; border-radius: 999px; background: currentColor; opacity: 0.6; }
.pv-tab.on { color: var(--primary-ink); }
.theme-name { display: flex; align-items: center; gap: 6px; margin: 11px 2px 0; }
.theme-name b { font-size: 15.5px; font-weight: 700; }
.default-tag {
  padding: 2px 7px; border-radius: 999px;
  background: var(--primary-soft); color: var(--primary-ink);
  font-size: 10.5px; font-weight: 600;
}
.theme-radio {
  display: grid; width: 24px; height: 24px; flex: none; place-items: center;
  margin-left: auto; border: 2px solid var(--check-border); border-radius: 50%; color: transparent;
}
.theme-radio svg { width: 13px; height: 13px; stroke-width: 3; }
.theme-card.sel .theme-radio { border-color: var(--primary); background: var(--primary); color: var(--on-primary); }
.theme-desc { display: block; min-height: 38px; margin: 5px 2px 0; color: var(--ink-2); font-size: 12px; line-height: 1.6; }

@media (prefers-reduced-motion: reduce) {
  .theme-card { transition: none; }
  .theme-card:active { transform: none; }
}
</style>
