@echo off
setlocal
cd /d "%~dp0"
py -3 main.py
if errorlevel 1 (
    echo.
    echo Si e' verificato un errore durante l'avvio dell'app.
    pause
)
