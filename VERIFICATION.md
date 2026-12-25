# Verification

Run in the build sandbox (Linux, Python 3.12, Flask 3.1) on the final files.

## Verified
- Fresh virtual environment: `pip install -r requirements.txt` succeeded.
- `python -m flask --app app init-db` created and seeded the database (32 events, 15 demo registrations).
- 19 unit tests pass (`python -m unittest discover -s tests`): seeding, registration, normalisation, validation, SQL-injection text, duplicates, time clash, sold out and last seat, cancel token, verify, 404/405 handling, admin auth, lockout (429), CSRF header, delete, activity log, CSV exports and formula guard.
- Real browser run (headless Chromium) against the running server: events load from the API; register and get a QR ticket; seat count drops and is the same in a second browser; server duplicate error shown under the field; ticket survives reload; admin wrong/right password; dashboard stats, table, activity log; CSV download; admin removal makes the student's local ticket disappear after reload; cancel frees the seat; admin session ends on logout.
- Earlier (previous version, same UI): light/dark mode, print-to-PDF showing only the ticket, mobile layout.
- Postman collection: JSON is valid, and all 18 requests were replayed with a script in the same order against a live server with the expected status codes.

## Not verified
- Windows: `setup.bat` / `run.bat` were written for Windows but not run here (the sandbox is Linux). Manual steps in `README.md` use the same commands.
- Postman itself was not opened; the replay above used equivalent HTTP calls.
- Browsers other than Chromium, a real printer, and high-concurrency load.

## Known limitations
- Students are not logged in: tickets live in the registering browser (and in the database). Clearing browser data loses the cancel token.
- Login rate limit is in memory (resets on restart, per process).
- Flask development server only; no deployment configuration (not requested).
- Admin table shows up to 200 latest registrations (API supports paging).
