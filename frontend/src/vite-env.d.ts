/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string
  readonly VITE_MIRROR_SESSION_ID?: string
  readonly VITE_MIRROR_PROJECT?: string
  readonly VITE_MIRROR_POLL_MS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
