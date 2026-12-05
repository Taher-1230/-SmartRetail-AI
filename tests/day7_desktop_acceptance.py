"""Exercise the packaged renderer with real HTTP/SQLite and synthetic store data."""

import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from packaged_desktop_smoke import (
    DEMO_EMPLOYEE, EMAIL, PASSWORD, clean_process, launch_login, packaged_electron,
    switch_demo, test_environment, wait_until,
)

PRODUCT = "Cabin Travel Bag with Expandable Compartments and Reinforced Corners"


class StoreUi:
    def __init__(self, browser):
        self.browser = browser

    def until(self, expression, label):
        return wait_until(lambda: self.browser.eval(expression), label, timeout=25)

    def click(self, text, selector="button", *, contains=False):
        search = "includes" if contains else None
        rendered = f"visible.innerText.trim().includes({json.dumps(text)})" if search else f"visible.innerText.trim() === {json.dumps(text)}"
        self.until(f"""(() => {{
            const element = Array.from(document.querySelectorAll({json.dumps(selector)})).find(
                visible => visible.getClientRects().length && !visible.disabled && ({rendered}))
            if (!element) return false
            element.click()
            return true
        }})()""", f"button {text}")

    def fill(self, selector, value):
        expression = f"""(() => {{
            const input = document.querySelector({json.dumps(selector)})
            if (!input) return false
            const prototype = input instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype
            Object.getOwnPropertyDescriptor(prototype, 'value').set.call(input, {json.dumps(value)})
            input.dispatchEvent(new Event(input instanceof HTMLSelectElement ? 'change' : 'input', {{bubbles:true}}))
            return true
        }})()"""
        self.until(expression, f"field {selector}")

    def select_label(self, selector, label):
        value = self.until(
            f"Array.from(document.querySelectorAll({json.dumps(selector + ' option')}))"
            f".find(option => option.textContent.trim() === {json.dumps(label)})?.value",
            f"option {label}",
        )
        self.fill(selector, value)

    def key(self, key, code):
        self.browser.command("Page.bringToFront")
        if key == "Enter":
            self.browser.command(
                "Input.dispatchKeyEvent",
                type="rawKeyDown",
                key="Enter",
                code="Enter",
                windowsVirtualKeyCode=13,
                nativeVirtualKeyCode=13,
            )
            self.browser.command(
                "Input.dispatchKeyEvent",
                type="char",
                key="Enter",
                code="Enter",
                text="\r",
                unmodifiedText="\r",
                windowsVirtualKeyCode=13,
                nativeVirtualKeyCode=13,
            )
            self.browser.command(
                "Input.dispatchKeyEvent",
                type="keyUp",
                key="Enter",
                code="Enter",
                windowsVirtualKeyCode=13,
                nativeVirtualKeyCode=13,
            )
            return
        self.browser.command(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key=key,
            code=key,
            windowsVirtualKeyCode=code,
            nativeVirtualKeyCode=code,
        )
        self.browser.command(
            "Input.dispatchKeyEvent",
            type="keyUp",
            key=key,
            code=key,
            windowsVirtualKeyCode=code,
            nativeVirtualKeyCode=code,
        )

    def route(self, path):
        href = json.dumps(f'a[href="{path}"]')
        self.until(f"""(() => {{
            const link = document.querySelector({href})
            if (!link) return false
            link.click()
            return true
        }})()""", f"navigation to {path}")
        self.until(f"location.pathname === {json.dumps(path)} && Boolean(document.querySelector('main h1'))",
                   f"rendered {path}")
        if path != "/":
            width = self.browser.eval("({ viewport: innerWidth, page: document.documentElement.scrollWidth })")
            assert width["viewport"] == 1366 and width["page"] <= 1367, (path, width)

    def text(self, value, selector="body"):
        self.until(
            f"document.querySelector({json.dumps(selector)})?.innerText.includes({json.dumps(value)})",
            f"{value} in {selector}",
        )

    def api(self, path, method="GET", payload=None, *, expect=200, key=None):
        result = self.browser.api(path, method, payload, key=key)
        assert result["status"] == expect, (path, result["status"], (result["body"] or {}).get("code"))
        return result["body"]


