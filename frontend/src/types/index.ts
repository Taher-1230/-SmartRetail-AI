export const PRODUCT_CATEGORIES = [
  'Travelling Bags',
  'Handbags',
  "Men's Accessories",
  'Wedding Merchandise',
  'Decorative Products',
  'Festive & Gift Combos',
] as const

export type ProductCategory = string

export type StockStatus = 'in_stock' | 'low_stock' | 'out_of_stock'

export type PaymentMethod = 'Cash' | 'UPI' | 'Card' | 'BankTransfer'
export type SalePaymentMethod = PaymentMethod | 'Split' | 'Credit'
export type RefundMethod = PaymentMethod | 'Split' | 'Receivable' | 'Pending'

export interface TenderInput {
  method: PaymentMethod
  amount: string
  cashTendered?: string
}

export interface SaleSettlement {
  status: 'HISTORICAL' | 'PAID' | 'PARTIAL' | 'UNPAID'
  received: string | null
  outstanding: string | null
  receivableReduction: string | null
  dueDate: string | null
}

export type DateRangePreset = '7d' | '30d' | '90d' | 'all'

export type UserRole = 'admin' | 'employee'

export type BarcodeSource = 'INTERNAL' | 'MANUFACTURER'

export type TaxPricingMode = 'EXCLUSIVE' | 'INCLUSIVE'

export type TaxSupplyType = 'INTRA_STATE' | 'INTER_STATE'

export type DiscountMode = 'AMOUNT' | 'PERCENT'

export type PrinterFormat = 'A4' | '80MM' | '58MM'

export type BarcodeLabelSize = '40x25' | '50x25' | 'A4'

export type BillType = 'TAX_INVOICE' | 'RETAIL_BILL' | 'LEGACY_DEMO'

export interface User {
  id: string
  name: string
  email: string
  role: UserRole
  isActive: boolean
  isDemo?: boolean
  createdAt?: string
}

export type DemoUser = User

export interface CategoryRecord {
  id: string
  name: string
  description: string | null
  createdAt: string
}

export interface Product {
  id: string
  name: string
  sku: string
  barcode: string
  barcodeSource: BarcodeSource
  categoryId: string
  category: string
  brand: string
  colour: string
  size: string
  hsnCode?: string | null
  taxRate: number
  taxModeOverride?: TaxPricingMode | null
  imageUrl?: string | null
  purchasePrice: number
  sellingPrice: number
  stockQuantity: number
  availableToSell?: number | null
  reorderThreshold: number
  isActive: boolean
  isDemo?: boolean
  createdAt: string
  updatedAt: string
}

export interface ProductInput {
  name: string
  sku: string
  barcode: string
  barcodeSource?: BarcodeSource
  categoryId: string
  brand: string
  colour: string
  size: string
  hsnCode?: string | null
  taxRate?: number
  taxModeOverride?: TaxPricingMode | null
  imageUrl?: string | null
  purchasePrice: number
  sellingPrice: number
  stockQuantity: number
  reorderThreshold: number
}

export interface ProductUpdateInput {
  name?: string
  sku?: string
  barcode?: string
  barcodeSource?: BarcodeSource
  categoryId?: string
  brand?: string
  colour?: string
  size?: string
  hsnCode?: string | null
  taxRate?: number
  taxModeOverride?: TaxPricingMode | null
  imageUrl?: string | null
  purchasePrice?: number
  sellingPrice?: number
  reorderThreshold?: number
  isActive?: boolean
}

export interface InventoryAdjustment {
  id: string
  productId: string
  productName: string
  sku: string
  actorId?: string
  adjustedBy: string
  saleId?: string | null
  purchaseId?: string | null
  returnId?: string | null
  movementType:
    | 'RESTOCK'
    | 'ADJUSTMENT'
    | 'SALE'
    | 'INITIAL_SEED'
    | 'PURCHASE'
    | 'RETURN_RESTOCK'
    | 'RETURN_DAMAGED'
  previousQuantity: number
  quantityChange: number
  newQuantity: number
  reason: string
  isDemo?: boolean
  createdAt: string
}

export type StockAdjustment = InventoryAdjustment

export interface InventorySummary {
  totalUnits: number
  costValue: number
  retailValue: number
  lowStockCount: number
  outOfStockCount: number
  healthyStockCount: number
}

export interface TransactionItem {
  id?: string
  productId: string
  productName: string
  sku: string
  barcode?: string | null
  category: string
  hsnCode?: string | null
  quantity: number
  unitPrice: number
  unitCost: number
  discountAmount: number
  extraDiscountAllocated?: number
  taxRate?: number | null
  taxMode?: string | null
  taxableValue?: number | null
  taxAmount?: number
  cgstAmount?: number
  sgstAmount?: number
  igstAmount?: number
  lineTotal: number
}

