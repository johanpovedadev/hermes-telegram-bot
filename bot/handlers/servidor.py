"""Órdenes de Jarvis para el servidor de Oracle (dic 2026): /servidor, /reiniciar, /logs, /vincular.

- /servidor              -> cómo está todo: bots, Evolution (WhatsApp), Leo, RAM y disco.
- /reiniciar <servicio>  -> pide confirmación con botón antes de reiniciar (nunca de una).
- /logs <servicio> [n]   -> últimas líneas del registro, sin secretos.
- /parte                 -> el parte diario a pedido (el automático sale a las 7:00).
- /desplegar             -> actualiza ya los bots del servidor (con confirmación).
- /vincular <instancia> [numero] -> manda el QR (o el código de 8 letras si das el número) y lo renueva solo
                            hasta que quede vinculado: así no vence mientras se lo pasan a uno, como pasó el 6 dic.
"""
import asyncio
import base64
import io
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from bot.core.servidor import SERVICIOS, Servidor, formatear_estado, formatear_parte

_servidor = None


def get_servidor() -> Servidor:
    global _servidor
    if _servidor is None:
        _servidor = Servidor()
    return _servidor


def _lista() -> str:
    return ", ".join(SERVICIOS)


async def cmd_servidor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔎 Revisando el servidor…")
    d = await asyncio.to_thread(get_servidor().estado)
    await update.message.reply_text(formatear_estado(d))


async def cmd_reiniciar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or context.args[0] not in SERVICIOS:
        await update.message.reply_text(f"Uso: /reiniciar <servicio>\nServicios: {_lista()}")
        return
    s = context.args[0]
    botones = InlineKeyboardMarkup([[InlineKeyboardButton(f"✅ Sí, reiniciar {s}", callback_data=f"srv_reiniciar:{s}"),
                                     InlineKeyboardButton("❌ No", callback_data="srv_cancelar:x")]])
    await update.message.reply_text(f"¿Reinicio {s}? Se corta unos segundos.", reply_markup=botones)


async def cb_reiniciar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    accion, s = q.data.split(":", 1)
    if accion == "srv_cancelar":
        await q.answer("Cancelado")
        await q.edit_message_text("👌 No reinicié nada.")
        return
    await q.answer("Reiniciando…")
    await q.edit_message_text(f"🔄 Reiniciando {s}…")
    r = await asyncio.to_thread(get_servidor().reiniciar, s)
    await q.edit_message_text(f"✅ {s} reiniciado." if r.get("ok") else f"❌ No pude reiniciar {s}: {r.get('error')}")


async def cmd_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or context.args[0] not in SERVICIOS:
        await update.message.reply_text(f"Uso: /logs <servicio> [líneas]\nServicios: {_lista()}")
        return
    n = int(context.args[1]) if len(context.args) > 1 and context.args[1].isdigit() else 30
    ok, out = await asyncio.to_thread(get_servidor().logs, context.args[0], n)
    texto = (out or "(sin líneas)").strip()
    await update.message.reply_text(texto[-3900:] if ok else f"❌ {texto}")


async def cmd_vincular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Corre en segundo plano: mientras se renueva el QR, Jarvis sigue atendiendo otras órdenes."""
    context.application.create_task(_vincular(update, context))


async def _vincular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Uso: /vincular <instancia> [número]\nEj.: /vincular johan313   ·   /vincular bri302 3028465015")
        return
    inst = context.args[0]
    numero = context.args[1] if len(context.args) > 1 else None
    srv = get_servidor()
    cada = int(os.environ.get("HERMES_VINCULAR_CADA_S", 25))
    intentos = int(os.environ.get("HERMES_VINCULAR_INTENTOS", 8))
    ultimo = None
    for i in range(intentos):
        r = await asyncio.to_thread(srv.vincular, inst, numero)
        if r.get("estado") == "open":
            await update.message.reply_text(f"✅ {inst} quedó vinculado.")
            return
        if not r.get("ok"):
            await update.message.reply_text(f"❌ {r.get('error', 'Evolution no dio QR ni código')}")
            return
        if r.get("codigo") and r["codigo"] != ultimo:
            ultimo = r["codigo"]
            c = r["codigo"]
            await update.message.reply_text(f"🔑 Código para {inst}: {c[:4]}-{c[4:]}\n"
                                            "WhatsApp → Dispositivos vinculados → Vincular con número de teléfono.")
        elif r.get("qr_png_base64") and r["qr_png_base64"] != ultimo:
            ultimo = r["qr_png_base64"]
            foto = io.BytesIO(base64.b64decode(ultimo))
            foto.name = "qr.png"
            await update.message.reply_photo(foto, caption=f"📷 QR {i + 1} de {intentos} para {inst}. "
                                                           "WhatsApp → Dispositivos vinculados → Vincular un dispositivo → escanear.")
        await asyncio.sleep(cada)
    await update.message.reply_text(f"⌛ {inst} no se vinculó a tiempo. Vuelve a escribir /vincular {inst}.")


async def cmd_parte(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """El parte diario a pedido (el automático sale a HERMES_PARTE_HORA)."""
    await update.message.reply_text("📋 Armando el parte…")
    srv = get_servidor()
    estado = await asyncio.to_thread(srv.estado)
    resumen = await asyncio.to_thread(srv.resumen)
    await update.message.reply_text(formatear_parte(estado, resumen))


async def cmd_desplegar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Corre ya el actualizador del servidor: solo baja lo que pasó las pruebas de GitHub (develop)."""
    botones = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Sí, actualizar ya", callback_data="srv_desplegar:si"),
                                     InlineKeyboardButton("❌ No", callback_data="srv_cancelar:x")]])
    await update.message.reply_text("¿Actualizo ya los bots del servidor con lo último que pasó las pruebas? "
                                    "Si un cliente está a mitad de pedido, espera a que termine.", reply_markup=botones)


