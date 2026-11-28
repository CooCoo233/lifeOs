import { ApiError, SessionRenewalUnavailableError } from './apiClient'

export type WriteFailure = 'rejected' | 'conflict' | 'unknown'

/** A conflict requires fresh state. A transport or server failure only proves the response was lost. */
export function classifyWriteFailure(error: unknown): WriteFailure {
  if (error instanceof SessionRenewalUnavailableError) return 'rejected'
  if (error instanceof ApiError) {
    if (error.status === 409) return 'conflict'
    if ([401, 403, 404, 422].includes(error.status)) return 'rejected'
  }
  return 'unknown'
}
