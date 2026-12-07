# Pilgrim Management System

Django + Django REST Framework backend covering all seven modules of the assignment:
pilgrim registration and profile, packages and booking, payment and document verification,
transport and accommodation, group / batch management, admin dashboard and reports,
and authentication with role-based access (Admin, Staff, Pilgrim).

## Quick start

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo        # demo users and data (password: demo12345)
python manage.py runserver
```

Or run `./run_demo.sh` (Mac / Linux) or `run_demo.bat` (Windows) for the same in one step.

Demo users (password `demo12345`): `admin` (admin), `staff1` (operations staff), `ramesh`, `sunita` (pilgrims).

Run tests: `python manage.py test` (45 tests).

## Try it in the browser

1. Open http://127.0.0.1:8000/ (API home), click **Log in** at the top right.
2. As `ramesh`: open `/api/packages/`, then `/api/bookings/` and book package 1.
3. Open `/api/payments/` and add a payment, `/api/documents/` and add PASSPORT, PHOTO, MEDICAL_CERT.
4. Log in as `staff1`: verify the payment and documents (`/api/payments/{id}/verify/`), then `/api/bookings/{id}/confirm/`.
5. Assign a batch with `POST /api/bookings/{id}/assign-batch/` and body `{"batch": 1}`.
6. `/api/reports/summary/` shows the dashboard numbers. Django admin is at `/admin/`.

Token login for Postman: `POST /api/auth/login/` then send `Authorization: Token <token>`.

## How a booking moves

```
PENDING --(staff: fully paid + documents verified)--> CONFIRMED --(staff)--> in a Batch
   \-------------------- cancel (pilgrim or staff) --------------------> CANCELLED (seat freed)
```

Confirmation needs: the full amount in VERIFIED payments; PASSPORT, PHOTO and MEDICAL_CERT documents VERIFIED;
passport valid at least 6 months after the trip ends.

## API

| Area | Endpoints | Access |
|---|---|---|
| Auth | `POST /api/auth/register/`, `POST /api/auth/login/` | Public |
| Pilgrims | `/api/pilgrims/` (own profile; staff all, `?search=`) | Logged in |
| Packages | `/api/packages/` (read: all; write: staff) | Logged in / staff |
| Bookings | `/api/bookings/`, `{id}/confirm/`, `{id}/cancel/`, `{id}/assign-batch/` | Pilgrim own, staff all |
| Payments | `/api/payments/`, `{id}/verify/`, `{id}/reject/` | Pilgrim own, staff review |
| Documents | `/api/documents/`, `{id}/verify/`, `{id}/reject/` (reject needs `remarks`) | Pilgrim own, staff review |
| Batches | `/api/batches/`, `{id}/members/` | Staff (pilgrim reads own) |
| Transport | `/api/transports/` | Staff (pilgrim reads own) |
| Hotels | `/api/accommodations/`, `/api/batch-stays/` | Staff (pilgrim reads own stay) |
| Reports | `/api/reports/summary/` | Staff |

## Validation rules (all tested)

- Phone is exactly 10 digits; date of birth in the past; unique username and passport number.
- Package: end date not before start; capacity cannot go below booked seats.
- Booking: package active and not started; one live booking per pilgrim per package; a free seat
  (package row is locked while booking, plus a database unique constraint).
- Payment: amount above zero; pending + verified payments cannot exceed the booking amount;
  only the owner pays; none on a cancelled booking; each payment is reviewed once.
- Document: passport needs number and expiry (more than 30 days away); rejecting needs a reason.
- Batch: only CONFIRMED bookings, same package, free seat; capacity cannot go below members.
- Transport: arrival after departure. Hotel stay: check-out after check-in, hotel capacity respected
  across overlapping batches.
- Access: each role sees only its own data; staff-only actions return 403.

## Code map

- `pilgrims/models.py`: tables and business rules (`confirm`, `cancel`, `assign_batch`, `review`)
- `pilgrims/serializers.py`: input validation
- `pilgrims/views.py`: ViewSets, actions, dashboard report
- `pilgrims/permissions.py`: role check
- `pilgrims/tests.py`: 45 API tests
- `docs/Pilgrim_Management_System_Design.pdf`: flowchart, architecture, ER, API, wireframes

## Not included (future scope)

Online payment gateway and refunds, family bookings under one head, SMS / email alerts,
visa tracking, a web front-end, PostgreSQL and cloud file storage in production.
`SECRET_KEY` and `DEBUG` in `pms/settings.py` are demo values; use environment variables in production.


## Streamlit frontend
See `STREAMLIT_SETUP.md` for local setup. Streamlit app is in `frontend/`.
