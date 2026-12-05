import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, FolderPlus, ImagePlus, Loader2, Printer, RefreshCw, Save, Trash2, UserPlus, Users } from 'lucide-react'
import { z } from 'zod'
import { SettingsBackupCard } from '@/components/settings/SettingsBackupCard'
import { SettingsSecurityCard } from '@/components/settings/SettingsSecurityCard'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import {
  desktopBridge,
  type DesktopPrinterInfo,
  type DesktopRuntimeInfo,
} from '@/runtime/desktopBridge'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'
import { ApiClientError } from '@/services/apiClient'
import { userService } from '@/services/userService'
import type { StoreSettingsUpdate, User, UserRole } from '@/types'

const GSTIN_REGEX = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/

const settingsSchema = z
  .object({
    storeName: z.string().trim().min(2, 'Store name must be at least 2 characters'),
    ownerName: z.string().trim().max(120),
    logoDataUrl: z.string().nullable().optional(),
    address: z.string().trim().max(300),
    cityStatePin: z.string().trim().max(150),
    phone: z.string().trim().max(40),
    email: z
      .string()
      .trim()
      .refine((v) => v === '' || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v), 'Enter a valid email'),
    isGstRegistered: z.boolean(),
    gstin: z.string().trim().max(20).optional().nullable(),
    storeStateCode: z.string().trim().max(4),
    invoicePrefix: z
      .string()
      .trim()
      .regex(/^[A-Za-z0-9]{2,10}$/, 'Invoice prefix must be 2–10 alphanumeric characters'),
    taxPricingMode: z.enum(['EXCLUSIVE', 'INCLUSIVE']),
    defaultTaxRate: z.coerce.number().min(0).max(28),
    defaultPrinterFormat: z.enum(['A4', '80MM', '58MM']),
    defaultReorderThreshold: z.coerce.number().int().min(0).max(1000),
    invoiceFooter: z.string().trim().max(300),
    returnPolicy: z.string().trim().max(500),
  })
  .refine(
    (data) => {
      const cleaned = (data.gstin ?? '').trim().toUpperCase()
      if (data.isGstRegistered) return GSTIN_REGEX.test(cleaned)
      return cleaned === '' || GSTIN_REGEX.test(cleaned)
    },
    {
      message: 'Enter a valid 15-character GSTIN when GST registration is enabled.',
      path: ['gstin'],
    },
  )

type StoreFormValues = z.infer<typeof settingsSchema>

