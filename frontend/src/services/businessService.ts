import { apiClient } from '@/services/apiClient'
import type { PaymentMethod, Purchase, PurchaseSettlement, SaleSettlement, TenderInput } from '@/types'

export const creditPolicies = {
  DISABLED: 'Credit disabled',
  UNLIMITED: 'Unlimited credit',
  FIXED_LIMIT: 'Fixed credit limit',
  ADMIN_APPROVAL: 'Administrator approval required',
} as const

export const tenderNames: Record<PaymentMethod, string> = {
  Cash: 'Cash', UPI: 'UPI', Card: 'Card', BankTransfer: 'Bank transfer',
}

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
  employeeCashRegister: boolean
  employeeExpenses: boolean
  employeeDiscountLimitPercent: string
  cashTrackingEnabled: boolean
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

export interface SupplierStatement {
  supplierId: string
  supplierName: string
  outstanding: string
  overdue: string
  unreconciled: number
  purchases: Purchase[]
  payments: RecordedPayment[]
}

export const purchaseSettlementLabels: Record<PurchaseSettlement['status'], string> = {
  DRAFT: 'Draft', UNKNOWN: 'Unreconciled', PAID: 'Paid', PARTIAL: 'Partially paid', UNPAID: 'Unpaid',
}

export interface RecordedPayment {
  id: string
  reference: string
  direction: 'IN' | 'OUT'
  method: PaymentMethod
  purpose: string
  amount: string
  recordedAt: string
  note: string
  allocations?: Array<{ purchaseId: string | null; amount: string }>
}

export type CollectionTarget = { saleId: string } | { reconciliationId: string }

export interface CustomerStatement {
  customer: Customer
  outstanding: string
  overdue: string
  salesTotal: string
  returnsTotal: string
  invoices: Array<{ id: string; reference: string; effectiveDate: string; total: string; settlement: SaleSettlement; overdue: boolean }>
  returns: Array<{ id: string; reference: string; effectiveDate: string; total: string }>
  openingBalances: Array<{ id: string; reference: string; effectiveDate: string; originalAmount: string; outstanding: string }>
  payments: RecordedPayment[]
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
  statement(customerId: string, start: string, end: string, signal?: AbortSignal) {
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    return apiClient.get<CustomerStatement>('/api/customers/' + customerId + '/statement?' + params, signal)
  },
  recordCollection(customerId: string, target: CollectionTarget, tender: TenderInput, note: string, key: string) {
    return apiClient.post<RecordedPayment>('/api/customers/' + customerId + '/collections', { ...target, tender, note }, { 'Idempotency-Key': key })
  },
  recordRefund(returnId: string, tender: TenderInput, note: string, key: string) {
    return apiClient.post<RecordedPayment>('/api/returns/' + returnId + '/refunds', { tender, note }, { 'Idempotency-Key': key })
  },
  supplierStatement(supplierId: string, signal?: AbortSignal) {
    return apiClient.get<SupplierStatement>('/api/suppliers/' + supplierId + '/statement', signal)
  },
  recordSupplierPayment(supplierId: string, purchaseId: string, tender: TenderInput, note: string, key: string) {
    return apiClient.post<RecordedPayment>('/api/suppliers/' + supplierId + '/payments',
      { tender, allocations: [{ purchaseId, amount: tender.amount }], note }, { 'Idempotency-Key': key })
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
