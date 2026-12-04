# Contributing to TasteTwin

Thank you for contributing to TasteTwin (`alpalbayrak91-boop/tastetwin`), an MIT-licensed local-first Letterboxd social graph and movie taste matching application.

## 1. Developer Certificate of Origin (DCO 1.1)

No Contributor License Agreement (CLA) is required. Sign off every commit with `git commit -s` so each commit carries a `Signed-off-by: Full Name <email>` trailer confirming your right to contribute under the MIT License.

## 2. Local Setup and Verification Workflow

TasteTwin targets Node.js 22+:

```bash
git clone https://github.com/alpalbayrak91-boop/tastetwin.git
cd tastetwin
npm ci
npm test
npm run test:browser
```

## 3. Repository Hygiene and Pull Request Discipline

1. Open a focused topic branch (`fix/<issue-slug>` or `feat/<feature-slug>`) from `main`.
2. Keep at most one active pull request per contributor workstream; fold follow-up review fixes into the same pull request.
3. Never commit personal Letterboxd exports, cookies, tokens, or local home paths.
4. Express monetary figures strictly with the `USD` code (for example `0.00 USD`), never currency symbols.

## 4. Generative AI Transparency Policy

Every pull request and commit must pass `npm test` and browser verification rather than relying on unverified generative output. Include an explicit commit trailer alongside `Signed-off-by`:

- `GenAI-Use: none` for purely manual human-authored commits, or
- `GenAI-Use: assistive-disclosed` paired with `GenAI-Scope: <concise-scope>` after human review and local test verification.
