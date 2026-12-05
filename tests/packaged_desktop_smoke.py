"""Offline package checks. Both executables run only with disposable Windows data roots."""

import argparse
from contextlib import closing, contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime
from decimal import Decimal
import hashlib
import hmac
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from zoneinfo import ZoneInfo

from websockets.sync.client import connect

EMAIL = "owner@smartretail.example"
PASSWORD = "SyntheticPackage!2026"
DEMO_ADMIN = ("demo-admin@smartretail.example", "DemoAdmin!2026")
DEMO_EMPLOYEE = ("demo-cashier@smartretail.example", "DemoCashier!2026")
APP_ORIGIN = "http://127.0.0.1:5173"


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_until(check, description, *, timeout=45):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                return result
        except (OSError, RuntimeError) as error:
            last_error = error
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for {description}. {last_error or ''}")


def test_environment(data):
    assert not data.exists() or data.is_dir()
    environment = {key: value for key, value in os.environ.items() if key not in {
        "DATABASE_URL", "SMARTRETAIL_DATABASE_URL", "SMARTRETAIL_RESTORE_GRANT", "ELECTRON_RUN_AS_NODE",
    }}
    environment.update(SMARTRETAIL_DATA_DIR=str(data), SMARTRETAIL_IGNORE_DOTENV="1")
    return environment


def clean_process(process):
    if process.poll() is None:
        subprocess.run(
            ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, check=False,
        )
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)


def close_desktop_window(process):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    @callback_type
    def close_owned_window(window, _param):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        if pid.value == process.pid and user32.IsWindowVisible(window):
            user32.PostMessageW(window, 0x0010, 0, 0)  # WM_CLOSE, equivalent to closing the visible window.
        return True

    user32.EnumWindows(close_owned_window, 0)


class LocalApi:
    def __init__(self, port, token):
        self.origin = f"http://127.0.0.1:{port}"
        self.token = token
        self.cookies = CookieJar()
        self.client = build_opener(ProxyHandler({}), HTTPCookieProcessor(self.cookies))
        self.timeout = 5

    def request(self, path, method="GET", body=None, *, expect=200, token=None, key=None):
        headers = {"X-SmartRetail-Desktop-Token": self.token}
        if not path.startswith("/_internal/"):
            headers["Origin"] = APP_ORIGIN
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if key:
            headers["Idempotency-Key"] = key
        binary = json.dumps(body).encode("utf-8") if body is not None else None
        if binary is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.origin + path, data=binary, headers=headers, method=method)
        try:
            response = self.client.open(request, timeout=self.timeout)
        except HTTPError as error:
            response = error
        with response:
            contents = response.read()
            value = json.loads(contents) if contents else None
            assert response.status == expect, (path, response.status, value.get("code") if value else None)
            return value, response.headers

    def login(self, email, password):
        self.request("/api/auth/login", "POST", {"email": email, "password": password})

    def add_category(self, name):
        self.request("/api/categories", "POST", {"name": name}, expect=201)

    def setup(self):
        self.request("/api/setup/complete", "POST", {
            "storeName": "Packaged Smoke Store", "adminName": "Smoke Owner", "adminEmail": EMAIL,
            "adminPassword": PASSWORD, "confirmPassword": PASSWORD,
        }, expect=201)


