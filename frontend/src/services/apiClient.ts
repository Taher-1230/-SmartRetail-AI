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
  token?: string
  signal?: AbortSignal
}

/**
 * Shared HTTP client reserved for Day 2 FastAPI integration.
 * Day 1 operates in mock mode (`envConfig.dataMode === 'mock'`) without making network calls.
 */
export const apiClient = {
  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const normalizedPath = path.startsWith('/') ? path : `/${path}`
    const url = `${envConfig.apiBaseUrl}${normalizedPath}`

    const headers: Record<string, string> = {
      Accept: 'application/json',
    }
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json'
    }
    if (options.token) {
      headers.Authorization = `Bearer ${options.token}`
    }

    const response = await fetch(url, {
      method: options.method ?? 'GET',
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    })

    if (!response.ok) {
      let errorPayload: ApiErrorResponse = {
        detail: `Request failed with status ${response.status}`,
        code: 'HTTP_ERROR',
      }
      try {
        errorPayload = (await response.json()) as ApiErrorResponse
      } catch {
        // Fallback to generic HTTP_ERROR when response body is non-JSON
      }
      throw new ApiClientError(response.status, errorPayload)
    }

    if (response.status === 204) {
      return undefined as T
    }
    return (await response.json()) as T
  },

  get<T>(path: string, token?: string, signal?: AbortSignal): Promise<T> {
    return this.request<T>(path, { method: 'GET', token, signal })
  },

  post<T>(path: string, body: unknown, token?: string): Promise<T> {
    return this.request<T>(path, { method: 'POST', body, token })
  },

  patch<T>(path: string, body: unknown, token?: string): Promise<T> {
    return this.request<T>(path, { method: 'PATCH', body, token })
  },

  put<T>(path: string, body: unknown, token?: string): Promise<T> {
    return this.request<T>(path, { method: 'PUT', body, token })
  },

  delete<T>(path: string, token?: string): Promise<T> {
    return this.request<T>(path, { method: 'DELETE', token })
  },
}
