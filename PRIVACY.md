# TasteTwin Privacy Policy

Last updated: November 29, 2026

TasteTwin processes Letterboxd export files, public profile activity, and follower/following lists to provide social graph and movie taste analysis.

## Data processed

- Letterboxd usernames and public profile names
- Following and follower lists selected by the user
- Movie ratings, likes, diary entries, reviews, watchlist entries, and watched films contained in a user-provided Letterboxd export
- Recent public activity available through Letterboxd RSS feeds
- Public film ratings and likes shown on members' Letterboxd film pages, read by the extension only when the user starts a "full rating lists" scan for selected members

## Storage and transfer

TasteTwin stores application data locally on the user's computer. The Chrome extension sends scan results, including any member film ratings it read, only to the TasteTwin application at `http://127.0.0.1:5173` on the same computer. TasteTwin does not operate a remote analytics or advertising server and does not sell or share this data.

If the user chooses a cloud backup folder, TasteTwin writes backup files into that folder on the same computer. Uploading them is done by the user's own sync application (for example Google Drive, OneDrive, iCloud Drive or Dropbox) under that provider's terms. TasteTwin itself does not connect to those services or receive their credentials. Backups exclude the TMDB token. Turning the option off stops further writes; existing backup files stay in the folder until the user deletes them.

The extension uses this data only to provide its single purpose: transferring user-initiated Letterboxd social-graph and public film-rating scans (`/<username>/films/*`) and user-confirmed follow/unfollow highlight events to the local TasteTwin application. Data is not used for advertising, credit decisions, or purposes unrelated to this feature. No person reads the scan data unless the user deliberately shares it for support.

## Authentication

TasteTwin does not request, collect, or store Letterboxd passwords. The extension activates only when the user clicks a scan button in the popup or opens a valid Letterboxd member profile page to fulfill a pending scan or follow/unfollow highlight request started by the user in the local TasteTwin app (`http://127.0.0.1:5173`), and never reads or transfers Letterboxd passwords or authentication cookies to TasteTwin.

## Deletion

Users can clear imported profiles from the application. Uninstalling TasteTwin and deleting its application-data folder removes locally stored TasteTwin data. Backups written to a user-chosen cloud folder must be deleted from that folder.

Removing the extension clears extension-local scan status and cached scan results through Chrome's extension-storage controls.

## Changes

This policy must be updated before TasteTwin adds remote accounts, cloud storage, analytics, advertising, or any new data-sharing behavior.

## Local-app handoff and follow/unfollow guide (v0.6.4)

When the user initiates a scan or follow/unfollow highlight action from the local TasteTwin desktop app (`http://127.0.0.1:5173`) and opens a valid Letterboxd member profile page, the extension checks that pending local-app request (`claim-scan` / `claim-manage`) exclusively on non-reserved Letterboxd profile routes. For follow/unfollow actions, the extension only highlights Letterboxd's native button and records the confirmation (`relationship-event`) after the user clicks it manually; it never clicks follow/unfollow automatically.
