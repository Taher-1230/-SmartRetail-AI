import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Info, ShieldAlert, Store, UserCheck } from 'lucide-react'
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
import { useApp } from '@/hooks/useApp'
import { DEMO_ACCOUNTS } from '@/services/authService'
import type { DemoUser } from '@/types'

export function LoginPage() {
  const { user, signInDemo } = useApp()
  const navigate = useNavigate()
  const [email, setEmail] = useState('owner@smartretail.demo')
  const [role, setRole] = useState<DemoUser['role']>('Store Owner')
  const [error, setError] = useState('')

  if (user) {
    return <Navigate to="/" replace />
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim() || !email.includes('@')) {
      setError('Enter any valid-looking demo email address to continue.')
      return
    }
    setError('')
    signInDemo(email, role)
    navigate('/')
  }

  const handleQuickLogin = (account: DemoUser) => {
    signInDemo(account.email, account.role)
    navigate('/')
  }

  return (
    <div className="flex min-h-screen flex-col justify-center bg-[#F8FAFC] px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-5">
        <div className="flex items-center justify-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-[#059669] text-white">
            <Store className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">SmartRetail AI</h1>
            <p className="text-xs text-slate-500">
              Retail Management & Business Intelligence
            </p>
          </div>
        </div>

        {/* Explicit Demo Auth Notice */}
        <div
          role="note"
          className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
          <div>
            <p className="font-semibold">Demo Authentication Only (Day 1 Frontend)</p>
            <p className="mt-0.5 leading-relaxed text-amber-800">
              No password verification or production security is active. Session state is stored
              locally in your browser for demonstration purposes.
            </p>
          </div>
        </div>

        <Card>
          <CardHeader className="border-b border-slate-100 pb-4">
            <div className="flex items-center justify-between">
              <CardTitle>Sign in to Store Workspace</CardTitle>
              <Badge variant="secondary">Demo Mode</Badge>
            </div>
            <CardDescription>
              Use the demo form below or select a preconfigured store role.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5 pt-5">
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="demo-email">Demo Email</Label>
                <Input
                  id="demo-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="owner@smartretail.demo"
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="demo-role">Demo Role</Label>
                <Select
                  value={role}
                  onValueChange={(val) => setRole(val as DemoUser['role'])}
                >
                  <SelectTrigger id="demo-role">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="Store Owner">Store Owner</SelectItem>
                    <SelectItem value="Store Manager">Store Manager</SelectItem>
                    <SelectItem value="POS Cashier">POS Cashier</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              {error && (
                <p className="text-xs font-medium text-red-600" role="alert">
                  {error}
                </p>
              )}

              <Button type="submit" className="w-full">
                Enter Demo Workspace
              </Button>
            </form>

            <div className="border-t border-slate-100 pt-4">
              <div className="mb-2.5 flex items-center gap-1.5 text-xs font-medium text-slate-600">
                <Info className="h-3.5 w-3.5 text-slate-400" />
                Quick One-Click Demo Personas
              </div>
              <div className="grid gap-2">
                {DEMO_ACCOUNTS.map((account) => (
                  <button
                    key={account.id}
                    type="button"
                    onClick={() => handleQuickLogin(account)}
                    className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2 text-left transition-colors hover:border-[#059669]/50 hover:bg-emerald-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600"
                  >
                    <div>
                      <p className="text-xs font-semibold text-slate-900">{account.name}</p>
                      <p className="text-[11px] text-slate-500">{account.email}</p>
                    </div>
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-[#059669]">
                      <UserCheck className="h-3.5 w-3.5" />
                      {account.role}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
