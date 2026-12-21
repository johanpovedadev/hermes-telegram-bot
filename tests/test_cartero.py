"""Jarvis le entrega sus avisos al cartero (21 dic 2026). Sin red ni Telegram: un cartero y un envío falsos."""
import asyncio
import datetime as dt

from bot.core import cartero as C


class CarteroFalso:
    def __init__(self, responde=True, caido=False):
        self.llamadas = []
        self.responde = responde
        self.caido = caido

    def __call__(self, url, cuerpo, token):
        self.llamadas.append((url, cuerpo, token))
        if self.caido:
            raise ConnectionError("ECONNREFUSED")
        return {"ok": self.responde, "resultado": "en-cola"}


def correr(co):
    return asyncio.run(co)


def test_prioridad_por_icono():
    assert C.prioridad_de("🔴 bot-heladeria está errored en PM2") == "critico"
    assert C.prioridad_de("🔁 Leo está en bucle") == "critico"
    assert C.prioridad_de("✅ Leo se normalizó") == "resumen"
    assert C.prioridad_de("🌅 Mientras estabas en silencio:\n• x") == "resumen"
    assert C.prioridad_de("⚠️ Disco del servidor al 91%.") == "urgente"
    assert C.prioridad_de("") == "urgente"


def test_sin_cartero_url_no_entrega():
    falso = CarteroFalso()
    assert correr(C.entregar("hola", "vigia", env={}, enviar=falso)) is False
    assert falso.llamadas == []


def test_entrega_con_agente_prioridad_clave_y_llave():
    falso = CarteroFalso()
    env = {"CARTERO_URL": "http://127.0.0.1:8105", "CARTERO_TOKEN": "k"}
    assert correr(C.entregar("🔴 caído", "vigia", clave="x", env=env, enviar=falso)) is True
    url, cuerpo, token = falso.llamadas[0]
    assert url == "http://127.0.0.1:8105"
    assert cuerpo == {"agente": "vigia", "prioridad": "critico", "texto": "🔴 caído", "clave": "x"}
    assert token == "k"


def test_cartero_caido_o_que_rechaza_no_cuenta_como_entregado():
    env = {"CARTERO_URL": "http://127.0.0.1:8105"}
    assert correr(C.entregar("hola", "vigia", env=env, enviar=CarteroFalso(caido=True))) is False
    assert correr(C.entregar("hola", "vigia", env=env, enviar=CarteroFalso(responde=False))) is False


def test_notificador_pasa_por_el_cartero_y_si_no_va_directo():
    directos = []

    async def directo(t):
        directos.append(t)

    env = {"CARTERO_URL": "http://127.0.0.1:8105"}
    falso = CarteroFalso()
    correr(C.notificador(directo, "vigia", env=env, enviar=falso)("✅ Leo se normalizó"))
    assert directos == []
    assert falso.llamadas[0][1]["prioridad"] == "resumen"

    correr(C.notificador(directo, "vigia", env=env, enviar=CarteroFalso(caido=True))("🔴 Leo caído"))
    assert directos == ["🔴 Leo caído"]

    correr(C.notificador(directo, "vigia", env={})("⚠️ algo"))
    assert directos[-1] == "⚠️ algo", "sin CARTERO_URL sale directo, como antes"


def test_parte_del_dia_va_al_resumen_con_clave_por_fecha():
    falso = CarteroFalso()
    env = {"CARTERO_URL": "http://127.0.0.1:8105"}

    async def directo(t):
        raise AssertionError("no debía ir directo")

    notify = C.notificador(directo, "parte-del-dia", "resumen", lambda t: C.clave_parte(t, dt.date(2026, 12, 22)), env=env, enviar=falso)
    correr(notify("🔴 bot caído (en el parte)"))
    cuerpo = falso.llamadas[0][1]
    assert cuerpo["prioridad"] == "resumen", "el parte va al resumen aunque traiga un 🔴"
    assert cuerpo["clave"] == "parte-2026-12-22", "dos Jarvis = misma clave: el cartero bota el segundo"


def test_hora_del_parte():
    assert C.hora_parte({}) == "07:00"
    assert C.hora_parte({"CARTERO_URL": "http://127.0.0.1:8105"}) == "06:05"
    assert C.hora_parte({"CARTERO_URL": "http://x", "HERMES_PARTE_HORA": "07:30"}) == "07:30"
    assert C.hora_parte({"CARTERO_URL": "  "}) == "07:00"


def test_post_real_contra_un_cartero_local():
    """El envío de verdad (urllib) contra un servidor HTTP local de mentiras."""
    import http.server
    import json
    import threading

    recibido = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers["Content-Length"])
            recibido["cuerpo"] = json.loads(self.rfile.read(n))
            recibido["llave"] = self.headers.get("X-Cartero")
            recibido["ruta"] = self.path
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true, "resultado": "enviado"}')

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    try:
        env = {"CARTERO_URL": f"http://127.0.0.1:{srv.server_port}/", "CARTERO_TOKEN": "s"}
        assert correr(C.entregar("⚠️ disco", "vigia-servidor", env=env)) is True
        assert recibido["ruta"] == "/aviso"
        assert recibido["llave"] == "s"
        assert recibido["cuerpo"] == {"agente": "vigia-servidor", "prioridad": "urgente", "texto": "⚠️ disco"}
    finally:
        srv.shutdown()
