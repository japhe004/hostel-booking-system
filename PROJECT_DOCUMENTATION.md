# Hostel Booking and Management System — Documentation

## Overview
Django-based platform connecting university students in Kenya with landlords. Includes bookings, M-Pesa payments, and E2EE messaging via Matrix.

## Tech Stack
- Django (Python), Channels (WebSockets)
- Matrix Synapse (message transport/storage)
- Matrix JS SDK (browser E2EE)
- Bootstrap 5 frontend

## Key Apps
- accounts: users, roles, Matrix provisioning
- properties: hostels, rooms
- bookings: reservations
- payments: M-Pesa
- messaging: conversations, Matrix room sync
- administration: admin operations

## Messaging Architecture
- Django manages users, roles, conversations, membership
- Synapse provides rooms and message storage
- Browser Matrix JS SDK handles E2EE
- MESSAGING_E2EE_READY=False until encrypted workflow verified

## Configuration
Set in .env: MATRIX_HOMESERVER_URL, MATRIX_SERVER_NAME, MATRIX_REGISTRATION_SHARED_SECRET, MATRIX_CREDENTIAL_PEPPER, MATRIX_ROOM_SERVICE_LOCALPART.

## Running
```
python manage.py runserver
```
Static files in static/, templates in templates/.

## Notes
- No plaintext messaging fallback
- Keep messaging fail-closed until E2EE verified

## Appendix A: Database Schema

Key models:
- accounts.User (role, matrix_user_id, is_suspended)
- properties.Hostel, Room
- bookings.Booking
- payments.Payment
- messaging.Conversation, ConversationMember, EncryptedMessage, MessageReceipt, GroupMembershipEvent

## Appendix B: Selected Source Code

See messaging/models.py, messaging/views.py, messaging/matrix_service.py, accounts/matrix_service.py.

## Appendix C: Test Execution Results

- Django system check: no issues
- messaging tests: passing (single test verified)
- MESSAGING_E2EE_READY=False
