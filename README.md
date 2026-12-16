# National Student Hostel Booking and Management System

## Setup

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The default local database is SQLite. Set `DATABASE_URL` to a PostgreSQL connection string for production.

## Environment variables

- `SECRET_KEY`
- `DATABASE_URL`
- `ALLOWED_HOSTS`
- `DARAJA_CONSUMER_KEY`
- `DARAJA_CONSUMER_SECRET`
- `DARAJA_SHORTCODE`
- `DARAJA_PASSKEY`
- `DARAJA_CALLBACK_URL`
- `DARAJA_ENVIRONMENT`
- `CHANNEL_LAYER_BACKEND`
- `MATRIX_HOMESERVER_URL`
- `MATRIX_SERVER_NAME`
- `MATRIX_REGISTRATION_SHARED_SECRET`
- `MATRIX_CREDENTIAL_PEPPER`

## Matrix account provisioning (Phase 1)

For local development, copy `.env.example` to `.env` and configure the Matrix
values from the Synapse server configuration. Keep the registration shared
secret and `MATRIX_CREDENTIAL_PEPPER` private on the Django server; do not put
either value in browser code or commit `.env`. Generate a separate, high-entropy
pepper and keep it stable and backed up: Django derives a per-user Matrix login
credential from it without storing a plaintext Matrix password. Rotating the
pepper requires a planned credential migration.

Eligible Django registrations are provisioned after the Django transaction
commits. If Synapse is unavailable or provisioning configuration is missing,
the Django account remains usable with a null `matrix_user_id` and can be
retried later. Apply migrations, then backfill existing accounts with:

```powershell
python manage.py migrate
python manage.py provision_matrix_accounts --dry-run
python manage.py provision_matrix_accounts
```

The command supports `--user-id <id>` for a controlled retry. Provisioning is
idempotent and does not store Synapse access tokens or Matrix passwords. This
phase only maps accounts; it does not create rooms or enable messaging.

## M-Pesa

When Daraja credentials are absent, the application records a pending payment without calling an external service. Configure credentials and expose a public callback URL before production use. The callback is idempotent and only verified result callbacks mark bookings successful.

## Messaging encryption status

Matrix account mapping is the first integration phase only. Matrix rooms,
browser-side encryption, device verification and key recovery are not yet
implemented. The current Django messaging interface must remain fail closed
for message sending until the official Matrix JavaScript SDK integration has
been implemented and verified. Do not enable messaging by changing the
development feature gate.

picture of it
![alt text](image.png)