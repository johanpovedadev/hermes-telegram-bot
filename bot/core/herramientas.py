"""La caja de herramientas del agente Jarvis (dic 2026).

En fácil: cada herramienta es algo que Jarvis ya sabía hacer con un comando (/servidor, /parte, /pedir...), pero
ahora con una descripción para que la IA sepa cuándo usarla. No hay acciones nuevas por la puerta de atrás: todo
pasa por las mismas funciones de siempre y por la lista blanca del servidor (lion-ctl.sh).

Técnico: cada `Herramienta` lleva su esquema JSON (lo que la IA puede mandar), una validación con listas cerradas
(servicios, proyectos habilitados) y `confirmar=True` en todo lo que cambia algo. Las dependencias entran como
funciones "getter" para que nada se conecte al importar (inyección de dependencias) y las pruebas usen dobles.

Para recordarlo: lectura = va solo; escritura = pasa por tu ✅.
"""
import os
from typing import Callable, Dict, List, Optional

from bot.core.agente import Herramienta
from bot.core.lion_platform import texto_desempeno, texto_ideas
from bot.core.servidor import SERVICIOS, formatear_estado, formatear_parte

SIN_ARGS = {"type": "object", "properties": {}}


def _obj(props: Dict[str, dict], requeridos: List[str]) -> dict:
    return {"type": "object", "properties": props, "required": requeridos}


def _servicio_valido(args: dict) -> Optional[str]:
    s = args.get("servicio")
    if s not in SERVICIOS:
        return f"servicio «{s}» no existe. Opciones: {', '.join(SERVICIOS)}"
    return None


def _archivo_valido(args: dict) -> Optional[str]:
    a = str(args.get("archivo") or "").strip()
    if not a or ".." in a or "/" in a or "\\" in a:
        return "falta el nombre del archivo de la bandeja (usa bandeja_publicaciones para verlo)"
    return None


def texto_gasto_ia(resumen: dict) -> str:
    """Gasto de IA por negocio según el servidor. Dato ausente = se dice, nunca 0 (REGLAS_ECOSISTEMA regla 20)."""
    if not resumen.get("ok"):
        return f"No pude leer el gasto de IA del servidor: {resumen.get('error', '?')}"
    ia = resumen.get("ia")
    if not ia:
        return "El servidor no trajo datos de gasto de IA (no hay registro, no significa que sea 0)."
    lineas = ["Gasto de IA de los bots (US$, según el registro del servidor):"]
    tot_ayer = tot_mes = 0.0
    for x in ia:
        ayer, mes = x.get("ayer_usd"), x.get("mes_usd")
        tot_ayer += float(ayer or 0)
        tot_mes += float(mes or 0)
        f = lambda v: "sin dato" if v is None else f"{float(v):.2f}"
        lineas.append(f"- {x.get('negocio', '?')}: ayer {f(ayer)} · en el mes {f(mes)}")
    lineas.append(f"Total: ayer {tot_ayer:.2f} · en el mes {tot_mes:.2f}")
    lineas.append("Ojo: es lo que gastan los bots del servidor. Lo que Jarvis gasta en su propia IA no está aquí.")
    return "\n".join(lineas)