def setup(ui):
    ui.click("Begin Real Store Setup", contains=True)
    ui.fill("#wiz-store-name", "Janta Creation Acceptance Fixture")
    ui.fill("#wiz-owner-name", "Fixture Owner")
    ui.click("Next: Billing & Backup", contains=True)
    ui.click("Next: Owner Admin Account", contains=True)
    ui.fill("#wiz-admin-name", "Fixture Owner")
    ui.fill("#wiz-admin-email", EMAIL)
    ui.fill("#wiz-admin-pass", PASSWORD)
    ui.fill("#wiz-admin-confirm", PASSWORD)
    ui.click("Complete Store Setup")
    ui.text("Save Your Single-Use Offline Recovery Code Now")
    ui.until("Boolean(document.querySelector('code')?.innerText.startsWith('SR-'))", "one-time recovery code")
    ui.until("document.querySelector('input[type=checkbox]').click(); true", "recovery acknowledgement")
    ui.click("Open Store Workspace")
    state = ui.until(
        "document.querySelector('input[type=password]') ? 'login' "
        ": (document.querySelector('a[href=\"/settings\"]') ? 'ready' : false)",
        "post-setup workspace or login",
    )
    if state == "login":
        launch_login(ui.browser, EMAIL, PASSWORD)
    else:
        wait_until(lambda: ui.browser.api("/api/auth/me")["status"] == 200, "setup session sign-in")


def real_workflow(ui, directory):
    ui.route("/settings")
    ui.fill('input[placeholder="Category name"]', "Day 7 travel")
    ui.click("Add Category")
    ui.text("Category added")
    ui.route("/products")
    ui.click("Add Product")
    ui.fill("#prod-name", PRODUCT)
    ui.fill("#prod-sku", "D7-TRAVEL")
    ui.fill("#prod-brand", "Fictional sample")
    ui.fill("#prod-colour", "Navy")
    ui.fill("#prod-size", "Cabin")
    ui.fill("#prod-cost", "700.00")
    ui.fill("#prod-price", "1180.75")
    ui.fill("#prod-stock", "0")
    ui.click("Generate Internal Code 128")
    barcode = ui.until("document.querySelector('#prod-barcode')?.value || false", "generated barcode")
    assert barcode.startswith("JC-")
    ui.click("Create Product")
    ui.text(PRODUCT, "main")
    product = ui.api("/api/products/barcode/" + barcode)
    assert product["stockQuantity"] == 0

    ui.route("/suppliers")
    ui.click("Add Supplier")
    ui.fill("#sup-name", "Synthetic luggage supplier")
    ui.click("Save Supplier", 'button[type="submit"]')
    ui.text("Synthetic luggage supplier", "main")
    supplier = next(row for row in ui.api("/api/suppliers") if row["name"] == "Synthetic luggage supplier")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    receipt = ui.api("/api/purchases", "POST", {
        "supplierId": supplier["id"], "purchaseDate": today, "confirmImmediately": True,
        "items": [{"productId": product["id"], "quantityReceived": 10, "unitPurchaseCost": "700.00"}],
        "payments": [{"method": "BankTransfer", "amount": "3000.00"}],
    }, expect=201, key="desktop-purchase")
    assert Decimal(receipt["settlement"]["outstanding"]) == Decimal("4000")
    ui.browser.eval("window.location.reload(); true")
    ui.until('Boolean(document.querySelector(\'a[href="/purchases"]\'))', "reloaded workspace after purchase API")
    ui.route("/purchases")
    ui.text(receipt["purchaseRef"], "main")

    ui.route("/cash-register")
    ui.click("Enable cash tracking")
    ui.fill('input[name="amount"]', "5000.00")
    ui.click("Open register")
    ui.text("5,000.00", "main")
    ui.route("/pos")
    lookup = 'input[aria-label="Barcode or SKU lookup"]'
    ui.until(f"Boolean(document.querySelector({json.dumps(lookup)}))", "POS lookup field")
    ui.key("F2", 113)
    ui.until(f"document.activeElement?.matches({json.dumps(lookup)})", "F2 barcode focus")
    ui.browser.command("Input.insertText", text=barcode)
    ui.until(f"document.querySelector({json.dumps(lookup)})?.value === {json.dumps(barcode)}", "POS barcode typed")
    ui.key("Enter", 13)
    ui.until(
        f"Boolean(document.querySelector({json.dumps('button[aria-label=\"Remove ' + PRODUCT + '\"]')}))",
        "keyboard barcode enters the POS cart",
    )
    ui.click("Cash", contains=False)
    ui.fill("#pos-cash-received", "1200.00")
    ui.text("19.25", "main")
    ui.key("F9", 120)
    ui.click("Confirm ₹1,180.75")
    ui.text("1,180.75", '[role="dialog"]')
    ui.click("Close", '[role="dialog"] button')
    assert ui.api("/api/products/barcode/" + barcode)["stockQuantity"] == 9

    ui.route("/customers")
    ui.click("New customer")
    ui.fill('[role="dialog"] input[name="name"]', "Fixture buyer")
    ui.fill('[role="dialog"] input[name="phone"]', "9500000123")
    ui.click("Save customer")
    ui.text("Fixture buyer", "main")

    ui.route("/expenses")
    ui.select_label('select[name="category"]', "Packaging")
    ui.fill('input[name="amount"]', "100.25")
    ui.fill('input[name="description"]', "Synthetic carrier bags")
    ui.click("Record expense")
    ui.text("Synthetic carrier bags", "main")
    ui.route("/financial-reports")
    ui.text("1,180.75", "main")
    ui.text("6,080.50", "main")
    ui.text("predate journal tracking", "main")
    ui.browser.command("Page.setDownloadBehavior", behavior="allow", downloadPath=str(directory))
    ui.click("CSV")
    ui.click("PDF")
    csv_path = directory / "financial-report.csv"
    pdf_path = directory / "financial-report.pdf"
    try:
        wait_until(lambda: csv_path.is_file() and pdf_path.is_file(), "financial CSV and PDF downloads", timeout=25)
    except AssertionError as err:
        files = [p.name for p in directory.iterdir()]
        main_txt = ui.browser.eval("document.querySelector('main')?.innerText.slice(0, 400)")
        raise AssertionError(f"{err} files={files!r} main={main_txt!r}") from err
    assert "Historical invoices excluded" in csv_path.read_text(encoding="utf-8-sig")
    assert pdf_path.read_bytes().startswith(b"%PDF")

    for route in ("/", "/inventory", "/transactions", "/returns", "/orders", "/business-insights", "/udhaar", "/backups"):
        ui.route(route)
    ui.click("Create Backup Now")
    ui.text("Backup snapshot created")
    ui.route("/cash-register")
    ui.fill('input[name="amount"]', "6030.50")
    ui.click("Close register")
    ui.text("-₹50.00", "main")
    return barcode


