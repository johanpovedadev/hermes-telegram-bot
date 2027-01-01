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

## Háblale normal: Jarvis es un agente (dic 2026)

Ya no hace falta acordarse de los comandos. Escríbele como a una persona:

- «¿cómo va el bot de Bri?» → mira el servidor y te cuenta.
- «¿cuánto llevamos gastado en IA este mes?» → lee el gasto por negocio (si no hay dato, lo dice; nunca pone 0).
- «¿cuántos clientes con interés alto hubo hoy?» → saca el parte del día.
- «¿qué videos tengo para publicar?» / «publica el de hoy» → lee la bandeja y te propone publicar.
- «que el bot de Bri confirme la cita un día antes» → te propone encargarlo a la cola de desarrollo.

**En fácil:** la IA es el cerebro, las herramientas son las manos y tu ✅ es la firma. Jarvis escoge la herramienta,
la usa y te responde con sus palabras.

**Técnico:** agente con *tool calling* en formato OpenAI (`bot/core/agente.py`). Las herramientas
(`bot/core/herramientas.py`) son las mismas funciones de los comandos de siempre, con listas cerradas (servicios,
proyectos habilitados). Las de lectura van solas; las que cambian algo (reiniciar, actualizar, publicar, descartar,
encargar un cambio) solo salen como propuesta con botones ✅ Sí / ❌ No y vencen a los 30 minutos.

| Herramienta | Qué hace | ¿Pide ✅? |
|---|---|---|
| `revisar_bot` | Reporte de un bot (Bri, heladería, Leo, escucha 313): prendido, WhatsApp, 24 h, errores | No |
| `estado_servidor` | Bots en Oracle, WhatsApp de Evolution, RAM y disco | No |
| `resumen_del_dia` | Chats 24 h, interés alto, frenos, estados, gasto IA | No |
| `gasto_ia` | Gasto de IA de los bots por negocio (ayer y mes) | No |
| `ver_logs` | Registro de un servicio | No |
| `estado_pc` | PM2, puertos, CI y trabajos del PC | No |
| `ver_cola` · `ver_trabajos` · `listar_proyectos` | Cola de issues, trabajos del agente, proyectos | No |
| `reels_de_hoy` | Reels de prueba de hoy según la agenda de AgentVents: cuáles salieron en Instagram, cuáles faltan o se frenaron y por qué se escogieron (`lion-ctl.sh reels`) | No |
| `bandeja_publicaciones` · `revisar_competencia` | Piezas que aún no salen (reels de prueba que esperan su hora y piezas que esperan el ✅); competencia en YouTube | No |
| `ideas_de_video` | Qué videos hacer: ganchos y modelos que funcionaron, ganchos validados de la competencia, qué no repetir (Lion Platform) | No |
| `desempeno_videos` | Cómo van tus videos: vistas y nota (bueno, normal, malo) contra lo normal de su red | No |
| `anotar_video` | Anota en el CRM a quién modelaste un video y su gancho | **Sí** |
| `reiniciar_servicio` · `actualizar_servidor` | Reinicia un servicio; actualiza los bots | **Sí** |
| `publicar_post` · `descartar_post` | Publica (queda público) o saca un video de la bandeja | **Sí** |
| `pedir_cambio` | Crea el issue `hermes:listo` para que la cola lo programe | **Sí** |

**Tus videos en Lion Platform (dic 2026).** Las tres herramientas de video le preguntan al CRM por internet con la llave
de tareas automáticas, sin iniciar sesión (`bot/core/lion_platform.py`). Por defecto usa
`https://149-130-188-163.sslip.io` y lee la llave de `Documents/empanadas/.oracle/lion_token_tareas.txt`; se cambia con
`LION_PLATFORM_URL`, `LION_AUTOMATION_TOKEN` o `LION_TOKEN_FILE`. Necesita Lion Platform con el PR "desempeño de videos"
(`/content-posts/ideas` y `/performance`); si falta, Jarvis dice que hay que actualizar Lion Platform.

- **Pedir cambios de código desde Telegram:** «quiero que el bot de Bri recuerde la clase un día antes». Jarvis te
  dice qué entendió y en qué proyecto, y te propone el issue con ✅/❌. Con ✅ queda el issue `hermes:listo`; la cola
  lo programa, corre las pruebas, abre el PR y te escribe para que lo pruebes. Para que alguien lo programe hace
  falta `HERMES_COLA=1`; si está apagada, Jarvis te lo dice en vez de prometer.
- Recuerda los últimos mensajes de la charla; `/olvidar` la borra.
- `/chat <pregunta>` sigue funcionando y hace lo mismo.
- Necesita `AI_PROVIDER`, `DEEPSEEK_API_KEY` y un `DEEPSEEK_MODEL` **que acepte herramientas**. Si el modelo no las
  acepta, Jarvis te lo dice con un mensaje claro. `HERMES_AGENTE=0` apaga el texto libre (los comandos siguen).
