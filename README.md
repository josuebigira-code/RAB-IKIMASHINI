# Rwanda Agricultural Machinery Registration, GPS Tracking and Rental Management System

Case study for the **Rwanda Agriculture and Animal Resources Development Board (RAB)**.

A Django web application that connects three user groups:

| Role | What they do |
|------|--------------|
| **RAB Administrator** | Nationwide overview of machinery, owners, status, maintenance, bookings, maps and CSV reports. Created only by an administrative command. |
| **Machinery Owner** | Registers machinery, sets daily/weekly prices in RWF, controls availability, accepts or rejects bookings, reports maintenance, updates locations and creates GPS device credentials. |
| **Customer / Farmer** | Searches machinery, finds nearby machinery with approximate distance, compares prices, books machinery and follows booking status. |

Technologies: Python, Django 5, Django REST Framework, SimpleJWT, drf-spectacular (Swagger/OpenAPI), Bootstrap 5, Leaflet.js + OpenStreetMap, SQLite (development) and PostgreSQL (production option), python-dotenv.

---

## 1. Project structure

```
rab_machinery_system/     project settings, root URLs, test helpers
accounts/                 custom User with roles, UserProfile, MachineryOwner, Customer,
                          registration, login/logout, password reset, profile, Rwanda data
machinery/                MachineryCategory, Machinery, RentalPrice, forms, views,
                          Haversine distance + nearby search services, status tags
bookings/                 Booking, BookingStatusLog, booking services (transactions),
                          customer and owner booking views
tracking/                 GPSDevice, MachineryLocation, manual location views,
                          location services (coordinate validation)
maintenance/              MaintenanceRecord, maintenance services, owner views
dashboard/                public home/about, role dashboards, RAB monitoring pages,
                          CSV reports, statistics, seed_demo_data command
api/                      REST API serializers, permissions, viewsets, routes
templates/                base layout and all page templates (Bootstrap 5)
static/                   style.css (green theme) and main.js
manage.py, requirements.txt, .env.example
```

## 2. Setup (local development)

Requirements: Python 3.11 or newer (tested on Python 3.13).

```bash
# 1. Create and activate a virtual environment
python -m venv venv
# Windows (PowerShell):  venv\Scripts\Activate.ps1
# Windows (Git Bash):    source venv/Scripts/activate
# Linux/macOS:           source venv/bin/activate

# 2. Install packages
pip install -r requirements.txt

# 3. Create your environment file
cp .env.example .env
# Edit .env and set DJANGO_SECRET_KEY to a long random string.

# 4. Create the database tables
python manage.py migrate

# 5. Create a RAB administrator (secure administrative process)
python manage.py create_rab_admin --username rabadmin --email rab@example.org
# The command asks for the password and validates it. Add --full-name "Your Name" if you want.

# 6. Optional: create clearly labelled fictional sample data (development only)
python manage.py seed_demo_data

# 7. Run the development server
python manage.py runserver
```

Open http://127.0.0.1:8000/

### Sample data accounts (fictional, development only)

`seed_demo_data` creates records whose names start with **SAMPLE**. These are not real RAB records.

| Username | Role | Password |
|----------|------|----------|
| sample_owner1, sample_owner2, sample_owner3 | Owner | `SamplePass!2026` |
| sample_customer1, sample_customer2 | Customer | `SamplePass!2026` |

No sample RAB administrator is created. Use `create_rab_admin`.

## 3. Main pages

- Public: `/` home, `/about/`, `/machinery/` available machinery, `/machinery/<id>/` details,
  `/accounts/login/`, `/accounts/register/`, `/accounts/password-reset/`
- Customer: `/dashboard/customer/`, `/machinery/nearby/`, `/machinery/search/`,
  `/bookings/book/<id>/`, `/bookings/my/`, `/accounts/profile/`
- Owner: `/dashboard/owner/`, `/machinery/owner/`, `/machinery/owner/register/`,
  `/machinery/owner/<id>/edit/`, `/machinery/owner/map/`, `/bookings/owner/`,
  `/tracking/locations/`, `/maintenance/`, `/maintenance/report/`
- RAB: `/dashboard/rab/`, `/dashboard/rab/machinery/`, `/dashboard/rab/owners/`,
  `/dashboard/rab/status/`, `/dashboard/rab/map/`, `/dashboard/rab/maintenance/`,
  `/dashboard/rab/bookings/`, `/dashboard/rab/reports/`
- API docs: `/api/docs/` (Swagger UI), `/api/schema/` (OpenAPI schema)
- Django admin: `/admin/` (RAB staff accounts only)

## 4. Business rules

