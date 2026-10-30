import type { ThemeConfig } from 'ant-design-vue/es/config-provider/context'

/** 在挂载前读取已加载的 CSS，避免维护第二套主题值。 */
export function createAntdTheme(): ThemeConfig {
  const css = getComputedStyle(document.documentElement)
  const value = (name: string): string => {
    const result = css.getPropertyValue(name).trim()
    if (!result) throw new Error(`缺少主题变量：${name}`)
    return result
  }
  const number = (name: string): number => Number.parseFloat(value(name))
  return {
    token: {
      colorPrimary: value('--color-primary'), colorSuccess: value('--color-success'),
      colorWarning: value('--color-amber'), colorError: value('--color-danger'), colorInfo: value('--color-blue'),
      colorBgLayout: value('--color-bg'), colorBgContainer: value('--color-surface'), colorBgElevated: value('--color-surface'),
      colorText: value('--color-text'), colorTextSecondary: value('--color-text-secondary'), colorTextDisabled: value('--color-text-muted'),
      colorBorder: value('--color-line'), colorBorderSecondary: value('--color-line-soft'),
      fontFamily: value('--font-sans'), fontSize: number('--font-size-base'), lineHeight: number('--line-height-base'),
      borderRadius: number('--radius-sm'), borderRadiusLG: number('--radius-lg'),
      controlHeight: number('--control-height'), controlHeightSM: number('--control-height-sm'),
      lineWidth: number('--border-width'), zIndexPopupBase: number('--z-index-popup'), boxShadowSecondary: value('--shadow-md'),
    },
    components: { Button: { borderRadius: number('--radius-sm') } },
  }
}
