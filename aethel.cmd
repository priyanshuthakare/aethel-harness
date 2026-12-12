@echo off
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0aethel.py" %*
) else (
    python "%~dp0aethel.py" %*
)
exit /b %errorlevel%