def texto_bandeja(d: dict) -> str:
    """La bandeja de AgentVents. Cada pieza dice si es un reel de prueba (lo sube la agenda a su hora, sin el ✅ de
    Johan) o una pieza suelta que espera su ✅. Así la IA no cree que "14 en la bandeja" = "14 que Johan debe subir"
    (1 ene 2027)."""
    if not d.get("ok"):
        return f"No pude leer la bandeja: {d.get('error', '?')}"
    pend = d.get("pendientes") or []
    if not pend:
        return "La bandeja de publicaciones está vacía."
    de_prueba = [p for p in pend if p.get("prueba")]
    lineas = [f"{len(pend)} pieza(s) en la bandeja ({len(de_prueba)} reels de prueba ya hechos por los agentes, que "
              "la agenda sube sola a su hora; las demás esperan el ✅ de Johan). Lo que ya se publicó no está aquí: "
              "para eso, reels_de_hoy."]
    for p in pend[:10]:
        archivo = p.get("archivo") or p.get("file") or "?"
        redes = ",".join(p.get("redes") or []) or "instagram,facebook,linkedin"
        texto = (p.get("texto") or p.get("caption") or "(sin texto)").replace("\n", " ")[:200]
        tipo = "reel de prueba, espera su hora en la agenda" if p.get("prueba") else (
            "lote del salón de pruebas" if p.get("tipo") == "lote" else "espera el ✅ de Johan")
        lineas.append(f"- archivo={archivo} · {tipo} · redes={redes} · texto: {texto}")
    if len(pend) > 10:
        lineas.append(f"(y {len(pend) - 10} más)")
    return "\n".join(lineas)


_ESTADOS_REEL = {
    "publicado": "✅ salió en Instagram como reel de prueba",
    "esperando_su_hora": "⏳ sale solo a su hora",
    "por_salir": "⏳ ya es su hora: la agenda lo sube en su próxima vuelta (pasa cada 15 min)",
    "esperando_la_voz": "⚠️ le tocaba, pero todavía no tiene la voz de Lion; sale apenas la tenga",
    "frenado": "⚠️ frenado, no se reintenta solo",
}


def _hora12(h: str) -> str:
    try:
        hh, mm = (int(x) for x in str(h).split(":"))
    except ValueError:
        return str(h)
    sufijo = "a. m." if hh < 12 else "p. m."
    return f"{(hh % 12) or 12}:{mm:02d} {sufijo}"


def texto_reels(d: dict) -> str:
    """Los reels de prueba de hoy tal como los anotó la agenda de AgentVents (lion-ctl.sh reels). Cada dato que falta
    se dice; nunca se concluye "no salió nada" si no se pudo leer."""
    if not d.get("ok"):
        err = str(d.get("error", "?"))
        if "no permitida" in err:
            return ("No pude ver los reels de hoy: el servidor todavía no tiene la orden «reels» (falta instalar la "
                    "versión nueva de saas-bot en Oracle). No sé si salieron o no.")
        return f"No pude ver los reels de hoy ({err}). No sé si salieron o no."
    lineas = [f"Reels de prueba de hoy ({d.get('dia', '?')}, {d.get('hora_bogota', '?')} hora de Bogotá), según la "
              "agenda de AgentVents:"]
    if d.get("agenda_en_pausa"):
        lineas.append("⏸️ La agenda está en pausa (REELS_PROGRAMADOS_AUTO=0): hoy no sube nada sola.")
    hoy = d.get("hoy") or []
    if not hoy:
        lineas.append("- La agenda no tiene reels para hoy.")
    for r in hoy:
        linea = f"- {_hora12(r.get('hora'))} «{r.get('video', '?')}»: {_ESTADOS_REEL.get(r.get('estado'), r.get('estado'))}"
        if r.get("motivo"):
            linea += f" ({r['motivo']})"
        if r.get("fijo_por_johan"):
            linea += ". Fijo a esa hora por pedido de Johan"
        if r.get("porque"):
            linea += f". Lo escogió el escogedor porque: {r['porque']}"
        lineas.append(linea)
    if not d.get("escogio_hoy"):
        lineas.append(f"(El escogedor no guardó selección hoy, modo «{d.get('escogedor', '?')}»: salen los del plan.)")
    antes = d.get("publicados_dias_anteriores") or []
    if antes:
        lineas.append("Salieron los días anteriores: " + ", ".join(
            f"{a.get('dia')} {_hora12(a.get('hora'))} «{a.get('video')}»" for a in antes))
    b = d.get("bandeja")
    if b:
        lineas.append(f"En la bandeja quedan {b.get('reels_de_prueba_listos', 0)} reels de prueba listos para los "
                      f"próximos días y {b.get('otros', 0)} pieza(s) que esperan el ✅ de Johan.")
    lineas.append("Las vistas de cada reel salen en desempeno_videos y en el informe Kaizen de las 8:45 p. m.")
    return "\n".join(lineas)


