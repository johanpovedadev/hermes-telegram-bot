"""Jarvis anota cada pedido en la Oficina de agentes (21 dic 2026), con IA simulada y una Oficina de mentiras."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from bot.core import oficina as O
from bot.core.agente import Agente, Herramienta
from tests.test_agente import IASimulada, texto, usar


class OficinaFalsa:
    """Hace de Lion Platform: guarda cada llamada y responde como el API."""

    def __init__(self, caida=False, olvida_agente=False):
        self.llamadas = []
        self.caida = caida
        self.olvida_agente = olvida_agente
        self.siguiente = 41

    def __call__(self, metodo, ruta, cuerpo):
        self.llamadas.append((metodo, ruta, cuerpo))
        if self.caida:
            raise ConnectionError("Lion Platform no responde")
        if metodo == "PUT":
            return 200, {"job": "jarviz"}
        if metodo == "POST":
            if self.olvida_agente:
                self.olvida_agente = False
                return 404, {}
            self.siguiente += 1
            return 201, {"id": self.siguiente, "job": "jarviz", "status": cuerpo.get("status", "RUNNING")}
        return 200, {"id": int(ruta.rsplit("/", 1)[1]), "status": cuerpo["status"]}


def con_oficina(falsa):
    o = O.Oficina(url="http://lion", token="llave-de-prueba", enviar=falsa)
    O.set_oficina(o)
    return o


class TestFrases:
    def test_nunca_copia_el_texto_del_pedido(self):
        assert O.que_pidio("revisar_bot", {"bot": "bri"}) == "reporte de Bri"
        assert O.que_pidio("reiniciar_servicio", {"servicio": "heladeria"}) == "reiniciar heladeria"
        assert O.que_pidio("pedir_cambio", {"proyecto": "saas-bot", "pedido": "mi clave es 1234"}) == "un cambio en saas-bot"
        assert O.que_pidio("revisar_bot", {"bot": "Bri; DROP TABLE"}) == "reporte de ?"

    def test_resumen(self):
        assert O.resumen_pedido([]) == "Johan conversó con Jarviz"
        assert O.resumen_pedido([("revisar_bot", {"bot": "bri"}), ("gasto_ia", {})]) == "Johan pidió: reporte de Bri, gasto de IA"
        p = SimpleNamespace(herramienta=SimpleNamespace(nombre="reiniciar_servicio"), args={"servicio": "bri"})
        assert O.resumen_pedido([("ver_logs", {"servicio": "bri"})], p) == "Johan pidió: registro de bri, reiniciar bri (espera tu ✅)"
        assert "Jarvis" not in O.resumen_pedido([("estado_servidor", {})]), "en la pantalla se llama Jarviz"


class TestCliente:
    def test_se_registra_una_vez_y_marca_tarjeta(self):
        f = OficinaFalsa()
        o = con_oficina(f)
        cid = o.empezar()
        assert cid == 42
        assert o.terminar(cid, True, "Johan pidió: reporte de Bri")
        o.empezar()
        metodos = [(m, r) for m, r, _ in f.llamadas]
        assert metodos == [("PUT", "/agents/jarviz"), ("POST", "/agents/jarviz/runs"),
                           ("PATCH", "/agents/jarviz/runs/42"), ("POST", "/agents/jarviz/runs")]
        assert f.llamadas[0][2]["name"] == "Jarviz"
        assert f.llamadas[2][2] == {"status": "OK", "summary": "Johan pidió: reporte de Bri"}

    def test_sin_llave_no_anota_nada(self):
        f = OficinaFalsa()
        o = O.Oficina(url="http://lion", token="", enviar=f)
        assert not o.activa and o.empezar() is None and not o.terminar(None, True, "x")
        assert f.llamadas == []

    def test_lion_caido_no_tumba_a_jarvis(self):
        o = con_oficina(OficinaFalsa(caida=True))
        assert o.empezar() is None
        assert o.terminar(None, True, "x") is False

    def test_si_la_base_olvido_al_agente_se_registra_otra_vez(self):
        f = OficinaFalsa(olvida_agente=True)
        o = con_oficina(f)
        assert o.empezar() == 42
        assert [m for m, _, _ in f.llamadas] == ["PUT", "POST", "PUT", "POST"]

    def test_url_por_defecto(self, monkeypatch):
        monkeypatch.delenv("LION_OFFICE_URL", raising=False)
        monkeypatch.setenv("HERMES_ORACLE_LOCAL", "1")
        assert O.url_por_defecto() == "http://127.0.0.1:8081"
        monkeypatch.setenv("HERMES_ORACLE_LOCAL", "0")
        monkeypatch.setenv("LION_PLATFORM_URL", "https://lion.ejemplo")
        assert O.url_por_defecto() == "https://lion.ejemplo"
        monkeypatch.setenv("LION_OFFICE_URL", "http://otra:8081")
        assert O.url_por_defecto() == "http://otra:8081"


def actualizacion(texto_johan):
    u = MagicMock()
    u.effective_chat.id = 5
    u.message.text = texto_johan
    u.message.reply_text = AsyncMock()
    u.message.chat.send_action = AsyncMock()
    return u


class TestDePuntaAPunta:
    """«¿cómo está hoy Bri?» por Telegram → Jarvis responde y Jarviz anota el pedido en la Oficina."""

    def setup_method(self):
        from bot.handlers import chat
        chat._pendientes.clear()
        self.chat = chat

    def teardown_method(self):
        self.chat.set_agente(None)

    def test_cada_pedido_queda_anotado_sin_el_texto_de_johan(self):
        f = OficinaFalsa()
        con_oficina(f)
        bot = Herramienta("revisar_bot", "reporte de un bot", lambda a: "Reporte de Bri Pilates: ✅ Todo bien",
                          {"type": "object", "properties": {"bot": {"type": "string"}}})
        self.chat.set_agente(Agente([bot], IASimulada([usar("revisar_bot", {"bot": "bri"}), texto("✅ Bri está bien")])))
        u = actualizacion("oye ¿cómo está hoy Bri? mi clave es 1234")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        assert u.message.reply_text.await_args.args[0] == "✅ Bri está bien"
        assert ("PATCH", "/agents/jarviz/runs/42", {"status": "OK", "summary": "Johan pidió: reporte de Bri"}) in f.llamadas
        assert all("1234" not in str(c) and "oye" not in str(c) for c in f.llamadas)

    def test_si_la_ia_falla_queda_anotado_como_fallado(self):
        f = OficinaFalsa()
        con_oficina(f)

        def sin_ia(m, h):
            raise RuntimeError("IA no configurada")

        self.chat.set_agente(Agente([], sin_ia))
        asyncio.run(self.chat.mensaje(actualizacion("hola"), MagicMock()))
        cierre = [c for c in f.llamadas if c[0] == "PATCH"][0]
        assert cierre[2]["status"] == "FAILED"

    def test_el_si_de_johan_tambien_queda_anotado(self):
        f = OficinaFalsa()
        con_oficina(f)
        reinicio = Herramienta("reiniciar_servicio", "reinicia", lambda a: "✅ bri reiniciado.",
                               {"type": "object", "properties": {"servicio": {"type": "string"}}}, confirmar=True,
                               pregunta=lambda a: "¿Reinicio bri?")
        self.chat.set_agente(Agente([reinicio], IASimulada([usar("reiniciar_servicio", {"servicio": "bri"})])))
        u = actualizacion("reinicia el bot de Bri")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        assert any(c[2] and c[2].get("summary") == "Johan pidió: reiniciar bri (espera tu ✅)" for c in f.llamadas)
        si = u.message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        q = MagicMock()
        q.effective_chat.id = 5
        q.callback_query.data = si.callback_data
        q.callback_query.answer = AsyncMock()
        q.callback_query.edit_message_text = AsyncMock()
        asyncio.run(self.chat.confirmar(q, MagicMock()))
        assert f.llamadas[-1] == ("POST", "/agents/jarviz/runs", {"status": "OK", "summary": "Johan confirmó: reiniciar bri"})

    def test_lion_caido_johan_recibe_su_respuesta_igual(self):
        con_oficina(OficinaFalsa(caida=True))
        self.chat.set_agente(Agente([], IASimulada([texto("Hola 👋")])))
        u = actualizacion("hola")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        assert u.message.reply_text.await_args.args[0] == "Hola 👋"
