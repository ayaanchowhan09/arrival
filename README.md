# Arrival (Phase 1)

    cp .env.example .env            # set a password
    docker compose up -d
    docker compose exec db psql -U arrival -d arrival -v ON_ERROR_STOP=1 -f /sql/schema.sql
    docker compose exec db psql -U arrival -d arrival -f /sql/test_constraints.sql
    cd backend && pip install pytest && python -m pytest

Not built yet: API, auth, dashboard, scheduling engine, app, payments, notifications, POS.

## Demo (SQLite, pay at counter)

    cd demo && pip install -r requirements.txt && uvicorn main:app
    # open http://127.0.0.1:8000  (PINs: 1111, 2222; admin key: admin123)

To try it from a phone on trusted Wi-Fi, set ADMIN_KEY, add `--host 0.0.0.0`, and change the seeded PINs.