### Machinery states
- `operational_status`: Available, Booked, Working, Idle, Under maintenance, Malfunctioning, Unavailable.
- `is_available` is the owner switch: "offer this machine for rental".
- A machine in **Under maintenance**, **Malfunctioning** or **Unavailable** is never offered. The model forces `is_available = False` for these states, and booking checks refuse them.
- Owners can only choose Available, Idle or Unavailable. Booked, Working and maintenance states are set by booking and maintenance logic.
- A machine with an open maintenance record cannot be offered or have its status changed by the owner.

### Rental prices
- Owners set `daily_price` and `weekly_price` in RWF. Negative values are rejected.
- Every price change adds a `RentalPrice` history row.
- A booking stores its own copy of the agreed daily price, weekly price and total. Later price changes do not alter existing bookings.

### Booking calculation
- Length = end − start, rounded up to whole days (minimum 1 day).
- Daily rental: `days × daily_price`.
- Weekly rental: `ceil(days / 7) × weekly_price`.
- Status flow: Pending → Confirmed or Rejected; Confirmed → Ongoing → Completed; Pending/Confirmed → Cancelled.
- Overlapping **confirmed or ongoing** bookings are refused. Acceptance rechecks availability and overlaps inside a database transaction with `select_for_update`.
- The customer, the machine owner, or RAB can cancel a pending/confirmed booking. Ongoing bookings cannot be cancelled.
- No payment processing is included.

### Maintenance
- Reporting a problem sets the machine to Malfunctioning and removes it from rental offers.
- Status flow: Reported → Under repair → Resolved. A resolved record cannot be reopened.
- When the last open record is resolved the machine returns to Available and is offered again.

### Locations and GPS
- Two sources: `manual` (owner update) and `gps` (authenticated tracking device).
- Coordinates are validated: latitude −90..90, longitude −180..180. Timestamps in the future are refused.
- Every update is stored in `MachineryLocation` (history) and copied to the machine's last known latitude/longitude.
- A location older than 24 hours is marked as **outdated**.
- Public pages never show exact coordinates; they show an approximate area circle. The owner and RAB see the exact position.
- Nearby search uses the Haversine formula and returns **approximate straight-line distance**, not road distance. If the browser refuses geolocation, the customer can choose a district (approximate district centre) or click the map.

## 5. GPS device integration

A physical tracker (or gateway) sends positions to:

```
POST /api/gps/location/
Headers:
  X-GPS-Device-Id:  <device identifier>
  X-GPS-Device-Key: <device API key>
  Content-Type: application/json
Body:
  {"latitude": -1.9441, "longitude": 30.0619, "timestamp": "2026-01-15T10:30:00+02:00"}
```

- An owner creates device credentials from **Locations & GPS** (the CPU button next to a machine).
- The system generates a device ID and a secret key. The key is shown **once**. Only a hash of the key is stored.
- Requests with missing, wrong or inactive device credentials get `401`. Invalid coordinates get `400`. Rate limit: 600 requests per minute.
- Example test with curl after creating a device:

```bash
curl -X POST http://127.0.0.1:8000/api/gps/location/ \
  -H "Content-Type: application/json" \
  -H "X-GPS-Device-Id: GPS-XXXXXXXXXX" \
  -H "X-GPS-Device-Key: <the key shown once>" \
  -d '{"latitude": -1.9441, "longitude": 30.0619}'
```

**Important:** automatic tracking is operational only when a real GPS device sends data. The system does not generate fake GPS positions. Until a device sends data, no `gps` location records exist.

## 6. REST API

All endpoints return JSON. Authenticated endpoints accept JWT (`Authorization: Bearer <access>`) or an active session. Paginated lists return `count`, `next`, `previous`, `results`.

