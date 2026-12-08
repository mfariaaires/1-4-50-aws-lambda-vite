/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the Task API, e.g. http://localhost:8000 or the API Gateway URL. */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
