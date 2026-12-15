import source from './iconfont.js?raw'
import metadata from './iconfont.json'

export const symbolIds = metadata.glyphs.map((glyph) => `${metadata.css_prefix_text}${glyph.font_class}`)
export type SymbolId = `icon-${string}`

export const icons = {
  dashboard: 'icon-dashboard',
  habits: 'icon-check',
  plans: 'icon-calendar',
  tasks: 'icon-task',
  history: 'icon-calendarrili',
  settings: 'icon-setting',
  calendar: 'icon-calendarrili',
  menu: 'icon-menu',
  previous: 'icon-left1',
  next: 'icon-right1',
} as const satisfies Record<string, SymbolId>

/** 下载包更新时保留本加载器；在应用挂载前同步注入一次本地 Symbol。 */
export function installIconSymbols(): void {
  const spriteId = 'lifeos-iconfont-symbols'
  if (document.getElementById(spriteId)) return
  const markup = source.match(/<svg>[\s\S]*?<\/svg>/)?.[0]
  if (!markup) throw new Error('Iconfont 资源中缺少 SVG')
  const parsed = new DOMParser().parseFromString(
    markup.replace('<svg>', '<svg xmlns="http://www.w3.org/2000/svg">'), 'image/svg+xml',
  )
  const symbols = [...parsed.querySelectorAll('symbol')]
  const ids = symbols.map((symbol) => symbol.id)
  if (parsed.querySelector('parsererror') || new Set(ids).size !== ids.length
    || ids.length !== symbolIds.length || symbolIds.some((id) => !ids.includes(id))) {
    throw new Error('Iconfont Symbol 与元数据不一致或存在重复 ID')
  }
  if (symbols.some((symbol) => symbol.getAttribute('viewBox') !== '0 0 1024 1024'
    || document.getElementById(symbol.id))) {
    throw new Error('Iconfont viewBox 异常或与现有 DOM ID 冲突')
  }
  const sprite = document.importNode(parsed.documentElement, true)
  sprite.id = spriteId
  sprite.setAttribute('aria-hidden', 'true')
  sprite.setAttribute('focusable', 'false')
  sprite.setAttribute('style', 'position:absolute;width:0;height:0;overflow:hidden;pointer-events:none')
  sprite.querySelectorAll('path').forEach((path) => path.classList.add('lifeos-icon-path'))
  document.body.prepend(sprite)
}
