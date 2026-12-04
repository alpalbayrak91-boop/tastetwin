# Changelog

All notable changes to `tastetwin` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Added `CHANGELOG.md` following Keep a Changelog 1.1.0.
- Added repository governance files (`SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `funding.json`, `.github/FUNDING.yml`) in PR #3.
- Added `CITATION.cff` aligned with ORCID `0009-0008-9737-4477` and MIT SPDX metadata in PR #2.

## [0.6.4] - 2026-11-29

### Fixed
- Closed Chrome Web Store hardening items `CWS-D9` through `CWS-D22`: strict CSP3 egress and framing, endpoint parity, MV3 storage/timer and service-worker startup/install catch hygiene, escaped `<username>` HTML tag in `popup.html`, and 4-way avatar/slug disclosure parity.
- Repaired `tests/core.test.ts` quoting and ensured extension ZIP packaging runs before `test:bridge`.

## [0.6.3] - 2026-11-29

### Fixed
- Hardened extension MV3/CSP3/privacy/runtime checks (`CWS-D1` through `CWS-D8`).

## [0.6.2] - 2026-11-29

### Fixed
- Closed `TT061-D1` through `TT061-D6` in the taste scoring engine, manifest parity, and Chrome Web Store privacy disclosure.
- Added standard OSI MIT `LICENSE`.

## [0.6.1] - 2026-10-11

### Added
- Full rating scans for selected Letterboxd members, find-people-by-film search with CSV export, scoring v3, follower history timeline, cloud sync folder backup, Start menu/desktop shortcuts, and Electron auto-updates (PR #1).
- Slimmed Windows installer packaging from 296 MB to 136 MB and refreshed prepared extension folder on startup.

## [0.1.5] - 2026-07-23

### Changed
- Kept film, match, social graph, and share panels always accessible above the scrollable left menu and added Chrome Web Store listing copy.

## [0.1.4] - 2026-07-23

### Fixed
- Persisted last successful scan date and counts in popup, removed broad `tabs` permission, added data disclosure, and separated extension from public social sources.

## [0.1.2] - 2026-07-22

### Fixed
- Added 403/429 retries, slower Letterboxd pagination, persistent scan progress, and social bridge state reset on new scans.

## [0.1.1] - 2026-07-22

### Fixed
- Enabled in-app extension ZIP download, removed hardcoded local folder paths, and processed network candidates in batches beyond 120 members.

## [0.1.0] - 2026-07-22

### Added
- Initial local-first TasteTwin desktop release for Windows.
