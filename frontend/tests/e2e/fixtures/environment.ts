import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const frontend = fileURLToPath(new URL('../../../', import.meta.url))
/** 默认指向前端仓库自带的 backend/；组合外部后端时设置 LIFEOS_E2E_BACKEND 为该 backend 目录的绝对路径。 */
export const backend = process.env.LIFEOS_E2E_BACKEND
  ? resolve(process.env.LIFEOS_E2E_BACKEND)
  : resolve(frontend, '../backend')
export const databaseScript = fileURLToPath(new URL('./database.py', import.meta.url))
export const python = process.env.LIFEOS_E2E_PYTHON || resolve(backend,
  process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
export const appOrigin = 'http://127.0.0.1:4179'
export const apiOrigin = 'http://127.0.0.1:8079'
export const refreshCookie = 'lifeos_refresh_dev'
export const account = 'lifeos-e2e'
export const otherAccount = 'lifeos-e2e-other'
export const password = process.env.LIFEOS_E2E_PASSWORD ?? ''
export const workDate = '2024-11-15'
export const previousDate = '2024-11-14'

export const devSessionPorts = process.env.LIFEOS_DEV_SESSIONS_ALTERNATE === '1'
  ? [[15273, 18271], [15832, 18832]] as const
  : [[15173, 18171], [15732, 18732]] as const

export const viewports = {
  Desktop: { width: 1440, height: 900 },
  'Small Desktop': { width: 1024, height: 768 },
  Tablet: { width: 768, height: 1024 },
  Mobile: { width: 375, height: 812 },
} as const
