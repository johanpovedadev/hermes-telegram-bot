@echo off
REM Le pone a Jarvis la clave de Gemini. Doble clic (en la carpeta LionTelegram\scripts).
REM Johan, 23 dic 2026: "Coloquemos le la clave a Jarvis de Gemini por favor".
REM 1) Te pide la clave (no se ve al pegarla), la revisa con Google sin gastar tokens y la guarda en LionTelegram\.env.
REM 2) Sube ese .env al servidor de Oracle y reinicia Jarvis alla (deploy\oracle\instalar_jarvis_oracle.bat).
REM La clave nunca se muestra ni va a git (.env esta en .gitignore).
setlocal
cd /d "%~dp0.."
set PY=python
where python >nul 2>&1 || set PY=py

%PY% scripts\poner_clave_gemini.py
if errorlevel 1 (
  echo.
  echo No se guardo la clave. Jarvis sigue como estaba.
  pause
  exit /b 1
)

echo.
echo Ahora subo el .env a Oracle y reinicio Jarvis alla. Espera a que diga LISTO...
call deploy\oracle\instalar_jarvis_oracle.bat
