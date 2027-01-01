"""Jarvis anota cada pedido de Johan en la Oficina de agentes de Lion Platform (21 dic 2026).

En fácil: en la pantalla Oficina, Jarviz (con Z) es el recepcionista. Cada vez que le pides algo por Telegram, Jarvis
marca tarjeta: "empecé con un pedido" y luego "listo" o "falló", con una frase corta como «Johan pidió: reporte de
Bri». Con eso la pantalla lo muestra caminando hacia Lion con el sobre. Si Lion Platform no responde, Jarvis te
contesta igual: anotar nunca frena tu pedido.

Técnico: cliente HTTP sin dependencias (urllib) contra /api/v1/office-reports con la llave X-Lion-Office (la misma
puerta que usa Leo Financiero). Se registra como agente "jarviz" (PUT) una vez y anota cada pedido como una corrida
(POST RUNNING → PATCH OK/FAILED). La frase la arma Jarvis con palabras propias y valores de listas cerradas: nunca
copia el texto del pedido. Para recordarlo: "Jarviz marca tarjeta como cualquier empleado, pero en la recepción".

Config (.env):
  LION_OFFICE_TOKEN  la llave de la oficina (en Oracle la pone instalar_stack.sh en ~/lion-stack/.env). Sin ella no se anota.
  LION_OFFICE_URL    por defecto http://127.0.0.1:8081 en Oracle (HERMES_ORACLE_LOCAL=1) o LION_PLATFORM_URL en el PC.
"""
import json
import logging
import os
import urllib.error
import urllib.request
from typing import Callable, Dict, Iterable, Optional, Tuple

log = logging.getLogger(__name__)

JOB = "jarviz"
HEADER = "X-Lion-Office"
URL_ORACLE = "http://127.0.0.1:8081"
PRESENTACION = {
    "name": "Jarviz",
    "role": "recibe tus pedidos en Telegram, se los pasa a Lion y te avisa si algo falla",
    "doing": "llevándole tu pedido a Lion",
    "order": 0,
}

BOTS = {"bri": "Bri", "heladeria": "la heladería", "leo": "Leo", "escucha-313": "el escucha del 313"}
# Qué pidió, en palabras de Johan, por herramienta. Los {valores} salen de argumentos validados con listas cerradas.
QUE = {
    "revisar_bot": "reporte de {bot}",
    "estado_servidor": "estado del servidor",
    "resumen_del_dia": "parte del día",
    "gasto_ia": "gasto de IA",
    "ver_logs": "registro de {servicio}",
    "estado_pc": "estado del PC",
    "ver_cola": "cola de desarrollo",
    "ver_trabajos": "trabajos del agente",
    "listar_proyectos": "lista de proyectos",
    "reels_de_hoy": "reels de prueba de hoy",
    "bandeja_publicaciones": "videos por publicar",
    "ideas_de_video": "ideas de video",
    "desempeno_videos": "cómo van los videos",
    "revisar_competencia": "revisar la competencia",
    "reiniciar_servicio": "reiniciar {servicio}",
    "actualizar_servidor": "actualizar el servidor",
    "publicar_post": "publicar un video",
    "descartar_post": "descartar un video",
    "anotar_video": "anotar un video",
    "pedir_cambio": "un cambio en {proyecto}",
}
# Solo estos argumentos pueden aparecer en la frase (todos se validan con listas cerradas antes de usarse).
SEGUROS = {"bot", "servicio", "proyecto"}
PALABRA = set("abcdefghijklmnopqrstuvwxyz0123456789-")

Enviar = Callable[[str, str, Optional[dict]], Tuple[int, dict]]


def que_pidio(nombre: str, args: Optional[dict]) -> str:
    """«reporte de Bri», «reiniciar bri»… Nunca copia texto libre: solo valores cortos y simples de listas cerradas."""
    plantilla = QUE.get(nombre, nombre.replace("_", " "))
    valores = {}
    for k in SEGUROS:
        v = str((args or {}).get(k, "")).strip().lower()
        if v and len(v) <= 40 and set(v) <= PALABRA:
            valores[k] = BOTS.get(v, v) if k == "bot" else v
        else:
            valores[k] = "?"
    try:
        return plantilla.format(**valores)
    except (KeyError, IndexError):
        return plantilla


