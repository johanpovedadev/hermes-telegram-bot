"""Pruebas del agente Jarvis con IA simulada (REGLAS_ECOSISTEMA regla 4: nunca tokens reales).

La IA simulada es un guion: cada vez que el agente le pregunta, devuelve el siguiente mensaje de la lista y anota
qué le mandaron, para comprobar que el resultado de las herramientas sí le llega.
"""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot.core import herramientas as H
from bot.core.agente import Agente, Herramienta, fecha_es, system_prompt
import datetime as dt


class IASimulada:
    def __init__(self, guion):
        self.guion = list(guion)
        self.recibido = []

    def __call__(self, mensajes, herramientas):
        self.recibido.append({"mensajes": [dict(m) for m in mensajes], "herramientas": herramientas})
        if not self.guion:
            raise AssertionError("la IA simulada se quedó sin guion")
        return self.guion.pop(0)


def texto(t):
    return {"role": "assistant", "content": t}


def usar(nombre, args=None, cid="c1", content=""):
    return {"role": "assistant", "content": content,
            "tool_calls": [{"id": cid, "type": "function",
                            "function": {"name": nombre, "arguments": json.dumps(args or {})}}]}


def leer(resultado="todo bien"):
    llamadas = []
    h = Herramienta("estado_servidor", "estado", lambda a: (llamadas.append(a), resultado)[1])
    return h, llamadas


def escribir():
    llamadas = []
    h = Herramienta("reiniciar_servicio", "reinicia", lambda a: (llamadas.append(a), "✅ reiniciado")[1],
                    {"type": "object", "properties": {"servicio": {"type": "string"}}},
                    confirmar=True, validar=lambda a: None if a.get("servicio") == "bri" else "servicio no existe",
                    pregunta=lambda a: f"¿Reinicio {a['servicio']}?")
    return h, llamadas


