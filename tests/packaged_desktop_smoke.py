"""Offline package checks. Both executables run only with disposable Windows data roots."""

import argparse
from contextlib import closing, contextmanager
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
        process.wait(timeout=10)


class LocalApi:
    def __init__(self, port, token):
        self.origin = f"http://127.0.0.1:{port}"
        self.token = token
        self.cookies = CookieJar()
        self.client = build_opener(ProxyHandler({}), HTTPCookieProcessor(self.cookies))

    def request(self, path, method="GET", body=None, *, expect=200, token=None):
        headers = {"X-SmartRetail-Desktop-Token": self.token}
        if not path.startswith("/_internal/"):
            headers["Origin"] = APP_ORIGIN
        if token:
            headers["Authorization"] = f"Bearer {token}"
        binary = json.dumps(body).encode("utf-8") if body is not None else None
        if binary is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.origin + path, data=binary, headers=headers, method=method)
        try:
            response = self.client.open(request, timeout=5)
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

    def api(self, path, method="GET", payload=None):
        return self.eval(f"""(async () => {{
            const info = await window.smartretailDesktop.getRuntimeInfo()
            const response = await fetch(info.apiOrigin + {json.dumps(path)}, {{
                credentials: 'include', method: {json.dumps(method)},
                headers: {{'Content-Type': 'application/json', 'X-Requested-With': 'SmartRetail-SPA'}},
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
                yield Cdp(socket_conn)
            with connect(version["webSocketDebuggerUrl"], open_timeout=5) as devtools:
                devtools.send('{"id":1,"method":"Browser.close"}')
                assert proc.wait(timeout=20) == 0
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


def packaged_gui_smoke(executable, data, profile):
    with packaged_electron(executable, data, profile) as browser:
        launch_login(browser, EMAIL, PASSWORD)
        cats = browser.api("/api/categories")["body"]
        assert any(row["name"] == "Real Store 0.2.1 records" for row in cats)
        switch_demo(browser)
        launch_login(browser, *DEMO_ADMIN)
        cats = browser.api("/api/categories")["body"]
        assert any(row["name"] == "Demo 0.2.1 records" for row in cats)
        assert all(row["name"] != "Real Store 0.2.1 records" for row in cats)
        backup = browser.api("/api/backups", "POST", {})
        assert backup["status"] == 201
        assert browser.api("/api/categories", "POST", {"name": "Post-snapshot packaged change"})["status"] == 201
        restore = "window.smartretailDesktop.restoreBackupExclusive({source:'internal',filename:" + json.dumps(backup["body"]["filename"]) + ",confirmPhrase:'RESTORE'})"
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
        assert any(row["name"] == "Demo 0.2.1 records" for row in cats)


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
        print("Compiled 0.2.2 backend: health proof, restore, session revocation, relogin and graceful exit passed.")

        upgrade_data = disposable / "upgrade"
        with packaged_backend(previous, upgrade_data) as legacy:
            legacy.setup()
            legacy.add_category("Real Store 0.2.1 records")
        with packaged_backend(previous, upgrade_data, "demo") as legacy:
            legacy.login(*DEMO_ADMIN)
            legacy.add_category("Demo 0.2.1 records")
        packaged_gui_smoke(unpacked / "SmartRetail.exe", upgrade_data, disposable / "chromium")
        for database in (upgrade_data / "data" / "smartretail.db", upgrade_data / "demo" / "data" / "smartretail_demo.db"):
            with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as connection:
                assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        print("Packaged Electron: 0.2.1 ledger upgrade, production/demo persistence, unauthorized restore denial,")
        print("authorized native restore, relaunch login, and SQLite integrity passed.")


if __name__ == "__main__":
    main()
