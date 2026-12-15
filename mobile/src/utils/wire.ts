import { ApiTransportError, requestJson } from './apiClient'
import { isValidDateString } from './date'
import { wireSchemas } from './wireSchemas'

export interface WireSchema {
  $ref?: string
  type?: string
  format?: string
  enum?: readonly unknown[]
  const?: unknown
  anyOf?: readonly WireSchema[]
  items?: WireSchema
  properties?: Record<string, WireSchema>
  required?: readonly string[]
  additionalProperties?: WireSchema
}

export const field = (type: string): WireSchema => ({ type })
export const ref = ($ref: string): WireSchema => ({ $ref })
export const arrayOf = (items: WireSchema): WireSchema => ({ type: 'array', items })
export const nullable = (schema: WireSchema): WireSchema => ({ anyOf: [schema, field('null')] })
export const shape = (properties: Record<string, WireSchema>, optional: string[] = []): WireSchema => ({
  type: 'object', properties, required: Object.keys(properties).filter((key) => !optional.includes(key)),
})

export function isWireObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function matchesWire(value: unknown, schema: WireSchema): boolean {
  if (schema.$ref) return matchesWire(value, wireSchemas[schema.$ref])
  if (schema.anyOf) return schema.anyOf.some((candidate) => matchesWire(value, candidate))
  if ('const' in schema) return value === schema.const
  if (schema.enum) return schema.enum.includes(value)
  switch (schema.type) {
    case 'null': return value === null
    case 'array': {
      const { items } = schema
      return Array.isArray(value) && (!items || value.every((item) => matchesWire(item, items)))
    }
    case 'object': {
      if (!isWireObject(value) || schema.required?.some((key) => !Object.hasOwn(value, key))) return false
      const { properties, additionalProperties } = schema
      return Object.entries(value).every(([key, item]) => {
        const property = properties && Object.hasOwn(properties, key) ? properties[key] : additionalProperties
        return !property || matchesWire(item, property)
      })
    }
    case 'integer': return typeof value === 'number' && Number.isSafeInteger(value)
    case 'string':
      if (typeof value !== 'string') return false
      if (schema.format === 'date') return isValidDateString(value)
      if (schema.format === 'date-time') {
        return isValidDateString(value.slice(0, 10)) && /T.*(?:Z|[+-]\d{2}:\d{2})$/i.test(value)
          && Number.isFinite(Date.parse(value))
      }
      if (schema.format === 'uuid' || schema.format === 'uuid4') {
        return /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(value)
          && (schema.format !== 'uuid4' || (value[14] === '4' && /[89ab]/i.test(value[19])))
      }
      return true
    case 'boolean': return typeof value === 'boolean'
    default: return true
  }
}

export function invalidWire(): never {
  throw new ApiTransportError('protocol', '服务响应无效，请稍后重试')
}

export function decodeWire<T>(value: unknown, schema: WireSchema): T {
  if (!matchesWire(value, schema)) invalidWire()
  return value as T
}

export async function wireRequest<T>(path: string, schema: WireSchema, method = 'GET',
  body?: object, expectedStatus = 200): Promise<T> {
  return decodeWire<T>(await requestJson<unknown>(path, {
    method, body, expectedStatus, replayOnBearerChallenge: method === 'GET',
  }), schema)
}

export function queryPath(path: string, filters: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined) query.set(key, String(value))
  }
  return query.size ? `${path}?${query}` : path
}

export const resourcePath = (path: string, id: string) => `${path}/${encodeURIComponent(id)}`
