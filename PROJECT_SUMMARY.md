# Project summary
**Campus Events**: browse campus events, register, get a QR ticket; admin dashboard for staff.

- **Stack:** Python, Flask, SQLite, vanilla JS front end (no build step)
- **Roles:** Student (no login, identified by a private cancel token in their browser) and Admin (password session)
- **Highlights:** shared seat counts, no overbooking, duplicate and time-clash checks, QR ticket + print, light/dark, CSV export, activity log
- **Quick start (Windows):** `setup.bat` then `run.bat` then http://127.0.0.1:5000
- **Admin:** footer link "Admin", dev password `admin123` (change in `.env`)
- **Tests:** `python -m unittest discover -s tests`
- **Important:** `python app.py` is a development server. Details in `README.md`.
