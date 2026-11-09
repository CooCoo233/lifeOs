import { apiTimeoutMs } from '@/config/api'

interface ApiRequestOptions {
  method?: string
  token?: string
  body?: object
  networkError?: string
  invalidResponse?: string
  httpError?: (status: number, detail: string | undefined) => string
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

async function sendRequest(path: string, options: ApiRequestOptions): Promise<Response> {
  const { method = 'GET', token, body } = options
  const headers = new Headers()
  if (token !== undefined) headers.set('Authorization', `Bearer ${token}`)
  if (body !== undefined) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(apiTimeoutMs),
    })
  } catch {
    throw new Error(options.networkError ?? '无法连接服务，请稍后重试')
  }

  if (!response.ok) {
    const error = await response.json().catch(() => null)
    const detail = typeof error?.detail === 'string' ? error.detail : undefined
    const message = options.httpError?.(response.status, detail) ?? detail ?? '服务暂时不可用，请稍后重试'
    throw new ApiError(response.status, message)
  }
  return response
}

const invalidResponseMessage = '服务响应无效，请重试'

export async function requestJson<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const response = await sendRequest(path, options)
  return response.json().catch(() => {
    throw new Error(options.invalidResponse ?? invalidResponseMessage)
  })
}

export async function requestNoContent(path: string, options: ApiRequestOptions = {}): Promise<void> {
  const response = await sendRequest(path, options)
  if (response.status !== 204) throw new Error(options.invalidResponse ?? invalidResponseMessage)
}
