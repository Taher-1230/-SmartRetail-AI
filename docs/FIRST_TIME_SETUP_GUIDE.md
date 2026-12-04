# SmartRetail — First-Time Store Setup & Password Recovery Guide

This guide covers initial offline installation, configuring a shop for real operations vs. isolated demo testing, and resetting an administrator password offline without cloud internet.

---

## 1. First Launch Onboarding Wizard (5 Steps)

When you launch **SmartRetail Desktop (`0.2.0`)** on a fresh installation (`needs_setup`), the **Offline Store Setup Wizard** opens automatically:

1. **Step 1 — Choose Setup Path:**
   - **Set Up Real Store:** Initializes your private local `smartretail.db` for real shop inventory and billing.
   - **Explore Demo Mode First:** Switches to an isolated `smartretail_demo.db` pre-loaded with sample luggage/accessory data (you can switch back to finish Real Store setup later via the top amber banner or **Settings**).
   - **Restore From Backup:** Restores an existing `.db` backup from an earlier SmartRetail PC installation immediately instead of creating a new empty store.
2. **Step 2 — Business Details & Tax Mode:**
   - Enter your Shop Name (e.g., `Janta Creation`), optional Proprietor Name, Address, City & PIN, State, Phone, Store Email, and optional Logo (`PNG/JPG/WebP ≤ 300 KB`).
   - **Unverified defaults remain blank:** GST registration starts **OFF by default** so unregistered shops print clean **Retail Bills** without GST breakdowns. Enable GST registration and enter your 15-character GSTIN + State Code only if GST-registered.
3. **Step 3 — Billing, Print & Backup Preferences:**
   - Configure Invoice Prefix (e.g., `JC`), Default Print Format (`80MM` / `58MM` / `A4`), Default Barcode Size (`40x25` / `50x25` / `A4`), Invoice Footer, Return Policy, Automatic Daily Backups (`ON` by default, `14` retained), and optional Secondary Backup Folder (USB/external drive).
4. **Step 4 — Owner Administrator Account:**
   - Enter Administrator Name, Email, and a strong password (`≥ 8` characters). Password is hashed locally using Argon2id and stored in SQLite.
   - Clicking **Complete Store Setup** atomically saves your store settings, creates the primary Admin user, initializes a clean production database (zero fake products or sales), and logs you in. You can then add your own categories, suppliers, and products in **Settings** and **Products**.
5. **Step 5 — Save Your Single-Use Offline Recovery Code:**
   - SmartRetail displays a unique CSPRNG recovery code (`SR-XXXX-XXXX-XXXX-XXXX`) **once**.
   - **Write this code down outside the computer** (e.g., locked cash book / owner safe). Acknowledge the checkbox to enter the store workspace.

---

## 2. Offline Administrator Password Reset (Recovery Code)

If the owner forgets their password in desktop mode:

1. On the **Sign In** screen, click **Forgot password? Use Recovery Code**.
2. Enter your Administrator Email, your `SR-XXXX-XXXX-XXXX-XXXX` recovery code, and your new password.
3. On success:
   - Your password is updated immediately using Argon2id.
   - All existing sessions are revoked (`token_version` increments).
   - Your used recovery code is retired immediately and a **brand-new rotated single-use recovery code** is displayed — record the new code safely.
   - Repeated failed attempts (`5` failures within `15` minutes) trigger automatic rate-limiting (`429`).

Authenticated Administrators can also change passwords or manually rotate their recovery code anytime from **Settings → Account Password & Offline Recovery Security**.

---

## 3. Switching Between Real Store Mode & Demo Mode

- **Real Store Mode (`production`):** Uses `%LOCALAPPDATA%\SmartRetail\app\data\smartretail.db`.
- **Demo Mode (`demo`):** Uses `%LOCALAPPDATA%\SmartRetail\app\demo\data\smartretail_demo.db`.
- **Visual Guardrail:** Demo Mode displays a persistent amber **Demo Mode — Isolated Sample Database** banner at the top of the workspace so sample practice bills can never be mistaken for real counter sales.
- **Switching:** Click **Switch to Real Store / Try Demo Mode** in Settings, Login, or the top banner. Electron stops the local backend, clears auth cookies, switches `active-env.json`, and restarts cleanly with isolated data and DPAPI keys.

## Restoring a store in version 0.2.2

To import an existing store into an unused workspace, verify a standalone backup, enter the administrator email and password that were valid when the snapshot was created, and type `RESTORE`. A previously initialized workspace also checks the backup's ledger identity. See the [backup and recovery guide](BACKUP_RESTORE_GUIDE.md).
