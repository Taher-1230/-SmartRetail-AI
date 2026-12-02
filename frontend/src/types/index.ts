export const PRODUCT_CATEGORIES = [
  'Travelling Bags',
  'Handbags',
  "Men's Accessories",
  'Wedding Merchandise',
  'Decorative Products',
  'Festive & Gift Combos',
] as const

export type ProductCategory = (typeof PRODUCT_CATEGORIES)[number]

export type StockStatus = 'in_stock' | 'low_stock' | 'out_of_stock'

export type PaymentMethod = 'Cash' | 'UPI' | 'Card'

export type DateRangePreset = '7d' | '30d' | '90d' | 'all'

export type UserRole = 'Store Owner' | 'Store Manager' | 'POS Cashier'

export interface User {
  id: string
  name: string
  email: string
  role: UserRole
  storeId?: string
  isDemo?: boolean
}

export type DemoUser = User

export interface Product {
  id: string
  name: string
  sku: string
  barcode: string
  category: ProductCategory
  brand: string
  colour: string
  size: string
  purchasePrice: number
  sellingPrice: number
  stockQuantity: number
  reorderThreshold: number
  createdAt: string
  updatedAt: string
}

export type ProductInput = Omit<Product, 'id' | 'createdAt' | 'updatedAt'>

export interface InventoryAdjustment {
  id: string
  productId: string
  productName: string
  sku: string
  previousQuantity: number
  quantityChange: number
  newQuantity: number
  reason: string
  adjustedBy: string
  createdAt: string
}

export type StockAdjustment = InventoryAdjustment

export interface TransactionItem {
  productId: string
  productName: string
  sku: string
  category: ProductCategory
  quantity: number
  unitPrice: number
  unitCost: number
  discountAmount: number
  lineTotal: number
}

export interface Transaction {
  id: string
  invoiceNumber: string
  createdAt: string
  customerName: string
  customerPhone?: string
  paymentMethod: PaymentMethod
  items: TransactionItem[]
  subtotal: number
  discountTotal: number
  taxAmount: number
  totalAmount: number
  grossProfit: number
  cashierName: string
}

export interface DashboardMetrics {
  totalRevenue: number
  grossProfit: number
  profitMarginPercent: number
  totalTransactions: number
  averageOrderValue: number
  lowStockCount: number
  outOfStockCount: number
}

export interface StoreSettings {
  storeName: string
  ownerName: string
  gstin: string
  address: string
  city: string
  phone: string
  email: string
  defaultReorderThreshold: number
  gstRatePercent: number
}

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
  category: ProductCategory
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
  antecedentCategory: ProductCategory
  consequentName: string
  consequentCategory: ProductCategory
  support: number
  confidence: number
  lift: number
  coOccurrences: number
}

export interface AppDataState {
  products: Product[]
  transactions: Transaction[]
  stockAdjustments: InventoryAdjustment[]
  settings: StoreSettings
  version: number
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
