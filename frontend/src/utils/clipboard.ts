import { desktopBridge } from '@/runtime/desktopBridge'

/**
 * Copies sensitive text (such as a single-use recovery code) without logging it.
 * Uses the scoped Electron IPC bridge when running on desktop, or Web Clipboard API otherwise.
 */
export async function copyTextSafely(text: string): Promise<boolean> {
  if (!text) return false

  if (desktopBridge.isDesktop() && window.smartretailDesktop?.copyText) {
    return desktopBridge.copyText(text)
  }

  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      return false
    }
  }

  return false
}

/**
 * Highlights a DOM element's text range so the operator can press Ctrl+C if OS clipboard access fails.
 */
export function selectElementText(element: HTMLElement | null): void {
  if (!element || typeof window === 'undefined') return
  try {
    const selection = window.getSelection()
    if (!selection) return
    const range = document.createRange()
    range.selectNodeContents(element)
    selection.removeAllRanges()
    selection.addRange(range)
  } catch {
    // Ignore selection errors in restricted environments
  }
}
