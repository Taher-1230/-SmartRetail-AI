import { useEffect, useRef } from 'react'
import JsBarcode from 'jsbarcode'

interface BarcodePreviewProps {
  value: string
  height?: number
  width?: number
  fontSize?: number
  displayValue?: boolean
  className?: string
}

/**
 * Renders a scannable Code 128 SVG barcode using JsBarcode.
 */
export function BarcodePreview({
  value,
  height = 42,
  width = 1.6,
  fontSize = 11,
  displayValue = true,
  className = '',
}: BarcodePreviewProps) {
  const svgRef = useRef<SVGSVGElement | null>(null)
  const trimmed = value.trim()

  useEffect(() => {
    const svgEl = svgRef.current
    if (!svgEl || !trimmed) return
    try {
      JsBarcode(svgEl, trimmed, {
        format: 'CODE128',
        displayValue,
        height,
        width,
        fontSize,
        margin: 4,
        background: '#ffffff',
        lineColor: '#0f172a',
      })
    } catch {
      // Fallback gracefully in environments without full SVG geometry (e.g., jsdom)
    }
  }, [trimmed, height, width, fontSize, displayValue])

  if (!trimmed) {
    return (
      <div
        className={`flex h-14 items-center justify-center rounded border border-dashed border-slate-200 bg-slate-50 px-3 text-xs text-slate-400 ${className}`}
      >
        Enter or generate a Code 128 barcode to preview
      </div>
    )
  }

  return (
    <div
      className={`inline-flex flex-col items-center justify-center rounded border border-slate-200 bg-white px-2 py-1 ${className}`}
    >
      <svg ref={svgRef} aria-label={`Code 128 barcode ${trimmed}`} className="max-w-full" />
      <span className="sr-only font-mono text-[11px]">{trimmed}</span>
    </div>
  )
}
