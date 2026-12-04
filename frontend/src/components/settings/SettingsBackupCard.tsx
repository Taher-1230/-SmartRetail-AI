import { useCallback, useEffect, useState } from 'react'
import {
  ArrowRightLeft,
  CheckCircle2,
  Database,
  FolderOpen,
  HardDriveDownload,
  HardDriveUpload,
  Loader2,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import {
  desktopBridge,
  type DesktopExternalBackupPickResult,
} from '@/runtime/desktopBridge'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'
import { ApiClientError } from '@/services/apiClient'
import { backupService } from '@/services/backupService'
import type { BackupRecord } from '@/types'

export function SettingsBackupCard() {
  const { settings, saveStoreSettings } = useApp()
  const { showToast } = useToast()
  const { activeEnvironment, switchEnvironment, remountApplicationState } =
    useDesktopEnvironment()

  const [backups, setBackups] = useState<BackupRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [switchingEnv, setSwitchingEnv] = useState(false)

  const [autoBackupEnabled, setAutoBackupEnabled] = useState(settings.autoBackupEnabled ?? true)
  const [retentionCount, setRetentionCount] = useState(settings.backupRetentionCount ?? 14)
  const [customBackupDir, setCustomBackupDir] = useState(settings.customBackupDir ?? '')
  const [savingPolicy, setSavingPolicy] = useState(false)

  const [selectedInternalRestore, setSelectedInternalRestore] = useState<string>('')
  const [externalPick, setExternalPick] = useState<DesktopExternalBackupPickResult | null>(null)
  const [confirmText, setConfirmText] = useState('')
  const [allowDiffInstance, setAllowDiffInstance] = useState(false)
  const [restoring, setRestoring] = useState(false)
  const [error, setError] = useState('')

  const loadBackups = useCallback(async (showSpinner = false) => {
    if (showSpinner) setLoading(true)
    try {
      const res = await backupService.listBackups()
      setBackups(res.items)
      setAutoBackupEnabled(res.autoBackupEnabled)
      setRetentionCount(res.backupRetentionCount)
      setCustomBackupDir(res.customBackupDir ?? '')
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Unable to load backup snapshots.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    backupService
      .listBackups()
      .then((res) => {
        if (!active) return
        setBackups(res.items)
        setAutoBackupEnabled(res.autoBackupEnabled)
        setRetentionCount(res.backupRetentionCount)
        setCustomBackupDir(res.customBackupDir ?? '')
      })
      .catch((err) => {
        if (!active) return
        setError(err instanceof ApiClientError ? err.message : 'Unable to load backup snapshots.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleCreateBackup = async () => {
    setError('')
    setCreating(true)
    try {
      const created = await backupService.createBackup(customBackupDir.trim() || null)
      showToast({
        variant: 'success',
        title: 'Backup snapshot created',
        description: created.externalCopyPath
          ? `${created.filename} saved + copied to ${created.externalCopyPath}`
          : created.filename,
      })
      await loadBackups()
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Backup creation failed.')
    } finally {
      setCreating(false)
    }
  }

  const handleVerifyInternal = async (filename: string) => {
    setError('')
    try {
      const res = await backupService.verifyManagedBackup(filename)
      showToast({
        variant: res.valid ? 'success' : 'error',
        title: res.valid ? 'Backup verified intact' : 'Backup verification failed',
        description: res.valid
          ? `SHA-256 OK · Schema ${res.schemaVersion ?? 'unknown'} · Products: ${res.recordCounts.products ?? 0}, Sales: ${res.recordCounts.sales ?? 0}`
          : res.errors.join(' '),
      })
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : 'Verification request failed.')
    }
  }

  const handleBrowseFolder = async () => {
    const picked = await desktopBridge.selectBackupDirectory()
    if (!picked.canceled && picked.path) {
      setCustomBackupDir(picked.path)
    }
  }

  const handleSaveBackupPolicy = async () => {
    setSavingPolicy(true)
    setError('')
    try {
      const res = await saveStoreSettings({
        storeName: settings.storeName,
        ownerName: settings.ownerName,
        logoDataUrl: settings.logoDataUrl ?? null,
        address: settings.address,
        cityStatePin: settings.cityStatePin,
        stateName: settings.stateName ?? '',
        phone: settings.phone,
        email: settings.email,
        isGstRegistered: settings.isGstRegistered,
        gstin: settings.gstin ?? null,
        storeStateCode: settings.storeStateCode,
        invoicePrefix: settings.invoicePrefix,
        taxPricingMode: settings.taxPricingMode,
        defaultTaxRate: settings.defaultTaxRate,
        defaultPrinterFormat: settings.defaultPrinterFormat,
        defaultBarcodeSize: settings.defaultBarcodeSize ?? '40x25',
        defaultReorderThreshold: settings.defaultReorderThreshold,
        invoiceFooter: settings.invoiceFooter,
        returnPolicy: settings.returnPolicy,
        autoBackupEnabled,
        backupRetentionCount: retentionCount,
        customBackupDir: customBackupDir.trim() || null,
      })
      if (!res.ok) {
        setError(res.error ?? 'Could not save backup preferences.')
        return
      }
      showToast({ variant: 'success', title: 'Backup policy saved' })
    } finally {
      setSavingPolicy(false)
    }
  }

  const handlePickExternalRestore = async () => {
    setError('')
    const picked = await desktopBridge.selectAndVerifyBackupFile()
    if (!picked.canceled) {
      setExternalPick(picked)
      setSelectedInternalRestore('')
      setConfirmText('')
      setAllowDiffInstance(false)
    }
  }

  const handleExecuteExclusiveRestore = async () => {
    if (confirmText.trim().toUpperCase() !== 'RESTORE') return
    setRestoring(true)
    setError('')
    try {
      const res = externalPick?.candidateToken
        ? await desktopBridge.restoreBackupExclusive({
            source: 'external',
            candidateToken: externalPick.candidateToken,
            confirmPhrase: 'RESTORE',
            allowDifferentInstance: allowDiffInstance,
          })
        : await desktopBridge.restoreBackupExclusive({
            source: 'internal',
            filename: selectedInternalRestore,
            confirmPhrase: 'RESTORE',
          })

      if (!res.ok) {
        setError(res.error || 'Exclusive backup restore failed.')
        return
      }
      showToast({
        variant: 'success',
        title: 'Database restored cleanly',
        description: 'Pre-restore safety snapshot preserved. Please sign in cleanly.',
      })
      await remountApplicationState()
    } catch (err) {
      setError(
        err instanceof Error && err.message ? err.message : 'Exclusive backup restore failed.',
      )
    } finally {
      setRestoring(false)
    }
  }

  const targetEnv = activeEnvironment === 'demo' ? 'production' : 'demo'

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#059669]" />
            Local SQLite Backups, Staged Restore &amp; Environment Mode
          </CardTitle>
          <CardDescription>
            Hot SQLite Online Backup snapshots with SHA-256 verification and atomic maintenance-mode
            restore.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={activeEnvironment === 'demo' ? 'warning' : 'default'}>
            Active: {activeEnvironment === 'demo' ? 'Demo Database' : 'Real Store Database'}
          </Badge>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={switchingEnv}
            onClick={async () => {
              setSwitchingEnv(true)
              setError('')
              try {
                await switchEnvironment(targetEnv)
              } catch (err) {
                setError(
                  err instanceof Error && err.message
                    ? err.message
                    : 'Failed to switch desktop database mode.',
                )
              } finally {
                setSwitchingEnv(false)
              }
            }}
          >
            {switchingEnv ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <ArrowRightLeft className="h-3.5 w-3.5" />
            )}
            Switch to {targetEnv === 'demo' ? 'Isolated Demo Mode' : 'Real Store Mode'}
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {error && (
          <p
            role="alert"
            className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
          >
            {error}
          </p>
        )}

        <div className="grid gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4 sm:grid-cols-3">
          <div className="flex items-center justify-between sm:col-span-3">
            <div>
              <p className="text-xs font-semibold text-slate-900">
                Automatic Daily Backup on Launch
              </p>
              <p className="text-[11px] text-slate-500">
                Also copies to your optional external folder (USB / secondary drive) when connected.
              </p>
            </div>
            <Switch
              checked={autoBackupEnabled}
              onCheckedChange={setAutoBackupEnabled}
              aria-label="Toggle automatic daily backups"
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="bak-ret" className="text-xs">Retention Count</Label>
            <Input
              id="bak-ret"
              type="number"
              min={1}
              max={365}
              value={retentionCount}
              onChange={(e) => setRetentionCount(Number(e.target.value) || 14)}
              className="h-8 bg-white text-xs"
            />
          </div>

          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="bak-ext-dir" className="text-xs">External Backup Folder</Label>
            <div className="flex gap-2">
              <Input
                id="bak-ext-dir"
                value={customBackupDir}
                onChange={(e) => setCustomBackupDir(e.target.value)}
                placeholder="Optional (e.g., D:\SmartRetailBackups)"
                className="h-8 bg-white text-xs"
              />
              <Button type="button" size="sm" variant="outline" onClick={() => void handleBrowseFolder()}>
                <FolderOpen className="h-3.5 w-3.5" /> Browse
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={savingPolicy}
                onClick={() => void handleSaveBackupPolicy()}
              >
                {savingPolicy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : 'Save Policy'}
              </Button>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" disabled={creating} onClick={() => void handleCreateBackup()}>
              {creating ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <HardDriveDownload className="h-3.5 w-3.5" />
              )}
              Create Backup Now
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void handlePickExternalRestore()}
            >
              <HardDriveUpload className="h-3.5 w-3.5" />
              Verify &amp; Restore External .db File...
            </Button>
          </div>
          <Button type="button" size="sm" variant="ghost" onClick={() => void loadBackups()}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh List
          </Button>
        </div>

        {backups.length === 0 ? (
          <p className="rounded-md border border-dashed border-slate-300 p-4 text-center text-xs text-slate-500">
            No backups created yet for the {activeEnvironment} database.
          </p>
        ) : (
          <div className="max-h-60 space-y-2 overflow-y-auto rounded-md border border-slate-200 p-2">
            {backups.map((bak) => (
              <div
                key={bak.backupId}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-md border p-2.5 text-xs ${
                  selectedInternalRestore === bak.filename && !externalPick
                    ? 'border-[#059669] bg-emerald-50/50'
                    : 'border-slate-200 bg-white'
                }`}
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{bak.filename}</p>
                  <p className="text-[11px] text-slate-500">
                    {bak.createdAt} · {bak.triggerType} · {(bak.sizeBytes / 1024).toFixed(1)} KB
                    {bak.recordCounts?.sales !== undefined ? ` · Sales: ${bak.recordCounts.sales}` : ''}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <Badge variant={bak.checksumValid ? 'default' : 'destructive'}>
                    {bak.checksumValid ? 'SHA-256 OK' : 'Invalid'}
                  </Badge>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => void handleVerifyInternal(bak.filename)}
                  >
                    <ShieldCheck className="h-3 w-3" /> Verify
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={!bak.checksumValid}
                    onClick={() => {
                      setSelectedInternalRestore(bak.filename)
                      setExternalPick(null)
                      setConfirmText('')
                    }}
                  >
                    Select Restore
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        {(selectedInternalRestore || externalPick?.candidateToken) && (
          <div className="rounded-md border border-amber-300 bg-amber-50 p-4 text-xs space-y-3">
            <div className="flex items-center justify-between">
              <p className="font-semibold text-amber-950">
                Exclusive Atomic Restore:{' '}
                {externalPick?.filename ? externalPick.filename : selectedInternalRestore}
              </p>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setSelectedInternalRestore('')
                  setExternalPick(null)
                  setConfirmText('')
                }}
              >
                Cancel
              </Button>
            </div>
            <p className="text-amber-900">
              SmartRetail will automatically save a pre-restore safety backup, stop the local
              database engine briefly, replace the database atomically, invalidate active sessions,
              and restart safely.
            </p>
            {externalPick?.verification?.sameDatabaseInstance === false && (
              <label className="flex items-center gap-2 font-medium text-amber-950">
                <input
                  type="checkbox"
                  checked={allowDiffInstance}
                  onChange={(e) => setAllowDiffInstance(e.target.checked)}
                />
                Confirm restoring backup from a different SmartRetail database installation
              </label>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                placeholder="Type RESTORE to proceed"
                className="h-8 max-w-xs bg-white text-xs"
              />
              <Button
                type="button"
                size="sm"
                disabled={restoring || confirmText.trim().toUpperCase() !== 'RESTORE'}
                onClick={() => void handleExecuteExclusiveRestore()}
              >
                {restoring ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" /> Restoring...
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5" /> Execute Exclusive Restore
                  </>
                )}
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
