"""Jarvis y tus videos en Lion Platform: ideas de qué hacer, cómo van y anotar a quién modelaste.

Todo con datos de prueba: un servidor HTTP falso en el propio PC (puerto libre que elige el sistema) y una IA
simulada. No se llama al CRM real ni se gastan tokens."""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from unittest.mock import MagicMock

from bot.core import herramientas as H
from bot.core.agente import Agente
from bot.core.lion_platform import LionPlatform, texto_desempeno, texto_ideas
from tests.test_agente import IASimulada, ServidorFalso, actualizacion, texto, usar

IDEAS = {
    "suggestions": ["Repite el gancho «¿Tu negocio pierde citas?»: en Instagram sacó 400 vistas, 3,8 veces lo normal.",
                    "Vuelve a modelar a Vilma Núñez: 1 de 1 video salió bueno."],
    "repeatHooks": [], "avoidHooks": [], "models": [],
    "validatedHooks": [{"hookText": "Deja de perder clientes por WhatsApp", "authorHandle": "agendapro", "views": 9000}],
    "measuredVideos": 5,
}
DESEMPENO = [
    {"id": "7", "platform": "INSTAGRAM", "topic": "Truco flojo", "views": 30, "ratio": 0.26, "verdict": "MALO",
     "hookText": "Mira esto"},
    {"id": "4", "platform": "INSTAGRAM", "topic": "Citas perdidas", "views": 400, "ratio": 3.81, "verdict": "BUENO",
     "modelCreator": "Vilma Núñez", "hookText": "¿Tu negocio pierde citas?"},
    {"id": "9", "platform": "TIKTOK", "topic": "Recién salido", "views": 5, "ratio": None, "verdict": "MUY_PRONTO"},
]


class CRMFalso(BaseHTTPRequestHandler):
    vistos = []
    llave = "llave-de-prueba-de-mas-de-32-caracteres-xx"

    def _responder(self, codigo, cuerpo):
        datos = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(datos)

    def _ok_llave(self):
        if self.headers.get("X-Lion-Automation") != self.llave:
            self._responder(401, {"error": "no"})
            return False
        return True

    def do_GET(self):
        CRMFalso.vistos.append(("GET", self.path, None))
        if not self._ok_llave():
            return
        if self.path == "/api/v1/content-posts/ideas":
            self._responder(200, IDEAS)
        elif self.path == "/api/v1/content-posts/performance":
            self._responder(200, DESEMPENO)
        else:
            self._responder(404, {})

    def do_PATCH(self):
        largo = int(self.headers.get("Content-Length") or 0)
        cuerpo = json.loads(self.rfile.read(largo) or b"{}")
        CRMFalso.vistos.append(("PATCH", self.path, cuerpo))
        if not self._ok_llave():
            return
        self._responder(200, {"id": "4", "topic": "Citas perdidas", "modelCreator": cuerpo.get("modelCreator"),
                              "hookText": cuerpo.get("hookText")})

    def log_message(self, *a):
        pass


def crm():
    CRMFalso.vistos = []
    srv = HTTPServer(("127.0.0.1", 0), CRMFalso)  # puerto 0: el sistema da uno libre
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class TestCliente:
    def test_lee_ideas_y_desempeno_con_la_llave_de_tareas(self):
        srv, url = crm()
        try:
            c = LionPlatform(base_url=url, llave=CRMFalso.llave)
            assert c.ideas()["datos"]["measuredVideos"] == 5
            assert c.desempeno()["datos"][1]["verdict"] == "BUENO"
        finally:
            srv.shutdown()

    def test_llave_mala_o_ausente_se_explica_sin_mostrarla(self):
        srv, url = crm()
        try:
            r = LionPlatform(base_url=url, llave="otra").ideas()
            assert not r["ok"] and "no aceptó la llave" in r["error"] and "otra" not in r["error"]
            assert "no encontré la llave" in LionPlatform(base_url=url, llave="").ideas()["error"]
        finally:
            srv.shutdown()

    def test_crm_sin_la_funcion_nueva_dice_que_falta_actualizar(self):
        srv, url = crm()
        try:
            r = LionPlatform(base_url=url, llave=CRMFalso.llave)._pedir("GET", "/api/v1/content-posts/otra")
            assert "falta actualizar Lion Platform" in r["error"]
        finally:
            srv.shutdown()

    def test_crm_apagado_no_revienta(self):
        r = LionPlatform(base_url="http://127.0.0.1:1", llave="x" * 40, timeout=2).desempeno()
        assert not r["ok"] and "no pude conectar" in r["error"]

    def test_anotar_manda_solo_lo_que_se_dijo(self):
        srv, url = crm()
        try:
            LionPlatform(base_url=url, llave=CRMFalso.llave).anotar_video("4", "Vilma Núñez", None)
            assert CRMFalso.vistos[-1] == ("PATCH", "/api/v1/content-posts/4", {"modelCreator": "Vilma Núñez"})
        finally:
            srv.shutdown()


