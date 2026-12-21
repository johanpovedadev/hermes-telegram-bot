"""Jarvis le entrega sus avisos al cartero (21 dic 2026).

En fácil: el cartero (saas-bot, bot-wasap/cartero.js, en Oracle 127.0.0.1:8105) es ahora el único que le escribe a
Johan por Telegram sin que él pregunte. Lo urgente sale ya, lo demás se junta en dos resúmenes al día (6:15 a. m. y
6:30 p. m.) y los repetidos se botan. Jarvis le entrega al cartero los avisos que él manda solo: el vigía de PM2 y del
servidor, el parte del día y el aviso de "hay dos Jarvis". Las respuestas a tus comandos y la cola de desarrollo (con
botones) siguen saliendo directo. Si el cartero no está (sin CARTERO_URL, apagado o sin responder), el aviso sale
directo como antes: nada se pierde.

Técnico: cliente HTTP sin dependencias (urllib en un hilo) con respaldo (fallback) al envío directo. La prioridad sale
del ícono del aviso: 🔴 y 🔁 son críticos (algo caído), ✅ y 🌅 van al resumen, el resto es urgente.
Para recordarlo: "un dueño, un cartero, un tablero": Jarvis ya no toca la puerta, le deja la carta al cartero.

Config (.env de Jarvis):
  CARTERO_URL    http://127.0.0.1:8105 en Oracle. Vacío = todo directo, como antes.
  CARTERO_TOKEN  la llave del cartero, si tiene.
"""
import asyncio
import datetime as _dt
import json
import os
import urllib.request
from typing import Awaitable, Callable, Optional

TIMEOUT_S = 5
CRITICOS = ("🔴", "🔁")
RESUMEN = ("✅", "🌅")


def prioridad_de(texto: str) -> str:
    """critico (algo caído), resumen (algo volvió a funcionar) o urgente (lo demás)."""
    t = (texto or "").lstrip()
    if t.startswith(CRITICOS):
        return "critico"
    if t.startswith(RESUMEN):
        return "resumen"
    return "urgente"


def _post(url: str, cuerpo: dict, token: str) -> dict:
    datos = json.dumps(cuerpo).encode("utf-8")
    cab = {"Content-Type": "application/json"}
    if token:
        cab["X-Cartero"] = token
    req = urllib.request.Request(f"{url.rstrip('/')}/aviso", data=datos, headers=cab, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 (URL de la config, solo 127.0.0.1)
        return json.loads(r.read().decode("utf-8") or "{}")


async def entregar(texto: str, agente: str, prioridad: Optional[str] = None, clave: Optional[str] = None,
                   env: Optional[dict] = None, enviar=None) -> bool:
    """Entrega el aviso al cartero. True si lo recibió; False si no hay cartero o no contestó."""
    env = os.environ if env is None else env
    url = (env.get("CARTERO_URL") or "").strip()
    if not url:
        return False
    cuerpo = {"agente": agente, "prioridad": prioridad or prioridad_de(texto), "texto": texto}
    if clave:
        cuerpo["clave"] = clave
    try:
        r = await asyncio.to_thread(enviar or _post, url, cuerpo, env.get("CARTERO_TOKEN", ""))
        return bool(r and r.get("ok"))
    except Exception:
        return False


def notificador(directo: Callable[[str], Awaitable[None]], agente: str, prioridad: Optional[str] = None,
                clave: Optional[Callable[[str], Optional[str]]] = None, env: Optional[dict] = None,
                enviar=None) -> Callable[[str], Awaitable[None]]:
    """Un `notify(texto)` que pasa por el cartero y, si el cartero no lo recibe, manda directo."""
    async def notify(texto: str) -> None:
        k = clave(texto) if clave else None
        if await entregar(texto, agente, prioridad, k, env=env, enviar=enviar):
            return
        await directo(texto)
    return notify


def clave_parte(texto: str, hoy: Optional[_dt.date] = None) -> str:
    """El parte del día tiene una clave por fecha: si hay dos Jarvis prendidos, el cartero bota el segundo."""
    return f"parte-{(hoy or _dt.date.today()).isoformat()}"


def hora_parte(env: Optional[dict] = None) -> str:
    """Hora del parte: la que diga HERMES_PARTE_HORA; si no, 06:05 con cartero (entra en el resumen de las 6:15)
    y 07:00 sin cartero (como antes)."""
    env = os.environ if env is None else env
    if env.get("HERMES_PARTE_HORA"):
        return env["HERMES_PARTE_HORA"]
    return "06:05" if (env.get("CARTERO_URL") or "").strip() else "07:00"