export function SettingsPage() {
  const { settings, user, categories, products, transactions, saveStoreSettings, addCategory } =
    useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'

  const [users, setUsers] = useState<User[]>([])
  const [loadingUsers, setLoadingUsers] = useState(() => isAdmin)
  const [newUserName, setNewUserName] = useState('')
  const [newUserEmail, setNewUserEmail] = useState('')
  const [newUserPassword, setNewUserPassword] = useState('')
  const [newUserRole, setNewUserRole] = useState<UserRole>('employee')
  const [creatingUser, setCreatingUser] = useState(false)
  const [userError, setUserError] = useState('')
  const [savingStore, setSavingStore] = useState(false)
  const [storeError, setStoreError] = useState('')

  const [newCatName, setNewCatName] = useState('')
  const [newCatDesc, setNewCatDesc] = useState('')
  const [creatingCat, setCreatingCat] = useState(false)
  const [catCreatedCount, setCatCreatedCount] = useState(0)

  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { isDesktop: desktopContextActive, activeEnvironment } = useDesktopEnvironment()
  const isDesktop = desktopContextActive || desktopBridge.isDesktop()
  const returnToProducts = searchParams.get('returnTo') === '/products'
  const focusCategories = searchParams.get('section') === 'categories'
  const categoriesCardRef = useRef<HTMLDivElement | null>(null)
  const catNameInputRef = useRef<HTMLInputElement | null>(null)
  const storeSourceBadge = isDesktop
    ? activeEnvironment === 'demo'
      ? 'Demo Mode SQLite'
      : 'Real Store SQLite'
    : 'PostgreSQL Persisted'
  const categorySourceLabel = isDesktop
    ? activeEnvironment === 'demo'
      ? 'Isolated Demo SQLite'
      : 'Local Real Store SQLite'
    : 'Live PostgreSQL'
  const [desktopInfo, setDesktopInfo] = useState<DesktopRuntimeInfo | null>(null)
  const [printers, setPrinters] = useState<DesktopPrinterInfo[]>([])
  const [receiptPrinter, setReceiptPrinter] = useState<string>('__system__')
  const [barcodePrinter, setBarcodePrinter] = useState<string>('__system__')
  const [savingPrinters, setSavingPrinters] = useState(false)

  const {
    register,
    control,
    handleSubmit,
    reset,
    setValue,
    formState: { errors },
  } = useForm<StoreFormValues>({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    resolver: zodResolver(settingsSchema) as any,
    defaultValues: {
      storeName: settings.storeName,
      ownerName: settings.ownerName,
      logoDataUrl: settings.logoDataUrl ?? null,
      address: settings.address,
      cityStatePin: settings.cityStatePin,
      phone: settings.phone,
      email: settings.email,
      isGstRegistered: settings.isGstRegistered,
      gstin: settings.gstin ?? '',
      storeStateCode: settings.storeStateCode,
      invoicePrefix: settings.invoicePrefix,
      taxPricingMode: settings.taxPricingMode,
      defaultTaxRate: settings.defaultTaxRate,
      defaultPrinterFormat: settings.defaultPrinterFormat,
      defaultReorderThreshold: settings.defaultReorderThreshold,
      invoiceFooter: settings.invoiceFooter,
      returnPolicy: settings.returnPolicy,
    },
  })

  useEffect(() => {
    reset({
      storeName: settings.storeName,
      ownerName: settings.ownerName,
      logoDataUrl: settings.logoDataUrl ?? null,
      address: settings.address,
      cityStatePin: settings.cityStatePin,
      phone: settings.phone,
      email: settings.email,
      isGstRegistered: settings.isGstRegistered,
      gstin: settings.gstin ?? '',
      storeStateCode: settings.storeStateCode,
      invoicePrefix: settings.invoicePrefix,
      taxPricingMode: settings.taxPricingMode,
      defaultTaxRate: settings.defaultTaxRate,
      defaultPrinterFormat: settings.defaultPrinterFormat,
      defaultReorderThreshold: settings.defaultReorderThreshold,
      invoiceFooter: settings.invoiceFooter,
      returnPolicy: settings.returnPolicy,
    })
  }, [settings, reset])

  const watchedLogo = useWatch({ control, name: 'logoDataUrl' })
  const watchedGstRegistered = useWatch({ control, name: 'isGstRegistered' })

  useEffect(() => {
    if (!focusCategories || !isAdmin) return
    categoriesCardRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'center' })
    catNameInputRef.current?.focus()
  }, [focusCategories, isAdmin])

  useEffect(() => {
    if (!isDesktop) return
    let active = true
    Promise.all([desktopBridge.getRuntimeInfo(), desktopBridge.listPrinters()])
      .then(([info, printerList]) => {
        if (!active) return
        if (info) {
          setDesktopInfo(info)
          setReceiptPrinter(info.preferences.defaultReceiptPrinter ?? '__system__')
          setBarcodePrinter(info.preferences.defaultBarcodePrinter ?? '__system__')
        }
        setPrinters(printerList)
      })
      .catch(() => {
        // Desktop diagnostics unavailable
      })
    return () => {
      active = false
    }
  }, [isDesktop])

  const handleRefreshPrinters = async () => {
    const list = await desktopBridge.listPrinters()
    setPrinters(list)
    showToast({ variant: 'success', title: `Detected ${list.length} Windows printer(s)` })
  }

  const handleSavePrinters = async () => {
    setSavingPrinters(true)
    try {
      await desktopBridge.updatePrinterPreferences({
        defaultReceiptPrinter: receiptPrinter === '__system__' ? null : receiptPrinter,
        defaultBarcodePrinter: barcodePrinter === '__system__' ? null : barcodePrinter,
      })
      showToast({
        variant: 'success',
        title: 'Desktop printer defaults saved',
        description: 'Silent printing remains disabled until physical printer verification.',
      })
    } finally {
      setSavingPrinters(false)
    }
  }

  useEffect(() => {
    if (!isAdmin) return
    let active = true
    userService
      .listUsers()
      .then((list) => {
        if (active) setUsers(list)
      })
      .catch(() => {
        // Handled cleanly
      })
      .finally(() => {
        if (active) setLoadingUsers(false)
      })
    return () => {
      active = false
    }
  }, [isAdmin])

  const handleLogoFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    setStoreError('')
    const file = e.target.files?.[0]
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      setStoreError('Logo must be PNG, JPEG, or WebP (SVG uploads are disabled).')
      return
    }
    if (file.size > 256 * 1024) {
      setStoreError('Logo file must not exceed 256 KB.')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setValue('logoDataUrl', reader.result)
      }
    }
    reader.readAsDataURL(file)
  }

  const onSaveStore = async (values: StoreFormValues) => {
    setStoreError('')
    setSavingStore(true)
    const payload: StoreSettingsUpdate = {
      storeName: values.storeName,
      ownerName: values.ownerName,
      logoDataUrl: values.logoDataUrl ?? null,
      address: values.address,
      cityStatePin: values.cityStatePin,
      phone: values.phone,
      email: values.email,
      isGstRegistered: values.isGstRegistered,
      gstin: values.gstin?.trim().toUpperCase() || null,
      storeStateCode: values.storeStateCode,
      invoicePrefix: values.invoicePrefix.toUpperCase(),
      taxPricingMode: values.taxPricingMode,
      defaultTaxRate: values.defaultTaxRate,
      defaultPrinterFormat: values.defaultPrinterFormat,
      defaultBarcodeSize: settings.defaultBarcodeSize ?? '40x25',
      defaultReorderThreshold: values.defaultReorderThreshold,
      invoiceFooter: values.invoiceFooter,
      returnPolicy: values.returnPolicy,
      stateName: settings.stateName ?? '',
      autoBackupEnabled: settings.autoBackupEnabled ?? true,
      backupRetentionCount: settings.backupRetentionCount ?? 14,
      customBackupDir: settings.customBackupDir ?? null,
    }
    const res = await saveStoreSettings(payload)
    setSavingStore(false)
    if (!res.ok) {
      setStoreError(res.error ?? 'Could not update store settings.')
      return
    }
    showToast({
      variant: 'success',
      title: 'Store configuration saved',
      description: 'Store profile, GST registration, and invoice defaults saved to the store database.',
    })
  }

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault()
    setUserError('')
    if (newUserName.trim().length < 2) {
      setUserError('Full name must be at least 2 characters.')
      return
    }
    if (newUserPassword.length < 8) {
      setUserError('Password must be at least 8 characters.')
      return
    }
    setCreatingUser(true)
    try {
      const created = await userService.createUser({
        name: newUserName.trim(),
        email: newUserEmail.trim().toLowerCase(),
        password: newUserPassword,
        role: newUserRole,
      })
      setUsers((prev) => [created, ...prev])
      setNewUserName('')
      setNewUserEmail('')
      setNewUserPassword('')
      setNewUserRole('employee')
      showToast({
        variant: 'success',
        title: 'User account created',
        description: `${created.name} (${created.role}) can now sign in.`,
      })
    } catch (err) {
      setUserError(
        err instanceof ApiClientError ? err.message : 'Unable to create user account.',
      )
    } finally {
      setCreatingUser(false)
    }
  }

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newCatName.trim()) return
    setCreatingCat(true)
    const res = await addCategory(newCatName.trim(), newCatDesc.trim() || undefined)
    setCreatingCat(false)
    if (!res.ok) {
      showToast({
        variant: 'error',
        title: 'Category creation failed',
        description: res.error ?? 'Could not add category.',
      })
      return
    }
    setNewCatName('')
    setNewCatDesc('')
    setCatCreatedCount((prev) => prev + 1)
    showToast({
      variant: 'success',
      title: 'Category added',
      description: `${res.data?.name} is ready for products.`,
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Store Settings & Administration"
        description={
          isDesktop
            ? `Configure ${activeEnvironment === 'demo' ? 'Demo Mode (local SQLite)' : 'Real Store (local SQLite)'} identity, GST registration, invoice defaults, categories, and staff accounts.`
            : 'Configure PostgreSQL-backed store identity, GST registration, invoice defaults, categories, and staff accounts.'
        }
        actions={
          <Badge variant="default">
            Role: {user?.role === 'admin' ? 'Administrator' : 'Employee (Read-Only Config)'}
          </Badge>
        }
      />

      {/* Store Profile & Tax Configuration */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Store Profile, Branding & Tax Configuration</CardTitle>
              <CardDescription>
                Applies to new invoices, receipts, and barcode labels. Historical invoices remain immutable snapshots.
              </CardDescription>
            </div>
            <Badge variant="secondary">{storeSourceBadge}</Badge>
          </div>
        </CardHeader>
        <CardContent>
          {!isAdmin && (
            <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Only store administrators can edit store configuration, tax registration, or invoice prefixes.
            </div>
          )}

          {storeError && (
            <div
              role="alert"
              className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
            >
              {storeError}
            </div>
          )}

          <form onSubmit={handleSubmit(onSaveStore)} className="space-y-5">
            {/* Logo upload */}
            <div className="flex flex-wrap items-center gap-4 rounded-md border border-slate-200 bg-slate-50 p-3">
              {watchedLogo ? (
                <img
                  src={watchedLogo}
                  alt="Store logo preview"
                  className="h-14 w-14 rounded border border-slate-200 bg-white object-contain p-1"
                />
              ) : (
                <div className="flex h-14 w-14 items-center justify-center rounded border border-dashed border-slate-300 bg-white text-[11px] text-slate-400">
                  No Logo
                </div>
              )}
              <div className="space-y-1">
                <Label htmlFor="store-logo-file">Store Logo (PNG, JPEG, or WebP, max 256 KB)</Label>
                <div className="flex flex-wrap items-center gap-2">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
                    <ImagePlus className="h-3.5 w-3.5 text-[#059669]" />
                    Upload Logo
                    <input
                      id="store-logo-file"
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      disabled={!isAdmin}
                      onChange={handleLogoFile}
                      className="sr-only"
                    />
                  </label>
                  {watchedLogo && isAdmin && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => setValue('logoDataUrl', null)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-red-600" />
                      Remove
                    </Button>
                  )}
                </div>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="storeName">Store Name</Label>
                <Input id="storeName" disabled={!isAdmin} {...register('storeName')} />
                {errors.storeName && (
                  <p className="text-xs text-red-600">{errors.storeName.message}</p>
                )}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="ownerName">Owner / Proprietor Name (Optional)</Label>
                <Input
                  id="ownerName"
                  disabled={!isAdmin}
                  placeholder="Leave blank if unverified"
                  {...register('ownerName')}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="phone">Phone Number</Label>
                <Input
                  id="phone"
                  disabled={!isAdmin}
                  placeholder="Shop contact number"
                  {...register('phone')}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="email">Business Email</Label>
                <Input
                  id="email"
                  disabled={!isAdmin}
                  placeholder="Optional business email"
                  {...register('email')}
                />
                {errors.email && <p className="text-xs text-red-600">{errors.email.message}</p>}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="address">Street / Shop Address</Label>
                <Input
                  id="address"
                  disabled={!isAdmin}
                  placeholder="Shop address"
                  {...register('address')}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="cityStatePin">City, State & PIN Code</Label>
                <Input
                  id="cityStatePin"
                  disabled={!isAdmin}
                  placeholder="City, State PIN"
                  {...register('cityStatePin')}
                />
              </div>
            </div>

            {/* GST Registration & Invoice Settings */}
            <div className="space-y-3 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5">
                <div>
                  <p className="text-xs font-semibold text-slate-900">GST Registration Status</p>
                  <p className="text-[11px] text-slate-500">
                    When disabled, POS generates Ordinary Retail Bills with ₹0.00 tax. Verify tax rules with your accountant before enabling.
                  </p>
                </div>
                <Controller
                  control={control}
                  name="isGstRegistered"
                  render={({ field }) => (
                    <Switch
                      aria-label="Enable GST registration"
                      checked={field.value}
                      onCheckedChange={field.onChange}
                      disabled={!isAdmin}
                    />
                  )}
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="gstin">
                    GSTIN {watchedGstRegistered ? '(Required)' : '(Optional)'}
                  </Label>
                  <Input
                    id="gstin"
                    disabled={!isAdmin}
                    className="font-mono uppercase"
                    placeholder="15-character GSTIN"
                    {...register('gstin')}
                  />
                  {errors.gstin && <p className="text-xs text-red-600">{errors.gstin.message}</p>}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="storeStateCode">State Code (2-digit)</Label>
                  <Input
                    id="storeStateCode"
                    disabled={!isAdmin}
                    className="font-mono"
                    placeholder="e.g., 27"
                    {...register('storeStateCode')}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="invoicePrefix">Invoice Prefix</Label>
                  <Input
                    id="invoicePrefix"
                    disabled={!isAdmin}
                    className="font-mono uppercase"
                    {...register('invoicePrefix')}
                  />
                  {errors.invoicePrefix && (
                    <p className="text-xs text-red-600">{errors.invoicePrefix.message}</p>
                  )}
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="taxPricingMode">Default Tax Pricing Mode</Label>
                  <Controller
                    control={control}
                    name="taxPricingMode"
                    render={({ field }) => (
                      <Select value={field.value} onValueChange={field.onChange} disabled={!isAdmin}>
                        <SelectTrigger id="taxPricingMode">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="EXCLUSIVE">Tax Exclusive</SelectItem>
                          <SelectItem value="INCLUSIVE">Tax Inclusive (MRP)</SelectItem>
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="defaultTaxRate">Default Product Tax Rate (%)</Label>
                  <Input
                    id="defaultTaxRate"
                    type="number"
                    step="0.01"
                    disabled={!isAdmin}
                    {...register('defaultTaxRate')}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="defaultPrinterFormat">Default Printer Format</Label>
                  <Controller
                    control={control}
                    name="defaultPrinterFormat"
                    render={({ field }) => (
                      <Select value={field.value} onValueChange={field.onChange} disabled={!isAdmin}>
                        <SelectTrigger id="defaultPrinterFormat">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="80MM">80 mm Thermal Roll</SelectItem>
                          <SelectItem value="58MM">58 mm Thermal Roll</SelectItem>
                          <SelectItem value="A4">A4 Sheet Invoice</SelectItem>
                        </SelectContent>
                      </Select>
                    )}
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="invoiceFooter">Invoice Footer Note</Label>
                  <Input
                    id="invoiceFooter"
                    disabled={!isAdmin}
                    placeholder="Optional thank-you note printed at bill footer"
                    {...register('invoiceFooter')}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="returnPolicy">Store Return Policy (Blank Until Configured)</Label>
                  <Input
                    id="returnPolicy"
                    disabled={!isAdmin}
                    placeholder="Exact shop return/exchange policy"
                    {...register('returnPolicy')}
                  />
                </div>
              </div>
            </div>

            {isAdmin && (
              <div className="flex justify-end">
                <Button type="submit" disabled={savingStore}>
                  {savingStore ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Saving...
                    </>
                  ) : (
                    <>
                      <Save className="h-4 w-4" />
                      Save Store Settings
                    </>
                  )}
                </Button>
              </div>
            )}
          </form>
        </CardContent>
      </Card>

      {/* Admin Staff Management & Categories */}
      {isAdmin && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle>Staff & Cashier Accounts</CardTitle>
                  <CardDescription>
                    Create staff accounts for this workspace. Passwords are stored as Argon2 hashes.
                  </CardDescription>
                </div>
                <Badge variant="secondary" className="gap-1">
                  <Users className="h-3 w-3" />
                  Admin Only
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-5">
              <form onSubmit={handleCreateUser} className="space-y-3 rounded-md border border-slate-200 p-3">
                {userError && (
                  <p role="alert" className="text-xs font-medium text-red-600">
                    {userError}
                  </p>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input
                    placeholder="Full Name"
                    value={newUserName}
                    onChange={(e) => setNewUserName(e.target.value)}
                    required
                  />
                  <Input
                    type="email"
                    placeholder="Email address"
                    value={newUserEmail}
                    onChange={(e) => setNewUserEmail(e.target.value)}
                    required
                  />
                  <Input
                    type="password"
                    placeholder="Password (min 8 chars)"
                    value={newUserPassword}
                    onChange={(e) => setNewUserPassword(e.target.value)}
                    required
                  />
                  <Select value={newUserRole} onValueChange={(v) => setNewUserRole(v as UserRole)}>
                    <SelectTrigger aria-label="New user role">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="employee">Employee (Cashier)</SelectItem>
                      <SelectItem value="admin">Administrator</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <Button type="submit" size="sm" disabled={creatingUser}>
                  {creatingUser ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <UserPlus className="h-3.5 w-3.5" />
                  )}
                  Create User
                </Button>
              </form>

              <div className="divide-y divide-slate-100 rounded-md border border-slate-200">
                {loadingUsers ? (
                  <p className="p-3 text-xs text-slate-500">Loading staff accounts...</p>
                ) : (
                  users.map((u) => (
                    <div key={u.id} className="flex items-center justify-between px-3 py-2 text-xs">
                      <div>
                        <p className="font-medium text-slate-900">{u.name}</p>
                        <p className="text-slate-500">{u.email}</p>
                      </div>
                      <Badge variant={u.role === 'admin' ? 'default' : 'secondary'}>
                        {u.role}
                      </Badge>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>

          <Card ref={categoriesCardRef} id="settings-categories" className={focusCategories ? 'ring-2 ring-[#059669]/40' : undefined}>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Product Categories & Store Totals</CardTitle>
                  <CardDescription>
                    {categorySourceLabel} categories ({categories.length}), active SKUs ({products.length}), and invoices ({transactions.length}).
                  </CardDescription>
                </div>
                {returnToProducts && (
                  <Button
                    type="button"
                    size="sm"
                    variant={categories.length > 0 ? 'default' : 'outline'}
                    onClick={() => navigate('/products')}
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Return to Products
                  </Button>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {returnToProducts && categories.length === 0 && (
                <p className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                  Create your first retail category below (for example, Travelling Bags or Handbags), then return to Products to add SKUs.
                </p>
              )}
              {returnToProducts && catCreatedCount > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                  <span>Category saved. You can now add products in this category.</span>
                  <Button type="button" size="sm" onClick={() => navigate('/products')}>
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Back to Products
                  </Button>
                </div>
              )}
              <form onSubmit={handleCreateCategory} className="space-y-3 rounded-md border border-slate-200 p-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input
                    ref={catNameInputRef}
                    placeholder="Category name"
                    value={newCatName}
                    onChange={(e) => setNewCatName(e.target.value)}
                    required
                  />
                  <Input
                    placeholder="Description (optional)"
                    value={newCatDesc}
                    onChange={(e) => setNewCatDesc(e.target.value)}
                  />
                </div>
                <Button type="submit" size="sm" variant="secondary" disabled={creatingCat}>
                  <FolderPlus className="h-3.5 w-3.5" />
                  Add Category
                </Button>
              </form>

              <div className="flex flex-wrap gap-2">
                {categories.map((cat) => (
                  <Badge key={cat.id} variant="outline" className="text-xs">
                    {cat.name}
                  </Badge>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {user?.email && <SettingsSecurityCard userEmail={user.email} isAdmin={isAdmin} />}

      {isDesktop && isAdmin && <SettingsBackupCard />}

      {isDesktop && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-4">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Printer className="h-4 w-4 text-[#059669]" />
                Desktop Printers &amp; Runtime Diagnostics
              </CardTitle>
              <CardDescription>
                Configure Windows receipt/barcode printer defaults (silent printing disabled until physical hardware calibration).
              </CardDescription>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={() => void handleRefreshPrinters()}>
              <RefreshCw className="h-3.5 w-3.5" />
              Detect Printers
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Default Receipt Printer (80mm / 58mm / A4)</Label>
                <Select value={receiptPrinter} onValueChange={setReceiptPrinter}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__system__">System Print Dialog Default</SelectItem>
                    {printers.map((p) => (
                      <SelectItem key={`rec-${p.name}`} value={p.name}>
                        {p.displayName}{p.isDefault ? ' (Windows Default)' : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Default Barcode Label Printer (40×25mm / 50×25mm)</Label>
                <Select value={barcodePrinter} onValueChange={setBarcodePrinter}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__system__">System Print Dialog Default</SelectItem>
                    {printers.map((p) => (
                      <SelectItem key={`bar-${p.name}`} value={p.name}>
                        {p.displayName}{p.isDefault ? ' (Windows Default)' : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            {desktopInfo && (
              <div className="grid gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600 sm:grid-cols-2">
                <div>
                  <span className="font-semibold text-slate-800">Environment Bucket:</span>{' '}
                  {desktopInfo.dataDirectories.bucket} · Port {desktopInfo.backendStatus.port ?? '—'}
                </div>
                <div className="truncate font-mono text-[11px]" title={desktopInfo.dataDirectories.root}>
                  Data: {desktopInfo.dataDirectories.root}
                </div>
              </div>
            )}

            <div className="flex justify-end">
              <Button type="button" size="sm" disabled={savingPrinters} onClick={() => void handleSavePrinters()}>
                {savingPrinters ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                Save Desktop Printer Preferences
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