# Bots que Jarvis sabe revisar a fondo (20 dic 2026, Johan: "¿cómo está hoy Bri?" → que lo valide y mande reporte).
# contenedor/pm2: cómo se llama donde corre; servicio: nombre en lion-ctl.sh; whatsapp: inicio de su instancia de
# Evolution, SOLO si ese bot contesta por Evolution; resumen: cómo aparece en el parte del día (Lion Platform).
# 1 ene 2027: el agente de Bri contesta con su propia sesión (auth/pilates_clientas), no con la instancia bri302 de
# Evolution. Su conexión real sale del parte del día (`whatsapp_conectado`, del /status del propio bot).
BOTS = {
    "bri": {"nombre": "Bri Pilates", "contenedor": "bri-bot", "servicio": "bri", "resumen": "bri"},
    "heladeria": {"nombre": "Mundo Helados", "contenedor": "heladeria-bot", "servicio": "heladeria",
                  "whatsapp": "helad", "resumen": "helad"},
    "leo": {"nombre": "Leo Financiero", "pm2": "bot-finance-telegram", "servicio": "leo", "resumen": "leo"},
    "escucha-313": {"nombre": "Escucha del 313", "contenedor": "escucha-313", "servicio": "escucha-313",
                    "whatsapp": "johan313"},
}
PALABRAS_ERROR = ("error", "exception", "traceback", "❌", "fatal", "unhandled")


