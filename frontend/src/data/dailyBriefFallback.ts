import type { BriefItem } from '@/utils/dailyBriefResponse'

export const dailyBriefFallback: BriefItem = {
  id: 'local-joke',
  category: 'joke',
  title: '为什么程序员把闹钟设在 06:01？',
  summary: '因为 06:00 已经有个任务在跑了。',
  content: '同事问：「那为什么不设在 06:00？」程序员说：「我只是想起床，不想排查并发问题。」',
  source: 'LifeOS 本地笑话',
}