def run(unpacked, root):
    executable = unpacked / "SmartRetail.exe"
    data, profile = root / "store", root / "profile"
    with packaged_electron(executable, data, profile) as browser:
        browser.command("Emulation.setDeviceMetricsOverride", width=1366, height=768, deviceScaleFactor=1, mobile=False)
        ui = StoreUi(browser)
        setup(ui)
        print("Renderer setup, one-time recovery prompt, and offline admin login passed.", flush=True)
        barcode = real_workflow(ui, root)
        print("Renderer catalogue, checkout, expenses, cash closing, reports and exports passed.", flush=True)
        second = subprocess.Popen([str(executable), f"--user-data-dir={profile}"], env=test_environment(data),
                                  cwd=unpacked, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            assert second.wait(timeout=12) == 0 and browser.process.poll() is None
        finally:
            clean_process(second)
        switch_demo(browser)
        launch_login(browser, *DEMO_EMPLOYEE)
        assert browser.api("/api/finance/report")["status"] == 403
        assert browser.api("/api/backups")["status"] == 403
        assert browser.api("/api/products/barcode/" + barcode)["status"] == 404
        ui.click("Switch to Real Store")
        launch_login(browser, EMAIL, PASSWORD)
        print("Single instance, Demo isolation, and employee authorization passed.", flush=True)

    with packaged_electron(executable, data, profile) as browser:
        relaunch = StoreUi(browser)
        state = relaunch.until(
            "document.querySelector('input[type=password]') ? 'login' "
            ": (document.querySelector('a[href=\"/products\"]') ? 'ready' : false)",
            "relaunch workspace or login",
        )
        if state == "login":
            launch_login(browser, EMAIL, PASSWORD)
        else:
            wait_until(lambda: browser.api("/api/auth/me")["status"] == 200, "persisted session sign-in")
        assert relaunch.api("/api/products/barcode/" + barcode)["stockQuantity"] == 9
    ledger = data / "data" / "smartretail.db"
    preserved = ledger.with_name("acceptance-preserved.db")
    ledger.rename(preserved)
    with packaged_electron(executable, data, profile) as browser:
        StoreUi(browser).text("Database Recovery Required")
        assert not ledger.exists()
    ledger.write_bytes(b"Synthetic corrupt SQLite file")
    with packaged_electron(executable, data, profile) as browser:
        StoreUi(browser).text("Database Recovery Required")
        assert ledger.read_bytes() == b"Synthetic corrupt SQLite file"
    print("Restart persistence and missing/corrupt database guards passed.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unpacked", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="smartretail-day7-renderer-", ignore_cleanup_errors=True) as root:
        run(args.unpacked.resolve(strict=True), Path(root))


if __name__ == "__main__":
    main()
