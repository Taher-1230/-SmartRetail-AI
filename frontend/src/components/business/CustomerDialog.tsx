import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import {
  businessService, creditPolicies, type CreditPolicy, type Customer, type CustomerProfile, type CustomerType,
} from '@/services/businessService'

interface Props {
  customer?: Customer
  isAdmin: boolean
  onClose: () => void
  onSaved: (customer: Customer) => void
}

export function CustomerDialog({ customer, isAdmin, onClose, onSaved }: Props) {
  const [policy, setPolicy] = useState<CreditPolicy | ''>(customer?.creditPolicy ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim()
    const profile: CustomerProfile = {
      name: value('name'), phone: value('phone'), alternatePhone: value('alternatePhone') || null,
      email: value('email') || null, address: value('address'), gstin: value('gstin') || null,
      notes: value('notes'), customerType: isAdmin ? value('customerType') as CustomerType : 'RETAIL',
    }
    const override = policy ? { creditPolicy: policy, creditLimit: policy === 'FIXED_LIMIT' ? value('creditLimit') : null } : {}
    setSaving(true)
    setError('')
    try {
      const saved = customer
        ? await businessService.updateCustomer(customer.id, { ...profile, ...override, isActive: form.has('active') })
        : await businessService.createCustomer({ ...profile, ...override })
      onSaved(saved)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to save the customer.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="max-h-[90vh] max-w-xl overflow-auto">
        <DialogHeader>
          <DialogTitle>{customer ? 'Edit customer' : 'New customer'}</DialogTitle>
          <DialogDescription>Save customer details for future bills.</DialogDescription>
        </DialogHeader>
        <form onSubmit={(event) => void save(event)} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Label className="block">Name<Input name="name" required maxLength={150} defaultValue={customer?.name} /></Label>
            <Label className="block">Mobile number<Input name="phone" required type="tel" maxLength={32} defaultValue={customer?.phone} /></Label>
            <Label className="block">Alternate mobile<Input name="alternatePhone" type="tel" maxLength={32} defaultValue={customer?.alternatePhone ?? ''} /></Label>
            <Label className="block">Email<Input name="email" type="email" defaultValue={customer?.email ?? ''} /></Label>
            <Label className="block">Address<Input name="address" maxLength={400} defaultValue={customer?.address} /></Label>
            <Label className="block">GSTIN<Input name="gstin" maxLength={15} defaultValue={customer?.gstin ?? ''} /></Label>
            <Label className="block sm:col-span-2">Notes<Input name="notes" maxLength={500} defaultValue={customer?.notes} /></Label>
            {isAdmin && (
              <>
                <Label className="block">
                  Customer type
                  <select name="customerType" className="mt-1 block w-full rounded border p-2" defaultValue={customer?.customerType ?? 'RETAIL'}>
                    <option value="RETAIL">Retail</option>
                    <option value="WHOLESALE">Wholesale</option>
                  </select>
                </Label>
                <Label className="block">
                  Credit policy
                  <select value={policy} onChange={(event) => setPolicy(event.target.value as CreditPolicy | '')} className="mt-1 block w-full rounded border p-2">
                    {!customer && <option value="">Use store default</option>}
                    {Object.entries(creditPolicies).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                  </select>
                </Label>
                {policy === 'FIXED_LIMIT' && <Label className="block">Credit limit (₹)<Input name="creditLimit" type="number" required min="0.01" max="999999999.99" step="0.01" defaultValue={customer?.creditLimit ?? ''} /></Label>}
                {customer && <Label className="flex items-center gap-2"><input type="checkbox" name="active" defaultChecked={customer.isActive} /> Active</Label>}
              </>
            )}
          </div>
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose} disabled={saving}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save customer'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