class TestBucle:
    def test_responde_sin_herramientas(self):
        ia = IASimulada([texto("¡Hola Johan! 👋")])
        r = Agente([], ia).responder(1, "hola")
        assert r.texto == "¡Hola Johan! 👋" and r.pendiente is None

    def test_usa_herramienta_de_lectura_y_le_pasa_el_resultado(self):
        h, llamadas = leer("🟢 Bot Bri Pilates")
        ia = IASimulada([usar("estado_servidor"), texto("El bot de Bri está bien 🟢")])
        r = Agente([h], ia).responder(1, "¿cómo va el bot de Bri?")
        assert llamadas == [{}]
        assert r.usadas == ["estado_servidor"]
        assert r.texto == "El bot de Bri está bien 🟢"
        ultimo = ia.recibido[1]["mensajes"][-1]
        assert ultimo == {"role": "tool", "tool_call_id": "c1", "content": "🟢 Bot Bri Pilates"}

    def test_le_manda_las_herramientas_y_el_prompt(self):
        h, _ = leer()
        ia = IASimulada([texto("ok")])
        Agente([h], ia).responder(1, "hola")
        envio = ia.recibido[0]
        assert envio["mensajes"][0]["role"] == "system" and "Jarvis" in envio["mensajes"][0]["content"]
        assert envio["herramientas"][0]["function"]["name"] == "estado_servidor"

    def test_accion_que_cambia_algo_no_se_ejecuta_sola(self):
        h, llamadas = escribir()
        ia = IASimulada([usar("reiniciar_servicio", {"servicio": "bri"}, content="El bot de Bri no responde.")])
        r = Agente([h], ia).responder(1, "reinicia el bot de Bri")
        assert llamadas == [], "sin el ✅ de Johan no se toca nada"
        assert r.pendiente is not None and r.pendiente.args == {"servicio": "bri"}
        assert r.texto == "El bot de Bri no responde.\n\n¿Reinicio bri?"

    def test_confirmado_si_se_ejecuta_y_queda_en_memoria(self):
        h, llamadas = escribir()
        ag = Agente([h], IASimulada([usar("reiniciar_servicio", {"servicio": "bri"})]))
        r = ag.responder(1, "reinicia bri")
        assert ag.ejecutar_confirmado(r.pendiente) == "✅ reiniciado"
        assert llamadas == [{"servicio": "bri"}]
        assert "confirmó" in ag.historia(1)[-1]["content"]

    def test_validacion_le_devuelve_el_error_a_la_ia(self):
        h, llamadas = escribir()
        ia = IASimulada([usar("reiniciar_servicio", {"servicio": "inventado"}), texto("Ese servicio no existe.")])
        r = Agente([h], ia).responder(1, "reinicia inventado")
        assert llamadas == [] and r.pendiente is None
        assert ia.recibido[1]["mensajes"][-1]["content"].startswith("ERROR: servicio no existe")

    def test_herramienta_inexistente_o_json_roto(self):
        ia = IASimulada([usar("borrar_todo"),
                         {"role": "assistant", "content": "", "tool_calls": [
                             {"id": "x", "function": {"name": "estado_servidor", "arguments": "{roto"}}]},
                         texto("Perdón.")])
        h, llamadas = leer()
        r = Agente([h], ia).responder(1, "x")
        assert r.texto == "Perdón." and llamadas == []
        assert "no existe la herramienta" in ia.recibido[1]["mensajes"][-1]["content"]
        assert "JSON" in ia.recibido[2]["mensajes"][-1]["content"]

    def test_herramienta_que_falla_no_tumba_a_jarvis(self):
        def rota(a):
            raise ConnectionError("sin red")
        ia = IASimulada([usar("estado_servidor"), texto("No pude entrar al servidor.")])
        r = Agente([Herramienta("estado_servidor", "x", rota)], ia).responder(1, "estado")
        assert r.texto == "No pude entrar al servidor."
        assert "ConnectionError" in ia.recibido[1]["mensajes"][-1]["content"]

    def test_tope_de_vueltas(self):
        h, llamadas = leer()
        ia = IASimulada([usar("estado_servidor", cid=str(i)) for i in range(3)])
        r = Agente([h], ia, max_pasos=3).responder(1, "x")
        assert len(llamadas) == 3 and "enredé" in r.texto

    def test_resultado_largo_se_recorta(self):
        h, _ = leer("x" * 20000)
        ia = IASimulada([usar("estado_servidor"), texto("ok")])
        Agente([h], ia).responder(1, "x")
        assert len(ia.recibido[1]["mensajes"][-1]["content"]) <= 6000


class TestMemoria:
    def test_recuerda_la_charla_por_chat(self):
        ia = IASimulada([texto("Bri va bien"), texto("Sí, desde ayer"), texto("hola otro")])
        ag = Agente([], ia)
        ag.responder(1, "¿cómo va Bri?")
        ag.responder(1, "¿y desde cuándo?")
        segundo = ia.recibido[1]["mensajes"]
        assert {"role": "user", "content": "¿cómo va Bri?"} in segundo
        assert {"role": "assistant", "content": "Bri va bien"} in segundo
        ag.responder(2, "hola")
        assert len(ia.recibido[2]["mensajes"]) == 2, "otro chat no ve la charla del primero"

    def test_memoria_limitada_y_olvidar(self):
        ag = Agente([], IASimulada([texto(str(i)) for i in range(10)]), max_historia=4)
        for i in range(10):
            ag.responder(1, f"p{i}")
        assert len(ag.historia(1)) == 4
        ag.olvidar(1)
        assert ag.historia(1) == []


def test_fecha_en_espanol_y_en_el_prompt():
    t = dt.datetime(2026, 12, 19, 23, 45)
    assert fecha_es(t) == "sábado 19 de diciembre de 2026, 23:45"
    assert "sábado 19 de diciembre" in system_prompt(t)


