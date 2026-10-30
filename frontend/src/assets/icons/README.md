# Iconfont Symbol 资源

## 来源与许可

本目录为 Iconfont 下载包，JSON 项目名称为 `first`，项目 ID 为 `4194786`。
演示页提供的[项目链接](https://www.iconfont.cn/manage/index?manage_type=myprojects&projectId=4194786)仅能说明来源线索。
JSON 含名称、font_class、icon_id 和 Unicode 信息，未提供作者、图标集合许可或授权证明。
**作者、使用许可、商用与再分发范围均待确认**；下载包的存在不代表已获得上述授权。
演示样式中第三方代码的作者信息不代表图标作者或图标授权。

## 接入方式

`main.js` 在 Vue 挂载前调用 `index.ts` 的 `installIconSymbols()`。
Vite 通过 `iconfont.js?raw` 将本地文件作为字符串打包；加载器提取其中的静态 SVG，
用 DOMParser 解析、核对元数据/重复 ID/viewBox/DOM 冲突，再同步插入隐藏 SVG。
固定容器 ID 保证重复调用不会重复注入。原始 JS 不执行、不修改。

原脚本会读取最后一个 script 标签并在 DOM 就绪后异步注入，直接作为 ES Module 导入会依赖不可靠的标签与时序。
静态提取避免该问题，不使用 CDN、eval 或动态脚本，不需要全局注册图标。
运行时不加载 `iconfont.css`、TTF、WOFF、WOFF2 或 `demo.css`；这些是保留的字体模式/演示资源，非 Symbol 运行依赖。
演示 HTML 自带外部样式与脚本，仅供资源核对，不是应用接入入口。

## 真实 Symbol 与语义

已核对 18 个 Symbol，均有路径、viewBox 为 `0 0 1024 1024`，未发现重复 ID 或应用内命名冲突。

| 元数据名称 | Symbol ID | 实际图形与用途 |
|---|---|---|
| left（新增） | `icon-left1` | 实心左箭头；前一天、收起侧栏 |
| right（新增） | `icon-right1` | 同组实心右箭头；后一天、展开侧栏 |
| calendar-日历 | `icon-calendarrili` | 单页日历；历史导航、日期选择框 |
| circle | `icon-circle` | 同心圆，非空心未完成框；未接入 |
| plus | `icon-plus` | 实心圆加号；未接入 |
| calendar | `icon-calendar` | 日历与时钟；计划导航 |
| check | `icon-check` | 方框勾选；习惯导航 |
| task | `icon-task` | 清单与勾选；任务导航 |
| dashboard | `icon-dashboard` | 四格概览；总览导航 |
| history | `icon-history` | 工厂，不能作为历史图标；未接入 |
| right | `icon-right` | 圆框右箭头带竖线；保留，未接入 |
| left | `icon-left` | 圆框左箭头；保留，未接入 |
| setting | `icon-setting` | 六角设置图形；设置导航 |
| habitat1 | `icon-habitat` | 演示板清单，不能仅凭名称当作习惯；未接入 |
| menu | `icon-menu` | 应用网格；窄屏菜单入口 |
| close | `icon-close` | 实心圆关闭；未接入 |
| delete | `icon-delete` | 垃圾桶；未接入 |
| edit | `icon-edit` | 编辑框与笔；未接入 |

`index.ts` 的 `icons` 提供本阶段所需的简单语义映射。
习惯使用勾选表达打卡，历史使用日历表达日期记录；不使用语义不符的工厂与演示板图形。
新增左右图标为同组实心箭头，并非线性 chevron；未修改原始路径或擅自改变线宽。
覆盖下载包时请保留自建的 `index.ts` 和 README，勿整目录替换导致加载入口丢失。

原包多数路径带硬编码 fill，左右图标各含蓝色和绿色。
BaseIcon 的限定 CSS 使注入 Symbol 的路径继承 `currentColor`，统一应用中的单色呈现；
不改动原始资源、路径或 viewBox。演示页仍展示原色，不应当作应用的颜色效果。
未来若需保留多色图形，应先明确呈现要求，不能直接沿用单色约定。

## BaseIcon 使用

```vue
<script setup lang="ts">
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
</script>

<template>
  <BaseIcon :symbol-id="icons.dashboard" :size="20" />
  <button type="button" aria-label="前一天">
    <BaseIcon :symbol-id="icons.previous" />
  </button>
  <BaseIcon symbol-id="icon-task" :decorative="false" title="任务清单" />
</template>
```

默认尺寸 16px，导航使用 20px；支持数字或 CSS 长度字符串。
默认作为装饰图标隐藏于辅助技术；非装饰图标须提供非空 title，纯图标按钮须保留自己的 aria-label。
未知 Symbol ID 不输出 SVG；SVG 不接收指针事件，不改变外层按钮和链接行为。

## 新增图标

1. 核对来源、作者、许可、实际图形和风格；记录可确认的证据，不推定授权。
2. 从 Iconfont 重新导出，保留完整原始资源；同步更新 JS 和 JSON，勿手写不存在的 Symbol ID。
3. 核对唯一 ID、路径、viewBox、硬编码颜色与语义；如导出格式变化，先检查加载器兼容性。
4. 有复用需要时补充简单语义映射与本表；仅在授权范围替换调用点，不修改路由或业务逻辑。
5. 执行 type-check、build，并验证实际图形、颜色、键盘操作、窄屏和控制台。
