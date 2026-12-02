import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { Info, Loader2, Lock, Store } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { useApp } from '@/hooks/useApp'

export function LoginPage() {
  const { user, isBootstrapping, signIn } = useApp()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F8FAFC] text-slate-600">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-[#059669]" />
          Checking session...
        </div>
      </div>
    )
  }

  if (user) {
    return <Navigate to="/" replace />
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email.trim() || !email.includes('@')) {
      setError('Please enter a valid email address.')
      return
    }
    if (!password) {
      setError('Please enter your password.')
      return
    }

    setError('')
    setIsSubmitting(true)
    const res = await signIn(email, password)
    setIsSubmitting(false)

    if (!res.ok) {
      setError(res.error ?? 'Authentication failed.')
      return
    }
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

        <Card>
          <CardHeader className="border-b border-slate-100 pb-4">
            <div className="flex items-center justify-between">
              <CardTitle>Sign in to Store Workspace</CardTitle>
              <Badge variant="default" className="gap-1">
                <Lock className="h-3 w-3" />
                JWT Auth
              </Badge>
            </div>
            <CardDescription>
              Sign in with your store administrator or employee credentials.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5 pt-5">
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="login-email">Email Address</Label>
                <Input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@store.com"
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="login-password">Password</Label>
                <Input
                  id="login-password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
              </div>

              {error && (
                <p
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                  role="alert"
                >
                  {error}
                </p>
              )}

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Signing In...
                  </>
                ) : (
                  'Sign In'
                )}
              </Button>
            </form>

            <div className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              <p className="leading-relaxed">
                Initial store admin accounts are provisioned via{' '}
                <code className="font-mono text-slate-800">backend/scripts/create_admin.py</code>.
                Session tokens are stored in secure <code className="font-mono">HttpOnly</code>{' '}
                cookies rather than <code className="font-mono">localStorage</code>.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