def reporte_bot(srv, clave: str) -> str:
    """Revisa un bot con datos reales y arma el reporte: si está prendido, si su WhatsApp está conectado, qué pasó en
    las últimas 24 h y si hay errores en su registro. Cada parte que no se pueda leer se dice, no se adivina."""
    b = BOTS[clave]
    lineas = [f"Reporte de {b['nombre']}:"]
    problemas = 0

    estado = srv.estado()
    if not estado.get("ok"):
        lineas.append(f"- Servidor: no pude leerlo ({estado.get('error', '?')})")
        problemas += 1
    else:
        if b.get("contenedor"):
            c = next((x for x in estado.get("contenedores", []) if b["contenedor"] in x.get("nombre", "")), None)
            if c is None:
                lineas.append("- Programa: no aparece en el servidor")
                problemas += 1
            else:
                ok = c.get("estado") == "running"
                problemas += 0 if ok else 1
                extra = f", {c['reinicios']} reinicios" if c.get("reinicios") else ""
                ram = f", RAM {c['ram']}" if c.get("ram") else ""
                lineas.append(f"- Programa: {'🟢 prendido' if ok else '🔴 ' + str(c.get('estado'))}{extra}{ram}")
        if b.get("pm2"):
            p = next((x for x in estado.get("pm2", []) if x.get("nombre") == b["pm2"]), None)
            if p is None:
                lineas.append("- Programa: no aparece en PM2 del servidor")
                problemas += 1
            else:
                ok = p.get("estado") == "online"
                problemas += 0 if ok else 1
                lineas.append(f"- Programa: {'🟢 prendido' if ok else '🔴 ' + str(p.get('estado'))}"
                              + (f", {p['reinicios']} reinicios" if p.get("reinicios") else ""))
        if b.get("whatsapp"):
            w = [x for x in estado.get("whatsapp", []) if str(x.get("instancia", "")).lower().startswith(b["whatsapp"])]
            if not w and not b.get("resumen"):
                lineas.append("- WhatsApp: no encontré su número en Evolution")
            for x in w:
                ok = x.get("estado") == "open"
                problemas += 0 if ok else 1
                num = f" …{x['numero']}" if x.get("numero") else ""
                lineas.append(f"- WhatsApp {x.get('instancia')}{num}: {'🟢 conectado' if ok else '🔴 DESCONECTADO (se arregla con /vincular ' + str(x.get('instancia')) + ')'}")

    if b.get("resumen"):
        r = srv.resumen()
        if not r.get("ok"):
            lineas.append(f"- Últimas 24 h: no pude leer el resumen ({r.get('error', '?')})")
        else:
            fila = next((x for x in r.get("bots", []) if b["resumen"] in str(x.get("bot", "")).lower()), None)
            if fila is None:
                lineas.append("- Últimas 24 h: no está en el resumen de Lion Platform")
            elif fila.get("error"):
                lineas.append(f"- Últimas 24 h: {fila['error']}")
            else:
                alto = f", {fila['interes_alto']} con interés alto 🔥" if fila.get("interes_alto") else ""
                lineas.append(f"- Últimas 24 h: {fila.get('chats_24h', 0)} chats{alto}")
            if fila is not None and not fila.get("error") and not fila.get("apagado"):
                conectado = fila.get("whatsapp_conectado")
                if conectado is True:
                    lineas.append("- WhatsApp propio del bot: 🟢 conectado")
                elif conectado is False:
                    problemas += 1
                    lineas.append("- WhatsApp propio del bot: 🔴 DESCONECTADO (hay que volver a vincular su número)")
                else:
                    lineas.append("- WhatsApp propio del bot: no lo pude ver (el servidor no trajo ese dato)")

    ok, out = srv.logs(b["servicio"], 80)
    if not ok:
        lineas.append(f"- Registro: no pude leerlo ({out})")
    else:
        errores = [l for l in (out or "").splitlines() if any(p in l.lower() for p in PALABRAS_ERROR)]
        if errores:
            problemas += 1
            lineas.append(f"- Registro: ⚠️ {len(errores)} línea(s) con error en las últimas 80. La última: {errores[-1][-200:]}")
        else:
            lineas.append("- Registro: sin errores en las últimas 80 líneas")

    if clave == "bri":
        lineas.append("- Agenda de hoy: todavía no la puedo leer desde el servidor (falta esa orden en lion-ctl.sh)")
    lineas.insert(1, "✅ Todo bien" if problemas == 0 else f"⚠️ {problemas} cosa(s) para revisar")
    return "\n".join(lineas)


def cola_prendida() -> bool:
    """La cola que programa sola solo corre con HERMES_COLA=1 (bot.py). Apagada, el issue queda anotado y nada más."""
    return os.environ.get("HERMES_COLA", "0") == "1"


