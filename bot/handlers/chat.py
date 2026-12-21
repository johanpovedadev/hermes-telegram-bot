"""Hablarle normal a Jarvis (dic 2026).

- Cualquier mensaje de texto que no sea un comando va al agente (bot/core/agente.py).
- /chat <pregunta> hace lo mismo (se deja por costumbre).
- /olvidar borra la memoria corta de la conversación.
- Si el agente propone algo que cambia cosas, sale con botones ✅ Sí / ❌ No y solo se hace con el ✅.

HERMES_AGENTE=0 apaga el texto libre (los comandos siguen igual).
"""
import asyncio
import os
import time
import uuid
from typing import Dict, Optional, Tuple

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from bot.core.agente import Agente, Pendiente
from bot.core.oficina import get_oficina, que_pidio, resumen_pedido

VENCE_S = 30 * 60  # una propuesta sin respuesta vence a la media hora (el mundo pudo cambiar)

_agente: Optional[Agente] = None
_pendientes: Dict[str, Tuple[Pendiente, float]] = {}


def crear_agente() -> Agente:
    """Arma el agente real: la IA del .env y las herramientas con las mismas funciones de los comandos."""
    from bot.core import ai, projects
    from bot.core.estado import construir_estado
    from bot.core.herramientas import crear_herramientas
    from bot.handlers.cola import crear_issue, get_cola
    from bot.handlers.run import get_manager
    from bot.handlers.servidor import get_servidor

    herramientas = crear_herramientas(
        servidor=get_servidor, cola=get_cola, registro=projects.cargar, manager=get_manager,
        estado_pc=lambda: construir_estado(projects.cargar(), get_manager()),
        crear_issue=crear_issue,
    )
    return Agente(herramientas, ai.llamar_con_herramientas)


def get_agente() -> Agente:
    global _agente
    if _agente is None:
        _agente = crear_agente()
    return _agente


def set_agente(agente: Optional[Agente]) -> None:
    """Para pruebas: poner un agente con IA simulada."""
    global _agente
    _agente = agente


def _guardar(p: Pendiente, ahora: Optional[float] = None) -> str:
    ahora = ahora or time.time()
    for k in [k for k, (_, t) in _pendientes.items() if ahora - t > VENCE_S]:
        _pendientes.pop(k, None)
    pid = uuid.uuid4().hex[:10]
    _pendientes[pid] = (p, ahora)
    return pid


async def _anotar(corrida, ok: bool, resumen: str):
    """Cierra el pedido en la Oficina de agentes. Nunca frena ni tumba la respuesta a Johan."""
    try:
        cid = await corrida if corrida is not None else None
        await asyncio.to_thread(get_oficina().terminar, cid, ok, resumen)
    except Exception:
        pass


async def _atender(update: Update, texto: str):
    chat_id = update.effective_chat.id
    try:
        await update.message.chat.send_action("typing")
    except Exception:
        pass
    # Oficina de agentes (21 dic 2026): Jarviz marca "empecé con un pedido" mientras la IA piensa (en paralelo).
    oficina = get_oficina()
    corrida = asyncio.ensure_future(asyncio.to_thread(oficina.empezar)) if oficina.activa else None
    try:
        r = await asyncio.to_thread(get_agente().responder, chat_id, texto)
    except RuntimeError as e:  # IA sin configurar, modelo sin herramientas, error del proveedor
        await update.message.reply_text(f"⚠️ {e}")
        await _anotar(corrida, False, "Jarviz no pudo atender el pedido: la IA no respondió")
        return
    except Exception as e:
        await update.message.reply_text(f"❌ Error pensando la respuesta: {type(e).__name__}: {e}")
        await _anotar(corrida, False, "Jarviz no pudo atender el pedido: error al pensar la respuesta")
        return
    if r.pendiente:
        pid = _guardar(r.pendiente)
        botones = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Sí", callback_data=f"ag:si:{pid}"),
                                         InlineKeyboardButton("❌ No", callback_data=f"ag:no:{pid}")]])
        await update.message.reply_text(r.texto[:3900], reply_markup=botones, disable_web_page_preview=True)
    else:
        await update.message.reply_text(r.texto[:3900], disable_web_page_preview=True)
    if oficina.activa:
        await _anotar(corrida, True, resumen_pedido(r.llamadas, r.pendiente))


async def mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if os.environ.get("HERMES_AGENTE", "1") == "0":
        return
    texto = (update.message.text or "").strip() if update.message else ""
    if texto:
        await _atender(update, texto)


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Escríbeme normal, sin comando. Ej.: «¿cómo va el bot de Bri?» o "
                                        "«¿cuánto llevamos gastado en IA este mes?»")
        return
    await _atender(update, " ".join(context.args))


async def olvidar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    get_agente().olvidar(update.effective_chat.id)
    await update.message.reply_text("🧹 Listo, empezamos la conversación de cero.")


async def confirmar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, decision, pid = q.data.split(":", 2)
    guardado = _pendientes.pop(pid, None)
    if not guardado or time.time() - guardado[1] > VENCE_S:
        await q.answer("Esta propuesta ya venció. Pídemelo otra vez.", show_alert=True)
        return
    p, _ = guardado
    chat = getattr(update, "effective_chat", None)
    if chat is not None and isinstance(getattr(chat, "id", None), int) and chat.id != p.chat_id:
        await q.answer("Esta propuesta es de otro chat.", show_alert=True)
        return
    agente = get_agente()
    if decision != "si":
        agente.cancelado(p)
        await q.answer("Cancelado")
        await q.edit_message_text(f"{p.pregunta}\n\n👌 No hice nada.")
        return
    await q.answer("Haciéndolo…")
    await q.edit_message_text(f"{p.pregunta}\n\n⏳ Haciéndolo…")
    resultado = await asyncio.to_thread(agente.ejecutar_confirmado, p)
    await q.edit_message_text(f"{p.pregunta}\n\n{resultado}"[-3900:])
    oficina = get_oficina()
    if oficina.activa:
        ok = not str(resultado).lstrip().startswith(("❌", "⚠️"))
        await _anotar(None, ok, f"Johan confirmó: {que_pidio(p.herramienta.nombre, p.args)}")


def get_handlers():
    return [
        CommandHandler("chat", chat),
        CommandHandler("olvidar", olvidar),
        CallbackQueryHandler(confirmar, pattern=r"^ag:(si|no):"),
        # Va de último en bot.py: cualquier texto que no sea comando.
        MessageHandler(filters.TEXT & ~filters.COMMAND, mensaje),
    ]
