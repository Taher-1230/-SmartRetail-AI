import { SettingsBackupCard } from '@/components/settings/SettingsBackupCard'
import { PageHeader } from '@/components/shared/PageHeader'
import { useApp } from '@/hooks/useApp'
import { desktopBridge } from '@/runtime/desktopBridge'

export function BackupsPage() {
  const { user } = useApp()
  return (
    <div className="space-y-4">
      <PageHeader title="Backup and Restore" description="Manage local ledger snapshots and restore a verified backup." />
      {user?.role === 'admin' && desktopBridge.isDesktop()
        ? <SettingsBackupCard />
        : <p role="status" className="text-sm text-slate-700">Local SQLite backup and restore is available to desktop administrators.</p>}
    </div>
  )
}
