# Jarvis en el servidor de Oracle (20 dic 2026)

**En fácil:** Jarvis se muda del PC al servidor, que está prendido siempre. Así te contesta aunque el PC esté apagado.
Allá no necesita entrar por SSH: vive en la misma casa que los bots y le toca la puerta a `lion-ctl.sh` directo.

**Técnico:** PM2 con `ecosystem.config.js` (como Leo y AGentVents en Oracle), Python en un entorno virtual
(`~/hermes-telegram-bot/.venv`) y `HERMES_ORACLE_LOCAL=1`. Jarvis no escucha en ningún puerto (usa *polling* de
Telegram), así que no hay puerto que validar ni registrar en `saas-bot/config/ports.json`.

## Pasar Jarvis a Oracle (o actualizarlo)

1. En el PC, doble clic en `deploy\oracle\instalar_jarvis_oracle.bat` (dentro de `LionTelegram`).
2. Espera a que la ventana diga `LISTO: Jarvis corre en el servidor de Oracle` (o lee `instalar_jarvis_oracle.log`).
3. Apaga el PC y escríbele a Jarvis: «¿cómo está hoy Bri?». Si contesta con el reporte, ya vive en Oracle.

Para actualizarlo después con lo último de `develop`, vuelve a dar doble clic al mismo `.bat`.

Qué hace el `.bat`, en orden:

| Paso | Qué hace | Si falla |
|---|---|---|
| 1 | Prueba la conexión con el servidor | Jarvis sigue en el PC |
| 2 | Sube el `.env` de LionTelegram y la llave de tareas de Lion Platform (no se muestran) | Jarvis sigue en el PC |
| 3 | En el servidor baja `develop` de GitHub, prepara Python y ajusta el `.env` (`instalar.sh preparar`) | Jarvis sigue en el PC |
| 4 | Detiene Jarvis en el PC (`pm2 stop hermes`): Telegram no deja dos con la misma llave | — |
| 5 | Arranca Jarvis en el servidor y comprueba que quedó prendido (`instalar.sh arrancar`) | Lo para en el servidor y lo prende otra vez en el PC |
| 6 | Lo borra de PM2 en el PC (`pm2 delete hermes` y `pm2 save`) | — |

## Qué cambia en el `.env` del servidor

`instalar.sh` deja las llaves como estaban y solo ajusta esto:

| Variable | Valor | Por qué |
|---|---|---|
| `HERMES_ORACLE_LOCAL` | `1` | Llama a `lion-ctl.sh` en la misma máquina, sin SSH |
| `HERMES_COLA` | `0` | La cola programa con los repos del PC; en el servidor no están |
| `HERMES_VIGIA` | `0` | El vigía del servidor ya mira Docker y PM2 de Oracle; el de PM2 del PC sobraría |
| `HERMES_DOCUMENTS_PATH`, `HERMES_DATA_DIR`, `LION_TOKEN_FILE` | rutas del servidor | Para que encuentre sus archivos allá |
| `LION_OFFICE_TOKEN` | la de `~/lion-stack/.env` (si el `.env` no trae una) | Para anotar cada pedido en la Oficina de agentes |

## Dos Jarvis con la misma llave

Si queda uno prendido en el PC y otro en Oracle, Telegram responde "Conflict" y los mensajes llegan a uno o al otro.
Jarvis te avisa una vez por hora. Para apagar el del PC: abre una terminal en el PC y escribe `pm2 stop hermes` y luego
`pm2 save` (o `pm2 delete hermes` para quitarlo del todo).

## Lo que no se muda (todavía)

- **La cola de desarrollo** (programar los issues `hermes:listo`): usa los repos y el agente del PC. Desde Oracle,
  `pedir_cambio` necesita `gh` con sesión en el servidor para crear el issue; si no está, Jarvis lo dice.
- **`/estado`** muestra el PM2 del servidor, ya no el del PC.
