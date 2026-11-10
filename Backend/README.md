# SkyReserve — Integrated Airline Reservation App (v2)

Frontend + backend integrated into one runnable application.

- **Backend:** Flask 3 + PostgreSQL (opaque token auth, Argon2id, owner-scoped data, rate limiting, audit log)
- **Frontend:** Server-rendered single page (glassmorphism UI) served by the same Flask app — no CORS setup, no separate build step, no Node.js required
- **Database:** PostgreSQL, schema + demo seed data included

---

## Quick start (macOS / Linux / Kali)

**1. Prerequisites:** PostgreSQL 14+ running locally, Python 3.11+.

**2. Create the database (one-time):**

```bash
sudo -u postgres psql
```

```sql
CREATE ROLE airline_app LOGIN PASSWORD 'REPLACE_WITH_A_LONG_RANDOM_DB_PASSWORD';
CREATE DATABASE airline_reservation_v2 OWNER airline_app;
\q
```

**3. Python environment — from the `airline_backend` folder:**

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Generate two **different** random secrets and paste them into `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # → APP_SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(48))"   # → OTP_PEPPER
```

Edit `.env` and set:

```ini
DATABASE_URL=postgresql://airline_app:YOUR_DB_PASSWORD@127.0.0.1:5432/airline_reservation_v2
APP_SECRET_KEY=<first secret>
OTP_PEPPER=<second secret>
```

Leave `APP_ENV=development`, `MAIL_MODE=console`, `COOKIE_SECURE=false` for local use.

**4. Load the schema and demo data (one-time, prompts for the DB password):**

```bash
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f schema.sql
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f seed.sql
```

**5. Run:**

```bash
python run.py
```

Open **http://127.0.0.1:5000/** — the full UI and API are served from this one server.

---

## Windows

1. Install PostgreSQL from postgresql.org (keep note of the superuser password). Install Python 3.11+.
2. Open **SQL Shell (psql)** and run the `CREATE ROLE` / `CREATE DATABASE` statements from step 2 above.
3. In Command Prompt, from the `airline_backend` folder:
   ```bat
   copy .env.example .env
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   (run the secrets command twice; paste both values into `.env`).
4. Edit `.env` as in step 3 above.
5. Load schema and seed:
   ```bat
   psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f schema.sql
   psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f seed.sql
   ```
6. Run: `python run.py` → open http://127.0.0.1:5000/

---

## Daily workflow

1. **Search flights** — public, no login needed (seed routes: KHI→JFK, JFK→KHI, KHI→DXB).
2. **Register & sign in** — header "Sign in" button. Registration prints a 6-digit code to the **API server terminal** (`MAIL_MODE=console`). Enter it on the "Verify email" tab, then sign in.
3. **Book a seat** — select a flight → pick a free seat → choose an existing traveler or fill the form (a traveler profile is created automatically on first booking) → Create booking.
4. **Pay** — the payment step records a **simulated** payment via the demo endpoint.
5. **Manage** — load your bookings, cancel by reference (ticket seats are released).
6. **Operations (admin)** — promote an account, then sign in with it:
   ```sql
   UPDATE app_user SET role = 'admin' WHERE LOWER(email) = LOWER('your@email');
   ```
   The admin area shows occupancy, daily revenue, the audit log, flight status management, a schedule-flight form, and per-flight passenger manifests.

## Tests

```bash
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pytest -q
```

## Project layout

```
airline_backend/
├── airline_api/          # backend package (unchanged from v2)
│   ├── app.py            # Flask API (auth, flights, bookings, admin)
│   ├── frontend.py       # NEW: serves templates/ + static/ at /
│   ├── admin_extras.py   # NEW: GET /api/admin/airplanes
│   ├── config.py, db.py, security.py, mailer.py
├── templates/index.html  # updated UI (auth, admin, manifests)
├── static/               # app.js (rewritten), styles.css (unchanged), integration.css (new)
├── schema.sql, seed.sql
├── requirements.txt
├── run.py, wsgi.py       # updated to register the frontend blueprint
├── .env.example          # regenerated template
├── tests/
└── README_BACKEND.md     # original backend README (full API reference)
```

## What was integrated

- The frontend targeted an **older backend version** and had **no authentication**; every protected call would have failed with 401. It was rewired to the v2 API contract: register → verify → login → in-memory bearer token + HttpOnly-cookie refresh with `X-CSRF-Token`, automatic silent refresh, 401 retry.
- The UI is served by the backend itself (new `frontend.py` blueprint) → same-origin requests; the old `backend_patch.py` (which patched a v1 layout that no longer exists) is obsolete and replaced by this approach.
- Fixed wrong frontend endpoints: `/api/passengers/<id>/bookings` → `/api/bookings`; `POST /api/payments` → `POST /api/bookings/<ref>/payments/demo`; wrong response field `reference` → `booking_reference`.
- Added the missing backend capability `GET /api/admin/airplanes` (needed by the admin schedule-flight form, which requires valid `airplane_id` values).
- Exposed previously unreachable backend features in the UI: email verification, password reset, traveler-profile reuse across bookings, admin flight creation, flight status transitions, and the passenger manifest (moved from `alert()` to a proper modal).

See `README_BACKEND.md` for the complete API reference, security design notes, and production checklist.
