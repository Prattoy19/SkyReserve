# SkyReserve

SkyReserve is an integrated airline reservation application built as a
project demonstration. It combines a Flask backend, a browser-based
frontend, a PostgreSQL database, and an AI-based discount recommendation
feature.

The frontend is served by the Flask application. A separate frontend
build process or Node.js installation is not required.

## Installation

For step-by-step instructions to install and run SkyReserve on a fresh Windows computer, see the [Windows Installation Guide](Backend/INSTALLATION_GUIDE.txt).

## Features

-   Search available flights.
-   Register, verify an email address, and sign in.
-   Manage passenger information and bookings.
-   Select seats and generate tickets.
-   Record demonstration payments.
-   Provide customer support and receive notifications.
-   Detect flight delays and cancellations, notify affected passengers, recommend available same-route alternatives, and support rebooking in the original fare class.
-   Provide administrator tools for managing users and airline
    operations.
-   Recommend flight discounts using a trained machine-learning model.
-   Provide a floating SkyReserve FAQ assistant that matches common travel questions to project-approved answers and directs uncertain questions to Support.
-   Offer optional demo visa OCR screening for expiry-date and destination text, with automatic cancellation and full simulated-ledger refund for clear failures.
-   Issue a signed-QR electronic demo boarding pass after payment and ticket verification.

The AI discount feature uses simulated training data. Its
recommendations are a project demonstration and should not be
interpreted as validated real-world pricing advice.

### Flight Disruption & Recovery

When an administrator changes a flight to **delayed** or **cancelled**,
SkyReserve records a recovery incident and creates customer notifications
for passengers with active tickets. The customer Flight Recovery page
shows the incident and searches for direct alternative flights on the
same route within seven days, with an available seat in the original fare
class. Options receive a transparent score based on arrival time versus
the original scheduled arrival.

Customers can select a seat and rebook into the same booking while
retaining the original ticket price and fare class. Rebooking is recorded
in the audit log. Demonstration payments are handled as demo records;
this feature does not process real refunds or real card charges.
If no matching seat is available, customers should contact support.

### Travel Assistant, Visa Demo Check & e-Boarding Pass

The floating **SkyReserve AI Travel Assistant** appears at the bottom-right of customer
pages. A local TF-IDF text vectorizer and Logistic Regression classifier
identify the intent of common questions about booking, demo payments,
baggage information, account access, flight recovery, visa checks, and
boarding passes, then return a reviewed project FAQ answer. The model
uses a small curated example-question dataset; it is not a generative LLM.
It does not call a paid external AI service or store chat history, and
low-confidence questions are directed to Customer Support.

During booking, customers may upload a demo visa as a PDF, JPG, or PNG.
The local OCR workflow reads labeled validity dates and destination-country
text and compares them with the booked flight's scheduled departure and
destination airport. Clear expired, not-yet-valid, or destination-mismatch
results cancel the booking and mark any completed demo payment as fully
refunded in the project ledger. Unreadable or uncertain documents are
sent to manual review and do not trigger automatic cancellation. Uploaded
file bytes are processed in memory and discarded; only the result is
stored.

This is a limited classroom demonstration, not official immigration
verification. It does not determine whether a visa is legally required,
verify authenticity, entry count, nationality-specific rules, or transit
requirements. Real travel-document decisions require current government
or airline-approved data.

After demo payment is completed, SkyReserve issues an electronic boarding
pass containing the passenger name, carrier/flight name, flight number,
route, scheduled departure/arrival, seat, and a signed QR verification
URL. The QR token contains no passport or visa data. The pass is a
project demonstration and is not accepted as an official airline boarding
pass or check-in credential.

## Technology

-   Python and Flask
-   PostgreSQL
-   HTML, CSS, and JavaScript
-   Waitress (Windows local application server)
-   TensorFlow / Keras, NumPy, pandas, scikit-learn, and joblib

The clean second-computer installation was verified on Windows 11
with Python 3.13.17 and PostgreSQL 18.7. Git 2.56.1.windows.2 was also
verified during the installation test.

## Project structure

``` text
SkyReserve/
├── Backend/
│   ├── airline_api/
│   ├── requirements.txt
│   ├── .env.example
│   ├── run.py
│   ├── wsgi.py
│   ├── start_waitress.bat
│   └── set_owner_password.py
├── Frontend/
├── AI Algorithm/
│   ├── skyreserve_neural_network.keras
│   └── skyreserve_scaler.joblib
├── Database/
│   ├── schema.sql
│   ├── seed.sql
│   └── migration files
└── README.md
```

