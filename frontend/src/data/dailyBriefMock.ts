export interface DailyBriefItem {
  id: string
  category: 'tech_news' | 'knowledge' | 'joke' | 'inspiration'
  title: string
  summary: string
  content: string
  source: string
  publishedAt?: string
  url?: string
}

/** 原创静态演示内容，不是实时资讯或 API 响应。 */
export const dailyBriefMock: readonly DailyBriefItem[] = [
  {
    id: 'agent',
    category: 'tech_news',
    title: 'AI Agent 正在从问答工具走向任务执行',
    summary: '越来越多的 AI 工具开始将语言模型、外部工具调用和任务状态管理结合起来。AI 不再只是回答问题，也开始尝试独立完成多步骤工作。',
    content: '传统 AI 助手主要围绕单轮问答展开，而新一代 Agent 系统开始引入工具调用、任务拆解、执行状态和结果验证。这种变化让 AI 有机会参与更加复杂的软件开发和日常工作流程。',
    source: '演示科技资讯',
    publishedAt: '2026-11-16T09:30:00+08:00',
    url: 'https://example.com/',
  },
  {
    id: 'sky',
    category: 'knowledge',
    title: '为什么晴朗的天空通常是蓝色的？',
    summary: '太阳光经过大气层时，短波长的蓝光比长波长的红光更容易发生瑞利散射，因此我们从各个方向看到的天空呈现蓝色。',
    content: '太阳光包含多种不同波长的可见光。当阳光进入地球大气层后，空气分子会对光线产生散射。散射强度与波长的四次方成反比，因此短波长光线受到的散射更强。这就是晴朗白天天空通常呈现蓝色的主要原因。',
    source: '科学知识演示',
  },
  {
    id: 'night',
    category: 'joke',
    title: '程序员为什么喜欢黑夜？',
    summary: '因为白天的 Bug 太多，晚上比较容易找到它们。',
    content: '程序员问同事：「为什么你总喜欢晚上写代码？」\n\n同事回答：「因为白天是生产环境，晚上才是我的开发环境。」',
    source: 'LifeOS 趣味内容',
  },
  {
    id: 'first-step',
    category: 'inspiration',
    title: '复杂的问题，往往需要简单的第一步',
    summary: '不要因为目标太大而迟迟不开始。把任务拆成能够立即验证的小步骤，通常比等待完美计划更有效。',
    content: '面对复杂问题时，人们容易被最终目标的规模吓住。但如果把它拆分成多个独立、可验证的小任务，每完成一步就能获得新的反馈。持续迭代，往往比一次性追求完美更加可靠。',
    source: '原创思考',
  },
]