def resumen_pedido(llamadas: Iterable[Tuple[str, dict]], pendiente=None) -> str:
    partes = []
    for nombre, args in llamadas:
        p = que_pidio(nombre, args)
        if p not in partes:
            partes.append(p)
    if pendiente is not None:
        p = que_pidio(pendiente.herramienta.nombre, pendiente.args)
        partes.append(f"{p} (espera tu ✅)")
    if not partes:
        return "Johan conversó con Jarviz"
    return "Johan pidió: " + ", ".join(partes[:3]) + ("…" if len(partes) > 3 else "")


def url_por_defecto() -> str:
    if os.environ.get("LION_OFFICE_URL", "").strip():
        return os.environ["LION_OFFICE_URL"].strip()
    if os.environ.get("HERMES_ORACLE_LOCAL", "0") == "1":
        return URL_ORACLE
    from bot.core.lion_platform import URL_POR_DEFECTO
    return os.environ.get("LION_PLATFORM_URL", "").strip() or URL_POR_DEFECTO


def _enviar_http(url: str, token: str, timeout: float) -> Enviar:
    def enviar(metodo: str, ruta: str, cuerpo: Optional[dict]) -> Tuple[int, dict]:
        datos = json.dumps(cuerpo or {}).encode("utf-8")
        req = urllib.request.Request(f"{url}/api/v1/office-reports{ruta}", data=datos, method=metodo,
                                     headers={HEADER: token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                texto = r.read().decode("utf-8") or "{}"
                return r.status, json.loads(texto)
        except urllib.error.HTTPError as e:
            return e.code, {}
    return enviar


class Oficina:
    def __init__(self, url: Optional[str] = None, token: Optional[str] = None, enviar: Optional[Enviar] = None,
                 timeout: float = 4):
        self.url = (url or url_por_defecto()).rstrip("/")
        self.token = (token if token is not None else os.environ.get("LION_OFFICE_TOKEN", "")).strip()
        self.enviar = enviar or _enviar_http(self.url, self.token, timeout)
        self._registrado = False
        self._avisado = False

    @property
    def activa(self) -> bool:
        return bool(self.token)

    def _llamar(self, metodo: str, ruta: str, cuerpo: Optional[dict]) -> Tuple[int, dict]:
        try:
            return self.enviar(metodo, ruta, cuerpo)
        except Exception as e:  # anotar nunca tumba a Jarvis
            if not self._avisado:
                log.warning("Oficina de agentes no responde (%s): Jarvis sigue sin anotar", type(e).__name__)
                self._avisado = True
            return 0, {}

    def _registrar(self) -> bool:
        if not self._registrado:
            code, _ = self._llamar("PUT", f"/agents/{JOB}", PRESENTACION)
            self._registrado = 200 <= code < 300
        return self._registrado

    def empezar(self, resumen: str = "Johan le hizo un pedido a Jarviz") -> Optional[int]:
        """Marca "empecé con un pedido". Devuelve el id de la corrida, o None si no se pudo anotar."""
        if not self.activa or not self._registrar():
            return None
        code, d = self._llamar("POST", f"/agents/{JOB}/runs", {"summary": resumen})
        if code == 404:  # la base se reinició y el agente ya no está: se registra otra vez
            self._registrado = False
            if not self._registrar():
                return None
            code, d = self._llamar("POST", f"/agents/{JOB}/runs", {"summary": resumen})
        return int(d["id"]) if 200 <= code < 300 and isinstance(d.get("id"), int) and d["id"] > 0 else None

    def terminar(self, corrida: Optional[int], ok: bool, resumen: str) -> bool:
        """Marca "listo" o "falló". Sin corrida abierta, anota una ya terminada (para no perder el pedido)."""
        if not self.activa:
            return False
        estado = "OK" if ok else "FAILED"
        if corrida is None:
            if not self._registrar():
                return False
            code, _ = self._llamar("POST", f"/agents/{JOB}/runs", {"status": estado, "summary": resumen})
            return 200 <= code < 300
        code, _ = self._llamar("PATCH", f"/agents/{JOB}/runs/{corrida}", {"status": estado, "summary": resumen})
        return 200 <= code < 300

    def anotar(self, ok: bool, resumen: str) -> bool:
        """Un pedido de una sola vez (ej. el ✅ a una propuesta)."""
        return self.terminar(None, ok, resumen)


_oficina: Optional[Oficina] = None


def get_oficina() -> Oficina:
    global _oficina
    if _oficina is None:
        _oficina = Oficina()
    return _oficina


def set_oficina(o: Optional[Oficina]) -> None:
    """Para pruebas."""
    global _oficina
    _oficina = o