- Las pruebas usan una IA simulada (`tests/test_agente.py`): nunca gastan tokens.
- **Ponerle la clave de Gemini (23 dic 2026):** copia la clave con Ctrl+C, doble clic en `scripts\poner_clave_gemini.bat` en el PC y
  solo presiona Enter: la toma del portapapeles sin mostrarla (también se puede pegar con clic derecho), la revisa con Google listando modelos (no gasta tokens), la guarda en el `.env` con
  `AI_PROVIDER=gemini`, `DEEPSEEK_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai` y el modelo
  (por defecto `gemini-3.1-flash-lite`), y luego corre `deploy\oracle\instalar_jarvis_oracle.bat` para subir ese
  `.env` a Oracle y reiniciar Jarvis. Las variables se llaman `DEEPSEEK_*` por historia: sirven para cualquier
  proveedor compatible con OpenAI.

## Jarvis en el servidor de Oracle (dic 2026)

Para que te conteste con el PC apagado: doble clic en `deploy\oracle\instalar_jarvis_oracle.bat`. Sube las llaves,
instala `develop` en el servidor, apaga el Jarvis del PC y prende el de Oracle (si algo falla, vuelve al PC). Detalle en
[`deploy/oracle/LEEME.md`](deploy/oracle/LEEME.md).

Pregúntale «¿cómo está hoy Bri?» y te manda el reporte del bot: si está prendido, su WhatsApp, chats e interés alto de
las últimas 24 h y errores del registro (herramienta `revisar_bot`, también para la heladería, Leo y el escucha 313).

## Cada pedido queda en la Oficina de agentes (dic 2026)

Cada vez que le pides algo, Jarvis lo anota en la Oficina de Lion Platform y la pantalla muestra a Jarviz caminando
hacia Lion con el sobre. La frase es corta y con palabras de Jarvis («Johan pidió: reporte de Bri»): nunca copia lo que
escribiste. Si confirmas con ✅, también queda («Johan confirmó: reiniciar bri»). Necesita `LION_OFFICE_TOKEN` (en
Oracle el instalador la toma sola); si Lion Platform no responde, Jarvis te contesta igual (`bot/core/oficina.py`).

## Comandos del Bot

| Comando | Descripción |
|---------|-------------|
| `/start` | Menú de comandos |
| (texto normal) · `/chat` | Le hablas normal y el agente decide qué hacer |
| `/olvidar` | Borra la memoria de la charla con el agente |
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
- `scripts/poner_clave_gemini.bat` / `.py`: pone la clave de Gemini en el `.env` sin mostrarla y la sube a Oracle.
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
| `/parte` | Parte del día a pedido: chats de 24 h por bot, frenos bot contra bot, estados publicados y salud del servidor. El automático (7:00) sale **una sola vez** aunque haya dos Jarvis prendidos (`lion-ctl.sh turno-parte`); los bots apagados a propósito salen como ⏸️, no como alarma |
| `/desplegar` | Actualiza ya los bots del servidor (con confirmación; solo baja lo que pasó las pruebas de GitHub) |

**Parte diario**: sale solo a las 7:00 (`HERMES_PARTE_HORA`, `HERMES_PARTE=0` lo apaga). Con el cartero prendido sale
a las 6:05 y llega dentro del resumen de las 6:15 a. m.

**Cartero de avisos** (21 dic 2026): con `CARTERO_URL=http://127.0.0.1:8105` en el `.env`, los avisos que Jarvis manda
solo (vigía de PM2 y del servidor, parte del día, "hay dos Jarvis") se le entregan al cartero de saas-bot
(`bot-wasap/docs/CARTERO.md`): las caídas (🔴, 🔁) salen ya, "se normalizó" (✅) y el parte van al resumen, el resto es
urgente. Si el cartero no los recibe, salen directo como antes. Las respuestas a tus comandos y la cola de desarrollo
siguen directo. Código: `bot/core/cartero.py`.

**Vigía del servidor**: cada 5 min revisa el servidor y avisa una sola vez si un bot se cae o entra en bucle, si un
WhatsApp se desconecta de Evolution (con el `/vincular` listo) o si la RAM o el disco pasan del 90 %. También avisa ✅
cuando se arregla. Un tropiezo de red no cuenta: solo avisa si falla dos veces seguidas.

Config en `.env` (opcional, por defecto usa lo que ya tienen los .bat del PC):
`HERMES_ORACLE_HOST=ubuntu@<ip>` (si no, lee `ORACLE_IP` de `lion-platform-api/.env.oracle`),
`HERMES_ORACLE_KEY` (si no, `empanadas/.oracle/oracle_lion`), `HERMES_VIGIA_SERVIDOR=0` para apagar el vigía.
