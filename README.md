# Hermes Bot

Bot de Telegram que ejecuta OpenCode CLI de forma remota.

## Requisitos

- Python 3.10+
- Node.js + `npm install -g opencode-ai`
- Token de BotFather

## Instalación

```powershell
pip install -r requirements.txt
copy .env.example .env
# Editar .env con tu token
python bot.py
```

## Comandos del Bot

| Comando | Descripción |
|---------|-------------|
| `/start` | Menú de comandos |
| `/status` | Verifica OpenCode CLI |
| `/proyectos` | Lista carpetas en Documentos |
| `/run [proyecto] [tarea]` | Lanza el agente en segundo plano (solo proyectos habilitados en `projects.yaml`) |
| `/trabajos` | Trabajos corriendo y los últimos 10 |
| `/estado` | PM2, bots, puertos, CI y trabajos (datos reales, sin IA) |
| `/pedir [proyecto] [qué quieres]` | Le encargas algo: crea el issue con `hermes:listo` y la cola lo trabaja |
| `/cola` | Issues con `hermes:listo` y estado de la cola |
| `/pausar` · `/reanudar` | Frenar o seguir la cola (`/reanudar` pone las fallas en 0) |

## Cola de issues

Con `HERMES_COLA=1`, cada 10 minutos Hermes busca issues abiertos con la etiqueta `hermes:listo` en los proyectos
**habilitados** de `projects.yaml` y los trabaja uno por uno:

1. Crea un worktree en `~/.jarvis/worktrees/<proyecto>/issue-<n>` con la rama `feature/issue-<n>` desde la rama base.
   La carpeta del proyecto (donde corre producción) no se toca.
   Si el proyecto tiene `preparar` (ej. `npm ci`), lo corre ahí primero.
2. El agente resuelve el issue ahí. Luego Hermes corre las pruebas del proyecto. Si fallan, el agente tiene un intento
   más con el error de las pruebas.
3. Si pasan, hace un commit **local** y un revisor automático (`HERMES_REVISOR`) lee el diff contra las reglas del repo:
   APROBADO o CAMBIOS. Si pide cambios, el agente los corrige una vez (si la corrección rompe las pruebas, se descarta).
4. Sube la rama y abre el PR a la rama base (`gh pr create`).
5. Te pide que lo pruebes, con los pasos de "CÓMO PROBAR" que dejó el agente: ✅ Funciona / ❌ No funciona.
6. Con ✅ hace el merge del PR a `develop` (squash) y borra el worktree. Con ❌ el PR queda abierto: dile qué falla con
   `/pedir`. Pasar `develop` a `main` (producción) siempre lo haces tú. Ver la sección 0 de `REGLAS_ECOSISTEMA.md`.

Mientras el agente trabaja, cada 10 minutos te llega un ⏳ con los archivos que lleva cambiados.

Para usar tu plan de Claude en vez de pagar tokens, pon `HERMES_AGENT=claude` (Claude Code en modo `claude -p`).
Los proyectos con `solo_cola: true` (saas-bot, cuya carpeta es producción) no aceptan `/run`: solo issues de la cola.

Frenos: si las pruebas fallan la cola se pausa; también con 2 fallas seguidas del agente o al llegar a 5 issues en el
día. La pausa sobrevive reinicios: se sigue con `/reanudar`.

Crea las etiquetas una vez en cada repo:

```bash
for e in listo trabajando esperando-aprobacion hecho fallo rechazado; do gh label create "hermes:$e" --repo DUEÑO/REPO; done
```

Si el bot se reinicia a mitad de un issue, ese issue queda con `hermes:trabajando` y su worktree en disco: revísalo y
vuelve a ponerle `hermes:listo` (borrando antes el worktree con `git worktree remove`) si quieres que lo reintente.

## Vigía (avisos automáticos)

Cada 5 minutos Hermes revisa `pm2 jlist` y te escribe **una sola vez** por problema:

- 🔁 una app en bucle de reinicios (más de 5 en 10 minutos),
- 🔴 una app `stopped`/`errored`, o PM2 que no responde,
- ✅ cuando se arregla.

Con `HERMES_VIGIA_SOLO=bot-heladeria,django-heladeria,lion-platform-api,lion-platform-web` el vigía solo mira esas apps (lo apagado a propósito no se avisa).
Con `HERMES_SILENCIO=22-7` lo crítico llega igual de noche y las recuperaciones llegan juntas en la mañana.

**¿Y si se cae Hermes o el PC?** Nadie adentro puede avisar. Para eso está el latido externo:

1. Crea un check gratis en https://healthchecks.io (periodo 5 min, gracia 10 min).
2. En *Integrations* conecta Telegram para que el aviso te llegue al celular.
3. Copia la URL de ping en `HERMES_HEARTBEAT_URL` del `.env` y reinicia Hermes.

Si Hermes deja de hacer ping, healthchecks.io te avisa.

## Desarrollo

```bash
pip install -r requirements-dev.txt
cp .env.example .env    # y llenar HERMES_BOT_TOKEN, HERMES_CHAT_ID
python -m pytest -q     # todas las pruebas deben pasar antes de subir (CI en cada PR)
python bot.py
```

- `notify.py "mensaje"`: envía un aviso a tu chat (lo usan los hooks de Claude Code).
- `notify_permission.py`: hook `Notification` de Claude Code (avisa cuando pide un permiso).
- `scripts/probar_deepseek.py`: prueba la IA de `/chat` con tu `DEEPSEEK_API_KEY` y `DEEPSEEK_MODEL`.
- Reglas del ecosistema: ver `REGLAS_ECOSISTEMA.md` (PR `docs/reglas-ecosistema`).

## Servidor Oracle: las manos de Jarvis (dic 2026)

Jarvis entra por SSH al servidor de Oracle y solo puede pedir lo que permite `saas-bot/deploy/oracle/lion-ctl.sh`
(lista blanca). Comandos:

| Comando | Qué hace |
|---|---|
| `/servidor` | Bots en Docker, WhatsApp de Evolution, Leo, RAM y disco |
| `/reiniciar <servicio>` | Reinicia un servicio, siempre con botón de confirmación |
| `/logs <servicio> [n]` | Registro sin secretos (máx. 80 líneas) |
| `/vincular <instancia> [número]` | Manda el QR (o el código de 8 letras) y lo renueva solo hasta que quede vinculado |
| `/parte` | Parte del día a pedido: chats de 24 h por bot, frenos bot contra bot, estados publicados y salud del servidor |
| `/desplegar` | Actualiza ya los bots del servidor (con confirmación; solo baja lo que pasó las pruebas de GitHub) |

**Parte diario**: sale solo a las 7:00 (`HERMES_PARTE_HORA`, `HERMES_PARTE=0` lo apaga).

**Vigía del servidor**: cada 5 min revisa el servidor y avisa una sola vez si un bot se cae o entra en bucle, si un
WhatsApp se desconecta de Evolution (con el `/vincular` listo) o si la RAM o el disco pasan del 90 %. También avisa ✅
cuando se arregla. Un tropiezo de red no cuenta: solo avisa si falla dos veces seguidas.

Config en `.env` (opcional, por defecto usa lo que ya tienen los .bat del PC):
`HERMES_ORACLE_HOST=ubuntu@<ip>` (si no, lee `ORACLE_IP` de `lion-platform-api/.env.oracle`),
`HERMES_ORACLE_KEY` (si no, `empanadas/.oracle/oracle_lion`), `HERMES_VIGIA_SERVIDOR=0` para apagar el vigía.
