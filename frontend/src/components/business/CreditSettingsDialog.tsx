import { useEffect, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import { businessService, creditPolicies, type CreditPolicy, type CreditSettings } from '@/services/businessService'

export function CreditSettingsDialog({ onClose }: { onClose: () => void }) {
  const [settings, setSettings] = useState<CreditSettings | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    void businessService.creditSettings().then(
      (value) => { if (active) setSettings(value) },
      (cause: unknown) => { if (active) setError(cause instanceof Error ? cause.message : 'Unable to load settings.') },
    )
    return () => { active = false }
  }, [])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!settings) return
    setSaving(true)
    setError('')
    try {
      await businessService.saveCreditSettings(settings)
      onClose()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save credit settings.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Business settings</DialogTitle>
          <DialogDescription>The default applies when you create a customer. Existing customer policies are set on each customer record.</DialogDescription>
        </DialogHeader>
        {settings ? (
          <form onSubmit={(event) => void save(event)} className="space-y-4">
            <Label className="block">
              Default policy
              <select
                className="mt-1 block w-full rounded border p-2"
                value={settings.defaultCreditPolicy}
                onChange={(event) => setSettings({ ...settings, defaultCreditPolicy: event.target.value as CreditPolicy, defaultCreditLimit: null })}
              >
                {Object.entries(creditPolicies).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </Label>
            {settings.defaultCreditPolicy === 'FIXED_LIMIT' && (
              <Label className="block">
                Default credit limit (₹)
                <Input type="number" min="0.01" step="0.01" max="999999999.99" required value={settings.defaultCreditLimit ?? ''} onChange={(event) => setSettings({ ...settings, defaultCreditLimit: event.target.value })} />
              </Label>
            )}
            <Label className="flex items-center gap-2"><input type="checkbox" checked={settings.warnDuplicatePhone} onChange={(event) => setSettings({ ...settings, warnDuplicatePhone: event.target.checked })} /> Warn about shared phone numbers</Label>
            <Label className="flex items-center gap-2"><input type="checkbox" checked={settings.employeeCreditSales} onChange={(event) => setSettings({ ...settings, employeeCreditSales: event.target.checked })} /> Allow employees to extend customer credit</Label>
            <Label className="flex items-center gap-2"><input type="checkbox" checked={settings.employeeCollections} onChange={(event) => setSettings({ ...settings, employeeCollections: event.target.checked })} /> Allow employees to record collections</Label>
            <Label className="flex items-center gap-2"><input type="checkbox" checked={settings.employeeCashRegister} onChange={(event) => setSettings({ ...settings, employeeCashRegister: event.target.checked })} /> Allow employees to operate the cash register</Label>
            <Label className="flex items-center gap-2"><input type="checkbox" checked={settings.employeeExpenses} onChange={(event) => setSettings({ ...settings, employeeExpenses: event.target.checked })} /> Allow employees to record expenses</Label>
            <Label className="block">Employee discount limit (%)<Input type="number" min="0" max="100" step="0.01" required value={settings.employeeDiscountLimitPercent} onChange={(event) => setSettings({ ...settings, employeeDiscountLimitPercent: event.target.value })} /></Label>
            <DialogFooter><Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save settings'}</Button></DialogFooter>
          </form>
        ) : !error && <p role="status">Loading credit settings…</p>}
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      </DialogContent>
    </Dialog>
  )
}
