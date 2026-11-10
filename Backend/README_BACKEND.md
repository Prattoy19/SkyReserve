# Airline Reservation Backend (Flask + PostgreSQL)

For the complete Kali Linux command-by-command installation and run instructions, see [`KALI_SETUP.md`](KALI_SETUP.md).

A backend-only airline reservation/database project for a separate frontend. It includes PostgreSQL schema and demo data, a Flask JSON API, email verification, password hashing, revocable opaque API tokens, owner-scoped passenger/booking routes, seat-conflict protection, admin reports, a **simulated** payment route, and an OpenAPI contract in `openapi.yaml` for your friend’s UI integration.

> **Security note:** This is a classroom/demo foundation, not a security certification or a production payment system. No project can promise that every possible attack is prevented. Use HTTPS, keep dependencies updated, review deployment settings, and test the finished frontend and server together.

## Important design choices

- Accounts are separate from traveler/passenger profiles. A user can manage more than one traveler profile.
- Passwords are hashed with Argon2id. The app never stores or returns a plaintext account password.
- Login issues a short-lived opaque access token. The longer-lived refresh token is stored in an `HttpOnly` cookie and rotated on refresh. Token hashes—not raw tokens—are stored in PostgreSQL. This project intentionally does **not** use JWT.
- Verification and password-reset codes/tokens are single-use and expire. In local development, email messages are printed to the API terminal. In deployment, configure SMTP; do not use console email mode. If using Gmail SMTP, use an app password with two-step verification—not your normal Gmail password—and keep it only in `.env`/the deployment secret manager.
- Every passenger and booking lookup is scoped to the authenticated account. Admin reports require the database `admin` role.
- A PostgreSQL partial unique index prevents two non-cancelled tickets from claiming the same seat on the same flight. The booking endpoint also locks the flight row while it validates and creates a ticket.
- SQL values are passed as parameters. Do not replace those parameters with f-strings or string concatenation.
- The payment endpoint is explicitly a demo simulator. It does not charge a card or move money.

## 1. Install on Kali Linux

```bash
sudo apt update
sudo apt install postgresql postgresql-contrib python3-full python3-venv python3-pip -y
sudo systemctl enable --now postgresql
```

Create a dedicated database login and database. Use a strong, unique password instead of the example value. A URL-safe random value is convenient for `DATABASE_URL`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(24))"
sudo -u postgres psql
```

At the `psql` prompt:

```sql
CREATE ROLE airline_app LOGIN PASSWORD 'REPLACE_WITH_A_LONG_RANDOM_DB_PASSWORD';
CREATE DATABASE airline_reservation_v2 OWNER airline_app;
\q
```

The runtime app uses `airline_app`, **not** the PostgreSQL `postgres` superuser. The database is deliberately named `airline_reservation_v2` so it does not overwrite the database from your earlier project. Keep the old database until you have backed up and decided whether to migrate its data. For a production deployment, use a separate migration/owner role with only the runtime grants the app requires.

## 2. Create the local environment

From the `airline_backend` directory:

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Edit `.env` and set the database URL to the password you chose. Generate two different secrets and paste them into `APP_SECRET_KEY` and `OTP_PEPPER`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

For local use, keep `APP_ENV=development`, `MAIL_MODE=console`, and `COOKIE_SECURE=false`. The verification code and password-reset token will appear in the API terminal, not in the HTTP response. This is only for local development.

For real email delivery, set `MAIL_MODE=smtp`. Example Gmail settings are `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USERNAME=your-address@gmail.com`, and `SMTP_PASSWORD=your-Gmail-app-password`; enable two-step verification and use a Gmail app password, never your normal Gmail password. Keep the app password only in `.env` or a deployment secret manager.

The frontend origin must exactly match one of the comma-separated entries in `CORS_ORIGINS`, for example:

```text
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

Use the same hostname consistently in the browser (`localhost` versus `127.0.0.1` matters for cookies).

## 3. Create the schema and demo data

These scripts are for a **new, empty project database**. The schema script is a schema definition, not a migration for your older database. Back up anything important before resetting a database.

```bash
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f schema.sql
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -f seed.sql
```

`psql` will prompt for the database password. Verify the setup:

```bash
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -c "\dt"
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -c "SELECT flight_id, flight_number, scheduled_departure FROM flight ORDER BY scheduled_departure;"
```

