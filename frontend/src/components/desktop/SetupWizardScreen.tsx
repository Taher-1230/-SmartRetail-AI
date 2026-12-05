import { useRef, useState } from 'react'
import { BackupAdministratorFields } from "@/components/desktop/BackupAdministratorFields"
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Copy,
  Database,
  FolderOpen,
  HardDriveUpload,
  KeyRound,
  Loader2,
  ShieldCheck,
  Sparkles,
  Store,
} from 'lucide-react'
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
import { useToast } from '@/hooks/useToast'
import {
  desktopBridge,
  type DesktopExternalBackupPickResult,
} from '@/runtime/desktopBridge'
import { setupService } from '@/services/setupService'
import { copyTextSafely, selectElementText } from '@/utils/clipboard'
import { ApiClientError } from '@/services/apiClient'
import type { BarcodeLabelSize, PrinterFormat } from '@/types'

interface SetupWizardScreenProps {
  onComplete: () => Promise<void>
  onSwitchToDemo: () => Promise<void>
}

export function SetupWizardScreen({ onComplete, onSwitchToDemo }: SetupWizardScreenProps) {
  const { showToast } = useToast()
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1)
  const [submitting, setSubmitting] = useState(false)
  const [switchingDemo, setSwitchingDemo] = useState(false)
  const [error, setError] = useState('')

  // Step 2: Business Identity & Tax
  const [storeName, setStoreName] = useState('')
  const [ownerName, setOwnerName] = useState('')
  const [address, setAddress] = useState('')
  const [cityStatePin, setCityStatePin] = useState('')
  const [stateName, setStateName] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [logoDataUrl, setLogoDataUrl] = useState<string | null>(null)
  const [isGstRegistered, setIsGstRegistered] = useState(false)
  const [gstin, setGstin] = useState('')
  const [storeStateCode, setStoreStateCode] = useState('')

  // Step 3: Billing, Printing & Backup Preferences
  const [invoicePrefix, setInvoicePrefix] = useState('JC')
  const [defaultPrinterFormat, setDefaultPrinterFormat] = useState<PrinterFormat>('80MM')
  const [defaultBarcodeSize, setDefaultBarcodeSize] = useState<BarcodeLabelSize>('40x25')
  const [invoiceFooter, setInvoiceFooter] = useState('')
  const [returnPolicy, setReturnPolicy] = useState('')
  const [autoBackupEnabled, setAutoBackupEnabled] = useState(true)
  const [backupRetentionCount, setBackupRetentionCount] = useState(14)
  const [customBackupDir, setCustomBackupDir] = useState<string>('')

  // Step 4: Admin Account
  const [adminName, setAdminName] = useState('')
  const [adminEmail, setAdminEmail] = useState('')
  const [adminPassword, setAdminPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  // Step 5: Recovery Code Confirmation
  const [recoveryCode, setRecoveryCode] = useState('')
  const [recoveryWarning, setRecoveryWarning] = useState('')
  const [ackSavedCode, setAckSavedCode] = useState(false)
  const [copyStatusMessage, setCopyStatusMessage] = useState('')
  const recoveryCodeRef = useRef<HTMLElement | null>(null)

  // Optional Restore-From-Backup path during initial onboarding (new PC migration)
  const [pickedBackup, setPickedBackup] = useState<DesktopExternalBackupPickResult | null>(null)
  const [restoreConfirmText, setRestoreConfirmText] = useState('')
  const [restoringBackup, setRestoringBackup] = useState(false)
  const [restoreCredentials, setRestoreCredentials] = useState({ email: '', password: '' })

  const handleLogoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    if (file.size > 300 * 1024) {
      setError('Logo image must be 300 KB or smaller.')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setLogoDataUrl(reader.result)
        setError('')
      }
    }
    reader.readAsDataURL(file)
  }

  const handleBrowseBackupDir = async () => {
    const picked = await desktopBridge.selectBackupDirectory()
    if (!picked.canceled && picked.path) {
      setCustomBackupDir(picked.path)
    }
  }

  const handlePickExistingBackup = async () => {
    setError('')
    const picked = await desktopBridge.selectAndVerifyBackupFile()
    if (!picked.canceled) {
      setPickedBackup(picked)
      setRestoreConfirmText('')
    }
  }

  const handleRestoreExistingBackup = async () => {
    if (!pickedBackup?.candidateToken || !restoreCredentials.email.trim() || !restoreCredentials.password
        || restoreConfirmText.trim().toUpperCase() !== 'RESTORE') {
      return
    }
    setRestoringBackup(true)
    setError('')
    try {
      const res = await desktopBridge.restoreBackupExclusive({
        source: 'external',
        candidateToken: pickedBackup.candidateToken,
        confirmPhrase: 'RESTORE',
        allowDifferentInstance: true,
        recoveryCredentials: restoreCredentials,
      })
      if (!res.ok) {
        setError(res.error || 'Could not restore the selected backup file.')
        return
      }
      showToast({
        variant: 'success',
        title: 'Store backup restored',
        description: 'Sign in using the administrator account stored inside the restored database.',
      })
      await onComplete()
    } catch (err) {
      setError(
        err instanceof Error && err.message ? err.message : 'Backup restoration failed.',
      )
    } finally {
      setRestoreCredentials(({ email }) => ({ email, password: '' }))
      setRestoringBackup(false)
    }
  }

  const validateStep2 = (): boolean => {
    if (storeName.trim().length < 2) {
      setError('Store name must be at least 2 characters.')
      return false
    }
    if (isGstRegistered && !/^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(gstin.trim().toUpperCase())) {
      setError('Enter a valid 15-character GSTIN when GST registration is enabled.')
      return false
    }
    if (email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Enter a valid store email address or leave it blank.')
      return false
    }
    setError('')
    return true
  }

  const validateStep3 = (): boolean => {
    if (!/^[A-Za-z0-9]{2,10}$/.test(invoicePrefix.trim())) {
      setError('Invoice prefix must be 2–10 alphanumeric characters.')
      return false
    }
    setError('')
    return true
  }

  const handleCompleteSetup = async (e: React.FormEvent) => {
    e.preventDefault()
    if (adminName.trim().length < 2) {
      setError('Administrator name must be at least 2 characters.')
      return
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(adminEmail.trim())) {
      setError('Enter a valid administrator email address.')
      return
    }
    if (adminPassword.length < 8) {
      setError('Administrator password must be at least 8 characters.')
      return
    }
    if (adminPassword !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setError('')
    setSubmitting(true)
    try {
      const result = await setupService.completeSetup({
        setupMode: 'PRODUCTION',
        storeName: storeName.trim(),
        ownerName: ownerName.trim(),
        address: address.trim(),
        cityStatePin: cityStatePin.trim(),
        stateName: stateName.trim(),
        phone: phone.trim(),
        email: email.trim(),
        logoDataUrl,
        isGstRegistered,
        gstin: gstin.trim().toUpperCase() || null,
        storeStateCode: (storeStateCode.trim() || (gstin.trim() ? gstin.trim().slice(0, 2) : '')).toUpperCase(),
        invoicePrefix: invoicePrefix.trim().toUpperCase(),
        defaultPrinterFormat,
        defaultBarcodeSize,
        invoiceFooter: invoiceFooter.trim(),
        returnPolicy: returnPolicy.trim(),
        autoBackupEnabled,
        backupRetentionCount,
        customBackupDir: customBackupDir.trim() || null,
        adminName: adminName.trim(),
        adminEmail: adminEmail.trim(),
        adminPassword,
        confirmPassword,
      })
      setRecoveryCode(result.recoveryCode)
      setRecoveryWarning(result.warning)
      setStep(5)
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : 'Failed to complete store initialization.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  const handleCopyRecovery = async () => {
    setCopyStatusMessage('')
    const copied = await copyTextSafely(recoveryCode)
    if (copied) {
      showToast({ variant: 'success', title: 'Recovery code copied to clipboard' })
      return
    }
    selectElementText(recoveryCodeRef.current)
    setCopyStatusMessage('Automatic clipboard copy failed. The recovery code is selected above — press Ctrl+C or write it down carefully.')
    showToast({
      variant: 'error',
      title: 'Copy failed — manual backup required',
      description: 'Select the highlighted recovery code and press Ctrl+C, or write it down on paper.',
    })
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-4 sm:p-6">
      <Card className="w-full max-w-2xl border-slate-200 shadow-lg">
        <CardHeader className="border-b border-slate-100 pb-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#059669] text-white">
                <Store className="h-5 w-5" />
              </div>
              <div>
                <CardTitle className="text-lg">SmartRetail Offline Store Setup</CardTitle>
                <CardDescription>
                  Step {step} of 5 · Configure your local business database safely offline
                </CardDescription>
              </div>
            </div>
            <Badge variant="outline" className="text-xs font-medium">
              Offline SQLite Engine
            </Badge>
          </div>
          <div className="mt-3 grid grid-cols-5 gap-1.5" aria-label="Setup progress">
            {[1, 2, 3, 4, 5].map((idx) => (
              <div
                key={idx}
                className={`h-1.5 rounded-full transition-colors ${
                  idx <= step ? 'bg-[#059669]' : 'bg-slate-200'
                }`}
              />
            ))}
          </div>
        </CardHeader>

        <CardContent className="space-y-5 pt-5">
          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4">
                <h2 className="text-sm font-semibold text-slate-900">
                  Welcome to SmartRetail Desktop
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-slate-700">
                  Your shop database lives locally on this Windows computer with automated integer
                  financial accuracy, offline billing, and local SQLite backups — zero cloud lock-in
                  or internet required.
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  disabled={switchingDemo || restoringBackup || submitting}
                  onClick={() => {
                    setError('')
                    setStep(2)
                  }}
                  className="flex flex-col items-start rounded-lg border-2 border-[#059669] bg-white p-4 text-left shadow-sm transition hover:bg-emerald-50/40 disabled:opacity-60"
                >
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <ShieldCheck className="h-4 w-4 text-[#059669]" />
                    Set Up Real Store
                  </div>
                  <p className="mt-1.5 text-xs text-slate-600">
                    Create a clean production database for actual shop billing, GST preferences,
                    real inventory, and owner login.
                  </p>
                  <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#059669]">
                    Begin Real Store Setup <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </button>

                <button
                  type="button"
                  disabled={switchingDemo || restoringBackup || submitting}
                  onClick={async () => {
                    if (switchingDemo) return
                    setSwitchingDemo(true)
                    setError('')
                    try {
                      await onSwitchToDemo()
                    } catch (err) {
                      setError(
                        err instanceof Error && err.message
                          ? err.message
                          : 'Failed to initialize Demo Mode. Please try again.',
                      )
                    } finally {
                      setSwitchingDemo(false)
                    }
                  }}
                  className="flex flex-col items-start rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-left transition hover:border-amber-300 hover:bg-amber-50/50 disabled:cursor-not-allowed disabled:opacity-70"
                >
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <Sparkles className="h-4 w-4 text-amber-600" />
                    Explore Demo Mode First
                  </div>
                  <p className="mt-1.5 text-xs text-slate-600">
                    Try sample luggage, GST, and sales return workflows in a completely isolated
                    demo database before setting up real shop records.
                  </p>
                  <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-amber-700">
                    {switchingDemo ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" /> Switching to Demo...
                      </>
                    ) : (
                      <>
                        Launch Isolated Demo Mode <ArrowRight className="h-3.5 w-3.5" />
                      </>
                    )}
                  </span>
                </button>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-slate-800">
                      Moving from another SmartRetail computer?
                    </p>
                    <p className="text-[11px] text-slate-500">
                      Verify and restore an existing <code className="font-mono">.db</code> backup
                      instead of starting empty.
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => void handlePickExistingBackup()}
                  >
                    <HardDriveUpload className="h-3.5 w-3.5" />
                    Restore From Backup...
                  </Button>
                </div>

                {pickedBackup && !pickedBackup.canceled && (
                  <div className="rounded-md border border-slate-200 bg-white p-3 text-xs space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-slate-900">{pickedBackup.filename}</span>
                      <Badge variant={pickedBackup.verification?.valid ? 'default' : 'destructive'}>
                        {pickedBackup.verification?.valid ? 'Verified Valid' : 'Invalid Backup'}
                      </Badge>
                    </div>
                    {pickedBackup.verification?.valid ? (
                      <>
                        <p className="text-[11px] text-slate-600">
                          Schema: {pickedBackup.verification.schemaVersion ?? 'unknown'} · Records:{' '}
                          {Object.entries(pickedBackup.verification.recordCounts ?? {})
                            .map(([k, v]) => `${k}: ${v}`)
                            .join(', ')}
                        </p>
                        <BackupAdministratorFields value={restoreCredentials} onChange={setRestoreCredentials} disabled={restoringBackup} />
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Input
                            placeholder='Type RESTORE to confirm'
                            value={restoreConfirmText}
                            onChange={(e) => setRestoreConfirmText(e.target.value)}
                            className="h-8 max-w-xs text-xs"
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={
                              restoringBackup || !restoreCredentials.email.trim() || !restoreCredentials.password
                              || restoreConfirmText.trim().toUpperCase() !== 'RESTORE'
                            }
                            onClick={() => void handleRestoreExistingBackup()}
                          >
                            {restoringBackup ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Database className="h-3.5 w-3.5" />
                            )}
                            Restore Backup
                          </Button>
                        </div>
                      </>
                    ) : (
                      <p className="text-red-700">
                        {(pickedBackup.verification?.errors ?? ['Backup verification failed.']).join(
                          ' ',
                        )}
                      </p>
                    )}
                  </div>
                )}
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="wiz-store-name">Shop / Business Name *</Label>
                  <Input
                    id="wiz-store-name"
                    value={storeName}
                    onChange={(e) => setStoreName(e.target.value)}
                    placeholder="e.g., Janta Creation"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-owner-name">Owner / Proprietor Name</Label>
                  <Input
                    id="wiz-owner-name"
                    value={ownerName}
                    onChange={(e) => setOwnerName(e.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-phone">Shop Phone</Label>
                  <Input
                    id="wiz-phone"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="Optional contact number"
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="wiz-address">Shop Address</Label>
                  <Input
                    id="wiz-address"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    placeholder="Street / Market address (optional)"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-city-pin">City &amp; PIN Code</Label>
                  <Input
                    id="wiz-city-pin"
                    value={cityStatePin}
                    onChange={(e) => setCityStatePin(e.target.value)}
                    placeholder="City - PIN"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-state">State</Label>
                  <Input
                    id="wiz-state"
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    placeholder="e.g., Maharashtra / Delhi"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-store-email">Store Email (Invoices)</Label>
                  <Input
                    id="wiz-store-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-logo">Store Logo (Optional PNG/JPG ≤ 300 KB)</Label>
                  <Input
                    id="wiz-logo"
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={handleLogoUpload}
                  />
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs font-semibold text-slate-900">GST Registered Business</p>
                    <p className="text-[11px] text-slate-500">
                      Leave OFF if unregistered to issue clean Retail Bills without GST tax lines.
                    </p>
                  </div>
                  <Switch
                    checked={isGstRegistered}
                    onCheckedChange={setIsGstRegistered}
                    aria-label="Enable GST registration"
                  />
                </div>

                {isGstRegistered && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="wiz-gstin">15-Character GSTIN *</Label>
                      <Input
                        id="wiz-gstin"
                        value={gstin}
                        onChange={(e) => {
                          const v = e.target.value.toUpperCase()
                          setGstin(v)
                          if (v.length >= 2 && !storeStateCode) {
                            setStoreStateCode(v.slice(0, 2))
                          }
                        }}
                        placeholder="27ABCDE1234F1Z5"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="wiz-state-code">GST State Code</Label>
                      <Input
                        id="wiz-state-code"
                        value={storeStateCode}
                        onChange={(e) => setStoreStateCode(e.target.value.toUpperCase())}
                        placeholder="27"
                        maxLength={4}
                      />
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-1">
                <Button type="button" variant="outline" onClick={() => setStep(1)}>
                  <ArrowLeft className="h-4 w-4" /> Back
                </Button>
                <Button
                  type="button"
                  onClick={() => {
                    if (validateStep2()) setStep(3)
                  }}
                >
                  Next: Billing &amp; Backup <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-prefix">Invoice Prefix *</Label>
                  <Input
                    id="wiz-prefix"
                    value={invoicePrefix}
                    onChange={(e) => setInvoicePrefix(e.target.value.toUpperCase())}
                    maxLength={10}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Default Print Format</Label>
                  <Select
                    value={defaultPrinterFormat}
                    onValueChange={(v) => setDefaultPrinterFormat(v as PrinterFormat)}
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="80MM">80mm Thermal Receipt</SelectItem>
                      <SelectItem value="58MM">58mm Thermal Receipt</SelectItem>
                      <SelectItem value="A4">A4 Tax Invoice / Bill</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Default Barcode Label Size</Label>
                  <Select
                    value={defaultBarcodeSize}
                    onValueChange={(v) => setDefaultBarcodeSize(v as BarcodeLabelSize)}
                  >
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="40x25">40×25 mm Thermal Label</SelectItem>
                      <SelectItem value="50x25">50×25 mm Thermal Label</SelectItem>
                      <SelectItem value="A4">A4 Multi-Label Sheet</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-footer">Invoice Footer Note</Label>
                  <Input
                    id="wiz-footer"
                    value={invoiceFooter}
                    onChange={(e) => setInvoiceFooter(e.target.value)}
                    placeholder="Optional footer shown on bills"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-policy">Return / Exchange Policy</Label>
                  <Input
                    id="wiz-policy"
                    value={returnPolicy}
                    onChange={(e) => setReturnPolicy(e.target.value)}
                    placeholder="Optional policy printed on bills"
                  />
                </div>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs font-semibold text-slate-900">
                      Automatic Daily Local SQLite Backups
                    </p>
                    <p className="text-[11px] text-slate-500">
                      Creates hot snapshots in AppData automatically on launch when needed.
                    </p>
                  </div>
                  <Switch
                    checked={autoBackupEnabled}
                    onCheckedChange={setAutoBackupEnabled}
                    aria-label="Enable automatic daily backups"
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="wiz-retention">Keep Recent Backups</Label>
                    <Input
                      id="wiz-retention"
                      type="number"
                      min={1}
                      max={365}
                      value={backupRetentionCount}
                      onChange={(e) => setBackupRetentionCount(Number(e.target.value) || 14)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="wiz-backup-dir">Optional Secondary Backup Folder (USB/Drive)</Label>
                    <div className="flex gap-2">
                      <Input
                        id="wiz-backup-dir"
                        value={customBackupDir}
                        readOnly
                        placeholder="AppData default only"
                        className="text-xs"
                      />
                      <Button type="button" variant="outline" size="sm" onClick={() => void handleBrowseBackupDir()}>
                        <FolderOpen className="h-3.5 w-3.5" /> Browse
                      </Button>
                    </div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between pt-1">
                <Button type="button" variant="outline" onClick={() => setStep(2)}>
                  <ArrowLeft className="h-4 w-4" /> Back
                </Button>
                <Button
                  type="button"
                  onClick={() => {
                    if (validateStep3()) setStep(4)
                  }}
                >
                  Next: Owner Admin Account <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}

          {step === 4 && (
            <form onSubmit={handleCompleteSetup} className="space-y-4">
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                Create the primary Owner / Administrator login for daily billing, inventory,
                reports, and backups. Password is hashed locally using Argon2id.
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-admin-name">Administrator Name *</Label>
                  <Input
                    id="wiz-admin-name"
                    value={adminName}
                    onChange={(e) => setAdminName(e.target.value)}
                    placeholder="Owner Name"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-admin-email">Administrator Email *</Label>
                  <Input
                    id="wiz-admin-email"
                    type="email"
                    value={adminEmail}
                    onChange={(e) => setAdminEmail(e.target.value)}
                    placeholder="owner@store.in"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-admin-pass">Password (min 8 chars) *</Label>
                  <Input
                    id="wiz-admin-pass"
                    type="password"
                    value={adminPassword}
                    onChange={(e) => setAdminPassword(e.target.value)}
                    required
                    minLength={8}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="wiz-admin-confirm">Confirm Password *</Label>
                  <Input
                    id="wiz-admin-confirm"
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                    minLength={8}
                  />
                </div>
              </div>

              <div className="flex items-center justify-between pt-2">
                <Button type="button" variant="outline" onClick={() => setStep(3)}>
                  <ArrowLeft className="h-4 w-4" /> Back
                </Button>
                <Button type="submit" disabled={submitting}>
                  {submitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Initializing Store...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-4 w-4" /> Complete Store Setup
                    </>
                  )}
                </Button>
              </div>
            </form>
          )}

          {step === 5 && (
            <div className="space-y-4">
              <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 space-y-3">
                <div className="flex items-center gap-2 text-amber-900">
                  <KeyRound className="h-5 w-5 shrink-0" />
                  <h2 className="text-sm font-semibold">
                    Save Your Single-Use Offline Recovery Code Now
                  </h2>
                </div>
                <p className="text-xs leading-relaxed text-amber-900">
                  {recoveryWarning ||
                    'Write this code down in a safe place outside this computer. It is shown only once and allows offline administrator password reset if needed.'}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-300 bg-white px-4 py-3">
                  <code ref={recoveryCodeRef} className="select-all font-mono text-base font-bold tracking-wider text-slate-900">
                    {recoveryCode}
                  </code>
                  <Button type="button" size="sm" variant="outline" onClick={() => void handleCopyRecovery()}>
                    <Copy className="h-3.5 w-3.5" /> Copy Code
                  </Button>
                </div>
                {copyStatusMessage && (
                  <p role="alert" className="text-xs font-medium text-red-700">
                    {copyStatusMessage}
                  </p>
                )}

                <label className="flex items-start gap-2.5 pt-1 text-xs font-medium text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={ackSavedCode}
                    onChange={(e) => setAckSavedCode(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#059669] focus:ring-[#059669]"
                  />
                  <span>
                    I have securely recorded this recovery code. I understand it will not be shown
                    again.
                  </span>
                </label>
              </div>

              <div className="flex justify-end">
                <Button
                  type="button"
                  disabled={!ackSavedCode || submitting}
                  onClick={async () => {
                    setSubmitting(true)
                    setError('')
                    try {
                      await onComplete()
                    } catch (err) {
                      setError(
                        err instanceof Error && err.message
                          ? err.message
                          : 'Could not open store workspace. Please try again.',
                      )
                    } finally {
                      setSubmitting(false)
                    }
                  }}
                >
                  {submitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Opening Store...
                    </>
                  ) : (
                    <>
                      Open Store Workspace <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