# ---------------------------------------------------------------- caja de herramientas real, con dobles ---------
class ServidorFalso:
    def __init__(self):
        self.reinicios = []
        self.publicados = []

    def estado(self):
        return {"ok": True, "contenedores": [{"nombre": "bri-bot", "estado": "running"}], "pm2": [], "whatsapp": [],
                "ram_pct": 40, "disco_pct": 50}

    def resumen(self):
        return {"ok": True, "bots": [{"bot": "Bri", "chats_24h": 7, "interes_alto": 2}],
                "ia": [{"negocio": "heladeria", "ayer_usd": 0.12, "mes_usd": 3.4}, {"negocio": "bri", "ayer_usd": None, "mes_usd": 1}]}

    def reiniciar(self, s):
        self.reinicios.append(s)
        return {"ok": True}

    def publicaciones(self):
        return {"ok": True, "pendientes": [{"archivo": "video-19.mp4", "texto": "Mi historia"}]}

    def reels(self):
        return {"ok": True, "dia": "2027-01-01", "hora_bogota": "18:30", "escogedor": "aplicar", "escogio_hoy": True,
                "agenda_en_pausa": False,
                "hoy": [{"hora": "09:00", "video": "tiza-pausa", "estado": "publicado", "id_instagram": "1801",
                         "porque": "abre con frase directa"},
                        {"hora": "13:00", "video": "tiza-por-escrito", "estado": "frenado",
                         "motivo": "Meta no contestó (publicar)"},
                        {"hora": "19:00", "video": "lion3d-mensaje-ausencia", "estado": "esperando_su_hora"}],
                "publicados_dias_anteriores": [{"dia": "2026-12-31", "hora": "19:00", "video": "ano-nuevo"}],
                "bandeja": {"videos": 14, "reels_de_prueba_listos": 13, "otros": 1}}

    def publicar(self, archivo):
        self.publicados.append(archivo)
        return {"ok": True, "resultados": {"facebook": {"success": True}}}


def caja(servidor=None, issues=None, cola_activa=True, freno=None):
    servidor = servidor or ServidorFalso()
    p = SimpleNamespace(nombre="saas-bot", repo="johanpovedadev/saas-bot", habilitado=True)
    apagado = SimpleNamespace(nombre="lioncore", repo="johanpovedadev/LionCore", habilitado=False)
    registro = SimpleNamespace(proyectos=[p, apagado], obtener=lambda n: {"saas-bot": p, "lioncore": apagado}.get(n))
    issues = issues if issues is not None else []
    cola = SimpleNamespace(freno=lambda: freno, resumen=lambda: "📋 Cola vacía")
    lista = H.crear_herramientas(servidor=lambda: servidor, cola=lambda: cola, registro=lambda: registro,
                                 manager=lambda: None, estado_pc=lambda: "PC ok",
                                 crear_issue=lambda proy, pedido: (issues.append((proy.nombre, pedido)), "https://x/1")[1],
                                 cola_activa=lambda: cola_activa)
    return {h.nombre: h for h in lista}


