"""Aviso cuando hay dos Jarvis con la misma llave de Telegram (20 dic 2026).

En fácil: Telegram solo deja que UN programa lea los mensajes de un bot. Si Jarvis corre en Oracle y también en el PC,
los dos se pelean y los mensajes llegan a veces a uno y a veces al otro. Cuando pasa, Jarvis te escribe una vez (por
hora como mucho) diciendo cómo apagar el del PC.

Técnico: `telegram.error.Conflict` (HTTP 409 en getUpdates) en el manejador de errores de la aplicación.
Para recordarlo: "409 = dos llaves en la misma cerradura".
"""
import time
from typing import Awaitable, Callable, Optional

from telegram.error import Conflict

AVISO = ("⚠️ Hay otro Jarvis prendido con la misma llave de Telegram (por ejemplo el del PC y el de Oracle). "
         "Telegram solo deja uno: apaga el del PC con  pm2 stop hermes  y luego  pm2 save .")


def crear_manejador(notify: Callable[[str], Awaitable[None]], cada_s: float = 3600, reloj=time.monotonic):
    ultimo: dict = {"t": None}

    async def manejar(update: Optional[object], context) -> None:
        err = getattr(context, "error", None)
        if not isinstance(err, Conflict):
            return
        ahora = reloj()
        if ultimo["t"] is not None and ahora - ultimo["t"] < cada_s:
            return
        ultimo["t"] = ahora
        try:
            await notify(AVISO)
        except Exception:
            pass  # el aviso nunca tumba a Jarvis
    return manejar
