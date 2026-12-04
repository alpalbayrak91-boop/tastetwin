# Security Policy

## Scope and Local-First Privacy Boundaries (TasteTwin v0.6.4)

TasteTwin is a local-first Letterboxd social graph and movie taste matching application (Node.js server, Vite/React UI, Electron desktop shell, and Manifest V3 browser extension). All profile storage, taste scoring, and bridge packaging operate locally on `127.0.0.1`:

- **Localhost binding and zero cloud telemetry:** The desktop and CLI servers bind exclusively to `127.0.0.1` by default and store user state locally without third-party analytics or remote account sync.
- **Browser extension least-privilege permissions:** The Manifest V3 extension restricts host permissions and message passing to the local bridge and documented Letterboxd export/public endpoints (see `PRIVACY.md`).
- **Input sanitization:** Imported XML/HTML/CSV exports and bridge payloads are parsed with strict schema validation without `eval` or unsafe dynamic code execution.

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.6.x   | Yes       |
| < 0.6.0 | No        |

## Reporting a Vulnerability

Please open a private GitHub Security Advisory at `https://github.com/alpalbayrak91-boop/tastetwin/security` with a minimal synthetic reproduction fixture (never include personal cookies, session tokens, or private Letterboxd credentials). Target initial triage is within 72 hours.