export interface Transaction {
  id: string
  invoiceNumber: string
  createdAt: string
  customerName: string
  customerPhone?: string | null
  customerId?: string | null
  customerReferenceSnapshot?: string | null
  customerAddressSnapshot?: string | null
  customerGstinSnapshot?: string | null
  customerTypeSnapshot?: string | null
  settlement?: SaleSettlement | null
  initialPayments?: TenderInput[]
  advanceApplied?: string | null
  paymentMethod: SalePaymentMethod
  billType: BillType
  discountMode?: DiscountMode
  extraDiscountInput?: number
  items: TransactionItem[]
  subtotal: number
  discountTotal: number
  taxableAmount?: number | null
  taxAmount: number
  cgstAmount?: number
  sgstAmount?: number
  igstAmount?: number
  taxSupplyType?: TaxSupplyType
  taxPricingModeSnapshot?: string
  totalAmount: number
  grossProfit: number
  cashReceived?: number | null
  changeReturned?: number | null
  storeNameSnapshot?: string | null
  storeOwnerSnapshot?: string | null
  storeAddressSnapshot?: string | null
  storeCitySnapshot?: string | null
  storePhoneSnapshot?: string | null
  storeEmailSnapshot?: string | null
  storeGstinSnapshot?: string | null
  storeGstRegisteredSnapshot?: boolean | null
  invoiceFooterSnapshot?: string | null
  returnPolicySnapshot?: string | null
  storeLogoSnapshot?: string | null
  currencySymbolSnapshot?: string | null
  cashierName: string
  isDemo?: boolean
}

export interface DashboardMetrics {
  totalRevenue: number
  taxCollected?: number
  grossProfit: number
  profitMarginPercent: number
  totalTransactions: number
  averageOrderValue: number
  lowStockCount: number
  outOfStockCount: number
  profitNote?: string
}

export interface StoreSettings {
  id?: string
  storeName: string
  ownerName: string
  logoDataUrl?: string | null
  address: string
  cityStatePin: string
  stateName?: string
  phone: string
  email: string
  isGstRegistered: boolean
  gstin?: string | null
  storeStateCode: string
  invoicePrefix: string
  currencyCode: string
  currencySymbol: string
  taxPricingMode: TaxPricingMode
  defaultTaxRate: number
  defaultPrinterFormat: PrinterFormat
  defaultBarcodeSize?: BarcodeLabelSize
  defaultReorderThreshold: number
  invoiceFooter: string
  returnPolicy: string
  setupCompleted?: boolean
  setupMode?: 'PRODUCTION' | 'DEMO'
  autoBackupEnabled?: boolean
  backupRetentionCount?: number
  customBackupDir?: string | null
  lastBackupAt?: string | null
  dbInstanceId?: string
  updatedAt?: string
}

export interface RecoverableBackupSummary {
  backupId: string
  filename: string
  filePath: string
  createdAt: string
  triggerType: string
  environment: 'production' | 'demo'
  schemaVersion: string | null
  sha256: string
  sizeBytes: number
  checksumValid: boolean
}

export interface SystemStatus {
  mode: 'desktop' | 'web'
  activeEnvironment: 'production' | 'demo'
  databaseDialect: string
  databaseStatus: 'ready' | 'needs_setup' | 'recovery_required' | 'unconfigured' | 'maintenance'
  setupCompleted: boolean
  hasAdmin: boolean
  schemaVersion?: string | null
  dbPath?: string | null
  errorCode?: string | null
  message?: string | null
  recoveryEnabled: boolean
  recoverableBackups: RecoverableBackupSummary[]
}

export interface SetupCompleteInput {
  setupMode: 'PRODUCTION' | 'DEMO'
  storeName: string
  ownerName: string
  address: string
  cityStatePin: string
  stateName: string
  phone: string
  email: string
  logoDataUrl?: string | null
  isGstRegistered: boolean
  gstin?: string | null
  storeStateCode: string
  invoicePrefix: string
  defaultPrinterFormat: PrinterFormat
  defaultBarcodeSize: BarcodeLabelSize
  invoiceFooter: string
  returnPolicy: string
  autoBackupEnabled: boolean
  backupRetentionCount: number
  customBackupDir?: string | null
  adminName: string
  adminEmail: string
  adminPassword: string
  confirmPassword: string
}

export interface SetupCompleteResponse {
  storeSettings: StoreSettings
  adminUser: User
  recoveryCode: string
  warning: string
}

export interface BackupRecord {
  backupId: string
  filename: string
  filePath: string
  externalCopyPath?: string | null
  createdAt: string
  triggerType: string
  environment: 'production' | 'demo'
  schemaVersion: string | null
  dbInstanceId?: string | null
  sha256: string
  sizeBytes: number
  recordCounts: Record<string, number>
  checksumValid: boolean
}

export interface BackupVerifyResult {
  valid: boolean
  environment?: string | null
  schemaVersion?: string | null
  dbInstanceId?: string | null
  sameDatabaseInstance: boolean
  sha256: string
  recordCounts: Record<string, number>
  errors: string[]
}

export interface BackupListResponse {
  items: BackupRecord[]
  lastBackupAt?: string | null
  autoBackupEnabled: boolean
  backupRetentionCount: number
  customBackupDir?: string | null
}

export type StoreSettingsUpdate = Omit<StoreSettings, 'id' | 'currencyCode' | 'currencySymbol' | 'updatedAt'>

