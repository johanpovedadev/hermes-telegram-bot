@echo off
REM Pasa a Jarvis (el que te contesta en Telegram) del PC al servidor de Oracle. Doble clic.
REM Johan, 20 dic 2026: "Si, porfa, sube todo lo de Jarvis". Asi contesta aunque el PC este apagado.
REM 1) Sube al servidor el .env de LionTelegram y la llave de tareas de Lion Platform (nunca se muestran).
REM 2) En el servidor: baja develop de GitHub, prepara Python y dependencias (deploy/oracle/instalar.sh preparar).
REM 3) Detiene Jarvis en el PC: Telegram no deja dos Jarvis leyendo con la misma llave.
REM 4) Arranca Jarvis en el servidor con PM2 y comprueba que quedo prendido.
REM 5) Si quedo bien, lo borra de PM2 en el PC. Si algo falla, lo para en el servidor y lo vuelve a prender en el PC.
REM Para actualizar Jarvis mas adelante: vuelve a dar doble clic aqui (siempre baja lo ultimo de develop).
REM Necesita ..\..\..\lion-platform-api\.env.oracle (ORACLE_IP) y la llave ..\..\..\empanadas\.oracle\oracle_lion.
REM Log en instalar_jarvis_oracle.log (esta carpeta).
setlocal EnableDelayedExpansion
set LOG=%~dp0instalar_jarvis_oracle.log
for %%I in ("%~dp0..\..") do set JARVIS=%%~fI
for %%I in ("%JARVIS%\..") do set DOCS=%%~fI
set KEY=%DOCS%\empanadas\.oracle\oracle_lion
set TOKEN_LION=%DOCS%\empanadas\.oracle\lion_token_tareas.txt
echo ==== %date% %time% ==== > "%LOG%"

if not exist "%JARVIS%\.env" ( echo FALTA %JARVIS%\.env >> "%LOG%" & goto fin )
if not exist "%DOCS%\lion-platform-api\.env.oracle" ( echo FALTA lion-platform-api\.env.oracle con ORACLE_IP >> "%LOG%" & goto fin )
for /f "usebackq tokens=1,* delims==" %%a in ("%DOCS%\lion-platform-api\.env.oracle") do set "%%a=%%b"
if not exist "%KEY%" ( echo FALTA la llave %KEY% >> "%LOG%" & goto fin )
REM OpenSSH de Windows rechaza llaves que otros pueden leer: se usa una copia propia en %TEMP%.
if exist "%TEMP%\oracle_lion_key" ( icacls "%TEMP%\oracle_lion_key" /grant "%USERNAME%:F" >nul & del /q "%TEMP%\oracle_lion_key" )
copy /y "%KEY%" "%TEMP%\oracle_lion_key" >nul
set KEY=%TEMP%\oracle_lion_key
icacls "%KEY%" /inheritance:r /grant:r "%USERNAME%:R" >nul
set SSH=-i "%KEY%" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o BatchMode=yes
set SRV=ubuntu@!ORACLE_IP!
set REMOTO=bash ~/hermes-telegram-bot/deploy/oracle/instalar.sh

echo 1. Probando la conexion con el servidor... >> "%LOG%"
ssh -n %SSH% !SRV! "echo conectado" >> "%LOG%" 2>&1 || ( echo NO HAY CONEXION con el servidor: Jarvis sigue en el PC >> "%LOG%" & goto fin )

echo 2. Subiendo el .env y la llave de tareas (no se muestran)... >> "%LOG%"
scp %SSH% "%JARVIS%\.env" !SRV!:~/jarvis.env.nuevo >> "%LOG%" 2>&1 || ( echo FALLO subir el .env >> "%LOG%" & goto fin )
if exist "%TOKEN_LION%" scp %SSH% "%TOKEN_LION%" !SRV!:~/jarvis_lion_token.nuevo >> "%LOG%" 2>&1

echo 3. Preparando Jarvis en el servidor (baja develop de GitHub)... >> "%LOG%"
ssh -n %SSH% !SRV! "set -e; if [ -d ~/hermes-telegram-bot/.git ]; then git -C ~/hermes-telegram-bot fetch -q origin develop; git -C ~/hermes-telegram-bot reset -q --hard origin/develop; else git clone -q -b develop https://github.com/johanpovedadev/hermes-telegram-bot ~/hermes-telegram-bot; fi; %REMOTO% preparar" >> "%LOG%" 2>&1 || ( echo FALLO preparar en el servidor: Jarvis sigue en el PC >> "%LOG%" & goto fin )

echo 4. Deteniendo Jarvis en el PC... >> "%LOG%"
call pm2 stop hermes >> "%LOG%" 2>&1

echo 5. Arrancando Jarvis en el servidor... >> "%LOG%"
ssh -n %SSH% !SRV! "%REMOTO% arrancar" >> "%LOG%" 2>&1 || ( echo Jarvis NO quedo prendido en el servidor >> "%LOG%" & goto volver )

echo 6. Jarvis corre en Oracle: lo quito del PC >> "%LOG%"
call pm2 delete hermes >> "%LOG%" 2>&1
call pm2 save >> "%LOG%" 2>&1
echo LISTO: Jarvis corre en el servidor de Oracle. Escribele "como esta hoy Bri" con el PC apagado. >> "%LOG%"
goto fin

:volver
echo Lo paro en el servidor y lo vuelvo a prender en el PC para que no quede caido >> "%LOG%"
ssh -n %SSH% !SRV! "%REMOTO% parar" >> "%LOG%" 2>&1
cd /d "%JARVIS%"
call pm2 start hermes >> "%LOG%" 2>&1 || call pm2 start ecosystem.config.js >> "%LOG%" 2>&1
:fin
echo FIN >> "%LOG%"
type "%LOG%"
pause
