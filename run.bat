@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
    echo Virtual environment not found. Run setup.bat first.
    exit /b 1
)
call ".venv\Scripts\activate.bat"
echo Open http://127.0.0.1:5000  (Ctrl+C to stop)
python app.py
