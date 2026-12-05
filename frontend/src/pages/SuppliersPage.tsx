import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, Edit2, History, Loader2, Plus, Search } from 'lucide-react'
import { EmptyState } from '@/components/shared/EmptyState'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input, Label } from '@/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { supplierService } from '@/services/supplierService'
import type { Purchase, Supplier } from '@/types'
import { formatIndianDate, formatINR } from '@/utils/formatters'

export function SuppliersPage() {
  const { user } = useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'

  const [suppliers, setSuppliers] = useState<Supplier[]>([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Supplier | null>(null)
  const [name, setName] = useState('')
  const [contactPerson, setContactPerson] = useState('')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [address, setAddress] = useState('')
  const [gstin, setGstin] = useState('')
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState('')

  const [historySupplier, setHistorySupplier] = useState<Supplier | null>(null)
  const [historyRows, setHistoryRows] = useState<Purchase[]>([])
  const [loadingHistory, setLoadingHistory] = useState(false)

  useEffect(() => {
    let cancelled = false
    supplierService
      .listSuppliers()
      .then((list) => {
        if (!cancelled) {
          setSuppliers(list)
          setError('')
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiClientError ? err.message : 'Unable to load suppliers.')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return suppliers
    return suppliers.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.contactPerson.toLowerCase().includes(q) ||
        s.phone.toLowerCase().includes(q) ||
        (s.gstin ?? '').toLowerCase().includes(q),
    )
  }, [suppliers, query])

  const openCreate = () => {
    setEditing(null)
    setName('')
    setContactPerson('')
    setPhone('')
    setEmail('')
    setAddress('')
    setGstin('')
    setFormError('')
    setFormOpen(true)
  }

  const openEdit = (sup: Supplier) => {
    setEditing(sup)
    setName(sup.name)
    setContactPerson(sup.contactPerson)
    setPhone(sup.phone)
    setEmail(sup.email ?? '')
    setAddress(sup.address)
    setGstin(sup.gstin ?? '')
    setFormError('')
    setFormOpen(true)
  }

  const openHistory = async (sup: Supplier) => {
    setHistorySupplier(sup)
    setLoadingHistory(true)
    try {
      const rows = await supplierService.listSupplierPurchases(sup.id)
      setHistoryRows(rows)
    } catch {
      setHistoryRows([])
    } finally {
      setLoadingHistory(false)
    }
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormError('')
    setSaving(true)
    try {
      if (editing) {
        const updated = await supplierService.updateSupplier(editing.id, {
          name,
          contactPerson,
          phone,
          email: email.trim() || null,
          address,
          gstin: gstin.trim() || null,
        })
        setSuppliers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
        showToast({ variant: 'success', title: 'Supplier updated', description: updated.name })
      } else {
        const created = await supplierService.createSupplier({
          name,
          contactPerson,
          phone,
          email: email.trim() || null,
          address,
          gstin: gstin.trim() || null,
        })
        setSuppliers((prev) => [created, ...prev])
        showToast({ variant: 'success', title: 'Supplier added', description: created.name })
      }
      setFormOpen(false)
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : 'Could not save supplier.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Suppliers Directory"
        description="Manage wholesale vendors, GSTIN records, contact information, and purchase histories."
        actions={
          isAdmin ? (
            <Button onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Add Supplier
            </Button>
          ) : undefined
        }
      />

      {error && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <Card>
        <CardContent className="p-4">
          <div className="relative max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search suppliers by name, contact, phone, or GSTIN..."
              className="pl-9"
            />
          </div>
        </CardContent>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center p-8 text-xs text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Loading suppliers...
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={Building2}
              title="No suppliers recorded"
              description="Add wholesale vendors before recording purchase drafts and stock receipts."
            />
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Supplier Name</TableHead>
                <TableHead>Contact Person</TableHead>
                <TableHead>Phone / Email</TableHead>
                <TableHead>GSTIN</TableHead>
                <TableHead className="text-right">Orders</TableHead>
                {isAdmin && <TableHead className="text-right">Actions</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.map((sup) => (
                <TableRow key={sup.id}>
                  <TableCell>
                    <p className="font-medium text-slate-900">{sup.name}</p>
                    {sup.address && <p className="text-xs text-slate-500">{sup.address}</p>}
                  </TableCell>
                  <TableCell className="text-xs text-slate-700">
                    {sup.contactPerson || '—'}
                  </TableCell>
                  <TableCell className="text-xs text-slate-600">
                    <p>{sup.phone || '—'}</p>
                    {sup.email && <p className="text-[11px] text-slate-400">{sup.email}</p>}
                  </TableCell>
                  <TableCell className="font-mono text-xs text-slate-700">
                    {sup.gstin || 'Unregistered'}
                  </TableCell>
                  <TableCell className="tabular-nums text-right">
                    <Badge variant="secondary">{sup.purchaseCount}</Badge>
                  </TableCell>
                  {isAdmin && (
                    <TableCell className="whitespace-nowrap text-right">
                      <div className="inline-flex items-center gap-1">
                        <Link className="text-xs font-semibold text-emerald-800 underline" to={'/suppliers/' + sup.id + '/account'}>Account</Link>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Purchase history for ${sup.name}`}
                          onClick={() => void openHistory(sup)}
                        >
                          <History className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Edit ${sup.name}`}
                          onClick={() => openEdit(sup)}
                        >
                          <Edit2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Dialog open={formOpen} onOpenChange={setFormOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{editing ? 'Edit Supplier' : 'Add Supplier'}</DialogTitle>
            <DialogDescription>
              Store verified vendor details in your store database for purchase orders and stock receipts.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSave} className="space-y-4">
            {formError && (
              <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                {formError}
              </p>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="sup-name">Supplier Name</Label>
                <Input id="sup-name" value={name} onChange={(e) => setName(e.target.value)} required />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sup-contact">Contact Person</Label>
                <Input id="sup-contact" value={contactPerson} onChange={(e) => setContactPerson(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sup-phone">Phone</Label>
                <Input id="sup-phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sup-email">Email</Label>
                <Input id="sup-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="sup-gstin">GSTIN (Optional)</Label>
                <Input id="sup-gstin" className="font-mono uppercase" value={gstin} onChange={(e) => setGstin(e.target.value)} />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <Label htmlFor="sup-address">Address</Label>
                <Input id="sup-address" value={address} onChange={(e) => setAddress(e.target.value)} />
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setFormOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save Supplier
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(historySupplier)} onOpenChange={(o) => { if (!o) setHistorySupplier(null) }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Purchase History — {historySupplier?.name}</DialogTitle>
            <DialogDescription>Confirmed and draft supplier purchase records.</DialogDescription>
          </DialogHeader>
          {loadingHistory ? (
            <p className="py-6 text-center text-xs text-slate-500">Loading purchase history...</p>
          ) : historyRows.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No purchase orders recorded for this supplier.</p>
          ) : (
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 border rounded-md">
              {historyRows.map((po) => (
                <div key={po.id} className="flex items-center justify-between px-3 py-2 text-xs">
                  <div>
                    <p className="font-mono font-semibold text-slate-900">{po.purchaseRef}</p>
                    <p className="text-slate-500">
                      {formatIndianDate(po.purchaseDate)}
                      {po.supplierInvoiceNumber ? ` · Inv ${po.supplierInvoiceNumber}` : ''}
                    </p>
                  </div>
                  <div className="text-right">
                    <Badge variant={po.status === 'CONFIRMED' ? 'default' : 'secondary'}>
                      {po.status}
                    </Badge>
                    <p className="mt-1 tabular-nums font-semibold text-slate-900">
                      {formatINR(po.totalAmount)}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}
