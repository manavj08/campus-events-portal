# Changelog

## 2.0.0 Flask + SQLite
- Added Flask backend with SQLite storage (events, registrations, activity log).
- Front end now loads events and seat counts from `/api/events`; registrations, cancellations and admin actions use the API.
- Server-side validation, atomic seat check, duplicate and time-clash rules.
- Admin login moved from browser code to a server session; CSV export now served by the server; added activity log.
- Added tests, Postman collection, Windows scripts, themed 404/500 pages.

## 1.x Static page
- Validation, seat bars, light/dark, QR ticket, admin dashboard (browser storage).
