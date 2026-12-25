@echo off
setlocal
cd /d "%~dp0"
echo === Campus Events: first-time setup ===
where py >nul 2>nul && (set PYCMD=py -3) || (set PYCMD=python)
if not exist ".venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    %PYCMD% -m venv .venv || goto :fail
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip || goto :fail
pip install -r requirements.txt || goto :fail
if not exist ".env" copy ".env.example" ".env" >nul
python -m flask --app app init-db || goto :fail
echo.
echo Setup complete. Start the server with run.bat and open http://127.0.0.1:5000
goto :eof
:fail
echo.
echo Setup failed. See the Troubleshooting section in README.md.
exit /b 1