def crear_herramientas(servidor: Callable, cola: Callable, registro: Callable, manager: Callable,
                       estado_pc: Callable[[], str], crear_issue: Callable,
                       cola_activa: Callable[[], bool] = cola_prendida,
                       lion: Optional[Callable] = None) -> List[Herramienta]:
    """`servidor`, `cola`, `registro`, `manager`: funciones que devuelven el objeto (se llaman al usar la herramienta).
    `estado_pc()`: texto de /estado. `crear_issue(proyecto, pedido)`: crea el issue con hermes:listo.
    `cola_activa()`: si la cola de desarrollo está prendida en este PC.
    `lion()`: el cliente de Lion Platform (videos, ideas); por defecto el real."""
    if lion is None:
        from bot.core.lion_platform import get_lion
        lion = get_lion

    def habilitados() -> List[str]:
        return [p.nombre for p in registro().proyectos if p.habilitado and p.repo]

    def _pedido_valido(args: dict) -> Optional[str]:
        if args.get("proyecto") not in habilitados():
            return f"proyecto «{args.get('proyecto')}» no habilitado. Opciones: {', '.join(habilitados()) or 'ninguno'}"
        if len(str(args.get("pedido") or "").strip()) < 10:
            return "el pedido es muy corto: escribe qué debe hacer y cómo se sabe que quedó bien"
        return None

    def _pedir_cambio(args: dict) -> str:
        p = registro().obtener(args["proyecto"])
        enlace = crear_issue(p, args["pedido"])
        texto = f"📝 Anotado en {p.nombre}: {enlace}\n"
        if not cola_activa():
            return texto + ("⚠️ La cola de desarrollo está apagada en tu PC (HERMES_COLA=0), así que nadie lo va a "
                            "programar todavía. Préndela con HERMES_COLA=1 y reinicia Jarvis.")
        freno = cola().freno()
        if freno:
            return texto + f"⏸️ La cola está frenada: {freno}. Con /reanudar sigue."
        return texto + ("🛠️ La cola lo toma en la próxima vuelta: el agente lo programa, corre las pruebas, abre el PR "
                        "y te escribo aquí para que lo pruebes con ✅ Funciona / ❌ No funciona.")

    def _publicar(args: dict) -> str:
        r = servidor().publicar(args["archivo"])
        if r.get("ok") and r.get("mensaje"):
            return str(r["mensaje"])  # lote del salón de pruebas: queda aprobado y AgentVents lo sube después
        if r.get("ok"):
            redes = ", ".join((r.get("resultados") or {}).keys())
            return f"✅ {args['archivo']} publicado" + (f" en {redes}." if redes else ".")
        return f"⚠️ {args['archivo']} no se publicó del todo (sigue en la bandeja): {r.get('error') or r.get('resultados')}"

    def _proyectos(_args: dict) -> str:
        reg = registro()
        return "\n".join(f"- {p.nombre} ({p.repo or 'sin repo'}): {'habilitado' if p.habilitado else 'apagado'}"
                         for p in reg.proyectos) or "No hay proyectos en projects.yaml."

    def _logs(args: dict) -> str:
        ok, out = servidor().logs(args["servicio"], int(args.get("lineas") or 30))
        return (out or "(sin líneas)")[-3500:] if ok else f"No pude leer los registros: {out}"

    def _ok(r: dict, bien: str) -> str:
        return bien if r.get("ok") else f"❌ No se pudo: {r.get('error')}"

    from bot.core.jobs import resumen_trabajos

    def _video_valido(args: dict) -> Optional[str]:
        pid = str(args.get("id") or "").strip()
        if not pid.isdigit():
            return "falta el id del video (usa desempeno_videos para verlo)"
        modelo, gancho = args.get("modelo"), args.get("gancho")
        if modelo is None and gancho is None:
            return "di a quién modelaste el video, el gancho, o los dos"
        if modelo is not None and len(str(modelo)) > 120:
            return "el nombre de a quién modelaste es muy largo (máx. 120 letras)"
        if gancho is not None and len(str(gancho)) > 300:
            return "el gancho es muy largo (máx. 300 letras)"
        return None

    def _anotar(args: dict) -> str:
        r = lion().anotar_video(str(args["id"]).strip(), args.get("modelo"), args.get("gancho"))
        if not r.get("ok"):
            return f"❌ No pude anotar el video: {r.get('error')}"
        d = r.get("datos") or {}
        return (f"✅ Anotado en el video «{d.get('topic', args['id'])}»: modelado de {d.get('modelCreator') or '—'}, "
                f"gancho «{d.get('hookText') or '—'}».")

    def _pregunta_anotar(args: dict) -> str:
        partes = []
        if args.get("modelo") is not None:
            partes.append(f"modelado de «{args['modelo']}»")
        if args.get("gancho") is not None:
            partes.append(f"gancho «{args['gancho']}»")
        return f"¿Anoto en el video {args.get('id')} del CRM: {' y '.join(partes)}?"

    servicio_param = {"servicio": {"type": "string", "enum": SERVICIOS,
                                   "description": "bri = bot de Bri Pilates, heladeria = bot Mundo Helados, "
                                                  "django = web de pedidos, leo = Leo Financiero, "
                                                  "evolution = WhatsApp, lion-api = Lion Platform"}}

    return [
        # ---- lectura: van solas ------------------------------------------------------------------------------
        Herramienta("revisar_bot",
                    "Revisa a fondo UN bot y arma su reporte: si está prendido, su WhatsApp, chats e interés alto "
                    "de las últimas 24 h y errores del registro. Úsala para «¿cómo está Bri?», «¿cómo va la "
                    "heladería?», «¿Leo está bien?».",
                    lambda a: reporte_bot(servidor(), a["bot"]),
                    _obj({"bot": {"type": "string", "enum": list(BOTS),
                                  "description": "bri = Bri Pilates, heladeria = Mundo Helados, leo = Leo Financiero, "
                                                 "escucha-313 = escucha del WhatsApp 313"}}, ["bot"]),
                    validar=lambda a: None if a.get("bot") in BOTS else f"bot «{a.get('bot')}» no existe. Opciones: {', '.join(BOTS)}"),
        Herramienta("estado_servidor",
                    "Cómo están ahora los bots del servidor de Oracle (Mundo Helados, Bri Pilates, Leo...), los "
                    "WhatsApp conectados en Evolution, la RAM y el disco.",
                    lambda a: formatear_estado(servidor().estado())),
        Herramienta("resumen_del_dia",
                    "Parte de las últimas 24 h: chats por bot, cuántos clientes con interés alto (posibles "
                    "ventas), frenos bot contra bot, estados publicados, gasto de IA y salud del servidor.",
                    lambda a: formatear_parte(servidor().estado(), servidor().resumen())),
        Herramienta("gasto_ia",
                    "Cuánto han gastado en IA los bots del servidor, ayer y en el mes, por negocio (US$).",
                    lambda a: texto_gasto_ia(servidor().resumen())),
        Herramienta("ver_logs", "Últimas líneas del registro de un servicio del servidor, para ver por qué falla.",
                    _logs, _obj({**servicio_param, "lineas": {"type": "integer", "minimum": 5, "maximum": 80}},
                                ["servicio"]),
                    validar=_servicio_valido),
        Herramienta("estado_pc", "Estado del PC de Johan: apps de PM2, puertos, CI de GitHub y trabajos de Hermes.",
                    lambda a: estado_pc()),
        Herramienta("ver_cola", "Issues en la cola de desarrollo (hermes:listo) y si la cola está activa o en pausa.",
                    lambda a: cola().resumen()),
        Herramienta("ver_trabajos", "Trabajos de programación del agente: el que corre y los últimos 10.",
                    lambda a: resumen_trabajos(manager())),
        Herramienta("listar_proyectos", "Proyectos que Jarvis conoce y si está habilitado para trabajar en ellos.",
                    _proyectos),
        Herramienta("reels_de_hoy",
                    "Qué reels de prueba tocaban hoy en la agenda de AgentVents, cuáles ya salieron en Instagram, "
                    "cuáles faltan o se frenaron y por qué los escogió el escogedor; también lo publicado en los 3 "
                    "días anteriores. Úsala para «¿ya se publicaron los reels?», «¿qué salió hoy?», «¿cuál sale a "
                    "las 7?». Sin esta herramienta no digas que no salió nada.",
                    lambda a: texto_reels(servidor().reels())),
        Herramienta("bandeja_publicaciones",
                    "Piezas que todavía NO se han publicado (bandeja de AgentVents): sobre todo reels de prueba ya "
                    "hechos por los agentes que esperan su hora en la agenda, y piezas sueltas que esperan el ✅ de "
                    "Johan. Lo publicado ya no está aquí.",
                    lambda a: texto_bandeja(servidor().publicaciones())),
        Herramienta("ideas_de_video",
                    "Qué videos conviene hacer: ganchos y modelos que ya funcionaron en los videos de Johan, ganchos "
                    "validados de la competencia que aún no usa y qué no repetir. Úsala cuando pregunte qué videos "
                    "hacer, qué gancho usar o a quién modelar.",
                    lambda a: texto_ideas(lion().ideas())),
        Herramienta("desempeno_videos",
                    "Cómo van los videos publicados: vistas, nota (bueno, normal, malo) contra lo normal de su red, a "
                    "quién se modeló y el gancho. Trae el id de cada video para anotarlo.",
                    lambda a: texto_desempeno(lion().desempeno())),
        Herramienta("revisar_competencia",
                    "Revisa la competencia en YouTube (tarda 1 o 2 minutos). Solo si Johan lo pide.",
                    lambda a: servidor().competencia().get("texto") or "La revisión no trajo resultados."),

        # ---- escritura: siempre con el botón ✅ de Johan --------------------------------------------------------
        Herramienta("reiniciar_servicio", "Reinicia un servicio del servidor (se corta unos segundos).",
                    lambda a: _ok(servidor().reiniciar(a["servicio"]), f"✅ {a['servicio']} reiniciado."),
                    _obj(servicio_param, ["servicio"]), confirmar=True, validar=_servicio_valido,
                    pregunta=lambda a: f"¿Reinicio {a['servicio']}? Se corta unos segundos."),
        Herramienta("actualizar_servidor",
                    "Actualiza ya los bots del servidor con lo último que pasó las pruebas de GitHub.",
                    lambda a: (lambda r: ("✅ " if r[0] else "❌ ") + (r[1] or "")[-1500:])(servidor().actualizar()),
                    confirmar=True,
                    pregunta=lambda a: "¿Actualizo ya los bots del servidor? Si un cliente está a mitad de pedido, "
                                       "mejor espera."),
        Herramienta("publicar_post", "Publica en redes una pieza de la bandeja (queda pública).", _publicar,
                    _obj({"archivo": {"type": "string", "description": "nombre exacto que da bandeja_publicaciones"}},
                         ["archivo"]),
                    confirmar=True, validar=_archivo_valido,
                    pregunta=lambda a: f"¿Publico {a['archivo']} en redes? Queda público."),
        Herramienta("descartar_post", "Saca una pieza de la bandeja de publicaciones sin publicarla.",
                    lambda a: _ok(servidor().descartar(a["archivo"]), f"🗑️ {a['archivo']} descartado."),
                    _obj({"archivo": {"type": "string"}}, ["archivo"]),
                    confirmar=True, validar=_archivo_valido,
                    pregunta=lambda a: f"¿Descarto {a['archivo']} de la bandeja?"),
        Herramienta("anotar_video",
                    "Anota en un video del CRM a quién lo modeló Johan (por ejemplo, Vilma Núñez) y/o su gancho (la "
                    "primera frase). Saca el id con desempeno_videos. Texto vacío borra el dato.",
                    _anotar,
                    _obj({"id": {"type": "string", "description": "id del video, de desempeno_videos"},
                          "modelo": {"type": "string", "description": "a quién se modeló el video"},
                          "gancho": {"type": "string", "description": "la primera frase o los primeros segundos"}},
                         ["id"]),
                    confirmar=True, validar=_video_valido, pregunta=_pregunta_anotar),
        Herramienta("pedir_cambio",
                    "Encarga un cambio de código a un proyecto: crea un issue que la cola de desarrollo trabaja "
                    "sola y luego le pide a Johan que lo pruebe. Escribe el pedido claro, con cómo saber que quedó.",
                    _pedir_cambio,
                    _obj({"proyecto": {"type": "string", "description": "nombre en projects.yaml (usa listar_proyectos)"},
                          "pedido": {"type": "string"}}, ["proyecto", "pedido"]),
                    confirmar=True, validar=_pedido_valido,
                    pregunta=lambda a: f"¿Encargo este cambio en {a['proyecto']}?\n«{str(a['pedido'])[:600]}»"),
    ]
