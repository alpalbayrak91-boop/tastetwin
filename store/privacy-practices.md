# Chrome Web Store Privacy Practices

## Single purpose

User-initiated scanning of the current member's visible Letterboxd following/follower graph and members' public film ratings pages (`/<username>/films/*`), transferring that result to the TasteTwin application running locally on the same computer.

## Permission justifications

- `activeTab`: Sends the explicit scan command to the active Letterboxd profile tab after the user clicks a scan button.
- `storage`: Stores only the last scan result, timestamp, and progress so interrupted popup sessions can resume displaying status.
- `https://letterboxd.com/*`: Reads follower/following pages and public film ratings grid pages (`/<username>/films/*`) needed for the user-requested social graph and taste-matching scan.
- `http://127.0.0.1:5173/*`: Transfers the completed scan to the TasteTwin application on the same computer.

## Data disclosures

- Website content: Yes. Letterboxd usernames, public display names, avatars, following/follower relationships, and public film titles, years, slugs, star ratings, and liked flags on `/<username>/films/*` pages visible to the user.
- Web history: No.
- Authentication information: No. Passwords and authentication cookies are not read or transferred.
- Personally identifiable information: Usernames and public display names only, used for the extension's stated purpose.
- User activity: The extension runs only when the user clicks a scan button in the popup or opens a valid Letterboxd member profile route (`/<username>/`, `/<username>/following/`, `/<username>/followers/`, `/<username>/films/*`) to fulfill a pending local-app request (`claim-scan`, `claim-manage`, `relationship-event`) initiated by the user in the local TasteTwin app (`http://127.0.0.1:5173`). Non-profile Letterboxd system routes (`/film/*`, `/search/*`, `/settings/*`, `/watchlist/*`, etc.) and non-profile subpaths (`/<username>/film/*`, `/<username>/list/*`) are ignored. When the user opens `http://127.0.0.1:5173`, `chrome.tabs.onUpdated` checks for any unsent cached scan in extension storage and resends it to the local app. Follow/unfollow actions always require the user's manual click on Letterboxd's native control. No analytics or advertising tracking is performed.

## Limited use certification

The extension's use of information received from Chrome APIs complies with the Chrome Web Store User Data Policy, including the Limited Use requirements. Data is used only for the extension's single purpose, is not sold, is not used for advertising, and is not transferred to third parties.

## Remote code

No. All executable extension code is included in the uploaded package.

## Privacy policy URL

https://github.com/alpalbayrak91-boop/tastetwin/blob/main/PRIVACY.md
