/**
 * 打卡成功只认本次操作自己的回执，不能只凭全局 confirmed 状态。
 * Dashboard 与 Habits 都通过 habitDayQueue 调用这里的判定。
 *
 * 入参可以是回执本身，也可以是 operationRecovery 的状态对象；
 * 状态对象只有 kind === 'confirmed' 时才取其回执。
 */
function receiptOf(state: unknown): Record<string, unknown> | undefined {
  if (!state || typeof state !== 'object') return undefined
  const value = state as Record<string, unknown>
  if ('kind' in value && !('operation_id' in value) && !('habitId' in value)) {
    if (value.kind !== 'confirmed' || !value.receipt || typeof value.receipt !== 'object') return undefined
    return value.receipt as Record<string, unknown>
  }
  return value
}

export function confirmedManualCheckin(
  state: unknown,
  operationId: string,
  habitId: string,
  day: string,
  completed: boolean,
): boolean {
  const receipt = receiptOf(state)
  if (!receipt) return false
  if (receipt.operation_id !== operationId || receipt.business_date !== day) return false
  const checkin = receipt.checkin
  if (!checkin || typeof checkin !== 'object') return false
  const row = checkin as Record<string, unknown>
  if (row.habitId !== habitId || row.date !== day) return false
  if (typeof row.completed === 'boolean' && row.completed !== completed) return false
  return true
}

/**
 * Legacy（V1）打卡响应没有 operation_id，只能核对本请求直接返回的审计行：
 * 习惯、日期和完成状态必须与本次发送的快照一致。它不能像 Core 那样在结果不明时
 * 按操作编号查询，因此 Legacy 超时后不据此判定成功。
 */
export function confirmedLegacyCheckin(response: unknown, habitId: string, day: string, completed: boolean): boolean {
  if (!response || typeof response !== 'object') return false
  const row = response as Record<string, unknown>
  return row.habitId === habitId && row.date === day && row.completed === completed
}
