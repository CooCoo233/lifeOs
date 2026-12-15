/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_LIFEOS_API_BASE?: string
  readonly VITE_LIFEOS_F3_MODE?: string
  readonly VITE_LIFEOS_SNAPSHOT_API?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
