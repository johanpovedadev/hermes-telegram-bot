#!/usr/bin/env bash
# Instalador de Jarvis DENTRO del servidor de Oracle (20 dic 2026).
#
# En fácil: deja a Jarvis viviendo en el servidor (siempre prendido), para que te conteste aunque el PC esté apagado.
# Lo normal es NO correrlo a mano: lo llama deploy/oracle/instalar_jarvis_oracle.bat desde el PC, con doble clic.
#
#   instalar.sh preparar   -> baja develop de GitHub, entorno de Python, dependencias y el .env del servidor
#   instalar.sh arrancar   -> arranca (o reinicia) Jarvis en PM2 y comprueba que quedó prendido
#   instalar.sh parar      -> lo detiene en el servidor (para volver al PC si algo sale mal)
#   instalar.sh actualizar -> preparar + arrancar (para subir lo último de develop)
#   instalar.sh ajustar-env <archivo> -> solo ajusta el .env (lo usan las pruebas)
#
# Técnico: PM2 (como Leo y AGentVents en Oracle), venv en ~/hermes-telegram-bot/.venv y HERMES_ORACLE_LOCAL=1 para que
# Jarvis llame a lion-ctl.sh en la misma máquina en vez de entrar por SSH. Jarvis no escucha en ningún puerto (usa
# "polling" de Telegram), así que no hay puerto que validar ni registrar en saas-bot/config/ports.json.
# Nunca imprime tokens ni claves.
set -euo pipefail

REPO_URL="https://github.com/johanpovedadev/hermes-telegram-bot"
RAMA="${HERMES_RAMA:-develop}"
DIR="${HERMES_DIR:-$HOME/hermes-telegram-bot}"
DATOS="$HOME/.jarvis"
log() { echo "[jarvis-oracle] $*"; }

# Pone CLAVE=VALOR en el .env: reemplaza la línea si existe, si no la agrega. Nunca muestra valores.
poner() {
  local archivo="$1" clave="$2" valor="$3" tmp
  tmp="$(mktemp)"
  grep -v -E "^${clave}=" "$archivo" > "$tmp" || true
  printf '%s=%s\n' "$clave" "$valor" >> "$tmp"
  cat "$tmp" > "$archivo" && rm -f "$tmp"
}

ajustar_env() {
  local env="$1"
  [ -f "$env" ] || { log "FALTA $env"; exit 1; }
  poner "$env" HERMES_ORACLE_LOCAL 1          # llama a lion-ctl.sh aquí mismo, sin SSH
  poner "$env" HERMES_COLA 0                  # la cola programa con los repos del PC: aquí no
  poner "$env" HERMES_VIGIA 0                 # el vigía del servidor ya mira PM2 y Docker de Oracle
  poner "$env" HERMES_DOCUMENTS_PATH "$HOME"
  poner "$env" HERMES_DATA_DIR "$DATOS"
  if [ -f "$DATOS/lion_token_tareas.txt" ]; then poner "$env" LION_TOKEN_FILE "$DATOS/lion_token_tareas.txt"; fi
  # Oficina de agentes (21 dic 2026): la llave la crea instalar_stack.sh en ~/lion-stack/.env (la misma de Leo).
  # Jarvis la toma de ahí si su .env no la trae, para anotar cada pedido. Nunca se muestra.
  local stack_env="${LION_STACK_ENV:-$HOME/lion-stack/.env}" llave
  if ! grep -qE '^LION_OFFICE_TOKEN=.+' "$env" && [ -f "$stack_env" ]; then
    llave="$(grep -h '^LION_OFFICE_TOKEN=' "$stack_env" | tail -1 | cut -d= -f2- | tr -d '\r"'"'"' ')"
    if [ -n "$llave" ]; then poner "$env" LION_OFFICE_TOKEN "$llave"; log "llave de la Oficina de agentes tomada de lion-stack"; fi
  fi
  grep -qE '^LION_OFFICE_TOKEN=.+' "$env" || log "OJO: sin LION_OFFICE_TOKEN: Jarvis no anota los pedidos en la Oficina"
  chmod 600 "$env"
  local falta=""
  for k in HERMES_BOT_TOKEN HERMES_ALLOWED_CHAT_IDS; do
    grep -qE "^${k}=.+" "$env" || falta="$falta $k"
  done
  if [ -n "$falta" ]; then log "FALTA en el .env:$falta"; exit 1; fi
  log ".env listo (modo Oracle, cola y vigía de PM2 apagados)"
}

