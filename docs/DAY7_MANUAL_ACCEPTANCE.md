# SmartRetail Day 7 manual acceptance

Use fictional data in a disposable Real Store workspace. Keep a separate sheet for observed values, invoice references, printer models, and pass or fail results. Record the installer version and checksum with the sheet. Keep the recovery code and any backup files private.

## Start the isolated workspace

1. Use the Windows x64 candidate in the release report. For application acceptance without installing it, use the verified extracted application and the launcher from the repository root.

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start-day7-acceptance.ps1 -Application .\build\day7-rc2\win-unpacked\SmartRetail.exe
   ```

2. Save the printed acceptance workspace path. To resume, supply the same application executable and add `-Workspace '<printed path>'`. The launcher supplies a separate ledger root and Chromium profile. In Settings, confirm the desktop data directory matches the printed ledger root before entering any samples.
3. Choose Real Store at onboarding. Use **Janta Creation Acceptance Fixture**, **Fixture Owner**, a fictional address such as **12 Training Lane, Sample City 400001**, and **owner@acceptance.example**. Choose a new temporary password, set the prefix to **QA**, choose A4 initially, and leave GST registration off. Record the one-time recovery code privately. Close, relaunch the same workspace, and sign in while disconnected from the internet.
4. Create an employee in Settings using **cashier@acceptance.example** and a different temporary password. Use the employee account to check POS access, absence of cost and profit, and rejection of finance settings, Financial Reports, supplier settlements, and restores. Sign back in as the administrator for the financial scenario. Use the supplier purchase and finance settings controls with the administrator account.
5. Switch to Demo Mode and confirm its amber banner and sample catalogue. Return to the Real Store acceptance workspace and confirm its data directory and records. Repeat once after closing and reopening the application.

## Prepare catalogue and register

1. Add product categories **Acceptance Luggage** and **Acceptance Wedding**. Create the following active products with zero initial stock and zero GST. Generate an internal Code 128 barcode for each and record the actual generated value. Use any of the fictional fixture brand, colour and size values shown below.

| Product | SKU | Category | Brand, colour, size | Unit cost | Retail price |
| --- | --- | --- | --- | ---: | ---: |
| Cabin travel bag with expandable compartments | D7-CABIN | Acceptance Luggage | Fixture, Navy, Cabin | ₹1,000.00 | ₹1,500.00 |
| Paise test handbag | D7-HANDBAG | Acceptance Luggage | Fixture, Emerald, Medium | ₹300.00 | ₹599.99 |
| Wedding favour pouch | D7-POUCH | Acceptance Wedding | Fixture, Gold, Small | ₹100.00 | ₹250.50 |

2. Set the pouch wholesale price to ₹200.00 with a four-unit minimum in the product’s Pricing dialog. Add a tier of six units at ₹180.00 each. Set a reorder threshold of 2 for each product.
3. Add **Fixture Retail**, mobile **9500000120**, customer type Retail, with unlimited credit for the drill. Add **Fixture Wholesale**, mobile **9500000121**, type Wholesale. These are test inputs. Do not call or message them.
4. Add **Day 7 Fictional Supplier**. On the Cash Register screen enable cash tracking, then open with ₹5,000.00. Record all steps on the same India business day.
5. In Purchases receive 20 cabin bags at ₹1,000.00, 10 handbags at ₹300.00, and 20 pouches at ₹100.00. Use supplier invoice **D7-IN-001**. Enter ₹8,000.00 as the initial bank transfer and confirm the receipt. Expect total ₹25,000.00, supplier due ₹17,000.00, and physical stock 20, 10, and 20. A draft has no stock effect until confirmation.

## Bill, collect, return, and settle

1. Press **F2** and scan the cabin bag or type its barcode and press Enter. Complete a one-unit sale for ₹1,500.00 cash with ₹2,000.00 tendered. Expect ₹500.00 change. Keep this invoice reference. Open the invoice preview and test all three formats.
2. Sell one handbag by UPI with a fixed ₹20.00 bill discount. Expect ₹579.99. Confirm paise in the POS total, invoice, and transaction history.
3. Select **Fixture Retail** in POS. Sell two cabin bags for ₹3,000.00. In split payment, enter ₹1,000.00 cash and ₹500.00 UPI and leave ₹1,500.00 on Udhaar. Set a due date seven days ahead. In Udhaar open that invoice and collect ₹500.00 cash. Expect remaining credit of ₹1,000.00. Verify the collection appears separately from sales.
4. Return one resellable unit against the first cabin bag invoice. Record the actual ₹1,500.00 cash refund. Expect physical cabin bags to be 18, refund payable ₹0.00, and the split invoice balance to remain ₹1,000.00.
5. Select **Fixture Wholesale** in POS and sell six pouches by UPI. Expect ₹180.00 each and ₹1,080.00 total. The quantity tier should take precedence over the ₹200.00 wholesale price. Expect pouch stock 14.
6. Open the supplier account and record ₹2,000.00 cash against **D7-IN-001**. Expect verified payable ₹15,000.00. Download a payment voucher. Record a ₹300.00 cash expense in Packaging with the description **Fictional carrier bags**.

## Quote, reserve, cancel, and deliver

1. In Quotations and Orders create a retail quotation for **Fixture Retail** for four pouches at ₹250.50 each. Use a validity date seven days ahead and delivery four days ahead. Expect ₹1,002.00. Download the quotation PDF. A draft leaves availability 14.
2. Choose **Confirm and reserve**. Physical pouch stock stays 14 and available stock becomes 10. Check the POS availability. Record a ₹300.00 cash advance, then cancel the order with reason **Fixture cancellation** and refund it in cash. Availability returns to 14, net advance is zero and there is no invoice.
3. Create and confirm a second quotation for three pouches for **Fixture Retail**. Availability is 11 and physical stock is 14. Record a ₹200.00 UPI advance, mark ready, then create the final invoice with ₹551.50 cash. Expect one invoice of ₹751.50, fully paid after applying the ₹200.00 advance. Physical and available stock both become 11. Review the cancelled and completed histories.

## Reconcile and close

Open Financial Reports for today and compare the following. Verify transactions and supplier/credit histories before closing. Download CSV and PDF and confirm the selected date, the historical-invoice scope, and the totals.

| Measure | Expected |
| --- | ---: |
| Net sales revenue after merchandise return | ₹5,411.49 |
| Cost of goods sold | ₹3,200.00 |
| Gross profit | ₹2,211.49 |
| Operating expenses | ₹300.00 |
| Estimated operating profit | ₹1,911.49 |
| Customer receivables | ₹1,000.00 |
| Supplier payables | ₹15,000.00 |
| Refund payable and customer advances | ₹0.00 each |
| Sales and purchase GST | ₹0.00 each |
| Inventory | 18 cabin bags, 9 handbags, 11 pouches |
| Inventory valuation | ₹21,800.00 across 38 units |
| Cash received and paid | ₹3,851.50 received, ₹4,100.00 paid |
| UPI received and bank paid | ₹2,359.99 UPI received, ₹8,000.00 bank paid |
| Expected closing cash | ₹4,751.50 |
| Counted cash for the drill | ₹4,701.50 |
| Closing variance | −₹50.00 |

Net revenue is ₹3,000.00 for cabin bags after the return, ₹579.99 for the handbag, ₹1,080.00 for the wholesale pouches and ₹751.50 from delivery. Inventory value is 18 × ₹1,000.00 + 9 × ₹300.00 + 11 × ₹100.00. Cash starts at ₹5,000.00, adds ₹3,851.50 and subtracts ₹4,100.00. Journal debits must equal credits. A reported purchase balance awaiting verification remains visibly separate from the verified amount.

Close the register at ₹4,701.50 with note **Fictional variance**. Confirm the expected amount and variance in register history and repeat the read after restarting. Review Transactions, Returns, Inventory movements, Business Insights, and the dashboard for consistent counts and date labels. On this new workspace, the historical-invoice and unverified-purchase counts should be zero.

## Separate GST exercise

1. Use another new acceptance workspace. Enable GST for the fictional profile, with state code `27` and syntactic test GSTIN `27ABCDE1234F1Z5`. Keep this workspace outside the first reconciliation.
2. Create two taxable variants with 18% tax, sufficient stock and unit cost ₹700.00. Configure **Fixture Exclusive** at ₹1,000.00 with Exclusive mode and **Fixture Inclusive** at ₹1,180.00 with Inclusive mode.
3. Sell one of each in separate intra-state UPI invoices. Expect taxable value ₹1,000.00, CGST ₹90.00, SGST ₹90.00 and invoice ₹1,180.00 on each. For an inter-state invoice, expect ₹180.00 IGST and zero CGST/SGST. Check printed and PDF totals.

## Backup and recovery drill

1. In the settled GST-disabled workspace create a backup from Backup and Restore. Save the snapshot and metadata together within a controlled test folder. Note the latest invoice, stock, due balances and closed register.
2. Add an identifiable temporary category **After snapshot marker**. Restore the recorded snapshot as administrator, approve with **RESTORE**, and sign in again. Confirm the marker disappears, both financial history and expected inventory match the sheet, and the safety snapshot appears. Confirm an employee cannot perform the restore.
3. For recovery from a missing file, exit SmartRetail and use a separate copy of the disposable workspace or a new drill workspace. Rename only that workspace’s `ledger\data\smartretail.db` to a separate filename, preserving it. Keep the backup and metadata. Reopen the same workspace and expect **Database Recovery Required**. Select the verified backup and authenticate with the backup administrator. Confirm original records and re-login. A corrupt-file drill uses a disposable copy in the same way. Never practice on the future production ledger.
4. If an external-drive drill is used, eject it, reopen the store, and verify the local ledger still opens. Restore the verified backup on the test workspace after reconnecting the drive.

## Workstation and hardware sign-off

- [ ] On an isolated Windows account or VM, confirm the clean NSIS installation, shortcut, installation registration, startup, and AppData retention on uninstall.
- [ ] Install the verified v0.2.2 package in that account, create a fictional record and backup, then run the candidate installer over it. Confirm the same ledger identity, users, original transactions, and stock. Restart Windows and repeat.
- [ ] Open the application twice and confirm it focuses one window for that profile. Close and reopen after billing and after backup.
- [ ] At 1366×768, complete the forms with keyboard and mouse. Read full names, validation messages, status, horizontal table scroll, and invoice totals.
- [ ] Scan printed 40×25 mm and 50×25 mm labels with the shop’s keyboard-wedge scanner. Repeat a scan, check quantity, test a missing code, and confirm Enter termination. Use F2, F4, F8, F9, and Escape.
- [ ] Print and measure an A4 invoice, 58 mm receipt, 80 mm receipt, and both barcode sizes. Compare printed amounts and measure page scale and barcode quiet zones. Check driver orientation, receipt cutoff, and repeat-print alignment.
- [ ] Capture the Windows build, driver names, scanner model, installer hash, results and any discrepancies. See the [hardware setup guide](HARDWARE_SETUP_GUIDE.md).

## Practical 1.0.0-rc.2 retest checklist

Use this quick checklist during operator acceptance of `1.0.0-rc.2` to re-verify all issues found in RC.1:

- [ ] **BUG-001 (Clipboard)**: Click **Copy Code** on setup Step 5 and Settings Security recovery rotation; verify the recovery code actually pastes cleanly into Notepad and that `Recovery code copied` only shows on success.
- [ ] **BUG-002 (Empty Category CTA)**: In a fresh store with 0 categories, open **Products**, verify **Add Product** explains why it is disabled, click **Create Category**, add a category, and click **Return to Products**.
- [ ] **BUG-003 (Environment wording)**: Verify Overview and Settings say `Local SQLite (Real Store)` / `Demo Mode SQLite` instead of PostgreSQL copy.
- [ ] **BUG-004 (Invoice & Return PDF)**: Save/print `A4`, `80mm`, and `58mm` PDFs for both GST-disabled bills and GST invoices (plus split/advance/return credit slips) and open the saved PDFs.
- [ ] **BUG-005 (Excel Export)**: Export **Sales XLSX**, open it in Excel/LibreOffice Calc, verify currency formatting (`₹`), wrapped headers, frozen top row, `PaymentStatus` / `NetSalesAfterReturns`, and the `Returns & Refunds` tab.
- [ ] **BUG-007 (Overview tooltip & Avg label)**: Hover the dashboard revenue trend chart to confirm the tooltip value matches Revenue/Gross Profit cleanly, and verify KPI subtitles say `Avg gross bill (excl. tax)`.
- [ ] **ISSUE-006 (POS quantities & overrides)**: Scan a ₹1,500 item 4 times (or set Qty = 4) and confirm `₹6,000.00`; verify Clear Cart resets any manual unit-price override and check that overrides >2× catalog price show a confirmation warning.
