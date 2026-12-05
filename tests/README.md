# Windows packaged integration tests

Run the smoke script with the extracted current application and the compiled backend from a checksum-verified v0.2.2 installer. It uses temporary data roots and a temporary Chromium profile.

```powershell
& '.\backend\.venv\Scripts\python.exe' -B tests\packaged_desktop_smoke.py --unpacked 'desktop\dist-installer\win-unpacked' --previous-backend '<extracted-v0.2.2>\resources\backend\smartretail-backend.exe'
```

The script exercises the compiled financial endpoints, same-store restore and session revocation. It creates v0.2.2 ledgers, checks the packaged Electron upgrade and mode switch, and restores compatible v0.2.2 snapshots through native and HTTP workflows.

## Day 7 candidate checks

Provide the verified unpacked candidate directory. Both scripts create fresh workspaces and Chromium profiles.

```powershell
& '.\backend\.venv\Scripts\python.exe' -B tests\day7_desktop_acceptance.py --unpacked '<candidate>\win-unpacked'
& '.\backend\.venv\Scripts\python.exe' -B tests\day7_benchmark.py --unpacked '<candidate>\win-unpacked'
```

The renderer check uses DevTools on freshly launched loopback test applications. The benchmark takes longer with large baseline ledgers. Use `--no-gui` for backend-only measurements. Physical devices and the NSIS workstation registration and upgrade workflow are in the [manual acceptance guide](../docs/DAY7_MANUAL_ACCEPTANCE.md).