class TestCaja:
    def test_lectura_va_sola_y_escritura_pide_confirmacion(self):
        c = caja()
        for nombre in ["estado_servidor", "resumen_del_dia", "gasto_ia", "ver_cola", "bandeja_publicaciones", "estado_pc"]:
            assert not c[nombre].confirmar, nombre
        for nombre in ["reiniciar_servicio", "actualizar_servidor", "publicar_post", "descartar_post", "pedir_cambio"]:
            assert c[nombre].confirmar, f"{nombre} cambia algo: debe pedir el ✅"

    def test_esquemas_validos_para_la_ia(self):
        for h in caja().values():
            e = h.esquema()
            assert e["type"] == "function" and e["function"]["parameters"]["type"] == "object"

    def test_gasto_ia_no_inventa_ceros(self):
        out = caja()["gasto_ia"].ejecutar({})
        assert "heladeria: ayer 0.12" in out and "bri: ayer sin dato" in out
        assert "no significa que sea 0" in H.texto_gasto_ia({"ok": True, "ia": []})

    def test_estado_y_resumen(self):
        c = caja()
        assert "Bot Bri Pilates" in c["estado_servidor"].ejecutar({})
        assert "2 con interés alto" in c["resumen_del_dia"].ejecutar({})

    def test_reiniciar_solo_servicios_conocidos(self):
        h = caja()["reiniciar_servicio"]
        assert h.validar({"servicio": "bri"}) is None
        assert "no existe" in h.validar({"servicio": "rm -rf"})

    def test_pedir_cambio_solo_en_proyectos_habilitados(self):
        issues = []
        h = caja(issues=issues)["pedir_cambio"]
        assert "no habilitado" in h.validar({"proyecto": "lioncore", "pedido": "algo largo de verdad"})
        assert "muy corto" in h.validar({"proyecto": "saas-bot", "pedido": "x"})
        args = {"proyecto": "saas-bot", "pedido": "que el bot de Bri confirme la cita al día siguiente"}
        assert h.validar(args) is None
        assert "saas-bot" in h.texto_pregunta(args)
        assert "Anotado" in h.ejecutar(args) and issues == [("saas-bot", args["pedido"])]

    def test_publicar_valida_archivo(self):
        srv = ServidorFalso()
        h = caja(srv)["publicar_post"]
        assert h.validar({"archivo": "../secreto"}) is not None
        assert "Queda público" in h.texto_pregunta({"archivo": "video-19.mp4"})
        assert "publicado en facebook" in h.ejecutar({"archivo": "video-19.mp4"}) and srv.publicados == ["video-19.mp4"]

    def test_publicar_lote_del_salon_dice_lo_que_responde_agentvents(self):
        srv = ServidorFalso()
        srv.publicar = lambda archivo: {"ok": True, "lote": 7, "mensaje": "✅ Lote #7 aprobado: el salón sube las 6 versiones"}
        assert caja(srv)["publicar_post"].ejecutar({"archivo": "salon-7-1-vector-original.mp4"}).startswith("✅ Lote #7 aprobado")

    def test_bandeja_muestra_archivo_y_texto(self):
        assert "archivo=video-19.mp4" in caja()["bandeja_publicaciones"].ejecutar({})

    def test_bandeja_distingue_reels_de_prueba_de_lo_que_espera_a_johan(self):
        """1 ene 2027: Jarvis creyó que 14 en la bandeja eran 14 videos que Johan debía grabar y subir."""
        out = H.texto_bandeja({"ok": True, "pendientes": [
            {"archivo": "2027-01-02_tiza-llego.mp4", "texto": "Llegó 30", "prueba": "MANUAL"},
            {"archivo": "foto.jpg", "texto": "promo"}]})
        assert "1 reels de prueba ya hechos por los agentes" in out
        assert "tiza-llego.mp4 · reel de prueba, espera su hora en la agenda" in out
        assert "foto.jpg · espera el ✅ de Johan" in out
        assert "reels_de_hoy" in out, "le recuerda a la IA que lo publicado no está en la bandeja"

    def test_reels_de_hoy_es_lectura_y_trae_lo_que_salio(self):
        h = caja()["reels_de_hoy"]
        assert not h.confirmar
        out = h.ejecutar({})
        assert "9:00 a. m. «tiza-pausa»: ✅ salió en Instagram" in out
        assert "Lo escogió el escogedor porque: abre con frase directa" in out
        assert "1:00 p. m. «tiza-por-escrito»: ⚠️ frenado" in out and "Meta no contestó" in out
        assert "7:00 p. m. «lion3d-mensaje-ausencia»: ⏳ sale solo a su hora" in out
        assert "2026-12-31 7:00 p. m. «ano-nuevo»" in out
        assert "13 reels de prueba listos" in out

    def test_reels_de_hoy_sin_dato_no_dice_que_no_salio_nada(self):
        viejo = H.texto_reels({"ok": False, "error": "orden no permitida"})
        assert "todavía no tiene la orden «reels»" in viejo and "No sé si salieron" in viejo
        caido = H.texto_reels({"ok": False, "error": "El servidor no respondió a tiempo."})
        assert "No sé si salieron" in caido
        pausa = H.texto_reels({"ok": True, "dia": "2027-01-01", "hora_bogota": "10:00", "agenda_en_pausa": True,
                               "hoy": [], "escogio_hoy": False, "escogedor": "avisar"})
        assert "en pausa" in pausa and "no tiene reels para hoy" in pausa and "salen los del plan" in pausa


