import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { RotateCcw, Save, ShieldAlert } from 'lucide-react'
import { z } from 'zod'
import { ConfirmDialog } from '@/components/shared/ConfirmDialog'
import { PageHeader } from '@/components/shared/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/input'
import { useApp } from '@/hooks/useApp'
import { useToast } from '@/hooks/useToast'
import type { StoreSettings } from '@/types'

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
  const { settings, user, products, transactions, updateSettings, resetDemoData } = useApp()
  const { showToast } = useToast()
  const [confirmResetOpen, setConfirmResetOpen] = useState(false)

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<StoreSettings>({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    resolver: zodResolver(settingsSchema) as any,
    defaultValues: settings,
  })

  const onSave = (values: StoreSettings) => {
    updateSettings(values)
    showToast({
      variant: 'success',
      title: 'Store settings saved',
      description: 'Updated business profile and GST billing defaults.',
    })
  }

  const handleResetConfirm = () => {
    const restored = resetDemoData()
    reset(restored.settings)
    showToast({
      variant: 'info',
      title: 'Demo data reset',
      description: 'Restored initial 32 products and 90 days of mock retail transactions.',
    })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Store & Workspace Settings"
        description="Configure Indian GST billing defaults, store metadata, and local demo persistence."
      />

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-8">
          <CardHeader className="border-b border-slate-100 pb-4">
            <CardTitle>Business & GST Profile</CardTitle>
            <CardDescription>
              Displayed on the top navigation bar and printed on POS customer receipts.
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
                  Billing & Inventory Defaults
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
                    <Label htmlFor="set-gst">Default POS GST Rate (%)</Label>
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
                  Save Store Settings
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-6 lg:col-span-4">
          <Card>
            <CardHeader className="border-b border-slate-100 pb-3">
              <div className="flex items-center justify-between">
                <CardTitle>Demo Session & Storage</CardTitle>
                <Badge variant="secondary">LocalStorage</Badge>
              </div>
              <CardDescription>Current browser-persisted state summary.</CardDescription>
            </CardHeader>
            <CardContent className="tabular-nums space-y-3 pt-4 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Signed-in User:</span>
                <span className="font-medium text-slate-900">{user?.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Demo Role:</span>
                <span className="font-medium text-slate-900">{user?.role}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Active Products:</span>
                <span className="font-medium text-slate-900">{products.length} SKUs</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Stored Transactions:</span>
                <span className="font-medium text-slate-900">{transactions.length} bills</span>
              </div>
            </CardContent>
          </Card>

          <Card className="border-red-200">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-red-700">
                <ShieldAlert className="h-4 w-4" />
                Reset Demo Data
              </CardTitle>
              <CardDescription>
                Clear local changes and restore the original 32-product Indian retail dataset.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button
                type="button"
                variant="destructive"
                className="w-full"
                onClick={() => setConfirmResetOpen(true)}
              >
                <RotateCcw className="h-4 w-4" />
                Reset Demo Data
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      <ConfirmDialog
        open={confirmResetOpen}
        onOpenChange={setConfirmResetOpen}
        title="Reset All Demo Data?"
        description="This will erase any custom products, stock adjustments, POS bills, and settings stored in your browser and restore the initial 90-day demo dataset."
        confirmLabel="Yes, Reset Demo Data"
        onConfirm={handleResetConfirm}
      />
    </div>
  )
}