async def cb_desplegar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer("Actualizando…")
    await q.edit_message_text("🚀 Actualizando el servidor… (puede tardar un par de minutos)")
    ok, out = await asyncio.to_thread(get_servidor().actualizar)
    texto = (out or "").strip()
    await q.edit_message_text((("✅ " if ok else "❌ ") + "Actualizador:\n" + texto)[-3900:])


async def cmd_publicar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bandeja de publicaciones de AgentVents: cada pieza con su texto y botones. Nada se publica sin ✅."""
    d = await asyncio.to_thread(get_servidor().publicaciones)
    if not d.get("ok"):
        await update.message.reply_text(f"❌ No pude leer la bandeja: {d.get('error', '?')}")
        return
    pend = d.get("pendientes") or []
    if not pend:
        await update.message.reply_text("📭 La bandeja está vacía. Deja la foto o el video con su .txt en data/publicar/pendientes de AgentVents.")
        return
    for p in pend[:10]:
        archivo = p.get("archivo") or p.get("file") or "?"
        redes = ",".join(p.get("redes") or []) or "instagram,facebook,linkedin"
        texto = (p.get("texto") or p.get("caption") or "(sin texto)")[:900]
        botones = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Publicar", callback_data=f"pub_si:{archivo}"[:64]),
                                         InlineKeyboardButton("❌ Descartar", callback_data=f"pub_no:{archivo}"[:64])]])
        await update.message.reply_text(f"📝 {archivo}\nRedes: {redes}\n\n{texto}", reply_markup=botones)


def texto_publicado(archivo: str, r: dict) -> str:
    """Qué decir cuando AgentVents respondió bien. Un lote del salón de pruebas no se publica en el momento: queda
    aprobado y AgentVents manda su propio mensaje ("lo subo en 15 minutos"). Si no, lo de siempre."""
    if r.get("mensaje"):
        return str(r["mensaje"])
    redes = ", ".join((r.get("resultados") or {}).keys())
    return f"✅ {archivo} publicado" + (f" en {redes}." if redes else ".")


async def cb_publicar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    accion, archivo = q.data.split(":", 1)
    srv = get_servidor()
    if accion == "pub_no":
        r = await asyncio.to_thread(srv.descartar, archivo)
        await q.answer("Descartado")
        # Un lote del salón de pruebas se descarta entero y AgentVents manda el mensaje (ADR-028 de AgentVents).
        bien = r.get("mensaje") or f"🗑️ {archivo} descartado."
        await q.edit_message_text(bien if r.get("ok") else f"❌ No pude descartar: {r.get('error')}")
        return
    await q.answer("Publicando…")
    await q.edit_message_text(f"🚀 Publicando {archivo}…")
    r = await asyncio.to_thread(srv.publicar, archivo)
    if r.get("ok"):
        await q.edit_message_text(texto_publicado(archivo, r))
    else:
        res = r.get("resultados") or {}
        detalle = r.get("error") or " · ".join(f"{k} {'✅' if v.get('success') else '❌ ' + str(v.get('error'))}" for k, v in res.items()) or "?"
        await q.edit_message_text(f"⚠️ {archivo} no se publicó del todo (sigue en la bandeja): {detalle}"[:3900])


async def cmd_competencia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Prueba de competencia en YouTube, a pedido (no queda programada)."""
    await update.message.reply_text("🔍 Revisando la competencia en YouTube… (1 o 2 minutos)")
    d = await asyncio.to_thread(get_servidor().competencia)
    await update.message.reply_text((d.get("texto") or f"❌ {d.get('error', 'sin respuesta')}")[:3900])


def get_handlers():
    return [
        CommandHandler("servidor", cmd_servidor),
        CommandHandler("reiniciar", cmd_reiniciar),
        CommandHandler("logs", cmd_logs),
        CommandHandler("vincular", cmd_vincular),
        CommandHandler("parte", cmd_parte),
        CommandHandler("publicar", cmd_publicar),
        CommandHandler("competencia", cmd_competencia),
        CallbackQueryHandler(cb_publicar, pattern=r"^pub_(si|no):"),
        CommandHandler("desplegar", cmd_desplegar),
        CallbackQueryHandler(cb_desplegar, pattern=r"^srv_desplegar:"),
        CallbackQueryHandler(cb_reiniciar, pattern=r"^srv_(reiniciar|cancelar):"),
    ]
