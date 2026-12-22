/** 总览打卡只有在后端回执对上本次操作时才算成功。 */
export function confirmedManualCheckin(
  state: { kind: string; receipt?: unknown },
  operationId: string,
  habitId: string,
  day: string,
  completed: boolean,
): boolean {
  if (state.kind !== 'confirmed' || !state.receipt || typeof state.receipt !== 'object') return false
  const receipt = state.receipt as Record<string, unknown>
  if (receipt.operation_id !== operationId || receipt.business_date !== day) return false
  const checkin = receipt.checkin
  if (!checkin || typeof checkin !== 'object') return false
  const row = checkin as Record<string, unknown>
  if (row.habitId !== habitId || row.date !== day) return false
  if (typeof row.completed === 'boolean' && row.completed !== completed) return false
  return true
}
