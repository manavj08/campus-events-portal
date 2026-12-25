# Campus Events (Riverbend Institute of Technology)

A campus events site with online registration. **Flask + SQLite** backend, single-page HTML/CSS/JS front end.
Students browse events by category, register, and get a printable QR ticket. Staff use an admin dashboard.

## Features
- 32 seeded events in 8 categories, search, 3D carousel, per-category colour themes
- Registration form with client **and server** validation (student ID `RB2024-117`, `@riverbend.edu` email, letters-only names)
- Seat counts stored in SQLite and shared by every visitor; sold-out state; atomic seat check (no overbooking)
- Duplicate and **time-clash** protection (same student, same date and time)
- Printable ticket with QR code, "Print / Save as PDF"
- Light / dark mode toggle (remembered)
- Cancel a registration (secret cancel token kept in the registering browser)
- Admin dashboard: stats, seats-filled chart, all registrations, remove, **activity log**, **CSV export**
- Themed 404 / 500 pages, JSON errors for the API

## Technology stack
Python 3.10+, Flask, python-dotenv, SQLite (standard library `sqlite3`), plain JavaScript. The QR generator
(`qrcode-generator`, MIT) is inlined in `static/index.html`, so no front-end build step or CDN is needed (only Google Fonts).

## Setup (Windows)
Requirements: Python 3.10 or newer from python.org (tick "Add Python to PATH").

**Quick way:** double-click `setup.bat`, then `run.bat`, then open http://127.0.0.1:5000