@contextmanager
def packaged_backend(executable, data, mode="production"):
    port = available_port()
    token = secrets.token_hex(32)
    env = test_environment(data)
    env.update(APP_ENV="production", SMARTRETAIL_DESKTOP_MODE="1", SMARTRETAIL_ACTIVE_ENV=mode,
               SMARTRETAIL_DESKTOP_TOKEN=token, JWT_SECRET_KEY=secrets.token_hex(32), CORS_ORIGINS=APP_ORIGIN)
    with tempfile.TemporaryFile() as log:
        started = time.perf_counter()
        proc = subprocess.Popen(
            [str(executable), "--host", "127.0.0.1", "--port", str(port)],
            cwd=executable.parent, env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        api = LocalApi(port, token)
        try:
            nonce = secrets.token_hex(16)
            data_body, headers = wait_until(lambda: api.request(f"/health?nonce={nonce}"), "compiled backend health")
            expected = hmac.new(token.encode(), nonce.encode(), hashlib.sha256).hexdigest()
            assert hmac.compare_digest(expected, headers.get("X-SmartRetail-Desktop-Proof", ""))
            assert data_body["mode"] == "desktop"
            api.startup_ms = (time.perf_counter() - started) * 1000
            api.process = proc
            yield api
            api.request("/_internal/shutdown", "POST")
            assert proc.wait(timeout=12) == 0
        finally:
            clean_process(proc)


class Cdp:
    def __init__(self, connection):
        self.connection = connection
        self.request_id = 0

    def command(self, method, **params):
        self.request_id += 1
        self.connection.send(json.dumps({"id": self.request_id, "method": method, "params": params}))
        while True:
            message = json.loads(self.connection.recv(timeout=35))
            if message.get("id") == self.request_id:
                if "error" in message:
                    raise RuntimeError(message["error"].get("message", "Chromium command failed"))
                return message["result"]

    def eval(self, expression):
        result = self.command("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("text", "Chromium evaluation failed"))
        return result["result"].get("value")

    def api(self, path, method="GET", payload=None, *, key=None):
        return self.eval(f"""(async () => {{
            const info = await window.smartretailDesktop.getRuntimeInfo()
            const response = await fetch(info.apiOrigin + {json.dumps(path)}, {{
                credentials: 'include', method: {json.dumps(method)},
                headers: {{'Content-Type': 'application/json', 'X-Requested-With': 'SmartRetail-SPA',
                          ...({json.dumps({"Idempotency-Key": key} if key else {})})}},
                body: {json.dumps(None if payload is None else json.dumps(payload))} ?? undefined,
            }})
            return {{ status: response.status, body: response.status === 204 ? null : await response.json() }}
        }})()""")


@contextmanager
def packaged_electron(executable, data, profile):
    port = available_port()
    env = test_environment(data)
    local = build_opener(ProxyHandler({}))

    def endpoint(path):
        with local.open(f"http://127.0.0.1:{port}{path}", timeout=2) as response:
            return json.load(response)

    def page():
        return next((tab for tab in endpoint("/json/list") if tab["type"] == "page"), None)

    with tempfile.TemporaryFile() as log:
        started = time.perf_counter()
        proc = subprocess.Popen(
            [str(executable), f"--user-data-dir={profile}",
             "--remote-debugging-address=127.0.0.1", f"--remote-debugging-port={port}"],
            cwd=executable.parent, env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            version = wait_until(lambda: endpoint("/json/version"), "packaged Chromium")
            assert "Electron/45.6.1" in version["User-Agent"], version.get("Browser")
            webview = wait_until(page, "packaged SmartRetail window")
            with connect(webview["webSocketDebuggerUrl"], open_timeout=5, max_size=4 * 1024 * 1024) as socket_conn:
                browser = Cdp(socket_conn)
                browser.process = proc
                browser.started = started
                yield browser
            shutdown_started = time.perf_counter()
            close_desktop_window(proc)
            assert proc.wait(timeout=32) == 0
            print(f"Packaged window closed in {(time.perf_counter() - shutdown_started) * 1000:.0f} ms.", flush=True)
        finally:
            clean_process(proc)


def launch_login(browser, email, password):
    wait_until(lambda: browser.eval("Boolean(document.querySelector('input[type=password]'))"), "rendered Login page")
    browser.eval(f"""(() => {{
        const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
        for (const [selector, value] of [
            ['input[type=email]', {json.dumps(email)}], ['input[type=password]', {json.dumps(password)}]
        ]) {{
            const input = document.querySelector(selector)
            setValue.call(input, value)
            input.dispatchEvent(new Event('input', {{bubbles: true}}))
        }}
        return true
    }})()""")
    browser.eval("document.querySelector('form button[type=submit]').click(); true")
    wait_until(lambda: browser.api("/api/auth/me")["status"] == 200, "packaged frontend sign-in")


def switch_demo(browser):
    browser.eval("""(async () => {
        const result = await window.smartretailDesktop.switchEnvironment('demo')
        if (result.phase !== 'ready') throw Error('Demo backend was not ready')
        setTimeout(() => void window.smartretailDesktop.reloadWindow(), 10)
        return true
    })()""")
    wait_until(lambda: browser.eval(
        "Boolean(document.body?.innerText.includes('Demo Mode') && document.querySelector('input[type=password]'))"
    ), "demo login after renderer reload")


def packaged_gui_smoke(executable, data, profile, legacy_demo_backup):
    with packaged_electron(executable, data, profile) as browser:
        launch_login(browser, EMAIL, PASSWORD)
        cats = browser.api("/api/categories")["body"]
        assert any(row["name"] == "Real Store 0.2.2 records" for row in cats)
        switch_demo(browser)
        launch_login(browser, *DEMO_ADMIN)
        cats = browser.api("/api/categories")["body"]
        assert any(row["name"] == "Demo 0.2.2 records" for row in cats)
        assert all(row["name"] != "Real Store 0.2.2 records" for row in cats)
        assert browser.api("/api/orders")["status"] == 200
        assert browser.api("/api/categories", "POST", {"name": "Post-snapshot packaged change"})["status"] == 201
        restore = "window.smartretailDesktop.restoreBackupExclusive({source:'internal',filename:" + json.dumps(legacy_demo_backup) + ",confirmPhrase:'RESTORE'})"
        assert browser.api("/api/auth/logout", "POST")["status"] == 204
        unavailable = browser.eval(restore)
        assert not unavailable["ok"], unavailable.get("error")
        email, password = DEMO_EMPLOYEE
        assert browser.api("/api/auth/login", "POST", {"email": email, "password": password})["status"] == 200
        denied = browser.eval(restore)
        assert not denied["ok"] and "administrator" in denied["error"].lower(), denied.get("error")
        assert denied["backendStatus"]["apiOrigin"] == unavailable["backendStatus"]["apiOrigin"]
        email, password = DEMO_ADMIN
        assert browser.api("/api/auth/login", "POST", {"email": email, "password": password})["status"] == 200
        accepted = browser.eval(restore)
        if not accepted["ok"]:
            diagnostics = accepted.get("backendStatus", {}).get("logs", [])[-24:]
            raise AssertionError(f"{accepted.get('error')}\nBackend diagnostics:\n" + "\n".join(diagnostics))
        assert accepted["backendStatus"]["databaseStatus"] == "connected"
        browser.eval("setTimeout(() => void window.smartretailDesktop.reloadWindow(), 10); true")
        launch_login(browser, *DEMO_ADMIN)
        cats = browser.api("/api/categories")["body"]
        assert all(row["name"] != "Post-snapshot packaged change" for row in cats)
        assert any(row["name"] == "Demo 0.2.2 records" for row in cats)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--unpacked", type=Path, required=True)
    parser.add_argument("--previous-backend", type=Path, required=True)
    args = parser.parse_args()
    unpacked = args.unpacked.resolve(strict=True)
    previous = args.previous_backend.resolve(strict=True)
    compiled = unpacked / "resources" / "backend" / "smartretail-backend.exe"
    with tempfile.TemporaryDirectory(prefix="smartretail-package-tests-") as directory:
        disposable = Path(directory)
        data = disposable / "backend"
        with packaged_backend(compiled, data) as api:
            api.setup()
            today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
            api.request("/api/finance/settings", "PUT", {"cashTrackingEnabled": True})
            api.request("/api/cash-register/open", "POST", {"openingBalance": "1000.00"}, expect=201, key="register")
            categories, _ = api.request("/api/expense-categories")
            api.request("/api/expenses", "POST", {
                "categoryId": categories[0]["id"], "effectiveDate": today, "method": "Cash",
                "amount": "300.00", "description": "Packaged smoke expense",
            }, expect=201, key="expense")
            snapshot, _ = api.request("/api/backups", "POST", {}, expect=201)
            api.add_category("Change after compiled snapshot")
            old_session = next(cookie.value for cookie in api.cookies if cookie.name == "smartretail_access_token")
            restore, _ = api.request("/api/backups/restore", "POST",
                                     {"filePath": snapshot["filename"], "confirmationText": "RESTORE"})
            assert restore["restored"] and restore["requiresRelogin"]
            api.request("/api/auth/me", expect=401, token=old_session)
            api.login(EMAIL, PASSWORD)
            categories, _ = api.request("/api/categories")
            assert all(row["name"] != "Change after compiled snapshot" for row in categories)
            finance, _ = api.request("/api/finance/report")
            assert Decimal(finance["operatingExpenses"]) == 300
            assert Decimal(finance["expectedPhysicalCash"]) == 700
            assert restore["recordCounts"]["expenses"] == restore["recordCounts"]["cash_sessions"] == 1
        print("Compiled backend passed health proof, financial posting, authenticated restore and session revocation.")

        upgrade_data = disposable / "upgrade"
        with packaged_backend(previous, upgrade_data) as legacy:
            legacy.setup()
            category, _ = legacy.request("/api/categories", "POST", {"name": "Real Store 0.2.2 records"}, expect=201)
            product, _ = legacy.request("/api/products", "POST", {
                "name": "Legacy packaged bag", "sku": "SMOKE022", "barcode": "SMOKE022",
                "categoryId": category["id"], "brand": "Fixture", "colour": "Black", "size": "Medium",
                "sellingPrice": "1500", "purchasePrice": "1000", "stockQuantity": 0, "reorderThreshold": 2,
            }, expect=201)
            supplier, _ = legacy.request("/api/suppliers", "POST", {"name": "Packaged supplier"}, expect=201)
            legacy.request("/api/purchases", "POST", {
                "supplierId": supplier["id"], "purchaseDate": today, "confirmImmediately": True,
                "items": [{"productId": product["id"], "quantityReceived": 10, "unitPurchaseCost": "1000"}],
            }, expect=201)
            old_sale, _ = legacy.request("/api/sales", "POST", {
                "paymentMethod": "UPI", "items": [{"productId": product["id"], "quantity": 2}],
            }, expect=201)
            legacy_real_backup, _ = legacy.request("/api/backups", "POST", {}, expect=201)
        with packaged_backend(previous, upgrade_data, "demo") as legacy:
            legacy.login(*DEMO_ADMIN)
            legacy.add_category("Demo 0.2.2 records")
            legacy_demo_backup, _ = legacy.request("/api/backups", "POST", {}, expect=201)
        assert legacy_real_backup["schemaVersion"] == legacy_demo_backup["schemaVersion"] == "0005_day5_sqlite_and_offline_ops"

        packaged_gui_smoke(unpacked / "SmartRetail.exe", upgrade_data, disposable / "chromium", legacy_demo_backup["filename"])
        with packaged_backend(compiled, upgrade_data) as api:
            api.login(EMAIL, PASSWORD)
            read, _ = api.request("/api/sales/" + old_sale["id"])
            assert read["invoiceNumber"] == old_sale["invoiceNumber"] and read["totalAmount"] == 3000
            purchases, _ = api.request("/api/purchases")
            assert purchases[0]["settlement"]["status"] == "UNKNOWN"
            restore, _ = api.request("/api/backups/restore", "POST", {
                "filePath": legacy_real_backup["filename"], "confirmationText": "RESTORE",
            })
            assert restore["requiresRelogin"] and restore["schemaVersion"] == "0011_day6_wedding_orders"
            assert restore["recordCounts"]["sales"] == 1 and restore["recordCounts"]["payments"] == 0
            api.login(EMAIL, PASSWORD)
            catalog, _ = api.request("/api/products")
            assert catalog["items"][0]["stockQuantity"] == 8
        for database in (upgrade_data / "data" / "smartretail.db", upgrade_data / "demo" / "data" / "smartretail_demo.db"):
            with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
                assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        print("Packaged Electron passed actual v0.2.2 ledger upgrade, isolated Real Store and Demo persistence,")
        print("authorized native restore of a v0.2.2 snapshot, relaunch login, and SQLite integrity.")
        print("Compiled HTTP restore of a v0.2.2 snapshot preserved stock and historical invoice data.")


if __name__ == "__main__":
    main()
