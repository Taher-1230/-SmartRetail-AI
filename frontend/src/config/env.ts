export interface AppEnvConfig {
  apiBaseUrl: string
}

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()

export const envConfig: AppEnvConfig = {
  apiBaseUrl: (rawBaseUrl || 'http://localhost:8000').replace(/\/+$/, ''),
}