The seed flights are scheduled relative to the time you run the seed script, so they are upcoming for a fresh demo. Avoid running `seed.sql` repeatedly: its reference rows and seats are conflict-safe, but each run intentionally creates a new set of relative flight dates.

## 4. Start the API

```bash
source .venv/bin/activate
python run.py
```

The development server binds to `127.0.0.1:5000` with debug mode off. For a public deployment, do not expose Flask's development server. Use a production WSGI server (for example Gunicorn) behind a correctly configured HTTPS reverse proxy, set `APP_ENV=production`, `COOKIE_SECURE=true`, configure SMTP, and use a shared rate-limit store such as Redis.

Health check:

```bash
curl http://127.0.0.1:5000/api/health
```

## 5. Account and booking flow

### Register

```bash
curl -i -X POST http://127.0.0.1:5000/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","email":"alice@example.com","password":"Use-a-long-demo-password-123!"}'
```

In local console-email mode, copy the six-digit code from the API server terminal. The code expires after 10 minutes and is limited to five attempts.

### Verify the email

```bash
curl -X POST http://127.0.0.1:5000/api/auth/verify-email \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","code":"REPLACE_WITH_CODE"}'
```

### Sign in

```bash
curl -i -c cookies.txt -X POST http://127.0.0.1:5000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"identifier":"alice","password":"Use-a-long-demo-password-123!"}'
```

The response contains a short-lived `access_token`. The refresh token is set as an `HttpOnly` cookie; it is not returned as JSON. Protected API requests use:

```text
Authorization: Bearer <access_token>
```

For a browser frontend, make the login request with `credentials: "include"` so the browser accepts the refresh cookie. Keep the access token in memory where possible; do not put long-lived tokens in `localStorage`. On refresh, send the refresh cookie with `credentials: "include"` and copy the readable `airline_csrf` cookie into the `X-CSRF-Token` header. Use `credentials: "include"` on logout too so the browser accepts the cookie-clearing response. The configured CORS origin must match the frontend exactly, and the frontend and API should use the same hostname (both `localhost`, not one `localhost` and one `127.0.0.1`).

### Search and get seats (public)

```bash
curl 'http://127.0.0.1:5000/api/flights/search?from=KHI&to=JFK'
curl 'http://127.0.0.1:5000/api/flights/1/seats'
```

### Add a traveler profile (signed in)

```bash
curl -X POST http://127.0.0.1:5000/api/passengers \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <access_token>' \
  -d '{"first_name":"Ali","last_name":"Khan","email":"ali@example.com","passport_no":"AB1234567","date_of_birth":"1998-04-12"}'
```

### Book a seat (signed in)

Use a `passenger_id` returned by your own `/api/passengers/me` response and a `seat_id` returned for the selected flight:

```bash
# Replace these with numeric IDs from your own passenger list and the selected flight's seat list.
FLIGHT_ID=1
PASSENGER_ID=2
SEAT_ID=181
curl -X POST http://127.0.0.1:5000/api/bookings \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer <access_token>' \
  -d "{\"flight_id\":$FLIGHT_ID,\"passenger_id\":$PASSENGER_ID,\"seat_id\":$SEAT_ID}"
```

The numeric values above are examples only; IDs depend on your database. Get an available seat from `/api/flights/<flight_id>/seats` and a passenger ID from `/api/passengers/me`. A double-booking attempt returns HTTP `409`; the database unique index remains the final safeguard even if two requests arrive at the same time.

### View or cancel your own bookings

```bash
curl -H 'Authorization: Bearer <access_token>' http://127.0.0.1:5000/api/bookings
curl -H 'Authorization: Bearer <access_token>' http://127.0.0.1:5000/api/bookings/<booking_reference>
curl -X POST -H 'Authorization: Bearer <access_token>' http://127.0.0.1:5000/api/bookings/<booking_reference>/cancel
```

A different account gets `404` for another user's booking, so references are not treated as authorization secrets.

## 6. Admin access

Registration always creates a `customer`. It never accepts a role from the user. After registering and verifying an account, a database owner can promote the intended demo account manually:

```bash
psql -h 127.0.0.1 -U airline_app -d airline_reservation_v2 \
  -c "UPDATE app_user SET role = 'admin' WHERE LOWER(email) = LOWER('admin@example.com');"
```

