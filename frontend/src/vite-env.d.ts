/// <reference types="vite/client" />

// Build-time settings read through import.meta.env (see frontend/.env.example).
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
