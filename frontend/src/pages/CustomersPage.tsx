import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CreditSettingsDialog } from '@/components/business/CreditSettingsDialog'
import { CustomerDialog } from '@/components/business/CustomerDialog'
import { ReconciliationDialog } from '@/components/business/ReconciliationDialog'
import { PageHeader } from '@/components/shared/PageHeader'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { businessService, creditPolicies, type Customer } from '@/services/businessService'
import { formatINR } from '@/utils/formatters'

const pageSize = 40

export function CustomersPage() {
  const { user } = useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'
  const [customers, setCustomers] = useState<Customer[]>([])
  const [query, setQuery] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const [page, setPage] = useState(0)
  const [update, setUpdate] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [dialog, setDialog] = useState<{ customer?: Customer } | null>(null)
  const [settings, setSettings] = useState(false)
  const [reconciling, setReconciling] = useState<Customer | null>(null)

  useEffect(() => {
    const request = new AbortController()
    const search = window.setTimeout(() => {
      setLoading(true)
      setError('')
      void businessService.customers(query, includeInactive, pageSize, page * pageSize, request.signal).then(
        (rows) => { if (!request.signal.aborted) setCustomers(rows) },
        (cause: unknown) => {
          if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to load customers.')
        },
      ).finally(() => { if (!request.signal.aborted) setLoading(false) })
    }, 150)
    return () => { window.clearTimeout(search); request.abort() }
  }, [query, includeInactive, page, update])

  function saved(customer: Customer) {
    setDialog(null)
    setUpdate((value) => value + 1)
    showToast({
      variant: customer.duplicatePhone ? 'info' : 'success',
      title: 'Customer saved',
      description: customer.duplicatePhone ? 'Another active customer uses this phone number.' : customer.reference,
    })
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Customers" description="Find customer records and manage their billing details." actions={
        <>
          {isAdmin && <Button variant="outline" onClick={() => setSettings(true)}>Business settings</Button>}
          <Button onClick={() => setDialog({})}>New customer</Button>
        </>
      } />
      <div className="flex flex-wrap items-center gap-3">
        <Input
          className="max-w-sm" aria-label="Search customers" placeholder="Search name, mobile number or customer ID"
          value={query} onChange={(event) => { setPage(0); setQuery(event.target.value) }}
        />
        {isAdmin && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={includeInactive} onChange={(event) => { setPage(0); setIncludeInactive(event.target.checked) }} /> Include inactive customers</label>}
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <Card className="overflow-x-auto">
        <Table>
          <TableHeader><TableRow><TableHead>Customer</TableHead><TableHead>Mobile</TableHead><TableHead>Type</TableHead><TableHead>Credit policy</TableHead>{isAdmin && <TableHead>Actions</TableHead>}</TableRow></TableHeader>
          <TableBody>
            {customers.map((customer) => (
              <TableRow key={customer.id}>
                <TableCell><p className="font-medium">{customer.name}</p><p className="text-xs text-slate-500">{customer.reference}{customer.isActive ? '' : ' · Inactive'}</p></TableCell>
                <TableCell>{customer.phone}</TableCell>
                <TableCell>{customer.customerType === 'WHOLESALE' ? 'Wholesale' : 'Retail'}</TableCell>
                <TableCell>{customer.creditPolicy ? creditPolicies[customer.creditPolicy] : '—'}{customer.creditLimit ? ' · ' + formatINR(Number(customer.creditLimit), true) : ''}</TableCell>
                {isAdmin && <TableCell><div className="flex flex-wrap items-center gap-2">
                  <Button size="sm" variant="outline" onClick={() => setDialog({ customer })}>Edit</Button>
                  <Button size="sm" variant="ghost" onClick={() => setReconciling(customer)}>Opening balance</Button>
                  <Link className="text-sm font-medium text-emerald-800 underline" to={'/udhaar?customerId=' + customer.id}>Statement</Link>
                </div></TableCell>}
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {loading && <p role="status" className="p-3 text-sm text-slate-600">Loading customers…</p>}
        {!loading && !error && customers.length === 0 && <p className="p-3 text-sm text-slate-600">No matching customers.</p>}
      </Card>
      {(page > 0 || customers.length === pageSize) && (
        <div className="flex justify-end gap-2">
          <Button variant="outline" disabled={loading || page === 0} onClick={() => setPage((value) => value - 1)}>Previous</Button>
          <Button variant="outline" disabled={loading || customers.length < pageSize} onClick={() => setPage((value) => value + 1)}>Next</Button>
        </div>
      )}
      {dialog && <CustomerDialog customer={dialog.customer} isAdmin={isAdmin} onClose={() => setDialog(null)} onSaved={saved} />}
      {settings && <CreditSettingsDialog onClose={() => setSettings(false)} />}
      {reconciling && <ReconciliationDialog target={{ customerId: reconciling.id }} label={reconciling.name} onClose={() => setReconciling(null)} />}
    </div>
  )
}
