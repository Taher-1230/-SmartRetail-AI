import type { LucideIcon } from 'lucide-react'
import { Card, CardContent } from '@/components/ui/card'
import { cn } from '@/utils/cn'

interface KpiCardProps {
  title: string
  value: string
  subtitle?: string
  icon: LucideIcon
  tone?: 'emerald' | 'navy' | 'amber' | 'red'
}

const TONE_CLASSES: Record<NonNullable<KpiCardProps['tone']>, string> = {
  emerald: 'bg-emerald-50 text-[#059669] border-emerald-200/80',
  navy: 'bg-slate-50 text-slate-700 border-slate-200',
  amber: 'bg-amber-50 text-amber-700 border-amber-200/80',
  red: 'bg-red-50 text-red-700 border-red-200/80',
}

export function KpiCard({ title, value, subtitle, icon: Icon, tone = 'emerald' }: KpiCardProps) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <p className="text-xs font-medium text-slate-500">{title}</p>
            <p className="tabular-nums truncate text-2xl font-semibold tracking-tight text-slate-900">
              {value}
            </p>
            {subtitle && <p className="tabular-nums text-xs text-slate-500">{subtitle}</p>}
          </div>
          <div
            className={cn(
              'flex h-9 w-9 shrink-0 items-center justify-center rounded-md border',
              TONE_CLASSES[tone],
            )}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
