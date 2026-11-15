import { expect, type APIRequestContext } from '@playwright/test'
import { apiRoutes } from '../../../src/config/api'
import type { TaskWrite } from '../../../src/types'
import { previousDate, workDate } from './environment'

const taskCases: TaskWrite[] = [
  { title: '准备读书笔记', priority: 'medium', status: 'todo', due: workDate },
  { title: '整理工作资料', priority: 'high', status: 'doing', due: workDate },
  { title: '完成今日回顾', priority: 'low', status: 'done', due: workDate },
  { title: '昨日未完成任务', priority: 'high', status: 'todo', due: previousDate },
  { title: '待安排的任务', priority: 'low', status: 'todo' },
]

/** Only opted-in tests add fixed scenarios through the isolated API. */
export async function seedTasks(request: APIRequestContext, token: string): Promise<void> {
  for (const data of taskCases) {
    const response = await request.post(apiRoutes.tasks.list, {
      headers: { Authorization: `Bearer ${token}` }, data,
    })
    expect(response.status()).toBe(201)
  }
}
