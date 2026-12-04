import { apiClient } from '@/services/apiClient'

export const creditPolicies = {
  DISABLED: 'Credit disabled',
  UNLIMITED: 'Unlimited credit',
  FIXED_LIMIT: 'Fixed credit limit',
  ADMIN_APPROVAL: 'Administrator approval required',
} as const

export type CreditPolicy = keyof typeof creditPolicies
export type CustomerType = 'RETAIL' | 'WHOLESALE'
export interface CustomerProfile {
  name: string
  phone: string
  alternatePhone: string | null
  email: string | null
  address: string
  gstin: string | null
  notes: string
  customerType: CustomerType
}

export interface Customer extends CustomerProfile {
  id: string
  reference: string
  creditPolicy: CreditPolicy | null
  creditLimit: string | null
  isActive: boolean
  duplicatePhone: boolean
  createdAt: string
  updatedAt: string
}

export interface CreditSettings {
  defaultCreditPolicy: CreditPolicy
  defaultCreditLimit: string | null
  warnDuplicatePhone: boolean
  employeeCreditSales: boolean
  employeeCollections: boolean
}

type CreditOverride = { creditPolicy?: CreditPolicy; creditLimit?: string | null }
export type ReconciliationTarget = { customerId: string } | { purchaseId: string }
export type ReconciliationStatus = 'OPENING' | 'PAID' | 'PARTIAL' | 'UNPAID' | 'REVERSED'
export type ReconciliationInput = ReconciliationTarget & {
  status: ReconciliationStatus
  outstanding: string
  sourceReference: string
  reason: string
  effectiveDate: string
}
export type Reconciliation = ReconciliationInput & {
  id: string
  revision: number
  recordedAt: string
  recordedById: string
  supersedesId: string | null
}

export const businessService = {
  customers(q = '', includeInactive = false, limit = 40, offset = 0, signal?: AbortSignal) {
    const params = new URLSearchParams({ q, includeInactive: String(includeInactive), limit: String(limit), offset: String(offset) })
    return apiClient.get<Customer[]>('/api/customers?' + params, signal)
  },
  createCustomer(profile: CustomerProfile & CreditOverride) {
    return apiClient.post<Customer>('/api/customers', profile)
  },
  updateCustomer(id: string, profile: CustomerProfile & CreditOverride & { isActive: boolean }) {
    return apiClient.put<Customer>('/api/customers/' + id, profile)
  },
  creditSettings() {
    return apiClient.get<CreditSettings>('/api/finance/settings')
  },
  saveCreditSettings(settings: CreditSettings) {
    return apiClient.put<CreditSettings>('/api/finance/settings', settings)
  },
  reconciliation(target: ReconciliationTarget, signal?: AbortSignal) {
    return apiClient.get<Reconciliation[]>('/api/finance/reconciliation?' + new URLSearchParams(target), signal)
  },
  recordReconciliation(body: ReconciliationInput, key: string) {
    return apiClient.post<Reconciliation>('/api/finance/reconciliation', body, { 'Idempotency-Key': key })
  },
}
