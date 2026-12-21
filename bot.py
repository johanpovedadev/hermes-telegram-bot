import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot.core.config import BOT_TOKEN, ALLOWED_CHAT_IDS_RAW
from bot.core.security import parse_allowed, build_guard_handler, GUARD_GROUP
from bot.handlers.commands import get_handlers as cmd_handlers
from bot.handlers.run import get_handlers as run_handlers
from bot.handlers.callbacks import get_handlers as callback_handlers
from bot.handlers.cola import get_handlers as cola_handlers
from bot.handlers.chat import get_handlers as chat_handlers
from bot.handlers.servidor import get_handlers as servidor_handlers

from telegram.ext import ApplicationBuilder

# Falta configuración: salida 78 para que PM2 no lo reinicie en bucle (REGLAS_ECOSISTEMA regla 8, stop_exit_codes).
SALIDA_CONFIG = 78


def crear_post_init(allowed):
    """Al arrancar: vigía de PM2 (#7) y cola de issues (#9) en segundo plano. Avisan al HERMES_CHAT_ID o al primer chat permitido."""
    async def post_init(app):
        from bot.core.vigia import Vigia, bucle_vigia
        chat_id = int(os.environ.get("HERMES_CHAT_ID") or sorted(allowed)[0])

        async def notify(texto):
            await app.bot.send_message(chat_id=chat_id, text=texto[:4000])

        # Cartero de avisos (21 dic 2026): los avisos que Jarvis manda solo pasan por el cartero (con CARTERO_URL);
        # si no está, salen directo como antes. Las respuestas a comandos y la cola (con botones) siguen directo.
        from bot.core.cartero import notificador, clave_parte, hora_parte

        if os.environ.get("HERMES_VIGIA", "1") != "0":
            app.create_task(bucle_vigia(Vigia(), notificador(notify, "vigia")))

        # Vigía del servidor de Oracle (dic 2026): bots en Docker, WhatsApp de Evolution, Leo, RAM y disco.
        from bot.handlers.servidor import get_servidor
        if os.environ.get("HERMES_VIGIA_SERVIDOR", "1") != "0" and get_servidor().configurado:
            from bot.core.servidor import VigiaServidor
            app.create_task(bucle_vigia(VigiaServidor(get_servidor()), notificador(notify, "vigia-servidor")))
        # Parte diario (dic 2026): chats del día, frenos, estados y salud del servidor. Con cartero sale a las 6:05 y
        # entra en el resumen de las 6:15; su clave por fecha hace que, si hay dos Jarvis, el segundo se bote.
        if os.environ.get("HERMES_PARTE", "1") != "0" and get_servidor().configurado:
            from bot.core.servidor import bucle_parte
            app.create_task(bucle_parte(get_servidor(), notificador(notify, "parte-del-dia", "resumen", clave_parte),
                                        hora=hora_parte()))

        # Cola de issues (issue #9): apagada por defecto; trabaja sola, así que se prende a propósito con HERMES_COLA=1.
        if os.environ.get("HERMES_COLA", "0") == "1":
            from bot.core.cola import bucle_cola
            from bot.handlers.cola import crear_pedir_aprobacion, get_cola
            app.create_task(bucle_cola(get_cola(), notify, crear_pedir_aprobacion(app.bot, chat_id)))
    return post_init


def _consola_utf8():
    """En Windows bajo PM2 la salida es cp1252 y un emoji en print() tumba el bot. Nunca falla."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main():
    _consola_utf8()
    if not BOT_TOKEN:
        print("Configura HERMES_BOT_TOKEN en .env o variable de entorno.")
        sys.exit(SALIDA_CONFIG)

    try:
        allowed = parse_allowed(ALLOWED_CHAT_IDS_RAW)
    except ValueError as e:
        print(f"❌ {e}")
        sys.exit(SALIDA_CONFIG)
    if not allowed:
        # Falla cerrado: sin lista de chats permitidos, cualquiera podría darle órdenes al bot.
        print("❌ Configura HERMES_ALLOWED_CHAT_IDS en .env (tu chat id de Telegram). Sin eso el bot no arranca.")
        sys.exit(SALIDA_CONFIG)

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.post_init = crear_post_init(allowed)

    # Dos Jarvis con la misma llave (PC y Oracle): avisa una vez por hora cómo apagar el del PC.
    from bot.core.dos_jarvis import crear_manejador
    chat_avisos = int(os.environ.get("HERMES_CHAT_ID") or sorted(allowed)[0])

    async def _avisar(texto):
        await app.bot.send_message(chat_id=chat_avisos, text=texto)
    from bot.core.cartero import notificador as _notificador
    app.add_error_handler(crear_manejador(_notificador(_avisar, "dos-jarvis", "urgente", lambda _t: "dos-jarvis")))
    # La guardia va en el grupo -1: corre antes que cualquier comando, botón o mensaje.
    app.add_handler(build_guard_handler(allowed), group=GUARD_GROUP)

    for handler in cmd_handlers():
        app.add_handler(handler)
    for handler in run_handlers():
        app.add_handler(handler)
    for handler in callback_handlers():
        app.add_handler(handler)
    for handler in cola_handlers():
        app.add_handler(handler)
    for handler in servidor_handlers():
        app.add_handler(handler)
    for handler in chat_handlers():
        app.add_handler(handler)

    print("⚡ Jarvis León iniciado. Escuchando comandos...")
    app.run_polling()


if __name__ == "__main__":
    main()