Admin endpoints require an access token belonging to an account whose role is `admin`:

- `GET /api/admin/flights`
- `POST /api/admin/flights` (requires an active airplane and timezone-aware ISO-8601 departure/arrival values; overlapping aircraft schedules are rejected)
- `PATCH /api/admin/flights/<flight_id>/status` (allowed status transitions are checked; cancelling a flight releases its seats)
- `GET /api/admin/occupancy`
- `GET /api/admin/revenue`
- `GET /api/admin/flights/<flight_id>/manifest`
- `GET /api/admin/audit?limit=50`

Do not promote ordinary users in a deployed system without an audited admin-management process.

An admin can add a flight with `POST /api/admin/flights`. The timestamps must include a timezone, and the airplane must be active and free during that time:

```json
{
  "flight_number": "PK901",
  "airplane_id": 2,
  "departure_airport": "KHI",
  "arrival_airport": "JFK",
  "scheduled_departure": "2027-01-15T08:00:00+05:00",
  "scheduled_arrival": "2027-01-15T20:30:00-05:00",
  "base_price": 850.00
}
```

Send it as JSON with the admin bearer access token. The airport codes and airplane ID must already exist.

## API summary

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/health` | Public |
| POST | `/api/auth/register` | Public, rate limited |
| POST | `/api/auth/verify-email` | Public, rate limited |
| POST | `/api/auth/resend-verification` | Public, rate limited |
| POST | `/api/auth/login` | Public, rate limited |
| POST | `/api/auth/refresh` | Refresh cookie + CSRF header |
| POST | `/api/auth/logout` | Current access token or refresh cookie + CSRF header |
| GET | `/api/auth/me` | Access token |
| POST | `/api/auth/password-reset/request` | Public, rate limited |
| POST | `/api/auth/password-reset/confirm` | One-time reset token |
| GET | `/api/flights/search` | Public |
| GET | `/api/flights/<id>/seats` | Public |
| POST | `/api/passengers` | Access token; profile owned by caller |
| GET | `/api/passengers/me` | Access token; own profiles only |
| POST | `/api/bookings` | Access token; passenger must be caller-owned |
| GET | `/api/bookings` | Access token; own bookings only |
| GET | `/api/bookings/<reference>` | Access token; owner only |
| POST | `/api/bookings/<reference>/cancel` | Access token; owner only |
| POST | `/api/bookings/<reference>/payments/demo` | Access token; simulated only |
| GET | `/api/admin/flights` | Admin access token |
| POST | `/api/admin/flights` | Admin access token |
| PATCH | `/api/admin/flights/<id>/status` | Admin access token |
| GET | `/api/admin/...` reports and manifest | Admin access token |

## Production checklist

- Set `APP_ENV=production`, strong independent secrets, `COOKIE_SECURE=true`, and `MAIL_MODE=smtp`.
- Use HTTPS, a production WSGI server, a firewall, and a narrowly scoped `CORS_ORIGINS` list.
- Use a shared rate-limit backend (Redis) with Flask-Limiter when running more than one API worker.
- Keep database credentials out of source control and use a least-privilege runtime database role.
- Configure backups, log rotation, monitoring, and dependency/security updates.
- Do not enable real payments by changing a flag; integrate a payment provider and verify provider-signed webhooks server-side.
- There is no file-upload endpoint in this project. If one is added, design and test its validation and storage separately.

## Tests

```bash
source .venv/bin/activate
pytest -q
```

The included tests cover password hashing, token digests, CSRF-token signatures, unauthenticated route guards, invalid input rejection, and security headers. For a real concurrency check, sign in, create a traveler profile, choose a free seat, then set these values in a terminal and run the script (it intentionally consumes the chosen seat):

```bash
export API_URL=http://127.0.0.1:5000
export ACCESS_TOKEN='your-short-lived-access-token'
export FLIGHT_ID=1
export PASSENGER_ID=your-passenger-id
export SEAT_ID=your-free-seat-id
python scripts/test_concurrency.py
```

Exactly one request should return HTTP `201` and the other HTTP `409`. Before a demo, also test the real database/API flow: missing auth, wrong-user booking access, non-admin access to admin routes, expired/reused verification and reset tokens, and two simultaneous attempts to book the same free seat.