| Method and path | Who | Purpose |
|-----------------|-----|---------|
| `POST /api/auth/token/` | public | Login: returns access + refresh tokens |
| `POST /api/auth/token/refresh/` | public | Get a new access token |
| `GET /api/auth/me/` | any logged-in | Current user profile |
| `GET /api/machinery/` | public | List available machinery (owner/RAB see all) with filters: `q`, `machinery_type`, `category`, `province`, `district`, `sector`, `cell`, `owner`, `status`, `min_daily_price`, `max_daily_price`, `ordering` |
| `GET /api/machinery/<id>/` | public | Machinery details (non-bookable machines: owner/RAB only) |
| `POST /api/machinery/` | owner | Register machinery |
| `PATCH /api/machinery/<id>/` | owner (own) | Update machinery |
| `PATCH /api/machinery/<id>/availability/` | owner (own) | Set `is_available` and/or `operational_status` (available/idle/unavailable) |
| `GET /api/machinery/<id>/locations/` | owner (own), RAB | Location history |
| `GET /api/machinery/nearby/?lat=&lng=&radius_km=&machinery_type=&category=&max_daily_price=` | logged-in | Nearby available machinery, sorted by approximate distance (no exact coordinates) |
| `GET /api/categories/` | public | Machinery categories |
| `GET /api/locations/` | owner (own), RAB | Location history (filter `?machinery=<id>`) |
| `POST /api/locations/manual/` | owner (own) | Manual location update |
| `POST /api/gps/location/` | GPS device credentials | Device location update |
| `GET /api/bookings/` | logged-in | Own bookings (owner: for own machinery, RAB: all), filter `?status=` |
| `POST /api/bookings/` | customer | Create booking request |
| `GET /api/bookings/<id>/` | involved users, RAB | Booking detail |
| `POST /api/bookings/<id>/accept/` | owner (own machinery) | Accept pending booking |
| `POST /api/bookings/<id>/reject/` | owner (own machinery) | Reject with optional `{"reason": "..."}` |
| `POST /api/bookings/<id>/cancel/` | customer/owner/RAB (allowed states) | Cancel booking |
| `POST /api/bookings/<id>/start/` | owner (own machinery) | Start confirmed booking |
| `POST /api/bookings/<id>/complete/` | owner (own machinery) | Complete ongoing booking |
| `GET/POST /api/maintenance/` | owner (own machinery), RAB read | List / create maintenance reports |
| `PATCH /api/maintenance/<id>/status/` | owner (own machinery) | Update maintenance status |
| `GET /api/rab/dashboard/` | RAB admin | Nationwide statistics |
| `GET /api/rab/machinery/` | RAB admin | Nationwide machinery monitoring |
| `GET /api/rab/owners/` | RAB admin | Owner information |
| `GET /api/rab/reports/` | RAB admin | Aggregated report data |

Example: get a token and call an endpoint.

```bash
curl -X POST http://127.0.0.1:8000/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username":"sample_customer1","password":"SamplePass!2026"}'
curl http://127.0.0.1:8000/api/machinery/nearby/?lat=-1.9441\&lng=30.0619 \
  -H "Authorization: Bearer <access token>"
```

Full interactive documentation: http://127.0.0.1:8000/api/docs/

## 7. Security

- Django password hashing and password validation; registration form prevents creating RAB administrators.
- CSRF protection on all web forms; secure session cookies and HTTPS redirect when `DEBUG=False`.
- Role-based access control on the server: decorators for web views and DRF permission classes for the API. Object-level checks restrict owners to their own machinery, bookings, records and locations.
- Booking operations use database transactions and row locks.
- GPS device keys are stored as hashes and never exposed in public pages or the API output.
- Uploaded machinery photos are checked for size (max 5 MB) and valid image content.
- Public pages hide exact live coordinates; nearby API returns only general area and distance.
- Secrets come from environment variables (`.env`, see `.env.example`). Do not commit `.env`.

## 8. Running the automated tests

```bash
python manage.py test
```

The test suite covers: registration, login, role-based access, machinery registration and ownership permissions, machinery updates, price validation, booking creation and cost, date validation, overlapping booking prevention, acceptance, rejection, cancellation, unauthorized access, maintenance reporting and status flow, availability rules, nearby search and Haversine distance, GPS coordinate validation, GPS device authentication, API permissions, RAB dashboard access and CSV report generation.

## 9. Production notes

- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS`.
- Use PostgreSQL: set `DB_ENGINE=postgres` and the `DB_*` variables in `.env`.
- Install `psycopg2-binary` (or `psycopg`) for PostgreSQL.
- Run `python manage.py collectstatic` and serve static/media files with a web server.
- Put the app behind HTTPS (for example a reverse proxy) and set `DJANGO_CSRF_TRUSTED_ORIGINS`.
- Configure a real email backend (`DJANGO_EMAIL_BACKEND`) for password reset emails. In development they print to the console.
- Run `create_rab_admin` on the server. Never allow public RAB admin registration.
- Do not run `seed_demo_data` on production.

## 10. Known limitations

- **Real GPS tracking needs hardware.** The device API and credential system are implemented and tested, but no physical tracker is connected in this environment. Real-time tracking is operational only after a device sends data.
- **No online payments.** Bookings are requests and reservations without payment, as required for the first version.
- **Distance is approximate.** Nearby search uses straight-line (Haversine) distance. District fallback points are approximate district centres, not exact geocodes.
- **No WebSocket push.** Dashboards refresh on page load; tracking updates appear on refresh.
- **SMS/email notifications** for booking events are not implemented. Password reset email works through Django's email system.
- **Photos** are optional; machines without photos show a placeholder.
