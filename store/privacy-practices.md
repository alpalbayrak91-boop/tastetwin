# Chrome Web Store Privacy Practices

## Single purpose

User-initiated scanning of the current member's visible Letterboxd following/follower graph, reading members' public film ratings pages (`/<username>/films/*`), and highlighting native follow/unfollow controls on eligible profile pages for the TasteTwin application running locally on the same computer (`http://127.0.0.1:5173`).

## Permission justifications

- `activeTab`: Sends the explicit scan or cancel command from the popup to the active Letterboxd profile tab when the user clicks a button.
- `storage`: Stores only the last scan result (`lastScan`), scan history summary, cancel flag, and live progress (`scanStatus`) in `chrome.storage.local` so popup sessions and local app reloads can resume seamlessly.
- `https://letterboxd.com/*`: Reads following/follower pages and public film ratings grid pages (`/<username>/films/*`) for user-requested social graph and taste-matching scans, and highlights native follow/unfollow controls when requested from the local app.
- `http://127.0.0.1:5173/*`: Communicates exclusively with the local TasteTwin desktop server on the same computer via `/api/letterboxd/bridge`, `/api/extension/progress`, `/api/extension/checkpoint`, `/api/extension/claim-scan`, `/api/extension/claim-manage`, `/api/letterboxd/relationship-event`, and `/api/letterboxd/member-films`, including cached scan resend when a `http://127.0.0.1:5173/` tab finishes loading (`chrome.tabs.onUpdated`).

## Data disclosures

- Website content: Yes. Letterboxd usernames, public display names, avatars, following/follower relationships, and public film titles, years, slugs, star ratings, and liked flags on `/<username>/films/*` pages visible to the user.
- Web history: No.
- Authentication information: No. Passwords and authentication cookies are not read or transferred.
- Personally identifiable information: Usernames and public display names only, used strictly for the extension's stated single purpose.
- User activity: The extension runs only when (1) the user clicks a scan button in the popup, (2) the user opens an eligible non-reserved Letterboxd profile route (`/<username>/`, `/<username>/following/*`, `/<username>/followers/*`, `/<username>/films/*`) while a pending scan/follow-highlight request (`claim-scan` / `claim-manage`) initiated in the local TasteTwin app (`http://127.0.0.1:5173`) is waiting, or (3) a `http://127.0.0.1:5173/` tab finishes loading (`chrome.tabs.onUpdated`), triggering a cached scan resend from `chrome.storage.local`. Reserved system routes (`/film/*`, `/search/*`, `/settings/*`, `/watchlist/*`, `/api/*`, etc.) and non-profile subpaths (`/<username>/film/*`, `/<username>/list/*`) are strictly ignored. Follow/unfollow actions always require the user's manual click on Letterboxd's native control before reporting `relationship-event`. No analytics or advertising tracking is performed.

## Limited use certification

The extension's use of information received from Chrome APIs complies with the Chrome Web Store User Data Policy, including the Limited Use requirements. Data is used only for the extension's single purpose, is not sold, is not used for advertising, and is not transferred to third parties.

## Remote code

No. All executable extension code is included in the uploaded package.

## Privacy policy URL

https://github.com/alpalbayrak91-boop/tastetwin/blob/main/PRIVACY.md
