import type {
  CartItem,
  DiscountMode,
  StoreSettings,
  TaxPricingMode,
  TaxSupplyType,
} from '@/types'

function roundPaise(rupees: number): number {
  return Math.round(rupees * 100)
}

function fromPaise(paise: number): number {
  return Number((paise / 100).toFixed(2))
}

export interface PosPreviewLine {
  productId: string
  grossLine: number
  itemDiscount: number
  extraDiscountAllocated: number
  taxableValue: number
  taxAmount: number
  cgstAmount: number
  sgstAmount: number
  igstAmount: number
  lineTotal: number
  effectiveTaxRate: number
  effectiveTaxMode: TaxPricingMode
}

export interface PosPreviewTotals {
  lines: PosPreviewLine[]
  subtotal: number
  itemDiscountTotal: number
  extraDiscountAmount: number
  discountTotal: number
  taxableAmount: number
  taxAmount: number
  cgstAmount: number
  sgstAmount: number
  igstAmount: number
  grandTotal: number
  maxExtraAllowed: number
  discountError: string
}

/**
 * Mirrors backend `app.utils.tax.compute_sale_totals` using integer paise arithmetic for
 * exact preview reconciliation. The FastAPI backend remains strictly authoritative.
 */
export function computePosPreviewTotals(
  cart: CartItem[],
  settings: StoreSettings,
  discountMode: DiscountMode,
  rawExtraInput: string,
  taxSupplyType: TaxSupplyType,
): PosPreviewTotals {
  const grossPaise: number[] = []
  const itemDiscPaise: number[] = []
  const basePaise: number[] = []

  for (const item of cart) {
    const gross = roundPaise(item.product.sellingPrice * item.quantity)
    const itemDisc = Math.round((gross * item.discountPercent) / 100)
    const base = Math.max(0, gross - itemDisc)
    grossPaise.push(gross)
    itemDiscPaise.push(itemDisc)
    basePaise.push(base)
  }

  const subtotalP = grossPaise.reduce((a, b) => a + b, 0)
  const itemDiscSumP = itemDiscPaise.reduce((a, b) => a + b, 0)
  const netAfterItemP = basePaise.reduce((a, b) => a + b, 0)

  const maxExtraAllowed = discountMode === 'PERCENT' ? 100 : fromPaise(netAfterItemP)
  const trimmed = rawExtraInput.trim()
  const parsed = trimmed === '' ? 0 : Number(trimmed)
  let discountError = ''

  if (!Number.isFinite(parsed) || parsed < 0) {
    discountError = 'Bill discount cannot be negative.'
  } else if (discountMode === 'PERCENT' && parsed > 100) {
    discountError = 'Percentage discount cannot exceed 100%.'
  } else if (discountMode === 'AMOUNT' && roundPaise(parsed) > netAfterItemP) {
    discountError = `Bill discount cannot exceed ₹${fromPaise(netAfterItemP).toFixed(2)}.`
  }

  let extraP = 0
  if (discountError === '') {
    extraP =
      discountMode === 'PERCENT'
        ? Math.round((netAfterItemP * parsed) / 100)
        : Math.min(netAfterItemP, roundPaise(parsed))
  }

  // Proportional allocation with remainder reconciliation
  const allocatedExtraP = basePaise.map((b) =>
    netAfterItemP > 0 && extraP > 0 ? Math.min(b, Math.round((extraP * b) / netAfterItemP)) : 0,
  )
  let rem = extraP - allocatedExtraP.reduce((a, b) => a + b, 0)
  if (rem !== 0 && basePaise.length > 0) {
    const order = basePaise
      .map((val, idx) => ({ val, idx }))
      .sort((a, b) => b.val - a.val)
      .map((o) => o.idx)
    const step = rem > 0 ? 1 : -1
    while (rem !== 0) {
      let progressed = false
      for (const idx of order) {
        if (rem === 0) break
        const nextVal = allocatedExtraP[idx] + step
        if (nextVal >= 0 && nextVal <= basePaise[idx]) {
          allocatedExtraP[idx] = nextVal
          rem -= step
          progressed = true
        }
      }
      if (!progressed) break
    }
  }

  const lines: PosPreviewLine[] = cart.map((item, idx) => {
    const netLineP = Math.max(0, basePaise[idx] - allocatedExtraP[idx])
    const mode: TaxPricingMode =
      item.product.taxModeOverride ?? settings.taxPricingMode ?? 'EXCLUSIVE'
    const rate = settings.isGstRegistered ? item.product.taxRate ?? 0 : 0

    let taxableP = netLineP
    let taxP = 0
    let totalP = netLineP
    let cgstP = 0
    let sgstP = 0
    let igstP = 0

    if (settings.isGstRegistered) {
      if (mode === 'INCLUSIVE') {
        totalP = netLineP
        taxableP = Math.round((totalP * 100) / (100 + rate))
        taxP = totalP - taxableP
      } else {
        taxableP = netLineP
        taxP = Math.round((taxableP * rate) / 100)
        totalP = taxableP + taxP
      }

      if (taxSupplyType === 'INTER_STATE') {
        igstP = taxP
      } else {
        cgstP = Math.round(taxP / 2)
        sgstP = taxP - cgstP
      }
    }

    return {
      productId: item.product.id,
      grossLine: fromPaise(grossPaise[idx]),
      itemDiscount: fromPaise(itemDiscPaise[idx]),
      extraDiscountAllocated: fromPaise(allocatedExtraP[idx]),
      taxableValue: fromPaise(taxableP),
      taxAmount: fromPaise(taxP),
      cgstAmount: fromPaise(cgstP),
      sgstAmount: fromPaise(sgstP),
      igstAmount: fromPaise(igstP),
      lineTotal: fromPaise(totalP),
      effectiveTaxRate: rate,
      effectiveTaxMode: mode,
    }
  })

  const taxableSum = lines.reduce((s, l) => s + roundPaise(l.taxableValue), 0)
  const taxSum = lines.reduce((s, l) => s + roundPaise(l.taxAmount), 0)
  const cgstSum = lines.reduce((s, l) => s + roundPaise(l.cgstAmount), 0)
  const sgstSum = lines.reduce((s, l) => s + roundPaise(l.sgstAmount), 0)
  const igstSum = lines.reduce((s, l) => s + roundPaise(l.igstAmount), 0)
  const totalSum = lines.reduce((s, l) => s + roundPaise(l.lineTotal), 0)

  return {
    lines,
    subtotal: fromPaise(subtotalP),
    itemDiscountTotal: fromPaise(itemDiscSumP),
    extraDiscountAmount: fromPaise(extraP),
    discountTotal: fromPaise(itemDiscSumP + extraP),
    taxableAmount: fromPaise(taxableSum),
    taxAmount: fromPaise(taxSum),
    cgstAmount: fromPaise(cgstSum),
    sgstAmount: fromPaise(sgstSum),
    igstAmount: fromPaise(igstSum),
    grandTotal: fromPaise(totalSum),
    maxExtraAllowed,
    discountError,
  }
}
