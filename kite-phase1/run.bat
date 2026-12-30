@echo off
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install -q --disable-pip-version-check -r requirements.txt
if "%PORT%"=="" set PORT=8000
echo Kite Phase 1 is starting at http://127.0.0.1:%PORT%/phase1
python -m uvicorn app:app --host 127.0.0.1 --port %PORT%
pause
