import { apiClient } from '@/services/apiClient'
import type { PaymentMethod } from '@/types'

export type CashMovementKind = 'DEPOSIT' | 'WITHDRAWAL' | 'OWNER_CONTRIBUTION' | 'OWNER_WITHDRAWAL' | 'CORRECTION_IN' | 'CORRECTION_OUT'
export const movementLabels: Record<CashMovementKind, string> = {
  DEPOSIT: 'Deposit into till', WITHDRAWAL: 'Withdrawal from till',
  OWNER_CONTRIBUTION: 'Owner contribution', OWNER_WITHDRAWAL: 'Owner withdrawal',
  CORRECTION_IN: 'Correction adds cash', CORRECTION_OUT: 'Correction removes cash',
}
export interface CashMovement {
  id: string
  eventType: string
  effectiveDate: string
  amount: string
  direction: 'IN' | 'OUT'
  note: string
  adjustsSessionId: string | null
}
export interface CashSession {
  id: string
  businessDate: string
  openedAt: string
  openedByName: string
  openingBalance: string
  expectedCash: string
  closedAt: string | null
  closedByName: string | null
  actualCash: string | null
  variance: string | null
  closingNote: string
  movements: CashMovement[]
}
export interface RegisterOverview {
  enabled: boolean
  active: CashSession | null
  history: CashSession[]
}
export interface ExpenseCategory { id: string; name: string }
export interface ExpenseInput {
  categoryId: string
  kind: 'OPERATING' | 'CAPITAL'
  amount: string
  method: PaymentMethod
  effectiveDate: string
  payee: string
  description: string
}
export interface Expense extends ExpenseInput {
  id: string
  reference: string
  category: ExpenseCategory
  reversesId: string | null
}
export interface FinancialReport {
  start: string
  end: string
  revenue: string
  costOfGoodsSold: string
  grossProfit: string
  operatingExpenses: string
  estimatedOperatingProfit: string
  capitalExpenses: string
  salesTax: string
  purchaseTax: string
  receivables: string
  payables: string
  refundPayable: string
  customerAdvances: string
  inventoryUnits: number
  inventoryValuation: string
  cashTrackingEnabled: boolean
  expectedPhysicalCash: string | null
  journalDebits: string
  journalCredits: string
  historicalSalesCount: number
  unreconciledPurchases: number
  tenders: Array<{ method: PaymentMethod; received: string; paid: string }>
  expenseCategories: Array<{ name: string; amount: string }>
  receivableAging: Record<string, string>
  payableAging: Record<string, string>
  salesSegments: Array<{ customerType: string; revenue: string }>
  upcomingDeliveries: Array<{ id: string; reference: string; deliveryDate: string; status: string; customer: string }>
}
export type DateFilters = { start?: string; end?: string; categoryId?: string }

function query(filters: DateFilters): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) if (value) params.set(name, value)
  return params.size ? '?' + params.toString() : ''
}

export const operationsService = {
  register: (filters: DateFilters, signal?: AbortSignal) => apiClient.get<RegisterOverview>('/api/cash-register' + query(filters), signal),
  setCashTracking: (cashTrackingEnabled: boolean) => apiClient.put('/api/finance/settings', { cashTrackingEnabled }),
  openRegister: (openingBalance: string, key: string) =>
    apiClient.post<CashSession>('/api/cash-register/open', { openingBalance }, { 'Idempotency-Key': key }),
  closeRegister: (sessionId: string, actualCash: string, note: string, key: string) =>
    apiClient.post<CashSession>('/api/cash-register/close', { sessionId, actualCash, note }, { 'Idempotency-Key': key }),
  recordMovement: (kind: CashMovementKind, amount: string, note: string, adjustsSessionId: string | undefined, key: string) =>
    apiClient.post<CashMovement>('/api/cash-register/movements', { kind, amount, note, adjustsSessionId }, { 'Idempotency-Key': key }),
  expenses: (filters: DateFilters, signal?: AbortSignal) =>
    apiClient.get<Expense[]>('/api/expenses' + query(filters), signal),
  categories: (signal?: AbortSignal) => apiClient.get<ExpenseCategory[]>('/api/expense-categories', signal),
  makeCategory: (name: string, key: string) =>
    apiClient.post<ExpenseCategory>('/api/expense-categories', { name }, { 'Idempotency-Key': key }),
  recordExpense: (input: ExpenseInput, key: string) =>
    apiClient.post<Expense>('/api/expenses', input, { 'Idempotency-Key': key }),
  reverseExpense: (id: string, reason: string, key: string) =>
    apiClient.post<Expense>('/api/expenses/' + id + '/reversals', { reason }, { 'Idempotency-Key': key }),
  report: (filters: DateFilters, signal?: AbortSignal) =>
    apiClient.get<FinancialReport>('/api/finance/report' + query(filters), signal),
}
