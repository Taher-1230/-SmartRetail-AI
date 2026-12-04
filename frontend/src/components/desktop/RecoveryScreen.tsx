import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  HardDriveUpload,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { useToast } from '@/hooks/useToast'
import {
  desktopBridge,
  type DesktopExternalBackupPickResult,
} from '@/runtime/desktopBridge'
import type { RecoverableBackupSummary, SystemStatus } from '@/types'

interface RecoveryScreenProps {
  systemStatus: SystemStatus
  onRecovered: () => Promise<void>
  onSwitchToDemo: () => Promise<void>
}

export function RecoveryScreen({
  systemStatus,
  onRecovered,
  onSwitchToDemo,
}: RecoveryScreenProps) {
  const { showToast } = useToast()
  const [selectedFilename, setSelectedFilename] = useState<string>(
    systemStatus.recoverableBackups[0]?.filename ?? '',
  )
  const [externalPick, setExternalPick] = useState<DesktopExternalBackupPickResult | null>(null)
  const [confirmPhrase, setConfirmPhrase] = useState('')
  const [allowDifferentInstance, setAllowDifferentInstance] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const selectedLocal: RecoverableBackupSummary | undefined = systemStatus.recoverableBackups.find(
    (b) => b.filename === selectedFilename,
  )

  const handleBrowseExternal = async () => {
    setError('')
    const res = await desktopBridge.selectAndVerifyBackupFile()
    if (!res.canceled) {
      setExternalPick(res)
      setSelectedFilename('')
      setConfirmPhrase('')
    }
  }

  const handleRestore = async () => {
    if (confirmPhrase.trim().toUpperCase() !== 'RESTORE') return
    setBusy(true)
    setError('')
    try {
      const res = externalPick?.candidateToken
        ? await desktopBridge.restoreBackupExclusive({
            source: 'external',
            candidateToken: externalPick.candidateToken,
            confirmPhrase: 'RESTORE',
            allowDifferentInstance,
          })
        : await desktopBridge.restoreBackupExclusive({
            source: 'internal',
            filename: selectedFilename,
            confirmPhrase: 'RESTORE',
            allowDifferentInstance: true,
          })

      if (!res.ok) {
        setError(res.error || 'Database restore failed.')
        return
      }
      showToast({
        variant: 'success',
        title: 'Database restored cleanly',
        description: 'Restarting store workspace cleanly...',
      })
      await onRecovered()
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : 'Database recovery failed.')
    } finally {
      setBusy(false)
    }
  }

  const canRestore =
    confirmPhrase.trim().toUpperCase() === 'RESTORE' &&
    (Boolean(externalPick?.candidateToken) || Boolean(selectedLocal?.checksumValid))

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] p-6">
      <Card className="w-full max-w-2xl border-red-200 shadow-lg">
        <CardHeader className="border-b border-red-100 bg-red-50/50">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-red-100 text-red-700">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <CardTitle className="text-lg text-slate-900">
                Database Recovery Required
              </CardTitle>
              <CardDescription className="text-slate-700">
                SmartRetail detected a missing or damaged database file and halted safely instead of
                creating an empty database over your store history.
              </CardDescription>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4 pt-5">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-1 text-slate-700">
            <div>
              <span className="font-semibold">Error Code:</span>{' '}
              <code className="font-mono">{systemStatus.errorCode ?? 'DATABASE_UNAVAILABLE'}</code>
            </div>
            <div>
              <span className="font-semibold">Details:</span>{' '}
              {systemStatus.message ?? 'Database file could not be verified.'}
            </div>
            {systemStatus.dbPath && (
              <div className="truncate font-mono text-[11px] text-slate-500" title={systemStatus.dbPath}>
                Path: {systemStatus.dbPath}
              </div>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label className="text-xs font-semibold text-slate-800">
                Local AppData Backup Snapshots ({systemStatus.recoverableBackups.length})
              </Label>
              <Button type="button" size="sm" variant="outline" onClick={() => void handleBrowseExternal()}>
                <HardDriveUpload className="h-3.5 w-3.5" />
                Browse External Backup File...
              </Button>
            </div>

            {systemStatus.recoverableBackups.length === 0 ? (
              <p className="rounded-md border border-dashed border-slate-300 p-4 text-center text-xs text-slate-500">
                No local backup files found in AppData backups folder. Browse for an external{' '}
                <code className="font-mono">.db</code> backup copy (USB drive or secondary folder).
              </p>
            ) : (
              <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-md border border-slate-200 p-2">
                {systemStatus.recoverableBackups.map((bak) => (
                  <button
                    key={bak.backupId}
                    type="button"
                    onClick={() => {
                      setSelectedFilename(bak.filename)
                      setExternalPick(null)
                    }}
                    className={`flex w-full items-center justify-between rounded-md border p-2.5 text-left text-xs transition ${
                      selectedFilename === bak.filename && !externalPick
                        ? 'border-[#059669] bg-emerald-50/60'
                        : 'border-slate-200 bg-white hover:bg-slate-50'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium text-slate-900">{bak.filename}</p>
                      <p className="text-[11px] text-slate-500">
                        {bak.createdAt} · {bak.triggerType} · {(bak.sizeBytes / 1024).toFixed(1)} KB
                      </p>
                    </div>
                    <Badge variant={bak.checksumValid ? 'default' : 'destructive'}>
                      {bak.checksumValid ? 'SHA-256 OK' : 'Checksum Mismatch'}
                    </Badge>
                  </button>
                ))}
              </div>
            )}
          </div>

          {externalPick && !externalPick.canceled && (
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-900">
                  Selected External File: {externalPick.filename}
                </span>
                <Badge variant={externalPick.verification?.valid ? 'default' : 'destructive'}>
                  {externalPick.verification?.valid ? 'Verified Valid' : 'Invalid'}
                </Badge>
              </div>
              {externalPick.verification?.valid ? (
                <>
                  <p className="text-[11px] text-slate-600">
                    Schema: {externalPick.verification.schemaVersion} · Records:{' '}
                    {Object.entries(externalPick.verification.recordCounts ?? {})
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(', ')}
                  </p>
                  {externalPick.verification.sameDatabaseInstance === false && (
                    <label className="flex items-center gap-2 pt-1 text-[11px] font-medium text-amber-800">
                      <input
                        type="checkbox"
                        checked={allowDifferentInstance}
                        onChange={(e) => setAllowDifferentInstance(e.target.checked)}
                      />
                      Confirm restoring backup created on a different SmartRetail database instance
                    </label>
                  )}
                </>
              ) : (
                <p className="text-red-700">
                  {(externalPick.verification?.errors ?? ['Backup validation failed.']).join(' ')}
                </p>
              )}
            </div>
          )}

          {(selectedLocal || externalPick?.candidateToken) && (
            <div className="rounded-md border border-slate-200 bg-white p-3.5 space-y-2.5">
              <Label htmlFor="recovery-confirm" className="text-xs font-semibold text-slate-800">
                Type <code className="font-mono text-red-700">RESTORE</code> to atomically restore
                the selected verified snapshot:
              </Label>
              <div className="flex flex-wrap items-center gap-2">
                <Input
                  id="recovery-confirm"
                  value={confirmPhrase}
                  onChange={(e) => setConfirmPhrase(e.target.value)}
                  placeholder="Type RESTORE"
                  className="max-w-xs"
                />
                <Button type="button" disabled={busy || !canRestore} onClick={() => void handleRestore()}>
                  {busy ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Restoring Exclusively...
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-4 w-4" /> Restore Selected Backup
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true)
                setError('')
                try {
                  await onRecovered()
                } catch (err) {
                  setError(
                    err instanceof Error && err.message
                      ? err.message
                      : 'Failed to re-check database status.',
                  )
                } finally {
                  setBusy(false)
                }
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" /> Re-check Database
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true)
                setError('')
                try {
                  await onSwitchToDemo()
                } catch (err) {
                  setError(
                    err instanceof Error && err.message
                      ? err.message
                      : 'Failed to switch to Isolated Demo Mode.',
                  )
                } finally {
                  setBusy(false)
                }
              }}
            >
              <Sparkles className="h-3.5 w-3.5 text-amber-600" /> Switch to Isolated Demo Mode
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
