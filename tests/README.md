# Windows packaged integration tests

Run the smoke script with the extracted current application and the compiled backend from a checksum-verified v0.2.2 installer. It uses temporary data roots and a temporary Chromium profile.

```powershell
& '.\backend\.venv\Scripts\python.exe' -B tests\packaged_desktop_smoke.py --unpacked 'desktop\dist-installer\win-unpacked' --previous-backend '<extracted-v0.2.2>\resources\backend\smartretail-backend.exe'
```

The script exercises the compiled financial endpoints, same-store restore and session revocation. It creates v0.2.2 ledgers, checks the packaged Electron upgrade and mode switch, and restores compatible v0.2.2 snapshots through native and HTTP workflows.
