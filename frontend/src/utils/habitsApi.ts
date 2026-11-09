import { apiRoutes } from '@/config/api'
import type { DateString, Habit, HabitInput, HabitRecord } from '@/types'
import { requestJson, requestNoContent } from '@/utils/apiClient'

const habitErrors = {
  networkError: '无法连接习惯服务，请稍后重试',
  invalidResponse: '习惯服务响应无效',
  httpError: (status: number, detail: string | undefined) => detail ?? (
    status === 422 ? '请检查习惯名称、备注和日期' : '习惯服务暂时不可用，请稍后重试'
  ),
}

function request<T>(token: string, path: string, method = 'GET', body?: object): Promise<T> {
  return requestJson<T>(path, { ...habitErrors, token, method, body })
}

export const habitsApi = {
  list: (token: string) => request<Habit[]>(token, apiRoutes.habits.list),
  create: (token: string, input: HabitInput, createdAt: DateString) =>
    request<Habit>(token, apiRoutes.habits.list, 'POST', { ...input, createdAt }),
  update: (token: string, id: string, input: HabitInput) =>
    request<Habit>(token, apiRoutes.habits.detail(id), 'PUT', input),
  remove: (token: string, id: string) =>
    requestNoContent(apiRoutes.habits.detail(id), { ...habitErrors, token, method: 'DELETE' }),
  listCheckins: (token: string, start: DateString, end: DateString) =>
    request<HabitRecord[]>(token, `${apiRoutes.habits.checkins}?${new URLSearchParams({ start_date: start, end_date: end })}`),
  setCheckin: (token: string, id: string, date: DateString, completed: boolean) =>
    request<HabitRecord>(token, apiRoutes.habits.checkin(id, date), 'PUT', { completed }),
}