class TestTextos:
    def test_ideas_trae_sugerencias_y_ganchos_validados(self):
        t = texto_ideas({"ok": True, "datos": IDEAS})
        assert "5 videos medidos" in t and "Vuelve a modelar a Vilma Núñez" in t
        assert "«Deja de perder clientes por WhatsApp» (@agendapro), 9000 vistas" in t

    def test_desempeno_pone_primero_los_buenos_y_no_inventa_ratios(self):
        t = texto_desempeno({"ok": True, "datos": DESEMPENO})
        lineas = t.splitlines()
        assert "Citas perdidas" in lineas[1] and "🟢 bueno" in lineas[1] and "3,8× lo normal" in lineas[1]
        assert "modelado de Vilma Núñez" in lineas[1] and "id 4" in lineas[1]
        assert "Truco flojo" in lineas[2] and "🔴 malo" in lineas[2]
        assert "5 vistas (sin comparar aún)" in lineas[3], "sin base no se inventa la proporción"

    def test_errores_se_dicen_en_una_linea(self):
        assert texto_ideas({"ok": False, "error": "x"}).startswith("No pude leer las ideas")
        assert texto_desempeno({"ok": True, "datos": []}) == "En el CRM no hay videos publicados todavía."


class LionFalso:
    def __init__(self):
        self.anotados = []

    def ideas(self):
        return {"ok": True, "datos": IDEAS}

    def desempeno(self):
        return {"ok": True, "datos": DESEMPENO}

    def anotar_video(self, pid, modelo, gancho):
        self.anotados.append((pid, modelo, gancho))
        return {"ok": True, "datos": {"topic": "Citas perdidas", "modelCreator": modelo, "hookText": gancho}}


def caja(lion):
    p = SimpleNamespace(nombre="saas-bot", repo="johanpovedadev/saas-bot", habilitado=True)
    registro = SimpleNamespace(proyectos=[p], obtener=lambda n: p)
    cola = SimpleNamespace(freno=lambda: None, resumen=lambda: "📋 Cola vacía")
    lista = H.crear_herramientas(servidor=lambda: ServidorFalso(), cola=lambda: cola, registro=lambda: registro,
                                 manager=lambda: None, estado_pc=lambda: "PC ok",
                                 crear_issue=lambda proy, pedido: "https://x/1", cola_activa=lambda: True,
                                 lion=lambda: lion)
    return {h.nombre: h for h in lista}


class TestHerramientas:
    def test_leer_va_solo_y_anotar_pide_el_boton(self):
        c = caja(LionFalso())
        assert not c["ideas_de_video"].confirmar and not c["desempeno_videos"].confirmar
        assert c["anotar_video"].confirmar

    def test_anotar_valida_id_y_largo(self):
        h = caja(LionFalso())["anotar_video"]
        assert "falta el id" in h.validar({"id": "abc", "modelo": "x"})
        assert "di a quién" in h.validar({"id": "4"})
        assert "muy largo" in h.validar({"id": "4", "gancho": "x" * 301})
        assert h.validar({"id": "4", "modelo": "Vilma Núñez"}) is None
        assert h.texto_pregunta({"id": "4", "modelo": "Vilma Núñez", "gancho": "¿Pierdes citas?"}) == \
            "¿Anoto en el video 4 del CRM: modelado de «Vilma Núñez» y gancho «¿Pierdes citas?»?"

    def test_anotar_ejecuta_contra_el_crm(self):
        lion = LionFalso()
        out = caja(lion)["anotar_video"].ejecutar({"id": "4", "modelo": "Vilma Núñez"})
        assert lion.anotados == [("4", "Vilma Núñez", None)] and out.startswith("✅ Anotado")


class TestEscenarioQueVideosHacer:
    """"Dime qué videos podemos hacer" de punta a punta: handler real, caja real, IA simulada."""

    def setup_method(self):
        from bot.handlers import chat
        chat._pendientes.clear()
        self.chat = chat
        self.lion = LionFalso()

    def teardown_method(self):
        self.chat.set_agente(None)

    def test_que_videos_podemos_hacer(self):
        ia = IASimulada([usar("ideas_de_video"),
                         texto("Te sugiero repetir «¿Tu negocio pierde citas?» y volver a modelar a Vilma Núñez.")])
        self.chat.set_agente(Agente(list(caja(self.lion).values()), ia))
        u = actualizacion("dime qué videos podemos hacer")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        lo_que_vio_la_ia = ia.recibido[1]["mensajes"][-1]["content"]
        assert "Vuelve a modelar a Vilma Núñez" in lo_que_vio_la_ia, "la IA recibe las ideas reales del CRM"
        assert "Vilma Núñez" in u.message.reply_text.await_args.args[0]

    def test_contar_a_quien_modelo_propone_anotar_con_boton(self):
        ia = IASimulada([usar("anotar_video", {"id": "4", "modelo": "Vilma Núñez"}, content="Lo anoto.")])
        self.chat.set_agente(Agente(list(caja(self.lion).values()), ia))
        u = actualizacion("el video de citas perdidas lo modelé de Vilma Núñez")
        asyncio.run(self.chat.mensaje(u, MagicMock()))
        assert self.lion.anotados == [], "proponer no es anotar: espera el ✅"
        assert "¿Anoto en el video 4 del CRM" in u.message.reply_text.await_args.args[0]
        assert u.message.reply_text.await_args.kwargs["reply_markup"] is not None
