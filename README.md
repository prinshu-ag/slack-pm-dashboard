# Slack PM Dashboard

Review sentiment, feature mentions and CSV imports in a React dashboard backed by FastAPI, Pandas, VADER and optional MongoDB.

## Run locally

1. In `backend`, install dependencies with `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env`. Generate a high-entropy operator key with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and set DASHBOARD_API_KEY. Set ALLOWED_ORIGINS to the exact frontend origin; configure MONGO_URI only if needed.
3. Run `uvicorn main:app --reload` from backend.
4. In frontend, copy `.env.example` to `.env`, then `npm ci` and `npm run dev`. Enter the operator key at the unlock screen.

## Production migration

Set DASHBOARD_API_KEY (random, >=32 chars) and ALLOWED_ORIGINS to your exact deployed frontend origin (e.g. https://slack-pm-dashboard-mu.vercel.app) on the BACKEND host. Deploy frontend and backend together over HTTPS. Never put the key in VITE variables, Git, or a public demo. The UI keeps it in memory only and the API rejects access without it; refresh requires unlocking again. Rotate the key to revoke access. Missing configuration fails closed.

This is a single-operator shared dashboard, not a multi-tenant authentication system. All authorized operators can read, upload and delete the same data. For public or multi-user deployment add per-user identity/RBAC, gateway rate limits, request-body limits, persistent audit logging and tenant isolation. The app caps parsed CSVs at 2 MB, 2,000 rows and 5,000 characters per review; configure upstream body limits too (multipart parsing precedes the handler). Review export neutralizes formula-like cells, but treat untrusted spreadsheet data with care.

Run `python -m unittest test_security.py` in backend and `npm run build` in frontend. Verify unlock, manual review, CSV import/export and protected deletion on test data before deployment.
