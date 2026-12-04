import { envConfig } from '@/config/env'
import type { ApiErrorResponse } from '@/types'

export class ApiClientError extends Error {
  status: number
  code: string
  fieldErrors?: ApiErrorResponse['fieldErrors']

  constructor(status: number, payload: ApiErrorResponse) {
    super(payload.detail)
    this.name = 'ApiClientError'
    this.status = status
    this.code = payload.code
    this.fieldErrors = payload.fieldErrors
  }
}

type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

interface RequestOptions {
  method?: HttpMethod
  body?: unknown
  formData?: FormData
  headers?: Record<string, string>
  signal?: AbortSignal
}

let unauthorizedHandler: (() => void) | null = null
let runtimeApiBaseUrl: string | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export function setRuntimeApiBaseUrl(url: string | null): void {
  runtimeApiBaseUrl = url ? url.replace(/\/+$/, '') : null
}

export function getApiBaseUrl(): string {
  return runtimeApiBaseUrl || envConfig.apiBaseUrl
}

async function parseErrorResponse(response: Response): Promise<ApiErrorResponse> {
  let errorPayload: ApiErrorResponse = {
    detail: `Request failed with status ${response.status}`,
    code: 'HTTP_ERROR',
  }
  try {
    errorPayload = (await response.json()) as ApiErrorResponse
  } catch {
    // Non-JSON error body
  }
  return errorPayload
}

/**
 * Centralized HTTP client for FastAPI backend calls.
 * Uses HttpOnly cookie credentials (`credentials: 'include'`) and never falls back to mock data.
 */
export const apiClient = {
  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const normalizedPath = path.startsWith('/') ? path : `/${path}`
    const baseUrl = getApiBaseUrl()
    const url = `${baseUrl}${normalizedPath}`

    const headers: Record<string, string> = {
      Accept: 'application/json',
      'X-Requested-With': 'SmartRetail-SPA',
      ...options.headers,
    }
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json'
    }

    let response: Response
    try {
      response = await fetch(url, {
        method: options.method ?? 'GET',
        headers,
        credentials: 'include',
        body: options.formData
          ? options.formData
          : options.body !== undefined
            ? JSON.stringify(options.body)
            : undefined,
        signal: options.signal,
      })
    } catch {
      throw new ApiClientError(0, {
        detail: `Cannot reach SmartRetail API at ${baseUrl}. Ensure the backend server is running.`,
        code: 'NETWORK_ERROR',
      })
    }

    if (!response.ok) {
      const errorPayload = await parseErrorResponse(response)
      if (response.status === 401 && normalizedPath !== '/api/auth/login') {
        unauthorizedHandler?.()
      }
      throw new ApiClientError(response.status, errorPayload)
    }

    if (response.status === 204) {
      return undefined as T
    }
    return (await response.json()) as T
  },

  get<T>(path: string, signal?: AbortSignal): Promise<T> {
    return this.request<T>(path, { method: 'GET', signal })
  },

  post<T>(path: string, body?: unknown, headers?: Record<string, string>): Promise<T> {
    return this.request<T>(path, { method: 'POST', body, headers })
  },

  postFormData<T>(path: string, formData: FormData): Promise<T> {
    return this.request<T>(path, { method: 'POST', formData })
  },

  patch<T>(path: string, body?: unknown): Promise<T> {
    return this.request<T>(path, { method: 'PATCH', body })
  },

  put<T>(path: string, body?: unknown): Promise<T> {
    return this.request<T>(path, { method: 'PUT', body })
  },

  delete<T = void>(path: string): Promise<T> {
    return this.request<T>(path, { method: 'DELETE' })
  },

  async downloadFile(path: string, fallbackFilename: string): Promise<void> {
    const normalizedPath = path.startsWith('/') ? path : `/${path}`
    const baseUrl = getApiBaseUrl()
    const url = `${baseUrl}${normalizedPath}`
    const response = await fetch(url, {
      method: 'GET',
      credentials: 'include',
      headers: { 'X-Requested-With': 'SmartRetail-SPA' },
    })
    if (!response.ok) {
      const errorPayload = await parseErrorResponse(response)
      if (response.status === 401) unauthorizedHandler?.()
      throw new ApiClientError(response.status, errorPayload)
    }
    const blob = await response.blob()
    const disposition = response.headers.get('content-disposition') ?? ''
    const match = disposition.match(/filename="?([^";]+)"?/i)
    const filename = match?.[1] || fallbackFilename
    const objectUrl = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(objectUrl)
  },
}