**Manual way (Command Prompt):**
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python -m flask --app app init-db
python app.py
```
PowerShell: activate with `.venv\Scripts\Activate.ps1` (run `Set-ExecutionPolicy -Scope Process Bypass` first if blocked).

The database file is created at `instance/events.db` on first start and seeded with the events and 15 fictional demo registrations.

## Demo credentials (development only)
| Role | How | Credential |
|---|---|---|
| Admin | Footer link **Admin** | password `admin123` (from `ADMIN_PASSWORD` in `.env`) |
| Student | No login; just register | any `@riverbend.edu` email, ID like `RB2024-117` |

**Change `ADMIN_PASSWORD` and set a fixed `SECRET_KEY` in `.env` before any real use.**

## Folder structure
```
app.py                 Flask app: routes, validation, SQLite access
schema.sql             Tables: events, registrations, activity_log
seed_events.json       32 events + 15 demo registrations
static/index.html      The whole front end (HTML, CSS, JS)
templates/error.html   Themed 404 / 500 page
tests/test_api.py      19 unit tests (unittest)
postman/               Collection + environment
setup.bat, run.bat     Windows helpers
.env.example           Settings template
```

## Database
```mermaid
erDiagram
    events ||--o{ registrations : has
    events { int id PK
      int category
      text title
      text date
      text time
      int capacity
      int base_registered }
    registrations { int id PK
      int event_id FK
      text name
      text email
      text student_id
      text token_hash
      text created_at }
    activity_log { int id PK
      text actor
      text action
      text detail
      text created_at }
```
- `registrations` has `UNIQUE(event_id, student_id)` and `UNIQUE(event_id, email)`.
- Seats filled shown to users = `base_registered` (seeded "already registered" count) + rows in `registrations`.
- Event ids are 1..32 and the page maps row index `i` to event id `i+1`. Keep ids contiguous if you edit `seed_events.json`.

## API
Base URL `http://127.0.0.1:5000`. All bodies are JSON. Errors look like `{"error": "...", "errors": {"field": "message"}}`.

| Method & path | Auth | Purpose |
|---|---|---|
| `GET /api/health` | none | `{"status":"ok"}` |
| `GET /api/events` | none | All events with `registered` (seats filled) |
| `POST /api/register` | none | Register. Body below. `201` returns the registration and a one-time `token` |
| `DELETE /api/registrations/<id>` | header `X-Cancel-Token` | Cancel own registration (`204`; wrong token gives `404`) |
| `POST /api/my/verify` | none | `{"items":[{"id":1,"token":"..."}]}` returns `{"valid":[1]}`; the page uses it to drop tickets an admin deleted |
| `POST /api/admin/login` | none | `{"password":"..."}` starts a session cookie. 5 failures in 5 min give `429` |
| `POST /api/admin/logout` | admin | Ends the session |
| `GET /api/admin/registrations?limit=200&offset=0` | admin | Registrations (max 500 per page) |
| `DELETE /api/admin/registrations/<id>` | admin | Remove a registration (`204`) |
| `GET /api/admin/activity` | admin | Last 30 log entries |
| `GET /api/admin/export/registrations.csv` | admin | CSV download |
| `GET /api/admin/export/events.csv` | admin | CSV download |

Admin `POST`/`DELETE` calls must send `X-Requested-With: XMLHttpRequest` (CSRF protection); otherwise `403`.

**Register request**
```json
{"event_id": 1, "name": "Asha Patil", "email": "asha@riverbend.edu",
 "student_id": "RB2024-117", "year": "2nd year", "department": "Computer Science"}
```
**201 response**
```json
{"registration": {"id": 16, "token": "Zk3...", "event_id": 1, "name": "Asha Patil",
  "email": "asha@riverbend.edu", "student_id": "RB2024-117", "year": "2nd year", "department": "Computer Science"}}
```
**422 validation error**
```json
{"error": "Please fix the highlighted fields.",
 "errors": {"email": "Use your college email ending in @riverbend.edu.", "student_id": "Use the format RB2024-117 (RB, year, hyphen, 3 digits)."}}
```
Other statuses: `400` not JSON or bad `event_id`, `404` unknown event, `409` sold out / duplicate / time clash, `413` body over 16 KB.

**Postman:** import both files from `postman/`, select the "Campus Events (local)" environment, and run the collection in order (it saves `regId` and `regToken` for the cancel request; run "Admin registrations (before login)" before "Admin login").

## Security notes
- All SQL uses parameters; every output in the page is HTML-escaped.
- Server re-validates everything the browser checks. Registration needs `Content-Type: application/json`.
- Seat check and insert happen inside one `BEGIN IMMEDIATE` transaction, so two people cannot take the last seat.
- Admin: password from environment, constant-time compare, login rate limit (in memory, per IP), HttpOnly + SameSite=Lax session cookie, CSRF header on writes. Set `SESSION_COOKIE_SECURE=1` when serving over HTTPS.
- Cancel tokens are random and only their SHA-256 hash is stored.
- CSV cells starting with `= + - @` are prefixed with `'` to stop spreadsheet formula injection.
- Not included: Docker or deployment files. `python app.py` is the Flask development server; use a production WSGI server (for example waitress on Windows) if you deploy.

## Backup and restore
Stop the server, then copy `instance\events.db` (and any `events.db-wal` / `events.db-shm` files next to it) somewhere safe.
To restore, stop the server and copy the backup back to `instance\events.db`.
Start over with demo data: `python -m flask --app app reset-db` (deletes all registrations).

## Tests
```bat
python -m unittest discover -s tests -v
```

## Troubleshooting
- **`python` not recognised:** reinstall Python with "Add to PATH", or use `py -3`.
- **`pip install` fails:** check your internet, then `python -m pip install --upgrade pip` and retry.
- **Page says "Can't reach the server":** you opened the HTML file directly. Run `run.bat` and use http://127.0.0.1:5000.
- **Port 5000 busy:** set `PORT=5001` in `.env` (or `set PORT=5001` before `python app.py`).
- **`database is locked`:** close other programs (DB viewers) using `events.db`.
- **Admin logged out after restart:** set a fixed `SECRET_KEY` in `.env`.
- **Fonts look different offline:** headings use Google Fonts and fall back to system fonts.
- **Email rejected:** only `@riverbend.edu` is accepted. Change `EMAIL_DOMAIN` in `.env`. (The page text shows the domain from its own constant: also edit `const DOMAIN` in `static/index.html`.)

## Completed checklist
Events API, registration with validation, seat limits, ticket + QR + print, light/dark, admin dashboard, CSV export, activity log, tests, Postman collection.

## Optional future improvements
Student login, real email confirmations, event creation from the admin page, pagination controls in the admin table, a production deployment guide.
