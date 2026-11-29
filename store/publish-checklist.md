# Chrome Web Store Publish Checklist (v0.6.4)

1. Merge the hardened release PR into `main` on GitHub **before** submitting for review so `https://github.com/alpalbayrak91-boop/tastetwin/blob/main/PRIVACY.md` serves the updated v0.6.4 Privacy Policy during Chrome Web Store verification.
2. Open the Chrome Web Store Developer Dashboard (first-time item creation must be performed manually in the Dashboard; subsequent updates can use Chrome Web Store API v2 `POST https://chromewebstore.googleapis.com/upload/v2/publishers/{PUBLISHER_ID}/items/{EXTENSION_ID}:upload` and `:publish`).
3. Choose **Add new item** and upload `public/tastetwin-extension.zip` (v0.6.4).
4. Store listing: paste `store/listing-tr.md`, choose **Social & Communication**, and upload `store/assets/store-icon-128.png` (128x128), `store/assets/screenshot-extension-1280x800.png` and `store/assets/screenshot-social-1280x800.png` (1280x800), and `store/assets/promo-small-440x280.png` (440x280).
5. Privacy practices: copy the single-purpose, permission-justification, Limited Use certification, and data-disclosure answers from `store/privacy-practices.md` (or Turkish equivalents from `store/dashboard-fields-tr.md`).
6. Distribution: choose Public, all supported regions, and free.
7. Reviewer test instructions: start the local TasteTwin app (`npm start` on `http://127.0.0.1:5173`), open a public Letterboxd profile tab (`https://letterboxd.com/<username>/`), open the TasteTwin Scanner popup, click **Takip + baglantili agi tara** (`#full-scan`), and verify that following/follower counts appear both in the popup and in the local TasteTwin app.
8. Submit for review with deferred publishing disabled if immediate release after approval is desired.
