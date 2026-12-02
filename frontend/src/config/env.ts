export type DataMode = 'mock' | 'api'

export interface AppEnvConfig {
  apiBaseUrl: string
  dataMode: DataMode
}

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
const rawMode = (import.meta.env.VITE_DATA_MODE as string | undefined)?.trim().toLowerCase()

export const envConfig: AppEnvConfig = {
  apiBaseUrl: (rawBaseUrl || 'http://localhost:8000/api/v1').replace(/\/+$/, ''),
  dataMode: rawMode === 'api' ? 'api' : 'mock',
}