class TestConocimiento:
    """Lo que Jarvis sabe del negocio (1 ene 2027). Le dijo a Johan que él graba los videos y que los agentes no los
    hacen: el prompt no le contaba cómo salen los reels. Estas pruebas cuidan que esa inducción no se pierda."""

    def test_el_prompt_explica_como_salen_los_reels(self):
        p = system_prompt(dt.datetime(2027, 1, 1, 18, 30))
        assert "animados" in p and "NO graba" in p
        assert "Ellos SÍ hacen los videos" in p
        assert "6:40 a. m." in p and "9 a. m., 1 p. m. y 7 p. m." in p and "sube sola" in p
        assert "reels_de_hoy, nunca la bandeja" in p

    def test_el_prompt_distingue_las_dos_clases_de_agentes(self):
        p = system_prompt()
        assert "bots de WhatsApp que atienden clientes" in p and "agentes de contenido y ventas" in p

    def test_el_prompt_aclara_bri302(self):
        assert "no usa la instancia bri302" in system_prompt()

    def test_revisar_antes_de_decir_que_algo_no_paso(self):
        assert "Antes de decirle a Johan que algo no pasó" in system_prompt()


# ---------------------------------------------------------------- handler de Telegram ---------------------------
def actualizacion(texto="hola", chat_id=5):
    u = MagicMock()
    u.effective_chat.id = chat_id
    u.message.text = texto
    u.message.reply_text = AsyncMock()
    u.message.chat.send_action = AsyncMock()
    return u


class TestHandler:
    def setup_method(self):
        from bot.handlers import chat
        chat._pendientes.clear()
        self.chat = chat

    def teardown_method(self):
        self.chat.set_agente(None)

    def test_texto_libre_va_al_agente(self, monkeypatch):
        monkeypatch.delenv("HERMES_AGENTE", raising=False)
        self.chat.set_agente(Agente([], IASimulada([texto("Hola 👋")])))
        u = actualizacion("hola Jarvis")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        u.message.reply_text.assert_awaited_once()
        assert u.message.reply_text.await_args.args[0] == "Hola 👋"

    def test_apagado_con_variable(self, monkeypatch):
        monkeypatch.setenv("HERMES_AGENTE", "0")
        self.chat.set_agente(Agente([], IASimulada([])))
        u = actualizacion()
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        u.message.reply_text.assert_not_awaited()

    def test_ia_sin_configurar_lo_dice(self):
        def sin_ia(m, h):
            raise RuntimeError("IA no configurada: falta DEEPSEEK_API_KEY en .env")
        self.chat.set_agente(Agente([], sin_ia))
        u = actualizacion()
        asyncio.run(self.chat._atender(u, "hola"))
        assert "no configurada" in u.message.reply_text.await_args.args[0]

    def _propuesta(self):
        h, llamadas = escribir()
        self.chat.set_agente(Agente([h], IASimulada([usar("reiniciar_servicio", {"servicio": "bri"})])))
        u = actualizacion("reinicia bri")
        asyncio.run(self.chat._atender(u, "reinicia bri"))
        markup = u.message.reply_text.await_args.kwargs["reply_markup"]
        botones = markup.inline_keyboard[0]
        return llamadas, botones

    def _tocar(self, data, chat_id=5):
        u = MagicMock()
        u.effective_chat.id = chat_id
        u.callback_query.data = data
        u.callback_query.answer = AsyncMock()
        u.callback_query.edit_message_text = AsyncMock()
        asyncio.run(self.chat.confirmar(u, MagicMock()))
        return u.callback_query

    def test_boton_si_ejecuta(self):
        llamadas, botones = self._propuesta()
        assert llamadas == []
        q = self._tocar(botones[0].callback_data)
        assert llamadas == [{"servicio": "bri"}]
        assert "reiniciado" in q.edit_message_text.await_args.args[0]

    def test_boton_no_cancela_y_no_se_reusa(self):
        llamadas, botones = self._propuesta()
        q = self._tocar(botones[1].callback_data)
        assert llamadas == [] and "No hice nada" in q.edit_message_text.await_args.args[0]
        q2 = self._tocar(botones[0].callback_data.replace("ag:no", "ag:si"))
        assert llamadas == [] and q2.answer.await_args.kwargs.get("show_alert")

    def test_otro_chat_no_puede_confirmar(self):
        llamadas, botones = self._propuesta()
        q = self._tocar(botones[0].callback_data, chat_id=999)
        assert llamadas == [] and "otro chat" in q.answer.await_args.args[0]

    def test_propuesta_vencida(self, monkeypatch):
        llamadas, botones = self._propuesta()
        import time as _t
        real = _t.time()
        monkeypatch.setattr(self.chat.time, "time", lambda: real + self.chat.VENCE_S + 5)
        q = self._tocar(botones[0].callback_data)
        assert llamadas == [] and "venció" in q.answer.await_args.args[0]


