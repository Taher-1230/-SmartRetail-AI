# Windows scanner and printer setup

Perform these checks with the [fictional acceptance workspace](DAY7_MANUAL_ACCEPTANCE.md). Record the Windows build, driver version, devices, media sizes and measured result.

## Keyboard-wedge scanner

1. Plug the USB scanner into the shop PC and configure USB HID Keyboard mode. Set its keyboard layout to match Windows and its terminator to Enter.
2. In a blank local text editor scan a generated label. Verify the complete barcode, hyphen and Enter. If characters differ, correct the configured keyboard layout.
3. Open POS and press F2. Scan the same label twice and expect one matching item with quantity two. Scan a label absent from the catalogue and verify a clear lookup failure while the existing cart stays intact.
4. Verify F4 focuses search, F8 focuses bill discount, F9 opens confirmation only for an eligible cart, and Escape closes confirmation. Test normal typing and the scanner with a cashier account.
5. Scan labels through the packaging normally used in the shop and from typical counter angles. Check every supported label stock and both newly generated and existing stock barcodes.

## Printers

| Output | Media and setup | Verify |
| --- | --- | --- |
| A4 invoice | A4 portrait, actual size | Store line, invoice reference, full product names, quantities, tax, tender and grand total. |
| 58 mm receipt | Use a driver form for 58 mm paper and choose 58 mm in the invoice dialog. | Paper width, readable amounts, no clipping at the left or right edge, advance and due details, feed and cutoff. |
| 80 mm receipt | Use a driver form for 80 mm paper and choose 80 mm. | Readability, width, long product descriptions and no clipped GST details. |
| 40×25 mm roll label | Set actual width and height. Calibrate the gap or mark sensor. Print one label and then two. | A single correctly aligned label per page, visible code and quiet zones, two successful scans. |
| 50×25 mm roll label | Set the matching driver form and repeat 40×25 mm checks. | No drift or blank labels between consecutive prints, printed dimensions and successful scans. |
| A4 label sheet | Verify the paper sheet against the application’s three-column layout. Use actual size. | Print on plain paper first, overlay the adhesive stock and check every row for alignment. |

1. Install the manufacturer's Windows driver. Print the Windows test page. Select the printers in SmartRetail’s **Settings → Desktop Printers** and save the preferences.
2. From an invoice or barcode preview select the matching format. Use **Print** and verify the named Windows device, actual-size scaling and media. Confirm that cancellation leaves the app responsive. If the configured device is unavailable, choose an available device explicitly.
3. Export PDFs for each format. At actual size verify dimensions using the PDF viewer. Thermal PDF pages are 58×220 mm or 80×220 mm and may span multiple pages. Driver roll length, feed and cutter behavior are workstation settings.
4. Print a disambiguating receipt using a long name and paise values. Measure the exported and physical output and compare the underlying invoice.

Software checks exercise keyboard focus and barcode entry, preview layout, and PDF generation. The OS printer dialog stays enabled. Physical Windows spooler behavior, cutter settings, label alignment and scan reliability require the shop’s devices.