preparar() {
  mkdir -p "$DATOS" && chmod 700 "$DATOS"
  if [ -d "$DIR/.git" ]; then
    git -C "$DIR" fetch -q origin "$RAMA" && git -C "$DIR" checkout -q "$RAMA" && git -C "$DIR" reset -q --hard "origin/$RAMA"
  else
    git clone -q -b "$RAMA" "$REPO_URL" "$DIR"
  fi
  log "código: $(git -C "$DIR" log -1 --format='%h %s' | cut -c1-90)"
  if [ ! -x "$DIR/.venv/bin/python" ]; then
    python3 -m venv "$DIR/.venv" 2>/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv && python3 -m venv "$DIR/.venv"; }
  fi
  "$DIR/.venv/bin/pip" install -q --upgrade pip >/dev/null
  "$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"
  # Llegan del PC: el .env de LionTelegram y la llave de tareas de Lion Platform.
  [ -f "$HOME/jarvis.env.nuevo" ] && mv -f "$HOME/jarvis.env.nuevo" "$DIR/.env"
  [ -f "$HOME/jarvis_lion_token.nuevo" ] && mv -f "$HOME/jarvis_lion_token.nuevo" "$DATOS/lion_token_tareas.txt" && chmod 600 "$DATOS/lion_token_tareas.txt"
  ajustar_env "$DIR/.env"
  local ctl="$HOME/lion-stack/saas-bot/deploy/oracle/lion-ctl.sh"
  [ -f "$ctl" ] && log "lion-ctl.sh encontrado" || log "OJO: no encontré $ctl; /servidor no va a funcionar"
}

arrancar() {
  cd "$DIR"
  export HERMES_PYTHON="$DIR/.venv/bin/python"
  if pm2 describe hermes >/dev/null 2>&1; then
    pm2 restart hermes --update-env >/dev/null
  else
    pm2 start ecosystem.config.js >/dev/null
  fi
  pm2 save >/dev/null
  sleep "${HERMES_ESPERA_S:-20}"
  if pm2 jlist | python3 -c 'import json,sys; a=[x for x in json.load(sys.stdin) if x["name"]=="hermes"]; sys.exit(0 if a and a[0]["pm2_env"]["status"]=="online" and a[0]["pm2_env"].get("restart_time",0)<3 else 1)'; then
    log "LISTO: Jarvis prendido en Oracle"
    pm2 logs hermes --lines 8 --nostream 2>&1 | grep -viE 'token|apikey|api_key|password|secret|clave|bearer' | tail -8 || true
  else
    log "Jarvis NO quedó prendido en Oracle:"
    pm2 logs hermes --lines 20 --nostream 2>&1 | grep -viE 'token|apikey|api_key|password|secret|clave|bearer' | tail -20 || true
    exit 1
  fi
}

parar() { pm2 stop hermes >/dev/null 2>&1 || true; pm2 save >/dev/null 2>&1 || true; log "Jarvis detenido en Oracle"; }

case "${1:-}" in
  preparar) preparar ;;
  arrancar) arrancar ;;
  parar) parar ;;
  actualizar) preparar; arrancar ;;
  ajustar-env) ajustar_env "${2:?falta el archivo}" ;;
  *) echo "Uso: instalar.sh preparar|arrancar|parar|actualizar"; exit 2 ;;
esac
