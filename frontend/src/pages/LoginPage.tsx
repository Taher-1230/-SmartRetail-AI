import { useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ArrowRightLeft, Copy, Info, KeyRound, Loader2, Lock, Sparkles, Store } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'
import { ApiClientError } from '@/services/apiClient'
import { authService } from '@/services/authService'
import { copyTextSafely, selectElementText } from '@/utils/clipboard'

export function LoginPage() {
  const { user, isBootstrapping, signIn } = useApp()
  const { showToast } = useToast()
  const { isDesktop, activeEnvironment, systemStatus, switchEnvironment } =
    useDesktopEnvironment()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Offline Recovery Code Reset UI (strictly local desktop/recovery-enabled runtime)
  const [showRecovery, setShowRecovery] = useState(false)
  const [recEmail, setRecEmail] = useState('')
  const [recCode, setRecCode] = useState('')
  const [recNewPass, setRecNewPass] = useState('')
  const [recConfirmPass, setRecConfirmPass] = useState('')
  const [recBusy, setRecBusy] = useState(false)
  const [recError, setRecError] = useState('')
  const [rotatedCode, setRotatedCode] = useState('')
  const [copyErrorHint, setCopyErrorHint] = useState('')
  const rotatedCodeRef = useRef<HTMLElement | null>(null)
  const [switchingEnv, setSwitchingEnv] = useState(false)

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

  const handleRecoverPassword = async (e: React.FormEvent) => {
    e.preventDefault()
    if (recNewPass.length < 8) {
      setRecError('New password must be at least 8 characters.')
      return
    }
    if (recNewPass !== recConfirmPass) {
      setRecError('Passwords do not match.')
      return
    }
    setRecError('')
    setRecBusy(true)
    try {
      const res = await authService.recoverPassword(recEmail, recCode, recNewPass, recConfirmPass)
      setRotatedCode(res.recoveryCode)
      setRecCode('')
      setRecNewPass('')
      setRecConfirmPass('')
      showToast({
        variant: 'success',
        title: 'Password reset completed',
        description: 'Save your newly rotated recovery code and sign in with your new password.',
      })
    } catch (err) {
      setRecError(
        err instanceof ApiClientError ? err.message : 'Invalid email or recovery code.',
      )
    } finally {
      setRecBusy(false)
    }
  }

  const canRecoverOffline = isDesktop || Boolean(systemStatus?.recoveryEnabled)

  return (
    <div className="flex min-h-screen flex-col justify-center bg-[#F8FAFC] px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-5">
        <div className="flex items-center justify-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-md bg-[#059669] text-white">
            <Store className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900">SmartRetail</h1>
            <p className="text-xs text-slate-500">
              {isDesktop
                ? 'Offline Windows Retail Management'
                : 'Retail Management & Business Intelligence'}
            </p>
          </div>
        </div>

        {isDesktop && activeEnvironment === 'demo' && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Sparkles className="h-3.5 w-3.5 text-amber-700" />
                Demo Mode — Isolated Sample Database
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={switchingEnv}
                onClick={async () => {
                  setSwitchingEnv(true)
                  setError('')
                  try {
                    await switchEnvironment('production')
                  } catch (err) {
                    setError(
                      err instanceof Error ? err.message : 'Failed to switch to Real Store Mode.',
                    )
                  } finally {
                    setSwitchingEnv(false)
                  }
                }}
                className="h-7 border-amber-400 bg-white text-[11px] text-amber-950"
              >
                <ArrowRightLeft className="h-3 w-3" /> Real Store
              </Button>
            </div>
            <p className="text-[11px] text-amber-900">
              Demo Admin: <code className="font-mono font-semibold">demo-admin@smartretail.example</code>{' '}
              / <code className="font-mono font-semibold">DemoAdmin!2026</code>
              {' · '}Demo Cashier:{' '}
              <code className="font-mono font-semibold">demo-cashier@smartretail.example</code> /{' '}
              <code className="font-mono font-semibold">DemoCashier!2026</code>
            </p>
          </div>
        )}

        <Card>
          <CardHeader className="border-b border-slate-100 pb-4">
            <div className="flex items-center justify-between">
              <CardTitle>
                {showRecovery ? 'Offline Password Recovery' : 'Sign in to Store Workspace'}
              </CardTitle>
              <Badge variant="default" className="gap-1">
                <Lock className="h-3 w-3" />
                {isDesktop ? 'Local SQLite' : 'JWT Auth'}
              </Badge>
            </div>
            <CardDescription>
              {showRecovery
                ? 'Use your single-use administrator recovery code to set a new password offline.'
                : 'Sign in with your store administrator or employee credentials.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5 pt-5">
            {!showRecovery ? (
              <>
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

                {canRecoverOffline && (
                  <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                    <button
                      type="button"
                      onClick={() => {
                        setShowRecovery(true)
                        setRecError('')
                        setRotatedCode('')
                      }}
                      className="inline-flex items-center gap-1.5 text-xs font-medium text-[#059669] hover:underline"
                    >
                      <KeyRound className="h-3.5 w-3.5" />
                      Forgot password? Use Recovery Code
                    </button>
                    {isDesktop && activeEnvironment === 'production' && (
                      <button
                        type="button"
                        disabled={switchingEnv}
                        onClick={async () => {
                          setSwitchingEnv(true)
                          setError('')
                          try {
                            await switchEnvironment('demo')
                          } catch (err) {
                            setError(
                              err instanceof Error
                                ? err.message
                                : 'Failed to launch Demo Mode.',
                            )
                          } finally {
                            setSwitchingEnv(false)
                          }
                        }}
                        className="text-xs font-medium text-slate-500 hover:text-slate-800 disabled:opacity-50"
                      >
                        {switchingEnv ? 'Switching to Demo...' : 'Try Demo Mode'}
                      </button>
                    )}
                  </div>
                )}

                {!isDesktop && (
                  <div className="flex items-start gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <p className="leading-relaxed">
                      Initial store admin accounts are provisioned via{' '}
                      <code className="font-mono text-slate-800">backend/scripts/create_admin.py</code>.
                      Session tokens are stored in secure <code className="font-mono">HttpOnly</code>{' '}
                      cookies rather than <code className="font-mono">localStorage</code>.
                    </p>
                  </div>
                )}
              </>
            ) : (
              <div className="space-y-4">
                {rotatedCode ? (
                  <div className="space-y-3 rounded-md border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
                    <p className="font-semibold">
                      Password updated! Save your rotated next-use recovery code:
                    </p>
                    <div className="flex items-center justify-between gap-2 rounded border border-amber-300 bg-white px-3 py-2">
                      <code ref={rotatedCodeRef} className="select-all font-mono text-sm font-bold text-slate-900">
                        {rotatedCode}
                      </code>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        aria-label="Copy rotated recovery code"
                        onClick={async () => {
                          setCopyErrorHint('')
                          const copied = await copyTextSafely(rotatedCode)
                          if (copied) {
                            showToast({ variant: 'success', title: 'New recovery code copied' })
                          } else {
                            selectElementText(rotatedCodeRef.current)
                            setCopyErrorHint('Automatic copy failed — press Ctrl+C or write down the highlighted code.')
                            showToast({
                              variant: 'error',
                              title: 'Copy failed — manual backup required',
                              description: 'Select the highlighted recovery code and press Ctrl+C.',
                            })
                          }
                        }}
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                    {copyErrorHint && (
                      <p role="alert" className="text-[11px] font-medium text-red-700">
                        {copyErrorHint}
                      </p>
                    )}
                    <Button
                      type="button"
                      className="w-full"
                      onClick={() => {
                        setShowRecovery(false)
                        setRotatedCode('')
                      }}
                    >
                      Return to Sign In
                    </Button>
                  </div>
                ) : (
                  <form onSubmit={handleRecoverPassword} className="space-y-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="rec-email">Administrator Email</Label>
                      <Input
                        id="rec-email"
                        type="email"
                        value={recEmail}
                        onChange={(e) => setRecEmail(e.target.value)}
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="rec-code">Single-Use Recovery Code</Label>
                      <Input
                        id="rec-code"
                        value={recCode}
                        onChange={(e) => setRecCode(e.target.value.toUpperCase())}
                        placeholder="SR-XXXX-XXXX-XXXX-XXXX"
                        className="font-mono"
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="rec-pass">New Password (min 8 chars)</Label>
                      <Input
                        id="rec-pass"
                        type="password"
                        value={recNewPass}
                        onChange={(e) => setRecNewPass(e.target.value)}
                        minLength={8}
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="rec-confirm">Confirm New Password</Label>
                      <Input
                        id="rec-confirm"
                        type="password"
                        value={recConfirmPass}
                        onChange={(e) => setRecConfirmPass(e.target.value)}
                        minLength={8}
                        required
                      />
                    </div>

                    {recError && (
                      <p
                        className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-700"
                        role="alert"
                      >
                        {recError}
                      </p>
                    )}

                    <div className="flex gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        className="flex-1"
                        onClick={() => setShowRecovery(false)}
                      >
                        Back
                      </Button>
                      <Button type="submit" className="flex-1" disabled={recBusy}>
                        {recBusy ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          'Reset Password'
                        )}
                      </Button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
