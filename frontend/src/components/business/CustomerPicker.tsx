import { useEffect, useState } from 'react'
import { CustomerDialog } from '@/components/business/CustomerDialog'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useToast } from '@/hooks/useToast'
import { businessService, type Customer } from '@/services/businessService'

interface Props {
  isAdmin: boolean
  allowCreate?: boolean
  onClose: () => void
  onSelect: (value: Customer) => void
}

export function CustomerPicker({ isAdmin, allowCreate = false, onClose, onSelect }: Props) {
  const [query, setQuery] = useState('')
  const [matches, setMatches] = useState<Customer[]>([])
  const [error, setError] = useState('')
  const [creating, setCreating] = useState(false)
  const { showToast } = useToast()

  useEffect(() => {
    const request = new AbortController()
    const timer = window.setTimeout(() => {
      setError('')
      void businessService.customers(query, false, 20, 0, request.signal).then(
        (rows) => { if (!request.signal.aborted) setMatches(rows) },
        (cause: unknown) => {
          if (!request.signal.aborted) setError(cause instanceof Error ? cause.message : 'Unable to search for customers.')
        },
      )
    }, 120)
    return () => { window.clearTimeout(timer); request.abort() }
  }, [query])

  if (creating) {
    return <CustomerDialog customer={undefined} isAdmin={isAdmin} onClose={() => setCreating(false)} onSaved={(saved) => {
      if (saved.duplicatePhone) showToast({ variant: 'info', title: 'Shared mobile number', description: 'Another active customer uses this number.' })
      onSelect(saved)
    }} />
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Select customer</DialogTitle>
          <DialogDescription>Search by name, mobile number or customer ID.</DialogDescription>
        </DialogHeader>
        <Input aria-label="Find customer" value={query} onChange={(event) => setQuery(event.target.value)} />
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <ul className="max-h-72 space-y-1 overflow-auto">
          {matches.map((match) => (
            <li key={match.id}>
              <button type="button" className="w-full rounded border border-slate-200 p-2 text-left text-sm hover:border-emerald-600" onClick={() => onSelect(match)}>
                <strong>{match.name}</strong>
                <span className="block text-xs text-slate-600">{match.phone} · {match.reference}</span>
              </button>
            </li>
          ))}
        </ul>
        {allowCreate && <Button type="button" variant="outline" onClick={() => setCreating(true)}>Quick add customer</Button>}
      </DialogContent>
    </Dialog>
  )
}