class TestCliente:
    def test_manda_herramientas_en_formato_openai(self, monkeypatch):
        import bot.core.ai as ai
        monkeypatch.setattr(ai, "AI_PROVIDER", "deepseek")
        monkeypatch.setattr(ai, "DEEPSEEK_API_KEY", "k")
        monkeypatch.setattr(ai, "DEEPSEEK_MODEL", "modelo-x")
        enviado = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}}]}).encode()

        def falso(req, timeout):
            enviado["cuerpo"] = json.loads(req.data)
            return Resp()

        monkeypatch.setattr(ai.urllib.request, "urlopen", falso)
        msg = ai.llamar_con_herramientas([{"role": "user", "content": "hola"}], [{"type": "function", "function": {"name": "x"}}])
        assert msg["content"] == "ok"
        assert enviado["cuerpo"]["tools"][0]["function"]["name"] == "x" and enviado["cuerpo"]["tool_choice"] == "auto"

    def test_modelo_sin_herramientas_da_mensaje_claro(self, monkeypatch):
        import io
        import urllib.error
        import bot.core.ai as ai
        monkeypatch.setattr(ai, "AI_PROVIDER", "deepseek")
        monkeypatch.setattr(ai, "DEEPSEEK_API_KEY", "k")
        monkeypatch.setattr(ai, "DEEPSEEK_MODEL", "modelo-x")

        def falla(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad", {}, io.BytesIO(b'{"error":"tools not supported"}'))

        monkeypatch.setattr(ai.urllib.request, "urlopen", falla)
        with pytest.raises(RuntimeError, match="no acepta herramientas"):
            ai.llamar_con_herramientas([], [])

    def test_sin_configurar_no_llama(self, monkeypatch):
        import bot.core.ai as ai
        monkeypatch.setattr(ai, "AI_PROVIDER", "none")
        monkeypatch.setattr(ai.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no debe salir a la red"))
        with pytest.raises(RuntimeError, match="no configurada"):
            ai.llamar_con_herramientas([], [])


# ---------------------------------------------------------------- escenarios de Johan (de punta a punta) --------
class TestEscenariosJohan:
    """Los 3 mensajes que Johan iba a probar en Telegram, con la caja de herramientas real, el handler real y una
    IA simulada que hace lo que haría el modelo. Comprueban el cableado completo: mensaje → herramienta → respuesta
    → botón. No miden qué tan bien entiende un modelo real (eso solo se ve con tokens reales)."""

    def setup_method(self):
        from bot.handlers import chat
        chat._pendientes.clear()
        self.chat = chat
        self.srv = ServidorFalso()
        self.caja = caja(self.srv)

    def teardown_method(self):
        self.chat.set_agente(None)

    def _hablar(self, texto_johan, guion):
        ia = IASimulada(guion)
        self.chat.set_agente(Agente(list(self.caja.values()), ia))
        u = actualizacion(texto_johan)
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        return u, ia

    def test_como_va_el_bot_de_bri(self):
        u, ia = self._hablar("¿cómo va el bot de Bri?",
                             [usar("estado_servidor"), texto("🟢 El bot de Bri Pilates está funcionando.")])
        lo_que_vio_la_ia = ia.recibido[1]["mensajes"][-1]["content"]
        assert "🟢 Bot Bri Pilates" in lo_que_vio_la_ia, "la IA recibe el estado real del servidor"
        assert u.message.reply_text.await_args.args[0] == "🟢 El bot de Bri Pilates está funcionando."
        assert self.srv.reinicios == []

    def test_ya_se_publicaron_los_videos_de_prueba(self):
        """La pregunta que Johan le hizo el 1 ene 2027 y Jarvis contestó «no he publicado nada»."""
        u, ia = self._hablar("Como van los agentes ? Ya se publicaron los videos de prueba ?",
                             [usar("reels_de_hoy"),
                              texto("Sí: a las 9 a. m. salió «tiza-pausa». El de la 1 p. m. se frenó y el de las 7 "
                                    "sale a su hora.")])
        assert "reels_de_hoy" in [h["function"]["name"] for h in ia.recibido[0]["herramientas"]]
        assert "NO graba" in ia.recibido[0]["mensajes"][0]["content"], "la IA sabe que los videos son animados"
        lo_que_vio_la_ia = ia.recibido[1]["mensajes"][-1]["content"]
        assert "«tiza-pausa»: ✅ salió en Instagram" in lo_que_vio_la_ia
        assert u.message.reply_text.await_args.args[0].startswith("Sí: a las 9 a. m.")
        assert self.srv.publicados == [], "preguntar no publica nada"

    def test_cuanto_llevamos_gastado_en_ia(self):
        u, ia = self._hablar("¿cuánto llevamos gastado en IA este mes?",
                             [usar("gasto_ia"), texto("En el mes van US$4.40: heladería 3.40 y Bri 1.00.")])
        lo_que_vio_la_ia = ia.recibido[1]["mensajes"][-1]["content"]
        assert "heladeria: ayer 0.12 · en el mes 3.40" in lo_que_vio_la_ia
        assert "bri: ayer sin dato" in lo_que_vio_la_ia, "dato ausente se dice, no se pone en 0"
        assert "Total: ayer 0.12 · en el mes 4.40" in lo_que_vio_la_ia
        assert "US$4.40" in u.message.reply_text.await_args.args[0]

    def _pedir_reinicio(self):
        u, _ = self._hablar("reinicia el bot de Bri",
                            [usar("reiniciar_servicio", {"servicio": "bri"}, content="Va, lo reinicio.")])
        assert self.srv.reinicios == [], "proponer no es reiniciar"
        kw = u.message.reply_text.await_args.kwargs
        assert "¿Reinicio bri?" in u.message.reply_text.await_args.args[0]
        si, no = kw["reply_markup"].inline_keyboard[0]
        assert (si.text, no.text) == ("✅ Sí", "❌ No")
        return si, no

    def _tocar(self, data):
        u = MagicMock()
        u.effective_chat.id = 5
        u.callback_query.data = data
        u.callback_query.answer = AsyncMock()
        u.callback_query.edit_message_text = AsyncMock()
        asyncio.run(self.chat.confirmar(u, MagicMock()))
        return u.callback_query

    def test_reinicia_bri_y_johan_dice_no(self):
        si, no = self._pedir_reinicio()
        q = self._tocar(no.callback_data)
        assert self.srv.reinicios == [], "con ❌ No no se toca nada"
        assert "No hice nada" in q.edit_message_text.await_args.args[0]
        q2 = self._tocar(si.callback_data)  # el ✅ viejo ya no sirve después del ❌
        assert self.srv.reinicios == [] and "venció" in q2.answer.await_args.args[0]

    def test_reinicia_bri_y_johan_dice_si(self):
        si, _ = self._pedir_reinicio()
        q = self._tocar(si.callback_data)
        assert self.srv.reinicios == ["bri"]
        assert "✅ bri reiniciado." in q.edit_message_text.await_args.args[0]


class TestPedirCambiosDesdeTelegram:
    """Johan (20 dic 2026): pedirle a Jarvis un cambio de código desde Telegram. Jarvis dice qué entendió, propone el
    issue con botones, y solo con ✅ lo anota para que la cola lo programe y le avise para probarlo."""

    PEDIDO = "En saas-bot, que el bot de Bri le recuerde a la clienta su clase un día antes. Listo si llega el recordatorio."

    def setup_method(self):
        from bot.handlers import chat
        chat._pendientes.clear()
        self.chat = chat
        self.issues = []

    def teardown_method(self):
        self.chat.set_agente(None)

    def _proponer(self, **kw):
        c = caja(issues=self.issues, **kw)
        guion = [usar("listar_proyectos", cid="a"),
                 usar("pedir_cambio", {"proyecto": "saas-bot", "pedido": self.PEDIDO}, cid="b",
                      content="Entendí: que el bot de Bri recuerde la clase un día antes, en saas-bot.")]
        ia = IASimulada(guion)
        self.chat.set_agente(Agente(list(c.values()), ia))
        u = actualizacion("quiero que el bot de Bri le recuerde la clase a las clientas un día antes")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        return u, ia

    def _tocar(self, data):
        u = MagicMock()
        u.effective_chat.id = 5
        u.callback_query.data = data
        u.callback_query.answer = AsyncMock()
        u.callback_query.edit_message_text = AsyncMock()
        asyncio.run(self.chat.confirmar(u, MagicMock()))
        return u.callback_query.edit_message_text.await_args.args[0]

    def test_dice_que_entendio_y_no_anota_sin_el_si(self):
        u, ia = self._proponer()
        assert "saas-bot (johanpovedadev/saas-bot): habilitado" in ia.recibido[1]["mensajes"][-1]["content"]
        mostrado = u.message.reply_text.await_args.args[0]
        assert mostrado.startswith("Entendí: que el bot de Bri recuerde la clase")
        assert "¿Encargo este cambio en saas-bot?" in mostrado and self.PEDIDO in mostrado
        assert self.issues == [], "sin ✅ no se crea el issue"

    def test_con_no_no_se_anota_nada(self):
        u, _ = self._proponer()
        no = u.message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][1]
        assert "No hice nada" in self._tocar(no.callback_data)
        assert self.issues == []

    def test_con_si_queda_el_issue_y_le_cuenta_que_sigue(self):
        u, _ = self._proponer()
        si = u.message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        final = self._tocar(si.callback_data)
        assert self.issues == [("saas-bot", self.PEDIDO)]
        assert "Anotado en saas-bot: https://x/1" in final
        assert "te escribo aquí para que lo pruebes" in final

    def test_avisa_si_la_cola_esta_apagada(self):
        u, _ = self._proponer(cola_activa=False)
        si = u.message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        final = self._tocar(si.callback_data)
        assert "cola de desarrollo está apagada" in final and "HERMES_COLA=1" in final

    def test_avisa_si_la_cola_esta_frenada(self):
        u, _ = self._proponer(freno="pausada a mano con /pausar")
        si = u.message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        assert "frenada: pausada a mano" in self._tocar(si.callback_data)

    def test_el_prompt_le_explica_el_flujo(self):
        p = system_prompt(dt.datetime(2026, 12, 20, 8, 0))
        assert "qué entendiste" in p and "pedir_cambio" in p
