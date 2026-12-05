type ReportRow = Array<string | number>

function csvCell(value: string | number): string {
  const raw = String(value)
  const safe = /^[\s]*[=+\-@]/.test(raw) || /^[\t\r\n]/.test(raw) ? "'" + raw : raw
  return '"' + safe.replace(/"/g, '""') + '"'
}

export function downloadBusinessCsv(filename: string, rows: ReportRow[]): void {
  const blob = new Blob(['\uFEFF', rows.map((row) => row.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function downloadBusinessPdf(
  filename: string, title: string, context: string[], headings: string[], rows: ReportRow[],
): Promise<void> {
  const { jsPDF } = await import('jspdf')
  const doc = new jsPDF({ orientation: 'landscape' })
  const width = doc.internal.pageSize.getWidth() - 24
  const colWidth = width / headings.length
  const bottom = doc.internal.pageSize.getHeight() - 14
  let y = 16

  function heading() {
    doc.setFontSize(15)
    doc.text(title, 12, y)
    y += 7
    doc.setFontSize(10)
    for (const line of context) {
      const wrapped = doc.splitTextToSize(line, width) as string[]
      doc.text(wrapped, 12, y)
      y += wrapped.length * 4.5
    }
    y += 4
    doc.setFont('helvetica', 'bold')
    headings.forEach((label, index) => doc.text(label, 12 + colWidth * index, y))
    doc.setFont('helvetica', 'normal')
    y += 5
  }

  heading()
  for (const row of rows) {
    const cells = row.map((value) => doc.splitTextToSize(String(value), colWidth - 3) as string[])
    const height = 4.5 * Math.max(...cells.map((cell) => cell.length)) + 2
    if (y + height > bottom) {
      doc.addPage()
      y = 16
      heading()
    }
    cells.forEach((cell, index) => doc.text(cell, 12 + colWidth * index, y))
    y += height
  }
  doc.save(filename)
}
