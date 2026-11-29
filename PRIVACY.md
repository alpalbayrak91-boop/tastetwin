# TasteTwin Privacy Policy

Last updated: November 29, 2026

TasteTwin processes Letterboxd export files, public profile activity, following/follower lists, and public film ratings to provide local-first social graph and movie taste analysis.

## Data processed

- Letterboxd usernames, public display names, and public avatar URLs
- Following and follower lists visible on Letterboxd profile pages
- Movie ratings, likes, diary entries, reviews, watchlist entries, and watched films contained in a user-provided Letterboxd export
- Recent public activity available through Letterboxd RSS feeds
- Public film ratings and liked flags shown on members' Letterboxd film pages (`/<username>/films/*`), read by the extension when initiated by the user from the popup or local TasteTwin application

## Storage and transfer

TasteTwin stores application data locally on the user's computer. The Chrome extension sends scan results, checkpoints, progress updates, relationship confirmation events, and member public film ratings exclusively to the TasteTwin application at `http://127.0.0.1:5173` on the same computer (`/api/letterboxd/bridge`, `/api/extension/progress`, `/api/extension/checkpoint`, `/api/extension/claim-scan`, `/api/extension/claim-manage`, `/api/letterboxd/relationship-event`, and `/api/letterboxd/member-films`). When `http://127.0.0.1:5173/` finishes loading in a browser tab (`chrome.tabs.onUpdated`), the extension re-sends the most recent cached scan stored in `chrome.storage.local` so the local desktop view stays synchronized. TasteTwin does not operate a remote analytics or advertising server and does not sell or share this data.

If the user chooses a cloud backup folder, TasteTwin writes backup files into that folder on the same computer. Uploading them is done by the user's own sync application (for example Google Drive, OneDrive, iCloud Drive or Dropbox) under that provider's terms. TasteTwin itself does not connect to those services or receive their credentials. Backups exclude the TMDB token. Turning the option off stops further writes; existing backup files stay in the folder until the user deletes them.

The extension uses this data only for its stated single purpose: scanning visible Letterboxd social-graph pages, reading members' public film ratings (`/<username>/films/*`), and highlighting native follow/unfollow controls upon user-initiated local-app handoff for the local TasteTwin application. Data is not used for advertising, credit decisions, or unrelated purposes. No person reads the scan data unless the user deliberately shares it for support.

## Authentication

TasteTwin does not request, collect, or store Letterboxd passwords, and the extension never reads or transfers Letterboxd authentication cookies. Extension actions occur only when the user clicks a scan button in the popup, opens an eligible Letterboxd member profile route (`/<username>/`, `/<username>/following/*`, `/<username>/followers/*`, `/<username>/films/*`) with a pending request initiated in the local TasteTwin app, or opens `http://127.0.0.1:5173/` to receive the locally cached scan.

## Deletion

Users can clear imported profiles from the application. Uninstalling TasteTwin and deleting its application-data folder removes locally stored TasteTwin data. Backups written to a user-chosen cloud folder must be deleted from that folder.

Removing the extension clears extension-local scan status and cached scan results through Chrome's extension-storage controls.

## Changes

This policy must be updated before TasteTwin adds remote accounts, cloud storage, analytics, advertising, or any new data-sharing behavior.

## Local-app handoff and follow/unfollow guide (v0.6.4)

When the user initiates a social/ratings scan or a follow/unfollow highlight action from the local TasteTwin desktop app (`http://127.0.0.1:5173`) and opens an eligible Letterboxd member profile route, the extension checks that pending local-app request (`claim-scan` / `claim-manage`) strictly on non-reserved profile paths (blocking system routes such as `/film/*`, `/search/*`, `/settings/*`, `/watchlist/*`, and member subpaths such as `/<username>/film/*` or `/<username>/list/*`). For follow/unfollow actions, the extension only highlights Letterboxd's native button and records the confirmation (`relationship-event`) after the user clicks it manually; it never clicks follow/unfollow automatically.
