# Day 7 security review

The application uses the existing Day 6 authorization model. Review and checks used source files, disposable test ledgers, lockfiles and packaged resources.

| Boundary | Review |
| --- | --- |
| Password and session | Argon2 for passwords and recovery-code hashes. HTTP-only JWT cookies, role and token-version revalidation, and per-environment DPAPI signing secrets in desktop mode. Restore rotates the persistent workspace session epoch. |
| Request authorization | Cookie mutations validate origin and referer. Administrator checks protect finance reports, purchasing, restore, and finance settings. Day 6 permission tests cover role-specific credit, collections, expenses and the cash register. |
| Desktop local API | Loopback-only binding, per-launch Main-owned token and HMAC health verification. Internal shutdown rejects renderer-origin requests and requires the desktop token. An acknowledged shutdown and successful process exit are required before native restore. |
| Renderer and IPC | Context isolation, sandbox, Node disabled, IPC allowlist, same-origin top-frame checks for privileged actions, constrained backup paths, typed print inputs and isolated print windows. The UI static server rejects invalidly encoded and traversal paths and serves offline CSP. |
| Backup and demo | Separate Real Store and Demo AppData, token and signing key. Backup validation uses the source checksum, environment, verified database identity and compatible schema. Native maintenance uses a one-time permit and exclusive ledger ownership. SQLite backups are ordinary database files. Their confidentiality relies on filesystem access controls and protection of external media. |
| Git and release | Source history and package scans check for privately managed databases, database journals, private keys, configuration, backup artifacts and installers. Public demo accounts and test credentials belong to isolated fixtures. |

## Dependency advisories

The frontend and desktop production audit scopes reported zero findings on the Day 6 lockfiles at the start of Day 7. The full baseline desktop audit reported one high dependency entry and eleven moderate entries. The high entry was the build-tool `tar` tree, covering archive parser and extraction handling. The desktop lockfile now resolves tar 8.1.3 for the packaging and native build toolchain. Electron and Zod remain at their verified releases.

The moderate build entries trace to `glob`, `minimatch` and their Electron Builder dependants. The advisories concern absolute ignore rules with brace-containing paths and matcher resource use or escaping. The current repo path is a fixed checkout without braces and the NSIS build uses developer-controlled patterns. The newest published Electron Builder checked was 26.18.0. The audit's downgrade suggestion would cross a major version. These packages are reviewed against the packaged runtime separately. [Glob advisory](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g) · [Minimatch advisory](https://github.com/advisories/GHSA-g3hv-75wg-m249) · [Minimatch escaping](https://github.com/advisories/GHSA-c859-jr93-m5j4)

The Python audit for the packaging environment reported no known vulnerabilities. See the [Day 7 test report](DAY7_TEST_REPORT.md) for the release lockfile and payload results and [known limitations](KNOWN_LIMITATIONS.md) for deployment items.