export interface CartItem {
  product: Product
  quantity: number
  discountPercent: number
}

export interface ForecastPoint {
  date: string
  label: string
  historicalSales: number | null
  predictedSales: number | null
  lowerBound: number | null
  upperBound: number | null
}

export interface ModelMetric {
  name: string
  value: string
  benchmark: string
  description: string
}

export interface Forecast {
  horizonDays: 7 | 30
  generatedAt: string
  isSimulated: boolean
  modelName: string
  projectedRevenue: number
  points: ForecastPoint[]
  metrics: ModelMetric[]
}

export interface RestockRecommendation {
  productId: string
  productName: string
  sku: string
  category: string
  currentStock: number
  reorderThreshold: number
  avgDailySales: number
  daysUntilStockout: number
  suggestedReorderQty: number
  estimatedCost: number
  urgency: 'Critical' | 'High' | 'Moderate'
}

export interface MarketBasketPair {
  id: string
  antecedentName: string
  antecedentCategory: string
  consequentName: string
  consequentCategory: string
  support: number
  confidence: number
  lift: number
  coOccurrences: number
}

export interface ApiFieldError {
  field: string
  message: string
}

export interface ApiErrorResponse {
  detail: string
  code: string
  fieldErrors?: ApiFieldError[]
}

export interface Supplier {
  id: string
  name: string
  contactPerson: string
  phone: string
  email: string | null
  address: string
  gstin: string | null
  isActive: boolean
  purchaseCount: number
  createdAt: string
  updatedAt: string
}

export interface SupplierInput {
  name: string
  contactPerson?: string
  phone?: string
  email?: string | null
  address?: string
  gstin?: string | null
}

export interface PurchaseItem {
  id: string
  productId: string
  productName: string
  sku: string
  quantityReceived: number
  unitPurchaseCost: number
  taxRate: number
  taxAmount: number
  lineTotal: number
}

export interface Purchase {
  id: string
  purchaseRef: string
  supplierId: string
  supplierName: string
  supplierInvoiceNumber: string
  purchaseDate: string
  status: 'DRAFT' | 'CONFIRMED'
  settlement?: PurchaseSettlement
  subtotal: number
  taxAmount: number
  totalAmount: number
  notes: string
  createdByName: string
  confirmedByName?: string | null
  confirmedAt?: string | null
  createdAt: string
  items: PurchaseItem[]
}

export interface PurchaseSettlement {
  status: 'DRAFT' | 'UNKNOWN' | 'PAID' | 'PARTIAL' | 'UNPAID'
  outstanding: string | null
  paid: string | null
  dueDate: string | null
  historicalStatus: string | null
}

export interface PurchaseCreateInput {
  supplierId: string
  supplierInvoiceNumber?: string
  purchaseDate: string
  notes?: string
  confirmImmediately?: boolean
  paymentDueDate?: string
  payments?: TenderInput[]
  items: Array<{
    productId: string
    quantityReceived: number
    unitPurchaseCost: number
    taxRate: number
  }>
}

export type ReturnCondition = 'RESELLABLE' | 'DAMAGED'

export interface ReturnableSaleItem {
  saleItemId: string
  productId: string
  productName: string
  sku: string
  originalQuantity: number
  alreadyReturnedQuantity: number
  remainingReturnableQuantity: number
  unitPrice: number
  lineTotal: number
}

export interface ReturnableSaleLookup {
  saleId: string
  invoiceNumber: string
  customerName: string
  paymentMethod: SalePaymentMethod
  settlement?: SaleSettlement | null
  totalAmount: number
  createdAt: string
  items: ReturnableSaleItem[]
}

export interface ReturnItem {
  id: string
  saleItemId: string
  productId: string
  productName: string
  sku: string
  quantity: number
  condition: ReturnCondition
  netRefundAmount: number
  taxRefundAmount: number
  lineRefundTotal: number
}

export interface SalesReturn {
  id: string
  returnNumber: string
  saleId: string
  invoiceNumber: string
  processedByName: string
  refundMethod: RefundMethod
  receivableReduction?: string | null
  refundedAmount?: string | null
  refundOutstanding?: string | null
  reason: string
  subtotalRefund: number
  taxRefund: number
  totalRefund: number
  profitReversal?: number | null
  createdAt: string
  items: ReturnItem[]
}

export interface SalesReturnCreateInput {
  saleId: string
  refundMethod?: PaymentMethod
  refundPayments?: TenderInput[]
  reason: string
  idempotencyKey?: string
  items: Array<{
    saleItemId: string
    quantity: number
    condition: ReturnCondition
  }>
}

export interface ImportRowPreview {
  rowNumber: number
  sku: string
  name: string
  barcode: string
  barcodeSource: BarcodeSource
  category: string
  brand: string
  colour: string
  size: string
  hsnCode?: string | null
  taxRate: number
  purchasePrice: number
  sellingPrice: number
  stockQuantity: number
  reorderThreshold: number
  valid: boolean
  errors: string[]
}

export interface ImportPreviewResponse {
  totalRows: number
  validCount: number
  invalidCount: number
  rows: ImportRowPreview[]
}
