# Phase 2: run the API (Windows)

1. Create a Supabase project. In its SQL editor run `db/schema.sql`, then `db/002_phase2.sql`.
2. `cd backend`, then `copy .env.example .env`. Fill in the project URL and the
   **Session pooler** connection string (Connect button). Never commit `.env`.
3. The project must use asymmetric JWT signing keys (Settings > JWT Keys).
4. `py -m pip install -r requirements.txt`
5. `py -m uvicorn app.main:app --env-file .env --port 8001`, then open http://127.0.0.1:8001/docs

Make yourself admin after your first `GET /me`:
`UPDATE users SET is_admin = true WHERE id = '<your id>';`

Sign-up and login happen through Supabase's client SDK; this API only verifies the token.

Not done: online payment (orders stay `payment_pending`), offline orders, opening hours,
item customisation, rate limiting, connection pooling. The demo still runs separately on SQLite.
