const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
})

const inrPreciseFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const indianNumberFormatter = new Intl.NumberFormat('en-IN')
const businessTimeZone = 'Asia/Kolkata'

function parseIsoTimestamp(iso: string): Date {
  return new Date(iso.includes('T') && !/(Z|[+-][0-9]{2}:[0-9]{2})$/i.test(iso) ? iso + 'Z' : iso)
}

export function businessToday(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: businessTimeZone, dateStyle: 'short' }).format(new Date())
}

/**
 * Formats an amount in Indian Rupees (e.g., ₹1,24,500).
 */
export function formatINR(amount: number, showDecimals = false): string {
  const safe = Number.isFinite(amount) ? amount : 0
  return showDecimals ? inrPreciseFormatter.format(safe) : inrFormatter.format(Math.round(safe))
}

/**
 * Formats a compact Indian currency string for chart axes (e.g., ₹1.2L, ₹45K).
 */
export function formatCompactINR(amount: number): string {
  if (Math.abs(amount) >= 100000) {
    return `₹${(amount / 100000).toFixed(1)}L`
  }
  if (Math.abs(amount) >= 1000) {
    return `₹${(amount / 1000).toFixed(0)}K`
  }
  return `₹${Math.round(amount)}`
}

/**
 * Formats plain numbers using the Indian numbering system (lakhs/crores).
 */
export function formatIndianNumber(value: number): string {
  return indianNumberFormatter.format(value)
}

/**
 * Formats an ISO timestamp in Indian style (e.g., 01 Dec 2026).
 */
export function formatIndianDate(isoString: string): string {
  const date = parseIsoTimestamp(isoString)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: businessTimeZone,
  }).format(date)
}

/**
 * Formats an ISO timestamp with date and 12-hour Indian time (e.g., 01 Dec 2026, 04:15 pm).
 */
export function formatIndianDateTime(isoString: string): string {
  const date = parseIsoTimestamp(isoString)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
    timeZone: businessTimeZone,
  }).format(date)
}

/**
 * Formats an ISO date into short chart axis format (e.g., 01 Dec).
 */
export function formatShortChartDate(isoString: string): string {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
  }).format(date)
}
