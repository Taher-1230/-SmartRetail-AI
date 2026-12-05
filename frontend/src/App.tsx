import { lazy, type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import { DesktopGate } from '@/components/desktop/DesktopGate'
import { ToastProvider } from '@/components/shared/ToastProvider'
import { AppProvider } from '@/context/AppContext'
import { useApp } from '@/hooks/useApp'
import { AppLayout } from '@/layouts/AppLayout'
import { BackupsPage } from '@/pages/BackupsPage'
import { CashRegisterPage } from '@/pages/CashRegisterPage'
import { CustomersPage } from '@/pages/CustomersPage'
import { ExpensesPage } from '@/pages/ExpensesPage'
import { FinancialReportsPage } from '@/pages/FinancialReportsPage'
import { InventoryPage } from '@/pages/InventoryPage'
import { LoginPage } from '@/pages/LoginPage'
import { OrdersPage } from '@/pages/OrdersPage'
import { ProductsPage } from '@/pages/ProductsPage'
import { PurchasesPage } from '@/pages/PurchasesPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { SupplierAccountPage } from '@/pages/SupplierAccountPage'
import { SuppliersPage } from '@/pages/SuppliersPage'
import { UdhaarPage } from '@/pages/UdhaarPage'

const BusinessInsightsPage = lazy(() => import('@/pages/BusinessInsightsPage').then((module) => ({ default: module.BusinessInsightsPage })))
const OverviewPage = lazy(() => import('@/pages/OverviewPage').then((module) => ({ default: module.OverviewPage })))
const PointOfSalePage = lazy(() => import('@/pages/PointOfSalePage').then((module) => ({ default: module.PointOfSalePage })))
const TransactionsPage = lazy(() => import('@/pages/TransactionsPage').then((module) => ({ default: module.TransactionsPage })))

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, isBootstrapping } = useApp()

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] text-slate-600">
        <div className="flex items-center gap-2.5 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-[#059669]" />
          Verifying active session...
        </div>
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

export function App() {
  return (
    <ToastProvider>
      <DesktopGate>
        <AppProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                <Route path="/" element={<OverviewPage />} />
                <Route path="/pos" element={<PointOfSalePage />} />
                <Route path="/products" element={<ProductsPage />} />
                <Route path="/inventory" element={<InventoryPage />} />
                <Route path="/suppliers" element={<SuppliersPage />} />
                <Route path="/suppliers/:supplierId/account" element={<SupplierAccountPage />} />
                <Route path="/customers" element={<CustomersPage />} />
                <Route path="/udhaar" element={<UdhaarPage />} />
                <Route path="/expenses" element={<ExpensesPage />} />
                <Route path="/cash-register" element={<CashRegisterPage />} />
                <Route path="/financial-reports" element={<FinancialReportsPage />} />
                <Route path="/purchases" element={<PurchasesPage />} />
                <Route path="/transactions" element={<TransactionsPage key="sales" />} />
                <Route path="/returns" element={<TransactionsPage key="returns" initialTab="returns" />} />
                <Route path="/orders" element={<OrdersPage />} />
                <Route path="/business-insights" element={<BusinessInsightsPage />} />
                <Route
                  path="/ai-intelligence"
                  element={<Navigate to="/business-insights" replace />}
                />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/backups" element={<BackupsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AppProvider>
      </DesktopGate>
    </ToastProvider>
  )
}

export default App
