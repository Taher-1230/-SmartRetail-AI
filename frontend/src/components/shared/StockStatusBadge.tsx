import { Badge } from '@/components/ui/badge'
import type { StockStatus } from '@/types'

const STATUS_CONFIG: Record<
  StockStatus,
  { label: string; variant: 'default' | 'warning' | 'destructive' }
> = {
  in_stock: { label: 'In Stock', variant: 'default' },
  low_stock: { label: 'Low Stock', variant: 'warning' },
  out_of_stock: { label: 'Out of Stock', variant: 'destructive' },
}

export function StockStatusBadge({ status }: { status: StockStatus }) {
  const cfg = STATUS_CONFIG[status]
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>
}
