import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { FolderPlus, Loader2, Save, UserPlus, Users } from 'lucide-react'
import { z } from 'zod'
import { PageHeader } from '@/components/shared/PageHeader'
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
import { useToast } from '@/hooks/useToast'
import { ApiClientError } from '@/services/apiClient'
import { userService } from '@/services/userService'
import type { StoreSettings, User, UserRole } from '@/types'

const settingsSchema = z.object({
  storeName: z.string().trim().min(2, 'Store name is required'),
  ownerName: z.string().trim().min(2, 'Owner name is required'),
  gstin: z.string().trim().min(10, 'Enter a valid GSTIN'),
  address: z.string().trim().min(4, 'Address is required'),
  city: z.string().trim().min(2, 'City is required'),
  phone: z.string().trim().min(8, 'Phone number is required'),
  email: z.string().trim().email('Enter a valid email'),
  defaultReorderThreshold: z.coerce.number().int().min(1).max(100),
  gstRatePercent: z.coerce.number().min(0).max(28),
})

export function SettingsPage() {
  const { settings, user, categories, products, transactions, updateSettings, addCategory } =
    useApp()
  const { showToast } = useToast()
  const isAdmin = user?.role === 'admin'

  const [users, setUsers] = useState<User[]>([])
  const [loadingUsers, setLoadingUsers] = useState(() => isAdmin)
  const [newUserName, setNewUserName] = useState('')
  const [newUserEmail, setNewUserEmail] = useState('')
  const [newUserPassword, setNewUserPassword] = useState('')
  const [newUserRole, setNewUserRole] = useState<UserRole>('employee')
  const [creatingUser, setCreatingUser] = useState(false)
  const [userError, setUserError] = useState('')

  const [newCatName, setNewCatName] = useState('')
  const [newCatDesc, setNewCatDesc] = useState('')
  const [creatingCat, setCreatingCat] = useState(false)

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<StoreSettings>({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    resolver: zodResolver(settingsSchema) as any,
    defaultValues: settings,
  })

  useEffect(() => {
    if (!isAdmin) return
    let active = true
    userService
      .listUsers()
      .then((list) => {
        if (active) setUsers(list)
      })
      .catch(() => {
        // Handled silently on initial panel load
      })
      .finally(() => {
        if (active) setLoadingUsers(false)
      })
    return () => {
      active = false
    }
  }, [isAdmin])

  const onSave = (values: StoreSettings) => {
    updateSettings(values)
    showToast({
      variant: 'success',
      title: 'Store preferences saved',
      description: 'Updated receipt header and UI display preferences.',
    })
  }

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault()
    setUserError('')
    if (newUserName.trim().length < 2) {
      setUserError('Full name must be at least 2 characters.')
      return
    }
    if (newUserPassword.length < 8) {
      setUserError('Password must be at least 8 characters.')
      return
    }
    setCreatingUser(true)
    try {
      const created = await userService.createUser({
        name: newUserName.trim(),
        email: newUserEmail.trim().toLowerCase(),
        password: newUserPassword,
        role: newUserRole,
      })
      setUsers((prev) => [created, ...prev])
      setNewUserName('')
      setNewUserEmail('')
      setNewUserPassword('')
      setNewUserRole('employee')
      showToast({
        variant: 'success',
        title: 'User account created',
        description: `${created.name} (${created.role}) can now sign in.`,
      })
    } catch (err) {
      setUserError(
        err instanceof ApiClientError ? err.message : 'Failed to create user account.',
      )
    } finally {
      setCreatingUser(false)
    }
  }

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault()
    if (newCatName.trim().length < 2) return
    setCreatingCat(true)
    const res = await addCategory(newCatName.trim(), newCatDesc.trim() || undefined)
    setCreatingCat(false)
    if (!res.ok) {
      showToast({
        variant: 'error',
        title: 'Category creation failed',
        description: res.error ?? 'Could not create category.',
      })
      return
    }
    setNewCatName('')
    setNewCatDesc('')
    showToast({
      variant: 'success',
      title: 'Category added',
      description: `${res.data?.name ?? 'Category'} is now available for products.`,
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Store & Workspace Settings"
        description="Configure receipt display preferences, manage store staff accounts, and add product categories."
      />

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-8">
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle>Store & Receipt Display Preferences</CardTitle>
            <CardDescription>
              Saved as non-sensitive browser UI preferences for top-bar branding and printed receipts.
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            <form onSubmit={handleSubmit(onSave)} className="space-y-6">
              <div className="space-y-3">
                <p className="border-b border-slate-100 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Store Identity
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="set-store">Store Name</Label>
                    <Input id="set-store" {...register('storeName')} />
                    {errors.storeName && (
                      <p className="text-xs text-red-600">{errors.storeName.message}</p>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-owner">Owner / Manager Name</Label>
                    <Input id="set-owner" {...register('ownerName')} />
                    {errors.ownerName && (
                      <p className="text-xs text-red-600">{errors.ownerName.message}</p>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-gstin">GSTIN</Label>
                    <Input id="set-gstin" className="font-mono" {...register('gstin')} />
                    {errors.gstin && (
                      <p className="text-xs text-red-600">{errors.gstin.message}</p>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-phone">Phone</Label>
                    <Input id="set-phone" {...register('phone')} />
                    {errors.phone && (
                      <p className="text-xs text-red-600">{errors.phone.message}</p>
                    )}
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <p className="border-b border-slate-100 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Location & Contact
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5 sm:col-span-2">
                    <Label htmlFor="set-address">Street Address</Label>
                    <Input id="set-address" {...register('address')} />
                    {errors.address && (
                      <p className="text-xs text-red-600">{errors.address.message}</p>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-city">City & PIN Code</Label>
                    <Input id="set-city" {...register('city')} />
                    {errors.city && (
                      <p className="text-xs text-red-600">{errors.city.message}</p>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-email">Business Email</Label>
                    <Input id="set-email" type="email" {...register('email')} />
                    {errors.email && (
                      <p className="text-xs text-red-600">{errors.email.message}</p>
                    )}
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <p className="border-b border-slate-100 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Display Defaults
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="set-threshold">Default Reorder Threshold</Label>
                    <Input
                      id="set-threshold"
                      type="number"
                      className="tabular-nums"
                      {...register('defaultReorderThreshold')}
                    />
                  </div>

                  <div className="space-y-1.5">
                    <Label htmlFor="set-gst">GST Display Rate (%)</Label>
                    <Input
                      id="set-gst"
                      type="number"
                      step="0.5"
                      className="tabular-nums"
                      {...register('gstRatePercent')}
                    />
                  </div>
                </div>
              </div>

              <div className="flex justify-end border-t border-slate-100 pt-4">
                <Button type="submit">
                  <Save className="h-4 w-4" />
                  Save Display Preferences
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-6 lg:col-span-4">
          <Card>
            <CardHeader className="border-b border-slate-100 pb-3">
              <div className="flex items-center justify-between">
                <CardTitle>Active Session & Database</CardTitle>
                <Badge variant="default">PostgreSQL</Badge>
              </div>
              <CardDescription>Live backend session summary.</CardDescription>
            </CardHeader>
            <CardContent className="tabular-nums space-y-3 pt-4 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Signed-in User:</span>
                <span className="font-medium text-slate-900">{user?.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Access Role:</span>
                <span className="font-medium capitalize text-slate-900">{user?.role}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Active Products:</span>
                <span className="font-medium text-slate-900">{products.length} SKUs</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Categories:</span>
                <span className="font-medium text-slate-900">{categories.length}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Recorded Sales:</span>
                <span className="font-medium text-slate-900">{transactions.length} bills</span>
              </div>
            </CardContent>
          </Card>

          {isAdmin && (
            <Card>
              <CardHeader className="border-b border-slate-100 pb-3">
                <CardTitle className="flex items-center gap-2">
                  <FolderPlus className="h-4 w-4 text-[#059669]" />
                  Add Product Category
                </CardTitle>
                <CardDescription>Create a new retail category in PostgreSQL.</CardDescription>
              </CardHeader>
              <CardContent className="pt-4">
                <form onSubmit={handleCreateCategory} className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="new-cat-name">Category Name</Label>
                    <Input
                      id="new-cat-name"
                      value={newCatName}
                      onChange={(e) => setNewCatName(e.target.value)}
                      placeholder="e.g., Leather Briefcases"
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="new-cat-desc">Description (Optional)</Label>
                    <Input
                      id="new-cat-desc"
                      value={newCatDesc}
                      onChange={(e) => setNewCatDesc(e.target.value)}
                      placeholder="Short category description"
                    />
                  </div>
                  <Button type="submit" size="sm" className="w-full" disabled={creatingCat}>
                    {creatingCat ? 'Adding...' : 'Create Category'}
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Admin Staff Account Management */}
      {isAdmin && (
        <Card>
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle className="flex items-center gap-2">
              <Users className="h-4 w-4 text-[#059669]" />
              Staff & Role Management (Admin Only)
            </CardTitle>
            <CardDescription>
              Create employee or administrator accounts backed by Argon2 password hashing.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-6 pt-5 lg:grid-cols-12">
            <form onSubmit={handleCreateUser} className="space-y-4 lg:col-span-5">
              {userError && (
                <p
                  role="alert"
                  className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700"
                >
                  {userError}
                </p>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="staff-name">Full Name</Label>
                <Input
                  id="staff-name"
                  value={newUserName}
                  onChange={(e) => setNewUserName(e.target.value)}
                  placeholder="Amit Verma"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="staff-email">Email</Label>
                <Input
                  id="staff-email"
                  type="email"
                  value={newUserEmail}
                  onChange={(e) => setNewUserEmail(e.target.value)}
                  placeholder="amit@store.com"
                  required
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="staff-password">Password (min 8 chars)</Label>
                  <Input
                    id="staff-password"
                    type="password"
                    value={newUserPassword}
                    onChange={(e) => setNewUserPassword(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="staff-role">Role</Label>
                  <Select
                    value={newUserRole}
                    onValueChange={(v) => setNewUserRole(v as UserRole)}
                  >
                    <SelectTrigger id="staff-role">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="employee">Employee</SelectItem>
                      <SelectItem value="admin">Admin</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <Button type="submit" disabled={creatingUser}>
                {creatingUser ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Creating...
                  </>
                ) : (
                  <>
                    <UserPlus className="h-4 w-4" />
                    Create Staff Account
                  </>
                )}
              </Button>
            </form>

            <div className="space-y-2 lg:col-span-7">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Registered Accounts ({users.length})
              </p>
              {loadingUsers ? (
                <p className="py-4 text-xs text-slate-500">Loading staff accounts...</p>
              ) : (
                <div className="divide-y divide-slate-100 rounded-md border border-slate-200">
                  {users.map((u) => (
                    <div
                      key={u.id}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-slate-900">{u.name}</p>
                        <p className="truncate text-slate-500">{u.email}</p>
                      </div>
                      <Badge variant={u.role === 'admin' ? 'default' : 'secondary'} className="capitalize">
                        {u.role}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