Keep the four main project folders together. The backend locates the
frontend, database configuration, and AI model assets using the project
structure.

## Windows installation

These instructions are for a fresh local installation on Windows 10 or
Windows 11. Run the PowerShell commands from the project root unless a
step says otherwise.

### 1. Install prerequisites

Install:

1.  64-bit Python 3.13.
2.  PostgreSQL 18.
3.  Git, if you are cloning the repository.

During PostgreSQL installation, remember the password you create for the
PostgreSQL administrator account named `postgres`.

After cloning or copying the project, open PowerShell and move into the
project folder. For example:

``` powershell
cd D:\SkyReserve
```

Use the actual folder location on your computer.

### 2. Create the PostgreSQL role and database

Open **SQL Shell (psql)** from the Windows Start menu. Connect to the
local PostgreSQL server using the default host (`localhost`), port
(`5432`), username (`postgres`), and the administrator password you
created during installation.

At the `postgres` SQL prompt, run the following statements. Replace the
example password with a strong password of your own:

``` sql
CREATE ROLE airline_app LOGIN PASSWORD 'REPLACE_WITH_A_STRONG_PASSWORD';
CREATE DATABASE airline_reservation_v2 OWNER airline_app;
```

Then exit SQL Shell:

``` text
\q
```

Keep the application database password available for the `.env`
configuration step. Do not use the PostgreSQL `postgres` administrator
account as the application's database account.

These statements are for a new installation where the role and database
do not already exist. If either already exists, do not blindly run the
statements again; inspect the existing PostgreSQL setup first.

### 3. Create the Python virtual environment

In PowerShell, from the project root:

``` powershell
cd .\Backend
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r .\requirements.txt
```

The activation command may be blocked by the PowerShell execution policy
on some computers. If that happens, open a PowerShell session with
permission to run the activation script, or use the virtual-environment
Python directly:

``` powershell
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

The requirements include the AI libraries as well as the backend
packages. Package installation on a clean computer is part of the
second-computer test; if pip reports that a package has no compatible
distribution, record the complete error rather than changing package
versions at random.

### 4. Create and configure `.env`

Stay in the `Backend` folder. Copy the example configuration:

``` powershell
Copy-Item .\.env.example .\.env
```

Generate two separate random secrets:

``` powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run the command twice. Use the first output for `APP_SECRET_KEY` and the
second output for `OTP_PEPPER`. They must be different values and each
must be at least 32 characters long.

Open the new `.env` file:

``` powershell
notepad .\.env
```

Update these settings:

``` ini
APP_ENV=development
DATABASE_URL=postgresql://airline_app:YOUR_DATABASE_PASSWORD@127.0.0.1:5432/airline_reservation_v2
APP_SECRET_KEY=PASTE_FIRST_RANDOM_SECRET_HERE
OTP_PEPPER=PASTE_SECOND_RANDOM_SECRET_HERE
COOKIE_SECURE=false
REFRESH_COOKIE_SAMESITE=Strict
MAIL_MODE=console
RATELIMIT_STORAGE_URI=memory://
SIMULATED_PAYMENTS=true
```

Replace the database password and both secret placeholders with your own
values. Keep the other settings from `.env.example` unless you have a
specific reason to change them.

If the database password contains URL-reserved characters (for example
`@`, `:`, `/`, or `#`), URL-encode the password portion of
`DATABASE_URL`. Do not change the username, host, port, or database
name.

Save the file. Never upload or share `.env`. The `.env.example` file is
the safe template; `.env` contains your local credentials.

#### Optional: Enable real email delivery with Gmail

The default `MAIL_MODE=console` setting is recommended for the first
installation and local testing. Verification codes and password-reset
tokens appear in the SkyReserve server terminal. No email account is
required.

If you want SkyReserve to send real emails, you can configure Gmail SMTP
using your own Google account and App Password.

Follow the separate guide:

**[Optional Gmail SMTP Setup](Backend/SMTP_SETUP.txt)**

This setup is optional. You do not need the project leader's email
account. Never share your Gmail password or App Password, and never
upload your `.env` file to GitHub.

### 5. Initialize the database

Open a **second PowerShell window** at the project root, or return to
the project root in the current window. The PostgreSQL command-line
client `psql.exe` is commonly installed in the PostgreSQL `bin` folder.
The examples below use the default PostgreSQL 18 installation path.

Run each command once, in this order. Enter the `airline_app` database
password when prompted.

``` powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\schema.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\seed.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\ai_discount_migration.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\support_migration_v2.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\notification_center_migration.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\notification_customer_reply_migration.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\flight_disruption_recovery_migration.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\travel_documents_migration.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -U airline_app -d airline_reservation_v2 -v ON_ERROR_STOP=1 -f .\Database\owner_security_migration.sql
```

If PostgreSQL was installed in a different folder, change the `psql.exe`
path to match that installation. You can locate it with:

``` powershell
Get-ChildItem "C:\Program Files\PostgreSQL" -Filter psql.exe -Recurse -ErrorAction SilentlyContinue
```

Important database notes:

-   Run `schema.sql` before the feature migrations.
-   Run `seed.sql` on a new database to add the demonstration records.
    It is safe to re-run: existing reference data and flight numbers are
    not duplicated. The updated seed provides 54 demonstration flights
    across the six supported airports, including same-route alternatives
    used by the Flight Recovery demonstration.
-   Use `support_migration_v2.sql`, not the older
    `support_migration.sql`.
-   The notification migrations depend on the notification table created
    by the support migration, so keep their order.
-   Run `flight_disruption_recovery_migration.sql` after both notification
    migrations to add the recovery tables and notification type.
-   Run `travel_documents_migration.sql` after the recovery migration to
    create visa-check and electronic boarding-pass records.
-   For an already initialized database, apply only the new recovery
    migration once, then rerun `seed.sql` to add the alternative flights;
    do not rerun `schema.sql` or the older migrations. Apply
    `travel_documents_migration.sql` once after the recovery migration.
-   Do not run every SQL file indiscriminately or rerun initialization
    against a database that already contains data.
-   These instructions describe a fresh database setup. If a command
    fails, stop and resolve the error before running later migrations.

### 6. Set the initial owner password

In the PowerShell window where the backend virtual environment is
active, from the `Backend` folder, run:

``` powershell
python .\set_owner_password.py
```

Follow the prompts to enter and confirm the initial owner password. The
script is designed to refuse overwriting an owner password that has
already been configured.

### 7. Start SkyReserve

From the `Backend` folder, with the virtual environment and `.env`
configured, run:

``` powershell
.\start_waitress.bat
```

Wait for the server to start. Open a browser on the same computer and
visit:

**http://127.0.0.1:5000/**

Keep the server window open while using the application. To stop the
server, press `Ctrl+C` in that window.

## Local demonstration settings

The example configuration is intended for local development:

-   `MAIL_MODE=console` prints email verification codes and
    password-reset tokens in the server terminal instead of sending real
    email.
-   `SIMULATED_PAYMENTS=true` enables the demonstration payment flow. It
    does not process real payments.
-   `RATELIMIT_STORAGE_URI=memory://` is intended for a single local
    application process.
-   `COOKIE_SECURE=false` is for local HTTP testing. Production must use
    HTTPS and secure cookies.

The application checks that `APP_SECRET_KEY` and `OTP_PEPPER` are
different random secrets of at least 32 characters. Do not use the
example placeholder values.

This local configuration is not a production deployment recipe. A public
deployment needs an appropriate HTTPS setup, secure cookie settings,
real SMTP configuration, production-grade rate-limit storage, and a
separate security and deployment review.

## Troubleshooting

**`psql` is not recognized**

Use the full path to `psql.exe`, as shown in the database instructions,
or locate the executable under `C:\Program Files\PostgreSQL`.

**Database connection fails**

Check that the PostgreSQL Windows service is running, the database is
named `airline_reservation_v2`, the role is `airline_app`, and the
password in `DATABASE_URL` matches the role password.

**The application says a secret is missing or invalid**

Check that `.env` exists in the `Backend` folder. Confirm that both
secrets are present, at least 32 characters long, and different.

**Email verification code is not arriving in an inbox**

With `MAIL_MODE=console`, no email is sent. Look in the PowerShell
window running the application for the verification code.

**Port 5000 is already in use**

Another process may already be running the application or using that
port. Stop the other process before starting SkyReserve again.

**Python package installation fails**

Keep the full pip error output. Check the Python version and
architecture, then investigate the specific package compatibility issue
before changing `requirements.txt`.

## Project notes

-   Keep `Backend`, `Frontend`, `AI Algorithm`, and `Database` together
    in the same project directory.
-   Keep the trained model (`skyreserve_neural_network.keras`) and
    scaler (`skyreserve_scaler.joblib`) in the `AI Algorithm` folder.
    The backend uses these files for AI discount recommendations.
-   Do not commit `.env`, database passwords, secret keys, customer
    uploads, local database backups, or temporary diagnostic files.
-   A clean installation was completed on a second Windows 11 computer.
    The installation guide records the tested commands and setup results.
