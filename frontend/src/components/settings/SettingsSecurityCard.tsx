import { useRef, useState } from 'react'
import { Copy, KeyRound, Loader2, Lock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { useToast } from '@/hooks/useToast'
import { useDesktopEnvironment } from '@/runtime/desktopEnvironmentContext'
import { ApiClientError } from '@/services/apiClient'
import { authService } from '@/services/authService'
import { copyTextSafely, selectElementText } from '@/utils/clipboard'

interface SettingsSecurityCardProps {
  userEmail: string
  isAdmin: boolean
}

export function SettingsSecurityCard({ userEmail, isAdmin }: SettingsSecurityCardProps) {
  const { showToast } = useToast()
  const { isDesktop } = useDesktopEnvironment()

  // Change Password
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [changingPass, setChangingPass] = useState(false)
  const [passError, setPassError] = useState('')

  // Recovery Code Rotation (Admin + Desktop/Local Recovery)
  const [rotPassword, setRotPassword] = useState('')
  const [rotatingCode, setRotatingCode] = useState(false)
  const [rotError, setRotError] = useState('')
  const [newRecoveryCode, setNewRecoveryCode] = useState('')
  const [copyFallbackHint, setCopyFallbackHint] = useState('')
  const recoveryCodeRef = useRef<HTMLElement | null>(null)

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault()
    if (newPassword.length < 8) {
      setPassError('New password must be at least 8 characters.')
      return
    }
    if (newPassword !== confirmPassword) {
      setPassError('New passwords do not match.')
      return
    }
    setPassError('')
    setChangingPass(true)
    try {
      const res = await authService.changePassword(currentPassword, newPassword, confirmPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      showToast({
        variant: 'success',
        title: 'Password changed',
        description: res.message,
      })
    } catch (err) {
      setPassError(
        err instanceof ApiClientError ? err.message : 'Unable to change password.',
      )
    } finally {
      setChangingPass(false)
    }
  }

  const handleRegenerateRecovery = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!rotPassword) {
      setRotError('Enter your current administrator password.')
      return
    }
    setRotError('')
    setRotatingCode(true)
    try {
      const res = await authService.regenerateRecoveryCode(userEmail, rotPassword)
      setRotPassword('')
      setNewRecoveryCode(res.recoveryCode)
      showToast({
        variant: 'success',
        title: 'Recovery code regenerated',
        description: 'Store the new recovery code safely outside this computer.',
      })
    } catch (err) {
      setRotError(
        err instanceof ApiClientError ? err.message : 'Could not regenerate recovery code.',
      )
    } finally {
      setRotatingCode(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Lock className="h-4 w-4 text-[#059669]" />
          Account Password &amp; Offline Recovery Security
        </CardTitle>
        <CardDescription>
          Change your sign-in password (immediately invalidates older sessions)
          {isDesktop && isAdmin ? ' or rotate your single-use administrator recovery code.' : '.'}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={handleChangePassword} className="space-y-3">
          <p className="text-xs font-semibold text-slate-800">Change Your Password</p>
          <div className="space-y-1.5">
            <Label htmlFor="sec-cur-pass">Current Password</Label>
            <Input
              id="sec-cur-pass"
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
            />
          </div>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="sec-new-pass">New Password (min 8 chars)</Label>
              <Input
                id="sec-new-pass"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                minLength={8}
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="sec-conf-pass">Confirm New Password</Label>
              <Input
                id="sec-conf-pass"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                minLength={8}
                required
              />
            </div>
          </div>
          {passError && (
            <p className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700">
              {passError}
            </p>
          )}
          <Button type="submit" size="sm" disabled={changingPass}>
            {changingPass ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Lock className="h-3.5 w-3.5" />}
            Update Password
          </Button>
        </form>

        {isDesktop && isAdmin && (
          <div className="space-y-3 border-t border-slate-100 pt-4 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-6">
            <p className="text-xs font-semibold text-slate-800">
              Rotate Offline Admin Recovery Code
            </p>
            <p className="text-[11px] text-slate-500">
              Generating a fresh recovery code retires your previous code immediately.
            </p>
            <form onSubmit={handleRegenerateRecovery} className="space-y-2.5">
              <div className="space-y-1.5">
                <Label htmlFor="rot-admin-pass">Confirm Current Admin Password</Label>
                <Input
                  id="rot-admin-pass"
                  type="password"
                  value={rotPassword}
                  onChange={(e) => setRotPassword(e.target.value)}
                  required
                />
              </div>
              {rotError && (
                <p className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700">
                  {rotError}
                </p>
              )}
              <Button type="submit" size="sm" variant="outline" disabled={rotatingCode}>
                {rotatingCode ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <KeyRound className="h-3.5 w-3.5" />
                )}
                Generate New Recovery Code
              </Button>
            </form>

            {newRecoveryCode && (
              <div className="rounded-md border border-amber-300 bg-amber-50 p-3 text-xs space-y-2">
                <p className="font-semibold text-amber-950">
                  New Single-Use Recovery Code (shown once):
                </p>
                <div className="flex items-center justify-between gap-2 rounded border border-amber-300 bg-white px-2.5 py-1.5">
                  <code ref={recoveryCodeRef} className="select-all font-mono text-sm font-bold text-slate-900">
                    {newRecoveryCode}
                  </code>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    aria-label="Copy new recovery code"
                    onClick={async () => {
                      setCopyFallbackHint('')
                      const copied = await copyTextSafely(newRecoveryCode)
                      if (copied) {
                        showToast({ variant: 'success', title: 'Recovery code copied' })
                      } else {
                        selectElementText(recoveryCodeRef.current)
                        setCopyFallbackHint('Automatic copy failed — press Ctrl+C or write down the highlighted code.')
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
                {copyFallbackHint && (
                  <p role="alert" className="text-[11px] font-medium text-red-700">
                    {copyFallbackHint}
                  </p>
                )}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
